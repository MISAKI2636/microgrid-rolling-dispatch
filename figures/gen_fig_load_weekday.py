"""fig_load_weekday — 多面板子图（basic #12）：附件2 小区负载的星期结构。

数据源：figures/derived_raw_arrays.npz 的 a2_load_kw (365×144)、dow、theta
        以及 figures/problem_2_results.json 的 load_mean_high_kw / load_mean_low_kw（对断用）
面板：(a) 七个星期的日均负载曲线 (b) 高/低负载型均值 + 分位带
      (c) 日电量按星期的箱线分布      (d) 全年日电量时序（按型着色）
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, SEG_H, _lighten, consolidate_shared_legends,
                      declutter_axes, hour_ticks, load, load_npz, panel, save_fig,
                      set_paper_placement, uncertainty_band)

Z = load_npz('derived_raw_arrays.npz')
L = Z['a2_load_kw']
dow, theta = Z['dow'], Z['theta']
assert L.shape == (365, 144)
daily_kwh = L.sum(1) * SEG_H

R2 = load('problem_2_results.json')
assert np.abs(L[theta == 0].mean(0) - np.asarray(R2['load_mean_high_kw'])).max() < 1e-6
assert np.abs(L[theta == 1].mean(0) - np.asarray(R2['load_mean_low_kw'])).max() < 1e-6

WD = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
pos, hlab = hour_ticks(6)
fig, axes = plt.subplots(2, 2, figsize=(5.7, 4.7))
set_paper_placement(fig, 0.88)

ax = axes[0, 0]
for d in range(7):
    m = L[dow == d].mean(0)
    lo = d in (4, 5)
    ax.plot(np.arange(144), m, color=PALETTE[d % len(PALETTE)],
            linewidth=2.0 if lo else 1.1, alpha=1.0 if lo else 0.62, label=WD[d])
ax.set_xticks(pos)
ax.set_xticklabels(hlab, fontsize=8)
ax.set_xlim(0, 143)
ax.set_ylabel('平均负载 (kW)', fontsize=9.5)
ax.legend(frameon=False, labelspacing=0.22, handlelength=1.2, fontsize=7, ncol=2)
declutter_axes(ax, grid=True, grid_axis='y')

ax = axes[0, 1]
for i, (m, name) in enumerate(((theta == 0, '高负载型'), (theta == 1, '低负载型'))):
    sub = L[m]
    mu = sub.mean(0)
    q1, q3 = np.percentile(sub, [10, 90], axis=0)
    uncertainty_band(ax, np.arange(144), q1, q3, color=PALETTE[i], alpha=0.15)
    ax.plot(np.arange(144), mu, color=PALETTE[i], linewidth=1.9,
            label=f'{name} ({int(m.sum())} 天)')
ax.set_xticks(pos)
ax.set_xticklabels(hlab, fontsize=8)
ax.set_xlim(0, 143)
ax.set_ylabel('负载 (kW)', fontsize=9.5)
ax.legend(frameon=False, labelspacing=0.25, handlelength=1.3, fontsize=7.5)
declutter_axes(ax, grid=True, grid_axis='y')

ax = axes[1, 0]
data = [daily_kwh[dow == d] for d in range(7)]
vp = ax.violinplot(data, positions=np.arange(7), widths=0.82, showextrema=False,
                   showmedians=False)
for d, body in enumerate(vp['bodies']):
    ci = 1 if d in (4, 5) else 0
    body.set(facecolor=_lighten(PALETTE[ci], 0.62), edgecolor=PALETTE[ci],
             linewidth=0.7, alpha=0.5)
bp = ax.boxplot(data, positions=np.arange(7), widths=0.24,   # rain cloud: violin+box+strip
                patch_artist=True,
                showfliers=False, medianprops=dict(color=COLORS['text'], linewidth=1.1),
                whiskerprops=dict(color=COLORS['ref_line'], linewidth=0.8),
                capprops=dict(color=COLORS['ref_line'], linewidth=0.8))
for d, box in enumerate(bp['boxes']):
    ci = 1 if d in (4, 5) else 0
    box.set(facecolor=_lighten(PALETTE[ci], 0.3), edgecolor=PALETTE[ci], linewidth=1.0)
# 散点横向铺开用黄金比低差异序列（确定性，不引入随机源，重跑逐点一致）
for d, v in enumerate(data):
    ci = 1 if d in (4, 5) else 0
    off = ((np.arange(v.size) * 0.6180339887) % 1.0 - 0.5) * 0.11
    ax.scatter(d + 0.30 + off, v, s=2.6, alpha=0.42,
               color=PALETTE[ci], edgecolor='none', zorder=4)
ax.set_xticks(np.arange(7))
ax.set_xticklabels(WD, fontsize=8)
ax.set_ylabel('日电量 (kWh)', fontsize=9.5)
declutter_axes(ax, grid=True, grid_axis='y')

ax = axes[1, 1]
for i, (m, name) in enumerate(((theta == 0, '高负载型'), (theta == 1, '低负载型'))):
    idx = np.where(m)[0]
    ax.scatter(idx + 1, daily_kwh[idx], s=7, alpha=0.55, color=PALETTE[i],
               edgecolor='none', label=name)
    ax.axhline(daily_kwh[m].mean(), color=PALETTE[i], linestyle='--',
               linewidth=1.0, alpha=0.85)
ratio = daily_kwh[theta == 1].mean() / daily_kwh[theta == 0].mean()
ax.text(0.03, 0.06, f'{ratio:.3f}', transform=ax.transAxes, fontsize=9,
        fontweight='bold', color=COLORS['text'],
        bbox=dict(boxstyle='round,pad=0.24', facecolor='white',
                  edgecolor=COLORS['grid'], alpha=0.92, linewidth=0.7))
ax.set_xlim(0, 366)
ax.set_xticks([1, 92, 183, 274, 365])
ax.set_xlabel('日序 (天)', fontsize=9.5)
ax.set_ylabel('日电量 (kWh)', fontsize=9.5)
ax.legend(frameon=False, labelspacing=0.25, handlelength=1.0, fontsize=7.5, loc='upper right')
declutter_axes(ax, grid=True, grid_axis='y')

for i, a in enumerate(axes.flat):
    panel(a, f'({chr(97 + i)})')
    a.tick_params(labelsize=8)
consolidate_shared_legends(fig, axes)
fig.tight_layout(pad=0.5)
save_fig(fig, 'figures/fig_load_weekday.pdf')
