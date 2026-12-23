"""fig_q1_cost_compare — 分组柱状图（basic #1）：六种效率/终端口径下的购电费与节省额。

数据源：figures/derived_caliber_costs.json（prep_caliber_costs.py 从附件1 重算的 LP 结果，
        已与 problem_1_results.json 主口径逐元对断，偏差 0）
两组同单位（元）：① 全天购电费 ② 相对无储能基准的节省额。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, auto_legend, cn, declutter_axes,
                      load, save_fig, set_paper_placement)

D = load('derived_caliber_costs.json')
rows = D['calibers']
base = next(r for r in rows if r['name'] == '无储能基准')['cost_yuan']
names = [cn(r['name']).replace('（主口径）', '') for r in rows]
cost = np.array([r['cost_yuan'] for r in rows])
save = base - cost
main_i = next(i for i, r in enumerate(rows) if r['is_main'])
assert len(rows) == 6

groups = {'全天购电费': cost, '相对基准节省': save}
fig, ax = plt.subplots(figsize=(6.4, 3.65))
set_paper_placement(fig, 0.98)

x = np.arange(len(names))
w = 0.34
ax.axhspan(0, cost.max() * 1.20, alpha=0.03, color=PALETTE[0], zorder=0)

for i, (gname, vals) in enumerate(groups.items()):
    off = (i - len(groups) / 2 + 0.5) * w
    ax.bar(x + off + 0.02, vals, w, color=COLORS['grid'], alpha=0.3, zorder=1)
    ax.bar(x + off, vals, w, color=_lighten(PALETTE[i], 0.42),
           edgecolor=PALETTE[i], linewidth=1.3, label=gname, zorder=2)
    for j, v in enumerate(vals):
        star = (i == 0 and j == main_i)
        ax.text(x[j] + off, v + cost.max() * 0.018,
                f'{"★" if star else ""}{v:.0f}', ha='center', va='bottom',
                fontsize=7.6, fontweight='bold' if star else 'normal',
                color=PALETTE[i] if star else COLORS['text'],
                bbox=dict(boxstyle='round,pad=0.1', facecolor='white',
                          edgecolor='none', alpha=0.75) if star else None)

ax.axhline(base, color=COLORS['ref_line'], linestyle='--', linewidth=0.9, alpha=0.55)
ax.text(len(names) - 0.45, base + cost.max() * 0.02, f'{base:.0f} 元',
        fontsize=8.5, color=COLORS['ref_line'], ha='right', style='italic',
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white', edgecolor='none',
                  alpha=0.85))
rate = save[main_i] / base * 100
ax.text(0.015, 0.955, f'{rate:.1f}%', transform=ax.transAxes, fontsize=10,
        fontweight='bold', va='top', color=PALETTE[1],
        bbox=dict(boxstyle='round,pad=0.28', facecolor='white',
                  edgecolor=PALETTE[1], alpha=0.92, linewidth=0.8))

ax.set_xticks(x)
ax.set_xticklabels(names, fontsize=8.6, rotation=16, ha='right')
ax.set_ylabel('费用 (元)')
ax.set_ylim(0, cost.max() * 1.22)
declutter_axes(ax, grid=True, grid_axis='y')
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='upper center')
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_q1_cost_compare.pdf')
