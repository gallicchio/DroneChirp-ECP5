# apply_pours.py IN CH.json ZONES.json OUT: one.py's changes and new pours [net, layer, outline] in one step, all pours emptied before saving:
# a new via in an old pour's copper, with no track or pad of its own net on it, would take the pour's net when KiCad next loads the board
import pcbnew,json,sys
b=pcbnew.LoadBoard(sys.argv[1]); mm=pcbnew.VECTOR2I_MM; N=b.GetNetsByName(); Z=json.load(open(sys.argv[3])); F=pcbnew.FromMM; d=json.load(open(sys.argv[2])); g=set(d['gone']); k=0
for z in b.Zones(): z.UnFill()
for t in list(b.GetTracks()):
    if t.m_Uuid.AsString() in g: b.Delete(t); k+=1
for kind,n,l,xy,w,h in d['new']:
    if kind=='t': t=pcbnew.PCB_TRACK(b); t.SetStart(mm(xy[0],xy[1])); t.SetEnd(mm(xy[2],xy[3])); t.SetWidth(F(w)); t.SetLayer(b.GetLayerID(l))
    else: t=pcbnew.PCB_VIA(b); t.SetPosition(mm(xy[0],xy[1])); t.SetWidth(F(w)); t.SetDrill(F(h))
    t.SetNet(N[n]); b.Add(t)
print('taken off',k,'laid',len(d['new']))
old=[z for z in b.Zones() if not z.GetIsRuleArea()]; top=max(z.GetAssignedPriority() for z in old); print('highest priority',top)
for i,(n,l,p) in enumerate(Z):
    z=pcbnew.ZONE(b); z.SetLayer(b.GetLayerID(l)); z.SetNet(N[n]); s=z.Outline(); s.NewOutline()
    for x,y in p: s.Append(mm(x,y))
    z.SetLocalClearance(F(.15)); z.SetMinThickness(F(.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetAssignedPriority(top+1+i); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS); z.SetZoneName('POWER:%s:%s'%(n.split('/')[-1],l))
    for o in list(old):
        c=o.Outline().COutline(0)
        if o.GetNetname()==n and o.GetLayer()==z.GetLayer() and any(z.Outline().Collide(c.CPoint(k)) for k in range(c.PointCount())): print('old pour off',n,l); old.remove(o); b.Delete(o)
    b.Add(z)
b.Save(sys.argv[4]); print('pours',len(Z))
