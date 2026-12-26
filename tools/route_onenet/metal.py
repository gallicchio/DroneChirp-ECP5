# metal.py BOARD OUT.json: the metal bodies of tools/under_metal.py as walls for one.py: [ref, layer, polygon grown by NEAR, the nets that may stand there]
import sys,json,os; R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..')); sys.path[:0]=[R+'/tools',R+'/gen']; sys.argv.insert(1,'--inside')
import pcbnew,under_metal as U
b=pcbnew.LoadBoard(sys.argv[2]); out=[]
for f in b.GetFootprints():
    n=str(f.GetFPID().GetLibItemName())
    if n not in U.BODY: continue
    own=sorted({p.GetNetname() for p in f.Pads()}-{''}); side=pcbnew.B_Cu if f.IsFlipped() else pcbnew.F_Cu; kind=U.BODY[n][2]
    m=U.body(f,U.NEAR); L=m.Outline(0); O=[[L.CPoint(i).x/1e6,L.CPoint(i).y/1e6] for i in range(L.PointCount())]; P=[O]
    if kind[0]=='frame':
        H=m.Hole(0,0); I=[[H.CPoint(i).x/1e6,H.CPoint(i).y/1e6] for i in range(H.PointCount())]; x0,x1,y0,y1=min(p[0] for p in O),max(p[0] for p in O),min(p[1] for p in O),max(p[1] for p in O); a0,a1,c0,c1=min(p[0] for p in I),max(p[0] for p in I),min(p[1] for p in I),max(p[1] for p in I)
        P=[[[u,v],[w,v],[w,z],[u,z]] for u,v,w,z in ((x0,y0,x1,c0),(x0,c1,x1,y1),(x0,y0,a0,y1),(a1,y0,x1,y1))]
    for lay in ((pcbnew.F_Cu,pcbnew.B_Cu) if U.BODY[n][0]=='both' else (side,)):
        for p in P: out.append([f.GetReference(),b.GetLayerName(lay),p,own])
json.dump(out,open(sys.argv[3],'w')); print(len(out),sorted({o[0] for o in out}))
