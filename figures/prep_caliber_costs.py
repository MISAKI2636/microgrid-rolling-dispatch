"""重算问题1 在六种竞争口径下的最优购电费，落盘 figures/derived_caliber_costs.json。

fig_q1_cost_compare 需要的六个口径标量只在 PROBLEM_ANALYSIS.md §3.2 的表格里有，
不在任何结果 JSON 中。为避免把正文数字硬编码进画图脚本，这里用与主口径同构的 LP
（前缀和消元、432 变量 × 433 行）从附件1 原始数据重算，并与 problem_1_results.json
的主口径值做一致性校验。

口径定义（与 §3.2 逐行对应）：
  A  充/放各 90%（主口径）    S_t = S_{t-1} + η c_t − u_t/η
  B  仅放电 90%               S_t = S_{t-1} +   c_t − u_t/η
  C  各 sqrt(0.9)             η → sqrt(0.9)
  A' A 且 S_0 自由            保留日闭合 S_T = S_0，但 S_0 改为 [1200,10800] 内的决策变量
  A'' A 且平衡取严格等号      供需平衡 ≥ 改为 =
  基准 无储能                 逐段直接买净负载 Σ π (L−P)^+
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.optimize import linprog

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

SEG_H = 1.0 / 6.0
S_MIN, S_MAX, S_0 = 1200.0, 10800.0, 6000.0
P_MAX_KW = 5000.0
EPS_FLUX = 1e-4

a1 = pd.read_excel(os.path.join(ROOT, 'user_data', '附件1.xlsx'))
price = a1['电价'].to_numpy(float)
load_kwh = a1['小区负载'].to_numpy(float) * SEG_H
pv_kwh = a1['光伏发电预测功率'].to_numpy(float) * SEG_H
T = len(price)
assert T == 144, T
c_cap = P_MAX_KW * SEG_H


def solve(eta_c, eta_d, free_s0=False, strict_balance=False):
    """变量顺序 [g(0..T), c(T..2T), u(2T..3T)]（free_s0 时末尾追加 s0），储电量用下三角矩阵消元。"""
    n = 3 * T + (1 if free_s0 else 0)
    cost = np.zeros(n)
    cost[:T] = price
    cost[T:2 * T] += EPS_FLUX
    cost[2 * T:3 * T] += EPS_FLUX

    tril = np.tril(np.ones((T, T)))
    # S_t = s0 + Σ_{k<=t} (eta_c c_k - u_k/eta_d)
    A_soc = np.zeros((T, n))
    A_soc[:, T:2 * T] = tril * eta_c
    A_soc[:, 2 * T:3 * T] = -tril / eta_d
    if free_s0:
        A_soc[:, -1] = 1.0
        b_hi, b_lo = np.full(T, S_MAX), np.full(T, -S_MIN)
    else:
        b_hi, b_lo = np.full(T, S_MAX - S_0), np.full(T, S_0 - S_MIN)

    # 供需平衡：g_t + pv_t + u_t - c_t >= load_t
    A_bal = np.zeros((T, n))
    A_bal[:, :T] = np.eye(T)
    A_bal[:, T:2 * T] = -np.eye(T)
    A_bal[:, 2 * T:3 * T] = np.eye(T)
    b_bal = load_kwh - pv_kwh

    A_ub = np.vstack([A_soc, -A_soc])
    b_ub = np.concatenate([b_hi, b_lo])
    A_eq_list, b_eq_list = [], []

    if strict_balance:
        A_eq_list.append(A_bal)
        b_eq_list.append(b_bal)
    else:
        A_ub = np.vstack([A_ub, -A_bal])
        b_ub = np.concatenate([b_ub, -b_bal])

    # 日闭合 S_T = s0：净通量为 0（两种口径都保留，A' 只是放开 s0 取值）
    row = np.zeros((1, n))
    row[0, T:2 * T] = eta_c
    row[0, 2 * T:3 * T] = -1.0 / eta_d
    A_eq_list.append(row)
    b_eq_list.append(np.array([0.0]))

    A_eq = np.vstack(A_eq_list)
    b_eq = np.concatenate(b_eq_list)

    bounds = [(0, None)] * T + [(0, c_cap)] * T + [(0, c_cap)] * T
    if free_s0:
        bounds.append((S_MIN, S_MAX))
    r = linprog(cost, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq,
                bounds=bounds, method='highs')
    assert r.status == 0, r.message
    g, c, u = r.x[:T], r.x[T:2 * T], r.x[2 * T:3 * T]
    s0 = float(r.x[-1]) if free_s0 else S_0
    soc = s0 + tril @ (eta_c * c - u / eta_d)
    return {
        's0_kwh': s0,
        'cost_yuan': float(price @ g),
        'purchase_kwh': float(g.sum()),
        'charge_kwh': float(c.sum()),
        'discharge_kwh': float(u.sum()),
        'soc_min_kwh': float(soc.min()),
        'soc_max_kwh': float(soc.max()),
        'n_simultaneous': int(np.sum((c > 1e-6) & (u > 1e-6))),
        'n_var': int(n),
        'n_row': int(A_ub.shape[0] + A_eq.shape[0]),
    }


ETA = 0.9
SQ = float(np.sqrt(0.9))
calibers = [
    ('A 充/放各 90%（主口径）', dict(eta_c=ETA, eta_d=ETA)),
    ('B 仅放电 90%', dict(eta_c=1.0, eta_d=ETA)),
    ('C 各 $\\sqrt{0.9}$', dict(eta_c=SQ, eta_d=SQ)),
    ('A 且 $S_0$ 自由', dict(eta_c=ETA, eta_d=ETA, free_s0=True)),
    ('A 且平衡取等号', dict(eta_c=ETA, eta_d=ETA, strict_balance=True)),
]

rows = []
for name, kw in calibers:
    r = solve(**kw)
    r['name'] = name
    r['is_main'] = name.startswith('A 充/放各')
    rows.append(r)
    print(f'{name:26s} cost={r["cost_yuan"]:12.2f} '
          f'buy={r["purchase_kwh"]:9.1f} sim={r["n_simultaneous"]}')

baseline = float(price @ np.maximum(load_kwh - pv_kwh, 0.0))
baseline_kwh = float(np.maximum(load_kwh - pv_kwh, 0.0).sum())
rows.append({
    'name': '无储能基准', 'cost_yuan': baseline, 'purchase_kwh': baseline_kwh,
    'charge_kwh': None, 'discharge_kwh': None, 'soc_min_kwh': None,
    'soc_max_kwh': None, 'n_simultaneous': None, 'is_main': False,
    'n_var': None, 'n_row': None, 's0_kwh': None,
})
print(f'{"无储能基准":26s} cost={baseline:12.2f} buy={baseline_kwh:9.1f}')

# 与 problem_1_results.json 主口径一致性校验
with open(os.path.join(HERE, 'problem_1_results.json'), encoding='utf-8') as f:
    p1 = json.load(f)
main = next(r for r in rows if r['is_main'])
dev_cost = abs(main['cost_yuan'] - p1['q1_plan_cost_yuan'])
dev_base = abs(baseline - p1['q1_baseline_nostorage_yuan'])
print(f'\n一致性校验：主口径成本偏差 {dev_cost:.6e} 元，无储能基准偏差 {dev_base:.6e} 元')
assert dev_cost < 1e-2, dev_cost
assert dev_base < 1e-2, dev_base

out = {
    'source': 'user_data/附件1.xlsx 重算，LP 与 problem_1_results.json 主口径同构',
    'main_cost_ref_yuan': p1['q1_plan_cost_yuan'],
    'main_cost_dev_yuan': dev_cost,
    'baseline_dev_yuan': dev_base,
    'eps_flux': EPS_FLUX,
    'calibers': rows,
}
dst = os.path.join(HERE, 'derived_caliber_costs.json')
with open(dst, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print('written ->', dst)
