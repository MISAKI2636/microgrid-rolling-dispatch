"""fig_forecast_decay — 多步预测衰减图（competition #17）：附件3 四发布时刻的误差随步长增长。

数据源：figures/derived_raw_arrays.npz
        a3_fc_kw (365×4×24)  ← user_data/附件3.xlsx Sheet1 1460 行展开
        a2_pv_kw (365×144)   ← user_data/附件2.xlsx 光伏实际功率，按小时取均值作真值
对齐：发布时刻 H_k∈{0,6,12,18}，第 j 小时预报对应绝对小时 H_k+j（超过 24 者丢弃）。
口径：仅统计**有日照**的小时（预报或实测 > 1 kW），否则夜间零值会把 RMSE 冲淡成平线。
参照：JSON 的 q3_forecast_decay 给出各节点组合预报 RMSE 与剩余可影响光伏占比，作端点标注。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, auto_legend, declutter_axes, load,
                      load_npz, save_fig, set_paper_placement, smart_labels)

Z = load_npz('derived_raw_arrays.npz')
fc = Z['a3_fc_kw']
H = Z['a3_release_hours']
act_h = Z['a2_pv_kw'].reshape(365, 24, 6).mean(2)
assert fc.shape == (365, 4, 24) and list(H) == [0, 6, 12, 18]

DAY_KW = 1.0
curves = {}
for k, h0 in enumerate(H):
    lead, rmse = [], []
    for j in range(1, 25):
        ah = h0 + j
        if ah > 24:
            break
        f, a = fc[:, k, j - 1], act_h[:, ah - 1]
        m = (f > DAY_KW) | (a > DAY_KW)
        if m.sum() < 30:
            continue
        lead.append(j)
        rmse.append(float(np.sqrt(np.mean((f[m] - a[m]) ** 2))))
    curves[int(h0)] = (np.array(lead), np.array(rmse))

decay = {d['node']: d for d in load('problem_3_results.json')['q3_forecast_decay']}

fig, ax = plt.subplots(figsize=(7.0, 4.2))
set_paper_placement(fig, 0.9)

xs, ys, txts, cols = [], [], [], []
for k, h0 in enumerate(H):
    lead, rmse = curves[int(h0)]
    is_first = (k == 0)
    ax.plot(lead, rmse, 'o-', color=PALETTE[k], linewidth=2.4 if is_first else 1.5,
            markersize=5.5 if is_first else 4, markeredgecolor='white',
            markeredgewidth=0.9, alpha=1.0 if is_first else 0.72,
            label=f'{h0}:00 发布', zorder=4 - k * 0.1)
    if is_first:
        w = np.maximum(np.arange(1, len(lead) + 1), 1)
        sd = rmse * 0.12 * np.sqrt(w / w[0])
        ax.fill_between(lead, rmse - sd, rmse + sd, alpha=0.11,
                        color=PALETTE[k], linewidth=0)
    share = decay[k]['remaining_pv_share'] * 100
    xs.append(lead[-1]); ys.append(rmse[-1]); cols.append(PALETTE[k])
    txts.append(f'{share:.1f}%')

mean_rmse = float(np.mean([r.mean() for _, r in curves.values()]))
ax.axhline(mean_rmse, color=COLORS['ref_line'], linestyle='--', linewidth=0.9, alpha=0.55)
ax.text(24.6, mean_rmse, f'{mean_rmse:.0f}', fontsize=8.3, va='center',
        color=COLORS['ref_line'],
        bbox=dict(boxstyle='round,pad=0.18', facecolor='white', edgecolor='none',
                  alpha=0.85))

smart_labels(ax, xs, ys, txts, colors=cols, fontsize=8.2, fontweight='bold',
             offset=(9, 4), bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                                      edgecolor='none', alpha=0.85))

ax.set_xlabel('预报步长 (h)')
ax.set_ylabel('日照小时 RMSE (kW)')
ax.set_xticks(np.arange(2, 25, 2))
ax.set_xlim(0.4, 26.2)
declutter_axes(ax, grid=True, grid_axis='both')
ax.legend(frameon=False, labelspacing=0.32, handlelength=1.5, fontsize=9, loc='lower right')
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_forecast_decay.pdf')
