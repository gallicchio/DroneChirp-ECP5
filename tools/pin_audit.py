#!/usr/bin/env python3
# Vendored from the author's shared rules repository (OpticsPCBs/tools/pin_audit/pin_audit.py, 2026-11-22) so the
# design review can run it:  python3 tools/pin_audit.py tools/pin_audit_config.py -v
"""pin_audit.py: the two checks CLAUDE_PCB.md says no board ships without (its top block; section 10 gate 2a-2c).

    python3 pin_audit.py BOARD_CONFIG.py          # exit 1 on any failure

1. Power pins, by voltage.  Every pin of every IC that is a supply, reference or ground pin (KiCad pin type
   power_in / power_out, or a name like VCC, VDD, VCORE, VPHY, AVDD, VREF, VIN, GND) must be in the board's table
   for that part, transcribed from the data sheet's pin table with the line quoted; the rail on the pin (from the
   netlist, its voltage from the board's RAILS) must lie inside the pin's range.  A supply pin missing from the
   table fails; an IC with supply pins and no table fails; a rail of unknown voltage fails.
2. Pair polarity, connector to chip.  Each pair line is walked from a start pin (a connector's D+, say) through
   two-terminal series parts (R, L, FB, and C where the config allows) and through parts with internal pass-through
   pins (PASSTHRU, e.g. USBLC6-2: 1<->6, 3<->4), stopping at rails; the chip pins it reaches are listed with their
   functions, and it fails unless the expected chip pin is among them and no forbidden one is.

2b. Pair coverage and polarity.  Every complementary pin pair on a part (X / X_N, XP / XN, X+ / X-, XP / XM, Xp / Xn),
   both legs wired and neither on a rail, is listed with the part pair it reaches at the far end of each leg's walk and
   whether it lands straight (+ to +) or swapped (+ to -), so the gateware reads every polarity from one output.  A
   pair whose two nets no PAIRS row walks is "not walked"; it fails when the config sets PAIR_COVERAGE = True.

3. Rails joined.  Nets tied together by a ferrite, an inductor or a resistor of 10 ohm or less form one group; a
   group holding two RAILS whose ranges do not overlap fails (a 0 ohm option that shorts +3V3 to +1V8).
4. Diodes across rails.  Each diode's junctions come from the data sheet's pinning where the value is known
   (DIODES below, and a built-in table of common SOT-23 pairs), else from the symbol's A/K pin names, else from
   KiCad's convention for a two-pin diode (pin 1 K, pin 2 A; marked "assumed").  A chain of n forward junctions
   from one rail to another fails when the lower end of the first rail exceeds the upper end of the second by more
   than 0.7 V x n: it conducts, as a backwards clamp does.  A symbol whose A/K names disagree with the data sheet's
   pinning fails as well, whichever way the parts are wired.

Parts that are not fitted (do not populate: the netlist's "dnp" property, a value such as "0R DNP" or "DNF", or the
config's DNP) are neither ignored nor trusted.  The board is checked as built, with every one of them removed, and
then once more with each fitted on its own (and with each combination named in VARIANTS): a variant reports only
what changes, the failures fitting that part would add and the ones it would clear.  Any failure in any variant
fails the run.

The config is a Python file defining:
    NETLIST   path to the KiCad netlist (version D or E), absolute or relative to the config
    RAILS     {net name: (vmin, vmax)}: the rail's real range (nominal and tolerance, or measured)
    PARTS     {part value (exact, or a regex in re:...): {pin: (name, vmin, vmax, 'file:line "quote"')}};
              vmin == vmax == 0 for a ground pin; name 'NC' with None, None for must-be-unconnected
    PASSTHRU  {part value: {pin: pin}}                   (optional)
    SERIES_C  set of capacitor refs that sit in a line (AC coupling), walked through (optional)
    WALK_NETS set of nets in RAILS that a line still passes through (an output's pulled-up node) (optional)
    PAIRS     [(label, (ref, pin), expect (ref, function regex), forbid (ref, function regex) or None[, needs])]
              needs: a set of DNP refs the line exists only with; it is checked in the variants that fit them
    NOT_IC    set of refs that have power pins but are not ICs to audit (connectors' VBUS pins etc.) (optional)
    DNP       {ref: why} (or a set): parts not fitted although the netlist does not say so (optional)
    FITTED    {ref: why} (or a set): parts the netlist marks DNP that are fitted all the same (optional)
    VARIANTS  {name: [refs]}: DNP parts fitted together, checked as one variant (optional)
    DIODES    {part value or re:...: ([(anode pin, cathode pin), ...], 'file:line "quote"')} (optional)
    PAIR_COVERAGE  True: a complementary pin pair that no PAIRS row walks fails (default: it is listed only)
    PAIR_IGNORE    {(ref, '+function'): why}: complementary-looking pins that are not a pair (optional)
"""
import importlib.util
import os
import re
import sys

SUPPLY_NAME = re.compile(r'^(~?\{?)?(V(CC|DD|EE|SS|IO|CORE|PHY|PLL|REG|REF|IN|BAT|BUS|USB|AUX|A|D|S|\+|-)\w*|AVDD\w*|DVDD\w*|AVSS\w*|DVSS\w*|'
                         r'PVDD\w*|IOVDD\w*|VDDIO\w*|A?GND\w*|D?GND\w*|P?GND\w*|EP|PAD|V\+|V-|VP|VN|VS\+?|VS-|REG_?OUT\w*|LDO\w*|DVDD|AVDD)$', re.I)
PASSIVE_PREFIX = ('R', 'L', 'FB', 'C', 'D', 'J', 'P', 'TP', 'H', 'JP', 'SW', 'Y', 'X', 'F', 'MH', 'LED', 'BT', 'K', 'T', 'Q', 'RV', 'NT')
DNP_VALUE = re.compile(r'\b(DNP|DNF|DNI|DNM|NOPOP|NO[ _-]?POP|NO[ _-]?FIT|NOT[ _-]?FITTED|DO[ _-]NOT[ _-](FIT|POPULATE|PLACE))\b', re.I)
VF_MAX = 0.7                                       # a forward junction conducts hard well before this many volts
# Data-sheet pinning of common SOT-23 diode pairs: [(anode pin, cathode pin), ...] per junction.  Used before the
# symbol's own A/K names, which are checked against it.
DIODE_PINNING = {
    're:BAV99\\w*|BAT54S\\w*|BAS40-04\\w*|BAT721S\\w*': ([('1', '3'), ('3', '2')],
        'GPSDO-PYNQ-Z2/datasheets/BAV99LT1-D.txt:12-16 "ANODE 1 / CATHODE 2 / 3 CATHODE/ANODE" (BAT54S etc.: MEMORY)'),
    're:BAV70\\w*|BAT54C\\w*|BAS40-05\\w*': ([('1', '3'), ('2', '3')], 'common cathode on pin 3: MEMORY (check the data sheet)'),
    're:BAW56\\w*|BAT54A\\w*|BAS40-06\\w*': ([('3', '1'), ('3', '2')], 'common anode on pin 3: MEMORY (check the data sheet)'),
}


# ---- a tiny s-expression reader (KiCad netlists, versions D and E) --------------------------------------------
def sexp(text):
    tok = re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text)
    stack, cur = [], []
    for t in tok:
        if t == '(':
            stack.append(cur); cur = []
        elif t == ')':
            done = cur; cur = stack.pop(); cur.append(done)
        else:
            cur.append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t)
    return cur[0]


def field(node, key):
    for x in node[1:]:
        if isinstance(x, list) and x and x[0] == key:
            return x[1] if len(x) > 1 else ''
    return None


def read_netlist(path):
    tree = sexp(open(path, encoding='utf-8', errors='replace').read())
    comps, nets = {}, []
    for sec in tree[1:]:
        if isinstance(sec, list) and sec[0] == 'components':
            for c in sec[1:]:
                if isinstance(c, list) and c[0] == 'comp':
                    value = field(c, 'value') or ''
                    props = {(field(p, 'name') or '').lower() for p in c[1:] if isinstance(p, list) and p[0] == 'property'}
                    dnp = 'dnp' in props or bool(DNP_VALUE.search(value))
                    comps[field(c, 'ref')] = {'value': value, 'footprint': field(c, 'footprint') or '', 'dnp': dnp}
        if isinstance(sec, list) and sec[0] == 'nets':
            for n in sec[1:]:
                if isinstance(n, list) and n[0] == 'net':
                    nodes = []
                    for x in n[1:]:
                        if isinstance(x, list) and x[0] == 'node':
                            nodes.append((field(x, 'ref'), field(x, 'pin'), field(x, 'pinfunction') or '', field(x, 'pintype') or ''))
                    nets.append((field(n, 'name'), nodes))
    pins = {}
    for name, nodes in nets:
        for ref, pin, func, typ in nodes:
            pins[(ref, pin)] = (name, func, typ)
    return comps, nets, pins


def load_config(path):
    spec = importlib.util.spec_from_file_location('board_config', path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def table_for(parts, value):
    if value in parts:
        return parts[value]
    for k, t in parts.items():
        if k.startswith('re:') and re.fullmatch(k[3:], value):
            return t
    return None


def is_supply(func, typ):
    f = re.sub(r'_\d+$', '', func or '')            # KiCad 10 suffixes pin functions with the pin number
    return typ in ('power_in', 'power_out') or bool(f and SUPPLY_NAME.match(f))


def _ohms(value):
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*(R|Ω|ohm)?\s*', value or '')
    if not m:
        return 0.0 if re.fullmatch(r'\s*0\s*R?\s*|\s*0R0\s*', value or '') else None
    return float(m.group(1)) * {'': 1, 'k': 1e3, 'K': 1e3, 'm': 1e-3, 'M': 1e6}[m.group(2)]


def rail_of(cfg, comps, nets, pins, net, depth=3):
    """A net's voltage range: RAILS, or a rail it reaches through a ferrite, an inductor or a resistor of 10 ohm or
    less (a supply filter), which the report names.  (None, None) when it is not known."""
    if net in cfg.RAILS:
        return cfg.RAILS[net], None
    if depth == 0:
        return None, None
    for ref, pin, func, typ in dict(nets).get(net, []):
        two = [p for (r, p) in pins if r == ref]
        if len(two) != 2:
            continue
        r = _ohms(comps.get(ref, {}).get('value', ''))
        if ref.startswith(('FB', 'L')) or (ref.startswith('R') and r is not None and r <= 10):
            other = pins[(ref, [p for p in two if p != pin][0])][0]
            if other in cfg.RAILS:
                return cfg.RAILS[other], (ref, other)
            rr, via = rail_of(cfg, comps, nets, pins, other, depth - 1) if other != net else (None, None)
            if rr is not None:
                return rr, (ref + ('+' + via[0] if via else ''), via[1] if via else other)
    return None, None


def check_power(cfg, comps, nets, pins):
    rows, fails = [], 0
    by_ref = {}
    for (ref, pin), (net, func, typ) in pins.items():
        by_ref.setdefault(ref, []).append((pin, net, func, typ))
    not_ic = getattr(cfg, 'NOT_IC', set())
    for ref in sorted(by_ref, key=lambda r: (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0))):
        value = comps.get(ref, {}).get('value', '?')
        table = table_for(cfg.PARTS, value)
        supply = [(p, n, f, t) for p, n, f, t in by_ref[ref] if is_supply(f, t)]
        if table is None:
            untyped = not any(t or f for p, n, f, t in by_ref[ref])          # a KiCad 5 netlist: no pin names or types
            if untyped and re.match(r'^(U|IC|A)\d', ref) and ref not in not_ic:
                fails += 1
                rows.append(('FAIL', ref, value, '-', '-', '-', 'IC with no table (the netlist has no pin types: list its supply and ground pins by number)'))
            elif supply and ref not in not_ic and not ref.startswith(PASSIVE_PREFIX):
                fails += 1
                rows.append(('FAIL', ref, value, '-', '-', '-', 'IC with supply pins (%s) and no table' % ', '.join(sorted({f or p for p, n, f, t in supply}))))
            continue
        listed = set(table)
        for pin, net, func, typ in sorted(by_ref[ref], key=lambda x: (len(x[0]), x[0])):
            if pin not in table:
                if is_supply(func, typ):
                    fails += 1
                    rows.append(('FAIL', ref, value, pin, func, net, 'a supply pin missing from the table'))
                continue
            name, lo, hi, src = table[pin]
            if name == 'NC':
                ok = net.startswith('unconnected') or net.startswith('Net-(%s-' % ref) and sum(1 for nm, nd in nets if nm == net for _ in nd) <= 1
                rows.append(('pass' if ok else 'FAIL', ref, value, pin, func, net, 'must be unconnected: ' + src))
                fails += 0 if ok else 1
                continue
            rail, via = rail_of(cfg, comps, nets, pins, net)
            if via:
                net = '%s (= %s via %s)' % (net, via[1], via[0])
            if rail is None:
                fails += 1
                rows.append(('FAIL', ref, value, pin, name, net, 'rail voltage unknown (add it to RAILS); wants %s..%s V' % (lo, hi)))
                continue
            ok = lo - 1e-9 <= rail[0] and rail[1] <= hi + 1e-9
            fails += 0 if ok else 1
            rows.append(('pass' if ok else 'FAIL', ref, value, pin, name, net,
                         '%s..%s V on a %s..%s V rail; %s' % (lo, hi, rail[0], rail[1], src)))
        for pin in listed - {p for p, n, f, t in by_ref[ref]}:
            name = table[pin][0]
            if name != 'NC':
                rows.append(('info', ref, value, pin, name, '(not in netlist)', 'listed in the table, absent from the netlist'))
    return rows, fails


def walk(cfg, comps, nets, pins, start):
    """Every non-passive pin a line reaches from `start`, through series parts and pass-through pins."""
    net_nodes = {name: nodes for name, nodes in nets}
    passthru = getattr(cfg, 'PASSTHRU', {})
    series_c = getattr(cfg, 'SERIES_C', set())
    seen_nets, ends, path = set(), [], []
    todo = [pins[start][0]]
    while todo:
        net = todo.pop()
        if net in seen_nets or (net in cfg.RAILS and net not in getattr(cfg, 'WALK_NETS', ())):
            continue
        seen_nets.add(net); path.append(net)
        for ref, pin, func, typ in net_nodes[net]:
            if (ref, pin) == start:
                continue
            value = comps.get(ref, {}).get('value', '')
            pt = table_for(passthru, value) if passthru else None
            two_pin = [p for (r, p) in pins if r == ref]
            if pt and pin in pt:
                todo.append(pins[(ref, pt[pin])][0])
            elif len(two_pin) == 2 and (ref.startswith(('R', 'L', 'FB')) or ref in series_c):
                other = [p for p in two_pin if p != pin][0]
                todo.append(pins[(ref, other)][0])
            elif not ref.startswith(('C', 'TP', 'D')) or ref in series_c:
                ends.append((ref, pin, func))
    return ends, path


def check_pairs(cfg, comps, nets, pins):
    rows, fails = [], 0
    for label, start, expect, forbid, *needs in cfg.PAIRS:
        missing = sorted(set(needs[0] if needs else ()) - set(comps))
        if start not in pins or expect[0] not in comps or missing:
            gone = start[0] if start not in pins else expect[0] if expect[0] not in comps else ', '.join(missing)
            rows.append(('skip', label, '%s.%s' % start, '-', '%s is not fitted in this variant' % gone, '-'))
            continue
        ends, path = walk(cfg, comps, nets, pins, start)
        hit = [e for e in ends if e[0] == expect[0] and re.search(expect[1], e[2] or e[1])]
        bad = [e for e in ends if forbid and e[0] == forbid[0] and re.search(forbid[1], e[2] or e[1])]
        ok = bool(hit) and not bad
        fails += 0 if ok else 1
        rows.append(('pass' if ok else 'FAIL', label, '%s.%s' % start, ', '.join('%s.%s(%s)' % e for e in ends) or 'nothing',
                     'want %s %s' % expect + ('' if ok else ('; FORBIDDEN %s' % bad if bad else '; not reached')), ' -> '.join(path)))
    return rows, fails


_LEG = ((r'^(.+?)_N$', '-'), (r'^(.+?)[_]?P$', '+'), (r'^(.+?)[_]?N$', '-'), (r'^(.+?)\+$', '+'), (r'^(.+?)-$', '-'),
        (r'^(.+?)M$', '-'), (r'^(.+?)p$', '+'), (r'^(.+?)n$', '-'), (r'^(.+)$', '+'))


def complementary_pairs(cfg, comps, pins):
    """{(ref, base): (('+', pin, func, net), ('-', pin, func, net))} for every pair of pins on one part whose names are
    the two legs of one signal, both wired and neither on a rail (the rules auditor's census, build/audit/cov_pairs.py,
    2026-12-01), and {(ref, pin): (base, sign)} for every such pin."""
    by = {}
    for (ref, pin), (net, func, typ) in pins.items():
        if func and not (ref.startswith(('R', 'C', 'L', 'FB', 'TP', 'D', 'SH', 'H')) and not ref.startswith('DS')):
            by.setdefault(ref, {})[pin] = (net, func)
    ignore = getattr(cfg, 'PAIR_IGNORE', {})
    walk_nets = getattr(cfg, 'WALK_NETS', set())
    rail = lambda n: n in cfg.RAILS and n not in walk_nets       # a pulled-up output a line walks through is a signal
    out, sign = {}, {}
    for ref, pp in by.items():
        legs = {}
        for pin, (net, func) in pp.items():
            f = re.sub(r'_%s$' % re.escape(pin), '', func)
            for pat, pol in _LEG:
                m = re.match(pat, f)
                if m:
                    legs.setdefault(m.group(1).rstrip('_'), {}).setdefault(pol, []).append((pin, f, net))
        for base, d in legs.items():
            if '+' not in d or '-' not in d:
                continue
            for p1, f1, n1 in d['+']:
                for p2, f2, n2 in d['-']:
                    if f1 == f2 or n1 == n2 or n1.startswith('unconnected') or n2.startswith('unconnected'):
                        continue
                    if rail(n1) or rail(n2) or (ref, f1) in ignore or (ref, base) in out:
                        continue
                    out[(ref, base)] = (('+', p1, f1, n1), ('-', p2, f2, n2))
                    sign[(ref, p1)], sign[(ref, p2)] = (base, '+'), (base, '-')
    return out, sign


def _walk_stops(cfg, nets, pins, path):
    """What a walk could not pass: a capacitor (not in SERIES_C) or a diode between the path and another signal net, or
    a net of RAILS that is not a supply (a pulled-up node, a bias), where the line may carry on."""
    net_nodes = dict(nets)
    series_c = getattr(cfg, 'SERIES_C', set())
    supply = lambda n: n.split('/')[-1].startswith(('+', '-', 'GND', 'VIO', 'VCC', 'VDD')) or n in ('GND',)
    out = []
    for net in path:
        for ref, pin, func, typ in net_nodes.get(net, []):
            two = [p for (r, p) in pins if r == ref]
            if len(two) != 2 or ref in series_c or not ref.startswith(('C', 'D')):
                continue
            other = pins[(ref, [p for p in two if p != pin][0])][0]
            if other not in path and not supply(other) and other not in cfg.RAILS:
                out.append('%s (to %s)' % (ref, other.split('/')[-1]))
            elif other in cfg.RAILS and not supply(other) and other not in path:
                out.append('%s (to %s, a node of RAILS)' % (ref, other.split('/')[-1]))
    return sorted(set(out))


def check_cover(cfg, comps, nets, pins):
    """Section 2b: each complementary pin pair, whether PAIRS walks it, and the polarity it lands with at the far end."""
    walked = set()
    for label, start, expect, forbid, *needs in getattr(cfg, 'PAIRS', []):
        if start in pins:
            walked |= set(walk(cfg, comps, nets, pins, start)[1])
    pairs, sign = complementary_pairs(cfg, comps, pins)
    gate = bool(getattr(cfg, 'PAIR_COVERAGE', False))
    rows, fails = [], 0
    for (ref, base), legs in sorted(pairs.items(), key=lambda kv: (re.sub(r'\d', '', kv[0][0]), int(re.sub(r'\D', '', kv[0][0]) or 0), kv[0][1])):
        far, reach, stop = {}, {}, {}
        for pol, pin, func, net in legs:
            ends, path = walk(cfg, comps, nets, pins, (ref, pin))
            ends = [e for e in ends if e[0] != ref]
            reach[pol] = ends
            stop[pol] = _walk_stops(cfg, nets, pins, path)
            for r, p, f in ends:
                if (r, p) in sign:
                    b, s2 = sign[(r, p)]
                    far.setdefault((r, b), {})[pol] = (s2, p, f)
        lands = []
        for (r, b), d in sorted(far.items()):
            if '+' in d and '-' in d:
                how = 'straight' if (d['+'][0], d['-'][0]) == ('+', '-') else 'swapped' if (d['+'][0], d['-'][0]) == ('-', '+') else 'one net'
                lands.append('%s %s %s/%s: %s' % (r, comps.get(r, {}).get('value', '?'), re.sub(r'_\d+$', '', d['+'][2] or d['+'][1]),
                                                  re.sub(r'_\d+$', '', d['-'][2] or d['-'][1]), how))
        if not lands:                              # each leg on its own: say where each goes
            for pol, pin, func, net in legs:
                lands.append('%s -> %s' % (func, ', '.join('%s.%s' % (r, re.sub(r'_\d+$', '', f or p)) for r, p, f in reach[pol][:4])
                                            or ('the walk stops at %s' % ', '.join(stop[pol][:4]) if stop[pol] else
                                                'no pin (terminated: resistors to rails or ground only)')))
        # a leg that reaches no other pin and stops at nothing it could not pass (a termination, an unused input's bias)
        # has nothing to swap: it counts as walked.  One that stops at a capacitor or a pulled-up node between two
        # signal nets is not terminated: the walk could not see past it
        ok = all(net in walked or (not reach[pol] and not stop[pol]) for pol, pin, func, net in legs)
        status = 'pass' if ok else ('FAIL' if gate else 'note')
        fails += 0 if ok or not gate else 1
        rows.append((status, '%s %s/%s' % (ref, legs[0][2], legs[1][2]), comps.get(ref, {}).get('value', '?'),
                     ('walked by PAIRS' if all(l[3] in walked for l in legs) else 'walked (a terminated leg needs no row)') if ok
                     else 'NOT WALKED by any PAIRS row', '; '.join(lands),
                     '%s | %s' % (legs[0][3].split('/')[-1], legs[1][3].split('/')[-1])))
    return rows, fails


def is_joiner(ref, comps, pins):
    """A part that ties its two nets to one voltage: a ferrite, an inductor, or a resistor of 10 ohm or less."""
    if len([p for (r, p) in pins if r == ref]) != 2:
        return False
    r = _ohms(comps.get(ref, {}).get('value', ''))
    return ref.startswith(('FB', 'L')) or (ref.startswith('R') and r is not None and r <= 10)


def check_joins(cfg, comps, nets, pins):
    """Groups of nets tied by joiners that hold two RAILS whose ranges do not overlap."""
    parent = {}

    def find(n):
        while parent.setdefault(n, n) != n:
            n = parent[n]
        return n
    links = {}
    for ref in {r for (r, p) in pins}:
        if is_joiner(ref, comps, pins):
            a, b = [pins[(ref, p)][0] for (r, p) in pins if r == ref]
            parent[find(a)] = find(b)
            links.setdefault(a, []).append(ref); links.setdefault(b, []).append(ref)
    groups = {}
    for net in parent:
        groups.setdefault(find(net), set()).add(net)
    rows, fails = [], 0
    for members in groups.values():
        rails = sorted((n, cfg.RAILS[n]) for n in members if n in cfg.RAILS)
        clash = [(a, b) for i, a in enumerate(rails) for b in rails[i + 1:] if a[1][0] > b[1][1] + 1e-9 or b[1][0] > a[1][1] + 1e-9]
        if clash:
            fails += 1
            parts = sorted({r for n in members for r in links.get(n, [])})
            rows.append(('FAIL', ' + '.join(n for n, _ in rails), 'rails of different voltage joined through %s: %s' % (
                ', '.join('%s %s' % (r, comps[r]['value']) for r in parts),
                '; '.join('%s %s..%s V vs %s %s..%s V' % (a[0], a[1][0], a[1][1], b[0], b[1][0], b[1][1]) for a, b in clash))))
    return rows, fails


def diode_junctions(cfg, comps, pins, ref):
    """[(anode pin, cathode pin), ...], where they came from, and a note if the symbol disagrees with the pinning."""
    value = comps[ref]['value']
    funcs = {p: re.sub(r'_\d+$', '', f) for (r, p), (n, f, t) in pins.items() if r == ref}
    from_symbol = None
    an = [p for p, f in funcs.items() if re.fullmatch(r'A\d?', f or '')]
    ka = [p for p, f in funcs.items() if re.fullmatch(r'K\d?', f or '')]
    if len(an) + len(ka) != len(funcs):
        pass                                       # a pin named otherwise (COM, ~): the symbol does not say
    elif len(an) == 1 and ka:
        from_symbol = [(an[0], k) for k in ka]
    elif len(ka) == 1 and an:
        from_symbol = [(a, ka[0]) for a in an]
    elif len(an) == len(ka) == 2 and all(f[1:] for f in (funcs[p] for p in an + ka)):
        from_symbol = [(a, k) for a in an for k in ka if funcs[a][1:] == funcs[k][1:]]
    sheet = table_for(getattr(cfg, 'DIODES', {}), value) or table_for(DIODE_PINNING, value)
    if sheet:
        junctions, src = sheet
        note = None
        if from_symbol is not None and sorted(from_symbol) != sorted(junctions):
            def forward(a, k, seen=()):            # a forward path a -> k through the data sheet's junctions
                return any(j[1] == k or (j[1] not in seen and forward(j[1], k, seen + (a,))) for j in junctions if j[0] == a)
            same = all(forward(a, k) for a, k in from_symbol)
            note = ('warn' if same else 'FAIL', 'the symbol says %s, the data sheet %s%s' % (
                ', '.join('A%s-K%s' % j for j in sorted(from_symbol)), ', '.join('A%s-K%s' % j for j in sorted(junctions)),
                ': the same polarity, through more than one junction' if same else ''))
        return junctions, src, note
    if from_symbol:
        return from_symbol, 'the symbol\'s A/K pin names', None
    if len(funcs) == 2 and not any(funcs.values()) and set(funcs) == {'1', '2'}:
        return [('2', '1')], 'assumed: KiCad\'s two-pin diode, pin 1 K, pin 2 A (no pin names in the netlist)', None
    return None, None, None


def check_diodes(cfg, comps, nets, pins):
    rows, fails = [], 0
    edges = {}                                     # anode net -> [(cathode net, ref, junction)]
    for ref in sorted({r for (r, p) in pins if r.startswith(('D', 'LED'))}):
        junctions, src, note = diode_junctions(cfg, comps, pins, ref)
        if note:
            fails += note[0] == 'FAIL'
            rows.append((note[0], ref, comps[ref]['value'], 'symbol and part disagree: %s (%s)' % (note[1], src)))
        for a, k in junctions or []:
            if (ref, a) in pins and (ref, k) in pins:
                edges.setdefault(pins[(ref, a)][0], []).append((pins[(ref, k)][0], ref, 'A%s-K%s' % (a, k), src))

    def volts(net):
        return rail_of(cfg, comps, nets, pins, net)[0]
    seen = set()
    for start in list(edges):
        hi = volts(start)
        if hi is None:
            continue
        todo = [(start, [])]
        while todo:
            net, chain = todo.pop()
            for nxt, ref, j, src in edges.get(net, []):
                if any(c[0] == ref and c[1] == j for c in chain) or len(chain) >= 3:
                    continue
                step = chain + [(ref, j, src)]
                lo = volts(nxt)
                if lo is None:
                    todo.append((nxt, step))
                    continue
                key = (start, nxt, tuple((r, jj) for r, jj, _ in step))
                if hi[0] - lo[1] > VF_MAX * len(step) + 1e-9 and key not in seen:
                    seen.add(key)
                    fails += 1
                    rows.append(('FAIL', ' '.join(r for r, _, _ in step), ', '.join(sorted({comps[r]['value'] for r, _, _ in step})),
                                 'conducts from %s (%s..%s V) to %s (%s..%s V) through %d forward junction(s) %s; pinning: %s' % (
                                     start, hi[0], hi[1], nxt, lo[0], lo[1], len(step),
                                     ' '.join('%s %s' % (r, jj) for r, jj, _ in step), '; '.join(sorted({s for _, _, s in step})))))
    return rows, fails


def without(comps, nets, refs):
    """The netlist with the parts `refs` taken off the board."""
    comps2 = {r: c for r, c in comps.items() if r not in refs}
    nets2 = [(name, [n for n in nodes if n[0] not in refs]) for name, nodes in nets]
    pins2 = {(ref, pin): (name, func, typ) for name, nodes in nets2 for ref, pin, func, typ in nodes}
    return comps2, nets2, pins2


SECTIONS = [('power', '1. power pins by voltage'), ('pairs', '2. pair polarity'), ('cover', '2b. pair coverage and polarity'),
            ('joins', '3. rails joined'), ('diodes', '4. diodes across rails')]


def run_checks(cfg, comps, nets, pins):
    out = {'power': check_power(cfg, comps, nets, pins),
           'pairs': check_pairs(cfg, comps, nets, pins) if getattr(cfg, 'PAIRS', None) else ([], 0),
           'cover': check_cover(cfg, comps, nets, pins),
           'joins': check_joins(cfg, comps, nets, pins),
           'diodes': check_diodes(cfg, comps, nets, pins)}
    return out


def row_key(section, row):
    return (section,) + (row[1:3] if section in ('pairs', 'cover', 'joins', 'diodes') else (row[1], row[3]))


def print_row(section, r):
    if section == 'power':
        print('%-4s %-7s %-16s %-4s %-12s %-28s %s' % r)
    elif section == 'pairs':
        print('%-4s %-28s from %-8s reaches %s  [%s]\n       path: %s' % r)
    elif section == 'cover':
        print('%-4s %-26s %-14s %s: %s\n       nets: %s' % r)
    elif section == 'joins':
        print('%-4s %s\n       %s' % r)
    else:
        print('%-4s %-12s %-16s %s' % r)


def as_set(x):
    return set(x) if not isinstance(x, dict) else set(x.keys())


def main(argv):
    cfg_path = argv[1]
    cfg = load_config(cfg_path)
    net_path = cfg.NETLIST if os.path.isabs(cfg.NETLIST) else os.path.join(os.path.dirname(os.path.abspath(cfg_path)), cfg.NETLIST)
    comps, nets, pins = read_netlist(net_path)
    print('netlist: %s (%d parts, %d nets)' % (net_path, len(comps), len(nets)))
    dnp = ({r for r, c in comps.items() if c['dnp']} | as_set(getattr(cfg, 'DNP', set()))) - as_set(getattr(cfg, 'FITTED', set()))
    dnp &= set(comps)
    print('not fitted (DNP): %s' % (', '.join(sorted(dnp, key=lambda r: (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0))))
                                  or 'none'))
    built = without(comps, nets, dnp)
    base = run_checks(cfg, *built)
    total = 0
    for sec, title in SECTIONS:
        rows, nf = base[sec]
        total += nf
        print('\n== %s, as built: %d rows, %d FAIL ==' % (title, len(rows), nf))
        for r in rows:
            if r[0] != 'pass' or '-v' in argv or sec in ('pairs', 'cover'):
                print_row(sec, r)
        if sec == 'power':
            print('(%d pass rows hidden; -v shows them)' % sum(1 for r in rows if r[0] == 'pass') if '-v' not in argv else '')
    # each DNP part fitted on its own, then the named combinations
    variants = [('+' + r, {r}) for r in sorted(dnp) if len([p for (rr, p) in pins if rr == r]) > 1]
    variants += [(name, set(refs)) for name, refs in getattr(cfg, 'VARIANTS', {}).items()]
    base_fail = {row_key(s, r) for s in base for r in base[s][0] if r[0] == 'FAIL'}
    quiet, bad_variants = [], 0
    if variants:
        print('\n== if fitted: %d variant(s), each against the board as built ==' % len(variants))
    for name, fit in variants:
        res = run_checks(cfg, *without(comps, nets, dnp - fit))
        fail = {row_key(s, r): (s, r) for s in res for r in res[s][0] if r[0] == 'FAIL'}
        new = [fail[k] for k in fail if k not in base_fail]
        cleared = sorted(k for k in base_fail if k not in fail)     # fitting more parts never un-fits a pair's ends
        if not new and not cleared:
            quiet.append(name)
            continue
        bad_variants += 1 if new else 0
        print('\n-- %s (%s): %d new FAIL, %d cleared --' % (name, ', '.join('%s %s' % (r, comps[r]['value']) for r in sorted(fit)), len(new), len(cleared)))
        for s, r in new:
            print_row(s, r)
        for k in cleared:
            print('cleared: %s %s' % (k[0], ' '.join(str(x) for x in k[1:])))
    if quiet:
        print('\nno change when fitted: %s' % ', '.join(quiet))
    counts = ', '.join('%d %s' % (base[s][1], s) for s, _ in SECTIONS)
    print('\nRESULT: %s (as built: %s failures; %d DNP variant(s) add failures)' % (
        'FAIL' if total or bad_variants else 'PASS', counts, bad_variants))
    return 1 if total or bad_variants else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
