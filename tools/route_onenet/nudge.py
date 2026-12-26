# nudge.py NAME CH OUT: small faults that no lifting cures: supply vias shifted by a few hundredths, dead vias off, ground islands tied down
import sys; sys.path.insert(0,'.'); from one import *
def load(n,ch):
    """t/NAME.json with a changes file on it (what apply1.py would make)."""
    b=Board('../t/%s.json'%n); d=json.load(open('../t/%s.ch.json'%ch)); g=set(d['gone']); b.drop([i for i,q in b.it.items() if q['k']!='p' and q['u'] in g])
    for r,v in d.get('parts',{}).items(): b.part(r,*v)
    for k,n_,l,xy,w,h in d['new']:
        b.lay(n_,l,xy,w) if k=='t' else b.via(n_,xy[0],xy[1],w,h)
    b.gone=list(g); b.tree=None; return b
def bad(b,i,g=None,xy=None):
    q=b.it[i]; g=g or q['g']; xy=xy or q['xy']; out=[]
    if q['k']=='v':                                                   # keep-outs for vias; the holes of plated pads, its own net's too
        p=Point(xy[:2])
        if any(v and a.distance(p)<q['w']/2+.001 for t,v,ls,a in b.areas): return [next(j for j in b.it if b.it[j]['k']=='p')]
        for j in b.near(p.buffer(2.2)):
            r=b.it[j]
            if r['k']=='p' and r['hole'] and r['n'][:1]!='#':
                e=r['g'].exterior.distance(p) if r['g'].contains(p) else 0; h=p.distance(Point(r['u']))-r['hole']/2
                if h-q['hole']/2<.25-1e-4 or r['n']!=q['n'] and h-q['w']/2<.2-1e-4: out.append(j)
    for j in b.near(g.buffer(.35)):
        r=b.it[j]
        if j==i: continue
        d=g.distance(r['g']); same=r['n']==q['n']
        if q['k']=='v' and r['k']=='v':
            D=math.hypot(xy[0]-r['xy'][0],xy[1]-r['xy'][1])
            if D-q['hole']/2-r['hole']/2<.25-1e-4 or r['n']!=q['n'] and min(D-q['hole']/2-r['w']/2,D-r['hole']/2-q['w']/2)<.2-1e-4: out.append(j); continue
        if same: continue
        if r['ls']&q['ls'] and d<b.cl(q['n'],r['n'])-.0011: out.append(j); continue
        if r['n'][:1]=='#' or q['n'][:1]=='#': continue
        if q['k']=='v' and r['k']!='v' and Point(xy[:2]).distance(r['g'])-q['hole']/2<.2-1e-4 and r['ls']: out.append(j); continue
        if r['k']=='v' and Point(r['xy'][:2]).distance(g)-r['hole']/2<.2-1e-4: out.append(j)
    return out
def tie(b,net='GND',sizes=((.45,.25),(.35,.2),(.3,.15)),price=3.,quiet=False,dearly={}):
    """Each piece of a plane's net without a tie gets a via inside its own copper; loose slow tracks in the way are lifted.  Returns the nets lifted."""
    from shapely import contains_xy
    out=set(); P=b.pieces(net); left=[]
    for p in P[:-1]:
        pads=[i for i in p if b.it[i]['k']=='p']
        if not pads: continue
        A=[(b.it[i]['ls'],b.it[i]['g']) for i in p]+[({l},g) for n,l,g in b.zones if n==net and any(l in b.it[i]['ls'] and g.intersects(b.it[i]['g']) for i in p)]
        best=None
        for D,H in sizes:
            for ls,g in A:
                x0,y0,x1,y1=g.bounds
                if (x1-x0)*(y1-y0)>400: continue
                for x in np.arange(round(x0/.05)*.05,x1+.001,.05):
                    for y in np.arange(round(y0/.05)*.05,y1+.001,.05):
                        if not contains_xy(g,x,y): continue
                        i=b.add('v',b.N(net),b.layers,[x,y,x,y],D,H,False,None); w=bad(b,i); b.byname[b.N(net)].remove(i); del b.it[i]
                        if all(b.mov(b.it[j]) for j in w):
                            c=price*len(w)+sum(dearly.get(short(b.it[j]['n']),0) for j in w)+(D<.45)*.5+(D<.35)*.5+min(Point(x,y).distance(b.it[j]['g']) for j in pads)*.3
                            if best is None or c<best[0]: best=(c,x,y,D,H,w)
            if best and best[0]<1.5: break
        nm=[b.it[i]['w'] for i in pads][:4]
        if best is None:                                              # a short track out to a via, pushing loose slow neighbours
            soft=collections.defaultdict(lambda:3.,{b.N(k):v for k,v in dearly.items()})
            for w,v in ((.2,(.35,.2)),(.127,(.35,.2)),(.121,(.3,.15))):
                if b.join(net,w=w,via=v,plane=1,only=p,margin=3.5,soft=soft,log=False): break
            else: left.append(nm); print('no way for',nm); continue
            hit=b.clash(net,b.made); [out.update(b.lift(j)) for j in hit.values()]; print('led out',nm,'to',[tuple(b.it[i]['xy'][:2]) for i in b.made if b.it[i]['k']=='v'],w,'lifts',{short(n) for n in hit}); continue
        c,x,y,D,H,w=best; hit={short(b.it[j]['n']) for j in w}; out|=b.lift(w) if w else set(); b.via(net,x,y,D,H); print('tied',nm,'at %.2f %.2f'%(x,y),D,H,'lifts',hit)
    return out,left
