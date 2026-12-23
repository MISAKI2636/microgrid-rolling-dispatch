"""fig_load_calendar — 日历热图（advanced #28）：附件2 日负载电量的 7×54 年历格。

数据源：figures/derived_raw_arrays.npz 的 a2_load_kw (365×144) → 日电量 = Σ·(1/6) kWh
        日期/星期取自同一 npz 的 dates_str / dow（2025-01-01 为周三，dow=2）
标注：日电量 top 1% 的异常日用高亮色描边。
"""
from datetime import date

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, _lighten, declutter_axes, load,
                      load_npz, save_fig, set_paper_placement)

Z = load_npz('derived_raw_arrays.npz')
daily = Z['a2_load_kw'].sum(1) * SEG_H
dates = [date(*map(int, s.split('-'))) for s in Z['dates_str']]
dow = Z['dow']
assert len(daily) == 365 and dow[0] == 2

ref = np.asarray(load('problem_2_results.json')['load_daily_kwh_year'])
assert np.abs(daily - ref).max() < 1e-6

grid = np.full((7, 54), np.nan)
month_starts = []
for i, d in enumerate(dates):
    wk = int(d.strftime('%W'))
    grid[d.weekday(), wk] = daily[i]
    if d.day == 1:
        month_starts.append((d.month, wk))

base = PALETTE[0]
cmap = LinearSegmentedColormap.from_list(
    'cal', [_lighten(base, 0.93), _lighten(base, 0.55), _lighten(base, 0.2), base], N=192)

fig, ax = plt.subplots(figsize=(6.4, 2.4))
set_paper_placement(fig, 1.0)
im = ax.imshow(grid, aspect='equal', cmap=cmap,
               vmin=np.nanpercentile(grid, 2), vmax=np.nanpercentile(grid, 98))

months = ['1月', '2月', '3月', '4月', '5月', '6月',
          '7月', '8月', '9月', '10月', '11月', '12月']
# ⛔ 月份标签必须走顶轴刻度而非 ax.text(y=-1.25)：格子只有约 7pt 高，
#    保存钩子把字号抬到 10pt 后手工放的文字会压在热图格上、对比度不达标。
for _m, wk in month_starts:
    ax.axvline(wk - 0.5, color=COLORS['grid'], linewidth=0.8, alpha=0.6)
ax.set_xticks([wk for _m, wk in month_starts])
ax.set_xticklabels([months[m - 1] for m, _wk in month_starts])
ax.xaxis.set_ticks_position('top')
ax.tick_params(axis='x', length=0, pad=2)

thr = np.nanpercentile(daily, 99)
n_out = 0
for i, d in enumerate(dates):
    if daily[i] > thr:
        ax.add_patch(Rectangle((int(d.strftime('%W')) - 0.46, d.weekday() - 0.46),
                               0.92, 0.92, fill=False, edgecolor=COLORS['highlight'],
                               linewidth=1.25, zorder=5))
        n_out += 1

ax.set_yticks([0, 2, 4, 6])
ax.set_yticklabels(['周一', '周三', '周五', '周日'])
ax.tick_params(axis='y', length=0)
for sp in ax.spines.values():
    sp.set_visible(False)
declutter_axes(ax, grid=False)

cbar = fig.colorbar(im, ax=ax, orientation='horizontal', shrink=0.34,
                    pad=0.22, aspect=28)
cbar.set_label('日负载电量 (kWh)')
cbar.ax.tick_params(length=0)
cbar.outline.set_linewidth(0)

print(f'[stat] n_out={n_out} thr={thr:.2f} min={daily.min():.2f} '
      f'max={daily.max():.2f} mean={daily.mean():.2f}')
fig.text(0.985, 0.055, f'{n_out} 天 > {thr:.0f} kWh', ha='right',
         va='bottom', color=COLORS['text'],
         bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                   edgecolor=COLORS['highlight'], alpha=0.9, linewidth=0.7))

fig.tight_layout()
save_fig(fig, 'figures/fig_load_calendar.pdf')
