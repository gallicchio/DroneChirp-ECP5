# stitch3.py NAME CH OUT [secs]: a ground via within reach of every fast via, every HS via that changes its reference and every ground pad; slow loose neighbours are moved for it
import sys,time,re; from targets import *
b=load(*sys.argv[1:3]); b.zones=Board('../t/%s.json'%sys.argv[6]).zones if len(sys.argv)>6 else b.zones; F=fastnets(b); SECS=float(sys.argv[4]) if len(sys.argv)>4 else 900; T0=time.time()
b.fixed=set(F)|{b.N('TP_REF')}|{n for n in b.byname if b.cls.get(n)=='MDI' or re.search(r'_FB|FB_PG|_SW$|XI$|XO$|OSC',n)}; b.thin=lambda q:False
KIND=sys.argv[5].split(',') if len(sys.argv)>5 else ['fast','HS','pad']
O=[o for o in find(b,F) if o[0] in KIND]; print(collections.Counter(o[0] for o in O),flush=True)
P=lambda o:o[2] if o[0]=='pad' else Point(o[2])
hot=[b.it[i]['xy'][:2] for i in b.it if b.it[i]['k']=='v' and (b.it[i]['n'] in F or b.cls.get(b.it[i]['n']) in ('RF','DIFF'))]; HT=STRtree([Point(h) for h in hot])
PLZ=[[g for n,l,g in b.zones if n=='GND' and l==k] for k in ('In1.Cu','In3.Cu','In6.Cu')]; PLT=[STRtree(z) for z in PLZ]
ANY=[g for n,l,g in b.zones if n=='GND']; ANYL=[l for n,l,g in b.zones if n=='GND']; ANYT=STRtree(ANY)
def joined(x,y):
    """Its place lies in the ground fill of all three planes; a plane cut there by design (none within 0.7 mm) does not count, but two layers of ground must meet it."""
    p=Point(x,y); return all(len(t.query(p,predicate='dwithin',distance=.2)) or not len(t.query(p,predicate='dwithin',distance=.7)) for t in PLT) and len({ANYL[int(k)] for k in ANYT.query(p,predicate='dwithin',distance=.2)})>1
def cands(o,skip,step=.1):
    p=P(o); x0,y0,x1,y1=p.bounds; R=o[3]-.03; near_=[q for q in O if P(q).distance(p)<3.2]; out=[]
    for x in np.arange(round((x0-R)/step)*step,x1+R+.01,step):
        for y in np.arange(round((y0-R)/step)*step,y1+R+.01,step):
            q=Point(x,y); d=q.distance(p)
            if d>R or o[0]=='fast' and d<.44 or (round(x,2),round(y,2)) in skip: continue
            h=HT.nearest(q)
            dh=HT.geometries[h].distance(q)
            if dh<.44: continue
            cure=sum(P(t).distance(q)<=t[3]-.03 for t in near_)
            if not joined(x,y): continue
            for D,H,pen in ((.45,.25,0),(.35,.2,.3),(.3,.15,.7)):
                if dh+D/2<.6: continue                                 # its pad must reach over the fast via's hole in the planes (0.43) by 0.15
                i=b.add('v','GND',b.layers,[x,y,x,y],D,H,False,None); w=bad(b,i); pads=[j for j in b.near(b.it[i]['g']) if b.it[j]['k']=='p' and b.it[j]['n'][:1]!='#' and b.it[j]['g'].distance(b.it[i]['g'])<.01]; b.byname['GND'].remove(i); del b.it[i]
                if any(not b.mov(b.it[j]) for j in w): continue
                N={b.it[j]['n'] for j in w}; c=len(N)+.25*len(w)+sum(b.it[j]['k']=='v' for j in w)+pen-.9*(cure-1)+.4*len(pads); out.append((c,round(x,2),round(y,2),D,H,w))
                if not w: break
    return sorted(out,key=lambda c:c[0])
done=0; t9=time.time()
for rnd,step,fst in ((1,.1,.2),(2,.05,.151),(3,.03,.151)):
    left=[]; O=[o for o in find(b,F) if o[0] in KIND]; print('ROUND',rnd,collections.Counter(o[0] for o in O),flush=True)
    while O and time.time()-T0<SECS:
        b.fast=fst; o=O.pop(0); C=cands(o,set(),step)
        if not C: left.append((o,'fixed copper everywhere')); print('LEFT',o[0],o[1],[round(v,1) for v in P(o).centroid.coords[0]],'%.2f'%o[4],'no place'); continue
        ok=False; used=[]
        for c in C:
            if any(math.dist(c[1:3],u)<.25 for u in used): continue
            if len(used)>=4 or time.time()-T0>SECS: break
            used.append(c[1:3]); z=b.snap(); L=b.lift([j for j in c[5] if j in b.it]) if c[5] else set(); b.via('GND',*c[1:5]); 
            import io,contextlib
            with contextlib.redirect_stdout(io.StringIO()): r=b.push(sorted(L),tries=25,secs=25,dearz=99.) if L else []
            if not r: ok=True; break
            b.back(z)
        print('%4.0f s'%(time.time()-T0),'ok  ' if ok else 'LEFT',o[0],o[1],[round(v,1) for v in P(o).centroid.coords[0]],'%.2f'%o[4],c[1:5] if ok else '%d tried'%len(used),'moved %s'%{short(n) for n in L} if ok and L else '',flush=True)
        if ok: done+=1; q=Point(c[1:3]); O=[t for t in O if P(t).distance(q)>t[3]]
        else: left.append((o,'the lines moved for it find no other way'))
        if done%10==0: b.save('../t/%s.ch.json'%sys.argv[3],quiet=True)

O2=find(b,F); print('now',collections.Counter(o[0] for o in O2),'given',done,'left',len(left)); [print('   ',o[0],o[1],[round(v,2) for v in P(o).centroid.coords[0]],'%.2f'%o[4]) for o in O2]
b.save('../t/%s.ch.json'%sys.argv[3])
