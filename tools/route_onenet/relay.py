# relay.py IN DUMP OUT NET...: a slow net that a push sent the long way round, laid again
from clean import *; import re,io,contextlib
b=load(os.environ.get('BASE','i7'),sys.argv[1]); b.zones=Board('../t/%s.json'%sys.argv[2]).zones; F=fastnets(b); b.fixed=set(F)|{b.N('TP_REF')}|{n for n in b.byname if b.cls.get(n)=='MDI' or re.search(r'_FB|FB_PG|_SW$|XI$|XO$|OSC',n)}; b.thin=lambda q:False
ln=lambda n: sum(math.dist(b.it[i]['xy'][:2],b.it[i]['xy'][2:]) for i in b.byname[b.N(n)] if b.it[i]['k']=='t')
for n in sys.argv[4:]:
    L0=ln(n); z=b.snap(); best=None
    for price in (4.,1.5,.6):
        b.back(z); b.fast=.2; I=[i for i in b.byname[b.N(n)] if b.it[i]['k']!='p' and not b.it[i]['lock']]; b.drop(I)
        with contextlib.redirect_stdout(io.StringIO()): r=b.push([n],tries=25,secs=30,price=price,dearz=99.)
        if not r and len(b.open(n))==1 and (best is None or ln(n)<best[0]): best=(ln(n),b.snap(),price)
    if best and best[0]<L0-3: b.back(best[1]); print(n,'%.1f -> %.1f mm'%(L0,best[0]),best[2])
    else: b.back(z); print(n,'%.1f stays'%L0,best and round(best[0],1))
b.save('../t/%s.ch.json'%sys.argv[3])
