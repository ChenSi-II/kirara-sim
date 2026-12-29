"""Extra inputs for the hand-directed pass. The independent pass keeps its old IDs."""
from itertools import product
import os

SECOND=os.getenv('FIELD_DIRECTED') in ('2','3','4','5','6')
FINAL=os.getenv('FIELD_DIRECTED') in ('3','4','5','6')
EXTENDED=os.getenv('FIELD_DIRECTED') in ('4','5','6')
FIRST_ROUND=os.getenv('FIELD_DIRECTED') in ('5','6')
MIXED_START=os.getenv('FIELD_DIRECTED')=='6'


def support(name):
    """Use short holds, particle-aware checks and preplanned second visits."""
    k=name
    e=f'if .{k}.skill.ready {{ {k} skill; }}'
    q=f'if .{k}.burst.ready {{ {k} burst; }}'
    if k=='diona':
        yield ['长 E 接球，74 能量开 Q',['diona skill[hold=1];','if .diona.energy >= 74 { diona burst; }']]
        yield ['长 E，等 Q 冷却',['diona skill[hold=1];',
              'if .diona.burst.cd > 0 { wait(.diona.burst.cd); }',q]]
        yield ['长 E 接球再 Q',['diona skill[hold=1];',
              'if .diona.burst.ready == 0 && .diona.energy >= 58 { diona attack; }',q]]
    elif k=='odette':
        yield ['双 E（等冷却）',['odette skill, skill;']]
        yield ['E 接终奏，接球再 Q',['odette skill, skill;',q]]
        yield ['优先 Q 接终奏',['if .odette.burst.ready { odette burst; } else { odette skill; }',e]]
        yield ['双 E 接可用的 Q',['if .odette.skill.ready { odette skill, skill; }',q]]
    elif k=='alyosha':
        yield ['E，70 能量开 Q',['alyosha skill;','if .alyosha.energy >= 70 { alyosha burst; }']]
        yield ['E 接球再开 Q',['alyosha skill;','if .alyosha.burst.ready == 0 && .alyosha.energy >= 54 { alyosha attack:2; }',q]]
    elif k=='anastasya':
        yield ['慈爱 E，接 Q',['anastasya skill;',q]]
        yield ['慈爱 E 等 Q',['anastasya skill;','if .anastasya.energy >= 36 { anastasya burst; }']]
    elif k=='danica':
        yield ['连 E 接 Q',[e,e,q]]
        yield ['连 E 接 Q 补 E',[e,e,q,e]]
    elif k=='mitya':
        yield ['开炉接 Q，首段重击',['if .mitya.skill.cd == 0 { mitya skill[hold=1]; }',q,'mitya charge[duration=90];']]
    elif k=='valeriy':
        yield ['E 接特殊重击（等冷却）',['valeriy skill, charge;']]
        if SECOND:
            # Tapping uses the mortar at 40 potential and a normal otherwise.
            yield ['Q 接普攻，有蓄势时改放炮击',['if .valeriy.burst.ready { valeriy burst, attack; }',e]]
        else:
            yield ['Q 接特殊重击',['if .valeriy.burst.ready { valeriy burst, charge; }',e]]
    elif k=='yumemizukimizuki':
        yield ['先 Q，短 E 留场',['if .yumemizukimizuki.burst.ready { yumemizukimizuki burst; }',
                                      'if .yumemizukimizuki.skill.ready { yumemizukimizuki skill; wait(34); }']]
    elif k=='sandrone':
        yield ['战技，Q 接三道射线',[e,q,'sandrone charge[rays=3];']]
    elif k=='cyno':
        end='if .cyno.status.cyno-a1 > 0 && .cyno.skill.ready { cyno skill; }'
        yield ['变身判眼后交接',['cyno skill;']+['cyno attack;',end]*10]
        yield ['短变身交接',['cyno skill, attack:3;']]


def additional(k,unlocked,cast,combo,add):
    """Append to existing move IDs, keeping the matching variant arity."""
    skill=cast('skill')
    e=cast('skill',f'.{k}.skill.ready')
    q=cast('burst',f'.{k}.burst.ready')
    z=cast('charge')
    dash=cast('dash',f'.{k}.dash.ready')
    if k=='sandrone':
        # The fourth skill multiplier requires strictly more than 50 power.
        # Let E consume the remaining power at the end of the field window.
        cap=6 if unlocked else 3
        for count,short,when,kind in product((1,2,3),(0,1),('起手','末轮','末段','跳过'),('收尾E','直接重击')):
            ray=cast(f'charge[rays={cap-short}]')
            first=[skill] if kind=='收尾E' else []
            last=[]
            for j in range(count):
                seq=last if j else first
                if j:
                    seq.append(skill)
                if (when=='起手' and j==0) or (when=='末轮' and j==count-1):
                    seq.append(q)
                seq.append(ray)
            last.append(e)
            if when=='末段':
                last.append(q)
            label=('E → ' if kind=='收尾E' else '')+f'{count} ×（重击至第 {cap-short} 条射线 → E），Q {when}'
            add('★'+label,first,last,params=(count,short,when,kind))
    if k=='vesna':
        # Preload two swords, funnel the burst into Dance. Do not lose the
        # six-feather refill while sitting on three charges during a long string.
        ready=[e,e] if unlocked else [e]
        for sequence,pos,lead,groups in product(('AZ','3A','混合','6A'),(0,1,2,3),(0,1),(1,2,3)):
            az=[cast('attack, charge')]*2
            op=[skill]+(az if lead else [])+[e,e]
            tail=[]
            def burst(section):
                section.extend([q,*ready])
            if pos==1:
                burst(op)
            for i in range(groups):
                seq=('AZ' if i%2==0 else '3A') if sequence=='混合' else sequence
                tail.extend(az if seq=='AZ' else [combo(int(seq[0]))]*2 if seq=='3A' else [combo(6)])
                tail.extend(ready)
                if pos==2 and i==0:
                    burst(tail)
            if pos==3:
                burst(tail)
            tail.extend([e]*4)
            names={'AZ':'两次 AZ','3A':'两次 3A','混合':'交替两次 AZ 与两次 3A','6A':'6A'}
            label='E → '+('两次 AZ → ' if lead else '')+f'EE → {groups} ×（{names[sequence]} → 连 E）'
            label+='，'+('跳过 Q','EE 后 Q','首组后 Q','收尾 Q')[pos]
            add('★'+label,op,tail,params=(sequence,pos,lead,groups))
    if k=='odette':
        # Offset the first skill and Coda. Other characters can supply a
        # conversion trigger in between. Keep a second visit to exploit Q.
        for first,count,n,burst in product(('E','Q','留场E'),(2,3,4,5),(2,3,4),('先Q','后Q','省Q')):
            if first=='Q' and burst!='省Q':
                continue
            pre={'E':[skill],'Q':[q],'留场E':[]}[first]
            setup=([skill] if not pre else [])+([q] if burst=='先Q' else [])+[e]
            run=[cast(f'attack:{n}, charge')]*count
            if burst=='后Q':
                run.append(q)
            label=f'{first} → {burst} → 终奏 → {count} × {n}AZ'
            if burst!='先Q':
                label=f'{first} → 终奏 → {count} × {n}AZ'+(' → Q' if burst=='后Q' else '')
            add('★'+label,setup,run,pre,params=(first+'-'+burst,count,n))
    if k=='wriothesley':
        # Preserve N5 after a dash at N4. Also test a short last string
        # before leaving the field to avoid repeating unenhanced attacks.
        for n,count,when,mode in product((0,3,5),(2,3,4),('起手','末尾','跳过'),('四闪','五重','五普')):
            full=([combo(4),dash,combo(1),z] if mode=='四闪' else [combo(5),z] if mode=='五重' else [combo(5)])
            setup=([q] if when=='起手' else [])+[skill,*full]
            run=full*(count-1)+([combo(n),z] if n else [])+([q] if when=='末尾' else [])
            desc={'四闪':'4A 闪避 1AZ','五重':'5AZ','五普':'5A'}[mode]
            label=f'E → {count} ×（{desc}）'+(f' → {n}AZ' if n else '')+f'，Q {when}'
            add('★'+label,setup,run,params=(n,count,when,mode))
    if k=='cyno':
        # Force the first judgement just inside the eye. Take the short
        # transformation before the supports, then the longer one after.
        eye=cast('skill','.cyno.status.cyno-a1 > 0 && .cyno.skill.ready')
        for opening,tail,reps in product(('前置E','前置判眼','短轴再Q','双短轴'),(5,7,9,11),(1,2,3)):
            if opening=='双短轴' and reps!=1:
                continue
            pre=[skill]+([combo(1),eye]*10 if opening=='前置判眼' else [])
            if opening in ('双短轴','短轴再Q'):
                pre=[]
            front=([skill]+[combo(1),eye]*10 if not pre else [q,combo(2),e])
            last=([skill] if opening=='双短轴' else [q] if opening=='短轴再Q' else [])+[combo(1),eye]*(tail*reps)
            note={'前置E':'前置 E → Q 2A E','前置判眼':'前置 E 10A 判眼 → Q 2A E',
                  '双短轴':'E 10A 判眼 → E','短轴再Q':'E 10A 判眼 → Q'}[opening]
            add(f'★{note} → {reps*tail}A 逐次判眼',front,last,pre,params=(reps,tail,opening,'双段'))
    if SECOND:
        advanced(k,unlocked,cast,combo,add)
    if EXTENDED:
        from .finish import sequences
        sequences(k,unlocked,cast,combo,add)


def advanced(k,unlocked,cast,combo,add):
    skill=cast('skill')
    e=cast('skill',f'.{k}.skill.ready')
    q=cast('burst',f'.{k}.burst.ready')
    if k=='wriothesley':
        # A late N3 or N4 can push HP below the threshold before N5.
        # Check the live condition only after a completed normal.
        enhanced=cast('charge','.wriothesley.gracious-rebuke-unveiling')
        for n,first,end,pattern in product((13,15,17,19,21,23,25),(3,5,8),('开Q','不Q'),('逐次','三五')):
            opening=[skill,combo(first),enhanced]
            body=[]
            if pattern=='逐次':
                body=[combo(1),enhanced]*(n-first)
            else:
                left=n-first
                while left:
                    step=min(3,left)
                    body+=[combo(step),enhanced]
                    left-=step
                    if left:
                        step=min(2,left)
                        body+=[combo(step),enhanced]
                        left-=step
            if end=='开Q':
                body.append(q)
            test='每次' if pattern=='逐次' else '交替 3A、2A'
            label=f'E → {first}A 起手，共 {n}A，起手和后续{test}后检查星重击'
            add('★'+label+(' → Q' if end=='开Q' else ''),opening,body,params=(n,first,end,pattern))
    if k=='cyno':
        # Take the first eye with the short E form, then start Q without
        # swapping. For the last two bolts, check after every normal.
        eye=cast('skill','.cyno.status.cyno-a1 > 0 && .cyno.skill.ready')
        for n,rounds,start in product((8,9,10,11,12),(8,10,13,15,17,21,24),('短长','长短','先Q')):
            first=([q] if start!='短长' else [skill])+[combo(1),eye]*n
            follow=[q] if start=='短长' else [e] if start=='长短' else []
            label={'短长':'E','长短':'Q','先Q':'Q'}[start]+f' → {n}A 判眼'
            label+={'短长':' → Q','长短':' → E','先Q':''}[start]+f' → {rounds}A 判眼'
            add('★'+label,first,follow+[combo(1),eye]*rounds,params=(rounds,n,start,'判眼'))
    if k=='vesna':
        # Use the last normal's three feathers and only cast Dance while
        # available. A C6 Step after Dance replenishes another half charge.
        step=[e] if unlocked else []
        for pattern,position,extra in product(('六三','三六','六六','重六','六重','重三'),(0,1,2),(0,1,2)):
            opening=[skill,e,e]+([q] if position==0 else [])+[e,*step]
            body=[]
            for j,token in enumerate(pattern,1):
                body+=([cast('attack, charge')]*2 if token=='重' else [combo(6 if token=='六' else 3)])
                if j==position:
                    body+=[q]
                body+=[e,*step,e,*step]
            if extra:
                body+=[combo(3*extra),e,*step,e,*step]
            note=' → '.join({'重':'两次 AZ','六':'6A','三':'3A'}[x]+' 接 E' for x in pattern)
            if extra:
                note+=f' → {3*extra}A 接 E'
            when=('开场连 E 后 Q','第一组普重击后 Q','第二组普重击后 Q')[position]
            add('★E → 连 E → '+note+'，'+when,opening,body,params=(pattern,position,extra,'舞'))
    if k=='sandrone':
        # Repair between two rays and clear the last bar before the supports.
        cap=6 if unlocked else 3
        for a,b,anchor,finish in product((0,1,2),(0,1,2),('开局','中间','最后','不开'),(0,1)):
            x=cast(f'charge[rays={cap-a}]')
            y=cast(f'charge[rays={cap-b}]')
            front=[skill]+([q] if anchor=='开局' else [])+[x]
            body=[skill]+([q] if anchor=='中间' else [])+[y]+([e] if finish else [])+([q] if anchor=='最后' else [])
            add(f'★E 重击 {cap-a} 道 → E 重击 {cap-b} 道'+(' → E' if finish else '')+f'，{anchor} Q',
                front,body,params=(a,b,anchor,'非对称'+str(finish)))
    if k=='odette':
        # Use EE or QE near the 15-second recast. The other two visits
        # use actual skill readiness rather than assuming two Coda charges.
        for n,count,when,combo_first in product((1,2,3,4,5),(1,2,3,4),('先Q','收Q','不开Q'),(0,1)):
            lead=[skill,q,e] if when=='先Q' else [skill,e]
            if combo_first:
                lead+=[combo(n)]
            # A sword user cannot queue a charge at a reset normal counter.
            # After the fifth normal start a fresh N1 before the charge.
            length=6 if n==5 and FINAL else n
            body=[cast(f'attack:{length}, charge')]*count+([q] if when=='收Q' else [])
            note=('EQE' if when=='先Q' else 'EE')+(f' → {n}A' if combo_first else '')
            add(f'★{note} → {count} × {length}AZ'+(' → Q' if when=='收Q' else ''),lead,body,
                params=(when+str(combo_first),n,count))
