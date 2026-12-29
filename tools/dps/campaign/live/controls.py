"""Locked-build comparisons. Only the driver's inputs can change.

The controls run after selection, with the published seed prefix. They do
not determine which challenger wins, even if a control happens to score more.
"""
from math import sqrt
from statistics import fmean, stdev

from .composer import Sequence, attach, guard_release
from .engine import ratio
from .rotations import label
from .rules import DURATION, render


def alternatives(team, plan, extended=True):
    """Keep support order, support variants, weave and split visits fixed."""
    r = plan.rotation
    split, weave = r[12:14] if len(r) >= 14 else (0, 7 if r[5] else 0)
    actor = team.names[0]

    def option(name, *codes):
        return name, attach(plan, Sequence(*codes, split, weave))

    if actor == 'yanfei':
        # Identical QZ EAZ and identical unbuffed 2AZ x3. Separate the
        # decision to use a second E from the count of preceding normals.
        for tag, kind, count, end in (
            ('AZ ×6', 0, 6, 0), ('2AZ ×5', 1, 5, 0),
            ('AZ ×6 + EAZ', 0, 6, 2), ('2AZ ×5 + EAZ', 1, 5, 2),
            ('AZ ×6 + E2AZ', 0, 6, 8), ('AZ ×6 + EAZ 等水', 0, 6, 10),
            ('AZ ×6 + EAZ 缺水补 A', 0, 6, 12), ('AZ 等命中 ×6 + EAZ', 3, 6, 2),
        ):
            yield option(tag, 10, kind, count//2-1, kind, count-count//2-1, end)
    elif actor == 'hutao':
        tail = 4 if team.goal == 'plunge-vape' else 0
        for tag, start in (('4AZ ×3', 0), ('(2A闪2AZ) ×3', 57), ('2A闪 + 2AZ ×3', 225),
                           ('2AZ ×3', 228), ('AZ ×3', 285), ('(3A闪AZ) ×3', 114)):
            yield option(tag, start, 2, 0, tail, 6, 0)
    elif actor == 'ganyu':
        yield option('纯蓄力', 4, 0, 1, 0, 1, 0)
        yield option('E + 5 蓄', 3, 0, 1, 0, 2, 0)
        yield option('EQ + 5 蓄', 1, 0, 1, 0, 2, 0)
        yield option('E 蓄穿插', 3, 0, 1, 1, 2, 0)
        if team.goal == 'melt':
            yield option('前置 E 后看火底', 5, 5, 1, 4, 2, 0)
        else:
            yield option('先 Q 后铺莲', 7, 1, 1, 1, 1, 5)
    elif actor == 'kamisatoayaka':
        yield option('冲 A E Q · AZ ×4',0,0,1,0,1,1)
        yield option('冲 A E Q · 2AZ ×4',0,1,1,1,1,1)
        yield option('冲 A E Q · 3AZ ×4',0,2,1,2,1,1)
        yield option('E 冲 A Q · 2AZ ×4',2,1,1,1,1,1)
        yield option('冲 A Q E · 2AZ ×4',3,1,1,1,1,1)
    elif actor == 'xiao':
        yield option('双 E 连续落', 0, 0, 2, 0, 2, 0)
        yield option('双 E 普攻穿落', 0, 1, 2, 1, 2, 0)
        yield option('单 E 连续落', 1, 0, 2, 0, 2, 0)
        if plan.members[0].cons == 6:
            yield option('落地双 E', 0, 3, 2, 3, 2, 0)
            if extended:
                yield option('高落三 E', 0, 8, 2, 8, 2, 0)
                yield option('低落三 E', 0, 9, 2, 9, 2, 0)
                yield option('高落三 E 后转双 E', 0, 8, 1, 3, 1, 6)
                yield option('三 E 开局 · 高落三 E', 2, 8, 2, 8, 2, 0)
        if extended:
            yield option('双 E 连续低落', 0, 12, 2, 12, 2, 0)
            yield option('双 E 普重穿落', 0, 14, 2, 14, 2, 0)
    elif actor == 'keqing':
        yield option('EQE + AZ ×5', 0, 0, 1, 0, 2, 0)
        yield option('EQE + 2AZ ×4', 0, 1, 1, 1, 1, 0)
        yield option('QEE + AZ ×5', 1, 0, 1, 0, 2, 0)
        yield option('前置 E 后普重', 6, 0, 1, 1, 1, 1)
    elif actor == 'yelan':
        yield option('EQ + 12A', 0, 1, 1, 1, 1, 0)
        yield option('EQE + 12A', 5, 1, 1, 1, 1, 0)
        yield option('QE + 破局', 1, 6, 1, 6, 1, 2)
    elif actor == 'xianyun':
        yield option('单 E 落 Q', 0, 0, 2, 0, 3, 0)
        yield option('三 E 落 Q', 1, 0, 2, 0, 3, 0)
        yield option('三 E 追落', 1, 4, 2, 4, 3, 0)
    elif actor in ('pingmo', 'qingping', 'zhongli'):
        yield option('EQ + 12A', 0, 1, 1, 1, 1, 0)
        yield option('EQ + 3AZ ×4', 0, 5, 1, 5, 1, 0)
        if actor == 'pingmo' and 'xianyun' in team.names:
            yield option('EQ + 三普落', 0, 9, 1, 9, 2, 0)
        if actor == 'zhongli':
            yield option('短 E 共鸣', 1, 0, 0, 0, 0, 1)
        else:
            yield option('E 速切', 1, 1, 0, 0, 0, 0)
    elif actor == 'anastasya':
        for n in (8, 9, 10):
            yield option(f'荣耀 · {n} 普后查裁灭', 0, 0, n-7, 0, 0, 0)
    elif actor == 'mitya':
        yield option('过载 + 2AZ', 0, 1, 1, 1, 1, 0)
        yield option('过载 + 3AZ', 0, 2, 1, 2, 1, 0)
        yield option('稳态 + 2AZ', 2, 1, 1, 1, 1, 0)
    elif actor == 'danica':
        yield option('定锚 + 4AE', 0, 0, 1, 0, 1, 0)
        yield option('定锚 + 2AE', 0, 1, 1, 1, 1, 0)
        yield option('先 Q 后定锚', 1, 0, 1, 0, 1, 0)


def half(diffs):
    return round(1.96*stdev(diffs)/sqrt(len(diffs)), 3)


def contrast(before, after):
    differences = [b-a for a, b in zip(before, after)]
    return dict(mean=round(fmean(after), 3), delta=round(fmean(differences), 3),
                half=half(differences))


def crossover(ev, previous, current, baseline, published):
    """Two-factor check, preserving price and the incumbent comparison seeds.

    Render against the chosen members every time. A different constellation
    may change a stamina guard, charge use, seal state, or skill availability.
    """
    n = len(baseline)
    winner = published[:n]
    raw = {}
    data = dict(n=n, origin=round(fmean(baseline), 3), both=contrast(baseline, winner))
    for key, trial in [('gear', current._replace(rotation=previous.rotation)),
                       ('inputs', previous._replace(rotation=current.rotation))]:
        if trial == previous:
            values = baseline
        elif trial == current:
            values = winner
        else:
            pair = ev.evaluate(guard_release(ev.pool.team, trial), n, 'cross', detail=True)
            if not pair:
                return None
            values = pair.samples[0]['values']
        raw[key] = values
        data[key] = contrast(baseline, values)
    interaction = [z-x-y+a for a, x, y, z in zip(baseline, raw['gear'], raw['inputs'], winner)]
    data['interaction'] = dict(delta=round(fmean(interaction), 3), half=half(interaction))
    return data, raw


def metrics(raw):
    tr = raw['trace']
    result = dict(success=raw['success'], eligible=raw['eligible'], hits=raw['hits'],
                  rate=ratio(raw['success'], raw['eligible']),
                  q=raw['members'][0]['bursts'], e=raw['members'][0]['skills'],
                  personal=round(raw['members'][0]['damage']/(DURATION*raw['n']), 2))
    if 'yanfei' in tr:
        y = tr['yanfei']
        result.update(doubleHit=y['doubleHit'], follow=y['followUp'], vaped=y['followVape'],
                      full=sum(x['seals'][4] for x in y['groups'].values()),
                      charges=sum(sum(x['seals']) for x in y['groups'].values()))
    if 'hutao' in tr:
        h = tr['hutao']
        result.update(enabled=h['enabled'], shadows=[r[-1] for r in h['shadows']],
                      first=[sum(r) for r in h['shadows']], follow=h['hits'][3],
                      fullVapes=sum(h['fullVapes']))
    return result


def experiment(ev, winner, reference, n=128):
    """Pair every alternate with the same prefix of the locked validation."""
    team = ev.pool.team
    n = min(n, len(reference))
    base = reference[:n]
    cases, raw_values = [], []
    for name, trial in alternatives(team, winner, extended=ev.phase == 'review'):
        score = ev.evaluate(trial, n, 'inputs', detail=True)
        if not score:
            continue
        raw = score.samples[0]
        values = raw['values']
        different = [v-b for v, b in zip(values, base)]
        script = render(trial, team, DURATION, n)
        cases.append(dict(name=name, field=label(team, trial)['field'], mean=round(fmean(values), 3),
                          sd=round(stdev(values), 3), delta=round(fmean(different), 3),
                          half=half(different), stats=metrics(raw),
                          body=script[script.index('active '):]))
        raw_values.append(values)
    data = dict(n=n, reference=round(fmean(base), 3), cases=cases)
    return data, raw_values
