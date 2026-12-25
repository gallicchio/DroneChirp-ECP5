# crt.py PCB OUT: every footprint's courtyard and place
import pcbnew,json,sys
b=pcbnew.LoadBoard(sys.argv[1]); o=[]
for f in b.GetFootprints():
    f.BuildCourtyardCaches()
    for l,n in ((pcbnew.F_CrtYd,'F'),(pcbnew.B_CrtYd,'B')):
        p=f.GetCourtyard(l)
        for k in range(p.OutlineCount()):
            c=p.Outline(k); o.append([f.GetReference(),n,[[c.CPoint(i).x/1e6,c.CPoint(i).y/1e6] for i in range(c.PointCount())]])
json.dump(o,open(sys.argv[2],'w')); print(len(o))
