"""Factorial input tests on locked Yanfei and Hu Tao teams, kept out of selection."""
import argparse
import csv
import gzip
import hashlib
import io
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import fmean, stdev
import zipfile

from .builds import Pool, boundary_rolls
from .catalog import read_catalog
from .controls import alternatives, metrics
from .engine import Bench, SEED_SPACE
from .roster import BY_KEY, TEAMS
from .study_scope import tick, selected
from .rules import DURATION, Plan, cost, levels, render, validate
from .run import atomic, encode, script_id

COUNT = 128
SUBJECTS = tuple(t.key for t in TEAMS if t.names[0] in ('hutao', 'yanfei'))
NAMES = {
    'hutao': ('4AZ ×3', '(2A闪2AZ) ×3', '2A闪 + 2AZ ×3', '2AZ ×3', 'AZ ×3', '(3A闪AZ) ×3'),
    'yanfei': ('AZ ×6', '2AZ ×5'),
}


def hutao_pair(plan, team, catalog, gold):
    """Change only Cons 0 -> 1 within a pair. Both sides use the cheaper limits.

    If the original build crossed a threshold, remove only the required rolls
    and levels from *both* arms. Keep any original 100s in roster order.
    """
    validate(plan, team, catalog, gold)
    if team.names[0] != 'hutao':
        raise ValueError('Hu Tao must drive the test')
    price = gold-max(0,plan.members[0].cons-1)
    free = levels(price)
    low = plan.change(0, cons=0)
    changes = []
    for i, b in enumerate(low.members):
        lvl = b.level
        if lvl == 100:
            if free:
                free -= 1
            else:
                lvl = 90
        rolls = b.rolls if price >= 12 else boundary_rolls(b.mains, b.rolls, False)
        if rolls is None:
            raise ValueError('failed to adapt a build to the lower budget')
        if rolls != b.rolls or lvl != b.level:
            removed = {k:v-dict(rolls)[k] for k,v in b.rolls if v != dict(rolls)[k]}
            changes.append(dict(slot=i, level=lvl, removed=removed))
            low = low.change(i, level=lvl, rolls=rolls)
    high = low.change(0, cons=1)
    validate(low, team, catalog, price)
    validate(high, team, catalog, price)
    return (low, high), changes


def differences(values):
    return [round(fmean(values), 3), round(1.96*stdev(values)/math.sqrt(len(values)), 3)]


def effects(matrix):
    """Rows = C0/C1 or single/double skill request. Columns = input motifs."""
    if (len(matrix) != 2 or len(matrix[0]) != len(matrix[1]) or len(matrix[0]) < 2
            or any(len(v) != COUNT or not all(math.isfinite(x) and x > 0 for x in v)
                   for arm in matrix for v in arm)):
        raise ValueError('expected complete, paired 120 s samples')
    first, second = matrix
    by_column = [differences([y-x for x,y in zip(a,b)]) for a,b in zip(first,second)]
    pairs = []
    for left, right in combinations(range(len(first)), 2):
        x, y = [[v-u for u,v in zip(row[left],row[right])] for row in matrix]
        # Take the difference within each seed, before averaging. The samples
        # share a seed across all four cells, so independent errors are wrong.
        both = differences([b-a for a,b in zip(x,y)])
        pairs.append([left, right, *differences(x), *differences(y), *both])
    return by_column, pairs


def table(team, rec, catalog):
    """Generate the scripts, including C0 stamina guards, from the paired builds."""
    d = rec['detail']
    g = d['gold']
    plan = Plan.decode(rec['plan'])
    validate(plan, team, catalog, g)
    driver = team.names[0]
    if (d['team'] != team.key or d['duration'] != DURATION or d['actions']['n'] != COUNT
            or d['script'] != render(plan, team, DURATION, d['n'])):
        raise ValueError('unexpected input experiment')
    if driver == 'hutao':
        both, changes = hutao_pair(plan, team, catalog, g)
    elif driver == 'yanfei':
        both, changes = (plan,plan), []
    else:
        raise ValueError('unsupported experiment')
    grids = []
    for i, p in enumerate(both):
        trials = dict(alternatives(team, p))
        row = []
        for label in NAMES[driver]:
            tag = label + (' + EAZ' if i and driver == 'yanfei' else '')
            test = trials[tag]
            validate(test, team, catalog, cost(p, team.names, catalog))
            row.append(render(test, team, DURATION, COUNT))
        grids.append(row)
    identity = dict(team=team.key, gold=g, phase=d['phase'], seed=d['scenes'][0]['seed'],
                    at=d['at'], origin=script_id(d), mean=d['mean'], n=COUNT,
                    cons=plan.members[0].cons, price=[cost(p,team.names,catalog) for p in both],
                    changes=changes, inputs=hashlib.sha256(encode(grids)).hexdigest())
    return identity, grids


def existing(team, rec, i, j, script, adapted=False):
    """Identify a control already measured by the input experiment, by script."""
    driver = team.names[0]
    tag = NAMES[driver][j] + (' + EAZ' if i and driver == 'yanfei' else '')
    d = rec['detail']
    cases = d['actions']['cases']
    idx = next(k for k,x in enumerate(cases) if x['name']==tag)
    case = cases[idx]
    body = d['script'].split('active ',1)[0].split('\n',1)[1] + case['body']
    if script.split('\n',1)[1] != body:
        if driver == 'yanfei' or (d['members'][0]['cons']==i and not adapted):
            raise ValueError('script changed from the recorded control')
        return None
    values = rec['inputValues'][idx]
    if len(values) != COUNT or abs(fmean(values)-case['mean']) > .00051:
        raise ValueError('case values disagree with measured mean')
    return dict(values=values, stats=case['stats'])


def run_grid(team, rec, identity, scripts, bench):
    rows = []
    for i, group in enumerate(scripts):
        row = []
        for j, script in enumerate(group):
            measured = existing(team, rec, i, j, script, bool(identity['changes']))
            if measured is None:
                raw = bench.run(script, COUNT, identity['seed'], team.goal, True)
                if raw['trace']['particleCount'] != 19*COUNT:
                    raise ValueError('unexpected enemy particles')
                measured = dict(values=raw['values'], stats=metrics(raw))
            row.append(measured)
        rows.append(row)
    return dict(identity=identity, rows=rows)


def analyze(team, rec, identity, scripts, record, bench=None, replay=0):
    rows = record['rows']
    driver = team.names[0]
    if record['identity'] != identity or len(rows)!=2 or any(len(row)!=len(NAMES[driver]) for row in rows):
        raise ValueError('different source checkpoint or incomplete inputs')
    by_column, pairs = effects([[cell['values'] for cell in arm] for arm in rows])
    display = []
    new = 0
    for i, group in enumerate(scripts):
        cases = []
        for j, script in enumerate(group):
            current = rows[i][j]
            data = existing(team, rec, i, j, script, bool(identity['changes']))
            if data is not None:
                if data != current:
                    raise ValueError('cached control disagrees with original')
            else:
                new += COUNT
            v = current['values']
            s = current['stats']
            if not 0<=s['success']<=s['eligible']<=s['hits']:
                raise ValueError('invalid attack counts')
            if driver == 'hutao':
                if s['enabled']!=bool(i) or any(not 0<=a<=b for a,b in zip(s['shadows'],s['first'])):
                    raise ValueError('unexpected Hu Tao shadow count')
                count = [sum(s['shadows']),sum(s['first']),s['fullVapes'],s['follow']]
            else:
                if not 0<=s['vaped']<=s['follow']<=s['doubleHit']<=s['q']:
                    raise ValueError('invalid Yanfei skill counts')
                count = [s['doubleHit'],s['q'],s['vaped'],s['follow']]
            if replay:
                raw = bench.run(script,replay,identity['seed'],team.goal,True)
                if not all(abs(x-y)<1e-5 for x,y in zip(raw['values'], v[:replay])):
                    raise ValueError('failed paired input replay')
            cases.append([round(fmean(v),3),*count,s['success'],s['eligible'],s['personal']])
        display.append(cases)
    return dict(**identity, simulated=new, cells=display, arms=by_column, pairs=pairs)


def point_path(root,k,g):
    return root/k/f'{g:02d}-3.json.gz'


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def keys(team,catalog):
    pool = Pool(team,catalog)
    return range(pool.low,pool.high+1)


def rec_path(args,k,g):
    return args.out/k/f'{g:02d}.json.gz'


def lane(args, key):
    team, catalog = BY_KEY[key],read_catalog()
    bench = Bench(args.binary)
    count = new = checked = 0
    try:
        (args.out/key).mkdir(exist_ok=True,parents=True)
        for g in reversed(keys(team,catalog)):
            src = point_path(args.root,key,g)
            if args.available_only and not src.is_file():
                continue
            rec = load(src)
            iden, scripts = table(team,rec,catalog)
            path = rec_path(args,key,g)
            if path.exists():
                raw = load(path)
            else:
                tick(args.out,team,g,'technique')
                raw = run_grid(team,rec,iden,scripts,bench)
            p = analyze(team,rec,iden,scripts,raw,bench,args.replay)
            if not path.exists():
                atomic(path,gzip.compress(encode(raw),mtime=0))
                tick(args.out,team,g,'technique',p['simulated'])
                new += p['simulated']
            count += 1
            checked += len(scripts[0])*2*args.replay
        print(key, count, 'points', new, 'new samples', checked, 'replayed',flush=True)
    finally:
        bench.close()


def asset(key):
    return f'kirara-120-c1-tech-{key}.js'


def public_doc(team,points):
    return encode([dict(schema=1,seedSpace=SEED_SPACE,team=team.key,phase=3,labels=NAMES[team.names[0]],points=points)])


def csv_rows(team,p):
    hu = team.names[0]=='hutao'
    for i,j,*diffs in p['pairs']:
        columns = NAMES[team.names[0]]
        yield [team.title,p['gold'],p['cons'],*p['price'],'是' if p['changes'] else '否',p['n'],p['seed'],
               '0命' if hu else '不追加 EAZ','1命' if hu else '尝试追加 EAZ',columns[i],columns[j],
               *[row[k][0] for row in p['cells'] for k in (i,j)],*diffs,*p['arms'][i],*p['arms'][j]]


def write_book(args):
    catalog = read_catalog()
    stream = io.StringIO()
    rows = csv.writer(stream)
    rows.writerow(['队伍','来源档','来源命座','条件甲金数','条件乙金数','两侧共同降低上限','每格样本','起始种子',
                   '条件甲','条件乙','手法 A','手法 B','甲 A','甲 B','乙 A','乙 B',
                   '甲 B−A','甲半宽','乙 B−A','乙半宽','两种收益之差','差值半宽','A 乙−甲','A 半宽','B 乙−甲','B 半宽'])
    count = samples = adapted = skipped = 0
    with zipfile.ZipFile(args.bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as dest:
        for k in getattr(args,'selected',SUBJECTS):
            team = BY_KEY[k]
            points = []
            for g in keys(team,catalog):
                rec = load(point_path(args.root,k,g))
                identity,grid = table(team,rec,catalog)
                packed = rec_path(args,k,g).read_bytes()
                p = analyze(team,rec,identity,grid,json.loads(gzip.decompress(packed)))
                points.append(p)
                dest.writestr(f'raw/{k}/{g:02d}.json.gz',packed)
                for i,row in enumerate(grid):
                    for j,script in enumerate(row):
                        dest.writestr(f'scripts/{k}/{g:02d}-{i}-{j}.gcsim',script)
                count += 1
                samples += p['simulated']
                skipped += len(grid[0])*2*COUNT-p['simulated']
                adapted += bool(p['changes'])
                rows.writerows(csv_rows(team,p))
            dest.writestr(asset(k),public_doc(team,points))
        dest.writestr('technique.csv',stream.getvalue().encode('utf-8-sig'))
        dest.writestr('README.md',DESCRIPTION)
    print(json.dumps(dict(points=count,adjusted=adapted,simulated=samples,reused=skipped,
                          sha256=hashlib.sha256(args.bundle.read_bytes()).hexdigest())))


DESCRIPTION = """# 启玄手法对照

每档固定来源队伍和辅助动作，每格跑相同的 128 个种子。结果只作手法研究，不改变已锁定的榜单。条件甲为 0，乙为 1。脚本文件名依次是来源金数、条件和手法序号。逐场值与起始种子见 raw，列号从 0 开始。

烟绯固定同一配置，甲在 Q 内打第一轮 EAZ，乙在冷却和 Q 剩余时间允许时尝试再打一次 EAZ。手法列依次为 AZ ×6、2AZ ×5。两种输入共用 QZ 起手、第一次 EAZ 和无 Q 的回退动作。追加 EAZ 的判断可能穿插 AZ，是否命中看实际轨迹。

胡桃的甲、乙分别为 0 命和 1 命。先扣掉来源方案中胡桃的付费命座，两边使用相同金数，乙额外开启免费的一命。若扣除后越过 8、12、16 金，两侧都遵守更低一档的限制。依队伍顺序保留允许的 100 级名额，超出上限的副词条按既定顺序回退。其他队友、武器、套装、主属性完全相同。手法列依次为 4AZ ×3、(2A闪2AZ) ×3、2A闪 + 2AZ ×3、2AZ ×3、AZ ×3、(3A闪AZ) ×3。后续尝试普重，带闲云时尝试普重下落。体力与冲刺冷却会触发保护分支。

表中“两种收益之差”是 (乙 B − 乙 A) − (甲 B − 甲 A)，先对每个种子算差，再求均值与约 95% 半宽。正值说明从 A 换到 B 的收益在乙条件下更大。各行按来源金数记录，实际花费另列。多行可能花费相同。结果仅针对各自锁定的辅助顺序、投入与装备。
"""


def install(args):
    if hashlib.sha256(args.bundle.read_bytes()).hexdigest()!=args.sha256:
        raise ValueError('archive checksum')
    catalog = read_catalog()
    files = {}
    count = 0
    with zipfile.ZipFile(args.bundle) as src:
        if len(set(src.namelist()))!=len(src.namelist()):
            raise ValueError('duplicate in archive')
        subjects=getattr(args,'selected',SUBJECTS)
        if {n for n in src.namelist() if n.endswith('.js')}!={asset(k) for k in subjects}:
            raise ValueError('incorrect study cohort')
        for k in subjects:
            team = BY_KEY[k]
            points = []
            for g in keys(team,catalog):
                rec = load(point_path(args.root,k,g))
                identity,grid = table(team,rec,catalog)
                packed = src.read(f'raw/{k}/{g:02d}.json.gz')
                for i,row in enumerate(grid):
                    for j,script in enumerate(row):
                        if src.read(f'scripts/{k}/{g:02d}-{i}-{j}.gcsim') != script.encode():
                            raise ValueError('mismatched control')
                points.append(analyze(team,rec,identity,grid,json.loads(gzip.decompress(packed))))
                count += 1
            name = asset(k)
            value = public_doc(team,points)
            if src.read(name)!=value:
                raise ValueError('different summary from the same seeds')
            path = args.public/name
            if path.exists() and path.read_bytes()!=value:
                raise ValueError('existing conflicting summary')
            files[path] = value
    for path,value in files.items():
        atomic(path,value)
    print('checked and published',len(files),'teams',count,'points')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--binary',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--teams')
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    p.add_argument('--bundle',type=Path)
    p.add_argument('--workers',type=int,default=2,choices=range(1,9))
    p.add_argument('--available-only',action='store_true')
    p.add_argument('--replay',type=int,default=0,choices=range(COUNT+1))
    args=p.parse_args()
    args.selected=[t.key for t in selected(args.teams,[BY_KEY[k] for k in SUBJECTS])]
    if args.public:
        if not (args.sha256 and args.bundle and args.public.is_dir()):
            p.error('publication requires a destination, checksum and completed archive')
        install(args)
        return
    if not args.binary or not args.out or args.available_only and args.bundle:
        p.error('use --binary --out and omit --bundle on an incomplete input')
    with ProcessPoolExecutor(max_workers=args.workers) as workers:
        futures = [workers.submit(lane,args,k) for k in args.selected]
        for job in futures:
            job.result()
    if args.bundle:
        write_book(args)


if __name__=='__main__':
    main()
