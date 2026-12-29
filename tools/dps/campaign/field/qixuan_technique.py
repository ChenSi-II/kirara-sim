"""Coordinated inputs and spending breakpoints for the 7.3.52 changes."""
from itertools import product

from .edition import LIYUE,rite
from .moves import ORDERS,combos
from .neighborhood import reprice,shuffled,weave
from .propose import replace,neighboring_attacks
from .qixuan import HAND_PICK,setup


def phrases(pool,p,rng):
    name=pool.team.names[0]
    moves=combos(name)
    selected=moves[p.rotation[1]].parameters
    if name=='hutao' and 'xianyun' in pool.team.names and len(selected)==6:
        yield replace(p,1,next(j for j,m in enumerate(moves) if m.parameters==(*selected,'linked')))
    def close():
        # Most old six-control scripts have no exact one-control neighbors.
        # Retain a prefix, a repeated phrase or the finisher in turn.
        options=range(len(moves))
        def distance(j):
            params=moves[j].parameters
            return (abs(len(selected)-len(params))+
                    sum(x!=y for x,y in zip(selected,params))+rng.random()*1.5)
        for j in sorted(options,key=distance)[:64]:
            yield replace(p,1,j)
    def new_inputs():
        indices=list(HAND_PICK[name])
        if name=='hutao':
            # Try three independent opening charges with a shared tail.
            mixed={a+7*b+49*c for a,b,c in product((0,4,5,6),repeat=3)}
            options=[j for j,m in enumerate(moves) if m.parameters[0] in mixed]
        elif name=='pingmo' and 'xianyun' in pool.team.names:
            options=[j for j,m in enumerate(moves) if len(m.parameters)>2 and m.parameters[1]>=8]
        elif name=='ganyu':
            options=[j for j,m in enumerate(moves) if len(m.parameters)==2 or m.parameters[0] in (1,5,8,9)]
        elif name in ('shenhe','chongyun'):
            options=[j for j,m in enumerate(moves) if m.parameters[3] in (0,2,3)]
        elif name=='xiao':
            options=[j for j,m in enumerate(moves) if m.parameters[0] in (0,2,7)]
        else:
            options=[]
        for j in [*indices,*shuffled(options,rng)[:24],*shuffled(range(len(moves)),rng)]:
            yield replace(p,1,j)
    yield from weave([neighboring_attacks(pool,p,rng),close(),new_inputs()])


def visits(pool,p,g,rng):
    """Put complementary casts next to each other, then vary weave and return."""
    names=pool.team.names
    layouts=list(enumerate(ORDERS))
    def priority(item):
        i,seq=item
        route=[names[s] for s in (*seq,0)]
        pairs=[j for j in range(3) if rite(route[j:j+2])]
        # Compare opening immediately with delaying the reaction for a
        # short buff such as Shenhe's tap, Bennett Q or Chongyun's field.
        return (not pairs, route[2] not in ('shenhe','chongyun','bennett'),rng.random())
    for idx,order in sorted(layouts,key=priority):
        q=replace(p,0,idx)
        yield q
        if pool.dims[7]>1:
            for mask in (0,7,1<<(order[-1]-1)):
                yield replace(q,7,mask)
        for j in range(5):
            oriented=setup(pool,g,j)
            rotated=q._replace(rotation=(*q.rotation[:2],*oriented.rotation[2:5],*q.rotation[5:]))
            yield rotated
            yield replace(rotated,1,oriented.rotation[1])
        for s in order:
            if names[s] not in LIYUE:
                continue
            for style in (s,7+s,12+s,15+s):
                yield replace(q,5,style)
            yield replace(q,1,rng.choice(HAND_PICK[names[0]]))


def specials(pool,p,g,rng):
    """Exchange several copies together to reach an actual constellation.

    A recipient retains other, already strong builds when possible. Check
    new Zhongli weapon + HP, Shenhe ATK, and their combinations explicitly.
    """
    names=pool.team.names
    axes=[6-i if flag else 0 for i,flag in zip(pool.free_c1,pool.chars)]+[5]*4
    before=[max(0,b.cons-i) if flag else 0 for b,i,flag in zip(p.members,pool.free_c1,pool.chars)]+[
            b.refine if b.weapon in pool.paid[i] else 0 for i,b in enumerate(p.members)]
    def pin(goal):
        desired=before.copy()
        for axis,value in goal.items():
            if not 0<=value<=axes[axis]:
                return
            desired[axis]=value
        need=sum(before)-sum(desired)
        for j in shuffled([i for i in range(8) if i not in goal],rng):
            adjust=min(axes[j]-desired[j],max(-desired[j],need))
            desired[j]+=adjust
            need-=adjust
        if not need:
            return reprice(pool,p,g,desired)
    def changes(i,n):
        if not pool.chars[i]:
            return
        for want in (2,6,1,4,3,5):
            for spend in ((None,1,0) if want in (2,6) else (None,)):
                goal={i:want-pool.free_c1[i]}
                if spend is not None:
                    goal[i+4]=spend
                q=pin(goal)
                if q:
                    yield q
        for rank in (1,5):
            q=pin({i+4:rank})
            if q:
                yield q
    def clothes(i,n):
        if n=='zhongli':
            outfits=('ppp','ppd','ppr','pxd','pxr')
        elif n in ('shenhe','pingmo','xianyun'):
            outfits=('aaa','eaa','axd','aad','aar')
        else:
            return
        for copies in (1,0,5):
            q=pin({i+4:copies})
            if not q:
                continue
            b=q.members[i]
            w='jiegui' if copies and n=='zhongli' else b.weapon
            for code in outfits:
                stats,rolls=pool.gear(i,g,w,b.artifact,code)
                yield q.change(i,weapon=w,mains=stats,rolls=rolls)
    yield from weave([stream(i,n) for stream in (changes,clothes) for i,n in enumerate(names)])
