"""fig_tornado_sens — 七类已有对照实验各自的费用变化范围。

数据源：figures/sensitivity_results.json 的 sens_tornado（32 行，取 cost_yuan 非空的 24 行）
归一：每行各自带 base_cost_yuan（六种不同基准，量级 1.6e6~1.4e7），
      折算为「相对自身基准的成本变化率」(cost/base − 1)×100 %。
      日期窗、基准和扰动范围不同，归一化不能使其成为全局敏感性排名。
      被采用的档位即基准，恒为 0%，故每行的区间必含 0。
      余下 8 行预测器（cost_yuan 为空、只有 rel_err）不同量纲，由 fig_forecast_method_heatmap 承载。
校验：节点子集三档的相对变化率与 problem_3_results.json 的 q3_voi_subsets.rel_worse 对断。
"""
import matplotlib.pyplot as plt
import numpy as np

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, cn, declutter_axes, load,
                      save_fig, set_paper_placement)

S = load('sensitivity_results.json')
rows = [r for r in S['sens_tornado'] if r.get('cost_yuan') is not None]
assert len(rows) == 24 and len(S['sens_tornado']) == 32

facs = {}
for r in rows:
    facs.setdefault(r['factor'], []).append(
        (r['cost_yuan'] / r['base_cost_yuan'] - 1.0) * 100.0)

voi = {v['label']: v['rel_worse'] * 100.0
       for v in load('problem_3_results.json')['q3_voi_subsets']}
for r in rows:
    if r['factor'] == '节点子集':
        got = (r['cost_yuan'] / r['base_cost_yuan'] - 1.0) * 100.0
        assert abs(got - voi[r['level']]) < 1e-9, (r['level'], got)

names = list(facs)
lo = np.array([min(0.0, min(facs[k])) for k in names])
hi = np.array([max(0.0, max(facs[k])) for k in names])
rng = hi - lo
# 按实验类型排列，不按变化幅度排序，以免暗示跨实验的敏感性排名。
factor_order = ['节点子集', '备用裕度 ρ', '裕度形态', '实时策略',
                '终端条件', '终端水价 λ', '通量正则 ε']
assert set(factor_order) == set(names)
order = np.array([names.index(k) for k in reversed(factor_order)])
names = [cn(names[i]) for i in order]
lo, hi, rng = lo[order], hi[order], rng[order]
levels = [np.array(facs[k]) for k in [list(facs)[i] for i in order]]
n = len(names)
max_abs = max(abs(lo).max(), hi.max())
max_rng = rng.max()

fig, ax = plt.subplots(figsize=(7.2, 4.4))
set_paper_placement(fig, 0.92)
y = np.arange(n)
ax.set_axisbelow(True)
for i in range(0, n, 2):
    ax.axhspan(y[i] - 0.44, y[i] + 0.44, alpha=0.035, color=PALETTE[0], zorder=0)

for i in range(n):
    amt = 0.5 * (1 - (rng[i] / max_rng if max_rng > 0 else 0.5))
    cp, cnn = _lighten(COLORS['up'], amt), _lighten(COLORS['down'], amt)
    if hi[i] > 0:
        ax.barh(y[i], hi[i], height=0.52, color=_lighten(cp, 0.34),
                edgecolor=cp, linewidth=1.3, zorder=3)
        ax.text(hi[i] + max_abs * 0.045, y[i], f'+{hi[i]:.2f}%', va='center',
                ha='left', fontweight='bold', color=COLORS['text'], zorder=6)
    if lo[i] < 0:
        ax.barh(y[i], lo[i], height=0.52, color=_lighten(cnn, 0.34),
                edgecolor=cnn, linewidth=1.3, zorder=3)
        # ⛔ 条形两端数字统一 COLORS['text']：cp/cnn 经 _lighten 后最浅只有
        #    4.4:1，颜色语义已由条形填充与边框承担，文字不需要再着色。
        ax.text(lo[i] - max_abs * 0.045, y[i], f'{lo[i]:.2f}%', va='center',
                ha='right', fontweight='bold', color=COLORS['text'], zorder=6)
    if rng[i] <= 0:
        ax.plot([0], [y[i]], 'D', color=COLORS['ref_line'], markersize=4.5,
                markeredgecolor='white', markeredgewidth=0.8, zorder=5)
        ax.text(max_abs * 0.045, y[i], '0.00%', va='center', ha='left',
                color=COLORS['text'], zorder=6)
    ax.scatter(levels[i], np.full(levels[i].size, y[i]), s=13,
               color=COLORS['text'], alpha=0.62, zorder=5, linewidth=0)

ax.axvline(0, color=COLORS['text'], linewidth=1.0, zorder=2)
ax.text(0.985, 0.035, '各行基准与扰动范围不同\n不作全局敏感性排名',
        transform=ax.transAxes, ha='right', va='bottom', color=COLORS['text'],
        bbox=dict(boxstyle='round,pad=0.24', facecolor='white',
                  edgecolor=COLORS['ref_line'], alpha=0.92, linewidth=0.8))

ax.set_yticks(y)
ax.set_yticklabels(names)
ax.set_xlabel('相对自身基准的成本变化 (%)')
ax.set_xlim(-max_abs * 1.34, max_abs * 1.34)
ax.set_ylim(-0.62, n - 0.32)
declutter_axes(ax, grid=True, grid_axis='x')
fig.tight_layout()
save_fig(fig, 'figures/fig_tornado_sens.pdf')
