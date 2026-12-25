# dump1.py BOARD OUT.json: a board's copper as json (absolute mm), for one.py
import pcbnew,json,sys
b=pcbnew.LoadBoard(sys.argv[1]); mm=lambda v:round(v/1e6,6); CU=list(b.GetEnabledLayers().CuStack()); N=b.GetLayerName
o=dict(tracks=[],vias=[],pads=[],zones=[],pours=[],areas=[],edge=[],cls={},layers=[N(l) for l in CU])
ch=lambda c:[[mm(c.CPoint(k).x),mm(c.CPoint(k).y)] for k in range(c.PointCount())]
for t in b.GetTracks():
    n=t.GetNetname(); u=t.m_Uuid.AsString()
    if t.Type()==pcbnew.PCB_VIA_T: o['vias'].append([n,mm(t.GetX()),mm(t.GetY()),mm(t.GetWidth(pcbnew.F_Cu)),mm(t.GetDrill()),t.IsLocked(),u])
    else:
        P=[t.GetStart()]+([t.GetMid()] if t.Type()==pcbnew.PCB_ARC_T else [])+[t.GetEnd()]
        for a,c in zip(P,P[1:]): o['tracks'].append([n,N(t.GetLayer()),mm(a.x),mm(a.y),mm(c.x),mm(c.y),mm(t.GetWidth()),t.IsLocked(),u])
for f in b.GetFootprints():
    for p in f.Pads():
        ls=[l for l in CU if p.IsOnLayer(l)]
        if not ls and not p.GetDrillSize().x: continue
        for l in ([ls[0]] if len(ls)>1 else ls) or CU[:1]:
            poly=p.GetEffectivePolygon(l,pcbnew.ERROR_INSIDE)
            pts=ch(poly.COutline(0)) if poly.OutlineCount() else []
            o['pads'].append([p.GetNetname(),f.GetReference()+'.'+p.GetNumber(),[N(q) for q in ls],mm(p.GetPosition().x),mm(p.GetPosition().y),pts,mm(max(p.GetDrillSize().x,p.GetDrillSize().y))])
for z in list(b.Zones())+[z for f in b.GetFootprints() for z in f.Zones()]:
    ls=[l for l in z.GetLayerSet().Seq() if l in CU]
    if z.GetIsRuleArea():
        if z.GetZoneName().startswith(('launch ','mmcx ','bridge ')):
            o.setdefault('keep',[]).append([z.GetZoneName(),[N(l) for l in ls],ch(z.Outline().COutline(0))])
        if z.GetDoNotAllowTracks() or z.GetDoNotAllowVias():
            for i in range(z.Outline().OutlineCount()): o['areas'].append([z.GetDoNotAllowTracks(),z.GetDoNotAllowVias(),[N(l) for l in ls],ch(z.Outline().COutline(i)),z.GetZoneName()])
        continue
    for l in ls:
        ps=z.GetFilledPolysList(l)
        for i in range(ps.OutlineCount()): o['zones'].append([z.GetNetname(),N(l),ch(ps.COutline(i)),[ch(ps.CHole(i,h)) for h in range(ps.HoleCount(i))]])
for d in list(b.GetDrawings())+[g for f in b.GetFootprints() for g in f.GraphicalItems()]:
    if d.GetLayer()==pcbnew.Edge_Cuts and hasattr(d,'GetEffectiveShape'):
        q=pcbnew.SHAPE_POLY_SET(); d.TransformShapeToPolygon(q,pcbnew.Edge_Cuts,1000,1000,pcbnew.ERROR_INSIDE)
        for i in range(q.OutlineCount()): o['edge'].append(ch(q.COutline(i)))
for t,(k,n) in enumerate(b.GetNetsByName().items()): o['cls'][str(k)]=n.GetNetClassName().split(',')[0]
json.dump(o,open(sys.argv[2],'w')); print({k:len(v) for k,v in o.items()})
