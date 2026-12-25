# netin.py IN.kicad_pcb NETLIST PLACES.json CH.json|- OUT: a routed board brought up to a new netlist: parts added at the given places, pads' nets, values and fields set, one.py's copper changes laid
import pcbnew,json,sys,os,re
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../gen')); sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../tools'))
sys.argv.append('--inside'); import board as G
src,net,plc,chg,out=sys.argv[1:6]; b=pcbnew.LoadBoard(src); comps,nets=G.read_netlist(net); mm=pcbnew.VECTOR2I_MM; places=json.load(open(plc)) if plc!='-' else {}
pin={(r,p):n for n,q in nets.items() for r,p in q}; N=b.GetNetsByName()
for n in nets:
    if not N.has_key(n): b.Add(pcbnew.NETINFO_ITEM(b,n)); print('net',n)
b.BuildListOfNets(); N=b.GetNetsByName(); have={f.GetReference():f for f in b.GetFootprints()}
want={r:c for r,c in comps.items() if c['footprint'] and not c['footprint'].endswith(':')}
print('gone from the netlist',sorted(r for r in set(have)-set(want) if any(p.GetNetname() for p in have[r].Pads()))[:10])
def fields(f,c):
    ch=f.GetValue()!=c['value']; f.SetValue(c['value'])
    for k,v in c['fields'].items():
        if k in G.BOARD_FIELDS:
            q=f.GetFieldByName(k) if hasattr(f,'GetFieldByName') else None
            if q is None or q.GetText()!=v: ch=True
            f.SetField(k,v); q=f.GetFieldByName(k) if hasattr(f,'GetFieldByName') else f.GetField(k); q.SetVisible(False); q.SetLayer(pcbnew.B_Fab if f.IsFlipped() else pcbnew.F_Fab)
    return ch
for r in sorted((set(want)-set(have))|(set(places)&set(have))):
    p=places[r]; old=have.get(r)
    if old:
        if old.IsFlipped()!=(p['side']=='B'): old.Flip(old.GetPosition(),pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        f=old; f.SetPosition(mm(p['x'],p['y']))
    else:
        pcbnew.KIID.SeedGenerator(__import__('zlib').crc32(('dronechirp:'+r).encode())); f=G.load_fp(want[r]['footprint']); f.SetReference(r); fields(f,want[r]); b.Add(f); f.SetPosition(mm(p['x'],p['y']))
        if p['side']=='B': f.Flip(f.GetPosition(),pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    for a in (0,90,180,270):
        f.SetOrientationDegrees(a); q=next(q for q in f.Pads() if q.GetNumber()=='1').GetPosition()
        if abs(q.x/1e6-p['pad1'][0])<.02 and abs(q.y/1e6-p['pad1'][1])<.02: break
    else: raise SystemExit('no turn for '+r)
    f.Reference().SetVisible(False); have[r]=f; print('placed',r,p['side'],a,f.GetPosition().x/1e6,f.GetPosition().y/1e6)
for r,c in want.items():
    if fields(have[r],c): print('value or field',r,c['value'])
    if str(have[r].GetFPID().GetLibItemName())!=c['footprint'].split(':')[-1]: raise SystemExit('footprint of '+r)
    for p in have[r].Pads():
        n=pin.get((r,p.GetNumber()))
        if n and p.GetNetname()!=n: print('pad',r,p.GetNumber(),p.GetNetname(),'->',n); p.SetNet(N[n])
if chg!='-':
    d=json.load(open(chg)); g=set(d['gone']); k=0
    for t in list(b.GetTracks()):
        if t.m_Uuid.AsString() in g: b.Delete(t); k+=1
    pcbnew.KIID.SeedGenerator(20261224)
    for kind,n,l,xy,w,h in d['new']:
        if kind=='t': t=pcbnew.PCB_TRACK(b); t.SetStart(mm(xy[0],xy[1])); t.SetEnd(mm(xy[2],xy[3])); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(b.GetLayerID(l))
        else: t=pcbnew.PCB_VIA(b); t.SetPosition(mm(xy[0],xy[1])); t.SetWidth(pcbnew.FromMM(w)); t.SetDrill(pcbnew.FromMM(h))
        t.SetNet(N[n]); b.Add(t)
    print('taken off',k,'laid',len(d['new']))
b.Save(out)
