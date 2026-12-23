"""fig_price_heatmap — 时空热力图（competition #18）：附件4 全年分时电价的月×时结构。

数据源：figures/derived_raw_arrays.npz 的 a4_price (365×144)，即 user_data/附件4.xlsx Sheet1 全量
聚合：行 = 12 个月，列 = 24 个整点小时；单元格 = 该月该小时全部 10 分钟段电价的均值 元/kWh。
      288 个单元格远超逐格标注的可读上限，只保留色阶 + 极值格标注（数值全表见 TABLE）。
引擎：pcolormesh —— PDF 里每格是矢量 QuadMesh（非栅格 imshow），缩放不糊、可被对比度闸检出。
校验：全矩阵 min/max/mean 与 problem_4_results.json 的 q4_price_structure.a4 对断。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, declutter_axes, load, load_npz, save_fig,
                      set_paper_placement)

Z = load_npz('derived_raw_arrays.npz')
P = Z['a4_price']
dates = Z['dates_str']
assert P.shape == (365, 144)

a4 = load('problem_4_results.json')['q4_price_structure']['a4']
assert abs(float(P.min()) - a4['min']) < 1e-9
assert abs(float(P.max()) - a4['max']) < 1e-9
assert abs(float(P.mean()) - a4['mean']) < 1e-9

month = np.array([int(s[5:7]) for s in dates])
hourly = P.reshape(365, 24, 6).mean(2)
grid = np.vstack([hourly[month == m].mean(0) for m in range(1, 13)])
assert grid.shape == (12, 24)

fig, ax = plt.subplots(figsize=(6.4, 3.4), layout='constrained')
set_paper_placement(fig, 1.0)

mesh = ax.pcolormesh(np.arange(25) - 0.5, np.arange(13) - 0.5, grid,
                     cmap='coolwarm', shading='flat', edgecolors='white',
                     linewidth=0.3)
ax.invert_yaxis()
ax.set_xticks(np.arange(24))
ax.set_xticklabels([f'{h}' for h in range(1, 25)])
ax.set_yticks(np.arange(12))
ax.set_yticklabels([f'{m}月' for m in range(1, 13)])
cbar = fig.colorbar(mesh, ax=ax, pad=0.02, aspect=26)
cbar.set_label('平均电价 (元/kWh)', fontsize=8.5)
cbar.ax.tick_params(labelsize=7.5, length=0)
cbar.outline.set_linewidth(0)
ax.set_xlabel('小时（区间右端点）')
ax.set_ylabel('月份')
ax.tick_params(labelsize=8, length=0)
declutter_axes(ax, grid=False)
for sp in ax.spines.values():
    sp.set_visible(False)

k_hi = np.unravel_index(int(np.argmax(grid)), grid.shape)
k_lo = np.unravel_index(int(np.argmin(grid)), grid.shape)
for (r, c), col in ((k_hi, COLORS['up']), (k_lo, COLORS['down'])):
    ax.add_patch(plt.Rectangle((c - 0.5, r - 0.5), 1, 1, fill=False,
                               edgecolor=col, linewidth=1.9, zorder=6))
    # ⛔ 极值数字用 COLORS['text'] + 不透明白底：半透明底会让深色格透上来，
    #    实测把 up/down 色的对比度压到 4.0~4.1:1（闸门要求 4.5:1）。
    ax.text(c, r, f'{grid[r, c]:.2f}', ha='center', va='center',
            fontweight='bold', color=COLORS['text'], zorder=7,
            bbox=dict(boxstyle='round,pad=0.12', facecolor='white',
                      edgecolor=col, linewidth=0.6))
ax.text(1.0, 1.045, f'峰谷比 {a4["peak_valley_ratio"]:.1f}', transform=ax.transAxes,
        ha='right', va='bottom', fontweight='bold', color=COLORS['text'],
        bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                  edgecolor=PALETTE[2], linewidth=0.7))

save_fig(fig, 'figures/fig_price_heatmap.pdf')
