"""Read-only telemetry for the finite 120 s study, separate from scoring.

Only the small structured snapshot is public. All directories below are
relative to the private workspace. The collector can span batch handoffs;
it has no job control, never processes raw scores and never starts workers.
"""
import argparse
import re
import time
from pathlib import Path

from .catalog import read_catalog
from .engine import SEED_SPACE
from .quest import AFFECTED
from .roster import TEAMS
from .technique import SUBJECTS
from .rules import gold_range
from .run import load_latest, public


def ladder(catalog):
    return {t.key: range(lo, hi + 1) for t in TEAMS
            for lo, hi in [gold_range(t.names, catalog)]}


def saved(folder, keys):
    if not folder.is_dir():
        return set()
    pattern = re.compile(r'([0-9]{2})\.json\.gz')
    return {int(m[1]) for f in folder.iterdir() if (m := pattern.fullmatch(f.name))
            and int(m[1]) in keys and f.is_file()}


def activity(folder, key, golds, now):
    record = load_latest(folder/key/'status.json') or {}
    if (record.get('team') == key and record.get('gold') in golds
            and record.get('stage') in ('weave', 'race')
            and all(type(record.get(k)) is int and record[k] >= 0
                    for k in ('at', 'samples', 'trials', 'gold'))
            and 0 <= now-record['at'] < 100):
        return [key, record['gold'], record['stage'], record['at'],
                record['samples'], record['trials']]


def read_batches(root, limits):
    packages = [*(root/'legacy34').glob('guide[0-9][0-9]'), *root.glob('train[A-Z]*')]
    for folder in sorted(packages):
        settings = load_latest(folder/'settings.json')
        if not settings or settings.get('seedSpace') != SEED_SPACE:
            continue
        for key in settings.get('keys', []):
            if key in limits:
                yield folder, key


def charge_progress(root, limits, now):
    """Use only completed files and bounded public counters, never trial values."""
    paths = [root/name for name in ('duetCorpus','duetDuel','duetTune','duetFinal')]
    models = root/'duetModels'
    info = load_latest(paths[0]/'settings.json')
    if not info or info.get('seedSpace') != SEED_SPACE:
        return None
    rows, live, events = [], [], []
    tests=('marginal','quest','technique','follow')
    ledger = dict.fromkeys(('corpus','duel','tune','final','weapons','curve'),0)
    auxiliary = []
    # The original columns keep their positions for cached clients.
    # Sample counters are independent of the models, which only rank.
    sense = dict.fromkeys(('profile','gear','ablate','guided','polish'),0)
    extra_paths = [root/n for n in ('perceptionPool','senseCandidates','senseDuel',
                                     'senseTune','senseFinal')]
    ready = [(load_latest(p/'settings.json') or {}).get('seedSpace') == SEED_SPACE
             for p in extra_paths]
    sense_weights = root/'senseModels'
    learned = load_latest(sense_weights/'summary.json') or {}
    if (learned.get('seedSpace') != SEED_SPACE or not (sense_weights/'weights.npz').is_file()
            or type(learned.get('at')) is not int or learned.get('mode') != 'ready'):
        learned = {}
    post = dict.fromkeys(tests,0)
    mode_paths = [*paths, root/'weaponTable',root/'duetCurve',*(root/('checks'+k) for k in tests)]
    for team in TEAMS:
        k = team.key
        if k not in limits or team.names[0] != 'yanfei' or 'nicole' not in team.names:
            continue
        gs=limits[k]
        done = [saved(p/k, gs[::5] if j==1 else gs) for j,p in enumerate(paths)]
        trained = int((models/(k+'.npz')).is_file() and (models/(k+'.json')).is_file())
        rows.append([k,len(done[0]),trained,*map(len,done[1:])])
        if trained:
            info_at=load_latest(models/(k+'.json')) or {}
            at=info_at.get('at')
            if info_at.get('team')==k and type(at) is int and 0<at<=now:
                events.append([at,k,None,1,0])
        done += [saved(folder/k,gs[int(i==6):]) for i,folder in enumerate(mode_paths[4:],4)]
        held = set(gs[::5])
        scopes = (gs,set(gs)-held,held,gs,gs)
        with_model = int(k in learned.get('teams',[]))
        if with_model and 0<learned['at']<=now:
            events.append([learned['at'],k,None,13,0])
        extra = [saved(p/k,scope) if ok else set() for p,scope,ok in zip(extra_paths,scopes,ready)]
        auxiliary.append([k,*map(len,done[4:])])
        if any(ready):
            auxiliary[-1].extend([len(extra[0]),len(extra[1]),with_model,*map(len,extra[2:])])
        done.extend(extra)
        for j,(name,folder) in enumerate(zip((*ledger,*post,*sense),[*mode_paths,*extra_paths])):
            if name in sense and not ready[j-len(mode_paths)]:
                continue
            for f in (folder/k).glob('??.work'):
                if not f.stem.isdigit():
                    continue
                d=load_latest(f)
                if (not d or d.get('team')!=k or d.get('gold') not in gs or int(f.stem)!=d['gold']
                    or d.get('mode') not in (name,'done')
                    or not all(type(d.get(x)) is int and d[x]>=0 for x in
                        ('at','done','total','epoch','rounds','samples'))
                    or d['done']>d['total']):
                    continue
                if name in sense and d['gold'] not in scopes[j-len(mode_paths)]:
                    continue
                counter=sense if name in sense else post if name in post else ledger
                if d['gold'] in done[j]:
                    if d.get('mode')=='done':
                        counter[name]+=d['samples']
                        if 0<d['at']<=now:
                            events.append([d['at'],k,d['gold'],j+int(j>0)+int(j>=12),d['samples']])
                    continue
                if d.get('mode')!=name or not 0<=now-d['at']<120:
                    continue
                counter[name]+=d['samples']
                live.append([k,d['gold'],name,d['at'],d['samples'],d['done'],
                             d['total'],d['epoch'],d['rounds']])
    tr=load_latest(models/'status.json') or {}
    if (tr.get('team') in [x[0] for x in rows] and tr.get('mode')=='train'
        and all(type(tr.get(x)) is int and tr[x]>=0 for x in ('at','done','total','samples'))
        and 0<=now-tr['at']<180 and tr['done']<=tr['total']):
        live.append([tr['team'],None,'train',tr['at'],tr['samples'],tr['done'],tr['total'],0,0])
    progress=load_latest(sense_weights/'status.json') or {}
    if (not learned and progress.get('team') in [x[0] for x in rows] and progress.get('mode')=='learn'
        and all(type(progress.get(x)) is int and progress[x]>=0 for x in ('at','done','total','samples'))
        and 0<=now-progress['at']<180 and progress['done']<=progress['total']):
        live.append([progress['team'],None,'learn',progress['at'],progress['samples'],
                     progress['done'],progress['total'],0,0])
    live.sort(key=lambda r:-r[3])
    events.sort(key=lambda r:-r[0])
    return dict(rows=rows, active=live, recent=events, post=post, depth=info['depth'], rounds=info['rounds'],
                parents=info['parents'], n=info['n'],samples=ledger,auxiliary=auxiliary,sense=sense)


def latest_match(folder,engine):
    """Expose only a small index. Observation values are fetched on demand."""
    docs=load_latest(folder/'kirara-120-c1-advance.js')
    if not isinstance(docs,list) or len(docs)!=1:
        return None
    doc=docs[0]
    if not isinstance(doc,dict) or (doc.get('version'),doc.get('seedSpace'),doc.get('engine'),
            doc.get('n'))!=('charge-matched-1',SEED_SPACE,engine,192):
        return None
    if not isinstance(doc.get('summary'),list) or len(doc['summary'])!=2:
        return None
    counts=[]
    for r in doc['summary']:
        values=[r.get(k) for k in ('count','up','same','uncertain','down')]
        if not all(type(v) is int and 0<=v<=225 for v in values) or sum(values[1:])!=values[0]:
            return None
        counts.append(values)
    samples=(2*counts[0][0]+counts[1][0])*192
    if (samples!=doc.get('samples') or counts[0][0]<counts[1][0] or type(doc.get('at')) is not int):
        return None
    return dict(at=doc['at'],counts=counts,samples=samples)


def clock_progress(root,limits,engine):
    """Reuse closed pilot records, counted in the joint pass only once."""
    folder=root/'tempoSet'
    meta=load_latest(folder/'settings.json')
    if not meta or (meta.get('version'),meta.get('engine'),meta.get('seedSpace'))!=(
            'tempo-features-1',engine,SEED_SPACE):
        return None
    stats=load_latest(root/'tempoModels'/'status.json') or {}
    ready=load_latest(root/'tempoModels'/'summary.json') or {}
    keys=sorted(meta.get('policies',{}))
    if len(keys)!=7 or not all(k in limits for k in keys):
        return None
    since=load_latest(root/'tempoArena'/'settings.json') or {}
    active=since.get('engine')==engine and since.get('seedSpace')==SEED_SPACE and not since.get('pilot')
    totals,samples=0,0
    points=[]
    for k in keys:
        trained,held=0,0
        for i,g in enumerate(limits[k]):
            if i%5:
                trained+=int((folder/k/f'{g:02d}.npz').is_file())
            elif active and (root/'tempoArena'/k/f'{g:02d}.json.gz').is_file():
                info=load_latest(root/'tempoArena'/k/f'{g:02d}.work')
                if info and info['mode']=='done' and info['team']==k and info['gold']==g:
                    held+=1
                    samples+=info['samples']
        totals+=trained
        points.append([k,trained,held])
    completed=bool(ready.get('origin')==meta and not ready.get('pilot') and ready.get('mode')=='ready'
                   and ready.get('rows')==177*3*1024 and totals==177)
    return dict(points=points,rows=totals*3*1024,stage=stats.get('mode'),at=stats.get('at'),
                done=stats.get('epoch',0),epochs=stats.get('total',0),
                trained=completed,params=ready.get('params') if completed else None,samples=samples)


def atlas_progress(root,limits,engine):
    """Count the exact replays separately from new attribute probes."""
    stages=[]
    eligible=[t.key for t in TEAMS if t.key in limits and t.names[0]=='yanfei' and 'nicole' in t.names]
    if len(eligible)!=7:
        return None
    for j,key in ((2,'portraitPre'),(3,'portraitFinal')):
        folder=root/key
        info=load_latest(folder/'settings.json') or {}
        if (info.get('version'),info.get('engine'),info.get('seedSpace'),info.get('phase'),
                info.get('pairs'))!=('party-atlas-1',engine,SEED_SPACE,j,16 if j==2 else 128):
            continue
        samples=0
        by=[]
        recent=0
        for k in sorted(eligible):
            done=0
            for g in saved(folder/k,limits[k]):
                rec=load_latest(folder/k/f'{g:02d}.work')
                if not rec or (rec.get('team'),rec.get('gold'),rec.get('mode'))!=(k,g,'done'):
                    continue
                if (type(rec.get('samples')) is not int or type(rec.get('at')) is not int or
                    not (rec['samples']==0 if j==2 else
                          32*128<=rec['samples']<=44*128 and rec['samples']%128==0)):
                    continue
                samples+=rec['samples']
                recent=max(recent,rec['at'])
                done+=1
            by.append([k,done])
        stages.append(dict(phase=j,actors=by,samples=samples,at=recent))
    return stages or None


def latest_joint(folder,engine):
    """Only publish counts from the checked public file, never read live candidates."""
    docs=load_latest(folder/'kirara-120-c1-joint.js')
    if not isinstance(docs,list) or len(docs)!=1 or not isinstance(docs[0],dict):
        return None
    d=docs[0]
    if ((d.get('version'),d.get('seedSpace'),d.get('engine'),d.get('n'))!=
            ('joint-sense-1',SEED_SPACE,engine,384) or not isinstance(d.get('summary'),dict)
            or not isinstance(d.get('points'),list) or type(d.get('at')) is not int):
        return None
    rows=[]
    for key in ('guided-original','polish-original','polish-guided','guided-tune'):
        summary=d['summary'].get(key)
        if not summary:
            rows.append([0]*5)
            continue
        values=[summary.get(k) for k in ('count','up','same','uncertain','down')]
        if not all(type(v) is int and 0<=v<=225 for v in values) or sum(values[1:])!=values[0]:
            return None
        rows.append(values)
    main,final,cross,earlier=[r[0] for r in rows]
    if (not main or main!=len(d['points']) or final!=cross or final>main or earlier>min(72,main)
            or d.get('samples')!=384*(2*main+final+earlier)):
        return None
    return dict(counts=rows,samples=d['samples'],at=d['at'])


def axis_progress(seq,root,limits,engine,now):
    """Publish completion counts only, without exposing unverified trial scores."""
    folder=root/'axisCheck'
    meta=load_latest(folder/'settings.json') or {}
    if (meta.get('version'),meta.get('engine'),meta.get('seedSpace'),meta.get('phase'),meta.get('n'))!=(
            'role-axis-test-1',engine,SEED_SPACE,2,256):
        return
    keys=sorted(k for k,*_ in seq['rows'])
    if len(keys)!=7 or len(set(keys))!=7 or not all(k in limits for k in keys):
        return
    rows=[]
    samples=0
    for k in keys:
        n=0
        for f in (folder/k).glob('??.work'):
            if not f.stem.isdigit() or int(f.stem) not in limits[k]:
                continue
            g=int(f.stem)
            v=load_latest(f) or {}
            if ((v.get('team'),v.get('gold'))!=(k,g) or
                not all(type(v.get(t)) is int for t in ('at','total','done','samples')) or
                not 0<v['at']<=now or not 1<=v['total']<=11 or not 0<=v['done']<=v['total'] or
                v['samples']!=v['done']*256):
                continue
            if (v.get('mode')=='done' and v['done']==v['total'] and
                (folder/k/f'{g:02d}.json.gz').is_file()):
                seq['recent'].append([v['at'],k,g,22,v['samples']])
                samples+=v['samples']
                n+=1
            elif v.get('mode')=='axes' and now-v['at']<120:
                seq['active'].append([k,g,'axes',v['at'],v['samples'],v['done'],v['total'],0,1])
        rows.append([k,n])
    seq['axes']=dict(points=rows,samples=samples)


def study_events(seq,root,limits,now):
    """Add per-price activity while keeping the old five-column progress schema.

    Archived observations are free. The arena and the final atlas contribute
    new scenes, and a shared model is listed once, not once per recipient.
    """
    if not seq:
        return
    events,active=seq['recent'],seq['active']
    timing=seq.get('timing')
    atlases={row['phase']:row for row in seq.get('atlas',[])}
    keys={k for k,*_ in seq['rows']}
    if len(keys)!=7:
        return
    def accept(t):
        return type(t) is int and 0<t<=now
    if timing:
        a=timing.get('at')
        done,total=timing['done'],timing['epochs']
        if accept(a) and type(done) is type(total) is int and 0<=done<=total and total>0:
            if timing['trained']:
                events.append([a,'oracle',None,18,0])
            elif now-a<180:
                active.append(['oracle',None,'tempoFit',a,timing['rows'],done,total,done,total])
    paths=[]
    if timing and timing['trained']:
        paths.append(('tempoArena','joint-test','tempoTest',19,0))
    for j,key in ((2,'portraitPre'),(3,'portraitFinal')):
        if j in atlases:
            paths.append((key,'atlas','atlas'+str(j),18+j,j))
    for k in sorted(keys):
        if timing:
            for g in limits[k]:
                path=root/'tempoSet'/k/f'{g:02d}.npz'
                if g not in limits[k][::5] and path.is_file():
                    t=int(path.stat().st_mtime)
                    if accept(t):
                        events.append([t,k,g,17,0])
        for key,stage,label,position,j in paths:
            folder=root/key/k
            scope=limits[k] if j else limits[k][::5]
            for f in folder.glob('??.work'):
                if not f.stem.isdigit() or int(f.stem) not in scope:
                    continue
                g=int(f.stem)
                doc=load_latest(f)
                if (not doc or (doc.get('team'),doc.get('gold'))!=(k,g) or not accept(doc.get('at'))
                    or not all(type(doc.get(v)) is int and doc[v]>=0 for v in ('done','total','samples'))
                    or doc['total']<1 or doc['done']>doc['total']):
                    continue
                t,n,total,used=doc['at'],doc['done'],doc['total'],doc['samples']
                if doc.get('mode')=='done' and (folder/f'{g:02d}.json.gz').is_file():
                    if j and (n!=total or not 32<=n<=44 or used!=(0 if j==2 else n*128)):
                        continue
                    if not j and (not used or n!=total or total!=1):
                        continue
                    events.append([t,k,g,position,used])
                elif doc.get('mode')==stage and now-t<120:
                    if j and (not 32<=total<=44 or used!=(0 if j==2 else n*128)):
                        continue
                    if not j and (total!=1 or n!=0 or used!=0):
                        continue
                    active.append([k,g,label,t,used,n,total,0,1])
    # Prioritize optimization over concurrent diagnostics in the banner.
    active.sort(key=lambda row:(row[2] in ('atlas2','atlas3','axes'),-row[3]))
    events.sort(key=lambda row:-row[0])


def sample_window(history, data):
    """Only count new simulated scenes, with the actual snapshot interval."""
    seq = data.get('charge')
    if not seq:
        return []
    total = sum(seq['samples'].values())+sum(seq.get('post',{}).values())
    total += sum(seq.get('sense',{}).values())
    total += seq.get('timing',{}).get('samples',0)+sum(v['samples'] for v in seq.get('atlas',[]))
    total += seq.get('axes',{}).get('samples',0)
    ts = data['ts']
    if history and (history[-1][0]>ts or history[-1][1]>total or ts-history[-1][0]>75):
        history=[]
    if not history or history[-1][0]<ts:
        history=[*history[-30:],[ts,total]]
    return history


def summarize(root, limits, now, catalog=None):
    """Counts use a union of exact (team, gold) pairs, including resumed data."""
    jobs = {}
    for folder, key in read_batches(root, limits):
        jobs.setdefault(key, []).append(folder)
    sources = [root/'legacy34'/'runs', root/'seekTail', root/'moreseek']
    reverse = [p for p in root.glob('*Reverse') if p.is_dir()]
    active, rows = [], []
    models = 0
    for k, gs in limits.items():
        found, measured, extra = set(), set(), set()
        for folder in sources + reverse:
            used = saved(folder/k, gs)
            (found if folder in sources else extra).update(used)
            stage = activity(folder, k, gs, now)
            if stage:
                active.append([*stage, int(folder in reverse)])
        model = False
        for folder in jobs.get(k, ()):
            weights = folder/'weights'/k
            if weights.with_suffix('.json').is_file() and weights.with_suffix('.npz').is_file():
                model = True
            measured.update(saved(folder/'runs'/k, gs))
        models += int(model)
        held = saved(root/'legacy34'/'records'/k, gs[::5])
        rows.append([k, len(found), len(measured), len(held), len(extra), int(model)])
    checks, targets = [], []
    for kind, exclude, eligible in [
        ('marginal', 1, set(limits)),
        ('quest', 0, {t.key for t in AFFECTED}),
        ('technique', 0, set(SUBJECTS)),
    ]:
        folder = root/('checks'+kind)
        choices = {k: gs[exclude:] for k, gs in limits.items() if k in eligible}
        checks.append(sum(len(saved(folder/k, gs)) for k, gs in choices.items()))
        targets.append(sum(map(len, choices.values())))
    roster = [[t.key, t.title, t.names[0], limits[t.key].start, limits[t.key].stop-1,
               int('nicole' in t.names)] for t in TEAMS if t.key in limits]
    topic = load_latest(root/'training.json') or {}
    focus = topic.get('focus')
    if focus not in ('nicole', 'xiao', 'yanfei'):
        focus = None
    names = {t.key: [catalog['characters'][k]['name'] for k in t.names]
             for t in TEAMS if t.key in limits} if catalog else {}
    return dict(v=1, ts=now, charge=charge_progress(root, limits, now), roster=roster, rows=rows, active=active, focus=focus, names=names,
                models=models, checks=checks, targets=targets, holdout=sum(len(gs[::5]) for gs in limits.values()),
                total=sum(map(len, limits.values())))


def four_progress(root, public_dir, engine, now):
    """Only exact 4-gold jobs use this folder. Keep them out of the 225-slot counter."""
    folder = root/'goldFour'
    cfg = load_latest(folder/'settings.json')
    if not cfg or (cfg.get('mode'),cfg.get('depth'),cfg.get('rounds'),cfg.get('pilot'),
                   cfg.get('seedSpace'),cfg.get('engine')) != ('polish',32768,64,False,SEED_SPACE,engine):
        return None
    keys = ['oracle','lily','prism','spell','scroll','bloom','fable']
    rows = []
    for k in keys:
        stats = []
        for group in (folder, root/'fourCover', root/'fourReview'):
            item = load_latest(group/k/'04.work')
            if not item:
                stats.append(None)
                continue
            fields = ('done','total','epoch','rounds','samples','at')
            if ((item.get('team'),item.get('gold')) != (k,4) or
                not all(type(item.get(x)) == int and item[x] >= 0 for x in fields) or
                item['total'] < 1 or item['done'] > item['total'] or
                item['rounds'] < 1 or item['epoch'] > item['rounds'] or item['at'] > now+2):
                return None
            done = item['mode']=='done'
            if done and (item['done']!=item['total'] or not (group/k/'04.json.gz').is_file()):
                return None
            if group==folder and (item['total'],item['rounds'])!=(32768,64):
                return None
            stats.append([*(item[x] for x in fields),int(done)])
        rows.append([k,*stats])
    if not any(row[1] for row in rows):
        return None
    released = []
    for part in ('four','four-review'):
        f = public_dir/f'kirara-120-c1-{part}.js'
        if not f.is_file():
            released.append(0)
            continue
        doc = load_latest(f)[0]
        ok = doc.get('engine')==engine and doc.get('seedSpace')==SEED_SPACE and doc.get('gold')==4
        released.append(doc.get('at',0) if ok else 0)
    return dict(rows=rows,published=released,gold=4)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True, type=Path)
    p.add_argument('--public', required=True, type=Path)
    p.add_argument('--duration', type=int, default=0, choices=range(86401), metavar='SECONDS')
    args = p.parse_args()
    root = args.root.resolve()
    if (load_latest(root/'new120'/'manifest.json') or {}).get('seedSpace') != SEED_SPACE:
        raise ValueError('different benchmark')
    engine=load_latest(root/'new120'/'manifest.json')['engine']
    catalog = read_catalog()
    limits = ladder(catalog)
    end = time.monotonic() + args.duration
    previous = None
    trail = []
    while True:
        data = summarize(root, limits, int(time.time()), catalog)
        four=four_progress(root,args.public,engine,data['ts'])
        if four:
            data['four']=four
        if data.get('charge'):
            matched=latest_match(args.public,engine)
            if matched:
                data['charge']['matched']=matched
            joint=latest_joint(args.public,engine)
            if joint:
                data['charge']['joint']=joint
            timing=clock_progress(root,limits,engine)
            if timing:
                data['charge']['timing']=timing
            atlas=atlas_progress(root,limits,engine)
            if atlas:
                data['charge']['atlas']=atlas
            axis_progress(data['charge'],root,limits,engine,data['ts'])
            study_events(data['charge'],root,limits,data['ts'])
            trail=sample_window(trail,data)
            data['charge']['history']=trail
        comparison = load_latest(args.public/'kirara-120-c1-model-nicole.js')
        if (comparison and comparison[0].get('seedSpace') == SEED_SPACE
                and comparison[0].get('version') == 'rank-check-1'):
            data['networks'] = sorted(comparison[0]['teams'])
        public(args.public/'kirara-120-c1-work.js', data)
        counts = [sum(r[j] for r in data['rows']) for j in range(1, 6)] + data['checks']
        if data.get('charge'):
            counts.extend(sum(r[j] for r in data['charge']['rows']) for j in range(1,6))
            aux=data['charge']['auxiliary']
            if aux:
                counts.extend(sum(r[j] for r in aux) for j in range(1,len(aux[0])))
        if previous != counts:
            print(data['ts'], *counts, flush=True)
            previous = counts
        if time.monotonic() >= end or (root/'telemetry.stop').exists():
            break
        time.sleep(min(16, max(0, end-time.monotonic())))


if __name__ == '__main__':
    main()
