"""Transfer input ideas between teams without transferring any scores.

A fast pass keeps useful evolution nominees, then fills remaining seed slots
with compatible driver sequences, common support orders and artifact builds.
The next discovery remeasures everything on its own 120 s seed range.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from ..model import require
from .audit import read_checkpoint
from .catalog import read_catalog
from .composer import Sequence, attach, limits
from .engine import SEED_SPACE
from .roster import BY_KEY, TEAMS, get_role
from .rotations import ORDERS, drivers
from .rules import DURATION, Plan, gold_range, render, validate
from .run import atomic, encode
from .search import PHASES, interleave


def match_driver(team, parent, source, donor):
    """Leave the current support order, weaving and visit split in place."""
    if team.names[0] != source.names[0]:
        return
    base, r = parent.rotation, donor.rotation
    split, weave = base[12:14] if len(base)>=14 else (0, 7 if base[5] else 0)
    if len(r) == 6:
        action = drivers(source)[r[1]]
        if action not in drivers(team):
            return
        yield parent._replace(rotation=(base[0],drivers(team).index(action),*base[2:5],int(bool(weave))))
        return
    if len(r)>14:
        from .duet import compatible
        if compatible(team):
            yield parent._replace(rotation=(base[0],0,*base[2:5],0,*r[6:12],split,weave,*r[14:]))
        return
    seq = Sequence(*r[6:12],split,weave)
    if any(v>=bound for v,bound in zip(seq,limits(team))):
        return
    # The cloud team needs at least one jumping route to reach the plunge.
    if team.goal == 'plunge-vape' and source.goal != team.goal:
        seq = seq._replace(right=4, times=min(1, seq.times))
    elif source.goal == 'plunge-vape' and team.goal != source.goal and seq.right in (4,5,6):
        seq = seq._replace(right=1 if seq.right==6 else 0)
    yield attach(parent,seq)


def match_supports(team, parent, source, donor):
    mutual = set(team.names[1:]).intersection(source.names[1:])
    if not mutual:
        return
    r = list(parent.rotation)
    other = donor.rotation
    # Slot indices are local. Translate both variant choices and relative
    # order by name and retain all slots unique to the destination.
    for i,n in enumerate(team.names[1:],1):
        if n in mutual:
            r[i+1] = other[source.names.index(n)+1]
    if len(mutual)>1:
        wanted = iter(team.names.index(source.names[i]) for i in ORDERS[other[0]]
                      if source.names[i] in mutual)
        order = tuple(next(wanted) if team.names[i] in mutual else i for i in ORDERS[r[0]])
        r[0] = ORDERS.index(order)
    yield parent._replace(rotation=tuple(r))


def match_artifacts(team, parent, source, donor):
    for i,n in enumerate(team.names):
        if n not in source.names:
            continue
        j = source.names.index(n)
        a, b = get_role(team,i), get_role(source,j)
        m = donor.members[j]
        if a.stats!=b.stats or m.artifact not in a.sets:
            continue
        # Never transfer a constellation, a paid weapon or a 100-level slot.
        if (parent.members[i].artifact,parent.members[i].mains,parent.members[i].rolls) != (
                m.artifact,m.mains,m.rolls):
            yield parent.change(i, artifact=m.artifact, mains=m.mains, rolls=m.rolls)


def partners(t):
    def priority(other):
        common = len(set(t.names[1:]).intersection(other.names[1:]))
        return (t.names[0]!=other.names[0], -common, other.goal!=t.goal, other.key)
    return sorted((other for other in TEAMS if other!=t and (t.names[0]==other.names[0]
                   or len(set(t.names[1:]).intersection(other.names[1:]))>=2)), key=priority)


def candidates(t, parent, sources):
    def stream(fn, category):
        for other, plan in sources:
            for proposal in fn(t,parent,other,plan):
                yield category, other.key, proposal
    yield from interleave((stream(match_driver,'driver'), stream(match_supports,'support'),
                           stream(match_artifacts,'artifacts')))


def mix(team, g, baseline, shared, existing, catalog):
    parent = baseline[team.key,g]
    options, metadata = [], []
    tested = {render(parent,team,DURATION,1)}

    def offer(kind, key, plan):
        try:
            validate(plan,team,catalog,g)
        except ValueError:
            if kind != 'artifacts':
                raise
            # A donor near the 12-gold threshold may have the higher cap.
            return
        script = render(plan, team,DURATION,1)
        if script not in tested:
            tested.add(script)
            options.append(plan)
            metadata.append([kind,key])
    for plan in existing[:6]:
        offer('evolved',team.key,plan)
    for kind,key,plan in candidates(team,parent,shared):
        if len(options)==12:
            break
        offer(kind,key,plan)
    for plan in existing[6:]:
        if len(options)==12:
            break
        offer('evolved',team.key,plan)
    require(options, f'no seeds for {team.key} {g}')
    return dict(team=team.key,gold=g,options=options,origin=metadata)


def transfer_inputs(root, keys, target_phase, catalog, cohort=None):
    """Borrow ideas only from a fully completed, immutable earlier round.

    The current point is always the recipient, even if the other team used
    another gold count. Never compare or transfer a score across teams.
    """
    if cohort is None:
        cohort = list(BY_KEY)
    require(len(cohort) == len(set(cohort)) and set(keys) <= set(cohort) <= set(BY_KEY),
            'unknown or incomplete transfer cohort')
    ranges = {k:gold_range(BY_KEY[k].names, catalog) for k in cohort}
    plans = {}
    for k in cohort:
        t = BY_KEY[k]
        a,b = ranges[t.key]
        for g in range(a,b+1):
            row = read_checkpoint(root, t.key, g, target_phase-1)
            plan = Plan.decode(row['plan'])
            validate(plan, t, catalog, g)
            d = row['detail']
            require((d['team'],d['gold'],d['phase'])==(t.key,g,target_phase-1) and
                    render(plan, t, DURATION, d['n']) == d['script'], 'different peer point')
            plans[t.key, g] = plan
    moves = {}
    for k in keys:
        team = BY_KEY[k]
        a,b = ranges[k]
        aligned = [t for t in partners(team) if t.key in ranges]
        for g in range(a,b+1):
            parent = plans[k,g]
            inputs, bodies = [], {render(parent,team,DURATION,1)}
            sources = []
            for t in aligned:
                lo,hi = ranges[t.key]
                sources.append((t,plans[t.key, max(lo,min(hi,g))]))
            for kind, source, proposal in candidates(team, parent, sources):
                try:
                    validate(proposal, team, catalog, g)
                except ValueError:
                    if kind != 'artifacts':
                        raise
                    continue
                body = render(proposal, team, DURATION, 1)
                if body not in bodies:
                    inputs.append((kind,source,proposal))
                    bodies.add(body)
                if len(inputs) >= 20:
                    break
            moves[k,g] = inputs
    return moves


def prepare(root, phase, previous, out, selected):
    catalog = read_catalog()
    meta = json.loads((root/'manifest.json').read_bytes())
    require(meta['seedSpace']==SEED_SPACE and meta['duration']==DURATION, 'campaign mismatch')
    baseline = {}
    ranges = {}
    for t in TEAMS:
        lo, hi = ranges[t.key] = gold_range(t.names,catalog)
        for g in range(lo,hi+1):
            rec = read_checkpoint(root,t.key,g,phase)
            plan = Plan.decode(rec['plan'])
            validate(plan,t,catalog,g)
            require(rec['detail']['script']==render(plan,t,DURATION,rec['detail']['n']), 'script')
            baseline[t.key,g] = plan
    counts = Counter()
    for t in selected:
        dst = out/t.key
        dst.mkdir(exist_ok=True, parents=True)
        ref = partners(t)
        a,b = ranges[t.key]
        for g in range(a,b+1):
            file = previous/t.key/f'{g:02d}.json.gz'
            prior = json.loads(gzip.decompress(file.read_bytes()))
            require((prior['team'],prior['gold'])==(t.key,g),'wrong discovery')
            shared = []
            for other in ref:
                lo,hi = ranges[other.key]
                shared.append((other,baseline[other.key,max(lo,min(hi,g))]))
            row = mix(t,g,baseline,shared,[Plan.decode(x) for x in prior['options']],catalog)
            target = dst/file.name
            if target.exists():
                require(gzip.decompress(target.read_bytes())==encode(row),'existing seed mix differs')
            else:
                atomic(target,gzip.compress(encode(row),mtime=0))
            counts.update(kind for kind,_ in row['origin'])
            counts['points'] += 1
            counts['shared'] += int(any(kind!='evolved' for kind,_ in row['origin']))
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--phase', choices=PHASES, default='refine')
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--teams')
    args = parser.parse_args()
    selected = [BY_KEY[k] for k in args.teams.split(',')] if args.teams else TEAMS
    print(json.dumps(prepare(args.baseline,PHASES[args.phase],args.previous,args.out,selected),
                     sort_keys=True))


if __name__ == '__main__':
    main()
