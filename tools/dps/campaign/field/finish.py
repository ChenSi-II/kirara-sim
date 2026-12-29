"""Extra, hand specified strings after reviewing the two investment sweeps.

All entries are appended, with the same number and order of choices at C0
and C6. No frame data, damage rules or costs change in this stage.
"""
from itertools import product
from functools import lru_cache

FIRST_HOLDS=(90,75,84,96,103,105,110,113,114,115,120,128,135,145,150,180,210,255,300,345)


@lru_cache(None)
def adjustment(k):
    """Promote a few timing hypotheses from the matched-build checks."""
    from .moves import combos
    target={'odette':('终奏EQE',11,0),'mitya':(345,2,'stop145'),
            'wriothesley':(25,2,0,'分段星重')}.get(k)
    if target is not None:
        return next(i for i,v in enumerate(combos(k)) if v.parameters==target)


def changes(pool,p):
    """Change only the on-field string, keeping the four builds and support turns."""
    from .moves import combos
    from .propose import replace
    from .technique import FIRST_ROUND
    k=pool.team.names[0]
    mode=combos(k)[p.rotation[1]].parameters
    if ((k=='odette' and mode==('EQE',12,0))
         or (k=='mitya' and mode==(150,2,'early') and p.members[0].cons==6)
         or (k=='wriothesley' and mode in ((25,5,'开Q','三五'),(25,5,'不Q','三五'))
             and p.members[0].cons>=1)):
        yield replace(p,1,adjustment(k))
    if (FIRST_ROUND and k=='mitya' and mode[1:]==(2,'early') and p.members[0].cons<6
            and 'valeriy' in pool.team.names and mode[0] in (105,120,135,150)):
        target=(mode[0],2,'open90')
        yield replace(p,1,next(i for i,v in enumerate(combos(k)) if v.parameters==target))


def sequences(k,unlocked,cast,combo,add):
    skill=cast('skill')
    e=cast('skill',f'.{k}.skill.ready')
    q=cast('burst',f'.{k}.burst.ready')
    if k=='sandrone':
        # Shorter second discharge, or stop the last burst at one or two
        # rays to catch the last hit before buffs fall off.
        for a,b,c,when,repair in product((0,1,2),(0,1,2),(0,1,2),('起手','居中','收尾','省略'),(0,1)):
            if c and (a,b,c)==(c,c,c):
                continue
            def ray(short):
                full=6 if unlocked else 3
                return (full-short if short<2 else 3 if unlocked else 1)
            counts=[ray(a),ray(b)]
            if c:
                counts.append(c)
            start=[]
            tail=[]
            for j,num in enumerate(counts):
                block=tail if j else start
                block.append(skill)
                if j=={'起手':0,'居中':1,'收尾':len(counts)-1}.get(when):
                    block.append(q)
                block.append(cast(f'charge[rays={num}]'))
            if repair:
                tail.append(e)
            name=' → '.join(f'E 重击 {x} 道' for x in counts)
            add(f'★{name}'+(' → 补 E' if repair else '')+f'，{when} Q',start,tail,
                params=(a,b,when,'短段'+str(2*c+repair)))
    elif k=='odette':
        # Allow an odd number of normals and a short last string. Keep
        # Coda at the start of her visit, with or without a burst.
        for op,n,end in product(('QE','EQE','EE','EEQ'),(3,5,7,9,11,13,14,16,17),(0,1,2)):
            setup={'QE':[q,e],'EQE':[skill,q,e],'EE':[skill,e],'EEQ':[skill,e,q]}[op]
            body=[combo(n)]
            if end:
                # A charge cannot immediately follow a reset normal counter.
                length=end+1 if (n+end)%5==0 else end
                body+=[cast(f'attack:{length}, charge')]
            extra=f' → {length}AZ' if end else ''
            add(f'★{op} → {n}A{extra}',setup,body,params=('终奏'+op,n,end))
    elif k=='vesna':
        # The first free Dance at C1+ and the Step after each C6 Dance
        # let the same four casts use fewer attack inputs. Try the shortest
        # useful feather groups and consume all available recasts each time.
        for a,b,c,when in product((0,2,3,4,6),(1,2,3,4,6),(0,1,2,3,6),(0,1,2)):
            if not 4<=a+b+c<=12 or (a+b+c)>8 and not c:
                continue
            if (a+b+c)>7 and a not in (0,4):
                continue
            start=[skill,combo(a),e,e]
            if when==1:
                start.append(q)
            body=[combo(b),e,e]
            if when==2:
                body.append(q)
            body+=[combo(c),*([e]*8)]
            name='E'+(f' → {a}A' if a else '')+' → EE'+(' → Q' if when==1 else '')
            name+=f' → {b}A → EE'+(' → Q' if when==2 else '')+(f' → {c}A' if c else '')
            add('★'+name+' → 连 E 至不可用',start,body,params=('逐段'+str(a),b,c,when))
    elif k=='mitya':
        from .technique import FIRST_ROUND
        # End the channel before the support refresh. The first and
        # second hold times are independent, including when initially equal.
        for length,tail,stop in product((0,90,120,105,135,150,180,210,255,300,345),(1,2),(90,114,120,145,180,255)):
            first=cast(f'charge[duration={length}]') if length else cast('charge')
            body=[first,q,cast(f'charge[duration={stop}]')]
            add(f'开炉 → Z{length or "∞"} → Q → Z{stop}'+(' → Z' if tail>1 else ''),
                body,[cast('charge')] if tail>1 else [],[cast('skill[hold=1]')],
                params=(length,tail,'stop'+str(stop)))
        if FIRST_ROUND:
            # Only the opening cycle starts without the prior round's
            # generation clock. Do not retime any later visit or the Q.
            from .technique import MIXED_START
            holds=FIRST_HOLDS if MIXED_START else (90,)
            for opening,length in product(holds,(0,90,120,75,105,135,150,180,210,255,300,345)):
                recurring=cast(f'charge[duration={length}]') if length else cast('charge')
                body=['if firstdrive {',cast(f'charge[duration={opening}]'),'firstdrive = 0;',
                      '} else {',recurring,'}',q,cast('charge')]
                add(f'开炉 → 首轮 Z{opening}、后续 Z{length or "∞"} → Q → Z → Z',
                    body,[cast('charge')],[cast('skill[hold=1]')],params=(length,2,f'open{opening}'))
    elif k=='anastasya':
        # The last two seals need not be separated by the same number of
        # attacks. Odd-length tails were missing on the checked branch.
        receive=cast('attack','.anastasya.burst.ready == 0 && .anastasya.burst.cd < 90')
        for n,left,right,tail in product((5,6,7,8,9,10),(0,1,2,3),(0,1,2,3),(1,3,5,7)):
            if left==right or not 11<=n+left+right+tail<=18:
                continue
            lead=[cast('skill[hold=1]'),receive,receive,'if .anastasya.burst.ready {',
                  cast(f'burst, attack:{n}'),e,combo(left),e,combo(right),e,'} else {',combo(6),'}']
            add(f'荣耀 · {n}A E {left}A E {right}A E {tail}A',lead,[combo(tail)],
                params=(n,left,right,tail,'check'))
    elif k=='cyno':
        # Prioritize the eye. A short wait or a dash can prevent a long
        # normal from taking the rest of the active window. No walk cancel.
        eye='.cyno.status.cyno-a1 > 0'
        hit=cast('skill',eye+' && .cyno.skill.ready')
        for op,n,count,method in product(('EQ','QE','有Q先Q','只E'),(2,4,5),(6,8,13,17,21,24),('等','闪')):
            fallback='if .cyno.burst.ready { cyno burst; } else { cyno skill; }'
            setup={'EQ':[e,q],'QE':[q,e],'有Q先Q':[fallback],'只E':[skill]}[op]
            cd='.cyno.skill.cd'
            window=f'{eye} && {cd} > 0 && {cd} <= 18'
            wait=(f'if {window} {{ wait({cd}); }}' if method=='等' else
                  cast('dash',window+' && .cyno.dash.ready'))
            if op=='只E' and count>13:
                continue
            text='最多等 18 帧' if method=='等' else '近冷却时尝试闪避'
            add(f'★{op} → {n}A 接 E → {count}A 逐次判眼，{text}',
                [*setup,combo(n),e],[combo(1),wait,hit]*count,params=(n,count,op,'抢眼'+method))
    elif k=='wriothesley':
        # Preserve enhanced N3 / N5 while moving the star-charged checks.
        # Compare shorter last groups instead of always completing 25 A.
        z=cast('charge','.wriothesley.gracious-rebuke-unveiling')
        for n,pattern,fin in product(range(14,31),((5,),(3,2),(2,3),(4,1)),(0,1)):
            opening=[skill,combo(5),z]
            tail=[]
            left=n-5
            i=0
            while left:
                step=min(left,pattern[i%len(pattern)])
                tail.extend([combo(step),z])
                left-=step
                i+=1
            if fin:
                tail.append(q)
            tag='、'.join(f'{x}A' for x in pattern)
            desc=f'E → 5A，之后按 {tag} 循环，打满 {n}A 截止，每组后检查星重击'
            add('★'+desc+(' → Q' if fin else ''),opening,tail,
                params=(n,pattern[0],fin,'分段星重'))
