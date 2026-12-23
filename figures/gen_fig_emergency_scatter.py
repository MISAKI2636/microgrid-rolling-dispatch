"""fig_emergency_scatter — 散点 + KDE 等高线 + 回归 + 边际密度（basic #4）。

数据源：figures/problem_2_results.json
        x = q2_daily_pv_forecast_err_kwh（日光伏预测量 − 实测量，kWh）
        y = q2_daily_emergency_kwh（逐日紧急购电量，kWh）
样本：留出集 2025-02-01..12-31 全部 334 天，无抽样。
统计：一元最小二乘回归 + 残差标准差给出的 95% 带；R² 与 Pearson r 同框标注。
"""
import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import gaussian_kde

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, declutter_axes, load, save_fig,
                      set_paper_placement)

R = load('problem_2_results.json')
x = np.asarray(R['q2_daily_pv_forecast_err_kwh'])
y = np.asarray(R['q2_daily_emergency_kwh'])
n = len(x)
assert n == R['q2_n_days'] == 334 and len(y) == n
assert abs(y.sum() - R['q2_emergency_kwh']) < 1e-6

# ⛔ 长宽比必须 ≤0.80：终检对 0.80<aspect≤1.20 只给 0.80·textwidth=5.2in 的
#    默认插入宽，而保存钩子按 5.5in 上限定字号，两者错位会把 8.25pt 压到 7.8pt。
#    6.4×5.0 → aspect 0.781，终检按 0.90·textwidth=5.85in 判，比钩子更宽松。
fig = plt.figure(figsize=(6.4, 5.0))
set_paper_placement(fig, 0.90)
gs = gridspec.GridSpec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4],
                       wspace=0.06, hspace=0.06, figure=fig)
ax_m = fig.add_subplot(gs[1, 0])
ax_t = fig.add_subplot(gs[0, 0], sharex=ax_m)
ax_r = fig.add_subplot(gs[1, 1], sharey=ax_m)

kde = gaussian_kde(np.vstack([x, y]), bw_method=0.32)
xg = np.linspace(x.min(), x.max(), 90)
yg = np.linspace(y.min(), y.max(), 90)
Xg, Yg = np.meshgrid(xg, yg)
Zg = kde(np.vstack([Xg.ravel(), Yg.ravel()])).reshape(Xg.shape)
ax_m.contourf(Xg, Yg, Zg, levels=8, cmap='Blues', alpha=0.14)
ax_m.contour(Xg, Yg, Zg, levels=5, colors=PALETTE[0], alpha=0.2, linewidths=0.5)
ax_m.scatter(x, y, s=17, alpha=0.5, color=PALETTE[0], edgecolor='white',
             linewidth=0.4, zorder=3)

k, b = np.polyfit(x, y, 1)
xf = np.linspace(x.min(), x.max(), 120)
ax_m.plot(xf, k * xf + b, color=PALETTE[1], linewidth=2.0, zorder=4)
res = y - (k * x + b)
se = res.std(ddof=2)
for layer, al in enumerate([0.15, 0.08, 0.03]):
    ax_m.fill_between(xf, k * xf + b - 1.96 * se * (0.34 + layer * 0.33),
                      k * xf + b + 1.96 * se * (0.34 + layer * 0.33),
                      alpha=al, color=PALETTE[1], linewidth=0)

r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
r = float(np.corrcoef(x, y)[0, 1])
ax_m.text(0.035, 0.955, f'$R^{{2}}$ = {r2:.3f}', transform=ax_m.transAxes,
          va='top', fontweight='bold', color=COLORS['text'],
          bbox=dict(boxstyle='round,pad=0.28', facecolor='white',
                    edgecolor=PALETTE[0], alpha=0.92, linewidth=0.8))
ax_m.axvline(0, color=COLORS['ref_line'], linestyle='--', linewidth=0.8, alpha=0.6)

k_hi = int(np.argmax(y))
ax_m.scatter(x[k_hi], y[k_hi], s=95, marker='*', color=COLORS['highlight'],
             edgecolor='white', linewidth=1.4, zorder=6)
ax_m.annotate(f'{y[k_hi]:.0f} kWh', xy=(x[k_hi], y[k_hi]),
              xytext=(x[k_hi] - (x.max() - x.min()) * 0.30,
                      y[k_hi] - (y.max() - y.min()) * 0.13),
              fontweight='bold', color=COLORS['text'],
              arrowprops=dict(arrowstyle='->', color=COLORS['highlight'], lw=1.0),
              bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                        edgecolor=COLORS['highlight'], alpha=0.9, linewidth=0.7))

kx = gaussian_kde(x, bw_method=0.32)
xd = np.linspace(x.min(), x.max(), 220)
ax_t.fill_between(xd, kx(xd), alpha=0.2, color=PALETTE[0], linewidth=0)
ax_t.plot(xd, kx(xd), color=PALETTE[0], linewidth=1.15)
ax_t.set_yticks([])
for s in ('top', 'right', 'left'):
    ax_t.spines[s].set_visible(False)
plt.setp(ax_t.get_xticklabels(), visible=False)
ax_t.grid(False)

ky = gaussian_kde(y, bw_method=0.32)
yd = np.linspace(y.min(), y.max(), 220)
ax_r.fill_betweenx(yd, ky(yd), alpha=0.2, color=PALETTE[0], linewidth=0)
ax_r.plot(ky(yd), yd, color=PALETTE[0], linewidth=1.15)
ax_r.set_xticks([])
for s in ('top', 'right', 'bottom'):
    ax_r.spines[s].set_visible(False)
plt.setp(ax_r.get_yticklabels(), visible=False)
ax_r.grid(False)

print(f'[stat] R2={r2:.4f} r={r:.4f} k={k:.4f} n={n} '
      f'max_day_kwh={y[k_hi]:.2f}')       # 供 caption 与 FIGURE_REPORT 引用
ax_m.set_xlabel('日光伏预测偏差 (kWh)')
ax_m.set_ylabel('日紧急购电量 (kWh)')
declutter_axes(ax_m, grid=True, grid_axis='both')
fig.tight_layout()
save_fig(fig, 'figures/fig_emergency_scatter.pdf')
