#!/bin/bash
# judge.sh NAME, in the work folder: judges t/NAME.kicad_pcb: fills under the 0.12 mm rules, dumps the copper for one.py, KiCad's DRC and open links -> judge/NAME.txt
H=$(cd "$(dirname "$0")" && pwd); R=${RULES:-$H/../../hardware}; n=$1; mkdir -p judge; for e in dru pro; do cp $R/DroneChirp-ECP5.kicad_$e t/$n.kicad_$e; done
$H/refill.sh t/$n.kicad_pcb > /dev/null 2>&1; nice -n 19 ${KICAD_PYTHON:-python3} $H/dump1.py t/$n.kicad_pcb t/$n.json > /dev/null 2>&1 &
wait; python3 - $n <<'PY' > judge/$n.txt
import json,sys,collections,re
n=sys.argv[1]; d=json.load(open('t/%s.kicad_refill.json'%n)); C=collections.Counter(v['type'] for v in d['violations']); BAD=('clearance','shorting_items','tracks_crossing','hole_clearance','hole_to_hole','copper_edge_clearance','items_not_allowed','annular_width','track_width','via_diameter','drill_out_of_range','diff_pair_uncoupled_length_too_long','unconnected_items')
print(n,'violations:',{k:v for k,v in C.items()})
for v in d['violations']:
    if v['type'] in BAD: print('  ',v['type'],'(%.2f, %.2f)'%(v['items'][0]['pos']['x'],v['items'][0]['pos']['y']),v['description'].split('(')[-1][:70],' | '.join(i['description'][:70] for i in v['items']))
U=collections.defaultdict(list)
for u in d['unconnected_items']:
    m=re.search(r'\[([^\]]*)\]',u['items'][0]['description']); U[m.group(1).split('/')[-1] if m else '?'].append([(round(i['pos']['x'],2),round(i['pos']['y'],2)) for i in u['items']])
print('open: %d nets %d links'%(len(U),len(d['unconnected_items'])))
for k,v in sorted(U.items(),key=lambda q:len(q[1])): print('  ',k,len(v),v[:3])
PY
echo done >> judge/$n.txt
