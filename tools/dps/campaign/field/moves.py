"""Finite, state-aware blocks. Every input comes from the simulated player."""
from functools import lru_cache
from itertools import permutations, product
import os
from typing import NamedTuple

from ..live.rules import DURATION, render_rotation
from ..model import require
from .edition import QIXUAN,EXPERIMENTS

ORDERS = tuple(permutations((1, 2, 3)))
DIRECTED = os.getenv('FIELD_DIRECTED') in ('1','2','3','4','5','6')
RECORDED = frozenset(('sandrone', 'odette'))
# Support revisit at a driver breakpoint, segmented setups, or a normal weave.
LAYOUT = ('straight', 'return1', 'return2', 'return3', 'weave', 'late1', 'late2', 'late3',
          'split1', 'split2', 'split3', 'pre1', 'pre2', 'refresh1', 'refresh2', 'refresh3',
          'sync1', 'sync2', 'sync3', 'double1', 'double2', 'double3')
if QIXUAN:
    from .heritage import preparation,on_wave,supplements,SPLIT_START,SPLITS
    assert len(LAYOUT)==SPLIT_START
    LAYOUT+=SPLITS


class Move(NamedTuple):
    label: str
    pre: tuple
    first: tuple
    last: tuple
    parameters: tuple


def support_choices(name, original):
    """Append bounded ways to synchronize a skill or burst. Preserve old IDs.

    A skill may be about to come off cooldown when an ally swaps in, or its
    particles may be in flight as the next burst check happens. Only the
    currently active character may spend attacks to wait for those particles.
    Attach each condition to the action itself so a split visit stays intact.
    """
    moves=list(original)
    alternatives={}
    def wait(key,window):
        cd=f'.{name}.{key}.cd'
        return f'if {cd} > 0 && {cd} <= {window} {{ wait({cd}); }} '
    near=(f'.{name}.onfield && .{name}.burst.ready == 0 && .{name}.burst.cd < 90 '
          f'&& .{name}.energy + 32 >= .{name}.energymax')
    receive=(f'if {near} {{ {name} attack; }} '*2+f'if {near} {{ wait(16); }} ')
    for label,lines in original:
        if label not in ('E','EQ','QE','EE','hold','hold-Q','EZ','EEE','duet','QEE','turrets'):
            continue
        first_e=next((i for i,v in enumerate(lines) if '.skill.ready' in v or '.skill.cd' in v),None)
        first_q=next((i for i,v in enumerate(lines) if '.burst.ready' in v),None)
        def add(index,prefix,kind):
            if index is None:
                return
            action=tuple(prefix+v if i==index else v for i,v in enumerate(lines))
            alternatives.setdefault(action,label+'@'+kind)
        if first_e is not None:
            add(first_e,wait('skill',90),'e')
        if first_q is not None:
            add(first_q,wait('burst',90),'q')
            if first_e is not None and first_q>first_e:
                add(first_q,receive,'catch')
    seen={tuple(lines) for _,lines in moves}
    for lines,label in alternatives.items():
        if lines not in seen:
            moves.append([label,list(lines)])
    if DIRECTED:
        from .technique import support
        moves.extend(support(name))
    if QIXUAN or os.getenv('FIELD_DIRECTED')=='6':
        from .qixuan_moves import support
        moves.extend(support(name))
    if QIXUAN:
        moves.extend(supplements(name,moves))
    return moves


@lru_cache(None)
def combos(k, unlocked=False):
    if k in EXPERIMENTS:
        from .qixuan_moves import candidates
        return candidates(k)
    def cast(action, condition=''):
        text = f'{k} {action};'
        return f'if {condition} {{ {text} }}' if condition else text

    def combo(n):
        return cast('attack' if n == 1 else f'attack:{n}') if n else ''

    def add(label, first, last=(), pre=(), *, params):
        lines = [tuple(filter(None, section)) for section in (pre,first,last)]
        out.append(Move(label, *lines, params))

    out = []
    skill = cast('skill')
    e = cast('skill', f'.{k}.skill.ready')
    q = cast('burst', f'.{k}.burst.ready')
    z = cast('charge')
    if k == 'sandrone':
        # Release on the requested ray. E first clears remaining power.
        cap = 6 if unlocked else 3
        for count, short, anchor in product((2,3,1,4), (0,1,2), ('tail','mid','first','none','after')):
            ray = cast(f'charge[rays={max(1, cap-short)}]')
            blocks = []
            for j in range(count):
                pos = {'first':0, 'mid':count//2, 'tail':count-1}.get(anchor,-1)
                blocks.extend([skill, q if j == pos else '', ray])
            if anchor == 'after':
                blocks.append(q)
            add(f'{count}×E Z{max(1,cap-short)} · Q {anchor}', blocks[:3], blocks[3:],
                params=(count,short,anchor,'rays'))
        for count, duration, anchor in product((1,2,3), (180,240,300,360,420,480,540,600), ('first','tail','none','after')):
            castz=cast(f'charge[duration={duration}]')
            blocks=[[skill,q if (anchor=='first' and j==0) or (anchor=='tail' and j==count-1) else '',castz]
                    for j in range(count)]
            add(f'{count}×E Z{duration}f · Q {anchor}', blocks[0], sum(blocks[1:],[])+[q if anchor=='after' else ''],
                params=(count,duration,anchor,'held'))
    elif k == 'odette':
        # Her on-field role includes physical inputs, not just a swap into EE.
        for style, n, charge in product(('EEQ','QEE','EQE','EE','Q-E','pre'), (8,4,6,10,12,15,2,18), (0,1,2)):
            setup = {'EEQ':[skill,e,q], 'QEE':[q,e,e], 'EQE':[skill,q,e], 'EE':[skill,e],
                     'Q-E':[q,e], 'pre':[e]}[style]
            if charge:
                string = [cast(f'attack:{charge}, charge')]*max(1,n//3)
            else:
                string = [combo(n)]
            note=f'{n}A' if not charge else f'{len(string)}×{charge}AZ'
            add(f'{style} · {note}', setup, string, [skill] if style=='pre' else [],
                params=(style,n,charge))
    elif k == 'vesna':
        # E recasts depend on charges from actual feathers, Q and C1. Each
        # visit also tries consuming the C6 step after Dance when available.
        for n, burst, phase, groups in product((6,0,3,4,5,1,2), (1,2,0,3), (0,1,2), (2,1,3)):
            # Step replaces the next attack at C6 and doesn't advance N1.
            # Spend it first so an actual N1 always precedes the charge.
            az = ([cast('skill', '.vesna.status.vesna-spiritblade-step-ready > 0')] if unlocked else [])
            aa = [combo(n)] if n else az+[cast('attack, charge')]*2
            spend = [e,e] if unlocked else [e]
            opening = [skill] + aa*phase + [e,e]
            if burst == 1:
                opening += [q,*spend]
            body = []
            for i in range(groups):
                body += aa + [*spend]
                if i == 0 and burst == 2:
                    body += [q,*spend]
            if burst == 3:
                body += [q]
            add(f'E · {n or "2AZ"} × {phase}+{groups} · Q{burst}', opening, body+[e,e,e],
                params=(n,burst,phase,groups))
    elif k == 'mitya':
        # The hold is a real cooldown, independent of the tap-mode switch.
        hold = cast('skill[hold=1]')
        for length, tail, mode in product((0,90,120,75,105,135,150,180,210,255,300,345), (2,1,3,4,5), ('early','middle','late','earlyQ','noQ')):
            first = z if length == 0 else cast(f'charge[duration={length}]')
            pre = [] if mode == 'late' else [hold]
            section = ([hold] if not pre else []) + ([q,first] if mode == 'earlyQ' else [first,q if mode!='noQ' else ''])
            if mode != 'middle':
                section += [z]
            add(f'E · {mode} · Z{length or "∞"} + {tail}Z', section, [z]*(tail-int(mode!='middle')), pre,
                params=(length,tail,mode))
    elif k == 'anastasya':
        hold = cast('skill[hold=1]')
        receive = cast('attack', '.anastasya.burst.ready == 0 && .anastasya.burst.cd < 90')
        for n, gap, tail in product((10,9,8,7,11,12), (0,1,2,3,4), (0,1,2,3,4,5,6,7,8)):
            if not 9 <= n+gap*2+tail <= 20:
                continue
            release = 'skill, ' + (f'attack:{gap}, ' if gap else '')
            chain = cast(release*2+'skill', '.anastasya.skill.ready')
            add(f'荣耀 · {n}A · E间{gap}A · {tail}A',
                [hold,receive,receive,'if .anastasya.burst.ready {',cast(f'burst, attack:{n}'),
                 chain, '} else {',combo(6),'}',combo(tail)],params=(n,gap,gap,tail,'chain'))
        # Unequal gaps and a guarded E at each strike allow the state to
        # expire without stalling on a failed third recast.
        for n,left,right,tail in product((6,7,8,9,10,11),range(5),range(5),(0,2,4,6)):
            if not 9<=n+left+right+tail<=20:
                continue
            add(f'荣耀 · {n}A E {left}A E {right}A E {tail}A',
                [hold,receive,receive,'if .anastasya.burst.ready {',cast(f'burst, attack:{n}'),
                 e,combo(left),e,combo(right),e,'} else {',combo(6),'}'],[combo(tail)],
                params=(n,left,right,tail,'check'))
    elif k == 'cyno':
        endseer = cast('skill', '.cyno.status.cyno-a1 > 0 && .cyno.skill.ready')
        for count,n,setup,mode in product((4,3,2,5,6), (5,3,4,6,2), ('EQ','QE','E','Q'), ('eye','ready','fixed')):
            opening = {'EQ':[e,q], 'QE':[q,e], 'E':[skill], 'Q':[q]}[setup]
            if mode == 'eye':
                group = [combo(1),endseer]*n
            elif mode == 'ready':
                group = [combo(n),e]
            else:
                group = [combo(n),skill]
            add(f'{setup} · {count} × {n}A · {mode}', opening+group, group*(count-1),
                params=(count,n,setup,mode))
        for n,m,rounds,setup in product(range(1,7),range(3,8),range(1,5),('EQ','QE','E','Q')):
            opening={'EQ':[e,q], 'QE':[q,e], 'E':[skill], 'Q':[q]}[setup]
            # Basic attacks, first E as soon as it is available, then
            # check Endseer after each input (no unmeasured walk cancels).
            add(f'{setup} · {n}AE · {rounds*m}A 逐次判眼',opening+[combo(n),e],
                [combo(1),endseer]*(rounds*m),params=(rounds,m,setup,f'lead{n}'))
    elif k == 'wriothesley':
        for n, count, burst, finish in product((5,3,4,2,1), (3,2,4,5), ('tail','skip','first'), ('Z','auto','dash','A')):
            extra = {'Z':z,'auto':cast('charge', '.wriothesley.gracious-rebuke || .wriothesley.gracious-rebuke-unveiling'),
                     'dash':cast('dash', '.wriothesley.dash.ready'), 'A':''}[finish]
            segment = [combo(n),extra]
            add(f'E · {count} × {n}A{finish} · Q {burst}', [q if burst=='first' else '',skill,*segment],
                segment*(count-1)+[q if burst=='tail' else ''],params=(n,count,burst,finish))
    if DIRECTED:
        from .technique import additional
        additional(k,unlocked,cast,combo,add)
    require(out, f'no on-field inputs for {k}')
    return tuple(out)


@lru_cache(None)
def variants(driver):
    """Inverted index for changing one part of a combo without replacing it."""
    index={}
    rows=combos(driver)
    for i,move in enumerate(rows):
        p=move.parameters
        for j in range(len(p)):
            index.setdefault((j,p[:j]+p[j+1:]),[]).append(i)
    return tuple(tuple(tuple(index[j,p[:j]+p[j+1:]]) for j in range(len(p)))
                 for p in (m.parameters for m in rows))


def ordered(names, chars):
    # Prefer longer-lived skills early, tiebreak by key, then test all six orders.
    return ORDERS.index(tuple(sorted((1,2,3),key=lambda i: (-(chars[names[i]]['window'] or 13),names[i]))))


def current_combo(pool,plan):
    driver=pool.team.names[0]
    if driver in EXPERIMENTS:
        from .qixuan_moves import resolved
        return resolved(pool,plan)
    key=plan.members[0].cons >= (6 if driver=='vesna' else 1)
    return combos(driver,key)[plan.rotation[1]]


def policy(pool, plan):
    order, attack, *sup, style = plan.rotation[:6]
    pause, tune = plan.rotation[6:] or (0,0)
    names = pool.team.names
    driver = names[0]
    combo = current_combo(pool,plan)
    chosen = {i:pool.moves[names[i]][v] for i,v in enumerate(sup,1)}
    sequence = ORDERS[order]
    start, visits, end = list(combo.pre), [], []
    # A fresh hold can be placed before or in between the setup visits.
    pivot = style-10 if style in (11,12) else 0
    if pivot and not start:
        pivot=0
    for j,i in enumerate(sequence):
        if j==pivot:
            visits += start
        lines = chosen[i][1]
        if i==style-7 and len(lines)>1:
            visits += lines[:1]
            end += lines[1:]
        elif i==style-4:
            end += lines
        else:
            visits += lines
        if style==4:
            visits += [f'if .{names[i]}.onfield {{ {names[i]} attack; }}']
        elif QIXUAN and tune and i!=style-4:
            visits+=on_wave(names,i,tune)
    if 1<=style<=3:
        end += chosen[style][1]
    elif 13<=style<=15:
        i=style-12
        n=names[i]
        end += [f'if .{n}.burst.ready {{ {n} burst; }}',*chosen[i][1]]
    elif 16<=style<=18:
        i=style-15
        n=names[i]
        end += [f'if .{n}.burst.ready {{ {n} burst; }}',
                f'if .{n}.skill.cd > 0 && .{n}.skill.cd <= 120 {{ wait(.{n}.skill.cd); }}',*chosen[i][1]]
    elif 19<=style<=21:
        i=style-18
        end += [*chosen[i][1],*chosen[sequence[(sequence.index(i)+1)%3]][1]]
    active=driver if start and not pivot else names[sequence[0]]
    prepared=None
    if QIXUAN and style>=SPLIT_START:
        prepared,staging=preparation(names,sequence,chosen,style,tune)
        active=driver if start else names[prepared[0]]
        visits=[*start,*staging]
    first=combo.first
    label=combo.label
    if tune and driver in ('mitya','sandrone'):
        length=combo.parameters[0] if driver=='mitya' else combo.parameters[1]
        offset=(tune+1)//2 * (-1 if tune%2==1 else 1)
        if length>=60:
            actual=max(60,length+offset)
            first=list(first)
            start=first.index('} else {')+1 if 'if firstdrive {' in first else 0
            for pos,s in enumerate(first[start:],start):
                if f'duration={length}]' in s:
                    first[pos]=s.replace(f'duration={length}]',f'duration={actual}]',1)
                    break
            if first!=list(combo.first):
                label+=f' (首段 {actual}f)'
    if tune and driver=='anastasya' and plan.members[0].cons==6:
        # Unsealing the first ally replaces the C6 strike. Spend it while
        # it is still separate, either before Q or within the first 4 A.
        extra='if .anastasya.skill.ready { anastasya skill; }'
        first=list(first)
        if tune==1:
            first.insert(1,extra)
            label+=' · 先打六命 E'
        else:
            count=tune-2
            n=combo.parameters[0]
            pos=first.index(f'anastasya burst, attack:{n};')
            a=[f'anastasya attack:{count};'] if count else []
            first[pos:pos+1]=['anastasya burst;',*a,extra,f'anastasya attack:{n-count};']
            label+=f' · Q 后 {count}A 六命 E'
    last=combo.last
    if driver=='anastasya' and combo.parameters[-1]=='check':
        # A late seal can break in the final normals. A highlighted teammate
        # input is then a release, not a swap. Complete only outstanding
        # stages before asking another character to act.
        rescue=['if .anastasya.onfield && .anastasya.glory && .anastasya.paused && '
                '.anastasya.release-stage < 3 && .anastasya.skill.ready { anastasya skill; }']*3
        if end:
            first=[*first,*rescue]
        if last or not end:
            last=[*last,*rescue]
    if pause:
        end.append(f'delay({pause});')
    body=[*visits, *first, *end, *last]
    labels=dict(order=[names[i] for i in sequence],driver=label,
                support=[chosen[i][0] for i in sequence],layout=LAYOUT[style],pause=pause)
    if prepared:
        labels['prepared']=prepared
    if QIXUAN and tune and style!=4:
        labels['weaveSlots']=[i for i in sequence if i!=style-4 and on_wave(names,i,tune)]
    return active,body,labels


def render(pool, plan, n):
    rotation=plan.rotation
    require(len(rotation)==len(pool.dims) and all(type(v) is int and 0<=v<limit
            for v,limit in zip(rotation,pool.dims)), 'invalid on-field inputs')
    active, body, _ = policy(pool,plan)
    script=render_rotation(plan,pool.team,DURATION,n,active,body,recorded=RECORDED)
    if 'if firstdrive {' in body and 'let firstdrive = 1;' not in script:
        script=script.replace('while 1 {','let firstdrive = 1;\nwhile 1 {',1)
    return script
