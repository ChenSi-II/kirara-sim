"""Hand-directed team, rotation and investment hypotheses for the seven carries.

Enabled only in the second, explicitly assisted pass (FIELD_DIRECTED=1).
All entries are proposed inputs. No past score participates in selection.
"""
from collections import Counter
import argparse
from pathlib import Path

from ..live.rules import freeze
from ..model import require
from .batch import parse_levels
from .moves import DIRECTED,ORDERS,combos,render
from .pool import DRIVERS,Library,save
from .qualify import load_points,seeds_for
from .race import fingerprint
from .technique import SECOND


# Orders mirror the planned input sequence. Driver and team order in the result
# files still use the standard canonical convention, independent of input order.
ANA='anastasya'
M='mitya'
O='odette'
S='sandrone'
V='vesna'
C='cyno'
W='wriothesley'
A='alyosha'
D='diona'
F='faruzan'
Y='yumemizukimizuki'
Z='valeriy'
T='danica'
P='prune'
B='vodyanitsa'
X='fischl'
U='sucrose'
J='qiqi'
I='iansan'
H='shenhe'
K='kaedeharakazuha'
E='escoffier'
G='ganyu'
L='lynette'
R='ororon'

# Target near-neighbours of the strongest synergies too. Include dedicated
# low entry cost and four-limited parties. No one roster is a fixed winner.
TEAMS={
 S:[(D,A,O),(A,D,'bennett'),(D,A,I),(A,D,L),(D,Y,F),(Y,F,J),(A,D,Z),
    (F,Y,O),(D,Y,O),(D,U,O),(F,P,O),(D,A,ANA),(D,Y,ANA),(D,O,X),
    (O,Y,ANA),(O,A,ANA),(O,D,ANA),(O,P,ANA),(O,U,ANA),(O,A,T),
    (O,Z,M),(O,A,M),(O,ANA,T),(O,ANA,M),(O,ANA,B),(O,ANA,V),(O,B,H),(O,M,T)],
 O:[(D,Y,F),(F,P,Y),(F,U,Y),(D,U,Y),(D,A,Z),(D,A,X),(A,F,Y),(D,J,Y),
    (D,A,ANA),(D,A,T),(D,Y,ANA),(F,Y,ANA),(P,Y,ANA),(U,Y,ANA),(J,Y,ANA),
    (P,F,ANA),(A,Z,M),(A,D,M),(Y,F,B),(Y,F,V),(ANA,A,M),(ANA,A,T),
    (ANA,F,B),(ANA,Y,B),(ANA,Y,V),(ANA,B,V),(ANA,M,T),(ANA,M,S),(ANA,V,H)],
 V:[(D,Y,F),(D,J,F),(D,P,F),(D,U,F),(J,F,Y),(F,U,Y),(D,F,O),
    (P,F,O),(Y,F,O),(Y,U,O),(D,Y,O),(D,F,ANA),(Y,F,ANA),(P,F,ANA),
    (O,F,ANA),(O,D,ANA),(O,Y,ANA),(O,P,ANA),(O,U,ANA),(O,F,B),
    (O,Y,B),(O,ANA,B),(O,ANA,H),(O,ANA,S),(O,ANA,M),(O,ANA,T),(O,H,B)],
 M:[(D,O,Z),(D,A,Z),(D,J,Z),(D,X,Z),(D,A,J),(Y,D,Z),(D,U,Z),(A,O,Z),
    (D,O,A),(D,ANA,Z),(D,O,X),(D,A,ANA),(U,O,Z),(P,O,Z),(D,T,Z),
    (O,ANA,Z),(D,O,ANA),(O,A,ANA),(O,T,Z),(O,T,A),(O,ANA,T),
    (O,ANA,B),(O,ANA,S),(O,T,S),(O,ANA,C),(O,C,T)],
 ANA:[(D,A,O),(D,A,J),(D,A,X),(D,J,Y),(F,Y,D),(D,F,J),(D,Y,U),
      (D,Y,O),(D,P,O),(D,Z,O),(D,X,O),(D,F,O),(D,U,O),(Y,U,O),(P,Y,O),
      (F,Y,O),(A,Z,O),(D,A,T),(A,Y,O),(D,T,O),(A,T,O),(A,M,O),(Z,M,O),
      (P,B,O),(Y,B,O),(F,B,O),(T,M,O),(T,S,O),(M,S,O),(O,B,V),(T,B,O)],
 C:[(D,Z,A),(J,D,A),(D,X,A),('chevreuse','xiangling',A),('collei',X,P),
    (D,O,A),(O,D,Z),(O,A,Z),(O,X,A),(O,A,'bennett'),(O,A,I),(O,A,ANA),
    (O,D,ANA),(O,A,M),(O,Z,M),(O,A,T),(O,X,ANA),(O,T,ANA),
    (O,M,ANA),(O,T,M),(O,S,ANA),(O,H,ANA),(O,T,S),(O,B,ANA)],
 W:[(D,A,O),(A,'bennett','xiangling'),(D,A,X),(D,A,Z),(D,X,P),(D,A,Y),
    (O,X,P),(O,X,D),(O,A,Y),(O,A,P),(O,A,Z),(O,Z,D),(O,A,'bennett'),(O,J,A),
    (O,D,T),(O,A,T),(O,D,M),(O,A,M),(O,A,ANA),(O,X,ANA),(O,T,U),(O,T,Y),
    (O,T,ANA),(O,M,ANA),(O,M,T),(O,B,T),(E,H,'furina'),(O,T,H),(O,T,S)]
}

if SECOND:
    TEAMS[S]+=[(O,P,A),(O,Y,A),(O,A,Z),(Y,U,O),(O,J,A),(O,D,T),(P,A,ANA),(D,Z,O),
               (Y,P,J),(D,Y,L),(A,J,D)]
    TEAMS[V]+=[(F,D,G),(Y,P,J),(F,J,O),(F,H,O),(F,B,ANA),
               (F,L,D),(F,H,ANA),(O,F,G),(F,P,J)]
    TEAMS[W]+=[(O,I,A),(X,O,Z),(X,O,ANA),(O,T,F),(O,T,P),(O,T,I),(O,T,'beidou'),
               (X,O,I),(O,Z,T),(O,Z,ANA),(O,T,R),(O,A,R),(O,T,'lisa'),(O,T,'kujousara'),
               ('bennett','xiangling',U),('bennett','xiangling',L),('bennett','xiangling',I),
               ('bennett',P,'qingping'),('bennett','xiangling',X),(O,T,'furina')]
    TEAMS[C]+=[(O,P,A),(O,J,A),(O,P,X),(O,Z,T),(O,Z,I),(O,Z,J),(O,Z,ANA),
               (O,Z,'kujousara'),(O,A,'kujousara'),(O,Z,'bennett'),(O,Z,'lisa'),
               ('chevreuse','xiangling',I),('chevreuse','xiangling',X),('chevreuse','bennett',A),
               ('chevreuse','bennett','xiangling'),('collei',X,U),('kirara',X,P),('kirara',X,U)]
    TEAMS[M]+=[(O,Y,Z),(J,O,Z),(O,X,Z),(X,O,A),(D,F,Z),(D,X,A),
               ('bennett',O,Z),('bennett',D,Z),(T,A,Z),(A,ANA,Z),(D,ANA,A)]
    TEAMS[ANA]+=[(J,O,A),(F,P,J),(D,L,F),(D,J,P),(O,A,X),(O,J,Y),(O,J,F),(O,A,P),
                 (O,H,A),(T,G,O),(O,F,V)]
    TEAMS[O]+=[(F,L,ANA),(F,V,ANA),(D,Z,ANA),(Y,P,J),(Y,L,ANA),(P,H,ANA),
               (A,ANA,X),(A,P,ANA),(Y,H,ANA),(U,B,ANA)]

# Recipes use main stats and integer substat counts, never aggregate panels.
# The opening builds for the two historical controls come from builds.json
# in reports/mitya-search-2026-12-27 and reports/anastasya-4g-2026-12-27.
ERA='epochaladvent'
ASH='heartofthefurnace'
DARK='disenchantmentindeepshadow'
NO='noblesseoblige'
VV='viridescentvenerer'
MH='marechausseehunter'
CODES={'a':'atk%','e':'er','m':'em','d':'cd','r':'cr','i':'cryo%','l':'electro%','w':'anemo%','p':'hp%'}


def kit(weapon,aset,mains,*,a=0,d=0,r=0,m=0,e=0,p=0):
    return weapon,aset,tuple(CODES[c] for c in mains),freeze(dict(zip(
        ('atk%','cd','cr','em','er','hp%'),(a,d,r,m,e,p))))


CORE={
 ANA:kit('skywardharp',ERA,'aad',a=7,d=19,r=5,m=3,e=2),
 O:kit('newbough',ERA,'aad',a=8,d=12,r=12,m=2,e=2),
 A:kit('frostbreath',ASH,'eld',a=2,d=6,r=18,m=2,e=8),
 D:kit('breezebornerefrain',NO,'eid',a=2,d=9,r=15,e=8,p=2),
 M:kit('ningxuechenxin',DARK,'mmd',m=18,r=11,d=3),
 Z:kit('favoniussword',ASH,'aaa',r=16,a=12,d=4),
 S:kit('wolfsgravestone',ERA,'aar',a=6,d=18,r=6,m=4,e=2),
 V:kit('newbough','scarletproof','aar',a=6,d=16,r=8,e=2,m=4),
 C:kit('primordialjadewingedspear',DARK,'mad',a=4,d=15,r=9,m=6,e=2),
 W:kit('skywardatlas',MH,'aad',a=6,r=10,d=14,m=4,e=2),
 T:kit('wolfsgravestone',ERA,'aar',a=6,d=16,r=8,e=4,m=2),
 F:kit('breezebornerefrain','tenacityofthemillelith','ewr',a=2,d=12,r=10,e=10,m=2),
 Y:kit('favoniuscodex',VV,'mmm',m=6,r=12,d=10,e=6,a=2),
 U:kit('sacrificialfragments',VV,'mmm',m=6,r=12,d=10,e=6,a=2),
 P:kit('favoniuscodex',VV,'mmm',m=6,r=12,d=10,e=6,a=2),
 X:kit('breezebornerefrain',ASH,'aar',a=6,d=15,r=9,m=4,e=2)
}
BEACON={
 O:kit('newbough',ERA,'aad',a=14,r=12,d=6),
 D:kit('breezebornerefrain',NO,'eid',e=13,r=14,d=5)
}
SPECIAL={
 S:'ateaspoonoftranscendence',O:'whitelakefrostfeather',ANA:'silverdawn',
 M:'starsealededict',C:'staffofthescarletsands',W:'cashflowsupervision',
 V:'beyondthechrysalis',T:'torrentsofspring',Z:'freedomsworn',
 D:'goldenfrostboundoath',A:'engulfinglightning',F:'goldenfrostboundoath',
}
# The first two slices explicitly compare C2 on the driver and C2 on
# Odette. The next cuts include premium weapons and support breakpoints.
def outfit(pool,g,path):
    names=pool.team.names
    k=names[0]
    plan=pool.preset(pool.low)
    for i,name in enumerate(names):
        spec=(BEACON.get(name) if k==M else None) or CORE.get(name)
        if spec:
            w,art,mains,rolls=spec
            require(w in pool.free[i],f'invalid free choice {name}: {w}')
            plan=plan.change(i,weapon=w,refine=pool.free_rank(w),artifact=art,mains=mains,rolls=rolls)
    if k==O and D not in names and A not in names and X not in names and Z not in names:
        for alt in (ANA,F,P,Y):
            if alt in names:
                plan=plan.change(names.index(alt),artifact=ASH)
                break
    if k!=ANA and ANA in names:
        j=names.index(ANA)
        if path%2==1:
            plan=plan.change(j,weapon='breezebornerefrain',refine=5)
    priorities=[
        [(k,2),(O,2),(k,6),(O,6),('w'+k,1),(ANA,2)],
        [(O,2),(k,2),(k,6),(ANA,2),('w'+k,1),(O,6)],
        [('w'+k,1),(O,2),(k,6),('w'+O,1),(O,6)],
        [(k,6),('w'+k,1),(ANA,2),(O,6)],
        [(O,2),(ANA,2),(T,1),(M,2),(k,6),(O,6)],
        [(O,6),(k,6),('w'+O,1),('w'+k,1)],
        [(k,1),(T,1),(ANA,2),(O,2),(k,6),(O,6)]
    ]
    left=g-pool.low
    # w is a prefix here only for keys that actually encode a weapon.
    for token,target in priorities[path]+[(a,6) for a in names]+[('w'+a,r) for r in (1,5) for a in names]:
        if not left:
            break
        weapon=token not in names and token.startswith('w')
        who=token[1:] if weapon else token
        if who not in names:
            continue
        i=names.index(who)
        b=plan.members[i]
        if weapon:
            key=SPECIAL.get(who,pool.paid[i][0])
            require(key in pool.paid[i],'missing limited weapon '+key)
            rank=b.refine if b.weapon in pool.paid[i] else 0
            pay=min(left,max(0,target-rank))
            if pay:
                plan=pool.switch_weapon(plan,g,i,key,rank+pay)
        elif pool.chars[i]:
            pay=min(left,max(0,target-b.cons))
            plan=plan.change(i,cons=b.cons+pay)
        else:
            continue
        left-=pay
    require(not left,'unspent budget')
    plan=pool.tier(plan,g)
    if g>=12:
        plan=pool.tier(plan,12)
        plan=pool.tier(plan,g)
    pool.check(plan,g)
    return plan


def move_id(pool,i,label):
    labels=[v[0] for v in pool.moves[pool.team.names[i]]]
    return labels.index(label) if label else 0


def attack_ids(k):
    # Main pattern first. Test the support order and the tail separately.
    params={
      ANA:[(8,1,1,7,'chain'),(8,1,1,6,'check'),(7,2,1,6,'check'),(10,0,0,6,'chain'),
           (6,1,3,6,'check'),(9,1,0,6,'check'),(8,0,2,4,'check'),(7,1,2,4,'check')],
      M:[(120,2,'early'),(120,2,'middle'),(105,2,'early'),(135,2,'early'),(0,2,'early'),
          (90,3,'early'),(120,3,'early'),(90,2,'middle'),(150,2,'early')],
      S:[(2,0,'tail','rays'),(2,0,'末轮','收尾E'),(1,0,'起手','收尾E'),(1,0,'first','rays'),
          (2,0,'末段','直接重击'),(3,0,'tail','rays'),(1,0,'末段','收尾E'),(2,0,'first','rays')],
      O:[('EEQ',12,2),('QEE',12,2),('EQE',15,1),('EE',15,2),('pre',12,2),
         ('Q-省Q',3,2),('E-后Q',3,3),('EEQ',8,2)],
      V:[(0,1,1,1),('AZ',1,0,2),(0,1,0,2),('混合',2,0,2),('AZ',2,1,2),
         (3,1,0,3),(6,2,0,2),(0,2,1,2)],
      C:[(2,4,'E','lead2'),(2,5,'E','eye'),(2,7,'EQ','lead2'),(3,7,'EQ','lead2'),
         (2,9,'前置判眼','双段'),(2,9,'前置E','双段'),(1,9,'双短轴','双段'),(2,9,'短轴再Q','双段')],
      W:[(5,3,'skip','auto'),(5,3,'skip','Z'),(5,4,'skip','Z'),(0,3,'跳过','四闪'),
         (3,3,'末尾','五普'),(0,3,'末尾','四闪'),(5,3,'tail','Z'),(5,3,'first','auto')]
    }[k]
    ids=[v.parameters for v in combos(k)]
    return [ids.index(v) for v in params]


def play(pool,plan,crew,move,kind=0,pause=0,tune=0):
    names=pool.team.names
    k=names[0]
    timing={D:'长 E 接球，74 能量开 Q',A:'E，70 能量开 Q',O:'双 E（等冷却）',
            Z:'EZ',ANA:'慈爱 E，接 Q',M:'hold-Q',T:'EQ',Y:'EQ',P:'EQ',U:'E',F:'EQ'}
    if k==M:
        timing[D]='长 E，等 Q 冷却'
    if kind==1:
        timing.update({A:'EQ-N2',O:'EE',D:'hold-sync-Q',ANA:'EQ',M:'hold',T:'连 E 接 Q',Y:'QE'})
    if kind==2:
        timing.update({A:'EQ',O:'duet',D:'hold-Q',ANA:'EQ@catch',M:'hold-Q',T:'EQ',Y:'E'})
    if kind==3:
        timing.update({A:'E',O:'EE',D:'hold-Q@q',ANA:'慈爱 E 等 Q',M:'E',Y:'QE'})
    if kind==4:
        timing.update({O:'优先 Q 接终奏',A:'EQ',D:'hold-Q',Y:'EQ',T:'连 E 接 Q 补 E'})
    style=0
    if k==M and Z in names and kind!=3:
        style=(12 if kind!=2 else 15)+names.index(Z)
    elif kind==4:
        style=names.index(crew[-1])
    order=ORDERS.index(tuple(names.index(key) for key in crew))
    supports=tuple(move_id(pool,i,timing.get(n)) for i,n in enumerate(names[1:],1))
    return plan._replace(rotation=(order,move,*supports,style,pause,tune))


def directed_seeds(pool,g,crew):
    names=pool.team.names
    k=names[0]
    moves=attack_ids(k)
    outfits=list(dict.fromkeys(outfit(pool,g,i) for i in ((1,0,2,3,4,5,6) if k==ANA else range(7))))
    default=(43,11) if k==M else (0,1) if k==ANA and outfits[0].members[0].cons==6 else (0,0)
    for j in range(2):
        for p in outfits:
            yield play(pool,p,crew,moves[0],j,*default)
    orders=[crew,crew[::-1],(crew[1],crew[0],crew[2]),(crew[0],crew[2],crew[1])]
    for i,move in enumerate(moves):
        for j in (0,1,2):
            t=11 if k==M and i==0 else (i+j)%7 if k==ANA else 0
            d=43 if k==M and i==0 else 0
            yield play(pool,outfits[(i+j)%len(outfits)],orders[j],move,j,d,t)
    for i,seq in enumerate(orders):
        for j in (3,4):
            yield play(pool,outfits[i%len(outfits)],seq,moves[i],j)
    if k==M and Z in names:
        for n in (106,110,114,118,120,125,133):
            move=moves[0]
            tune=(120-n)*2-1 if n<120 else (n-120)*2
            for pause in (0,28,40,43,48):
                yield play(pool,outfits[0],crew,move,0,pause,tune)
    if k==ANA:
        for p in outfits[:3]:
            for n,gap,tail in ((8,1,7),(9,1,6),(8,1,6),(10,0,7),(7,1,8),(8,2,5)):
                idx=next(i for i,v in enumerate(combos(k)) if v.parameters==(n,gap,gap,tail,'chain'))
                yield play(pool,p,crew,idx,0,0,1 if p.members[0].cons==6 else 0)
    if SECOND:
        choices={
          W:[(n,f,'不Q',mode) for n in (15,19,23) for f in (5,8) for mode in ('逐次','三五')],
          V:[(pattern,pos,extra,'舞') for pattern in ('六三','六六','重六')
             for pos in (0,1) for extra in (0,1)],
          O:[(tag,n,count) for tag in ('先Q0','收Q1','不开Q0') for n in (1,2) for count in (2,4)],
          C:[(r,n,op,'判眼') for n in (9,10) for r in (13,17,21) for op in ('短长','先Q')],
          S:[(a,b,when,'非对称1') for a in (0,1) for b in (0,1) for when in ('开局','中间','不开')],
        }
        ids=[v.parameters for v in combos(k)]
        for j,params in enumerate(choices.get(k,())):
            p=outfits[j%len(outfits)]
            if k==W and D in names and j%2:
                # Hold for particles, but skip the heal during his first 5A.
                p=play(pool,p,crew,ids.index(params),1)
                i=names.index(D)
                r=list(p.rotation)
                r[i+1]=move_id(pool,i,'hold')
                yield p._replace(rotation=tuple(r))
            else:
                yield play(pool,p,orders[j%len(orders)],ids.index(params),j%4)
        if k==M and g>=pool.low+6:
            for length in (0,120,180,255,300,345):
                for mode in ('earlyQ','early'):
                    idx=ids.index((length,1,mode))
                    yield play(pool,outfits[0],crew,idx,1)


def nominate(lib,drivers):
    teams={}
    for k in drivers:
        for order in TEAMS[k]:
            pool=lib.party((k,*sorted(order)))
            if pool.team.key in teams:
                continue
            teams[pool.team.key]=dict(names=pool.team.names,low=pool.low,high=pool.high,
                                      evidence=[[pool.low,'directed',0]],order=order)
    return teams


def prepare(lib,teams,points,levels):
    results=[]
    for key,t in sorted(teams.items()):
        pool=lib.party(tuple(t['names']))
        files={g:f for (team,g),f in points.items() if key==team}
        for g in parse_levels(t,levels):
            proposals=list(directed_seeds(pool,g,tuple(t['order'])))
            seeds=seeds_for(pool,g,files) if files else []
            offers={}
            for p in [*proposals[:2],*seeds[:2],*proposals[2:],*seeds[2:]]:
                pool.check(p,g)
                offers.setdefault(fingerprint(render(pool,p,1)),p)
            results.append(dict(key=key,names=pool.team.names,gold=g,protect=4,seeds=list(offers.values())))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    p.add_argument('--drivers',type=lambda x:x.split(','),default=DRIVERS)
    p.add_argument('--levels',type=lambda x:x.split(','),default=['4'])
    p.add_argument('--roots',type=Path,nargs='*',default=[])
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    require(DIRECTED,'use FIELD_DIRECTED=1 to enable the assisted action library')
    lib=Library(a.catalog)
    teams=nominate(lib,a.drivers)
    jobs=prepare(lib,teams,load_points(a.roots),a.levels)
    print('teams',len(teams),'jobs',len(jobs),'seeds',sum(len(j['seeds']) for j in jobs),
          'most',max(len(j['seeds']) for j in jobs),Counter(j['names'][0] for j in jobs),flush=True)
    save(a.out,dict(teams=teams,jobs=jobs))


if __name__=='__main__':
    main()
