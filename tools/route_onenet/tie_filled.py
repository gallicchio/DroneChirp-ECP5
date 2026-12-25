# tie_filled.py NAME OUT: on a filled board's dump (its pours are the real ones): ground pads that lost their plane get a via, every net in pieces is joined, dead copper goes
from nudge import *
b=Board('../t/%s.json'%sys.argv[1]); P=b.open('GND'); print('ground pieces with pads',len(P),[[(b.it[i]['u'],[round(v,2) for v in b.it[i]['g'].bounds[:2]]) for i in p if b.it[i]['k']=='p'][:4] for p in P[:-1]])
L=set()
if len(P)>1: r=tie(b); L=set(r[0] if isinstance(r,tuple) else r)
O=[n for n in list(b.byname) if short(n)!='GND' and n and len(b.open(n))>1]; print('open',[short(n) for n in O],'lifted',[short(n) for n in L]); L|=set(O); L=[n for n in L if short(n)!='GND' and len(b.open(n))>1]
print('LEFT',b.push(L,secs=200,dearz=8.),'ground pieces now',len(b.open('GND')))
k=0
for n in {b.it[i]['n'] for i in b.new if i in b.it}|set(L):
    if short(n)=='GND': continue
    for p in b.pieces(n):
        if not any(b.it[i]['k']=='p' for i in p): b.drop([i for i in p if i in b.it]); k+=1
print('dead pieces off',k); b.save('../t/%s.ch.json'%sys.argv[2])
