# power_branch_2026-12-24.py NAME OUT: wide copper for the USB branch to the heaters' mux: pours (t/OUT.zones.json) and rows of vias at their ends (t/OUT.ch.json) (as power_paths_2026-12-24.py)
import sys; from nudge import *
from shapely import contains_xy
b=Board('../t/%s.json'%sys.argv[1]); out=sys.argv[2]
B=lambda x0,y0,x1,y1:[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
Z=[
 ('VBUS_S','F.Cu',[[59.15,59.0],[62.85,58.9],[62.85,59.45],[61.95,59.55],[61.95,60.5],[63.35,60.65],[63.35,64.05],[61.55,64.05],[61.55,61.15],[61.2,60.9],[61.2,60.6],[59.15,60.6]]),
 ('VBUS_S','In4.Cu',[[61.2,66.4],[66.3,66.4],[66.6,66.92],[67.6,66.92],[67.9,66.4],[74.9,66.4],[78.0,69.0],[84.7,75.2],[84.7,76.4],[83.3,76.4],[82.4,75.05],[81.0,74.8],[73.9,67.95],[63.0,67.95],[62.9,68.6],[61.2,68.6]]),
 ('VBUS_S','F.Cu',[[83.4,73.9],[85.1,72.5],[89.3,72.5],[90.4,73.7],[93.5,73.7],[96.2,72.7],[97.5,72.7],[97.5,75.6],[93.0,75.6],[89.8,75.4],[88.4,74.2],[85.8,74.2],[84.8,75.2],[84.8,76.3],[83.4,76.3]]),
 ('VBUS_S','B.Cu',[[96.2,72.8],[97.9,72.8],[99.6,74.5],[104.25,74.5],[104.25,76.9],[103.0,77.3],[98.7,77.3],[96.2,75.6]]),
 ('VBUS_S','In4.Cu',[[102.6,74.3],[107.0,74.3],[108.35,75.7],[108.35,77.75],[109.5,78.3],[109.5,80.9],[108.2,80.9],[108.0,79.9],[107.0,78.6],[105.8,76.85],[102.6,76.85]]),
 ('VBUS_S','F.Cu',[[107.1,80.3],[108.3,80.3],[108.3,79.75],[109.55,79.75],[109.55,80.95],[107.1,80.95]]),
]
V=[
 ('VBUS_S',B(102.6,74.5,104.3,77.0),3.6,'B.Cu'),
 ('VBUS_S',B(83.4,74.2,84.9,76.4),3.4,'F.Cu'),
 ('VBUS_S',B(61.6,61.9,63.4,64.0),2.8,'F.Cu'),
]
amp={.6:1.0,.45:.7,.4:.55}
def free(net,x,y,w,h):
    v=b.via(net,x,y,w,h); w_=bad(b,v); P=Point(x,y)
    ban=any(vv and gg.distance(P)<w/2+.01 for tt,vv,ls,gg in b.areas); void=any(p.distance(P)<w/2+.05 for n,ls,p,o in b.keep if net not in o)
    foreign=False
    for n,l,g in b.zones:
        if n==net or b.cls.get(n)=='GND' or short(n) in('GND','+3V3') or not g.intersects(P.buffer(w/2+.15)): continue
        foreign=True
    return v,not(w_ or ban or void or foreign),w_
lifted=set(); OWN={b.N(n) for n,_,_ in Z}|{b.N('+5V_HEAT_BUCK'),b.N('+5V_BUCK')}
def cost(net,x,y,w,h):
    P=Point(x,y)
    if any(vv and gg.distance(P)<w/2+.01 for tt,vv,ls,gg in b.areas) or any(p.distance(P)<w/2+.05 for n,ls,p,o in b.keep if net not in o): return None
    if any(gg.distance(P)<w/2+.2 for n,l,gg in b.zones if n!=net and short(n) not in('GND','+3V3') and n not in OWN): return None
    v=b.via(net,x,y,w,h); L=bad(b,v); b.drop([v]); c=0
    for i in L:
        q=b.it[i]
        if q['k']=='v' and short(q['n'])=='GND' and not q['lock']: c+=2.5; continue
        if q['k']=='t' and short(q['n'])=='GND' and q['w']<=.31: c+=2; continue
        if q['k']!='p' and q['n'] in OWN and q['n']!=net and (q['k']=='v' or q['w']<=.41): c+=1.5; continue
        if not b.mov(q): return None
        c+=3 if q['k']=='v' else 1
    return c,L
pick=[]
for n,l,p in Z:                                    # no line of another net on the supply layer inside a new pour
    if l=='F.Cu' and p[0][0]<84 or l=='B.Cu' and 0: continue
    q=Polygon(p); g=[i for i in list(b.it) if b.it[i]['k']=='t' and l in b.it[i]['ls'] and b.it[i]['n']!=b.N(n) and b.it[i]['g'].intersects(q)]
    f=[i for i in g if b.mov(b.it[i])]; stay=[short(b.it[i]['n']) for i in g if not b.mov(b.it[i])]
    if g: print('lines off %s %s: %s; stay %s'%(n,l,sorted({short(b.it[i]['n']) for i in f}),stay))
    lifted|=b.lift(f); b.areas.append((True,False,[l],q))
def put(net,x,y,w,h):
    N=b.N(net); r=cost(N,x,y,w,h)
    if not r: print('no place for',net,x,y); return False
    g=[i for i in r[1] if short(b.it[i]['n'])=='GND' or b.it[i]['n'] in OWN and b.it[i]['n']!=N and not b.mov(b.it[i])]
    for i in g: lifted.add(b.it[i]['n'])
    b.drop(g); lifted.update(b.lift([i for i in r[1] if i in b.it])); b.via(N,x,y,w,h); print('placed',net,round(x,2),round(y,2),w); return True
for i in list(b.byname[b.N('GND')]):                 # one ground via beside U1311's supply pin makes room
    q=b.it.get(i)
    if q and (q['k']=='v' and min(math.dist(q['xy'][:2],p) for p in ((108.65,80.55),(108.7,78.6),(108.9,79.4)))<.1 or q['k']=='t' and q['w']<=.31 and min(q['g'].distance(Point(p)) for p in ((108.65,80.55),(108.7,78.6),(108.9,79.4)))<.1): print('off',q['k'],q['xy']); b.drop([i]); lifted.add(b.N('GND'))
for net,poly,A,lay in V:
    N=b.N(net); P=Polygon(poly); x0,y0,x1,y1=P.bounds; have=[b.it[i]['xy'][:2]+[b.it[i]['w']] for i in b.byname[N] if i in b.it and b.it[i]['k']=='v' and P.buffer(.3).contains(Point(b.it[i]['xy'][:2]))]
    a=sum(amp.get(round(q[2],2),.4) for q in have); a0=a; new=[]
    pads=[b.it[i] for i in b.byname[N] if i in b.it and b.it[i]['k']=='p' and lay in b.it[i]['ls'] and P.buffer(1).intersects(b.it[i]['g'])]
    H=union_all([q['g'] for q in pads]) if pads else P.centroid; C=[]
    for w,h in ((.6,.3),(.45,.25)):
        for x in np.arange(x0+.25,x1-.2,.1):
            for y in np.arange(y0+.25,y1-.2,.1):
                if not P.buffer(-.2).contains(Point(x,y)): continue
                r=cost(N,x,y,w,h)
                if r: C.append(((1+r[0]+1.5*H.distance(Point(x,y)))/amp[w]+(.3 if w<.5 else 0),x,y,w,h))
    C.sort()
    for c,x,y,w,h in C:
        if a>=A: break
        if any(math.dist((x,y),q[:2])<(w+q[2])/2+.12 for q in have+new): continue
        r=cost(N,x,y,w,h)
        if not r: continue
        g=[i for i in r[1] if short(b.it[i]['n'])=='GND' or b.it[i]['n'] in OWN and b.it[i]['n']!=N and not b.mov(b.it[i])]
        for i in g: lifted.add(b.it[i]['n'])
        b.drop(g); lifted|=b.lift([i for i in r[1] if i in b.it])
        b.via(N,x,y,w,h); new.append([x,y,w]); a+=amp[w]
    print('%-14s at %5.1f %5.1f: %.1f A had, %.1f A now, wanted %.1f; new %s'%(net,P.centroid.x,P.centroid.y,a0,a,A,[(round(float(q[0]),2),round(float(q[1]),2),q[2]) for q in new]))
for n,l,p in Z: b.zones.append((b.N(n),l,Polygon(p)))
b.tree=None
for x,y,w,h in ((108.65,80.05,.45,.25),(108.65,80.6,.45,.25),(109.25,79.85,.45,.25),(109.25,80.55,.6,.3)): put('VBUS_S',x,y,w,h)      # at U1311's pin, by hand
for q in (box(106.9,78.1,109.6,81.0),box(107.0,77.2,108.3,78.2)): b.areas.append((False,True,['In4.Cu'],q))      # no hole in the way to them
def openset(): return sorted(n for n in lifted if len(b.open(n))>1 and short(n)!='GND')
L=openset(); L.sort(key=lambda n:short(n)!='USB_CC1'); print('lifted',len(lifted),'open',[short(n) for n in L])
b.save('../t/%s.pre.json'%out)
def dead():
    k=0
    for n in lifted:
        if short(n)=='GND': continue
        for p in b.pieces(n):
            if not any(b.it[i]['k']=='p' for i in p): b.drop([i for i in p if i in b.it]); k+=1
    return k
left=b.push(L,tries=160,secs=float(sys.argv[3]) if len(sys.argv)>3 else 240,dearz=8.); print('LEFT',left,'dead pieces off',dead(),'open now',[short(n) for n in lifted if short(n)!='GND' and len(b.open(n))>1])

for n,l,p in Z:                                    # the ground pours as the new pours will leave them: a pad cut off there is tied by a via of its own
    pass
X=union_all([Polygon(p).buffer(.15) for n,l,p in Z if l=='F.Cu']); Y=union_all([Polygon(p).buffer(.15) for n,l,p in Z if l=='B.Cu'])
z2=[]
for n,l,g in b.zones:
    if short(n)=='GND' and l in('F.Cu','B.Cu'):
        g=g.difference(X if l=='F.Cu' else Y); z2+=[(n,l,q) for q in getattr(g,'geoms',[g]) if q.geom_type=='Polygon' and q.area>.1]
    else: z2.append((n,l,g))
b.zones=z2; r=tie(b); r=r[0] if isinstance(r,tuple) else r; r=[n for n in r if short(n)!='GND' and len(b.open(n))>1]; print('tied; lifted',[short(n) for n in r],'LEFT',b.push(r,secs=200,dearz=8.) if r else [])
print('ground pads without a tie',len([p for p in b.open('GND')[:-1]]))
b.save('../t/%s.ch.json'%out); json.dump([[b.N(n),l,p] for n,l,p in Z],open('../t/%s.zones.json'%out,'w'))
# supply vias of other nets inside the new inner pours: they would lose their plane
for n,l,p in Z:
    if l!='In4.Cu': continue
    q=Polygon(p)
    for i,v in b.it.items():
        if v['k']=='v' and short(v['n'])=='+3V3' and q.buffer(.2).contains(Point(v['xy'][:2])): print('+3V3 via inside %s: %.2f %.2f'%(n,*v['xy'][:2]))
