# addc.py NAME OUT PLACE.json: C1301, C1302 and C1333 to their pins; FT_PROGRAMN from pin 21 to pin 24 of the FT2232H
import sys; from nudge import *
from shapely import affinity
name,out,plc=sys.argv[1:4]; b=Board('../t/%s.json'%name); C=[(r,s,Polygon(p)) for r,s,p in json.load(open('../t/crt.json')) if len(p)>2]
short_=short; OFF={0:(1,0),90:(0,-1),180:(-1,0),270:(0,1)}; places={}
def pad(n): return next(i for i,q in b.it.items() if q['k']=='p' and q['w']==n)
MOVE=[('C1301','U1301.2'),('C1302','U1301.12'),('C1333','U1305.1')]
for ref,pin in MOVE:
    i1,i2=pad(ref+'.1'),pad(ref+'.2'); N=b.it[i1]['n']; ox,oy=b.it[i1]['u']; bx=[q for q in (b.it[i1]['g'],b.it[i2]['g'])]
    old=[j for i in (i1,i2) for j in b.near(b.it[i]['g']) if b.it[j]['k']!='p' and b.it[j]['n']==b.it[i]['n'] and b.it[j]['g'].distance(Point(b.it[i]['u']))<.02 and b.it[j]['w']<.31]
    C=[c for c in C if c[0]!=ref]; px,py=b.it[pad(pin)]['u']; pg=b.it[pad(pin)]['g']; best=None
    for g,q in ((i1,0),(i2,0)): b.byname[b.it[g]['n']].remove(g); del b.it[g]
    b.tree=None
    for sd in 'FB':
        L='F.Cu' if sd=='F' else 'B.Cu'; crt=[g for r,s,g in C if s==sd and g.distance(Point(px,py))<10]; T=STRtree(crt)
        for a in OFF:
            for x in np.arange(px-5,px+5.01,.1):
                for y in np.arange(py-5,py+5.01,.1):
                    q=affinity.translate(affinity.rotate(box(-.915,-.465,.915,.465),a),x,y)
                    if len(T.query(q,predicate='intersects')): continue
                    ux,uy=OFF[a]; R=affinity.rotate(box(-.28,-.31,.28,.31),a); p1=affinity.translate(R,x-.48*ux,y-.48*uy); p2=affinity.translate(R,x+.48*ux,y+.48*uy); hit=set(); ok=True
                    c0=p1.distance(pg)+(1.2 if sd=='B' else 0)
                    if best and c0>=best[0]: continue
                    for g,n in ((p1,N),(p2,'GND')):
                        for j in b.near(g.buffer(.35)):
                            r=b.it[j]; d=g.distance(r['g'])
                            if r['k']=='v':
                                if r['n']==n and d>=.05 or r['n']!=n and d>=b.cl(n,r['n']): continue
                            elif r['n']==n or L not in r['ls'] or d>=b.cl(n,r['n']):
                                if not (r['k']=='p' and r['hole'] and d<.3): continue
                            if r['n']!=n and b.mov(r): hit.add(j)
                            else: ok=False; break
                        if not ok: break
                    if not ok or any(L in ls and g.intersects(q) for t,v,ls,g in b.areas if t): continue
                    c=c0+1.5*len(hit)
                    if best is None or c<best[0]: best=(c,sd,a,x,y,p1,p2,hit,L)
    c,sd,a,x,y,p1,p2,hit,L=best; b.drop([j for j in old if j in b.it]); nets={b.it[j]['n'] for j in hit}; b.lift(hit) if hit else None
    places[ref]=dict(net=N,side=sd,x=round(float(x),3),y=round(float(y),3),pad1=[round(v,3) for v in p1.centroid.coords[0]],pad2=[round(v,3) for v in p2.centroid.coords[0]])
    for g,n,k in ((p1,N,'1'),(p2,'GND','2')): b.add('p',n,[L],[list(q) for q in g.exterior.coords[:-1]],ref+'.'+k,0,True,g.centroid.coords[0])
    b.tree=None; C.append((ref,sd,affinity.translate(affinity.rotate(box(-.915,-.465,.915,.465),a),x,y)))
    print(ref,short(N),sd,a,'%.2f %.2f'%(x,y),'from its pin %.2f mm (was %.1f)'%(p1.distance(pg),math.dist((ox,oy),(px,py))),'old copper off',len(old),'lifts',[short(n) for n in nets],flush=True)
    for w in (.25,.2,.15):
        if b.join(N,w=w,via=(.45,.25),margin=4,only=[pad(ref+'.1')],soft=collections.defaultdict(lambda:4.)): break
    for v in b.clash(N,b.made).values(): b.lift(v)
    x0,y0=b.it[pad(ref+'.2')]['u']; got=None
    for D,H,m in ((.45,.25,0),(.35,.2,0),(.35,.2,1),(.3,.15,1)):          # m: loose slow lines may be lifted
        for r in np.arange(.4,2.2,.05):
            for k in range(36):
                X,Y=x0+r*math.cos(k*math.pi/18),y0+r*math.sin(k*math.pi/18); v=b.add('v','GND',b.layers,[X,Y,X,Y],D,H,False,None); t=b.add('t','GND',[L],[x0,y0,X,Y],.2,0,False,None)
                w=bad(b,v)+bad(b,t); on=any(b.it[j]['k']=='p' and b.it[j]['g'].distance(Point(X,Y))<D/2 for j in b.near(Point(X,Y).buffer(.3)))
                for q in (v,t): b.byname['GND'].remove(q); del b.it[q]
                if (not w or m and len(w)<4 and all(b.mov(b.it[j]) for j in w)) and not on and not any(vv and gg.distance(Point(X,Y))<D/2 for tt,vv,ls,gg in b.areas): got=(X,Y,D,H,w); break
            if got: break
        if got: break
    print('   ground via',got and '%.2f %.2f %g'%got[:3],'lifts',[short(b.it[j]['n']) for j in got[4]] if got else '')
    if got: b.lift(got[4]) if got[4] else None; b.via('GND',*got[:4]); b.track('GND',L,[(x0,y0),got[:2]],.2)
F=b.N('FT_PROGRAMN'); p21=b.it[pad('U1202.21')]['g']; dead=[j for j in b.near(p21.buffer(.2)) if b.it[j]['n']==F and b.it[j]['k']!='p']; b.drop(dead); b.prune(F)
if any(b.it[j]['n']==F and b.it[j]['k']!='p' for j in b.byname[F] if j in b.it): b.drop([j for j in b.byname[F] if b.it[j]['k']!='p'])
O=[q for q in list(b.byname) if q and q!='GND' and short(q) not in ('C_SW','B5_SW','H5_SW') and len(b.open(q))>1]; print('open',[short(q) for q in O]); print('left',b.push(O,tries=500,secs=200))
json.dump(places,open('../t/'+plc,'w'),indent=1); b.save('../t/%s.ch.json'%out)
