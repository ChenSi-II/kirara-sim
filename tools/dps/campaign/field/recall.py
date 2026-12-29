"""Audit nomination recall once all entrants and their scripts are fixed.

The screen can use different policies in different buckets. A one-draw rank
is a diagnostic only, never a measure of the final lineup's damage ceiling.
"""
from array import array
from bisect import bisect_right
from collections import Counter
from math import comb

from ..model import require
from .edition import DRIVERS
from .pool import read


class Recall:
    """Collect four-gold observations as totals audits the original surveys."""
    def __init__(self,lib,teams,lists=()):
        sources={}
        for tag,path in lists:
            require(tag not in sources,'repeated nomination list')
            sources[tag]=set()
            for f in path:
                sources[tag].update(read(f)['teams'])
        self.entries={}
        self.lookup={}
        self.size=comb(len(lib.keys)-1,3)
        self.scores={k:array('d') for k in DRIVERS}
        for key,t in teams.items():
            names=tuple(t['names'])
            require(key==lib.party(names).team.key,'wrong recall team')
            self.lookup[names]=key
            self.entries[key]=dict(lists=[label for label,ids in sources.items() if key in ids])

    def add(self,driver,trio,row,root):
        score,own,field,status,cost=row
        require(cost==4,'only four-gold probes can be compared')
        if status==2:
            self.scores[driver].append(score)
        key=self.lookup.get((driver,*trio))
        if key:
            record=self.entries[key]
            require('score' not in record,'repeated screen observation')
            record.update(score=score,own=own,field=field,passed=status==2,source=root)

    def finish(self,coverage):
        result={}
        require(coverage['exhaustive'],'expected an exhaustive initial screen')
        for k in DRIVERS:
            values=sorted(self.scores.pop(k))
            driver=coverage['byDriver'][k]
            require(len(values)==driver.get('firstFour',0) and driver['four']==self.size,
                    'candidate counts disagree')
            for names,key in self.lookup.items():
                if names[0]!=k:
                    continue
                rec=self.entries[key]
                require('score' in rec,'unobserved comparison team')
                rank=len(values)-bisect_right(values,rec['score'])+1 if rec['passed'] else None
                result[key]=dict(rec,rank=rank,qualified=len(values))
        return result


def export(index,load,out):
    from .edition import NAMES
    from .report import ROLE,url,write_csv
    leads={}
    table=[]
    catalog=index['catalog']
    for t in index['teams']:
        key=t['id']
        r=t['screen']
        latest=load(key+'-4')
        k=t['names'][0]
        names=' / '.join(NAMES.get(a,catalog['characters'][a]['name']) for a in t['names'])
        top=latest['mean']
        if k not in leads or top>leads[k][0]:
            leads[k]=(top,r,names,key)
        table.append([NAMES[k],key,names,'重点档' if t.get('milestones') else '逐金',
                      '是' if t.get('rite') else '否',' / '.join(r['lists']),r['source'],
                      r['score'],r['own'],r['field'],'是' if r['passed'] else '否',r['rank'] or '',
                      r['qualified'],top,latest['half'],latest['n'],url(key,4)])
    write_csv(out/'screen.csv',['主C','队伍ID','阵容','档位','可小合仪','入围来源','初筛批次','初筛队伍DPS',
              '初筛个人DPS','初筛站场秒','单场达标','单场队伍名次','单场达标队数',
              '4金主案队伍DPS','主案95%半宽','独立复测','链接'],table)
    counts=Counter()
    for _,r,_,_ in leads.values():
        for limit in (1,10,100,1000):
            if r['rank'] and r['rank']<=limit:
                counts[limit]+=1
        counts['short']+=int('全池提名' in r['lists'])
        counts['archived']+=int('历史或定向保留' in r['lists'])
    lines=['# 4 金单场初筛容易漏掉哪些队','',
           '[所有入围阵容的初筛记录](screen.csv) · [各队正式复测](teams.csv)','',
           f'本轮 {len(leads)} 位{ROLE}各自的 4 金最高主案中，'
           f'只按第一次达标样本的队伍 DPS 排序，前 1、10、100、1,000 名依次能留下 '
           f'{counts[1]}、{counts[10]}、{counts[100]}、{counts[1000]} 支对应阵容。'
           f'按起步价、个人输出和队友多样性等多项指标分开提名，可以留下 {counts["short"]} 支。'
           f'各名单允许重叠，{counts["archived"]} 支在历史或定向保留名单内。','',
           '| '+ROLE+' | 实投 4 金最高主案 | 初筛名次 | 单场达标队数 | 全池提名 | 单场 DPS | 重搜后主案 DPS |',
           '| --- | --- | ---: | ---: | --- | ---: | ---: |']
    for k in DRIVERS:
        score,r,names,key=leads[k]
        rank=f'{r["rank"]:,}' if r['rank'] else '未达标' if r['score'] else '输入失败'
        passed='是' if '全池提名' in r['lists'] else '否'
        raw=f'{r["score"]:,.0f}' if r['score'] else '—'
        lines.append(f'| {NAMES[k]} | [{names}]({url(key,4)}) | {rank} | {r["qualified"]:,} | '
                     f'{passed} | {raw} | {score:,.0f} |')
    lines+=['','每位站场者有 310,124 种阵容，名次只在各自通过条件的单场结果中计算。'
            '相同分数并列。全池提名只统计 4 金首轮分组名单，另有 0 金提名、定向复选、保留队和换队友复选。'
            '一支队伍可能由多个来源发现。','',
            '一套预设不会适合所有阵容。璃月小合仪队和其他队还使用了不同的初始动作。'
            '单场波动、能量、站场资格或投入分配都会改变初筛名次。重搜后可能同时换命座、武器、圣遗物和循环。'
            '本表只观察入围者在首轮的位置，无法推断被淘汰队伍的优化上限或搜索器的全局召回率。','']
    (out/'screen.md').write_text('\n'.join(lines),encoding='utf8')
    print('initial ranks',dict(counts),flush=True)
