"""fig_q1_schedule — 堆叠面积图（basic #8）：问题1 最优解的供电构成。

数据源：figures/problem_1_results.json 的 g_kwh / pv_kwh / u_kwh / c_kwh / load_kwh / price
口径：堆叠三项为「购电 + 光伏自用 + 放电」，其和 = 负载 + 充电（母线侧口径）。
      光伏自用 = pv − 弃光，问题1 弃光实测为 0，故此处等于全部光伏。
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, auto_legend, declutter_axes, hour_ticks,
                      load, save_fig, set_paper_placement)

R = load('problem_1_results.json')
g = np.asarray(R['g_kwh'])
pv = np.asarray(R['pv_kwh'])
u = np.asarray(R['u_kwh'])
c = np.asarray(R['c_kwh'])
dem = np.asarray(R['load_kwh'])
price = np.asarray(R['price'])
T = len(g)
assert T == 144

# 母线平衡（HC-01）：g + pv + u = load + c，逐段核对后再画
assert np.abs((g + pv + u) - (dem + c)).max() < 1e-6
pv_used = pv                                  # 弃光为 0，见 validation.curtail_zero
x = np.arange(T)

fig, ax = plt.subplots(figsize=(6.4, 3.65))
set_paper_placement(fig, 0.98)

stack = [('电网购电', g), ('光伏自用', pv_used), ('储能放电', u)]
cum = np.zeros(T)
for i, (name, v) in enumerate(stack):
    for layer, al in enumerate([0.38, 0.22, 0.11]):
        ax.fill_between(x, cum + layer * 1.0, cum + v - layer * 1.0,
                        alpha=al, color=PALETTE[i], linewidth=0, step='mid')
    ax.step(x, cum + v, where='mid', color=PALETTE[i], linewidth=1.3,
            alpha=0.85, label=name)
    cum = cum + v

ax.step(x, dem, where='mid', color=COLORS['text'], linewidth=1.7,
        linestyle='--', label='小区负载', zorder=5)
ax.step(x, dem + c, where='mid', color=PALETTE[3], linewidth=1.2,
        linestyle=':', label='负载+充电', zorder=4)

# 谷/峰价带作为事件标记（阈值取电价的 25%/75% 分位），图例代理避免额外图内文字
q_lo, q_hi = np.percentile(price, [25, 75])
proxies = []
for mask, col, lab in ((price <= q_lo, PALETTE[1], '低价段'),
                       (price >= q_hi, PALETTE[2], '高价段')):
    ax.fill_between(x, 0, cum.max() * 1.12, where=mask, step='mid',
                    color=col, alpha=0.055, linewidth=0, zorder=0)
    proxies.append(Patch(facecolor=col, alpha=0.22, linewidth=0, label=lab))

print(f'[stat] g={g.sum():.2f} pv={pv.sum():.2f} u={u.sum():.2f} c={c.sum():.2f} '
      f'load={dem.sum():.2f} q_lo={q_lo:.4f} q_hi={q_hi:.4f}')
for v, i, yf in ((g, 0, 0.86), (u, 2, 0.77)):
    ax.text(0.985, yf, f'{v.sum():.0f} kWh', transform=ax.transAxes, ha='right',
            va='center', fontsize=8.5, fontweight='bold', color=PALETTE[i], zorder=7,
            bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                      edgecolor=PALETTE[i], alpha=0.9, linewidth=0.7))

pos, lab = hour_ticks(4)
ax.set_xticks(pos)
ax.set_xticklabels(lab)
ax.set_xlim(0, T - 1)
ax.set_ylim(0, cum.max() * 1.14)
ax.set_xlabel('时刻')
ax.set_ylabel('分段电量 (kWh)')
declutter_axes(ax, grid=True, grid_axis='y')
h, l = ax.get_legend_handles_labels()
ax.legend(h + proxies, l + [p.get_label() for p in proxies], frameon=False,
          labelspacing=0.32, handlelength=1.5, fontsize=8.5, loc='upper left', ncol=2)
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_q1_schedule.pdf')
