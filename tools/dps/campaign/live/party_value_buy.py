"""One additional purchase with auditable equipment and input constraints.

The bound on 'every purchase' is the simulation catalog for each member's
role. Refinements are tied to the same weapon. A paid weapon cannot be
exchanged for a different one for free, even if its cost is identical.
"""
from hashlib import sha256

from ..model import require
from .party_strings import compile_plan
from .party_value import spend, GOLD


def invoice(pool,p):
    """Keep identities of the paid items, not just the eight prices."""
    spent=spend(pool,p)
    return tuple((m.cons,m.weapon if spent[2*i+1] else '',spent[2*i+1])
                 for i,m in enumerate(p.members))


def purchases(pool,p):
    """Exactly one copy, one refinement or one newly equipped paid weapon."""
    old=spend(pool,p)
    require(pool.low<=sum(old)<max(GOLD),'no next price')
    for i,m in enumerate(p.members):
        if pool.chars[i] and m.cons<6:
            yield p.change(i,cons=m.cons+1)
        if old[2*i+1]:
            if m.refine<5:
                yield p.change(i,refine=m.refine+1)
        else:
            for w in pool.paid[i]:
                yield p.change(i,weapon=w,refine=1)


def inspect(pool,p,q):
    """Return the changed price index only if every item is accounted for."""
    a,b=spend(pool,p),spend(pool,q)
    inc=tuple(y-x for x,y in zip(a,b))
    require(inc.count(1)==1 and inc.count(0)==7 and pool.low<=sum(a)<max(GOLD),
            'must add one gold')
    j=inc.index(1)
    i=j//2
    old=p.members[i]
    new=q.members[i]
    if j%2==0:
        expected=p.change(i,cons=old.cons+1)
        require(pool.chars[i] and new.cons<=6,'free or impossible constellation')
    elif a[j]:
        expected=p.change(i,refine=old.refine+1)
        require(new.refine<=5,'impossible refinement')
    else:
        require(new.weapon in pool.paid[i],'unknown weapon')
        expected=p.change(i,weapon=new.weapon,refine=1)
    require(q==expected,'purchase moved gear, stats or inputs')
    return j


def pin(pool,p,receipt):
    """Constrain a search proposal to a purchased set. Free gear can move."""
    gold=sum(spend(pool,receipt))
    for i,(x,y) in enumerate(zip(p.members,receipt.members)):
        if y.weapon in pool.paid[i] or x.weapon in pool.paid[i]:
            p=pool.switch_weapon(p,gold,i,y.weapon,y.refine)
        p=p.change(i,cons=y.cons)
    require(invoice(pool,p)==invoice(pool,receipt),'payment identity changed')
    return p


def config(pool,p,n,g,base=None):
    """Freeze the *emitted* actions, including indirect C-dependent variants.

    Some rotations add another skill after unlocking a constellation. Even
    with unchanged action genes this is an input change. For the immediate
    purchase comparison only character / weapon declarations may change.
    """
    cfg=compile_plan(pool,p,n,g)
    if base is None:
        return cfg
    j=inspect(pool,base,p)
    before=compile_plan(pool,base,n,g-1)
    head,sep,_=cfg.partition('\nactive ')
    old,sep0,body=before.partition('\nactive ')
    require(sep and sep0 and body,'missing active line')
    lines=head.splitlines()
    prev=old.splitlines()
    changes=[i for i,(a,b) in enumerate(zip(prev,lines)) if a!=b]
    require(len(lines)==len(prev) and changes==[3+4*(j//2)+j%2],
            'direct purchase changed more than one declaration')
    return head+sep0+body


def identity(pool,p,g,base=None):
    return sha256(config(pool,p,1,g,base).encode()).hexdigest()
