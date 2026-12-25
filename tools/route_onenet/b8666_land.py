# b8666_land.py IN OUT: the B8666's rows at +-0.4625 (0.25 x 0.275 mm), bars 0.25 tall; U1305's pins 2, 4 and the like 0.25 tall; the track ends on a row go with it
import pcbnew,sys,math
b=pcbnew.LoadBoard(sys.argv[1]); mm=pcbnew.FromMM; V=pcbnew.VECTOR2I; REFS=['FL2301','FL2302','FL2303','FL3301','FL3302','FL3303']; np=0; ends=[]
for r in REFS:
    f=b.FindFootprintByReference(r); a=f.GetOrientation(); o=f.GetPosition(); assert 'SMD1713' in f.GetFPIDAsString()
    f.SetLibDescription("RF360 1.7x1.3 mm 10-pad SAW (B8666); RF360's land pattern as drawn (data sheet of September 2016, page 4); ANT 1, CELL 9, GNSS 4, every ground 2")
    def loc(p):
        q=V(p.x-o.x,p.y-o.y); q=pcbnew.VECTOR2I(q); t=-a.AsRadians(); x=q.x/1e6; y=q.y/1e6      # board -> part frame
        return x*math.cos(-t)-y*math.sin(-t), x*math.sin(-t)+y*math.cos(-t)
    def glo(x,y):
        t=a.AsRadians(); return V(o.x+mm(x*math.cos(-t)-y*math.sin(-t)),o.y+mm(x*math.sin(-t)+y*math.cos(-t)))
    for p in f.Pads():
        q=p.GetFPRelativePosition(); x,y=q.x/1e6,q.y/1e6
        lx,ly=loc(p.GetPosition()); assert abs(lx-x)<.002 and abs(ly-y)<.002,(r,x,y,lx,ly)
        if abs(abs(y)-.3375)<.001: p.SetFPRelativePosition(V(mm(x),mm(math.copysign(.4625,y)))); p.SetSize(V(mm(.25),mm(.275)))
        else: assert abs(y)<.001; p.SetSize(V(mm(.6 if x<0 else .5),mm(.25)))
        np+=1
    for t in b.GetTracks():
        if t.GetClass()!='PCB_TRACK' or t.GetLayer()!=pcbnew.F_Cu: continue
        for g,s in ((t.GetStart,t.SetStart),(t.GetEnd,t.SetEnd)):
            x,y=loc(g())
            if abs(x)<=1.3 and abs(abs(y)-.3375)<=.004: s(glo(x,math.copysign(.4625,y))); ends.append((r,round(x,2),round(y,2)))
f=b.FindFootprintByReference('U1305'); k=0
for p in f.Pads():
    if p.GetNumber() in('2','4'): p.SetSize(V(mm(.7),mm(.25))); k+=1
for t in b.GetTracks():
    if t.GetClass()=='PCB_VIA' and t.GetNetname()=='GND':
        q=t.GetPosition()
        for y in (189.7225,191.7225):
            if abs(q.x/1e6-91.05)<.003 and abs(q.y/1e6-y)<.003: t.SetPosition(V(mm(90.99),q.y)); print('via moved',y)
print(np,'pads,',len(ends),'track ends',ends,'U1305 pads',k); b.Save(sys.argv[2])
