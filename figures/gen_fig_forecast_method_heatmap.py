"""fig_forecast_method_heatmap — 方法对比热力图（advanced #16）：预测器走查评估。

数据源：figures/sensitivity_results.json 的 sens_load_forecasters / sens_pv_forecasters
        （留出集 2025-02-01..12-31 共 334 天走查，字段 mae_kwh / rel / rmse_kw）
口径：三项指标皆越小越好，按列做 min-max 归一到「1 = 该列最优」再上色；
      单元格文字给原值，列最优加 PALETTE 描边并标 1/2/3 名次。
引擎：pcolormesh —— 每格是矢量 QuadMesh。色阶只取 PALETTE[0] 的浅端
      （最深一档相对亮度 0.54），使格内数字统一用 COLORS['text'] 即可
      满足 WCAG 4.5:1；不再按格反色，避免浅/深两套文字色。
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))

from _figbase import (COLORS, PALETTE, _lighten, cn, declutter_axes, load, panel,
                      save_fig, set_paper_placement)

S = load('sensitivity_results.json')
BLOCKS = [('负载预测器', S['sens_load_forecasters']),
          ('光伏预测器', S['sens_pv_forecasters'])]
METRICS = [('mae_kwh', '日电量 MAE\n(kWh)'), ('rel', '相对误差\n(%)'),
           ('rmse_kw', '段级 RMSE\n(kW)')]
RANKS = ['1', '2', '3', '4']


CMAP = LinearSegmentedColormap.from_list(
    'score', [_lighten(PALETTE[0], 0.97), _lighten(PALETTE[0], 0.78),
              _lighten(PALETTE[0], 0.60), _lighten(PALETTE[0], 0.46)], N=192)

fig, axes = plt.subplots(2, 1, figsize=(6.4, 5.0), layout='constrained')
set_paper_placement(fig, 0.92)
meshes = []

for bi, ((bname, rows), ax) in enumerate(zip(BLOCKS, axes)):
    names = [cn(r['name']) for r in rows]
    raw = np.array([[r[k] * (100 if k == 'rel' else 1) for k, _ in METRICS]
                    for r in rows])
    norm = np.zeros_like(raw)
    for j in range(raw.shape[1]):
        col = raw[:, j]
        norm[:, j] = 1 - (col - col.min()) / (col.max() - col.min() + 1e-12)

    nr, nc = raw.shape
    mesh = ax.pcolormesh(np.arange(nc + 1) - 0.5, np.arange(nr + 1) - 0.5, norm,
                         cmap=CMAP, vmin=0, vmax=1, shading='flat',
                         edgecolors='white', linewidth=0.4)
    meshes.append(mesh)
    ax.invert_yaxis()
    ax.set_xticks(np.arange(nc))
    ax.set_xticklabels([lab for _, lab in METRICS])
    ax.set_yticks(np.arange(nr))
    ax.set_yticklabels(names)

    for j in range(nc):
        order = np.argsort(raw[:, j])
        for rank, i in enumerate(order):
            v = raw[i, j]
            txt = f'{v:.3f}' if v < 1 else (f'{v:.2f}' if v < 100 else f'{v:.0f}')
            ax.text(j, i, f'{txt}\n{RANKS[rank] if rank < len(RANKS) else ""}',
                    ha='center', va='center',
                    fontweight='bold' if rank == 0 else 'normal',
                    color=COLORS['text'], zorder=6)
            # ⛔ 列最优只用描边，不叠半透明填充：alpha 填充会改变格子实际渲染色，
            #    而文字色是按 mesh 取色定的，两者不一致会让对比度闸门判失败。
            if rank == 0:
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, linewidth=2.0,
                                           edgecolor=PALETTE[2], facecolor='none',
                                           zorder=5))
    ax.tick_params(labelsize=8, length=0)
    ax.set_ylabel(bname, fontsize=9.5)
    declutter_axes(ax, grid=False)
    ax.spines[:].set_visible(False)
    panel(ax, f'({chr(97 + bi)})')

cbar = fig.colorbar(meshes[0], ax=list(axes), pad=0.02, aspect=32)
cbar.set_label('归一得分 (1 = 列最优)', fontsize=8.5)
cbar.ax.tick_params(labelsize=7.5, length=0)
cbar.outline.set_linewidth(0)

save_fig(fig, 'figures/fig_forecast_method_heatmap.pdf')
