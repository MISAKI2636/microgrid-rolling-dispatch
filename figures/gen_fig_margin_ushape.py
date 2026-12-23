"""fig_margin_ushape — 双轴图（basic #10）：备用裕度 ρ 扫描的 U 形代价曲线。

数据源：figures/sensitivity_results.json 的 sens_rho_sweep（10 档 ρ，λ=0 口径，
        标定窗 2025-01-01..01-31），字段 rho_kwh / total_cost_yuan / emergency_kwh
        与 figures/problem_2_results.json 的 q2_rho_kwh（采用值）做一致性核对。
柱 = 紧急购电量 kWh（右轴），线 = 合计费用 万元（左轴），最优档高亮。
      左轴按 1 万元 = 1e4 元换算，仅改显示口径；原始数值与断言仍用元。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, auto_legend, declutter_axes, load,
                      save_fig, set_paper_placement)

S = load('sensitivity_results.json')
rows = sorted(S['sens_rho_sweep'], key=lambda r: r['rho_kwh'])
rho = np.array([r['rho_kwh'] for r in rows])
total = np.array([r['total_cost_yuan'] for r in rows])
emer = np.array([r['emergency_kwh'] for r in rows])
best = int(np.argmin(total))
assert rows[best]['is_best'] is True
assert rho[best] == load('problem_2_results.json')['q2_rho_kwh']

x = np.arange(len(rho))
# ⛔ 左轴改「万元」：原样落 1.6e6 元会让 matplotlib 单独渲染一个 "1e6" 偏移
#    文本，它继承 tick 的 PALETTE[0]（白底 2.87:1），对比度闸门必挂。
WAN = 1e4
tw = total / WAN
span = tw.max() - tw.min()
fig, ax1 = plt.subplots(figsize=(7.0, 4.1))
set_paper_placement(fig, 0.9)
ax2 = ax1.twinx()

ax2.bar(x + 0.03, emer, width=0.56, color=COLORS['grid'], alpha=0.32, zorder=1)
ax2.bar(x, emer, width=0.56, color=_lighten(PALETTE[1], 0.48),
        edgecolor=PALETTE[1], linewidth=1.15, label='紧急购电量', zorder=2)

ax1.plot(x, tw, 'o-', color=PALETTE[0], linewidth=2.2, markersize=6,
         markeredgecolor='white', markeredgewidth=1.1, label='合计费用', zorder=5)
for layer, al in enumerate([0.14, 0.075, 0.03]):
    ax1.fill_between(x, tw.min() - span * 0.55 + layer * span * 0.02,
                     tw - layer * span * 0.02, alpha=al, color=PALETTE[0],
                     linewidth=0)

ax1.scatter(x[best], tw[best], s=150, color=PALETTE[0], edgecolor='white',
            linewidth=2.2, zorder=6)
print(f'[stat] best_rho={rho[best]:.0f} best_total={total[best]:.2f} '
      f'worst_rho={rho[int(np.argmax(total))]:.0f} n={len(rho)}')
ax1.text(0.55, 0.62, f'{rho[best]:.0f} kWh / {tw[best]:.2f} 万元',
         transform=ax1.transAxes, ha='left', va='center',
         fontweight='bold', color=COLORS['text'], zorder=7,
         bbox=dict(boxstyle='round,pad=0.26', facecolor='white',
                   edgecolor=PALETTE[0], alpha=0.93, linewidth=0.8))
worst = int(np.argmax(total))
ax1.annotate(f'+{(total[worst] / total[best] - 1) * 100:.2f}%',
             xy=(x[worst], tw[worst]),
             xytext=(x[worst] - 1.3, tw[worst] + span * 0.06),
             color=COLORS['text'], ha='right',
             arrowprops=dict(arrowstyle='->', color=COLORS['highlight'], lw=1.0),
             bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                       edgecolor=COLORS['highlight'], alpha=0.9, linewidth=0.7))
ax1.axhline(tw[best], color=COLORS['ref_line'], linestyle='--',
            linewidth=0.85, alpha=0.6)

ax1.set_xlabel('备用裕度 $\\rho$ (kWh)')
ax1.set_ylabel('合计费用 (万元)', color=PALETTE[0])
ax2.set_ylabel('紧急购电量 (kWh)', color=PALETTE[1])
ax1.tick_params(axis='y', labelcolor=COLORS['text'])
ax2.tick_params(axis='y', labelcolor=COLORS['text'])
ax1.set_xticks(x)
ax1.set_xticklabels([f'{v:.0f}' for v in rho])
ax1.set_ylim(tw.min() - span * 0.14, tw.max() + span * 0.30)
ax2.set_ylim(0, emer.max() * 1.55)
declutter_axes(ax1, grid=True, grid_axis='y')
ax2.spines['top'].set_visible(False)

h1, l1 = ax1.get_legend_handles_labels()
h2, l2 = ax2.get_legend_handles_labels()
ax1.legend(h1 + h2, l1 + l2, frameon=False, labelspacing=0.35, handlelength=1.6,
           loc='upper center')
auto_legend(ax1)
fig.tight_layout()
save_fig(fig, 'figures/fig_margin_ushape.pdf')
