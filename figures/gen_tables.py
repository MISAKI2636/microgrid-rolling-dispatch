"""gen_tables — 生成 figures/TABLE_*.tex（booktabs 三线表）。

每个单元格都由 figures/*.json 或 figures/*.npz 的字段算出，不写死数字；
脚本同时打印 [cell] 溯源行，供 TABLE_DATA_CHECK 逐格核对。
列数一律 ≤8、数据行一律 ≤20，避开 _utils/table_slim.py 的省略阈值。
"""
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

TRACE = []


def J(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return json.load(f)


def Z(name):
    return np.load(os.path.join(HERE, name), allow_pickle=True)


def _minus(s):
    """负号必须落成数学减号：ASCII '-' 在正文字体里是连字符，比减号短一半。"""
    return s.replace('-', '$-$').replace('+', '$+$')


def num(x, d=2, unit_wan=False):
    """定点数字；unit_wan 时按 1 万 = 1e4 折算。千分位用 \\, 避免破坏列宽。"""
    if x is None:
        return '—'
    v = x / 1e4 if unit_wan else x
    return _minus(f'{v:,.{d}f}'.replace(',', r'\,'))


def pct(x, d=2, signed=False):
    if x is None:
        return '—'
    s = f'{x * 100:+.{d}f}' if signed else f'{x * 100:.{d}f}'
    return _minus(s) + r'\%'


def tex(s):
    """转义 JSON 里带过来的裸 %：LaTeX 会把它当注释符，吃掉整行剩余内容。
    只转未转义的 %，字段里已有的 $\\sqrt{0.9}$ 之类数学片段保持原样。"""
    return re.sub(r'(?<!\\)%', r'\\%', s)


def sci(x, d=1):
    """科学计数法落成 $a\\times10^{b}$，避免正文里出现裸 e-13。"""
    if x == 0:
        return '0'
    s = f'{x:.{d}e}'
    m, e = s.split('e')
    return r'$%s\times 10^{%d}$' % (m, int(e))


def write_table(path, caption, label, colspec, header, rows, note=None,
                midrules=()):
    """booktabs 三线表；midrules 给出需要在其前插入 \\midrule 的数据行下标。"""
    # ⛔ [H] 而非 [htbp]：题面表格须紧跟论述，[htbp] 会把表冲到章末。
    #    [H] 需要 \usepackage{float}，latex_includes.tex 的表头已注明。
    out = [r'\begin{table}[H]', r'  \centering',
           r'  \caption{%s}' % caption, r'  \label{%s}' % label,
           r'  \begin{tabular}{%s}' % colspec, r'    \toprule',
           '    ' + ' & '.join(header) + r' \\', r'    \midrule']
    for i, r in enumerate(rows):
        if i in midrules:
            out.append(r'    \midrule')
        out.append('    ' + ' & '.join(r) + r' \\')
    out.append(r'    \bottomrule')
    out.append(r'  \end{tabular}')
    if note:
        # ⛔ 表注用 \parbox 而非 tablenotes：仓库里没有任何地方 \usepackage
        #    {threeparttable}，tablenotes 环境会直接编译失败。
        out.append(r'  \vspace{2pt}')
        out.append(r'  \parbox{0.92\linewidth}{\footnotesize 注：%s}' % note)
    out.append(r'\end{table}')
    with open(os.path.join(HERE, path), 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')
    ncol = len(header)
    assert ncol <= 8, (path, ncol)
    assert len(rows) <= 20, (path, len(rows))
    print(f'[table] {path:34s} {ncol} 列 × {len(rows)} 行')


def trace(table, cell, source, value):
    TRACE.append((table, cell, source, value))


P1, P2, P3, P4 = (J('problem_1_results.json'), J('problem_2_results.json'),
                  J('problem_3_results.json'), J('problem_4_results.json'))
S, DC, DCC = (J('sensitivity_results.json'), J('data_check_results.json'),
              J('derived_caliber_costs.json'))
CA = J('constraint_audit_summary.json')

# ── TABLE_main_results：四问主结果对照 ────────────────────────────────────
rows = []
spec = [
    ('问题1（附件1 平均日）', P1['q1_plan_cost_yuan'], None, None, None,
     P1['q1_baseline_nostorage_yuan'], P1['q1_saving_rate']),
    ('问题2（日前一次决策）', P2['q2_plan_cost_yuan'], P2['q2_adjust_cost_yuan'],
     P2['q2_emergency_cost_yuan'], P2['q2_total_cost_yuan'],
     P2['q2_baseline_nostorage_yuan'],
     1 - P2['q2_total_cost_yuan'] / P2['q2_baseline_nostorage_yuan']),
    ('问题3（4 节点滚动）', P3['q3_plan_cost_yuan'], P3['q3_adjust_cost_yuan'],
     P3['q3_emergency_cost_yuan'], P3['q3_total_cost_yuan'],
     P2['q2_baseline_nostorage_yuan'],
     1 - P3['q3_total_cost_yuan'] / P2['q2_baseline_nostorage_yuan']),
    ('问题4-2（附件4 日前）', P4['q4_2_plan_cost_yuan'], P4['q4_2_adjust_cost_yuan'],
     P4['q4_2_emergency_cost_yuan'], P4['q4_2_total_cost_yuan'], None, None),
    ('问题4-3（附件4 滚动）', P4['q4_3_plan_cost_yuan'], P4['q4_3_adjust_cost_yuan'],
     P4['q4_3_emergency_cost_yuan'], P4['q4_3_total_cost_yuan'], None,
     P4['q4_saving_roll_rate']),
]
for name, plan, adj, eme, tot, base, rate in spec:
    rows.append([name, num(plan, 2, True),
                 '—' if adj is None else num(adj, 2, True),
                 '—' if eme is None else num(eme, 2, True),
                 num(plan if tot is None else tot, 2, True),
                 '—' if base is None else num(base, 2, True),
                 '—' if rate is None else pct(rate)])
    trace('main_results', name, 'problem_*_results.json 成本字段',
          plan if tot is None else tot)
write_table(
    'TABLE_main_results.tex', '四个问题的费用主结果对照', 'tab:main_results',
    'lcccccc',
    ['方案', r'计划费用', r'调整费用', r'紧急费用', r'合计费用', r'无储能基准', r'节约率'],
    rows,
    note=r'费用单位万元（$1$ 万元 $=10^{4}$ 元）。问题1 为附件1 平均日单日口径，'
         r'问题2/3/4 为留出集 %d 天合计；问题4 的两行基于附件4 电价，'
         r'其节约率为滚动修正相对同口径日前方案的改善。' % P2['q2_n_days'])

# ── TABLE_q1_segments：题面指定 6 个 10 分钟时段的调控明细 ────────────────
lab, g, c, u, soc = (P1['table1_labels'], P1['table1_g_kwh'], P1['table1_c_kwh'],
                     P1['table1_u_kwh'], P1['table1_soc_kwh'])
price144 = P1['price']
rows = []
for i, s1 in enumerate(P1['table1_seg1']):
    pr = price144[s1 - 1]
    rows.append([lab[i], f'{pr:.4f}', num(g[i]), num(c[i]), num(u[i]),
                 num(soc[i]), num(pr * g[i])])
    trace('q1_segments', lab[i], 'problem_1_results.json table1_*', g[i])
# ⛔ 末行给「全日合计」而非「6 段小计」：这 6 段互不相邻，其算术和没有物理含义，
#    而题面要求表1 同时报出全日购电量与全日购电费用。
rows.append([r'\textbf{全日合计}', '—', r'\textbf{%s}' % num(P1['q1_purchase_kwh']),
             r'\textbf{%s}' % num(P1['q1_charge_kwh']),
             r'\textbf{%s}' % num(P1['q1_discharge_kwh']),
             r'\textbf{%s}' % num(P1['q1_soc_end_kwh']),
             r'\textbf{%s}' % num(P1['q1_plan_cost_yuan'])])
trace('q1_segments', '全日合计', 'problem_1_results.json q1_purchase_kwh 等',
      P1['q1_plan_cost_yuan'])
write_table(
    'TABLE_q1_segments.tex', '指定时段的购电与充放电明细', 'tab:q1_segments',
    'lcccccc',
    ['时段', r'电价 (元/kWh)', r'购电量 (kWh)', r'充电量 (kWh)', r'放电量 (kWh)',
     r'时段末储电量 (kWh)', r'购电费用 (元)'],
    rows, midrules=(len(rows) - 1,),
    note=r'时段编号取右端点时间戳口径，第 $k$ 段覆盖 $[(k-1)/6,\,k/6)$ 小时，'
         r'单段购电费用为该段电价乘购电量。末行为全日合计，'
         r'与上方 6 段不构成加总关系。')

# ── TABLE_q1_blocks：6 个 4 小时区间的充放电与端点储电量 ───────────────────
ch, dis = P1['table2_charge_kwh'], P1['table2_discharge_kwh']
soc_seq = P1['soc_kwh']
rows = []
for i, name in enumerate(P1['table2_labels']):
    s_end = soc_seq[(i + 1) * 24 - 1]
    net = ch[i] - dis[i]
    rows.append([name, num(ch[i]), num(dis[i]), num(net), num(s_end)])
    trace('q1_blocks', name, 'problem_1_results.json table2_*', ch[i] - dis[i])
rows.append([r'\textbf{全日合计}', r'\textbf{%s}' % num(sum(ch)),
             r'\textbf{%s}' % num(sum(dis)),
             r'\textbf{%s}' % num(sum(ch) - sum(dis)), '—'])
write_table(
    'TABLE_q1_blocks.tex', '四小时区间的充放电量与储电量', 'tab:q1_blocks',
    'lcccc',
    ['区间', r'充电量 (kWh)', r'放电量 (kWh)', r'净充电量 (kWh)', r'区间末储电量 (kWh)'],
    rows, midrules=(len(rows) - 1,),
    # ⛔ 必须点明净充电量是电网侧口径：读者会把它当储电量增量，
    #    但两者差一个 η 折算（3940.73 kWh 的净充电对应 0 的储电量净变化）。
    note=r'充放电量均为电网侧口径，净充电量指两者之差；储电量增量还需折算效率，'
         r'为 $\eta\sum c-\eta^{-1}\sum u$。$0{:}00$ 初始储电量 %s kWh、'
         r'$24{:}00$ 末储电量 %s kWh，两者相等构成日闭环约束，'
         r'故全日放电量恰为充电量的 $\eta^{2}=%.2f$ 倍。'
         % (num(P1['table2_soc_start_kwh']), num(P1['table2_soc_end_kwh']),
            P1['q1_eta_squared']))

# ── TABLE_rho_sweep：备用裕度 ρ 扫描 ─────────────────────────────────────
rows = []
for r in S['sens_rho_sweep']:
    mark = r'$\ast$' if r['is_best'] else ''
    rows.append([f"{r['rho_kwh']:.0f}{mark}", num(r['plan_cost_yuan'], 2, True),
                 num(r['emergency_cost_yuan'], 2, True),
                 num(r['total_cost_yuan'], 2, True), num(r['emergency_kwh']),
                 num(r['curtail_kwh']), pct(r['rel_worse'])])
    trace('rho_sweep', f"rho={r['rho_kwh']:.0f}",
          'sensitivity_results.json sens_rho_sweep', r['total_cost_yuan'])
write_table(
    'TABLE_rho_sweep.tex', '备用裕度取值的成本敏感性', 'tab:rho_sweep',
    'lcccccc',
    [r'$\rho$ (kWh)', r'计划费用', r'紧急费用', r'合计费用', r'紧急购电量 (kWh)',
     r'弃光量 (kWh)', r'相对最优劣化'],
    rows,
    note=r'费用单位万元。标定窗为 %d--%d 日（第 0 日为纯回退日，不入标定集）；'
         r'$\ast$ 标记被采用的 $\rho^{*}$。合计费用对 $\rho$ 呈单谷，'
         r'两侧劣化分别来自紧急购电与过度预留。'
         % (S['cal_window_0based'][0], S['cal_window_0based'][1]))

# ── TABLE_voi：节点子集的信息价值 ────────────────────────────────────────
rows = []
base = P3['q3_total_cost_yuan']
for v in P3['q3_voi_subsets']:
    rows.append([tex(v['label']), str(1 + len(v['subset'])),
                 num(v['total_cost_yuan'], 2, True),
                 num(v['adjust_cost_yuan'], 2, True), num(v['emergency_kwh']),
                 pct(v['rel_worse'])])
    trace('voi', v['label'], 'problem_3_results.json q3_voi_subsets',
          v['total_cost_yuan'])
write_table(
    'TABLE_voi.tex', '滚动修正节点子集的信息价值', 'tab:voi',
    'lccccc',
    ['可用预报节点', r'节点数', r'合计费用', r'调整费用', r'紧急购电量 (kWh)',
     r'相对全节点劣化'],
    rows,
    note=r'费用单位万元，留出集 %d 天合计。首行等价于问题2 的日前一次决策；'
         r'末行为问题3 采用的全节点方案，紧急购电量相对首行下降 %s。'
         % (P3['q3_n_days'], pct(P3['q3_emergency_reduction_vs_q2'])))

# ── TABLE_forecasters：负载与光伏预测器走查 ──────────────────────────────
rows = []
for r in S['sens_load_forecasters']:
    rows.append([r'负载', tex(r['name']), num(r['mae_kwh']), pct(r['rel']),
                 num(r['rmse_kw']), '是' if '采用' in r['name'] else '否'])
    trace('forecasters', r['name'],
          'sensitivity_results.json sens_load_forecasters', r['rmse_kw'])
for r in S['sens_pv_forecasters']:
    rows.append([r'光伏', tex(r['name']), num(r['mae_kwh']), pct(r['rel']),
                 num(r['rmse_kw']), '是' if '采用' in r['name'] else '否'])
    trace('forecasters', r['name'],
          'sensitivity_results.json sens_pv_forecasters', r['rmse_kw'])
write_table(
    'TABLE_forecasters.tex', '负载与光伏预测方法走查', 'tab:forecasters',
    'llcccc',
    ['对象', '预测方法', r'日 MAE (kWh)', r'相对误差', r'段 RMSE (kW)', r'是否采用'],
    rows, midrules=(len(S['sens_load_forecasters']),),
    note=r'日 MAE 为逐日总量绝对误差均值，相对误差以同口径实测日总量为分母，'
         r'段 RMSE 在 %d 天 $\times$ 144 段上按功率口径计。'
         r'负载采用同型最近日（相对误差最小），光伏在问题3/4 采用官方与自建的 '
         r'$0.3/0.7$ 组合（三项指标同时最优）。' % P3['q3_n_days'])

# ── TABLE_q4_behavior：附件1 与附件4 电价下的行为对照 ─────────────────────
FMT = {'最优备用裕度 ρ* (kWh)': (0, False), '电价峰谷比': (2, False),
       '滚动修正节约率': (2, 'pct'), '留出集合计费用（问题2 口径，元）': (2, 'wan'),
       '留出集紧急购电量（问题2 口径，kWh）': (2, False),
       '日充电量 (kWh/日，问题2 口径)': (2, False)}
NAME = {'最优备用裕度 ρ* (kWh)': r'最优备用裕度 $\rho^{*}$ (kWh)',
        '留出集合计费用（问题2 口径，元）': r'留出集合计费用 (万元)',
        '留出集紧急购电量（问题2 口径，kWh）': r'留出集紧急购电量 (kWh)',
        '滚动修正节约率': r'滚动修正节约率',
        '电价峰谷比': r'电价峰谷比',
        '日充电量 (kWh/日，问题2 口径)': r'日均充电量 (kWh)'}
rows = []
for r in P4['q4_behavior_table']:
    d, kind = FMT[r['item']]
    if kind == 'pct':
        a1s, a4s = pct(r['a1']), pct(r['a4'])
        rel = _minus(f"{r['rel'] * 100:+.2f}") + ' pp'
    elif kind == 'wan':
        a1s, a4s = num(r['a1'], d, True), num(r['a4'], d, True)
        rel = pct(r['rel'], 2, True)
    else:
        a1s, a4s = num(r['a1'], d), num(r['a4'], d)
        rel = pct(r['rel'], 2, True)
    rows.append([NAME[r['item']], a1s, a4s, rel])
    trace('q4_behavior', r['item'], 'problem_4_results.json q4_behavior_table',
          r['a4'])
write_table(
    'TABLE_q4_behavior.tex', '两套电价下的调度行为对照', 'tab:q4_behavior',
    'lccc', ['指标', r'附件1 电价', r'附件4 电价', r'相对变化'], rows,
    note=r'两套电价的全年均值仅差 %s 元/kWh，但附件4 的峰谷比放大到 %.0f 倍、'
         r'光伏时段电价压缩比放大 %.1f 倍，因此最优备用裕度上移 %s，'
         r'紧急购电量反而下降。滚动修正节约率一行的相对变化为百分点差。'
         % (sci(P4['q4_price_structure']['mean_gap'], 2),
            P4['q4_price_structure']['a4']['peak_valley_ratio'],
            P4['q4_price_structure']['pv_ratio_amplify'],
            pct(P4['q4_rho_shift_rate'])))

# ── TABLE_caliber：问题1 效率口径与建模选择的稳健性 ──────────────────────
rows = []
for cb in DCC['calibers']:
    dev = (None if cb['cost_yuan'] is None
           else cb['cost_yuan'] / DCC['main_cost_ref_yuan'] - 1.0)
    rows.append([tex(cb['name']), num(cb['cost_yuan']),
                 '—' if cb['purchase_kwh'] is None else num(cb['purchase_kwh']),
                 '—' if cb['charge_kwh'] is None else num(cb['charge_kwh']),
                 '—' if cb['discharge_kwh'] is None else num(cb['discharge_kwh']),
                 pct(dev, 2, True)])
    trace('caliber', cb['name'], 'derived_caliber_costs.json calibers',
          cb['cost_yuan'])
write_table(
    'TABLE_caliber.tex', '效率口径与建模选择的稳健性', 'tab:caliber',
    'lccccc',
    ['口径', r'全日费用 (元)', r'购电量 (kWh)', r'充电量 (kWh)', r'放电量 (kWh)',
     r'相对主口径'],
    rows,
    note=r'均在附件1 平均日上重算，与主口径同构。主口径 A 复算偏差 %s 元。'
         r'口径 B/C 把同一 $\eta^{2}=0.81$ 的往返损耗分摊方式改变，费用下降不足 %s，'
         r'说明结论不依赖分摊约定；$S_{0}$ 放开仅降 %.2f 元，'
         r'故固定 $S_{0}=%s$ kWh 不损失最优性。'
         % (num(DCC['main_cost_dev_yuan'], 4),
            pct(abs(min(cb['cost_yuan'] / DCC['main_cost_ref_yuan'] - 1.0
                        for cb in DCC['calibers'][:3])), 1),
            DCC['main_cost_ref_yuan'] - DCC['calibers'][3]['cost_yuan'],
            num(P1['table2_soc_start_kwh'], 0)))

# ── TABLE_descriptive：原始数据与调度结果的描述性统计 ─────────────────────
RA = Z('derived_raw_arrays.npz')
M2, M3 = Z('problem_2_matrices.npz'), Z('problem_3_matrices.npz')
SEG_H = 1.0 / 6.0
a2_net = RA['a2_load_kw'] - RA['a2_pv_kw']
daily_load = RA['a2_load_kw'].sum(1) * SEG_H
daily_pv = RA['a2_pv_kw'].sum(1) * SEG_H
VARS = [
    (r'全年负载功率 (kW)', RA['a2_load_kw'].ravel()),
    (r'全年光伏功率 (kW)', RA['a2_pv_kw'].ravel()),
    (r'全年净负载功率 (kW)', a2_net.ravel()),
    (r'附件1 电价 (元/kWh)', np.asarray(RA['a1_price'])),
    (r'附件4 电价 (元/kWh)', RA['a4_price'].ravel()),
    (r'日负载电量 (kWh)', daily_load),
    (r'日光伏电量 (kWh)', daily_pv),
    (r'问题2 储电量 (kWh)', M2['soc'].ravel()),
    (r'问题3 储电量 (kWh)', M3['soc'].ravel()),
    (r'问题3 日紧急购电量 (kWh)', np.asarray(P3['q3_daily_emergency_kwh'])),
]
rows = []
for name, arr in VARS:
    a = np.asarray(arr, dtype=float)
    rows.append([name, f'{a.size:,}'.replace(',', r'\,'), num(a.mean()),
                 num(a.std(ddof=1)), num(a.min()), num(np.median(a)),
                 num(a.max())])
    trace('descriptive', name, 'derived_raw_arrays.npz / problem_*_matrices.npz',
          float(a.mean()))
write_table(
    'TABLE_descriptive.tex', '原始数据与调度结果描述统计', 'tab:descriptive',
    'lcccccc',
    ['变量', r'样本数', r'均值', r'标准差', r'最小值', r'中位数', r'最大值'], rows,
    note=r'功率与电价按 144 段 $\times$ 365 天原始分辨率统计，未做重采样；'
         r'标准差为样本标准差（$n-1$）。储电量在留出集 %d 天 $\times$ 144 段上统计，'
         r'其下界 %s kWh、上界 %s kWh 与题面窗口一致。'
         % (P3['q3_n_days'], num(P3['q3_soc_min_kwh'], 0),
            num(P3['q3_soc_max_kwh'], 0)))

# ── TABLE_validation：约束稽核 ───────────────────────────────────────────
rows = [
    [r'储电量上界越界 (kWh)', num(P2['q2_soc_viol_up_max'], 3),
     num(P3['q3_soc_viol_up_max'], 3), num(P4['q4_3_soc_viol_up_max'], 3),
     r'$\le 10^{-6}$'],
    [r'储电量下界越界 (kWh)', num(P2['q2_soc_viol_lo_max'], 3),
     num(P3['q3_soc_viol_lo_max'], 3), num(P4['q4_3_soc_viol_lo_max'], 3),
     r'$\le 10^{-6}$'],
    [r'功率平衡最大缺口 (kWh)', sci(P2['q2_balance_gap_max']),
     sci(P3['q3_balance_gap_max']), sci(P4['q4_3_balance_gap_max']),
     r'$\le 10^{-6}$'],
    [r'同段同时充放段数', str(int(P2['q2_n_simultaneous'])),
     str(int(P3['q3_n_simultaneous'])), str(int(P4['q4_3_n_simultaneous'])),
     r'$=0$'],
    # ⛔ 判据写成 5000·(1/6) 而不是手敲 833.334：后者是我四舍五入凑的字面量，
    #    无法回溯到题给参数；前者直接引用「最大充放电功率 5000 kW」× 段长。
    [r'单段充电上限 (kWh)', num(P2['q2_max_charge_kwh'], 3),
     num(P3['q3_max_charge_kwh'], 3), num(P4['q4_3_max_charge_kwh'], 3),
     r'$\le 5000/6$'],
    [r'单段放电上限 (kWh)', num(P2['q2_max_discharge_kwh'], 3),
     num(P3['q3_max_discharge_kwh'], 3), num(P4['q4_3_max_discharge_kwh'], 3),
     r'$\le 5000/6$'],
    [r'购电量最小值 (kWh)', num(P2['q2_g_min_kwh'], 3), num(P3['q3_g_min_kwh'], 3),
     num(P4['q4_3_g_min_kwh'], 3), r'$\ge 0$'],
    [r'$L_{1}$ 恒等式最大偏差 (元)', sci(P2['q2_l1_dev_max']),
     sci(P3['q3_l1_dev_max']), sci(P4['q4_3_l1_dev_max']),
     r'$\le 10^{-6}$'],
    [r'回退求解次数', str(int(P2['q2_n_fallback'])), str(int(P3['q3_n_fallback'])),
     str(int(P4['q4_3_n_fallback'])), r'$=0$'],
]
for r in rows:
    trace('validation', r[0], 'problem_2/3/4_results.json 校验字段', r[2])
write_table(
    'TABLE_validation.tex', '三个滚动方案的约束稽核', 'tab:validation',
    'lcccc', ['稽核项', r'问题2', r'问题3', r'问题4-3', r'判据'], rows,
    note=r'逐项在留出集 %d 天 $\times$ 144 段上取全局最劣值。'
         r'合计 %d 条约束、%d 个基准方案参与稽核，失败 %d 条。'
         r'单段功率上限由题给最大充放电功率 $5000$ kW 乘段长 $1/6$ h 得 %s kWh；'
         r'$L_{1}$ 恒等式指日前计划费用与逐段费用求和的一致性。'
         % (P3['q3_n_days'], CA['n_constraints'], CA['n_baselines_audited'],
            CA['n_fail'], num(5000 / 6, 3)))

with open(os.path.join(HERE, 'TABLE_TRACE.tsv'), 'w', encoding='utf-8') as f:
    f.write('table\tcell\tsource\tvalue\n')
    for t, c, s, v in TRACE:
        f.write(f'{t}\t{c}\t{s}\t{v}\n')
print(f'[trace] {len(TRACE)} 条单元格溯源写入 figures/TABLE_TRACE.tsv')
