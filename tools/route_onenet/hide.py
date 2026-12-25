# hide.py PCB REF..: these references leave the silkscreen (they would cross another part's lines)
import pcbnew,sys
b=pcbnew.LoadBoard(sys.argv[1])
for r in sys.argv[2:]: b.FindFootprintByReference(r).Reference().SetVisible(False)
b.Save(sys.argv[1])
