# stitch2.py NAME CH OUT: ground vias where they are free: in the exposed pads, beside every fast via, beside every ground pad.  Nothing is moved
import sys; from nudge import *
b=load(*sys.argv[1:3]); g0=list(b.gone); new0=[i for i in b.new]; G=[b.it[i]['xy'][:2] for i in b.byname['GND'] if b.it[i]['k']=='v']; C=collections.Counter()
FASTV=[LineString([b.it[i]['xy'][:2],b.it[i]['xy'][2:]]) for i in b.it if b.it[i]['k']=='t' and b.cls.get(b.it[i]['n']) in ('RF','DIFF') and b.it[i]['xy'][:2]!=b.it[i]['xy'][2:]]
def free(px,py,D,H,inpad=False):
    i=b.add('v','GND',b.layers,[px,py]*2,D,H,False,None); w=bad(b,i); b.byname['GND'].remove(i); del b.it[i]
    return not w and (inpad or not any(b.it[j]['k']=='p' and b.it[j]['g'].distance(Point(px,py))<D/2+.05 for j in b.near(Point(px,py).buffer(D/2+.1))))
def put(px,py,D,H,why): b.via('GND',px,py,D,H); G.append((px,py)); C[why]+=1
near=lambda x,y:min(math.dist(g,(x,y)) for g in G)
pads=[b.it[i] for i in b.byname['GND'] if b.it[i]['k']=='p']
for q in pads:                                                          # exposed pads
    a=q['g'].area
    if a<1.2 or q['hole'] or len(q['ls'])>2: continue
    want=min(9,max(2,int(a/1.0))); have=sum(q['g'].buffer(.01).contains(Point(p)) for p in G); x0,y0,x1,y1=q['g'].bounds
    if have>=want: continue
    for D,H in ((.45,.25),(.35,.2),(.3,.15)):
        for x in np.arange(x0+D/2+.02,x1-D/2-.01,.15):
            for y in np.arange(y0+D/2+.02,y1-D/2-.01,.15):
                if have<want and all(math.dist(p,(x,y))>.75 for p in G) and q['g'].contains(Point(x,y).buffer(D/2)) and free(round(x,3),round(y,3),D,H,True): put(round(x,3),round(y,3),D,H,'exposed pad'); have+=1
    if have<2: C['exposed pad under 2']+=1; print('EP',q['w'],'%.1f mm2'%a,have)
def ring(x,y,r0,r1,why,ok=lambda *p:True):
    for D,H in ((.45,.25),(.35,.2),(.3,.15)):
        for r in np.arange(r0,r1+.001,.08):
            for a in range(24):
                px,py=round(x+r*math.cos(a*math.pi/12),3),round(y+r*math.sin(a*math.pi/12),3)
                if ok(px,py) and free(px,py,D,H): put(px,py,D,H,why); return True
    C[why+': no room']+=1; return False
for i in [i for i in b.it if b.it[i]['k']=='v']:
    c=b.cls.get(b.it[i]['n'],'Default'); x,y=b.it[i]['xy'][:2]
    if c in ('RF','DIFF') and near(x,y)>.98: ring(x,y,.45,.97,'fast via')
    elif c in ('HS','USB','MDI') and near(x,y)>1.45: ring(x,y,.45,1.4,'HS via')
for q in pads:
    if len(q['ls'])>2 or q['hole']: continue
    d=min(q['g'].distance(Point(g)) for g in G)
    if d>1.45:
        c=q['g'].centroid; x0,y0,x1,y1=q['g'].bounds; r=max(x1-x0,y1-y0)/2; ring(c.x,c.y,r+.2,r+1.3,'ground pad',lambda a,e:q['g'].distance(Point(a,e))<1.4)
print(dict(C)); b.gone=g0; b.save('../t/%s.ch.json'%sys.argv[3])
