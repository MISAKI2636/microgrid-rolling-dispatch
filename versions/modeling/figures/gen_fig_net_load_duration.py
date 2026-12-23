"""fig_net_load_duration — 折线图 + 渐变填充 + 极值标注（basic #3）：净负载持续曲线。

数据源：figures/derived_raw_arrays.npz
        平均日曲线 = a1_load_kw − a1_pv_kw（144 段，附件1）
        全年曲线   = a2_load_kw − a2_pv_kw（365×144 = 52560 段全量，附件2）
口径：横轴为「超过该功率的时长占比」，即降序排序后的经验分位；纵轴 kW。
校验：全年曲线前 1000 点与 problem_2_results.json 的 net_load_duration_a2 逐点一致；
      后者以「每段电量 kWh」存储（= kW×1/6 h），故对断时换算回 kW。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, auto_legend, declutter_axes, load,
                      load_npz, save_fig, set_paper_placement)

Z = load_npz('derived_raw_arrays.npz')
net_a1 = np.sort(Z['a1_load_kw'] - Z['a1_pv_kw'])[::-1]
net_a2 = np.sort((Z['a2_load_kw'] - Z['a2_pv_kw']).ravel())[::-1]
assert net_a2.size == 365 * 144, net_a2.size

ref = np.asarray(load('problem_2_results.json')['net_load_duration_a2']) / SEG_H
dev = float(np.abs(net_a2[:ref.size] - ref).max())
assert dev < 1e-9, dev

x_a1 = np.arange(1, net_a1.size + 1) / net_a1.size * 100
x_a2 = np.arange(1, net_a2.size + 1) / net_a2.size * 100

fig, ax = plt.subplots(figsize=(7.0, 4.1))
set_paper_placement(fig, 0.9)

for x, y, i, name in ((x_a2, net_a2, 0, '全年 365 天'), (x_a1, net_a1, 1, '平均日剖面')):
    for layer, al in enumerate([0.16, 0.09, 0.035]):
        ax.fill_between(x, np.minimum(y, 0), y * (1 - layer * 0.06),
                        alpha=al, color=PALETTE[i], linewidth=0)
    ax.plot(x, y, color=PALETTE[i], linewidth=2.3 if i == 0 else 1.7,
            label=name, zorder=3 + i)

ax.axhline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.9, alpha=0.75)
share_neg = float((net_a2 < 0).mean() * 100)
# 降序排列下零轴穿越点位于「正值时长占比」处，负值尾部占据其右侧的 share_neg
x_cross = 100.0 - share_neg
ax.axvline(x_cross, color=COLORS['highlight'], linestyle=':', linewidth=1.1, alpha=0.8)
# ⛔ 三处数值一律用 COLORS['text'] 落字：highlight/PALETTE[0] 在白底只有
#    3.91:1 / 2.87:1，达不到 4.5:1；配色仍由指引线与框边承担。
ax.annotate(f'零轴穿越 {x_cross:.1f}%\n负值尾部 {share_neg:.1f}%', xy=(x_cross, 0),
            xytext=(x_cross - 34, net_a2.max() * 0.42),
            fontweight='bold', color=COLORS['text'],
            arrowprops=dict(arrowstyle='->', color=COLORS['highlight'], lw=1.0),
            bbox=dict(boxstyle='round,pad=0.25', facecolor='white',
                      edgecolor=COLORS['highlight'], alpha=0.92, linewidth=0.7))

for y, i, xs in ((net_a2, 0, x_a2[0]), (net_a1, 1, x_a1[0])):
    ax.scatter([xs], [y[0]], s=110, marker='*', color=PALETTE[i],
               edgecolor='white', linewidth=1.6, zorder=6)
ax.annotate(f'{net_a2.max():.0f} kW', xy=(0.3, net_a2.max()),
            xytext=(6, net_a2.max() * 1.09),
            fontweight='bold', color=COLORS['text'],
            arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=1.0),
            bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                      edgecolor=PALETTE[0], alpha=0.92, linewidth=0.7))
ax.annotate(f'{net_a2.min():.0f} kW', xy=(100, net_a2.min()),
            xytext=(72, net_a2.min() + abs(net_a2.max()) * 0.20),
            fontweight='bold', color=COLORS['text'],
            arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=1.0),
            bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                      edgecolor=PALETTE[0], alpha=0.92, linewidth=0.7))

ax.set_xlabel('时长占比 (%)')
ax.set_ylabel('净负载功率 (kW)')
ax.set_xlim(0, 100)
ax.set_ylim(net_a2.min() * 1.10, net_a2.max() * 1.18)
ax.set_xticks(np.arange(0, 101, 20))
print(f'[stat] a2_max={net_a2.max():.1f} a2_min={net_a2.min():.1f} '
      f'a1_max={net_a1.max():.1f} share_neg={share_neg:.3f}% n={net_a2.size}')
declutter_axes(ax, grid=True, grid_axis='both')
ax.legend(frameon=False, labelspacing=0.35, handlelength=1.6, fontsize=9, loc='lower left')
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_net_load_duration.pdf')
