"""Make a small phone download from the checked report and paired studies."""
import argparse
import csv
import io
import json
from pathlib import Path
import zipfile

from ..model import require
from .engine import SEED_SPACE
from .export import digest, zip_write
from .roster import TEAMS
from .run import atomic
from .verify_bundle import check_files, signature, validate_zip

MAIN = ('points.csv', 'teams.csv', 'members.csv', 'budgets.csv', 'history.csv',
        'alternatives.csv', 'actions.csv', 'input_pairs.csv', 'reactions.csv', 'metrics.json', 'README.md')
STUDIES = ('01', '02', '03', '13')


def inspect_table(data):
    reader = csv.reader(io.StringIO(data.decode('utf-8-sig')))
    fields = next(reader)
    require(fields and len(fields)==len(set(fields)), 'column names')
    rows = 0
    for row in reader:
        require(len(row) == len(fields), 'table width')
        rows += 1
    return rows


def build(report, dest, studies=(), sides=None):
    teams, stats = validate_zip(report)
    phase = stats['phase']
    require(set(teams)=={t.key for t in TEAMS} and stats['teams']==len(TEAMS), 'complete release required')
    with zipfile.ZipFile(report) as src:
        files = {k:src.read(k) for k in MAIN}
    notes = []
    for study in studies:
        with zipfile.ZipFile(study) as src:
            meta = json.loads(src.read('study.json'))
            pair = str(meta['a'])+str(meta['b'])
            name = f'cross-{pair}.csv'
            require(meta['origin']==stats['engine'] and meta['seedSpace']==SEED_SPACE
                    and pair in STUDIES and meta['b']<=phase and set(meta['teams'])==set(teams)
                    and meta['counts']['points']==stats['points'] and name not in files, 'study mismatch')
            files[name] = src.read('cross.csv')
            notes.append(f'- [{name}]({name}) 对比第 {meta["a"]+1} 轮和第 {meta["b"]+1} 轮的配装、动作与交互收益。')
    if sides:
        require(phase==3 and set(sides)=={'budget','quest','technique'}, 'all three final studies required')
        for name,archive in sides.items():
            with zipfile.ZipFile(archive) as src:
                if name=='technique':
                    from .technique import SUBJECTS, asset
                    for k in SUBJECTS:
                        doc, = json.loads(src.read(asset(k)))
                        require(doc['phase']==3 and doc['team']==k and doc['seedSpace']==SEED_SPACE and
                                [p['gold'] for p in doc['points']]==teams[k], 'technique study')
                        for p in doc['points']:
                            require(p['phase']==3 and p['team']==k and p['n']==128, 'technique source')
                    files['technique.md'] = src.read('README.md').decode().split('烟绯固定',1)[-1].encode()
                    files['technique.md'] = ('# 手法对照说明\n\n每格用 128 个相同种子复测。\n\n烟绯固定'
                                             +files['technique.md'].decode()).encode()
                else:
                    meta, = json.loads(src.read(f'kirara-120-c1-{name}.js'))
                    require(meta['phase']==phase and meta['origin']==stats['engine']
                            and meta['seedSpace']==SEED_SPACE, 'side study mismatch')
                files[name+'.csv'] = src.read(name+'.csv')
        notes.extend(['- [相邻金档](budget.csv) 包括同组种子下的一金差值和 8、12、16 金新上限的单独影响。',
                      '- [启玄开关](quest.csv) 比较同一方案开关启玄的差值，关闭后未重新优化。',
                      '- [胡桃和烟绯手法](technique.csv) 逐档列出四种条件的配对收益，见[计算说明](technique.md)。'])
    notes.append(f'- 对应完整离线包的 SHA-256 为 `{stats["sha256"]}`。')
    files['README.md'] += ('\n## 配套实验与来源\n\n'+'\n'.join(notes)+'\n').encode()
    rows = {name:inspect_table(data) for name,data in files.items() if name.endswith('.csv')}
    require(rows['points.csv']==stats['points'] and rows['teams.csv']==stats['teams'] and rows['members.csv']==4*stats['points']
            and rows['history.csv']==(phase+1)*stats['points'], 'incomplete tables')
    sums = ''.join(f'{digest(data)}  {k}\n' for k,data in sorted(files.items()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as bundle:
        for k,data in sorted(files.items()):
            zip_write(bundle,k,data)
        zip_write(bundle,'SHA256SUMS',sums.encode())
    with zipfile.ZipFile(io.BytesIO(out.getvalue())) as zipped:
        require(check_files(zipped)==len(files), 'table checksums')
    if dest.exists():
        require(dest.read_bytes()==out.getvalue(), 'refusing to replace a different release')
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        atomic(dest,out.getvalue())
    return dict(phase=phase, sha256=signature(dest), size=dest.stat().st_size, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--dest',type=Path,required=True)
    parser.add_argument('--study',type=Path,action='append')
    for k in ('budget','quest','technique'):
        parser.add_argument('--'+k,type=Path)
    args = parser.parse_args()
    sides = {k:getattr(args,k) for k in ('budget','quest','technique') if getattr(args,k)}
    print(json.dumps(build(args.report,args.dest,args.study or [],sides)))


if __name__=='__main__':
    main()
