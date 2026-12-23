"""fig_pv_pred_vs_actual — 预测 vs 实际 + CI 带 + 边际误差直方图（empirical #13）。

数据源：figures/derived_raw_arrays.npz
        预报 = a3_fc_kw[:, 0, :]（附件3 每日 0:00 发布的 24 个整点预报）逐日求和 → 日预测电量
        实际 = a2_pv_kw 逐日求和 ×(1/6) → 日实测电量（附件2 光伏实际功率）
口径：日电量 kWh；预报的小时值 ×1 h 直接得电量，实测的段值 ×(1/6) h。
      标定/留出分界取 0-based 第 31 天（2025-02-01），与 sensitivity_results.json
      的 cal_window_0based / oos_window_0based 一致。
CI 带：留出集残差的 ±分位（10 层渐变，中心为预测值），非参数、不假设正态。
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.gridspec import GridSpec
from scipy.stats import gaussian_kde

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, _lighten, auto_legend,
                      declutter_axes, load, load_npz, save_fig, set_paper_placement)

Z = load_npz('derived_raw_arrays.npz')
pred = Z['a3_fc_kw'][:, 0, :].sum(1)             # kW·h = kWh（整点预报，步长 1 h）
act = Z['a2_pv_kw'].sum(1) * SEG_H
assert pred.shape == act.shape == (365,)

S = load('sensitivity_results.json')
split = int(S['oos_window_0based'][0])
assert split == 31 and S['cal_window_0based'] == [1, 31]
ref = np.asarray(load('problem_2_results.json')['pv_daily_kwh_year'])
assert np.abs(act - ref).max() < 1e-6

t = np.arange(1, 366)
err = act - pred
te = err[split:]
lo_q, hi_q = np.percentile(te, [10, 90])

fig = plt.figure(figsize=(6.4, 3.4))
set_paper_placement(fig, 1.0)
gs = GridSpec(1, 2, width_ratios=[5, 1], wspace=0.06, figure=fig)
ax = fig.add_subplot(gs[0])

ax.axvspan(1, split, color=_lighten(PALETTE[0], 0.82), alpha=0.32, zorder=0)
ax.axvspan(split, 365, color=_lighten(COLORS['highlight'], 0.85), alpha=0.22, zorder=0)
ax.axvline(split, color=COLORS['ref_line'], linestyle=':', linewidth=1.2, alpha=0.7)
for xc, lab in ((split / 2, '标定期'), ((split + 365) / 2, '留出集')):
    ax.text(xc, act.max() * 1.055, lab, ha='center', fontsize=8.5, color=COLORS['text'],
            bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                      edgecolor=COLORS['grid'], alpha=0.9, linewidth=0.6))

for k in range(10, 0, -1):
    f = k / 10
    ax.fill_between(t, pred + f * lo_q, pred + f * hi_q, alpha=0.03,
                    color=PALETTE[1], linewidth=0, zorder=1)
ax.plot(t, act, color=PALETTE[0], linewidth=1.15, label='实测', zorder=4)
ax.plot(t, pred, color=PALETTE[1], linewidth=1.0, linestyle='--',
        label='官方 0:00 预报', zorder=3)

rmse = float(np.sqrt(np.mean(te ** 2)))
mae = float(np.mean(np.abs(te)))
r2 = 1 - float((te ** 2).sum() / ((act[split:] - act[split:].mean()) ** 2).sum())
rel = mae / float(act[split:].mean())
print(f'[stat] RMSE={rmse:.2f} MAE={mae:.2f} R2={r2:.4f} n={len(te)} '
      f'rel={rel * 100:.4f}%')            # 供 caption 与 FIGURE_REPORT 引用
ax.text(0.985, 0.035, f'{rel * 100:.2f}%', transform=ax.transAxes, fontsize=9,
        fontweight='bold', ha='right', va='bottom', color=PALETTE[1],
        bbox=dict(boxstyle='round,pad=0.24', facecolor='white',
                  edgecolor=PALETTE[1], alpha=0.92, linewidth=0.8))

ax.set_xlabel('日序 (天)')
ax.set_ylabel('日光伏电量 (kWh)')
ax.set_xlim(1, 365)
ax.set_xticks([1, 92, 183, 274, 365])
ax.set_ylim(0, act.max() * 1.13)
declutter_axes(ax, grid=True, grid_axis='y')
ax.legend(frameon=False, labelspacing=0.32, handlelength=1.5, fontsize=8.8, loc='upper left')
auto_legend(ax)

axh = fig.add_subplot(gs[1])
axh.hist(te, bins=28, orientation='horizontal', density=True,
         color=_lighten(PALETTE[1], 0.42), alpha=0.62, edgecolor=PALETTE[1],
         linewidth=0.7)
kd = gaussian_kde(te)
yk = np.linspace(te.min(), te.max(), 180)
axh.plot(kd(yk), yk, color=PALETTE[1], linewidth=1.35)
axh.axhline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.7, alpha=0.6)
axh.axhline(float(te.mean()), color=COLORS['highlight'], linewidth=0.9, alpha=0.8)
axh.set_xlabel('密度', fontsize=8.5)
axh.set_yticklabels([])
axh.tick_params(labelsize=7.5)
declutter_axes(axh, grid=False)

fig.tight_layout()
save_fig(fig, 'figures/fig_pv_pred_vs_actual.pdf')
