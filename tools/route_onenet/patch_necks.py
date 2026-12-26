# patch_necks.py IN DUMP OUT NET:LAYER...: the narrow joints of the filled board DUMP covered by short tracks along the copper
from narrow import *
b=load(os.environ.get('BASE','i7'),sys.argv[1]); f=Board('../t/%s.json'%sys.argv[2]); b.zones=f.zones; b.fast=.151
def wrong(i): return [j for j in bad(b,i) if b.it[j]['n']!=b.it[i]['n']]
for a in sys.argv[4:]:
    net,l=a.split(':'); l+='.Cu'; n=b.N(net)
    for x,y,w0 in necks(f,f.N(net),l):
        win=box(x-.9,y-.9,x+.9,y+.9); P=[k for k in necks(b,n,l,win=win) if math.dist(k[:2],(x,y))<.35]; best=None
        if not P: print('gone',a,x,y); continue
        for W in (.2,.15,.25):
            for r in (.15,.2,.3,.4):
                for t in np.arange(0,math.pi,math.pi/12):
                    for ox,oy in ((0,0),(.06,0),(-.06,0),(0,.06),(0,-.06)):
                        dx,dy=r*math.cos(t),r*math.sin(t); i=b.lay(net,l,[x+ox-dx,y+oy-dy,x+ox+dx,y+oy+dy],W); c=9
                        U=copper(b,n,l,win); ends=all(sum(g.distance(Point(p))<W/2 for g in [z for m,k,z in b.zones if m==n and k==l]) for p in ((x+ox-dx,y+oy-dy),(x+ox+dx,y+oy+dy))) if net=='GND' else True
                        if not wrong(i) and ends: c=len([k for k in necks(b,n,l,win=win) if math.dist(k[:2],(x,y))<.6])
                        b.drop([i])
                        if c<len(P) and (best is None or c<best[0]): best=(c,ox,oy,dx,dy,W)
                        if best and best[0]==0: break
                    if best and best[0]==0: break
                if best and best[0]==0: break
            if best and best[0]==0: break
        print(a,(x,y),w0,'->',best and [round(q,3) for q in best])
        if best: c,ox,oy,dx,dy,W=best; b.lay(net,l,[x+ox-dx,y+oy-dy,x+ox+dx,y+oy+dy],W)
b.save('../t/%s.ch.json'%sys.argv[3])
