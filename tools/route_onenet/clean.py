# clean.py: loose ends off, as KiCad counts them (connectivity_data.cpp TestTrackEndpointDangling), and pieces without a pad; nothing that carries a net
from targets import *; from shapely.prepared import prep
def ends(r,p):
    return min(math.dist(r['xy'][:2],p),math.dist(r['xy'][2:],p)) if r['k']=='t' else math.dist(r['xy'][:2],p) if r['k']=='v' else math.dist(r['u'],p)
def dang(b,nets=None):
    out=[]
    for n in nets or list(b.byname):
        if n[:1]=='#' or not n: continue
        I=[i for i in b.byname[n] if i in b.it]
        if not I: continue
        T=STRtree([b.it[i]['g'] for i in I]); Z=[(l,prep(g),g) for m,l,g in b.zones if m==n]
        for i in I:
            q=b.it[i]
            if q['k']=='p': continue
            if q['k']=='v':
                ls=set()
                for j in T.query(q['g'],predicate='intersects'):
                    r=b.it[I[int(j)]]
                    if I[int(j)]!=i and r['k']!='v': ls|=r['ls']
                for l,_,g in Z:
                    if l not in ls and g.distance(Point(q['xy'][:2]))<(.2 if n=='GND' else q['w']/2+.02): ls.add(l)
                if len(ls)<2: out.append(i)
                continue
            a,e=q['xy'][:2],q['xy'][2:]; A=Point(a); E=Point(e); h=[0,0]; w=q['w']/2
            for j in T.query(q['g'],predicate='intersects'):
                r=b.it[I[int(j)]]
                if I[int(j)]==i or not r['ls']&q['ls']: continue
                s,t=r['g'].distance(A)<=w,r['g'].distance(E)<=w
                if s and t:
                    if ends(r,a)<ends(r,e): t=False
                    else: s=False
                h[0]+=s; h[1]+=t
            if not all(h):
                for l,p,g in Z:
                    if l in q['ls']: h[0]+=g.distance(A)<=w; h[1]+=g.distance(E)<=w
            if not all(h): out.append(i)
    return out
def clean(b,skip=(),log=True):
    N=[n for n in b.byname if n and n[:1]!='#']; off=collections.Counter(); keep=set()
    for n in N:                                                       # pieces that reach no pad
        if n=='GND' or n in skip: continue
        P=b.pieces(n)
        if len(P)>1 and any(b.it[i]['k']=='p' for p in P for i in p):
            for p in P:
                if not any(b.it[i]['k']=='p' for i in p): off[short(n)]+=len(p); b.drop(p)
    for n in N:
        while True:
            hit=False
            for i in dang(b,[n]):
                if i not in b.it or i in keep: continue
                if n in skip: keep.add(i); continue
                if n=='GND': b.drop([i]); off['GND']+=1; hit=True; continue
                before=len(b.open(n)); q=b.it[i]; u=len(b.gone); was=i in b.new; b.drop([i])
                if len(b.open(n))>before:                             # it carries the net: back
                    b.it[i]=q; b.byname[n].append(i); del b.gone[u:]; b.new+=[i]*was; keep.add(i); continue
                off[short(n)]+=1; hit=True
            if not hit: break
    b.tree=None
    if log: print('loose ends off:',sum(off.values()),dict(off)); print('kept, for they carry:',[(short(b.it[i]['n']),b.it[i]['k'],sorted(l[:-3] for l in b.it[i]['ls']) if b.it[i]['k']=='t' else '',b.it[i]['w'],[round(v,3) for v in b.it[i]['xy']]) for i in keep if i in b.it])
    return keep
def trim(b,keep):
    """A track that carries its net from somewhere along its length: cut back to its outermost joints."""
    for i in keep:
        if i not in b.it or b.it[i]['k']!='t': continue
        q=b.it[i]; L=LineString([q['xy'][:2],q['xy'][2:]]); t=[]
        for j in b.near(q['g']):
            r=b.it[j]
            if j==i or r['n']!=q['n'] or not r['ls']&q['ls'] or not r['g'].intersects(q['g']): continue
            P=[Point(r['xy'][:2]),Point(r['xy'][2:])] if r['k']=='t' else [Point(r['xy'][:2] if r['k']=='v' else r['u'])]
            on=[p for p in P if L.distance(p)<=q['w']/2+.001]
            if on: t+=[L.project(p) for p in on]
            else:
                c=L.intersection(LineString([r['xy'][:2],r['xy'][2:]]) if r['k']=='t' else r['g'])
                t.append(L.project(c.centroid if not c.is_empty else P[0]))
        if len(t)<2 or max(t)-min(t)<.02: print('not trimmed',short(q['n']),q['xy'],t); continue
        a,e=L.interpolate(min(t)),L.interpolate(max(t)); n=q['n']; l=next(iter(q['ls'])); w=q['w']; b.drop([i]); b.lay(n,l,[a.x,a.y,e.x,e.y],w); print('trimmed',short(n),'%.2f to %.2f mm'%(L.length,max(t)-min(t)))
if __name__=='__main__':
    b=load(*sys.argv[1:3]); b.zones=Board('../t/%s.json'%sys.argv[4]).zones if len(sys.argv)>4 else b.zones; F=fastnets(b); D=dang(b); print(len(D),'loose',collections.Counter(b.it[i]['k'] for i in D)); trim(b,clean(b))
    if len(sys.argv)>3: b.save('../t/%s.ch.json'%sys.argv[3])
