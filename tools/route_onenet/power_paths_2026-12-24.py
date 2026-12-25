# power_paths_2026-12-24.py NAME OUT: wide copper for the power paths: pours (t/OUT.zones.json) and rows of vias at their ends (t/OUT.ch.json) (needs one.py and nudge.py beside it; apply_pours.py lays the result)
import sys; from nudge import *
from shapely import contains_xy
b=Board('../t/%s.json'%sys.argv[1]); out=sys.argv[2]
B=lambda x0,y0,x1,y1:[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
Z=[ # net, layer, outline
 ('VIN_RAW','In4.Cu',B(44.3,29.6,48.9,39.4)),('VIN_RAW','In5.Cu',B(44.3,29.6,48.9,39.4)),('VIN_RAW','In2.Cu',B(44.3,29.6,48.9,39.4)),('VIN_RAW','B.Cu',B(44.3,29.6,47.3,39.4)),('VIN_RAW','F.Cu',B(44.3,36.25,48.9,39.3)),
 ('VIN_F','F.Cu',[[41.7,34.2],[51.2,34.2],[51.2,37.8],[48.95,37.8],[48.95,36.1],[44.2,36.1],[44.2,39.4],[46.3,39.4],[46.3,43.3],[42.9,43.3],[42.9,39.2],[41.7,38.0]]),
 ('VIN_CD','F.Cu',B(48.6,39.4,54.3,45.7)),
 ('+VIN','F.Cu',[[56.4,40.9],[59.2,40.9],[59.2,47.0],[56.2,47.0]]),
 ('+VIN_BUCK','F.Cu',B(58.0,44.9,61.2,47.6)),
 ('+VIN_BUCK','In4.Cu',[[57.9,45.1],[66.1,44.7],[66.1,47.0],[63.9,47.2],[63.9,55.2],[57.6,55.2],[57.6,55.0],[61.7,52.2],[61.7,49.0],[57.9,48.2]]),
 ('+VIN_BUCK','In5.Cu',[[57.9,45.1],[66.1,44.7],[66.1,47.0],[63.9,47.2],[63.9,55.2],[60.9,55.2],[61.7,52.2],[61.7,49.0],[57.9,48.2]]),
 ('+VIN_BUCK','F.Cu',[[54.3,53.9],[57.4,53.9],[58.2,54.2],[60.6,54.2],[60.6,52.9],[63.3,52.9],[63.3,56.6],[54.3,56.6]]),
 ('+VIN_BUCK','F.Cu',[[100.0,52.7],[105.2,52.7],[105.2,56.0],[102.4,56.0],[102.4,58.8],[100.7,58.8],[100.0,56.0]]),
 ('+VIN_BUCK','In2.Cu',[[63.9,44.9],[66.2,44.9],[69.4,47.6],[85.0,46.8],[88.2,49.6],[95.6,49.2],[95.6,51.1],[86.8,51.2],[84.4,49.6],[67.4,49.8],[63.9,47.2]]),
 ('+VIN_BUCK','B.Cu',[[93.6,49.0],[95.2,48.9],[99.6,53.2],[101.8,53.0],[101.8,55.6],[97.6,55.6],[97.2,53.6]]),
 ('ISNS_5V_BUCK','F.Cu',B(35.6,50.6,44.5,58.3)),
 ('ISNS_5V_BUCK','In4.Cu',[[39.0,55.5],[50.6,55.5],[51.6,57.3],[59.35,57.0],[59.35,60.05],[57.0,60.15],[56.2,60.5],[39.0,60.5]]),
 ('ISNS_5V_BUCK','F.Cu',B(56.6,57.4,59.2,59.6)),
 ('+5V_BUCK','F.Cu',B(56.4,60.2,59.2,63.1)),
 ('+5V_BUCK','In4.Cu',[[56.4,60.7],[57.0,60.35],[59.3,60.25],[59.4,60.9],[62.75,60.9],[62.95,59.5],[63.7,59.2],[66.6,59.2],[66.6,62.4],[63.4,62.8],[62.0,64.2],[57.2,64.2],[56.4,63.1]]),
 ('+5V_BUCK','B.Cu',[[56.9,60.35],[59.0,60.35],[61.0,59.2],[61.8,58.1],[66.4,57.9],[66.4,61.2],[62.9,62.6],[60.3,61.45],[58.9,61.1],[58.5,62.3],[56.8,62.6]]),
 ('+5V_BUCK','F.Cu',B(63.0,58.8,66.6,60.7)),
 ('VBUS','F.Cu',B(70.4,23.6,72.2,26.5)),('VBUS','F.Cu',B(75.8,23.6,77.6,26.4)),
 ('VBUS','B.Cu',B(67.9,25.0,69.75,29.0)),
 ('VBUS','In4.Cu',[[67.9,25.2],[68.75,25.2],[68.75,26.05],[69.85,26.05],[69.85,23.6],[77.9,23.6],[77.9,28.4],[72.4,28.4],[72.2,26.85],[69.8,26.85],[69.6,28.45],[67.9,28.45]]),
 ('VBUS','In2.Cu',[[67.9,25.2],[68.75,25.2],[68.75,26.05],[69.85,26.05],[69.85,23.6],[77.9,23.6],[77.9,28.4],[72.4,28.4],[72.2,26.85],[69.8,26.85],[69.6,28.45],[67.9,28.45]]),
 ('VBUS_S','B.Cu',[[69.95,26.3],[71.6,26.3],[71.6,29.4],[70.2,30.0],[68.7,30.0],[68.7,28.8],[69.5,28.5],[69.5,28.05],[69.95,27.9]]),
 ('VBUS_S','In4.Cu',[[69.95,26.95],[72.05,26.95],[72.2,29.0],[72.0,42.0],[69.4,44.3],[69.4,47.3],[71.9,48.0],[71.9,58.9],[66.9,59.05],[63.6,59.05],[62.75,59.4],[62.6,60.75],[59.5,60.75],[59.5,57.0],[62.3,56.6],[66.4,56.3],[67.55,56.3],[67.55,35.9],[67.9,30.2],[68.6,28.75],[69.9,28.6]]),
 ('VBUS_S','In2.Cu',[[69.9,26.95],[72.05,26.95],[72.2,29.0],[72.2,42.0],[69.4,45.0],[67.55,45.0],[67.55,30.2],[68.6,28.75],[69.9,28.6]]),
 ('VBUS_S','F.Cu',[[59.2,59.05],[62.8,58.95],[62.8,59.4],[61.9,59.5],[61.9,60.55],[59.2,60.55]]),
 ('VBUS_S','F.Cu',B(61.6,61.1,63.3,64.0)),
 ('+5V_HEAT_BUCK','F.Cu',[[98.6,77.0],[102.4,77.0],[103.2,78.4],[103.2,82.9],[98.6,82.9]]),
 ('+5V_HEAT_BUCK','F.Cu',[[102.5,74.2],[105.6,74.2],[108.6,75.9],[108.6,77.3],[105.6,77.3],[102.5,77.3]]),
 ('+5V_HEAT_BUCK','F.Cu',[[103.4,80.45],[106.9,80.45],[106.9,80.9],[105.9,80.9],[105.9,83.9],[103.4,83.9]]),
 ('+5V_HEAT_BUCK','In4.Cu',[[98.6,77.9],[104.4,77.9],[106.6,80.0],[106.6,84.0],[98.6,84.0]]),
 ('+5V_HEAT_BUCK','In5.Cu',[[99.9,78.6],[104.4,79.4],[106.4,80.6],[106.4,84.3],[102.6,84.3],[99.9,82.6]]),
 ('B3_SW','F.Cu',[[86.0,60.0],[89.9,60.0],[89.9,61.3],[88.3,61.9],[88.3,65.4],[87.2,65.4],[87.2,62.5],[86.0,61.7]]),
]
V=[ # net, where, amperes wanted, surface layer whose copper takes them
 ('VIN_RAW',B(44.5,36.4,48.7,39.2),4.5,'F.Cu'),
 ('+VIN_BUCK',B(57.6,53.1,63.2,56.4),4.5,'F.Cu'),
 ('+VIN_BUCK',B(100.1,52.9,103.0,55.9),2.0,'F.Cu'),
 ('ISNS_5V_BUCK',B(39.2,55.0,44.3,58.1),5.0,'F.Cu'),
 ('ISNS_5V_BUCK',B(56.75,57.6,59.1,59.5),3.4,'F.Cu'),
 ('+5V_BUCK',B(56.6,60.4,59.1,63.0),5.6,'F.Cu'),
 ('+5V_BUCK',B(63.0,58.8,66.5,60.6),4.4,'F.Cu'),
 ('VBUS',B(70.6,23.8,72.1,26.4),2.2,'F.Cu'),('VBUS',B(75.9,23.8,77.5,26.3),2.2,'F.Cu'),
 ('VBUS',B(68.0,25.1,69.6,28.9),3.4,'B.Cu'),
 ('VBUS_S',[[69.9,27.3],[71.4,27.3],[71.4,29.3],[70.1,29.95],[68.75,29.95],[68.75,28.85],[69.9,28.6]],4.2,'B.Cu'),
 ('VBUS_S',B(59.2,59.0,61.75,60.6),4.4,'F.Cu'),
 ('+5V_HEAT_BUCK',B(98.8,77.1,103.1,82.8),3.5,'F.Cu'),
 ('+5V_HEAT_BUCK',B(103.5,80.5,106.0,83.8),3.5,'F.Cu'),
]
# lifted, to be laid again or not needed: thin old pieces of these nets inside the new pours stay (they do no harm); ground vias in the way go
def lift(net,box_):
    g=box(*box_); L=[i for i in b.byname[b.N(net)] if i in b.it and b.it[i]['k']=='v' and g.contains(b.it[i]['g'].centroid)]
    b.gone+= [b.it[i]['u'] for i in L]; b.drop(L); return len(L)
amp={.6:1.0,.45:.7,.4:.55}
def free(net,x,y,w,h):
    v=b.via(net,x,y,w,h); w_=bad(b,v); P=Point(x,y)
    ban=any(vv and gg.distance(P)<w/2+.01 for tt,vv,ls,gg in b.areas); void=any(p.distance(P)<w/2+.05 for n,ls,p,o in b.keep if net not in o)
    foreign=False
    for n,l,g in b.zones:
        if n==net or b.cls.get(n)=='GND' or short(n) in('GND','+3V3') or not g.intersects(P.buffer(w/2+.15)): continue
        foreign=True
    return v,not(w_ or ban or void or foreign),w_
for i in [i for i in b.byname[b.N('VBUS_S')] if i in b.it and b.it[i]['k']=='v' and math.dist(b.it[i]['xy'][:2],(70.5,26.8))<.1]: b.drop([i])
lifted=set(); OWN={b.N(n) for n,_,_ in Z}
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
    if l!='In4.Cu' and (n,l)!=('+5V_BUCK','B.Cu'): continue
    q=Polygon(p); g=[i for i in list(b.it) if b.it[i]['k']=='t' and l in b.it[i]['ls'] and b.it[i]['n']!=b.N(n) and b.it[i]['g'].intersects(q)]
    f=[i for i in g if b.mov(b.it[i])]; stay=[short(b.it[i]['n']) for i in g if not b.mov(b.it[i])]
    if g: print('lines off %s %s: %s; stay %s'%(n,l,sorted({short(b.it[i]['n']) for i in f}),stay))
    lifted|=b.lift(f); b.areas.append((True,False,[l],q))
for r in ((33.47,66.45,42.27,68.95),(31.62,71.35,32.22,75.1),(45.22,71.35,45.82,75.1)):      # Hirose DM3CS-SF page 7, note 3: no lines under the card socket's shell here
    g=box(*r); L=[i for i in list(b.it) if b.it[i]['k']!='p' and 'F.Cu' in b.it[i]['ls'] and short(b.it[i]['n'])!='GND' and b.it[i]['g'].intersects(g)]
    print('under the card socket',sorted({short(b.it[i]['n']) for i in L}),'stay',[short(b.it[i]['n']) for i in L if not b.mov(b.it[i])]); lifted.update(b.lift([i for i in L if b.mov(b.it[i])])); b.areas.append((True,True,['F.Cu'],g))
g=union_all([box(66.4,56.9,69.3,59.15),box(61.0,57.35,61.9,58.9),box(69.5,25.9,71.1,26.7)]); L=[i for i in list(b.it) if b.it[i]['k']=='v' and b.it[i]['g'].intersects(g) and b.mov(b.it[i])]      # no hole of a memory line in the USB supply's way
print('out of the USB supply',sorted({short(b.it[i]['n']) for i in L})); lifted.update(b.lift(L)); b.areas.extend((False,True,['In4.Cu'],q) for q in g.geoms)
def put(net,x,y,w,h):
    N=b.N(net); r=cost(N,x,y,w,h)
    if not r: print('no place for',net,x,y); return False
    g=[i for i in r[1] if short(b.it[i]['n'])=='GND' or b.it[i]['n'] in OWN and b.it[i]['n']!=N and not b.mov(b.it[i])]
    for i in g: lifted.add(b.it[i]['n'])
    b.drop(g); lifted.update(b.lift([i for i in r[1] if i in b.it])); b.via(N,x,y,w,h); print('placed',net,round(x,2),round(y,2),w); return True
for i in [i for i in b.byname[b.N('VBUS_S')] if i in b.it and b.it[i]['k']=='v' and math.dist(b.it[i]['xy'][:2],(61.35,58.95))<.1]: b.drop([i])
for i in list(b.byname[b.N('GND')]):                 # two ground vias beside the switch make room; their pads are tied again below
    q=b.it.get(i)
    if q and (q['k']=='v' and min(math.dist(q['xy'][:2],p) for p in ((61.0,59.6),(61.6,59.9)))<.1 or q['k']=='t' and any(q['g'].distance(Point(p))<.2 for p in ((61.0,59.6),(61.6,59.9)))): b.drop([i])
put('VBUS_S',61.33,59.2,.45,.25); put('VBUS_S',61.13,59.73,.45,.25); put('GND',62.15,59.98,.45,.25)
N=b.N('VBUS_S'); C=[(float(x),float(y)) for x in np.arange(70.2,71.16,.05) for y in np.arange(26.95,28.21,.05) if cost(N,x,y,.45,.25)]; best=[]
for c0 in C[::3]:                                  # as many as fit into the shunt's pad, 0.53 mm apart
    got=[c0]
    for c in sorted(C,key=lambda c:math.dist(c,c0)):
        if all(math.dist(c,q)>=.53 for q in got): got.append(c)
    if len(got)>len(best): best=got
print('in the shunt pad',len(C),'places,',best)
for x,y in best: put('VBUS_S',x,y,.45,.25)
def last():                                        # the shunt's and the switch's own vias go in last: a lift prunes vias that no pad holds yet
    for i in [i for i in b.byname[b.N('VBUS_S')] if i in b.it and b.it[i]['k']=='v' and (69.95<b.it[i]['xy'][0]<71.7 and 26<b.it[i]['xy'][1]<28.2 or min(math.dist(b.it[i]['xy'][:2],q) for q in ((61.45,59.55),(60.85,59.25)))<.1)]: b.drop([i])
    A=b.areas[:]; b.areas.clear(); put('VBUS',70.58,26.03,.45,.25); b.areas.extend(A)      # a second hole beside the jack's: the strip to the shunt is kept free for it
    for x,y in ((70.58,27.0),(70.58,27.5),(70.62,28.0),(70.1,27.95),(61.32,59.22),(61.5,59.72),(60.78,59.25)): 
        put('VBUS_S',x,y,.45,.25)
    for X,Y in ((47.65,187.4425),(90.15,187.4425)):    # a ground pad of the first filter in each bank: its nearest ground via stood 1.54 mm off
        G=b.N('GND'); C=sorted((math.dist((x,y),(X,Y)),x,y) for x in np.arange(X-1.3,X+1.3,.05) for y in np.arange(Y-1.3,Y+1.3,.05))
        for d,x,y in C:
            if d<.5: continue                             # not in the filter's own land
            r=cost(G,x,y,.45,.25)
            if r and not r[1]: b.via(G,x,y,.45,.25); print('ground via for the filter',round(x,2),round(y,2),round(d,2)); break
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
last()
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
