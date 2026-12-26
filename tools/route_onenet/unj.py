# unj.py IN DUMP OUT [secs]: a ground via in reach that is joined to the ground fill of every layer (tools/launch_check.py _unjoined_layers) for each fast via, on the pours of DUMP
import time,io,contextlib; from clean import *; from shapely.prepared import prep
b=load(os.environ.get('BASE','i7'),sys.argv[1]); f=Board('../t/%s.json'%sys.argv[2]); b.zones=f.zones; F=fastnets(b); SECS=float(sys.argv[4]) if len(sys.argv)>4 else 600; T0=time.time()
b.fixed=set(F)|{b.N('TP_REF')}|{n for n in b.byname if b.cls.get(n)=='MDI' or __import__('re').search(r'_FB|FB_PG|_SW$|XI$|XO$|OSC',n)}; b.thin=lambda q:False
class Fill:
    """All rings of a layer's pours of one kind, binned by y: inside by the even-odd rule (the pours of a layer do not overlap)"""
    def __init__(s,G):
        E=[]
        for g in G:
            for r in [g.exterior,*g.interiors]:
                c=np.asarray(r.coords); E.append(np.c_[c[:-1],c[1:]])
        E=np.vstack(E) if E else np.zeros((0,4)); s.b={}
        lo=np.floor(np.minimum(E[:,1],E[:,3])/.5).astype(int); hi=np.floor(np.maximum(E[:,1],E[:,3])/.5).astype(int); d=collections.defaultdict(list)
        for k,(p,q) in enumerate(zip(lo,hi)):
            for t in range(p,q+1): d[t].append(k)
        s.b={t:E[k] for t,k in d.items()}
    def covers(s,x,y):
        e=s.b.get(int(math.floor(y/.5)))
        if e is None: return False
        m=(e[:,1]>y)!=(e[:,3]>y); e=e[m]
        return bool((x<e[:,0]+(y-e[:,1])*(e[:,2]-e[:,0])/(e[:,3]-e[:,1])).sum()%2)
Z=collections.defaultdict(list); O=collections.defaultdict(list); [(Z if n=='GND' else O)[l].append(g) for n,l,g in b.zones]
Q={l:Fill(v) for l,v in Z.items()}; OQ={l:Fill(v) for l,v in O.items()}
cov=lambda l,x,y:Q[l].covers(x,y)
RING=[(R*math.cos(a),R*math.sin(a)) for R in (1.,1.3) for a in [k*math.pi/8 for k in range(16)]]
memo={}
def unj(x,y,r):
    out=[]
    for l in sorted(Z):
        k=(l,round(x,1),round(y,1))
        if k not in memo: memo[k]=any(cov(l,x+a,y+c) for a,c in RING)
        if not memo[k]: continue
        rr=max(0.,r-.15)
        if any(cov(l,x+rr*a,y+rr*c) for a,c in [(0,0)]+RING[:16]): continue
        if l in OQ and OQ[l].covers(x,y): continue
        out.append(l)
    return out
WT={'In1.Cu':10,'In3.Cu':10,'In6.Cu':10,'In4.Cu':1,'In2.Cu':1,'In5.Cu':1,'F.Cu':1,'B.Cu':1}; score=lambda u:sum(WT[l] for l in u)
hot=[i for i in b.it if b.it[i]['k']=='v' and b.it[i]['n']!='GND' and (b.it[i]['n'] in F or 'INJ' in b.it[i]['n'])]
def state(i,G=None):
    x,y=b.it[i]['xy'][:2]; V=[b.it[j] for j in b.near(Point(x,y).buffer(1.05)) if b.it[j]['n']=='GND' and b.it[j]['k']=='v' and math.dist(b.it[j]['xy'][:2],(x,y))<=1.0]
    U=[unj(*q['xy'][:2],q['w']/2) for q in V]; return min(U,key=score) if U else None
W=[(i,state(i)) for i in hot]; W=[(i,s) for i,s in W if s is None or s]; print(len(hot),'fast vias;',sum(s is None for _,s in W),'with none in reach;',sum(s is not None for _,s in W),'unjoined'); W.sort(key=lambda w:-(100 if w[1] is None else score(w[1])))
for i,_ in W:
    if time.time()-T0>SECS: break
    s=state(i); s0=100 if s is None else score(s)
    if s0==0: continue
    x,y=b.it[i]['xy'][:2]; C=[]; b.fast=.151
    for a in np.arange(math.ceil((x-.98)/.05)*.05,x+.98,.05):
        for c in np.arange(math.ceil((y-.98)/.05)*.05,y+.98,.05):
            if math.dist((a,c),(x,y))>.98: continue
            for D,H in ((.45,.25),(.35,.2),(.3,.15)):
                u=score(unj(a,c,D/2))
                if u>=s0: continue
                v=b.add('v','GND',b.layers,[a,c,a,c],D,H,False,None); w=bad(b,v); b.byname['GND'].remove(v); del b.it[v]
                if any(not b.mov(b.it[j]) for j in w): continue
                C.append((u*3+len({b.it[j]['n'] for j in w})+.25*len(w)+(.45-D)*3,round(a,3),round(c,3),D,H,w,u)); break
    C.sort(key=lambda t:t[0]); used=[]; ok=False
    for c in C:
        if len(used)>4: break
        if any(math.dist(c[1:3],u)<.2 for u in used): continue
        used.append(c[1:3]); z=b.snap(); L=b.lift([j for j in c[5] if j in b.it]) if c[5] else set(); b.via('GND',*c[1:5])
        with contextlib.redirect_stdout(io.StringIO()): r=b.push(sorted(L),tries=25,secs=25,dearz=99.) if L else []
        if not r: ok=True; break
        b.back(z)
    print(short(b.it[i]['n']),(round(x,2),round(y,2)),'was',s,'->',(c[1:5],unj(*c[1:3],c[3]/2),{short(n) for n in L}) if ok else 'no better place (%d)'%len(C),flush=True)
W=[(short(b.it[i]['n']),tuple(round(v,2) for v in b.it[i]['xy'][:2]),state(i)) for i in hot]; W=[w for w in W if w[2] is None or w[2]]; print('left',len(W),*W,sep='\n  ')
b.save('../t/%s.ch.json'%sys.argv[3])
