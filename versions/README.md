# 建模与论文修订记录

原工程分为建模、论文和可编辑图三部分。内容相同的源文件只保留一份。工作目录使用论文修订版的导出与图表程序，其余部分沿用建模工程。下表列出两边都有、内容不同的文件。

| 用途 | 当前采用 | 建模阶段留存 |
|---|---|---|
| 五份结果工作簿导出 | [deliver.py](../code/deliver.py) | [原版](modeling/code/deliver.py) |
| 净负荷持续曲线 | [图表脚本](../figures/gen_fig_net_load_duration.py) | [原版](modeling/figures/gen_fig_net_load_duration.py) |
| 节点调整的费用比较 | [图表脚本](../figures/gen_fig_voi_bar.py) | [原版](modeling/figures/gen_fig_voi_bar.py) |
| 敏感性对照 | [图表脚本](../figures/gen_fig_tornado_sens.py) | [原版](modeling/figures/gen_fig_tornado_sens.py) |

建模版文件仍按原始目录结构导入同级模块。若要对照两版，在项目副本中把 `modeling/` 下对应文件放回 `code/` 或 `figures/` 同名位置。

论文工程另含 [verify_selected_fixes.py](../code/verify_selected_fixes.py) 和 [gen_selected_date_tables.py](../figures/gen_selected_date_tables.py)。这两个入口依赖既有工作簿、原始附件、中间结果和 `_tmp/selected-fixes-backup-20260913/protected_sha256.json`。核验清单与生成时的文件字节绑定，重新保存的工作簿即便单元格相同也可能无法通过校验。

## 原有绘图文件

- [模型架构与滚动时序](../diagrams/editable/two-figures-editable.drawio) 可以直接在 draw.io 中打开。单页矢量预览见[图 2](../diagrams/editable/figure-2-editable.svg)和[图 16](../diagrams/editable/figure-16-editable.svg)。
- [可编辑图重建程序](../diagrams/editable/rebuild-editable.py) 引用同项目早期图稿中的[绘图基础模块](../diagrams/图16/figure16-drawing-core.py)。该项目的 `Second` 目录保存了相同的重建程序和同版[宽屏图 16](../diagrams/图16/rolling-correction-mechanism-paper-16x9.svg)，因此保留了对应的[原始绘图脚本](../diagrams/图16/build-rolling-correction.py)。原程序依赖 Pillow 和 Windows 字体，重建时会写入同名输出。
- [预览导出脚本](../diagrams/editable/render-previews.cjs) 使用 Node.js 与 sharp。发布时去掉了 sharp 的个人电脑路径，按包名加载。
- [图表初始化](../figures/_figbase.py) 调用原有的[通用绘图工具](../_utils/plot_utils.py)。除 Matplotlib 外，部分图形还涉及 seaborn、adjustText 和中文字体。原工具的个别分支会尝试通过 apt-get 或 pip 安装缺失组件，使用前请先检查依赖与运行环境。
- [静态模型结构图](../figures/fig_arch_model.html)、[路线图](../figures/fig_roadmap.html)、[节点图](../figures/fig_timeline_rolling.html) 以及 [TikZ 分段成本图](../figures/tikz_cost_piecewise.tex)和[可行域图](../figures/tikz_feasible_region.tex) 保留了原工程的其他制图方式。
