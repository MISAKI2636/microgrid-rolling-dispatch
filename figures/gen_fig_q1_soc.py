"""fig_q1_soc — 折线图 + 参考线（basic #3）：问题1 储电量轨迹与上下界。

数据源：figures/problem_1_results.json 的 soc_kwh / c_kwh / u_kwh / price
参考线：S_min=1200、S_max=10800、S_0=6000（题面给定，_figbase 常量）。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, ETA, PALETTE, S_MAX, S_MIN, auto_legend,
                      declutter_axes, hour_ticks, load, save_fig,
                      set_paper_placement)

R = load('problem_1_results.json')
soc = np.asarray(R['soc_kwh'])
c = np.asarray(R['c_kwh'])
u = np.asarray(R['u_kwh'])
price = np.asarray(R['price'])
T = len(soc)
assert T == 144
S0 = float(R['q1_soc_end_kwh'])

# 递推自洽（HC-06）：S_t = S_{t-1} + η c_t − u_t/η
rec = S0 + np.cumsum(ETA * c - u / ETA)
assert np.abs(rec - soc).max() < 1e-6

x = np.arange(T)
fig, ax = plt.subplots(figsize=(7.2, 4.0))
set_paper_placement(fig, 0.92)

ax.axhspan(S_MIN, S_MAX, color=PALETTE[0], alpha=0.035, zorder=0)
for y, lab in ((S_MAX, f'{S_MAX:.0f}'), (S_MIN, f'{S_MIN:.0f}')):
    ax.axhline(y, color=COLORS['ref_line'], linestyle='--', linewidth=1.0, alpha=0.8)
    ax.text(T - 1.5, y + (240 if y == S_MIN else -240), lab,
            ha='right', va='bottom' if y == S_MIN else 'top',
            color=COLORS['ref_line'],
            bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                      edgecolor='none', alpha=0.85))
ax.axhline(S0, color=COLORS['highlight'], linestyle=':', linewidth=1.0, alpha=0.8)
ax.text(1.5, S0 + 200, f'{S0:.0f}', color=COLORS['highlight'],
        bbox=dict(boxstyle='round,pad=0.2', facecolor='white', edgecolor='none',
                  alpha=0.85))

chg = c > 1e-9
dis = u > 1e-9
ax.fill_between(x, S_MIN, soc, where=chg, step='mid', color=PALETTE[1],
                alpha=0.10, linewidth=0, label='充电段')
ax.fill_between(x, S_MIN, soc, where=dis, step='mid', color=PALETTE[2],
                alpha=0.10, linewidth=0, label='放电段')
ax.plot(x, soc, color=PALETTE[0], linewidth=2.4, label='储电量', zorder=4)

# 极值恰好落在上下界（soc.max()==S_MAX、soc.min()==S_MIN，脚本内断言），
# 数值已由上面两条界线的标签给出，故只打标记不再重复标数值。
assert abs(soc.max() - S_MAX) < 1e-6 and abs(soc.min() - S_MIN) < 1e-6
for f in (np.argmax, np.argmin):
    k = int(f(soc))
    ax.scatter(x[k], soc[k], s=130, marker='*', color=COLORS['highlight'],
               edgecolor='white', linewidth=1.7, zorder=6,
               label='触界时刻' if f is np.argmax else None)

pos, lab = hour_ticks(4)
ax.set_xticks(pos)
ax.set_xticklabels(lab)
ax.set_xlim(0, T - 1)
ax.set_ylim(S_MIN - 900, S_MAX + 900)
ax.set_xlabel('时刻')
ax.set_ylabel('储电量 (kWh)')
declutter_axes(ax, grid=True, grid_axis='y')
ax.legend(frameon=False, labelspacing=0.32, handlelength=1.5,
          loc='lower center', ncol=4)
auto_legend(ax)
fig.tight_layout()
save_fig(fig, 'figures/fig_q1_soc.pdf')
