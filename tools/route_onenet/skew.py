# skew.py: sim/pair_skew.py's own measure on the router's model (its loader fed from memory): seconds instead of two minutes
import sys,os,pickle
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..')); BASE='../t/'+os.environ.get('BASE','i7')           # the board that the changes files start from
sys.path[:0]=[ROOT+'/sim',ROOT+'/sim/em_lib']
import pair_skew as PS
_base=None
def base():
    global _base
    if _base is None:
        import extract_rf as X
        p=BASE+'.kicad_pcb'; _base=pickle.load(open(p+'.pkl','rb'))[1]; _base=X._stack_keys(p,dict(_base)); _base['fills']=[]
    return _base
def bd(b):
    d=dict(base()); sx,sy=d['page_shift']; d['segs']=[]; d['vias']=[]
    for i,q in b.it.items():
        if q['k']=='t': d['segs'].append(dict(a=(q['xy'][0]-sx,q['xy'][1]-sy),b=(q['xy'][2]-sx,q['xy'][3]-sy),w=q['w'],layer=next(iter(q['ls'])),net=q['n']))
        elif q['k']=='v': d['vias'].append(dict(x=q['xy'][0]-sx,y=q['xy'][1]-sy,size=q['w'],drill=q['hole'],net=q['n']))
    import net_path as NP
    NP.X.load=lambda path:d
    return PS.Board('x')
def show(b,*keys,quiet=False,B=None):
    B=B or bd(b); out={}
    for name,kind,f,P,N in PS.ECP5_PAIRS:
        if keys and not any(k in name for k in keys): continue
        try: hp,hn=B.pair(P,N)
        except (ValueError,KeyError,StopIteration) as e: print(name,'ERROR',e); out[name]=None; continue
        tp,lp,vp=PS.delay(hp); tn,ln,vn=PS.delay(hn); rng=[PS.delay(hp,eo,ei)[0]-PS.delay(hn,eo,ei)[0] for eo in PS.EOUT_RANGE for ei in PS.EIN_RANGE]
        up,_=PS.uncoupled(hp,hn); un,_=PS.uncoupled(hn,hp); uj=[u for h in hp+hn for u in h.get('unjoined',[])]
        out[name]=(tp-tn,min(rng),max(rng),tp,tn); lim=.02e12/f
        if not quiet: print('%-46s P %6.1f %s %dv  N %6.1f %s %dv  skew %+6.1f [%+.1f %+.1f] lim %.0f %s unc %.1f %.1f %s'%(name[:46],tp,{k[:-3]:round(v,1) for k,v in lp.items()},vp,tn,{k[:-3]:round(v,1) for k,v in ln.items()},vn,tp-tn,min(rng),max(rng),lim,'ok' if max(abs(tp-tn),*map(abs,rng))<=lim else 'OVER',up,un,uj or ''))
    return out
if __name__=='__main__':
    from nudge import *
    b=load(sys.argv[1],sys.argv[2]) if len(sys.argv)>2 and sys.argv[2]!='-' else Board('../t/%s.json'%sys.argv[1]); show(b,*sys.argv[3:])
