# addr.py NAME CH OUT PLACE.json: places for the resistors to ground of 2026-12-24, their joints; writes the copper changes and the places
import sys; from nudge import *
from shapely import affinity
name,ch,out,plc=sys.argv[1:5]; b=load(name,ch); C=[(r,s,Polygon(p)) for r,s,p in json.load(open('../t/crt.json')) if len(p)>2]
WANT=[('R268','Net-(T201-Secondary_Dot)',(42.4,160.6),1.6,.8),('R368','Net-(T301-Secondary_Dot)',(94.4,160.6),1.6,.8),('R1446','MON_RFC',(70.25,225.2),3.5,0),
      ('R147','PLL_SYNC',(69.75,176.0),7,0),('R148','PLL_SYSREFREQ',(68.75,168.0),7,0),('R145','SPI_SCK',(74.5,171.75),7,0),('R146','SPI_MOSI',(74.5,171.25),7,0)]
OFF={0:(1,0),90:(0,-1),180:(-1,0),270:(0,1)}; places={}
for ref,net,(cx,cy),R,rf in WANT:
    N=b.N(net); best=None; side=['F'] if rf else ['F','B']
    pts=[(b.it[i]['ls'],b.it[i]['g']) for i in b.byname[N]]
    for sd in side:
        L='F.Cu' if sd=='F' else 'B.Cu'; near=union_all([g for l,g in pts if L in l]); far=union_all([g for l,g in pts])
        crt=[g for r,s,g in C if s==sd and g.distance(Point(cx,cy))<R+3]; T=STRtree(crt)
        for a in OFF:
            for x in np.arange(cx-R,cx+R+.01,.05 if rf else .2):
                for y in np.arange(cy-R,cy+R+.01,.05 if rf else .2):
                    q=affinity.rotate(box(-.975,-.515,.975,.515),a); q=affinity.translate(q,x,y)
                    if len(T.query(q,predicate='intersects')): continue
                    ux,uy=OFF[a]; p1=box(-.27,-.32,.27,.32); p1=affinity.translate(affinity.rotate(p1,a),x-.51*ux,y-.51*uy); p2=affinity.translate(affinity.rotate(box(-.27,-.32,.27,.32),a),x+.51*ux,y+.51*uy)
                    if rf and p1.distance(near)>rf: continue
                    hit=set(); ok=True
                    for g,n in ((p1,N),(p2,'GND')):
                        for j in b.near(g.buffer(.35)):
                            r=b.it[j]; d=g.distance(r['g'])
                            if r['k']=='v' and (d<.05 if r['n']==n else d<b.cl(n,r['n'])): 
                                if r['n']!=n and b.mov(r): hit.add(j)
                                else: ok=False; break
                            elif r['n']!=n and L in r['ls'] and d<b.cl(n,r['n']):
                                if b.mov(r): hit.add(j)
                                else: ok=False; break
                            elif r['k']=='p' and r['hole'] and d<.3: ok=False; break
                        if not ok: break
                    if not ok: continue
                    if any(L in ls and g.intersects(q) and N not in own for _,ls,g,own in b.keep): continue
                    if any(L in ls and g.intersects(q) for t,v,ls,g in b.areas if t): continue
                    c=p1.distance(near)+min(4,3*len(hit))+(0 if rf else .1*(sd=='B'))+.02*math.hypot(x-cx,y-cy)+.5*max(0,p1.distance(far)-.01>0)*0
                    if best is None or c<best[0]: best=(c,sd,a,x,y,p1,p2,hit,L)
    if best is None: print('NO PLACE',ref,net,flush=True); continue
    c,sd,a,x,y,p1,p2,hit,L=best; b.drop([]) ; nets={b.it[j]['n'] for j in hit}; b.lift(hit) if hit else None
    # KiCad: Flip left-right, then the orientation; pad 1 of a flipped 0402 stands where the angle puts it, found again by addfp.py
    places[ref]=dict(net=net,side=sd,x=round(float(x),3),y=round(float(y),3),pad1=[round(v,3) for v in p1.centroid.coords[0]],pad2=[round(v,3) for v in p2.centroid.coords[0]])
    for g,n,k in ((p1,N,'1'),(p2,'GND','2')): i=b.add('p',n,[L],[list(q) for q in g.exterior.coords[:-1]],ref+'.'+k,0,True,g.centroid.coords[0]); b._note(i); b.new.remove(i)
    C.append((ref,sd,affinity.translate(affinity.rotate(box(-.975,-.515,.975,.515),a),x,y)))
    print(ref,net,sd,a,'%.2f %.2f'%(x,y),'cost %.2f'%c,'lifts',[short(n) for n in nets],flush=True)
for ref,p in places.items():
    N=b.N(p['net']); O=b.open(N)
    if len(O)>1: print(p['net'],'joined',b.join(N,w=.25 if 'Secondary' in N else .127,margin=6,**(dict(soft=collections.defaultdict(lambda:4.)) if 'Secondary' in N else {}))); [b.lift(v) for v in b.clash(N,b.made).values()]; 
O=[q for q in list(b.byname) if q and q!='GND' and short(q) not in ('C_SW','B5_SW','H5_SW') and len(b.open(q))>1]; print('open',[short(q) for q in O]); print('left',b.push(O,tries=500,secs=150))
for ref,p in places.items():                                          # the ground pad gets a via of its own beside it
    i=next(i for i in b.byname['GND'] if b.it[i]['w']==ref+'.2'); g=b.it[i]['g']; x,y=b.it[i]['u']; L=list(b.it[i]['ls'])[0]; best=None
    for r in np.arange(.4,1.6,.05):
        for k in range(24):
            X,Y=x+r*math.cos(k*math.pi/12),y+r*math.sin(k*math.pi/12); v=b.add('v','GND',b.layers,[X,Y,X,Y],.35,.2,False,None); t=b.add('t','GND',[L],[x,y,X,Y],.2,0,False,None)
            w=bad(b,v)+bad(b,t); pad=any(b.it[j]['k']=='p' and b.it[j]['g'].distance(Point(X,Y))<.18 for j in b.near(Point(X,Y).buffer(.2)))
            for q in (v,t): b.byname['GND'].remove(q); del b.it[q]
            if not w and not pad and not any(vv and set(ls)&{L} and gg.distance(Point(X,Y))<.2 for tt,vv,ls,gg in b.areas): best=(X,Y); break
        if best: break
    print(ref,'ground via',best and '%.2f %.2f'%best)
    if best: b.via('GND',*best); b.track('GND',L,[(x,y),best],.2)
json.dump(places,open(plc,'w'),indent=1); b.save('../t/%s.ch.json'%out)
