"""Search teammates and a marginal purchase without refunding prior spending.

A wallet is a multiset of paid characters (in billed copies) and individual
weapons (by name and refinement). A paid weapon can move to another legal
wearer. Two R1 weapons never turn into an R2, even if their names match.
All previously purchased items have to be used on the active team.
"""
from collections import Counter
from functools import lru_cache
from itertools import permutations
from typing import NamedTuple

from ..model import require
from .party_gear import budgets
from .party_value import DRIVER,PARTNER,GOLD,spend
from .rules import FIRST_FREE,limited


class Wallet(NamedTuple):
    units: tuple
    weapons: tuple

    @property
    def cost(self):
        return sum(n for _,n in self.units+self.weapons)

    @staticmethod
    def decode(value):
        u,w=value
        return Wallet(tuple(map(tuple,u)),tuple(map(tuple,w)))


class Layout(NamedTuple):
    price: tuple
    weapons: tuple

    @property
    def wallet_gear(self):
        return tuple(sorted((w,self.price[2*i+1]) for i,w in enumerate(self.weapons) if w))

    @staticmethod
    def decode(value):
        return Layout(*map(tuple,value))


def names(key):
    return (DRIVER,*key.split('+'))


def wallet(key,placement):
    return Wallet(tuple(sorted((k,n) for k,n in zip(names(key),placement.price[::2]) if n)),
                  placement.wallet_gear)


def placement(pool,p):
    price=spend(pool,p)
    return Layout(price,tuple(m.weapon if price[2*i+1] else '' for i,m in enumerate(p.members)))


def purchase(before,after):
    """An identity-aware receipt. Return (kind, item, new level) or None."""
    left=Counter(before.units)
    right=Counter(after.units)
    if not left-right and not right-left:
        left=Counter(before.weapons)
        right=Counter(after.weapons)
        group='weapon'
    else:
        require(before.weapons==after.weapons,'two paid categories changed')
        group='unit'
    if before==after:
        return None
    old=list((left-right).elements())
    new=list((right-left).elements())
    require(after.cost==before.cost+1 and len(old)<=1 and len(new)==1,'multiple items changed')
    k,n=new[0]
    require((n==1 and not old) or (n>1 and old==[(k,n-1)]),'unpaid exchange')
    if group=='unit':
        require(n<=7-int(k in FIRST_FREE) and (n>1 or k not in dict(before.units)),
                'bad character purchase')
        return ('cons' if old else 'join',k,n-1+int(k in FIRST_FREE))
    require(1<=n<=5,'bad refinement')
    return ('refine' if old else 'weapon',k,n)


def signature(key,c):
    chars=c['characters']
    return (tuple(limited(k,c) for k in names(key)),tuple(chars[k]['type'] for k in names(key)))


def requirements(owned,c):
    return tuple(sorted((c['weapons'][w]['type'],r) for w,r in owned.weapons))


@lru_cache(maxsize=32768)
def _prices(required,types,slots,flags,g):
    """Test multiset containment by type and rank. Never split or merge copies."""
    result=[]
    for b in budgets(flags,g):
        if any(x<y for x,y in zip(b[::2],slots)):
            continue
        available=sorted(((t,n) for t,n in zip(types,b[1::2]) if n),reverse=True)
        for want,n in reversed(required):
            i=next((j for j,(t,m) in enumerate(available) if t==want and m>=n),None)
            if i is None:
                break
            available.pop(i)
        else:
            result.append(b)
    return tuple(result)


def prices(owned,key,g,c):
    require(g in GOLD and g-owned.cost in (0,1),'wrong price')
    paid=dict(owned.units)
    team=names(key)
    require(len(set(team))==len(team)==4 and PARTNER in team,'invalid shortlist')
    if any(k not in team for k in paid):
        return ()
    flags,types=signature(key,c)
    slots=tuple(paid.get(k,0) for k in team)
    return _prices(requirements(owned,c),types,slots,flags,g)


def layouts(owned,key,b,pool):
    """Every legal assignment of previously paid weapons and at most one new one."""
    require(pool.team.names==names(key) and b in prices(owned,key,sum(b),pool.catalog),
            'infeasible assignment')
    indexes=[i for i,n in enumerate(b[1::2]) if n]
    seen=set()
    for slots in permutations(indexes,len(owned.weapons)):
        if any(w not in pool.paid[i] or r>b[2*i+1] for i,(w,r) in zip(slots,owned.weapons)):
            continue
        ws=['']*4
        for i,(w,_) in zip(slots,owned.weapons):
            ws[i]=w
        rest=[i for i in indexes if i not in slots]
        require(len(rest)<=1 and all(b[2*i+1]==1 for i in rest),'unexpected cost')
        for add in pool.paid[rest[0]] if rest else ('',):
            if rest:
                ws[rest[0]]=add
            item=Layout(b,tuple(ws))
            if item not in seen:
                new=wallet(key,item)
                require(new.cost==sum(b) and bool(purchase(owned,new))==(new.cost>owned.cost),
                        'mismatched receipt')
                seen.add(item)
                yield item
    require(seen,'no legal assignment')


def assign(pool,p,item):
    """Apply the exact paid placement, retaining compatible free equipment."""
    g=sum(item.price)
    for i,m in enumerate(p.members):
        copies,r=item.price[2*i:2*i+2]
        w=item.weapons[i]
        if not w:
            w=m.weapon if m.weapon in pool.free[i] else pool.free[i][0]
        p=pool.switch_weapon(p,g,i,w,r or pool.free_rank(w))
        p=p.change(i,cons=copies-1+pool.free_c1[i] if copies else 6)
    require(placement(pool,p)==item,'incorrect assignment')
    return p
