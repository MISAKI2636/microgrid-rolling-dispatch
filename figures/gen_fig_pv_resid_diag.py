"""fig_pv_resid_diag — 残差诊断四合一（competition #8）：0:00 组合光伏预报的残差。

数据源：figures/problem_3_matrices.npz 的 pv_hat / pv_act（334×144 kWh/段）
        残差 = (pv_hat − pv_act)/SEG_H → kW，全量 48096 个样本，无抽样。
校验：残差 RMSE 应等于 problem_3_results.json 的 q3_forecast_decay[node=0].rmse_kw。
面板：(a) 残差 vs 预报值 (b) 正态 Q-Q (c) 标准化残差分布 (d) 段间自相关（滞后 1..30 段）。
"""
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, _lighten, declutter_axes, load,
                      load_npz, panel, save_fig, set_paper_placement)

M = load_npz('problem_3_matrices.npz')
hat = M['pv_hat'] / SEG_H
act = M['pv_act'] / SEG_H
res = (hat - act).ravel()
n = res.size
assert M['pv_hat'].shape == (334, 144) and n == 334 * 144

rmse = float(np.sqrt(np.mean(res ** 2)))
node0 = next(d for d in load('problem_3_results.json')['q3_forecast_decay']
             if d['node'] == 0)
assert abs(rmse - node0['rmse_kw']) < 1e-6, (rmse, node0['rmse_kw'])

std = (res - res.mean()) / res.std()
fitted = hat.ravel()

# ⛔ 宽度 6.4→6.6 只为把 aspect 压到 0.80 以下：终检对 0.80<aspect≤1.20 只给
#    0.80·textwidth=5.2in 的默认插入宽，而保存钩子按 5.5in 上限定字号，
#    这段错位会把印刷 10% 分位压到 7.8pt（要求 8pt）。
fig, axes = plt.subplots(2, 2, figsize=(6.6, 5.2))
set_paper_placement(fig, 0.90)

ax = axes[0, 0]
ax.scatter(fitted, std, s=3.2, alpha=0.16, color=PALETTE[0], edgecolor='none')
ax.axhline(0, color=COLORS['ref_line'], linewidth=0.85, linestyle='--')
for s in (2, -2):
    ax.axhline(s, color=COLORS['down'], linewidth=0.55, linestyle=':', alpha=0.6)
ax.set_xlabel('预报功率 (kW)', fontsize=9.5)
ax.set_ylabel('标准化残差', fontsize=9.5)
ax.text(0.97, 0.93, f'{rmse:.1f} kW', transform=ax.transAxes, ha='right', va='top',
        fontsize=8.4, fontweight='bold', color=PALETTE[0],
        bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                  edgecolor=PALETTE[0], alpha=0.9, linewidth=0.7))

ax = axes[0, 1]
q = np.linspace(0.0005, 0.9995, 1200)
samp = np.quantile(std, q)
theo = stats.norm.ppf(q)
ax.scatter(theo, samp, s=5, alpha=0.55, color=PALETTE[1], edgecolor='none')
sl, ic = np.polyfit(theo, samp, 1)
ax.plot(theo, sl * theo + ic, '--', color=COLORS['down'], linewidth=1.15)
ax.set_xlabel('理论分位数', fontsize=9.5)
ax.set_ylabel('样本分位数', fontsize=9.5)
kurt = float(stats.kurtosis(std))
ax.text(0.04, 0.93, f'{kurt:.1f}', transform=ax.transAxes, va='top', fontsize=8.4,
        fontweight='bold', color=PALETTE[1],
        bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                  edgecolor=PALETTE[1], alpha=0.9, linewidth=0.7))

ax = axes[1, 0]
lim = float(np.percentile(np.abs(std), 99.5))
ax.hist(std, bins=90, range=(-lim, lim), density=True,
        color=_lighten(PALETTE[0], 0.45), alpha=0.62, edgecolor=PALETTE[0],
        linewidth=0.55)
xr = np.linspace(-lim, lim, 300)
ax.plot(xr, stats.norm.pdf(xr), color=PALETTE[2], linewidth=1.7, label='标准正态')
ax.set_xlabel('标准化残差', fontsize=9.5)
ax.set_ylabel('密度', fontsize=9.5)
ax.set_yscale('log')
ax.legend(frameon=False, labelspacing=0.25, handlelength=1.3, fontsize=7.8)

ax = axes[1, 1]
seq = (hat - act)                                   # 按天分行，段内滞后
lags = np.arange(1, 31)
acf = []
for L in lags:
    a = seq[:, :-L].ravel()
    b = seq[:, L:].ravel()
    acf.append(float(np.corrcoef(a, b)[0, 1]))
acf = np.array(acf)
ax.bar(lags, acf, width=0.72, color=_lighten(PALETTE[2], 0.45),
       edgecolor=PALETTE[2], linewidth=0.7)
ci = 1.96 / np.sqrt(seq.shape[0] * seq.shape[1])
for s in (ci, -ci):
    ax.axhline(s, color=COLORS['down'], linewidth=0.6, linestyle='--', alpha=0.6)
ax.axhline(0, color=COLORS['ref_line'], linewidth=0.6)
ax.set_xlabel('滞后段数', fontsize=9.5)
ax.set_ylabel('自相关系数', fontsize=9.5)
ax.text(0.96, 0.93, f'{acf[0]:.2f}', transform=ax.transAxes, ha='right', va='top',
        fontsize=8.4, fontweight='bold', color=PALETTE[2],
        bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                  edgecolor=PALETTE[2], alpha=0.9, linewidth=0.7))

for i, a in enumerate(axes.flat):
    panel(a, f'({chr(97 + i)})')
    a.tick_params(labelsize=8)
    declutter_axes(a, grid=True, grid_axis='y')
fig.tight_layout(pad=0.5)
save_fig(fig, 'figures/fig_pv_resid_diag.pdf')
