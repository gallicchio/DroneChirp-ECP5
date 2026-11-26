#!/usr/bin/env python3
"""Read the netlist back (CLAUDE_PCB.md section 4, "the checks every schematic gets"): every power net with its pin
count, every one-pin net, the signal paths walked end to end, every footprint pad's net, and the FPGA's balls against
the pin plan and the LPF.

    python3 tools/net_check.py        exit 1 on a problem: a one-pin net that is not a test pad, a path that breaks,
                                      a pad with no net that no rule excuses, a ball off its signal

The checker is this file; what to check is the board's tools/net_check_config.py (PARITY item X1: the checker meant
to be shared, the config forked, as pin_audit.py and pin_audit_config.py are).  The config gives:

    PATHS      {name: [hop, hop, ...]}: a hop is (ref, pin), or (ref, pin, via) with via a regular expression that
               one part crossed on the way into this hop must match as "REF VALUE" (e.g. r"^C\\d+ 100nF$": a DC block).
               pin "=FUNC" is the pin of that function (the netlist's pinfunction); ("=NET", name) is a net, so a
               path can end "on GND" or "10 k up to +3V3".
               Consecutive hops on one part are free (through the part); on two parts they must share a net or be
               joined through fitted two-pin parts (R C L FB F D with two pads)
    DNP_OK     the paths that may cross a DNP part (an option the board leaves unfitted), optional
    NC_PADS    {ref: rule}: pads with no net that are deliberate (balls a symbol leaves out), optional
    FPGA       {"ref", "pins", "lpf", "tied"}: the FPGA's balls against build/fpga_pins.json and the LPF, optional
    NETLIST    the netlist, relative to the repo (default hardware/checks/netlist.net)

The walk between two hops, breadth first through fitted two-pin parts, never goes on through a rail (GND, a "+" or
"-" net, VIO, or a net with a power pin on it: every decoupling capacitor joins its rail to GND, so a walk through them
"joins" anything), and never on through a net where another part's active pin sits (a branch to a chip, a connector:
otherwise a P leg would reach its N leg through a termination, and a swapped pair would pass).

2026-11-25 (DroneChirp-ECP5): split from the pod's rev B net_check.py.  Changes to the walk, which the pod's copy
should take too (PARITY rule 6): a two-pin part is one with two pads (the pod's prefix test also passed the SAW
filters, "FL", and any multi-pin "C"/"D"/"F" part); DNP parts are not passed; a net with another active pin stops it;
power-pin nets count as rails; hops may require a part kind on the way (via).
"""
import glob, importlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen")]
from sexp import parse, kids, kid, val

TWO_PIN = re.compile(r"^(R|C|L|FB|F|D)\d+$")        # passable when it has two pads and is fitted
PROBE = re.compile(r"^(TP|MH|H)\d+$")                # test pads and holes: neither passed nor a branch
MAX_DEPTH = 8                                         # nets a walk between two hops may cross


def read_netlist(path):
    """-> comps {ref: {"value", "fp", "dnp"}}, nets {name: [(ref, pin)]}, pins {(ref, pin): (net, function, type)}."""
    doc = parse(open(path, encoding="utf-8").read())[0]
    comps = {}
    for c in kids(kid(doc, "components"), "comp"):
        props = [val(kid(p, "name")) for p in kids(c, "property")]
        value = val(kid(c, "value")) or ""
        comps[val(kid(c, "ref"))] = dict(value=value, fp=(val(kid(c, "footprint")) or "").split(":")[-1],
                                         dnp="dnp" in props or value.startswith("DNP") or "(DNP)" in value)
    nets, pins = {}, {}
    for n in kids(kid(doc, "nets"), "net"):
        name = val(kid(n, "name"))
        nets[name] = []
        for x in kids(n, "node"):
            rp = (val(kid(x, "ref")), val(kid(x, "pin")))
            f, t = kid(x, "pinfunction"), kid(x, "pintype")
            nets[name].append(rp)
            pins[rp] = (name, val(f) if f else "", val(t) if t else "")
    return comps, nets, pins


def short(net):
    """A net's own name, without its sheet path ("/Signal: .../SQ_N" -> "SQ_N")."""
    return net.split("/")[-1] if net else net


class Board:
    def __init__(self, path):
        self.comps, self.nets, self.pins = read_netlist(path)
        self.pin_net = {rp: v[0] for rp, v in self.pins.items()}
        self.pads = {}
        for ref, pin in self.pin_net:
            self.pads.setdefault(ref, []).append(pin)

    def two_pin(self, ref, dnp_ok=False):
        return bool(TWO_PIN.match(ref)) and len(self.pads.get(ref, ())) == 2 and (dnp_ok or not self.comps[ref]["dnp"])

    def rail(self, net):
        s = short(net)
        return (s == "GND" or s.startswith(("+", "-")) or s == "VIO"
                or any(self.pins[rp][2] in ("power_in", "power_out") for rp in self.nets[net]))

    def branch(self, net):
        """Another chip's or connector's pin sits on the net (a test pad or a DNP passive is not one)."""
        return any(not PROBE.match(r) and not TWO_PIN.match(r) for r, p in self.nets[net])

    def resolve(self, hop):
        """A hop's (ref, pin): "=FUNC" names a pin by its function (the netlist's pinfunction, less KiCad's "_<pin>");
        ("=NET", name) names a net, for "this pin is on GND" or "pulled up to +3V3".  -> ((ref, pin) or None, net,
        label, error)."""
        ref, pin = hop[0], hop[1]
        if ref == "=NET":
            nets = [n for n in self.nets if n == pin or short(n) == pin]
            return None, (nets[0] if len(nets) == 1 else None), pin, (None if len(nets) == 1 else "NET %s: %d nets" % (pin, len(nets)))
        if pin.startswith("="):
            want = pin[1:]
            got = [p for p in self.pads.get(ref, ()) if re.sub(r"_%s$" % re.escape(p), "", self.pins[(ref, p)][1]) == want]
            if len(got) != 1:
                return None, None, "%s.%s" % (ref, pin), "%s has %d pins named %s" % (ref, len(got), want)
            pin = got[0]
        rp = (ref, pin)
        if rp not in self.pin_net:
            return None, None, "%s.%s" % rp, "MISSING %s.%s" % rp
        return rp, self.pin_net[rp], "%s.%s" % rp, None

    def link(self, na, nb, la, lb, via=None, dnp_ok=False):
        """(ok, text): net nb from net na, the same net or through fitted two-pin parts (module docstring)."""
        route = []
        if na != nb:
            parent, frontier, found = {na: None}, [na], False
            for _ in range(MAX_DEPTH):
                nxt = []
                for net in frontier:
                    for ref, pin in self.nets[net]:
                        if not self.two_pin(ref, dnp_ok):
                            continue
                        other = [p for p in self.pads[ref] if p != pin][0]
                        n2 = self.pin_net[(ref, other)]
                        if n2 in parent:
                            continue
                        parent[n2] = (net, ref)
                        if n2 == nb:
                            found = True
                            break
                        if not (self.rail(n2) or self.branch(n2)):
                            nxt.append(n2)
                    if found:
                        break
                if found or not nxt:
                    break
                frontier = nxt
            if not found:
                return False, "BREAK %s -> %s" % (short(na), short(nb))
            n = nb
            while parent[n]:
                n, ref = parent[n]
                route.insert(0, ref)
        if via and not any(re.search(via, "%s %s" % (r, self.comps[r]["value"])) for r in route):
            return False, "NO /%s/ between %s and %s (%s)" % (via, la, lb, " ".join(route) or "one net")
        dnp = [r for r in route if self.comps[r]["dnp"]]
        text = short(na) if not route else "%s >%s> %s" % (short(na), ",".join(route), short(nb))
        return True, text + (" (DNP %s)" % ",".join(dnp) if dnp else "")

    def walk(self, hops, dnp_ok=False):
        """(ok, trail) for one path."""
        trail = []
        res = [self.resolve(h) for h in hops]
        for r in res:
            if r[3]:
                return False, [r[3]]
        for (ra, na, la, _), (rb, nb, lb, _), b in zip(res, res[1:], hops[1:]):
            if ra and rb and ra[0] == rb[0]:
                if self.comps[ra[0]]["dnp"] and not dnp_ok:
                    return False, trail + ["%s is DNP" % ra[0]]
                trail.append("%s(%s->%s)" % (ra[0], ra[1], rb[1]))
                continue
            ok, text = self.link(na, nb, la, lb, b[2] if len(b) > 2 else None, dnp_ok)
            if not (trail and trail[-1] == text):          # a bus's pins on one net: say it once
                trail.append(text)
            if not ok:
                return False, trail
        return True, trail


def load_footprints():
    """{footprint name: [pad numbers]} from the board's own library and KiCad's stock ones."""
    import kienv
    dirs = glob.glob(os.path.join(ROOT, "hardware", "lib", "*.pretty")) + glob.glob(os.path.join(kienv.share(), "footprints", "*.pretty"))
    out = {}
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.kicad_mod")):
            name = os.path.basename(f)[:-10]
            if name not in out:
                txt = open(f, encoding="utf-8").read()
                out[name] = sorted(set(p for p in re.findall(r'\(pad "([^"]*)"', txt) if p))
    return out


def nc_by_datasheet(rule):
    """The pads a datasheet's pin table names: rule = {"source": path, "lines": (first, last), "pattern": regex with
    (pad, name) groups}.  Every other pad of the footprint is NC/RFU by that table."""
    lines = open(os.path.join(ROOT, rule["source"]), encoding="utf-8").read().split("\n")[rule["lines"][0] - 1:rule["lines"][1]]
    named = {}
    for line in lines:
        m = re.match(rule["pattern"], line)
        if m:
            named[m.group(1)] = m.group(2)
    return named


def check_pads(B, C, fp_of):
    """Every pad of every footprint carries a net or a no-connect flag, or a rule in C.NC_PADS excuses it.  A symbol
    that omits a pin (Response 8's audit: nine grounds on the PE43711, the HMC536's paddle, the SMA's centre) passes
    ERC and the path walk, and only this catches it."""
    fps = load_footprints()
    rules = getattr(C, "NC_PADS", {})
    bad, excused = [], 0
    for ref, fpname in sorted(fp_of.items()):
        if fpname not in fps:
            continue
        missing = [p for p in fps[fpname] if (ref, p) not in B.pin_net]
        if not missing:
            continue
        rule = rules.get(ref)
        named = nc_by_datasheet(rule) if rule else {}
        if rule and len(named) < rule.get("min_named", 1):
            bad.append("%s: NC_PADS rule reads only %d pads from %s (moved?)" % (ref, len(named), rule["source"]))
        for p in missing:
            if p in named:
                bad.append("%s.%s (%s): no net, but %s names it %s" % (ref, p, fpname, rule["source"], named[p]))
            elif rule:
                excused += 1
            else:
                bad.append("%s.%s (%s)" % (ref, p, fpname))
    return bad, excused


def check_fpga(B, F):
    """The FPGA's balls (F = config FPGA): each signal of the pin plan on its ball, on a net named for it; no other
    ball on a named signal net; the LPF's sites the same, and a differential input's complement not a port of its own."""
    bad = []
    ref = F["ref"]
    plan = json.load(open(os.path.join(ROOT, F["pins"])))
    sigs = plan["signals"]
    tied = F.get("tied", {})
    on = {}                                           # ball -> its net
    for (r, p), net in B.pin_net.items():
        if r == ref:
            on[p] = net
    for sig, d in sorted(sigs.items()):
        net = on.get(d["ball"])
        if net is None:
            bad.append("%s %s: ball %s has no pin in the netlist" % (ref, sig, d["ball"]))
        elif sig in tied:
            if not re.search(tied[sig][0], net):
                bad.append("%s %s (%s): on %s, the config says /%s/ (%s)" % (ref, sig, d["ball"], short(net), tied[sig][0], tied[sig][1]))
        elif short(net) != sig:
            bad.append("%s %s: ball %s is on %s" % (ref, sig, d["ball"], short(net)))
    ball_of = {d["ball"]: s for s, d in sigs.items()}
    for ball, net in sorted(on.items()):
        if ball in ball_of or net.startswith("unconnected-") or B.rail(net) or short(net).startswith("Net-("):
            continue
        bad.append("%s ball %s: on %s, which the pin plan does not assign" % (ref, ball, short(net)))
    n_lpf = 0
    if F.get("lpf"):
        lpf = open(os.path.join(ROOT, F["lpf"]), encoding="utf-8").read()
        iob = dict(re.findall(r'IOBUF PORT "([^"]+)" (.*);', lpf))
        for comp, site in re.findall(r'LOCATE COMP "([^"]+)" SITE "([^"]+)";', lpf):
            n_lpf += 1
            sig = re.sub(r"\[(\d+)\]$", r"\1", comp).upper()
            net = on.get(site)
            if sig not in sigs or sigs[sig]["ball"] != site:
                bad.append("LPF %s at %s: the pin plan has %s" % (comp, site, sigs[sig]["ball"] if sig in sigs else "no such signal"))
            elif net is None or short(net) != sig:
                bad.append("LPF %s at %s: the ball is on %s" % (comp, site, short(net)))
        for sig, d in sorted(sigs.items()):
            if d.get("direction") != "diff_in":
                continue
            comp = [s for s, e in sigs.items() if e["ball"] != d["ball"] and d["diff"].endswith("_OF_" + e["pad"])]
            port = sig.lower()
            if "LVDS" not in iob.get(port, ""):
                bad.append("LPF %s (%s): a differential input in the pin plan, but its IOBUF is '%s'" % (port, d["ball"], iob.get(port, "missing")))
            for c in comp:
                if '"%s"' % c.lower() in lpf:
                    bad.append("LPF %s (%s): the complement of the differential input %s, constrained as a port of its own (%s)"
                               % (c.lower(), sigs[c]["ball"], sig, iob.get(c.lower(), "?")))
    return bad, len(sigs), n_lpf


def main():
    sys.path.insert(0, HERE)
    C = importlib.import_module(os.environ.get("NET_CHECK_CONFIG", "net_check_config"))
    netlist = os.path.join(ROOT, getattr(C, "NETLIST", os.path.join("hardware", "checks", "netlist.net")))
    B = Board(netlist)
    bad = 0
    print("power nets:")
    for name in sorted(B.nets):
        if name.startswith("+") or name == "GND" or name.startswith("VBUS"):
            print("   %-14s %3d pins" % (name, len(B.nets[name])))
    # a one-pin net that KiCad named "unconnected-..." carries a no-connect flag: deliberate
    for n, nodes in sorted(B.nets.items()):
        if len(nodes) == 1 and not PROBE.match(nodes[0][0]) and not n.startswith("unconnected-"):
            print("   ONE-PIN NET %s: %s" % (n, nodes))
            bad += 1
    print("paths:")
    n_ok = 0
    dnp_ok = getattr(C, "DNP_OK", set())
    for pname, hops in C.PATHS.items():
        ok, trail = B.walk(hops, pname in dnp_ok)
        print("   %-28s %s: %s" % (pname, "ok" if ok else "BROKEN", " > ".join(trail)[:240]))
        n_ok += ok
        bad += 0 if ok else 1
    fp_of = {r: c["fp"] for r, c in B.comps.items()}
    pads, excused = check_pads(B, C, fp_of)
    for p in pads:
        print("   PAD WITHOUT A NET: " + p)
    bad += len(pads)
    if excused:
        print("   pads without a net, excused by NC_PADS (the datasheet calls them NC/RFU): %d on %s"
              % (excused, ", ".join(sorted(getattr(C, "NC_PADS", {})))))
    if getattr(C, "FPGA", None):
        fb, n_sig, n_lpf = check_fpga(B, C.FPGA)
        for p in fb:
            print("   FPGA: " + p)
        bad += len(fb)
        print("   FPGA %s: %d signals of %s checked on their balls, %d LPF sites; %d problems"
              % (C.FPGA["ref"], n_sig, C.FPGA["pins"], n_lpf, len(fb)))
    print("net check: %d parts, %d nets, %d of %d paths ok, %d problems" % (len(B.comps), len(B.nets), n_ok, len(C.PATHS), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
