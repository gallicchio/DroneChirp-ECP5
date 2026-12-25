# fin.py NAME OUT [secs]: the last pass: dead copper off, faults lifted, supply vias nudged, launch voids and switch areas cleared, islands tied, all laid again
import sys; from nudge import *
from shapely.affinity import translate
n,o=sys.argv[1:3]; b=Board('../t/%s.json'%n); d=json.load(open('../t/%s.kicad_refill.json'%n)); U={q['u']:i for i,q in b.it.items() if isinstance(q['u'],str)}
for q in b.it.values():
    if q['k']!='p' and short(q['n']) in ('PPS_GPSDO','PMCU_SDA','PMCU_SCL','TX_EN','RX_SEL','GNSS_EN','PMCU_NRST'): q['lock']=False
SW={'B5_SW':[(46.5,50.6),(50.35,50.6),(51.3,52.1),(51.3,54.35),(49.0,54.35),(49.0,54.2),(46.5,54.2)],'B3_SW':[(86.6,60.3),(88.17,60.3),(88.17,65.2),(87.73,65.2),(87.73,63.0),(87.05,62.5),(86.6,61.9)],
    'C_SW':[(85.4,81.1),(86.9,81.1),(86.9,82.4),(86.4,82.9),(86.4,86.0),(85.4,86.0)],'H5_SW':[(98.7,62.0),(101.2,62.0),(101.2,64.3),(100.9,64.6),(100.9,66.7),(99.2,66.7),(99.2,64.6),(98.7,64.0)]}
for k,p in SW.items(): b.keep.append(('switch '+k,['F.Cu'],Polygon(p),{b.N(k)}))
def deadwood():
    k=0
    for q in list(b.byname):
        if not q or q=='GND': continue
        for p in b.pieces(q):
            if not any(b.it[i]['k']=='p' for i in p) and not (short(q).startswith('+') and any(b.it[i]['lock'] for i in p)): k+=len(p); b.drop(p)
    return k
print('dead copper off',deadwood())
def usb():
    m=b.N('USB_DP_F'); b.drop([i for i in b.byname[m] if b.it[i]['k']=='t' and b.it[i]['w']<.13 and b.it[i]['g'].intersects(box(74,28.9,74.6,30.3))]); b.track(m,'F.Cu',[(74.25,30.12),(74.25,29.15),(74.36,29.05)],.15)
if n=='f8': usb()
dang=0
for v in d['violations']:                                               # ends in nothing: off, if no pad loses its net
    if v['type'] not in ('track_dangling','via_dangling'): continue
    for u in v['items']:
        i=U.get(u['uuid'])
        if i is None or i not in b.it: continue
        q=b.it[i]; m=q['n']; k0=len(b.open(m)); z=b.snap(); b.drop([i])
        if len(b.open(m))>k0: b.back(z)
        else: dang+=1
print('dangling off',dang)
for i,q in list(b.it.items()):
    if q['k']=='t' and q['w']<.1195 and short(q['n'])=='PMCU_SDA': lk=q['lock']; b.drop([i]); b.lay(q['n'],sorted(q['ls'])[0],q['xy'],.12)
if n=='f8':                                                             # the 3.3 V trunk 0.1 mm narrower beside TX2_P's via, so that the via can stand midway between TX1's lines
    for i in list(b.near(Point(78.4,105.65).buffer(.3))):
        q=b.it.get(i)
        if q and short(q['n'])=='+3V3' and q['k']=='t' and q['w']>1.4: lk=q['lock']; b.drop([i]); k=b.lay(q['n'],'In4.Cu',q['xy'],1.4); b.it[k]['lock']=lk; print('trunk',q['xy'],q['w'],'-> 1.4')
neck=0
for v in d['violations']:                                               # same-net necks: a short piece from the end to the middle of what it only grazes
    if v['type']!='connection_width' or len(v['items'])<2: continue
    I=[]
    for u in v['items']:
        i=U.get(u['uuid'])
        if i is None: i=next((j for j in b.near(Point(u['pos']['x'],u['pos']['y']).buffer(.02)) if b.it[j]['k']=='p' and abs(b.it[j]['u'][0]-u['pos']['x'])<.01 and abs(b.it[j]['u'][1]-u['pos']['y'])<.01),None)
        if i in b.it: I.append(i)
    T=[i for i in I if b.it[i]['k']=='t']
    if len(I)<2 or not T: print('  neck left',[u['description'][:40] for u in v['items']]); continue
    t=min(T,key=lambda i:b.it[i]['w']); o_=[i for i in I if i!=t][0]; q,r=b.it[t],b.it[o_]; E=[q['xy'][:2],q['xy'][2:]]
    c=list(r['xy'][:2]) if r['k']=='v' else list(r['u']) if r['k']=='p' else None
    e=min(E,key=lambda e:Point(e).distance(r['g'].centroid if c is None else Point(c)))
    if c is None: g=LineString([r['xy'][:2],r['xy'][2:]]) if r['xy'][:2]!=r['xy'][2:] else Point(r['xy'][:2]); w_=g.interpolate(g.project(Point(e))) if g.geom_type=='LineString' else g; c=[w_.x,w_.y]
    if math.dist(e,c)<1e-3 or math.dist(e,c)>1.2: print('  neck left',short(q['n']),e,c); continue
    k=b.lay(q['n'],sorted(q['ls']&r['ls'])[0],[e[0],e[1],c[0],c[1]],max(q['w'],.12))
    if bad(b,k): b.drop([k]); print('  neck left',short(q['n']),e)
    else: neck+=1
print('necks mended',neck)
lift=set(); hand=[]
for v in d['violations']:
    if v['type'] not in ('clearance','hole_clearance','hole_to_hole','shorting_items','tracks_crossing','copper_edge_clearance','items_not_allowed'): continue
    I=[U[i['uuid']] for i in v['items'] if i['uuid'] in U and U[i['uuid']] in b.it]; M=[i for i in I if b.mov(b.it[i])]
    if M: lift|=set(M)
    else: hand.append(I)
for name,ls,g,own in b.keep:                                            # copper of other nets in a launch void or a switch area
    if name[0]=='b': continue
    for i in b.near(g):
        q=b.it[i]
        if q['k']!='p' and q['n'] not in own and q['n']!='GND' and q['ls']&set(ls) and q['g'].intersects(g):
            if q['k']=='v' and name[:6]!='switch': continue
            print('  in',name,':',short(q['n']),q['k'],[round(c,2) for c in q['xy']],'lifted' if b.mov(q) else 'STAYS'); lift|={i} if b.mov(q) else set()
for I in hand:                                                          # nudge
    ok=False; I=[i for i in I if i in b.it]
    if not I: continue
    u=[i for i in I if b.it[i]['k']=='t' and b.cls.get(b.it[i]['n'])=='USB' and not b.it[i]['lock']]
    if u: m=b.it[u[0]]['n']; b.drop(u); print('  again',short(m),b.join(m,w=.127,margin=4)); continue
    for i in sorted((i for i in I if b.it[i]['k']=='v'),key=lambda i:b.it[i]['n']!='GND'):
        q=b.it[i]; x,y=q['xy'][:2]; best=None
        for r in np.arange(.005,.081,.005):
            for a in range(16):
                dx,dy=r*math.cos(a*math.pi/8),r*math.sin(a*math.pi/8)
                if not [j for j in bad(b,i,translate(q['g'],dx,dy),[x+dx,y+dy]*2) if j not in lift]: best=(dx,dy); break
            if best: break
        if best:
            L,D,H=q['lock'],q['w'],q['hole']; m=q['n']; b.drop([i]); k=b.via(m,x+best[0],y+best[1],D,H); b.it[k]['lock']=L; print('  nudged',short(m),'%.2f %.2f by %.3f'%(x,y,math.hypot(*best))); ok=True; break
    if not ok: print('  BY HAND',[[(short(b.it[j]['n']),b.it[j]['k'],b.it[j]['w'],sorted(b.it[j]['ls'])[0]) for j in bad(b,i)] for i in I if b.it[i]['k']=='v'],[(short(b.it[i]['n']),b.it[i]['k'],b.it[i]['w'],[round(c,2) for c in b.it[i]['xy'][:2]]) for i in I])
own={q for q in ('PHY_REG_OUT',) if n=='f7'}
for q in own:                                                           # the PHY's converter: wide and on the front only
    b.drop([i for i in b.byname[b.N(q)] if b.it[i]['k']!='p'])
    for w in (.4,.3,.25,.2):
        if b.join(q,w=w,viacost=60,margin=4,soft=collections.defaultdict(lambda:4.)): h=b.clash(q,b.made); [lift.update(j) for j in h.values()]; print('  ',q,'laid at',w,'over',[short(x) for x in h]); break
    for i in b.byname[b.N(q)]:
        if b.it[i]['k']!='p': b.it[i]['lock']=True
nets=b.lift([i for i in lift if i in b.it]); print('lifted',len(lift),'of',len(nets)); z=b.snap(); D={}
for k in range(10):
    nets,left=tie(b,dearly=D); O=[q for q in list(b.byname) if q and q!='GND' and short(q) not in SW and len(b.open(q))>1]; print('open',[short(q) for q in O]); l=b.push(O,tries=1500,secs=300); print('== round',k,'left',l,'gnd',left)
    if not l: break
    for q in l: D[q]=D.get(q,0)+400.
    if k<9: b.back(z)
print('dead copper off',deadwood()); b.save('../t/%s.ch.json'%o)
