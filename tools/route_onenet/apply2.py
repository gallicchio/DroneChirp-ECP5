# apply2.py IN CHANGES.json OUT: one.py's changes on the KiCad board, every pour emptied first (a new via in an old pour would take that pour's net on the next load)
import pcbnew,json,sys
b=pcbnew.LoadBoard(sys.argv[1]); d=json.load(open(sys.argv[2])); g=set(d['gone']); mm=lambda x,y:pcbnew.VECTOR2I_MM(float(x),float(y)); N=b.GetNetsByName(); k=0
for z in b.Zones(): z.UnFill()
for r,(x,y,rot,*_) in d.get('parts',{}).items():
    f=b.FindFootprintByReference(r); f.SetOrientationDegrees(rot); f.SetPosition(mm(x,y)); print('part',r,x,y,rot)
for t in list(b.GetTracks()):
    if t.m_Uuid.AsString() in g: b.Delete(t); k+=1
for kind,n,l,xy,w,h in d['new']:
    if kind=='t': t=pcbnew.PCB_TRACK(b); t.SetStart(mm(xy[0],xy[1])); t.SetEnd(mm(xy[2],xy[3])); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(b.GetLayerID(l))
    else: t=pcbnew.PCB_VIA(b); t.SetPosition(mm(xy[0],xy[1])); t.SetWidth(pcbnew.FromMM(w)); t.SetDrill(pcbnew.FromMM(h))
    t.SetNet(N[n]); b.Add(t)
b.Save(sys.argv[3]); print('taken off',k,'laid',len(d['new']))
