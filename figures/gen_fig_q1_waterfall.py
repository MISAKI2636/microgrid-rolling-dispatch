"""fig_q1_waterfall — 瀑布图（competition #20）：问题1 购电费从无储能基准到最优的分解。

数据源：figures/problem_1_results.json 的 price / net_load_kwh / c_kwh / u_kwh / g_kwh
分解恒等式（脚本内断言闭合，偏差 0）：
    Σπ(L−P)⁺  +  Σπ·min(L−P,0)  +  Σπc  −  Σπu  =  Σπg
    无储能基准      余电顶掉购电      谷段充电   峰段放电抵扣   最优购电费
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, declutter_axes, load, save_fig,
                      set_paper_placement)

R = load('problem_1_results.json')
pi = np.asarray(R['price'])
net = np.asarray(R['net_load_kwh'])
c = np.asarray(R['c_kwh'])
u = np.asarray(R['u_kwh'])
g = np.asarray(R['g_kwh'])

base = float(pi @ np.maximum(net, 0))
t_surplus = float(pi @ np.minimum(net, 0))
t_charge = float(pi @ c)
t_dis = float(-(pi @ u))
final = float(pi @ g)
assert abs(base + t_surplus + t_charge + t_dis - final) < 1e-6
assert abs(base - R['q1_baseline_nostorage_yuan']) < 1e-6
assert abs(final - R['q1_plan_cost_yuan']) < 1e-6

labels = ['无储能基准', '余电抵购电', '谷段充电', '峰段放电抵扣', '最优购电费']
steps = [t_surplus, t_charge, t_dis]
cum = [base]
for v in steps:
    cum.append(cum[-1] + v)
cum.append(cum[-1])
vals = [base] + steps + [final]

fig, ax = plt.subplots(figsize=(7.2, 4.2))
set_paper_placement(fig, 0.9)
n = len(labels)

for i in range(n):
    if i in (0, n - 1):
        col, h, bot = PALETTE[0], cum[i], 0.0
    else:
        col = COLORS['up'] if vals[i] >= 0 else COLORS['down']
        h, bot = abs(vals[i]), min(cum[i - 1], cum[i])
    ax.bar(i, h, bottom=bot, width=0.58, color=_lighten(col, 0.34),
           edgecolor=col, linewidth=1.35, zorder=3)
    sign = '+' if (0 < i < n - 1 and vals[i] > 0) else ''
    shown = cum[i] if i in (0, n - 1) else vals[i]
    ax.text(i, bot + h + base * 0.014, f'{sign}{shown:.0f}', ha='center',
            va='bottom', fontweight='bold', color=col)
    if i < n - 1:
        ax.plot([i + 0.29, i + 0.71], [cum[i], cum[i]], color=COLORS['ref_line'],
                linewidth=0.85, linestyle='--', alpha=0.55, zorder=1)

# ⛔ 轴上界必须按 cum 的真实最大值取：谷段充电那一档 (cum[2]=54239) 高于
#    无储能基准 base=48052，早先写死 base*1.10 会把该柱顶连同数值一起裁掉。
drop = base - final
top = max(cum)
ax.set_ylim(0, top * 1.20)
# 净降幅放左上净空（bar0/bar1 柱顶数值在 y≈4.9e4 以下），不用箭头以免穿字。
ax.text(0.62, top * 1.135, f'净降 {drop:.0f} 元 ({drop / base * 100:.1f}%)',
        ha='center', va='center', fontweight='bold', color=PALETTE[0],
        bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                  edgecolor=PALETTE[0], alpha=0.95, linewidth=0.8))

ax.set_xticks(range(n))
ax.set_xticklabels(labels, rotation=15, ha='right')
ax.set_ylabel('购电费 (元)')
declutter_axes(ax, grid=True, grid_axis='y')
fig.tight_layout()
save_fig(fig, 'figures/fig_q1_waterfall.pdf')
