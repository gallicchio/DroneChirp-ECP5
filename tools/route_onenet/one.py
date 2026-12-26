"""Lays single nets through finished copper (the idea of ECP5-white-rabbit's tools/onenet.py, for this board's five free layers and its rules).
    b=Board('x.json'); b.join('PHY_RXD1'); b.push([...]); b.save('changes.json')       # apply1.py puts the changes on the KiCad board"""
import json,math,os,time,subprocess,collections
import numpy as np
from shapely.geometry import LineString,Point,Polygon,box
from shapely.strtree import STRtree
from shapely import union_all
HERE=os.path.dirname(os.path.abspath(__file__))
LAY=['F.Cu','In2.Cu','In4.Cu','In5.Cu','B.Cu']; GRID=0.05
FAST={'RF':.2,'DIFF':.2,'MDI':.151,'USB':.151,'Power_VIN':.151}                      # what a slow net keeps from these classes
HARD=dict(FAST,RF=.151,DIFF=.151,MDI=.151,USB=.151,Power_VIN=.151)   # the classes' own gap
POWER={'Power','Power_5V','Heater','Power_VIN','Power_Heat','Core','GND','Switch'}
short=lambda n:n.split('/')[-1]
class Board:
    def __init__(s,dump,clear=.121):
        o=json.load(open(dump)); s.clear=clear; s.cls=o['cls']; s.layers=o['layers']; s.it={}; s.k=0; s.fast=.2; s.voids=True; s.wid={}; s.hist=[]; s.new=[]; s.gone=[]; s.edge=[Polygon(p) for p in o['edge'] if len(p)>2]
        s.areas=[(t,v,ls,Polygon(p)) for t,v,ls,p,_ in o['areas'] if len(p)>2]; s.byname=collections.defaultdict(list); s.zones=[]; s.keep=[]
        own=collections.defaultdict(set)
        for p in o['pads']: own[p[1].split('.')[0]].add(p[0])
        for n,ls,p in o.get('keep',[]): s.keep.append((n,ls,Polygon(p).buffer(.32) if n.startswith('launch') and 'top' in n else Polygon(p),own.get(n.split()[1],set()) if n[0]!='b' else set()))   # the gate measures the front by the inner layers' larger circle
        for n,l,p,h in o['zones']:
            if len(p)>2: s.zones.append((n,l,Polygon(p,[q for q in h if len(q)>2])))
        for t in o['tracks']: s.add('t',t[0],[t[1]],t[2:6],t[6],0,t[7],t[8])
        for v in o['vias']: s.add('v',v[0],s.layers,[v[1],v[2],v[1],v[2]],v[3],v[4],v[5],v[6])
        for p in o['pads']:
            s.add('p',p[0],p[2],p[5] if len(p[5])>2 else [p[3],p[4],p[3],p[4]],p[1],p[6],True,(p[3],p[4]))
        s.full={short(n):n for n in s.cls}; s.tree=None; s.mown={}
        m='../t/metal.json'                                             # metal bodies lying on the board (tools/under_metal.py): walls for every net but their own
        for r,l,p,own in json.load(open(m)) if os.path.exists(m) else []:
            c=Polygon(p).centroid; s.mown['#'+r]=set(own)|{'GND'}; s.add('p','#'+r,[l],p,'#'+r,0,True,(c.x,c.y))
    def add(s,kind,net,ls,xy,w,hole,lock,u):
        if kind=='p': g=Polygon(xy) if isinstance(xy[0],list) else Point(xy[0],xy[1]).buffer(.001)
        elif kind=='v': g=Point(xy[0],xy[1]).buffer(w/2,quad_segs=16)
        else: g=LineString([xy[:2],xy[2:]]).buffer(w/2,quad_segs=8) if xy[:2]!=xy[2:] else Point(xy[0],xy[1]).buffer(w/2)
        s.k+=1; s.it[s.k]=dict(k=kind,n=net,ls=set(ls),xy=xy,w=w,hole=hole,lock=lock,u=u,g=g); s.byname[net].append(s.k); return s.k
    def near(s,g):
        x0,y0,x1,y1=g.bounds if hasattr(g,'bounds') else g
        if s.tree is None or s.dirty>400:
            s.ids=list(s.it); s.tree=STRtree([s.it[i]['g'] for i in s.ids]); s.dirty=0; s.late=[]
        r=[s.ids[i] for i in s.tree.query(box(x0,y0,x1,y1))]; r=[i for i in r if i in s.it]
        for i in s.late:
            if i in s.it:
                b=s.it[i]['g'].bounds
                if b[0]<=x1 and b[2]>=x0 and b[1]<=y1 and b[3]>=y0: r.append(i)
        return r
    def N(s,n): return n if n in s.byname else s.full.get(n,n)
    def pieces(s,net):
        net=s.N(net); I=[i for i in s.byname[net] if i in s.it]; Z=[(l,g) for n,l,g in s.zones if n==net]; g=list(range(len(I)+len(Z)))
        def f(i):
            while g[i]!=i: g[i]=g[g[i]]; i=g[i]
            return i
        if not I: return []
        G=[s.it[i]['g'] for i in I]; T=STRtree(G)
        for a,b in zip(*T.query(G,predicate='intersects')):
            if a<b and s.it[I[a]]['ls']&s.it[I[b]]['ls'] and f(a)!=f(b): g[f(a)]=f(b)
        for z,(l,q) in enumerate(Z):
            for a in T.query(q,predicate='intersects'):
                if l in s.it[I[a]]['ls']: g[f(int(a))]=f(len(I)+z)
        out=collections.defaultdict(list)
        for i in range(len(I)): out[f(i)].append(I[i])
        P=[p for p in out.values()]; return sorted(P,key=len)
    def open(s,net):
        P=s.pieces(net); return [p for p in P if any(s.it[i]['k']=='p' for i in p)]
    def cl(s,a,b):
        if a[:1]=='#' or b[:1]=='#': return -9. if b in s.mown.get(a,()) or a in s.mown.get(b,()) else .004
        ca,cb=s.cls.get(a,'Default'),s.cls.get(b,'Default'); f=lambda c:min(FAST.get(c,0),s.fast) if ca!=cb else HARD.get(c,0); return max(s.clear,f(ca),f(cb))
    def join(s,net,w=.127,via=(.35,.2),margin=6.,viacost=1.,lc=None,soft=None,plane=0,log=True,only=None,dearz=3.,walls=()):
        """The smallest piece of the net to the rest."""
        net=s.N(net); P=s.open(net)
        if len(P)<2 and not (plane and P): return True
        A=only if only else P[0]; B=[i for p in s.pieces(net) if not set(p)&set(A) for i in p]
        if plane:                                                     # only what hangs on the plane already is the goal
            gx,gy=s.it[A[0]]['g'].centroid.coords[0]; M=set(s.pieces(net)[-1]); B=[i for i in B if i in M and abs(s.it[i]['g'].centroid.x-gx)<margin and abs(s.it[i]['g'].centroid.y-gy)<margin]
        def pts(I):
            out=[]
            for i in I:
                q=s.it[i]; m=sum(1<<j for j,l in enumerate(LAY) if l in q['ls'])
                if not m: continue
                if q['k']=='t':
                    x0,y0,x1,y1=q['xy']; n=max(1,int(max(abs(x1-x0),abs(y1-y0))/GRID+.5)); out.append((m,[(x0+(x1-x0)*k/n,y0+(y1-y0)*k/n) for k in range(n+1)]))
                elif q['k']=='v': out.append((m,[(q['xy'][0],q['xy'][1])]))
                else:
                    g=q['g'].buffer(-.05); g=g if not g.is_empty else q['g'].centroid.buffer(.001); a,b,c,d=g.bounds; L=[(q['u'][0],q['u'][1])]
                    if q['hole']==0 or True:
                        xs=np.arange(round(a/GRID)*GRID,c+.001,GRID); ys=np.arange(round(b/GRID)*GRID,d+.001,GRID)
                        if len(xs)*len(ys)<4000: L+=[(x,y) for x in xs for y in ys if g.contains(Point(x,y))]
                    out.append((m,L))
            return out
        pa,pb=pts(A),pts(B)
        X=[p for m,q in pa for p in q]
        if not plane and not pb: return False
        ax=[x for x,y in X]; ay=[y for x,y in X]
        if not plane:
            Y=np.array([p for m,q in pb for p in q]); Xa=np.array(X)[::max(1,len(X)//200)]
            D=np.abs(Y[None]-Xa[:,None]).max(2); i,j=np.unravel_index(D.argmin(),D.shape); ax.append(Y[j][0]); ay.append(Y[j][1]); start=tuple(Xa[i]); goal=tuple(Y[j])
        else: start=goal=(ax[0],ay[0])
        r=lambda v:round(v/GRID)*GRID
        x0,x1,y0,y1=r(min(ax)-margin),r(max(ax)+margin),r(min(ay)-margin),r(max(ay)+margin); NX,NY=int((x1-x0)/GRID+1.5),int((y1-y0)/GRID+1.5)
        if NX*NY>6e6: return False
        lc=dict(dict(zip(LAY,(1.,1.,2.5,1.,1.))),**(lc or {})); L=['%.4f %.4f %g %d %d %d %g %g %d'%(x0,y0,GRID,NX,NY,len(LAY),viacost,getattr(s,'bend',.01),plane),' '.join('%g'%lc[l] for l in LAY)]
        flat=lambda g:' '.join('%.4f'%v for p in g.exterior.coords[:-1] for v in p)
        def put(k,m,a,b,soft,v,n): L.append('%s %d %.4f %.4f %g %d %s'%(k,m,a,b,soft,n,v))
        mask=lambda ls:sum(1<<j for j,l in enumerate(LAY) if l in ls); D,H=via; F=lambda v:' '.join('%.4f'%q for q in v)
        for i in s.near((x0-1.5,y0-1.5,x1+1.5,y1+1.5)):
            q=s.it[i]; m=mask(q['ls']); c=s.cl(net,q['n']); own=q['n']==net
            sf=soft[q['n']]*(2.5 if s.thin(q) else 1) if soft is not None and not own and s.mov(q) else 0
            if q['n'][:1]=='#':
                if net not in s.mown[q['n']]: put('poly',m,w/2+.006,D/2+.006,0,flat(q['g']),2*(len(q['g'].exterior.coords)-1))
                continue
            if q['k']=='p':
                e=flat(q['g']); n=2*(len(q['g'].exterior.coords)-1)
                vr=max(D/2+c,H/2+.201)+.002                                # a pad's round corners are chords here: 0.002 more
                if not own and q['ls']: put('poly',m,w/2+c+.002,vr,0,e,n)
                if not own and q['ls'] and not m: put('poly',0,0,vr,0,e,n)
                if q['hole']: put('line',31 if not own else 0,q['hole']/2+w/2+.201 if not own else 0,q['hole']/2+max(H/2+.251,D/2+.201 if not own else 0),0,F(list(q['u'])*2),4)
            elif q['k']=='v':
                if not own: put('line',31,max(q['w']/2+w/2+c,q['hole']/2+w/2+.202),max(q['w']/2+D/2+c,q['hole']/2+D/2+.201,q['w']/2+H/2+.201),sf*1.5,F(q['xy']),4)
                if not sf: put('line',0,0,q['hole']/2+H/2+.251,0,F(q['xy']),4)
            elif not own: put('line',m,q['w']/2+w/2+c,max(q['w']/2+D/2+c,q['w']/2+H/2+.201),sf,F(q['xy']),4)
        bx=box(x0,y0,x1,y1)
        for e in s.edge:
            if e.intersects(bx): put('poly',31,w/2+.301,D/2+.301,0,flat(e),2*(len(e.exterior.coords)-1))
        for t,v,ls,g in s.areas:
            if g.intersects(bx): put('poly',mask(ls) if t else 0,w/2 if t else 0,D/2 if v else 0,0,flat(g),2*(len(g.exterior.coords)-1))
        for n,ls,g,own in s.keep:                                       # the jacks' launch voids: closed to every other net; the heat bridges: dear
            if g.intersects(bx) and net not in own and mask(ls):
                v=flat(g); c=2*(len(g.exterior.coords)-1)
                if n[0]=='b': put('dear',mask(ls),0,0,3.,v,c)
                elif s.voids: put('poly',mask(ls),w/2+.05,D/2+.05,0,v,c)
        for m,x,y,r_,c_ in s.hist:                                      # where nets fought before
            if x0<x<x1 and y0<y<y1: put('line',m,r_,r_ if m==31 else 0,c_,F([x,y,x,y]),4)
        for ls,x,y,X1,Y1 in walls: put('poly',mask(ls),w/2,0,0,F([x,y,X1,y,X1,Y1,x,Y1]),8)
        for n,l,g in s.zones:                                           # other supplies' pours: dear to cross
            if n not in (net,'GND') and l in LAY and g.intersects(bx):
                q=g.simplify(.03).intersection(bx)
                for h in getattr(q,'geoms',[q]):
                    if h.geom_type=='Polygon' and h.area>.02: put(*(('dear',mask([l]),0,0,dearz) if dearz<99 else ('poly',mask([l]),w/2+.15,0,0)),flat(h),2*(len(h.exterior.coords)-1))
        for k,S in (('from',pa),('to',pb)):
            for m,q in S:
                q=[p for p in q if x0<=p[0]<=x1 and y0<=p[1]<=y1]
                if q: put(k,m,0,0,0,F([v for p in q for v in p]),2*len(q))
        R=subprocess.run([HERE+'/maze'],input='\n'.join(L),capture_output=True,text=True).stdout.split('\n')
        if not R[0].startswith('cost'):
            if log: print('  %s: no way (%.2f, %.2f) to (%.2f, %.2f) [%s]'%(short(net),*start,*goal,R[0]))
            return False
        p=[(int(a),float(x),float(y)) for a,x,y in (q.split() for q in R[1:] if q)]; made=[]; ln=0; nv=0
        run=[p[0]]
        for q in p[1:]+[None]:
            if q is None or q[0]!=run[-1][0]:
                k=[run[0]]+[b for a,b,d in zip(run,run[1:],run[2:]) if abs((b[1]-a[1])*(d[2]-b[2])-(b[2]-a[2])*(d[1]-b[1]))>1e-9]+([run[-1]] if len(run)>1 else [])
                for a,b in zip(k,k[1:]):
                    made.append(s.lay(net,LAY[run[0][0]],a[1:]+b[1:],w)); ln+=math.hypot(a[1]-b[1],a[2]-b[2])
                if q or plane and not any(LAY[run[-1][0]] in s.it[i]['ls'] and s.it[i]['g'].distance(Point(run[-1][1:]))<.03 for i in B): made.append(s.via(net,run[-1][1],run[-1][2],D,H)); nv+=1
                run=[q]
            else: run.append(q)
        if log: print('  %s: %.1f mm, %d vias, (%.2f, %.2f) to (%.2f, %.2f)'%(short(net),ln,nv,*p[0][1:],*p[-1][1:]))
        s.made=made; return True
    def _note(s,i): s.late.append(i) if s.tree is not None else None; s.dirty=getattr(s,'dirty',0)+1; s.new.append(i); return i
    def lay(s,net,l,xy,w): return s._note(s.add('t',s.N(net),[l],[round(v,4) for v in xy],w,0,False,None))
    def track(s,net,l,pts,w=.127): return [s.lay(net,l,list(a)+list(b),w) for a,b in zip(pts,pts[1:])]
    def via(s,net,x,y,d=.35,h=.2): return s._note(s.add('v',s.N(net),s.layers,[round(x,4),round(y,4)]*2,d,h,False,None))
    def drop(s,ids):
        for i in ids:
            q=s.it.pop(i,None)
            if q:
                if q['u'] is not None: s.gone.append(q['u'])
                s.byname[q['n']].remove(i)
                if i in s.new: s.new.remove(i)
    def movable(s,n):
        return n not in getattr(s,'fixed',()) and s.cls.get(n,'Default') in ('Default','HS','MDI') and n!='GND' and not n.split('/')[-1].startswith('+')
    def thin(s,q):
        """A supply's thin line (a sense line, a branch to one pin), planned or not: it may move, at a price."""
        return q['k']=='t' and q['w']<=.21 and q['n']!='GND' and (s.cls.get(q['n']) in POWER or short(q['n']).startswith('+'))
    def mov(s,q): return q['k']!='p' and (not q['lock'] and s.movable(q['n']) or s.thin(q))
    def clash(s,net,made):
        """Loose copper of other nets nearer to these items than the rule."""
        net=s.N(net); out=collections.defaultdict(set)
        for i in made:
            q=s.it[i]
            for j in s.near(q['g'].buffer(.3)):
                r=s.it[j]
                if r['n']==net or not s.mov(r) or not q['ls']&r['ls']: continue
                c=s.cl(net,r['n']); d=q['g'].distance(r['g'])
                e=[]
                if q['k']=='v': e.append(Point(q['xy'][:2]).distance(r['g'])-q['hole']/2-.2)
                if r['k']=='v': e.append(Point(r['xy'][:2]).distance(q['g'])-r['hole']/2-.2)
                if q['k']==r['k']=='v': e.append(math.hypot(q['xy'][0]-r['xy'][0],q['xy'][1]-r['xy'][1])-q['hole']/2-r['hole']/2-.25)
                if d<c-.003 or min(e+[1])<-.003: out[r['n']].add(j)
        return out
    def prune(s,net):
        """Loose tracks and vias that end in nothing go."""
        net=s.N(net)
        Z=[(l,g) for n,l,g in s.zones if n==net]
        while True:
            bad=[]; I=[i for i in s.byname[net] if i in s.it]
            G=[s.it[i]['g'] for i in I]
            if not G: return
            T=STRtree(G)
            for i in I:
                q=s.it[i]
                if q['k']=='p' or q['lock'] and not (s.thin(q) and net in s.wid): continue
                if q['k']=='t':
                    for e in (q['xy'][:2],q['xy'][2:]):
                        p=Point(e); hit=any(I[int(j)]!=i and s.it[I[int(j)]]['ls']&q['ls'] for j in T.query(p.buffer(.01),predicate='intersects')) or any(l in q['ls'] and g.intersects(p) for l,g in Z)
                        if not hit: bad.append(i); break
                else:
                    ls=set()
                    for j in T.query(q['g'],predicate='intersects'):
                        r=s.it[I[int(j)]]
                        if I[int(j)]!=i: ls|=r['ls'] if r['k']!='v' else set()
                    for l,g in Z:
                        if g.intersects(q['g']): ls.add(l)
                    if len(ls)<2: bad.append(i)
            if not bad: return
            s.drop(bad)
    def lift(s,ids):
        nets={s.it[i]['n'] for i in ids}
        for i in ids:
            if s.thin(s.it[i]): s.wid[s.it[i]['n']]=max(.15,s.it[i]['w'])
        s.drop(ids)
        for n in nets: s.prune(n)
        return nets
    def part(s,ref,x,y,rot,x0,y0,rot0=0.):
        '''A part to another place: its pads move in the model, and the changes file says so ("parts").'''
        from shapely import affinity
        for i,q in s.it.items():
            if q['k']=='p' and str(q['w']).split('.')[0]==ref:
                f=lambda g:affinity.translate(affinity.rotate(g,-(rot-rot0),origin=(x0,y0)),x-x0,y-y0); q['g']=f(q['g']); q['u']=tuple(f(Point(q['u'])).coords[0]); q['xy']=[list(p) for p in q['g'].exterior.coords] if isinstance(q['xy'][0],(list,tuple)) else [*q['u'],*q['u']]
        s.parts=dict(getattr(s,'parts',{})); s.parts[ref]=[x,y,rot,x0,y0,rot0]; s.tree=None
    def slow(s,n): return s.cls.get(n,'Default') in ('Default','HS') and n and not short(n).startswith('+')
    def adopt(s,dump,nets=None):
        """The loose copper of the slow nets as another board has it, in place of ours (a net with planned copper here keeps ours)."""
        o=json.load(open(dump)); k=0
        N=[n for n in s.byname if s.slow(n) and not any(s.it[i]['lock'] and s.it[i]['k']!='p' for i in s.byname[n] if i in s.it)] if nets is None else [s.N(n) for n in nets]
        for n in N: s.drop([i for i in s.byname[n] if s.it[i]['k']!='p' and not s.it[i]['lock']])
        N=set(N)
        for t in o['tracks']:
            if t[0] in N: s.lay(t[0],t[1],t[2:6],t[6]); k+=1
        for v in o['vias']:
            if v[0] in N: s.via(v[0],v[1],v[2],v[3],v[4]); k+=1
        s.tree=None; return N,k
    def snap(s): return (dict(s.it),{k:list(v) for k,v in s.byname.items()},list(s.new),list(s.gone))
    def back(s,z):
        s.it=dict(z[0]); s.byname=collections.defaultdict(list,{k:list(v) for k,v in z[1].items()}); s.new=list(z[2]); s.gone=list(z[3]); s.tree=None
    def width(s,n):
        n=s.N(n); c=s.cls.get(n,'Default')
        return s.wid[n] if n in s.wid else .3 if c in POWER else .2 if c in ('MDI',) else .127
    def push(s,nets,tries=80,price=4.,secs=1e9,every=0,name=None,**kw):
        """Every net joined; slow loose neighbours may be moved and are laid again."""
        soft=collections.defaultdict(lambda:price); todo=[s.N(n) for n in nets]; fail=collections.Counter(); t0=time.time(); it=0
        while todo and tries and time.time()-t0<secs:
            n=todo.pop(0); tries-=1; it+=1
            if it%50==0 and name: s.save(name,quiet=True)
            if it%25==0: print('--',it,'%.0f s'%(time.time()-t0),'to do',len(todo)+1)
            if len(s.open(n))<2: continue
            k=dict(dict(w=s.width(n)),**kw); ok=False
            for alt in (dict(),dict(margin=15.),dict(w=min(k['w'],.127),margin=15.)):
                if s.join(n,log=False,**dict(k,**alt)): ok=True; break
            if ok:
                if len(s.open(n))>1: todo.insert(0,n)
                continue
            ok=False
            for s.fast in (.2,.151):                                   # the class rule's 0.15 mm from the fast lines when 0.2 leaves no way
                if s.join(n,soft=soft,log=False,**dict(k,w=min(k['w'],.127),margin=12.)): ok=True; break
            hit=s.clash(n,s.made) if ok else {}; s.fast=.2
            if not ok:
                fail[n]+=1; print('   no way even with pushing:',short(n))
                if fail[n]<4: todo.append(n)
                continue
            print('   %s pushes %s'%(short(n),' '.join(sorted(short(x) for x in hit))))
            for m,ids in hit.items():
                for j in list(ids)[:6]:
                    r=s.it[j]; q=min((s.it[i] for i in s.made if s.it[i]['ls']&r['ls']),key=lambda q:q['g'].distance(r['g'])); from shapely.ops import nearest_points
                    c=nearest_points(q['g'],r['g'])[0]; s.hist.append((sum(1<<a for a,l in enumerate(LAY) if l in (q['ls']&r['ls'])),c.x,c.y,.25,.6))
                soft[m]*=1.3; s.lift(ids); todo.append(m) if m not in todo else None
            if len(s.open(n))>1: todo.append(n)
        return sorted({short(n) for n in todo+list(fail) if len(s.open(n))>1})
    def save(s,f,quiet=False):
        json.dump(dict(parts=getattr(s,'parts',{}),gone=sorted(set(s.gone)),new=[(s.it[i]['k'],s.it[i]['n'],sorted(s.it[i]['ls'])[0],s.it[i]['xy'],s.it[i]['w'],s.it[i]['hole']) for i in s.new if i in s.it]),open(f,'w')); quiet or print('saved',len(s.new),'new',len(set(s.gone)),'gone')
