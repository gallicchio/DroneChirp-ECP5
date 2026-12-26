# narrow.py: joints of a net's copper on one layer narrower than W (KiCad's connection width), and patches over them
import sys; from targets import *; from shapely.ops import unary_union
def copper(b,net,l,win=None):
    I=[g for n,k,g in b.zones if n==net and k==l and (win is None or g.intersects(win))]+[b.it[i]['g'].buffer(0) for i in (b.byname[net] if win is None else b.near(win)) if i in b.it and b.it[i]['n']==net and l in b.it[i]['ls'] and (win is None or b.it[i]['g'].intersects(win))]
    U=unary_union(I); return U if win is None else U.intersection(win)
def necks(b,net,l,W=.12,win=None):
    """[(x, y, width)]: copper narrower than W between two edges: of two rings (outline, holes), or of one ring where thinner copper would fall apart"""
    from shapely.ops import nearest_points
    U=copper(b,net,l,win); out=[]
    for g in getattr(U,'geoms',[U]):
        if g.is_empty: continue
        R=[LineString(g.exterior.coords)]+[LineString(h.coords) for h in g.interiors if Polygon(h).area>1e-4]; T=STRtree(R)
        for i,r in enumerate(R):
            for j in T.query(r,predicate='dwithin',distance=W-.0011):
                if j>i:
                    p,q=nearest_points(r,R[j]); m=Point((p.x+q.x)/2,(p.y+q.y)/2)
                    if g.buffer(.0005).covers(LineString([p,q])) if g.area<50 else g.covers(m): out.append((round(m.x,3),round(m.y,3),round(p.distance(q),4)))
        E=g.buffer(-(W/2-.0006),quad_segs=8); P=[k for k in getattr(E,'geoms',[E]) if not k.is_empty]; TP=STRtree(P)
        for i,p in enumerate(P):
            for j in TP.query(p,predicate='dwithin',distance=W):
                if j>i:
                    a,c=nearest_points(p,P[j]); m=LineString([a,c]).centroid
                    if g.covers(m): out.append((round(m.x,3),round(m.y,3),'x'))
    return out
if __name__=='__main__':
    b=Board('../t/%s.json'%sys.argv[1])
    for a in sys.argv[2:]:
        n,l=a.split(':'); print(n,l,necks(b,b.N(n),l+'.Cu'))
