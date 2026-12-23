"""fig_voi_bar — 分组柱状图（basic #1）：四种预报节点策略的留出集集总成本对照。

数据源：figures/problem_3_results.json 的 q3_voi_subsets
        （四个节点子集，各含 total_cost_yuan / adjust_cost_yuan / emergency_kwh / rel_worse）
两组同单位（万元）：① 相对「仅0:00」基准的总节约额 ② 为此付出的调整购电费。
      净收益 = ① − ② 用折线叠加；全四节点为最优档，柱顶加 ★。
      显示单位换算 1 万元 = 1e4 元，仅改坐标与标签口径，原始数值不变。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, auto_legend, cn, declutter_axes,
                      load, save_fig, set_paper_placement)

R = load('problem_3_results.json')
rows = R['q3_voi_subsets']
assert len(rows) == 4
base = next(r for r in rows if r['subset'] == [])['total_cost_yuan']
names = [cn(r['label']) for r in rows]
saving = np.array([base - r['total_cost_yuan'] for r in rows])
adjust = np.array([r['adjust_cost_yuan'] for r in rows])
best = int(np.argmin([r['total_cost_yuan'] for r in rows]))
assert abs(rows[best]['total_cost_yuan'] - R['q3_total_cost_yuan']) < 1e-6
assert abs(saving[best] - R['q3_saving_vs_q2_yuan']) < 1e-6

x = np.arange(len(names))
w = 0.34
# ⛔ 柱顶数值用「万元」而非「元」：六位数字在 0.34 柱宽下与相邻柱标签相撞，
#    换算只改显示单位（轴标签同步标万元），不改任何原始数值。
WAN = 1e4
groups = {'相对基准节约': saving / WAN, '调整购电费': adjust / WAN}
top = max(saving.max(), adjust.max()) / WAN

fig, ax = plt.subplots(figsize=(7.2, 4.2))
set_paper_placement(fig, 0.92)

for i, (gname, vals) in enumerate(groups.items()):
    off = (i - len(groups) / 2 + 0.5) * w
    ax.bar(x + off, vals, w, color=_lighten(PALETTE[i], 0.42),
           edgecolor=PALETTE[i], linewidth=1.3, label=gname, zorder=2)
    for j, v in enumerate(vals):
        star = (i == 0 and j == best)
        ax.text(x[j] + off, v + top * 0.017, f'{"★" if star else ""}{v:.2f}',
                ha='center', va='bottom',
                fontweight='bold' if star else 'normal',
                color=PALETTE[i] if star else COLORS['text'],
                bbox=dict(boxstyle='round,pad=0.1', facecolor='white',
                          edgecolor='none', alpha=0.75) if star else None)

net = (saving - adjust) / WAN
ax.plot(x, net, 'D--', color=PALETTE[2], linewidth=1.5, markersize=5,
        markeredgecolor='white', markeredgewidth=0.9, label='净收益', zorder=5)
ax.text(0.015, 0.955, f'节约 {R["q3_saving_vs_q2_rate"] * 100:.2f}%',
        transform=ax.transAxes, fontweight='bold', va='top',
        color=PALETTE[1],
        bbox=dict(boxstyle='round,pad=0.26', facecolor='white',
                  edgecolor=PALETTE[1], alpha=0.92, linewidth=0.8))

ax.set_xticks(x)
ax.set_xticklabels(names, rotation=20, ha='right')
ax.set_ylabel('费用 (万元)')
ax.set_ylim(0, top * 1.28)
declutter_axes(ax, grid=True, grid_axis='y')
ax.legend(frameon=False, labelspacing=0.32, handlelength=1.5,
          loc='upper center', ncol=3)
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_voi_bar.pdf')
