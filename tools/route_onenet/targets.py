# targets.py: the ground-via rules of tools/launch_check.py (--return-vias) and tools/rules_check.py on one.py's model, in seconds
import os; from pair import *; import skew
REF={'F.Cu':{'In1.Cu'},'In2.Cu':{'In1.Cu','In3.Cu'},'In4.Cu':{'In3.Cu'},'In5.Cu':{'In6.Cu'},'B.Cu':{'In6.Cu'}}; PL={'In1.Cu','In3.Cu','In6.Cu'}
def fastnets(b):
    """The nets of every leg in sim/pair_skew.py's list, and the injection lines."""
    c='../t/fastnets.json'                                            # (the netlist does not change here: 50 s saved each time)
    if os.path.exists(c): S=set(json.load(open(c))); return {n for n in b.byname if short(n) in S or 'INJ' in n}
    B=skew.bd(b); S=set()
    import pair_skew as PS
    for p in PS.PAIRS_BY_BOARD['DroneChirp-ECP5']:
        for spec in p[3:5]:
            try: S.update(h['net'] for h in B.leg(spec) if 'net' in h)
            except (ValueError,KeyError,StopIteration): pass
    short_={n.split('/')[-1] for n in S}; json.dump(sorted(short_),open(c,'w')); return {n for n in b.byname if short(n) in short_ or 'INJ' in n}
def gnds(b): return [b.it[i]['xy'][:2] for i in b.byname['GND'] if b.it[i]['k']=='v']
def thp(b): return [b.it[i] for i in b.byname['GND'] if b.it[i]['k']=='p' and b.it[i]['hole']]
def layers(b,i):
    q=b.it[i]; J=set(); p=Point(q['xy'][:2])
    for j in b.near(q['g'].buffer(.02)):
        r=b.it[j]
        if j==i or r['n']!=q['n']: continue
        if r['k']=='t' and min(math.dist(r['xy'][:2],q['xy'][:2]),math.dist(r['xy'][2:],q['xy'][:2]))<=q['w']/2+.01: J|=r['ls']
        if r['k']=='p' and not r['hole'] and r['g'].distance(p)<=q['w']/2: J|=r['ls']
    return J-PL
def find(b,F):
    """[(kind, net, (x, y), reach, distance now)] of every via and ground pad with no ground via in reach"""
    G=gnds(b); T=STRtree([Point(g) for g in G]); H=thp(b); out=[]
    def dist(p): j=T.nearest(p); return p.distance(T.geometries[j])
    for i in [i for i in b.it if b.it[i]['k']=='v']:
        q=b.it[i]; c=b.cls.get(q['n'],'Default'); p=Point(q['xy'][:2])
        if q['n']=='GND': continue
        if q['n'] in F or c in ('RF','DIFF'):
            d=dist(p)
            if d>1.0: out.append(('fast',short(q['n']),tuple(q['xy'][:2]),1.0,d))
        elif c=='HS':
            d=dist(p)
            if d<=1.5 or any(h['g'].distance(p)<=1.5 for h in H): continue
            J=layers(b,i)
            if len(J)>1 and not set.intersection(*[REF[l] for l in J]): out.append(('HS',short(q['n']),tuple(q['xy'][:2]),1.5,d))
    for i in b.byname['GND']:
        q=b.it[i]
        if q['k']!='p' or q['hole'] or len(q['ls'])>2: continue
        d=dist(q['g'].envelope)
        if d>1.5 and not any(h['g'].distance(q['g'])<=1.5 for h in H): c=q['g'].envelope; out.append(('pad',q['w'],c,1.5,d))
    return out
if __name__=='__main__':
    b=load(*sys.argv[1:3]) if len(sys.argv)>2 else Board('../t/%s.json'%sys.argv[1]); F=fastnets(b); O=find(b,F); print(collections.Counter(o[0] for o in O),len(F))
    print(sorted(short(n) for n in F if b.cls.get(n,'Default') not in ('RF','DIFF')))
