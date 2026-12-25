# switch.py IN OUT: filled areas on the converters' switch nodes, in place of the 0.2 mm tracks that carried their amperes (2026-12-24, a reviewer's C1)
import pcbnew,sys
b=pcbnew.LoadBoard(sys.argv[1]); mm=pcbnew.VECTOR2I_MM; F=pcbnew.F_Cu; NB=b.GetNetsByName(); full={str(n).split('/')[-1]:str(n) for n in NB.keys()}
# net: outline(s) on F.Cu, millimetres; the boxes in which its old tracks go
A={'B5_SW':[[(46.5,50.6),(50.35,50.6),(51.3,52.1),(51.3,54.35),(49.0,54.35),(49.0,54.2),(46.5,54.2)]],
   'B3_SW':[[(86.6,60.3),(88.17,60.3),(88.17,65.2),(87.73,65.2),(87.73,63.0),(87.05,62.5),(86.6,61.9)]],
   'C_SW':[[(85.4,81.1),(86.9,81.1),(86.9,82.4),(86.4,82.9),(86.4,86.0),(85.4,86.0)]],
   'H5_SW':[[(98.7,62.0),(101.2,62.0),(101.2,64.3),(100.9,64.6),(100.9,66.7),(99.2,66.7),(99.2,64.6),(98.7,64.0)]]}
gone=0
old=[z for z in b.Zones() if z.GetZoneName().startswith('switch')]            # old areas of an earlier run
for z in old: b.Delete(z)
for n,O in A.items():
    net=NB[full[n]]
    for o in O:
        s=pcbnew.SHAPE_POLY_SET(); s.NewOutline(); [s.Append(mm(*p)) for p in o]; off=[]
        for t in b.GetTracks():                                  # its own thin tracks inside the area
            if t.GetNetCode()==net.GetNetCode() and t.Type()!=pcbnew.PCB_VIA_T and t.GetLayer()==F and s.Contains(t.GetStart(),-1,20000) and s.Contains(t.GetEnd(),-1,20000): off.append(t); gone+=1
        for t in off: b.Delete(t)
        z=pcbnew.ZONE(b); z.SetLayer(F); z.SetNet(net); q=z.Outline(); q.NewOutline(); [q.Append(mm(*p)) for p in o]; z.SetLocalClearance(pcbnew.FromMM(.15)); z.SetMinThickness(pcbnew.FromMM(.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS); z.SetAssignedPriority(50); z.SetZoneName('switch '+n); z.SetLocked(True); b.Add(z)
print([z.GetZoneName() for z in b.Zones() if z.GetZoneName().startswith('switch')]); print('switch areas',len(A),'tracks taken off',gone); b.Save(sys.argv[2])
