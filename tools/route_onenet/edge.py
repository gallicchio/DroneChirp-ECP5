# edge.py PCB: the top edge laid again from gen/outline.py (its recesses at the XT30 and the RJ45)
import pcbnew,sys,os,math
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../..'); sys.path.insert(0,os.path.join(R,'gen')); sys.path.insert(0,os.path.join(R,'tools')); p=sys.argv[1]; sys.argv=[sys.argv[0],'--inside']
import board as G, outline as O
b=pcbnew.LoadBoard(p); n=0
for d in list(b.GetDrawings()):
    if d.GetLayer()==pcbnew.Edge_Cuts and d.GetShape() in (pcbnew.SHAPE_T_SEGMENT,pcbnew.SHAPE_T_ARC):
        b.Delete(d); n+=1
slots,lace=O.SLOTS,getattr(O,'LACING',()); O.SLOTS=[]; O.LACING=(); before=set(id(x) for x in b.GetDrawings()); G.outline(b)
L=[d for d in b.GetDrawings() if d.GetLayer()==pcbnew.Edge_Cuts]; print('lines and arcs off',n,'edge items now',len(L)); b.Save(p)
