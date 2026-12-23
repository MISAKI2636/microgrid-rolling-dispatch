"""fig_typical_day — 双轴图（basic #10）：附件1 平均日的净负载柱 + 电价折线。

数据源：figures/derived_raw_arrays.npz 的 a1_load_kw / a1_pv_kw / a1_price
        （由 prep_raw_arrays.py 从 user_data/附件1.xlsx Sheet1 144 行原样读出）
口径：柱 = 逐小时净负载电量 Σ(L−P)·1/6 kWh；线 = 144 段电价原始分辨率 元/kWh。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, _lighten, auto_legend,
                      declutter_axes, load_npz, save_fig, set_paper_placement)

Z = load_npz('derived_raw_arrays.npz')
load_kw, pv_kw, price = Z['a1_load_kw'], Z['a1_pv_kw'], Z['a1_price']
T = len(price)
assert T == 144 and load_kw.shape == pv_kw.shape == (144,)

net_kwh = (load_kw - pv_kw) * SEG_H
hour_net = net_kwh.reshape(24, 6).sum(1)
hour_pv = (pv_kw * SEG_H).reshape(24, 6).sum(1)
hours = np.arange(24)
seg_x = (np.arange(T) + 1) / 6.0            # 段右端点小时数，与题面时间戳口径一致

fig, ax1 = plt.subplots(figsize=(7.2, 4.0))
set_paper_placement(fig, 0.92)
ax2 = ax1.twinx()

ax1.bar(hours + 0.5 + 0.03, hour_net, width=0.78, color=COLORS['grid'],
        alpha=0.35, zorder=1)
ax1.bar(hours + 0.5, hour_net, width=0.78, color=_lighten(PALETTE[0], 0.45),
        edgecolor=PALETTE[0], linewidth=1.1, label='净负载电量', zorder=2)
ax1.plot(hours + 0.5, hour_pv, 's-', color=PALETTE[1], linewidth=1.6,
         markersize=4, markeredgecolor='white', markeredgewidth=0.8,
         label='光伏发电量', zorder=4)
ax1.fill_between(hours + 0.5, 0, hour_pv, color=PALETTE[1], alpha=0.10,
                 linewidth=0, zorder=1)
ax1.axhline(0, color=COLORS['ref_line'], linewidth=0.8, alpha=0.7, zorder=3)

ax2.plot(seg_x, price, color=PALETTE[2], linewidth=1.9, label='分时电价', zorder=5)
for layer, al in enumerate([0.12, 0.06, 0.025]):
    ax2.fill_between(seg_x, price.min() - 0.05 + layer * 0.01,
                     price - layer * 0.01, alpha=al, color=PALETTE[2], linewidth=0)

k_hi = int(np.argmax(price))
ax2.scatter(seg_x[k_hi], price[k_hi], s=90, color=PALETTE[2], edgecolor='white',
            linewidth=1.8, zorder=6)
# ⛔ 两处标注框必须不透明：alpha=0.92 时底下的渐变填充会透上来，
#    文字外框内主色占比掉到 0.49，终检判「背景复杂、对比度需人工复核」。
ax2.annotate(f'{price[k_hi]:.4f} 元/kWh', xy=(seg_x[k_hi], price[k_hi]),
             xytext=(seg_x[k_hi] - 6.5, price[k_hi] + 0.02),
             fontweight='bold', color=COLORS['text'],
             arrowprops=dict(arrowstyle='->', color=PALETTE[2], lw=1.0),
             bbox=dict(boxstyle='round,pad=0.25', facecolor='white',
                       edgecolor=PALETTE[2], linewidth=0.7))
k_neg = int(np.argmin(hour_net))
# twinx 把 ax2 叠在 ax1 之上，画在 ax1 上的白底框会被 ax2 的渐变带染色（实测底色
# 变成 (245,216,209)）。故此标注挂到 ax2 上、仍用 ax1 的数据坐标定位。
ax2.annotate(f'{hour_net[k_neg]:.0f} kWh', xy=(k_neg + 0.5, hour_net[k_neg]),
             xycoords=ax1.transData,
             xytext=(k_neg + 2.2, hour_net[k_neg] - 1400),
             textcoords=ax1.transData,
             color=COLORS['text'], zorder=7,
             arrowprops=dict(arrowstyle='->', color=PALETTE[0], lw=1.0),
             bbox=dict(boxstyle='round,pad=0.25', facecolor='white',
                       edgecolor=PALETTE[0], linewidth=0.7))

ax1.set_xlabel('时刻 (h)')
ax1.set_ylabel('逐小时电量 (kWh)', color=PALETTE[0])
ax2.set_ylabel('电价 (元/kWh)', color=PALETTE[2])
ax1.tick_params(axis='y', labelcolor=PALETTE[0])
ax2.tick_params(axis='y', labelcolor=PALETTE[2])
ax1.set_xticks(np.arange(0, 25, 3))
ax1.set_xlim(0, 24)
ax2.set_ylim(price.min() - 0.06, price.max() + 0.10)
declutter_axes(ax1, grid=True, grid_axis='y')
ax1.spines['top'].set_visible(False)
ax2.spines['top'].set_visible(False)

h1, l1 = ax1.get_legend_handles_labels()
h2, l2 = ax2.get_legend_handles_labels()
ax1.legend(h1 + h2, l1 + l2, frameon=False, labelspacing=0.35,
           handlelength=1.6, fontsize=9, loc='upper left')
auto_legend(ax1)
fig.tight_layout()
save_fig(fig, 'figures/fig_typical_day.pdf')
