import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
r = json.loads((ROOT / 'result.json').read_text())
s = r['statistics']
assert s['iterations'] == 1
assert r['config_file'].strip() == (ROOT / 'config.gcsim').read_text().strip()
logs = r['debug_log']
meta = next(e for e in logs if e['event'] == 'meta')
seed = str(int(meta['seed']) % (1 << 64))
assert seed == s['dev_debug']['seeded_dps'][0]['seed']
damage = [e for e in logs if e['event'] == 'damage']
actions = [e for e in logs if e['event'] == 'action']
assert abs(sum(e['damage'] for e in damage) - s['total_damage']['mean']) < 1e-6
waits = [e for e in actions if e['msg'] == 'executed wait']
assert len(waits) == 4 and all(e['f'] == 1 for e in waits)
assert not any('CYCLE_' in e.get('msg', '') for e in logs)
names = {'columbina': '哥伦比娅', 'linnea': '莉奈娅', 'illuga': '叶洛亚', 'zibai': '兹白'}
start = 1  # simulation.initialize advances to frame 1 before evaluating script
cycles = []
for index, wait in enumerate(waits, 1):
    end = wait['frame'] + wait['f']
    events = [e for e in actions if start <= e['frame'] < end]
    def casts(char, action):
        return [e for e in events if e.get('char') == char and e.get('action') == action]
    col_e = casts('columbina', 'skill')[0]
    lin_e = casts('linnea', 'skill')[0]
    ill_e = casts('illuga', 'skill')[0]
    ill_q = casts('illuga', 'burst')[0]
    zib_e = casts('zibai', 'skill')
    assert len(zib_e) == 5 and len(casts('zibai', 'attack')) == 16
    # Consecutive cycles are [start,end), so no damage is double counted.
    hits = [e for e in damage if start <= e['frame'] < end]
    cycle = dict(cycle=index, start_frame=start, end_frame=end,
        duration_seconds=(end-start)/60, preparation_seconds=(zib_e[0]['frame']-start)/60,
        zibai_segment_seconds=(end-zib_e[0]['frame'])/60,
        columbina_burst=bool(casts('columbina','burst')),
        illuga_e_to_q_seconds=(ill_q['frame']-ill_e['frame'])/60,
        damage=sum(e['damage'] for e in hits),
        action_frames={'columbina_e':col_e['frame'],
            'columbina_q':[e['frame'] for e in casts('columbina','burst')],
            'linnea_e':lin_e['frame'],'illuga_e':ill_e['frame'],'illuga_q':ill_q['frame'],
            'zibai_e':[e['frame'] for e in zib_e]},
        stride_damage=[{k:e[k] for k in ['frame','source_frame','abil','damage','crit']} for e in hits
            if e['char']=='zibai' and e['abil'].startswith("Spirit Steed's Stride")])
    cycles.append(cycle)
    start = end
assert abs(sum(c['damage'] for c in cycles)-s['total_damage']['mean']) < 1e-6
end_frame = round(s['duration']['mean']*60)
assert end_frame == cycles[-1]['end_frame'] + 1
out = dict(job_id='aeb5930893d1',seed=seed,engine=r['sim_version'],build_date=r['build_date'],
    iterations=1,total_seconds=s['duration']['mean'],dps=s['dps']['mean'],
    boundary_method='Inferred from four executed wait(1) events and engine script evaluation; user print events filtered by server.',
    overhead_frames=2,cycles=cycles)
(ROOT/'timing.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
lines=['# 兹白队四轮：单次日志用时分析','',
    f"任务 aeb5930893d1；单次样本 seed `{seed}`；引擎 `{r['sim_version']}`。",
    f"总时长 **{s['duration']['mean']:.2f} 秒**，单次 DPS **{s['dps']['mean']:.2f}**。",'',
    '日志位于 result.debug_log，含 136 个动作事件、382 个伤害事件及 1 个元信息事件。逐击伤害总和等于统计总伤害；日志 seed 与唯一评分 seed 的 uint64 表示一致。',
    '服务端仅保留 action/damage，print 的 user 事件被过滤。以下脚本轮次边界由每轮唯一的 executed wait(1) 和引擎执行语义还原，非直接读取 print 标记。', '',
    '| 轮次 | 起止帧 | 起止秒 | 本轮耗时 | 辅助准备及切人 | 兹白段至轮末 | 哥伦比娅 Q | 叶洛亚 E→Q |',
    '|---|---|---|---:|---:|---:|---|---:|']
for c in cycles:
    lines.append(f"| {c['cycle']} | {c['start_frame']}–{c['end_frame']} | {c['start_frame']/60:.3f}–{c['end_frame']/60:.3f} | {c['duration_seconds']:.3f}s | {c['preparation_seconds']:.3f}s | {c['zibai_segment_seconds']:.3f}s | {'施放' if c['columbina_burst'] else '跳过'} | {c['illuga_e_to_q_seconds']:.3f}s |")
lines += ['', '起止区间为 [start,end)。四轮合计 5173 帧，另有开场 1 帧、程序结束 1 帧，共 5175 帧（86.25 秒）。后续轮的开头包含上一动作剩余后摇与切回哥伦比娅的时间。', '',
    '## 时长差异', '',
    '- 四轮兹白段均为 933 帧（15.55 秒），从启动 E 到末尾 wait(1) 完成；不包含切入前耗时或切出后的下一轮开头。',
    '- 第 3 轮叶洛亚 E 在 2723 帧，Q 在 2813 帧，相隔 90 帧。其他轮相隔 48 帧；多出 42 帧（0.70 秒），与能量等待汇总完全一致。',
    '- 哥伦比娅第 1、4 轮释放 Q，第 2、3 轮跳过。第 4 轮相对第 2 轮长 90 帧（1.50 秒），是实际流程的净耗时差，不能直接当作 Q 的完整动画长度。',
    '- 第 1 轮比第 4 轮少 25 帧（0.4167 秒），对应首轮无需从兹白末段衔接并切回哥伦比娅。', '',
    '## 第一轮灵驹飞踏示例', '',
    '| 次序 | E 执行帧 | 第一段伤害帧 | 第二段伤害帧 | 第一段伤害 | 第二段伤害 |',
    '|---|---:|---:|---:|---:|---:|']
h=cycles[0]['stride_damage']
for i in range(0,len(h),2):
    a,b=h[i:i+2]
    lines.append(f"| {i//2+1} | {a['source_frame']} | {a['frame']} | {b['frame']} | {a['damage']:.2f} | {b['damage']:.2f} |")
lines += ['', '本报告只描述这一次随机样本，不能当作所有模拟的逐轮平均值。后台持续伤害按实际发生时间划分到对应轮次。']
(ROOT/'timing.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines))
