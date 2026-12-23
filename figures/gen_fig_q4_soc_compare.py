"""fig_q4_soc_compare — 多面板子图（basic #12）：波动电价把储能推向更频繁的循环。

数据源：problem_2_matrices.npz / problem_3_matrices.npz 的 soc,c,u（附件1 电价，ρ*=900）
        problem_4_matrices.npz 的 p2_*/p3_* 同名量（附件4 电价，ρ*=1200）
        四条口径同为留出集 334 天（2025-02-01…12-31）、同一套实际负载与光伏，仅电价与 ρ* 不同。
        日价差取 derived_raw_arrays.npz 的 a4_price[31:365] 每日 max−min。
口径：等效循环数 = (η·Σc + Σu/η)/(2(S_max−S_min))，即折算到储电量侧的双向吞吐；η=0.9。
校验：附件4 日前口径的日均充放电量与循环数、SOC 跨度，与 problem_4_results.json
      的 q4_cycle_a4_p2 对断（循环数按 1e-3 相对容差，其余精确）。
面板：(a) 最大日价差那天的四条 S_{d,t} (b) 全年逐段均值 + 10/90 分位带
      (c) 逐日等效循环数箱线 (d) 日价差 vs 循环数增量。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, ETA, PALETTE, S_MAX, S_MIN, _lighten, auto_legend,
                      declutter_axes, hour_ticks, load, load_npz, panel,
                      save_fig, set_paper_placement, uncertainty_band)

Q2, Q3, Q4 = (load_npz(f'problem_{k}_matrices.npz') for k in (2, 3, 4))
Z = load_npz('derived_raw_arrays.npz')
R4 = load('problem_4_results.json')

cases = [('附件1 电价 日前', Q2['soc'], Q2['c'], Q2['u'], PALETTE[0], '-'),
         ('附件1 电价 滚动', Q3['soc'], Q3['c'], Q3['u'], PALETTE[0], '--'),
         ('附件4 电价 日前', Q4['p2_soc'], Q4['p2_c'], Q4['p2_u'], PALETTE[2], '-'),
         ('附件4 电价 滚动', Q4['p3_soc'], Q4['p3_c'], Q4['p3_u'], PALETTE[2], '--')]
for _, S, _c, _u, _, _ls in cases:
    assert S.shape == (334, 144)

cyc = [(ETA * cc.sum(1) + uu.sum(1) / ETA) / (2 * (S_MAX - S_MIN))
       for _n, _S, cc, uu, _col, _ls in cases]
ref = R4['q4_cycle_a4_p2']
assert abs(Q4['p2_c'].sum(1).mean() - ref['charge_kwh_per_day']) < 1e-6
assert abs(Q4['p2_u'].sum(1).mean() - ref['discharge_kwh_per_day']) < 1e-6
assert abs(cyc[2].mean() / ref['equiv_cycles_per_day'] - 1) < 1e-3
span_p2 = (Q4['p2_soc'].max(1) - Q4['p2_soc'].min(1))
assert abs(span_p2.mean() - ref['soc_span_kwh_per_day']) < 1e-6

dates = Z['dates_str'][31:365]
price4 = Z['a4_price'][31:365]
assert np.abs(Q4['p2_price'] - price4).max() == 0
spread = price4.max(1) - price4.min(1)
d0 = int(spread.argmax())
pos, labs = hour_ticks(4)

fig, axes = plt.subplots(2, 2, figsize=(6.8, 5.4))
set_paper_placement(fig, 0.95)
seg = np.arange(144)

ax = axes[0, 0]
ax.axhspan(S_MIN, S_MAX, color=_lighten(COLORS['grid'], 0.25), alpha=0.35, zorder=0)
for name, S, _c, _u, col, ls in cases:
    ax.plot(seg, S[d0], ls, color=col, linewidth=1.35 if ls == '-' else 1.05,
            alpha=1.0 if ls == '-' else 0.72, label=name, zorder=3)
for b in (S_MIN, S_MAX):
    ax.axhline(b, color=COLORS['ref_line'], linestyle=':', linewidth=0.75, alpha=0.8)
ax.set_xticks(pos)
ax.set_xticklabels(labs, fontsize=7.4)
ax.set_ylabel('储电量 (kWh)', fontsize=9.5)
ax.set_xlim(0, 143)
ax.legend(frameon=False, labelspacing=0.28, handlelength=1.5, fontsize=7.2,
          loc='upper center', ncol=2, columnspacing=1.0)
# 该日的日内价差数值（spread[d0]）由脚本 print 出、并写入 FIGURE_REPORT 与正文；
# 面板内四条 S_{d,t} 在底部贴 S_min，任何角落文本都会被曲线穿过，故不在图内标。

ax = axes[0, 1]
for name, S, _c, _u, col, ls in (cases[0], cases[2]):
    m = S.mean(0)
    q1, q9 = np.percentile(S, 10, axis=0), np.percentile(S, 90, axis=0)
    uncertainty_band(ax, seg, q1, q9, color=col, alpha=0.15)
    ax.plot(seg, m, ls, color=col, linewidth=1.5, label=name, zorder=3)
ax.set_xticks(pos)
ax.set_xticklabels(labs, fontsize=7.4)
ax.set_ylabel('储电量 (kWh)', fontsize=9.5)
ax.set_xlim(0, 143)
ax.legend(frameon=False, labelspacing=0.28, handlelength=1.5, fontsize=7.6,
          loc='upper left')

ax = axes[1, 0]
xb = np.arange(1, 5)
vp = ax.violinplot(cyc, positions=xb, widths=0.78, showextrema=False, showmedians=False)
for body, (_n, _S, _c, _u, col, _ls) in zip(vp['bodies'], cases):
    body.set(facecolor=_lighten(col, 0.62), edgecolor=col, linewidth=0.7, alpha=0.5)
bp = ax.boxplot(cyc, positions=xb, widths=0.22,   # rain cloud: violin+box+strip
                patch_artist=True, showfliers=False,
                medianprops=dict(color=COLORS['text'], linewidth=1.1),
                whiskerprops=dict(linewidth=0.8, color=COLORS['ref_line']),
                capprops=dict(linewidth=0.8, color=COLORS['ref_line']))
for patch, (_n, _S, _c, _u, col, _ls) in zip(bp['boxes'], cases):
    patch.set(facecolor=_lighten(col, 0.3), edgecolor=col, linewidth=1.0)
# 散点横向铺开用黄金比低差异序列（确定性，不引入随机源，重跑逐点一致）
for i, v in enumerate(cyc):
    off = ((np.arange(v.size) * 0.6180339887) % 1.0 - 0.5) * 0.10
    ax.scatter(xb[i] + 0.29 + off, v, s=2.2, alpha=0.34,
               color=cases[i][4], edgecolor='none', zorder=4)
for i, v in enumerate(cyc):
    ax.text(xb[i], v.max() + 0.03, f'{v.mean():.3f}', ha='center',
            va='bottom', fontsize=7.2, color=cases[i][4], fontweight='bold')
ax.set_xticks(xb)
ax.set_xticklabels(['附件1\n日前', '附件1\n滚动', '附件4\n日前', '附件4\n滚动'],
                   fontsize=7.4)
ax.set_xlim(0.5, 4.75)
ax.set_ylabel('等效循环数 (次/日)', fontsize=9.5)

ax = axes[1, 1]
dc = cyc[2] - cyc[0]
ax.scatter(spread, dc, s=11, alpha=0.5, color=PALETTE[2], edgecolor='none')
k, b = np.polyfit(spread, dc, 1)
xs = np.linspace(spread.min(), spread.max(), 60)
ax.plot(xs, k * xs + b, color=COLORS['up'], linewidth=1.5, zorder=4)
ax.axhline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, alpha=0.7)
r = float(np.corrcoef(spread, dc)[0, 1])
print(f'[stat] r={r:.4f} n={dc.size} slope={k:.6f} day={str(dates[d0])} '
      f'spread={spread[d0]:.4f} cyc=' + ' '.join(f'{v.mean():.4f}' for v in cyc))
ax.text(0.035, 0.94, f'$r$ {r:.3f}', transform=ax.transAxes, va='top',
        fontsize=8.2, fontweight='bold', color=PALETTE[2],
        bbox=dict(boxstyle='round,pad=0.22', facecolor='white',
                  edgecolor=PALETTE[2], alpha=0.92, linewidth=0.7))
ax.set_xlabel('日内价差 (元/kWh)', fontsize=9.5)
ax.set_ylabel('循环数增量 (次/日)', fontsize=9.5)

for i, a in enumerate(axes.flat):
    panel(a, f'({chr(97 + i)})')
    a.tick_params(labelsize=8)
    declutter_axes(a, grid=True, grid_axis='y')
for a in (axes[0, 0], axes[0, 1]):
    auto_legend(a)
fig.tight_layout(pad=0.5)
save_fig(fig, 'figures/fig_q4_soc_compare.pdf')
