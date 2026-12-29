"""7.3.52 on-field Qixuan team rotations, including support-as-driver trials.

The six mixed-radix controls are shared with the Liyue campaign composer.
Resolve conditional actions against the actual constellation and team, never
the team that a mutation was copied from.
"""
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace
import random

from ..live.bench import stable_seed
from ..live.composer import Writer,Sequence,LIMITS,BUILDERS
from ..live.rotations import cast,skill
from .moves import Move

# Unique on-field input indices from the 7.3.50 free-C1 campaign. No
# simulated damage or timing is imported. Rebuild conditional branches
# against the actual lineup and its current constellation after every edit.
ARCHIVE=json.loads(Path(__file__).with_name('qixuan_inputs.json').read_bytes())

START={
    'kamisatoayaka':[(0,1,1,1,1,3),(1,6,1,6,1,0),(6,2,1,1,0,3),(3,1,2,5,0,3),(0,5,2,6,0,1)],
    'danica':[(1,4,2,4,0,1),(1,2,0,3,0,0),(2,1,1,3,3,3),(3,1,2,1,1,3),(1,3,0,3,2,1)],
    'ganyu':[(1,1,1,0,1,3),(3,1,1,2,1,2),(5,7,2,0,1,3),(8,0,2,7,1,0),(9,7,0,7,2,6)],
    'hutao':[(342,2,0,0,5,0),(342,2,0,1,4,5),(228,2,0,0,5,0),(285,2,1,1,4,3),
             (0,2,0,7,6,5),(342,1,0,4,5,0),(342,2,0,6,5,3)],
    'keqing':[(0,0,2,0,1,1),(1,1,1,0,2,1),(6,0,2,1,1,1),(0,0,2,5,2,2),(2,4,2,0,2,3)],
    'xiao':[(0,0,1,0,2,0),(7,8,2,3,2,5),(0,3,2,8,1,7),(4,12,2,12,2,9),(2,9,3,10,2,13)],
    'yanfei':[(0,0,2,0,2,2),(2,1,2,1,1,5),(10,0,2,0,2,16),(14,5,1,6,2,18),
              (3,0,2,1,1,9),(15,10,1,0,2,17)],
    'yelan':[(0,5,1,5,1,1),(1,4,2,6,2,3),(5,6,1,2,2,1),(2,1,1,4,3,2)],
    'xianyun':[(0,2,2,2,4,1),(1,4,2,4,4,2),(2,5,2,0,3,1),(3,4,1,4,4,2)],
    'pingmo':[(0,1,2,1,1,4),(0,6,1,3,2,4),(5,2,1,1,2,4),(0,7,2,7,2,1)],
    'qingping':[(0,1,1,1,2,1),(0,4,2,4,1,1),(5,0,2,4,2,1),(2,5,1,1,2,3)],
    'zhongli':[(0,1,2,1,1,3),(5,0,2,0,2,2),(2,4,1,3,1,2),(1,0,1,4,2,3)]}


def field_gear(k,role):
    # Some supports normally open in full ATK / buff sets. Let them
    # also test on-field stats while preserving their support builds.
    direct={
      'chongyun':('wolfsgravestone','blizzardstrayer','axd'),
      'shenhe':('primordialjadewingedspear','blizzardstrayer','axd'),
      'xianyun':('lostprayertothesacredwinds','longnightsoath','axd'),
      'pingmo':('primordialjadewingedspear','empyreansojourn','axd'),
      'zhongli':('primordialjadewingedspear','empyreansojourn','pxd'),
      'yelan':('skywardharp','emblemofseveredfate','pxd'),
    }.get(k)
    if not direct:
        return role
    w,s,a=direct
    bump=lambda new,prev:tuple(dict.fromkeys((*new,*prev)))
    extras=['pxr','ppd','exd'] if k in ('yelan','zhongli') else ['axr','aad','exd']
    return role._replace(weapons=bump([w],role.weapons),sets=bump([s],role.sets),
                         mains=bump([a,*extras],role.mains))


@lru_cache(None)
def candidates(k):
    if k in ('chongyun','shenhe'):
        patterns=[]
        for start,hits,groups,finish in product((0,1,2,3,4),(4,3,2,1,5),(3,2,4,5),(0,1,2,3,4)):
            if 7<=hits*groups<=20 or finish in (2,3):
                patterns.append((start,hits,groups,finish))
        return tuple(Move('',(),(),(),p) for p in patterns)
    dims=LIMITS[k]
    values=dict.fromkeys(START[k])
    rng=random.Random(stable_seed('Qixuan-7352',k))
    for row in START[k]:
        assert all(0<=i<n for i,n in zip(row,dims))
        for i,bound in enumerate(dims):
            for value in rng.sample(range(bound),min(8,bound)):
                values[(*row[:i],value,*row[i+1:])]=None
    if k=='hutao':
        # 3 shadows now suffice. Vary the first three N3C/N2C/N1C independently.
        for digits in product((4,5,6),repeat=3):
            for end in (0,5):
                values[(sum(d*7**i for i,d in enumerate(digits)),2,0,0,5,end)]=None
    if k=='xiao':
        for lead,mode,tail in product((0,2,7),(0,3,8,9,10,12,14,17),(0,4,5,7,9)):
            values[(lead,mode,2,mode,3,tail)]=None
    while len(values)<460:
        values[tuple(rng.randrange(n) for n in dims)]=None
    if k=='pingmo':
        # Reserve IDs for Xianyun plunges, including when the seed was
        # transferred from a lineup without her. Fall back to normals there.
        for lead,mode,count,tail in product((0,2,5),(8,9),(1,2,3),(1,4)):
            values[(lead,mode,count,mode,count,tail)]=None
    for v in ARCHIVE.get(k,()):
        values[tuple(v)]=None
        if k=='keqing' and len(v)==6 and (v[1]==4 or v[3]==4):
            values[(*v,'archive')]=None
    if k=='hutao':
        # Preserve archival action IDs. Paired jump + plunge is safer than
        # evaluating .airborne before the jump actually starts in the queue.
        for v in tuple(values):
            if len(v)==6:
                values[(*v,'linked')]=None
        # Append only. A Stellar Swirl can turn a normal jump cancel into
        # a forced airborne action. Hu Tao's plunge accepts Xianyun only.
        for start,times,right,end in product((342,228,285,0),(0,1),(0,1,7),(0,3,5)):
            values[(start,2,times,right,5,end,'grounded')]=None
    return tuple(Move('',(),(),(),p) for p in values)


@lru_cache(None)
def grounded_hutao():
    return tuple(i for i,m in enumerate(candidates('hutao')) if m.parameters[-1]=='grounded')


def ice(k,p,cons,cloud):
    a,b,c,d=p
    e=skill(k,4)
    hold=skill(k,4,'skill[hold=1]') if k=='shenhe' else e
    q=cast(k,'burst',f'.{k}.burst.ready')
    pre=(e,) if a==4 else ()
    starts=(('EQ',e,q),('QE',q,e),('长 EQ',hold,q),('Q 长 E',q,hold),('前置 E · Q',q))
    desc,*first=starts[a]
    if k=='chongyun':
        desc=desc.replace('长 ','')
    if k=='shenhe' and cons>=1 and a in (0,1,4):
        first.append(hold)
        desc+='接长 E'
    normals=cast(k,'attack' if b==1 else f'attack:{b}')
    phrase=[normals]
    text=f'{b}A'
    if d==1:
        phrase+=[e]
        text+=' E'
    if d in (2,3):
        if cloud and k=='chongyun' and d==3:
            phrase.append(cast(k,'jump, high_plunge',f'.{k}.status.xianyun-airborne-buff > 90'))
            text+=' 落'
        else:
            spins='[spins=2]' if k=='chongyun' and d==3 else ''
            if k=='shenhe':
                # N5 resets the polearm normal counter. Stamina may also
                # have skipped the previous charge in a repeated group.
                phrase.append('if .stam >= 50 { if .shenhe.normal == 1 { shenhe attack; } shenhe charge; }')
            else:
                phrase.append(cast(k,'charge'+spins,'.stam >= 50'))
            text+=' Z'+('两转' if spins else '')
    if d==4:
        phrase+=[cast(k,'dash',f'.stam >= 25 && .{k}.dash.ready')]
        text+=' 闪'
    first+=phrase
    last=phrase*(c-1)
    if d in (1,4):
        last.append(q)
    if k=='chongyun' and d in (2,3):
        last.append(e)
        text+='（末组后尝试 E）'
    label=desc+f' → {c} ×（{text}）'+(' → Q' if d in (1,4) else '')
    if k=='shenhe' and d in (2,3):
        label+='，普攻重置时补 A 再重击'
    return Move('★'+label,pre,tuple(first),tuple(last),p)


@lru_cache(18000)
def build(k,cons,cloud,xiangling,melt,index):
    p=candidates(k)[index].parameters
    if k in ('chongyun','shenhe'):
        return ice(k,p,cons,cloud)
    if len(p)==2:
        from ..live.roster import BY_KEY
        from ..live.rotations import field,drivers
        code,key=p
        old=BY_KEY[key]
        assert old.names[0]==k and (code<11 or k=='yanfei')
        body=field(old,SimpleNamespace(cons=cons),code,4)
        return Move('★'+drivers(old)[code],(),tuple(body),(),p)
    if k=='pingmo' and not cloud:
        # A transplanted historical combo can contain just one plunge
        # block. Convert only that side, preserving the other input.
        p=(p[0],p[1]%8,p[2],p[3]%8,p[4],p[5])
    team=SimpleNamespace(names=(k,'xianyun' if cloud else '','xiangling' if xiangling else ''),
                         goal='melt' if melt else '')
    plan=SimpleNamespace(members=(SimpleNamespace(cons=cons),))
    writer=Writer(team,plan,4,Sequence(*p[:6]))
    BUILDERS[k](writer)
    pre,body,label=writer.finish()
    if k=='hutao' and p[-1]=='grounded':
        # No jump even during a late dash cooldown. Let the recovery finish
        # instead of claiming the frame saving of a cancelled charged attack.
        fallback=' else { hutao jump;'+(' if .airborne { hutao high_plunge; }' if cloud else '')+' }'
        body=[line.replace(fallback,'') for line in body]
        assert all('jump' not in line and 'plunge' not in line for line in body)
        label=label.replace('闪/跳','可闪则闪')+'，全程不跳'
    if cloud and k=='hutao' and p[-1]=='linked':
        original='hutao jump; if .airborne { hutao high_plunge; }'
        guarded=('if .hutao.status.xianyun-airborne-buff > 90 { hutao jump, high_plunge; } '
                 'else { if .hutao.status.xianyun-airborne-buff == 0 { hutao jump; } }')
        if any(original in line for line in body):
            body=[line.replace(original,guarded) for line in body]
            label+='，闲云增益充足时跳接下落'
    if cloud and k in ('yanfei','keqing') and len(p)==6:
        # A jump used to cancel a charged attack becomes a boosted jump in
        # Xianyun's burst. Do not queue a normal in the air, or force a
        # plunge when the buff might expire before the jump is executed.
        jump=k+' jump;'
        original=jump+(' if .airborne { keqing high_plunge; }' if k=='keqing' else '')
        status='.'+k+'.status.xianyun-airborne-buff'
        guarded=(f'if {status} > 105 {{ {k} jump, high_plunge; }} '
                 f'else {{ if {status} == 0 {{ {jump} }} }}')
        if any(original in line for line in body):
            body=[line.replace(original,guarded) for line in body]
            label+='，闲云增益充足时跳接下落'
    return Move('★'+label,tuple(pre),tuple(body),(),p)


def resolved(pool,plan):
    k,*others=pool.team.names
    pyro=any(pool.lib.chars[a]['element']=='pyro' for a in others)
    return build(k,plan.members[0].cons,'xianyun' in others,'xiangling' in others,
                 k=='ganyu' and pyro,plan.rotation[1])


def support(k):
    e=skill(k,4)
    q=cast(k,'burst',f'.{k}.burst.ready')
    hold=skill(k,4,'skill[hold=1]')
    if k=='shenhe':
        yield ['Q 接长 E',[q,hold]]
        yield ['点 E、Q、长 E',[e,q,hold]]
        yield ['长 E、Q、点 E',[hold,q,e]]
    if k=='zhongli':
        yield ['Q 接长 E',[q,hold]]
        yield ['长 E，等爆发接近就绪再 Q',[hold,'if .zhongli.burst.cd > 0 && .zhongli.burst.cd <= 60 { wait(.zhongli.burst.cd); }',q]]
    if k=='ganyu':
        yield ['QE 后接霜华矢',[q,e,cast(k,'aim')]]
        yield ['E 蓄 Q E 蓄',[e,cast(k,'aim'),q,e,cast(k,'aim')]]
    if k=='chongyun':
        yield ['E、Q 后四普',[e,q,cast(k,'attack:4')]]
        yield ['E 后普重接 Q',[e,cast(k,'attack, charge','.stam >= 55'),q]]
    if k=='xianyun':
        yield ['Q 后三 E 落',[q,skill(k,4,'skill:3, high_plunge')]]
    if k=='pingmo':
        yield ['E、Q 后三普',[e,q,cast(k,'attack:3')]]
    if k=='qingping':
        yield ['E、Q、A 接可用的 E',[e,q,cast(k,'attack'),e]]
    if k=='yelan':
        yield ['E、Q 后补 E',[e,q,e]]
        yield ['E 后接破局，再 Q E',[e,cast(k,'aim','.yelan.breakthrough'),q,e]]
