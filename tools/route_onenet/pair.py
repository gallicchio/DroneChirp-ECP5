# pair.py: two legs laid as one wide line, then set apart: a coupled pair through finished copper, slow loose neighbours moved
from nudge import *
from shapely.geometry import MultiPoint
GEO={'F.Cu':(.2,.15),'B.Cu':(.2,.15),'In2.Cu':(.12,.15),'In5.Cu':(.12,.15),'In4.Cu':(.12,.15)}      # width and gap of a pair, gen/project.py's classes
def proute(b,P,N,starts,goals,geo=None,vd=(.45,.25),margin=8.,viacost=3.,lc=None,soft=None,dearz=3.,walls=(),block=(),log=True,plane_pen=True,vp=None):
    """starts, goals: [(layers, x, y)] of the pair's centre.  Returns [(layer, [points])], or None."""
    geo=geo or GEO; P,N=b.N(P),b.N(N); D,H=vd; pitch=vp or max(D+.2,H+.26); 
    X=starts+goals; r=lambda v:round(v/GRID)*GRID
    x0,x1,y0,y1=r(min(q[1] for q in X)-margin),r(max(q[1] for q in X)+margin),r(min(q[2] for q in X)-margin),r(max(q[2] for q in X)+margin); NX,NY=int((x1-x0)/GRID+1.5),int((y1-y0)/GRID+1.5)
    lc=dict(dict(zip(LAY,(1.,1.,2.5,1.,1.))),**(lc or {})); use=[l for l in LAY if l in geo]; L=['%.4f %.4f %g %d %d %d %g 0.12 0'%(x0,y0,GRID,NX,NY,len(LAY),viacost),' '.join('%g'%lc[l] for l in LAY)]
    flat=lambda g:' '.join('%.4f'%v for p in g.exterior.coords[:-1] for v in p); F=lambda v:' '.join('%.4f'%q for q in v)
    def put(k,m,a,bb,sf,v,n): L.append('%s %d %.4f %.4f %g %d %s'%(k,m,a,bb,sf,n,v))
    mask=lambda ls:sum(1<<j for j,l in enumerate(LAY) if l in ls)
    HW={l:(2*geo[l][0]+geo[l][1])/2+.012 for l in use}; ALL=sum(1<<j for j in range(len(LAY)))
    groups=collections.defaultdict(int)
    for l in use: groups[HW[l]]|=1<<LAY.index(l)
    dead=ALL&~mask(use)
    if dead: put('poly',dead,1,0,0,F([x0-1,y0-1,x1+1,y0-1,x1+1,y1+1,x0-1,y1+1]),8)
    VR=(pitch+D)/2; HR=(pitch+H)/2                                         # the two vias as one round thing
    def each(k,m,extra,vr,sf,v,n):
        one=False
        for hw,g in groups.items():
            if m&g: put(k,m&g,hw+extra,0 if one else vr,sf,v,n); one=True
        if not one and vr: put(k,0,0,vr,sf,v,n)
    for i in b.near((x0-1.5,y0-1.5,x1+1.5,y1+1.5)):
        q=b.it[i]; m=mask(q['ls']); c=max(b.cl(P,q['n']),.15 if q['n'] in (P,N) else 0)
        sf=soft[q['n']]*(2.5 if b.thin(q) else 1) if soft is not None and q['n'] not in (P,N) and b.mov(q) else 0
        if q['k']=='p':
            e=flat(q['g']); n=2*(len(q['g'].exterior.coords)-1); vr=max(VR+c,HR+.201)+.002
            if q['ls']: each('poly',m,c+.002,vr,0,e,n)
            if q['hole']: each('line',31,q['hole']/2+.201,q['hole']/2+max(HR+.251,VR+.201),0,F(list(q['u'])*2),4)
        elif q['k']=='v':
            each('line',31,max(q['w']/2+c,q['hole']/2+.202),max(q['w']/2+VR+c,q['hole']/2+VR+.201,q['w']/2+HR+.201),sf*1.5,F(q['xy']),4)
            if not sf: put('line',0,0,q['hole']/2+HR+.251,0,F(q['xy']),4)
        else: each('line',m,q['w']/2+c,max(q['w']/2+VR+c,q['w']/2+HR+.201),sf,F(q['xy']),4)
    bx=box(x0,y0,x1,y1)
    for e in b.edge:
        if e.intersects(bx): each('poly',31,.301,VR+.301,0,flat(e),2*(len(e.exterior.coords)-1))
    for t,v,ls,g in b.areas:
        if g.intersects(bx): each('poly',mask(ls) if t else 0,0,VR if v else 0,0,flat(g),2*(len(g.exterior.coords)-1))
    for n,ls,g,own in b.keep:
        if g.intersects(bx) and P not in own and N not in own and mask(ls):
            if n[0]=='b': put('dear',mask(ls),0,0,3.,flat(g),2*(len(g.exterior.coords)-1))
            elif b.voids: each('poly',mask(ls),.05,VR+.05,0,flat(g),2*(len(g.exterior.coords)-1))
    for ls,X0,Y0,X1,Y1 in walls: each('poly',mask(ls),0,0,0,F([X0,Y0,X1,Y0,X1,Y1,X0,Y1]),8)
    for ls,X0,Y0,X1,Y1,cost in block: put('dear',mask(ls),0,0,cost,F([X0,Y0,X1,Y0,X1,Y1,X0,Y1]),8)
    for n,l,g in b.zones:
        if n!='GND' and l in LAY and g.intersects(bx):
            q=g.simplify(.03).intersection(bx)
            for h in getattr(q,'geoms',[q]):
                if h.geom_type=='Polygon' and h.area>.02: put('dear',mask([l]),0,0,dearz,flat(h),2*(len(h.exterior.coords)-1))
    for k,S in (('from',starts),('to',goals)):
        for ls,x,y in S: put(k,mask(ls),0,0,0,F([x,y]),2)
    R=subprocess.run([HERE+'/maze'],input='\n'.join(L),capture_output=True,text=True).stdout.split('\n')
    if not R[0].startswith('cost'):
        if log: print('  pair %s: no way [%s]'%(short(P),R[0]))
        return None
    p=[(int(a),float(x),float(y)) for a,x,y in (q.split() for q in R[1:] if q)]; runs=[]
    for q in p:
        if not runs or runs[-1][0]!=LAY[q[0]]: runs.append((LAY[q[0]],[]))
        runs[-1][1].append(q[1:])
    out=[]
    for l,k in runs:
        k=[k[0]]+[m for a,m,d in zip(k,k[1:],k[2:]) if abs((m[0]-a[0])*(d[1]-m[1])-(m[1]-a[1])*(d[0]-m[0]))>1e-9]+([k[-1]] if len(k)>1 else []); out.append((l,k))
    if log: print('  pair %s: %.1f mm, %d via pairs'%(short(P),sum(math.dist(a,c) for l,k in out for a,c in zip(k,k[1:])),len(out)-1),[(l[:-3],[(round(x,2),round(y,2)) for x,y in k]) for l,k in out])
    return out
def offs(k,d):
    """The line k set off by d to its left (x right, y down: left of the way is +90 degrees on the screen's sense used here), mitred."""
    if len(k)<2: return list(k)
    U=[((c[0]-a[0])/math.dist(a,c),(c[1]-a[1])/math.dist(a,c)) for a,c in zip(k,k[1:])]; out=[]
    for i,p in enumerate(k):
        u=U[max(0,i-1)]; v=U[min(i,len(U)-1)]; n=(-(u[1]+v[1]),u[0]+v[0]); m=math.hypot(*n); n=(n[0]/m,n[1]/m); c=n[0]*-v[1]+n[1]*v[0]; out.append((p[0]+n[0]*d/c,p[1]+n[1]*d/c))
    return out
def realize(b,P,N,runs,side,geo=None,vd=(.45,.25),vp=None,ends=(None,None)):
    """Both legs of a found way.  side +1: P on the offset's plus side.  Returns ({'P':(first,last),'N':..}, items made)."""
    geo=geo or GEO; D,H=vd; pitch=vp or max(D+.2,H+.26); made=[]; E={}
    dirs=[(((k[1][0]-k[0][0]),(k[1][1]-k[0][1])),((k[-1][0]-k[-2][0]),(k[-1][1]-k[-2][1]))) if len(k)>1 else None for l,k in runs]
    uni=lambda v:(v[0]/math.hypot(*v),v[1]/math.hypot(*v))
    Vn=[]
    for i in range(len(runs)-1):
        a=uni(dirs[i][1]) if dirs[i] else uni(dirs[i+1][0]); c=uni(dirs[i+1][0]) if dirs[i+1] else a; s=(a[0]+c[0],a[1]+c[1])
        if math.hypot(*s)<.3: s=a
        s=uni(s); Vn.append((-s[1],s[0]))
    for nm,net,sg in (('P',P,side),('N',N,-side)):
        first=None
        for i,(l,k) in enumerate(runs):
            w,g=geo[l]; o=offs(k,sg*(w+g)/2) if len(k)>1 else []
            if i>0:
                c=k[0]; v=(c[0]+Vn[i-1][0]*sg*pitch/2,c[1]+Vn[i-1][1]*sg*pitch/2); made.append(b.via(net,v[0],v[1],D,H)); o=[v]+trim(o,v,0)
            if i<len(runs)-1:
                c=k[-1]; v=(c[0]+Vn[i][0]*sg*pitch/2,c[1]+Vn[i][1]*sg*pitch/2); o=trim(o,v,1)+[v]
            o=[q for j,q in enumerate(o) if j==0 or math.dist(q,o[j-1])>1e-4]
            made+=b.track(net,l,o,w)
            if first is None: first=(l,o[0])
            last=(l,o[-1])
        E[nm]=(first,last)
    return E,made
def trim(o,v,end):
    """Pulls the end that meets a via back by 0.3 mm so that the flare is not a right angle."""
    if len(o)<2: return o
    o=list(o); i,j=(-1,-2) if end else (0,1); L=math.dist(o[i],o[j]); t=min(.3,L*.45); o[i]=(o[i][0]+(o[j][0]-o[i][0])*t/L,o[i][1]+(o[j][1]-o[i][1])*t/L); return o
def clear(b,made,verbose=True):
    """What the new copper runs too near to: loose slow lines are lifted (their nets returned), the rest is told."""
    L=set(); hard=[]
    for i in made:
        for j in bad(b,i):
            if j in made: continue
            (L.add(j) if b.mov(b.it[j]) else hard.append((short(b.it[i]['n']),b.it[i]['k'],[round(v,2) for v in b.it[i]['xy'][:4]],short(b.it[j]['n']),b.it[j]['k'],[round(v,2) for v in b.it[j]['g'].bounds])))
    if hard and verbose: print('  HARD',hard[:8])
    return b.lift([j for j in L if j in b.it]),hard
def wipe(b,*nets):
    for n in nets:
        n=b.N(n); b.drop([i for i in list(b.byname[n]) if b.it[i]['k']!='p'])

def put_line(b,net,l,pts,w): return b.track(b.N(net),l,pts,w)
def gvia(b,x,y,D=.45,H=.25,R=1.0,r0=.0):
    """A ground via at or near (x, y), within R of it, where nothing stands (slow loose lines may)."""
    for hard in (0,1):
        for r in np.arange(r0,R,.08):
            for a in range(24 if r else 1):
                p=(round(x+r*math.cos(a*math.pi/12),3),round(y+r*math.sin(a*math.pi/12),3)); i=b.via('GND',*p,D,H); w=bad(b,i)
                if any(b.it[j]['k']=='p' for j in b.near(Point(p).buffer(D/2))): b.drop([i]); continue
                if not w: return p,set()
                if hard and all(b.mov(b.it[j]) for j in w): return p,b.lift(w)
                b.drop([i])
    return None,set()
PSMM={'F.Cu':5.92,'B.Cu':5.92,'In2.Cu':6.997,'In5.Cu':6.997,'In4.Cu':6.997}
def bump(b,net,partner,ps,c=.1,near=None,layers=None,push=True,maxn=5,sides=None,minseg=.9,within=None,amax=1.6,flat=None,amin=.12):
    """Adds ps of delay to a leg by square bumps with small chamfers on one of its straights, away from the partner leg.  Returns the nets lifted, or None."""
    net,partner=b.N(net),b.N(partner); segs=[i for i in b.byname[net] if b.it[i]['k']=='t' and math.dist(b.it[i]['xy'][:2],b.it[i]['xy'][2:])>=minseg]; best=None
    PG=[b.it[i] for i in b.byname[partner] if b.it[i]['k']!='p']
    for i in segs:
        q=b.it[i]; l=next(iter(q['ls'])); w=q['w']; A,B=q['xy'][:2],q['xy'][2:]; T=math.dist(A,B)
        if layers and l not in layers: continue
        ux,uy=(B[0]-A[0])/T,(B[1]-A[1])/T; add=ps/PSMM[l]; m=((A[0]+B[0])/2,(A[1]+B[1])/2)
        if near and within and Point(near).distance(LineString([A,B]))>within: continue
        pq=[g for g in PG if l in g['ls']]
        for n in range(1,maxn+1):
            cc=min(c,add/n/2.4*.8); a=(add/n+2.343*cc)/2; f=max(flat or 0,2*cc+.05,2.2*w+.12) 
            if a>amax or a<amin: continue
            span=n*f+(n-1)*f
            if span>T-.1: break
            for sg in (sides or (1,-1)):
                nx,ny=-uy*sg,ux*sg
                for t0 in np.arange(.05,T-span-.049,.1):
                    pts=[A]
                    for k in range(n):
                        s=t0+k*2*f; P_=lambda t,h:(A[0]+ux*t+nx*h,A[1]+uy*t+ny*h)
                        pts+=[P_(s-0,0) if cc<=0 else P_(s-cc if s-cc>0 else 0,0),P_(s,cc),P_(s,a-cc),P_(s+cc,a),P_(s+f-cc,a),P_(s+f,a-cc),P_(s+f,cc),P_(s+f+cc,0)]
                    pts.append(B); pts=[p for j,p in enumerate(pts) if j==0 or math.dist(p,pts[j-1])>1e-6]
                    if math.dist(pts[-2],A)>T+1e-6: continue
                    G=LineString(pts).buffer(w/2,quad_segs=4); fake=dict(k='t',n=net,xy=[*A,*B],w=w,hole=0,ls=q['ls'],g=G)
                    b.it[-1]=fake; bd_=[j for j in bad(b,-1) if j!=i]; del b.it[-1]
                    if any(not b.mov(b.it[j]) for j in bd_) or bd_ and not push: continue
                    # keeps clear of the leg's own other copper
                    own=[b.it[j]['g'] for j in b.byname[net] if j!=i and j in b.it and b.it[j]['ls']&q['ls'] and b.it[j]['k']!='p']
                    mid=LineString(pts[2:-2]).buffer(w/2) if len(pts)>4 else G
                    if any(g.distance(mid)<.15 and g.distance(Point(A))>.01 and g.distance(Point(B))>.01 for g in own): continue
                    if any(t.distance(mid)<.05 for t in [g for v,ls,g in [(v,ls,g) for t_,v,ls,g in b.areas if t_ and l in ls]]) or any(p.distance(mid)<.05 for nn,ls,p,o in b.keep if l in ls and net not in o and nn[0]!='b'): continue
                    cost=.8*n+1.5*len({b.it[j]['n'] for j in bd_})+.3*a+(math.dist(near,P_(t0,0))*.15 if near else 0)
                    if best is None or cost<best[0]: best=(cost,i,l,w,pts,bd_,n,a,sg)
    if not best: print('  no room for a bump on',short(net)); return None
    _,i,l,w,pts,bd_,n,a,sg=best; b.drop([i]); L=b.lift([j for j in bd_ if j in b.it]) if bd_ else set(); b.track(net,l,pts,w); print('  bump on %s %s: %d of %.2f mm at (%.2f, %.2f), %.1f ps, lifts %s'%(short(net),l,n,a,*pts[1],ps,{short(x) for x in L})); return L
def bumps(b,net,partner,ps,**kw):
    """bump() in one piece, else in two, three ... pieces on whatever straights have room."""
    for k in (1,2,3,4,5,6,8,10):
        if ps/k<2.0 and k>1: break
        z=b.snap(); L=set(); ok=True
        for _ in range(k):
            r=bump(b,net,partner,ps/k,**kw)
            if r is None: ok=False; break
            L|=r
        if ok: return L
        b.back(z)
    return None
def trap(b,net,partner,ps,near=None,within=None,minseg=.8,layers=None,flat=.3,push=False):
    """A small addition: one flat hump with 45 degree sides on a straight, away from the partner."""
    net,partner=b.N(net),b.N(partner); best=None
    for i in [i for i in b.byname[net] if b.it[i]['k']=='t']:
        q=b.it[i]; l=next(iter(q['ls'])); w=q['w']; A,B=q['xy'][:2],q['xy'][2:]; T=math.dist(A,B); a=ps/PSMM[l]/.8284; span=2*a+flat
        if T<max(minseg,span+.2) or layers and l not in layers or near and within and Point(near).distance(LineString([A,B]))>within: continue
        ux,uy=(B[0]-A[0])/T,(B[1]-A[1])/T
        for sg in (1,-1):
            nx,ny=-uy*sg,ux*sg; P_=lambda t,h:(A[0]+ux*t+nx*h,A[1]+uy*t+ny*h)
            for t0 in np.arange(.1,T-span-.09,.1):
                pts=[A,P_(t0,0),P_(t0+a,a),P_(t0+a+flat,a),P_(t0+span,0),B]; b.it[-1]=dict(k='t',n=net,xy=[*A,*B],w=w,hole=0,ls=q['ls'],g=LineString(pts).buffer(w/2,quad_segs=4)); bd_=[j for j in bad(b,-1) if j!=i]; mid=LineString(pts[1:-1]).buffer(w/2); del b.it[-1]
                if any(not b.mov(b.it[j]) for j in bd_) or bd_ and not push: continue
                if any(b.it[j]['g'].distance(mid)<.12 for j in b.byname[net] if j!=i and j in b.it and b.it[j]['ls']&q['ls'] and b.it[j]['g'].distance(Point(A))>.01 and b.it[j]['g'].distance(Point(B))>.01): continue
                c=len(bd_)+(math.dist(near,pts[1])*.1 if near else 0)
                if best is None or c<best[0]: best=(c,i,l,w,pts,bd_,a)
    if not best: print('  no room for a hump on',short(net)); return None
    _,i,l,w,pts,bd_,a=best; b.drop([i]); L=b.lift([j for j in bd_ if j in b.it]) if bd_ else set(); b.track(net,l,pts,w); print('  hump on %s %s: %.2f mm at (%.2f, %.2f), %.1f ps'%(short(net),l,a,*pts[1],ps)); return L
