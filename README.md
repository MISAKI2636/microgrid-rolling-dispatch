# Rolling Dispatch for Microgrid Power Purchases and Battery Storage
In this team project on how updated solar forecasts affect microgrid costs, I contributed to modeling discussions and was primarily responsible for the paper and figures.
# 微网储能与滚动购电调度

**2026 年全国大学生数学建模竞赛 C 题 · 团队项目**

如果中午更新的光伏预报低于预期，应该立即多买电，还是先用储能补足缺口？我们把一天拆成 144 个十分钟时段，以零点购电计划为基准，研究日内更新预报和储电状态能为微网节省多少费用。我参与建模讨论，主要负责论文与图表。

## 日内多做三次调整，结果怎样？

在团队当时的 **334 天留出期仿真**中，四节点方案相对仅在零点决策的方案，合计费用降低 **5.21%**，紧急购电量下降 **86.87%**。调整费用已计入总费用。

| 可调整时刻 | 合计费用（万元） | 其中调整费用（万元） | 紧急购电量（kWh） |
|---|---:|---:|---:|
| 00:00 | 1,403.25 | 0.00 | 205,465.61 |
| 00:00、12:00 | 1,339.37 | 37.96 | 68,536.29 |
| 00:00、12:00、18:00 | 1,336.46 | 46.95 | 53,085.68 |
| 00:00、06:00、12:00、18:00 | 1,330.09 | 57.43 | 26,981.94 |

数据来自[原始对照表](docs/TABLE_voi.tex)和[第三问程序](code/problem3.py)的历史输出。评估期为 2025 年 2 月 1 日至 12 月 31 日。降幅以零点方案为分母，原表的“相对全节点劣化”以四节点方案为分母，因此原表首行显示 5.50%。这些是给定电价和约束下的模拟结果，尚未在真实电网部署。

## 一天内如何滚动修正

![四个预报节点的已执行区间、剩余可调整区间和实际储电量反馈](diagrams/editable/figure-16-editable.svg)

以 12:00 为例，前 72 段已经执行。算法把第 72 段末的实测储电量作为新初值，用当时能获得的光伏预报和历史负荷重算后 72 段。18:00 再次更新时，已执行的部分继续锁定。结算时，调整量始终相对零点计划计算。

- [预测层](code/forecast.py) 用最近同类型日估计负荷，结合近三日光伏均值和按发布节点插值的预报。节点时刻之后的实测值不能用作当前输入。
- [优化层](code/lp.py) 用 `dayahead_lp` 制订日前计划，`node_lp` 处理日内修正，`cost_three_part` 拆分费用。
- [回放层](code/rollout.py) 的 `run_year` 承接实际储电量，逐日推进并记录分时轨迹。参数见 [params.py](code/params.py) 和 [标定文件](code/PARAMS_CALIBRATED.json)。

## 四问与实验分析

| 原始入口 | 研究内容 |
|---|---|
| [第一问](code/problem1.py) | 在典型日已知负荷、光伏和电价条件下求解购电与充放电计划，限制日末储电量回到初始水平 |
| [第二问](code/problem2.py) | 跨日传递储电量，在日前决策中预留双侧储能余量 |
| [第三问](code/problem3.py) | 比较四组预报节点，考虑调整购电和紧急补购的不同价格 |
| [第四问](code/problem4.py) | 引入逐日电价变化，复用日前与滚动策略比较成本 |
| [敏感性分析](code/sensitivity_analysis.py) · [约束审计](code/constraint_audit.py) | 检查参数选择、预报策略、能量平衡与储能边界 |

## 图表与版本

[模型体系图](diagrams/editable/figure-2-editable.svg) · [双页 draw.io 源文件](diagrams/editable/two-figures-editable.drawio) · [原始制图程序](figures) · [建模版与论文修订版对照](versions/README.md)

`figures/` 保留 18 个数据图脚本，以及[底层数组准备](figures/prep_raw_arrays.py)、[成本口径计算](figures/prep_caliber_costs.py)、[汇总表生成](figures/gen_tables.py)和[指定日期表生成](figures/gen_selected_date_tables.py)。可以从[节点费用比较图](figures/gen_fig_voi_bar.py)查看上表两种费用的计算方式。

## 原始工程运行条件

1. 计算环境见 [code/requirements.txt](code/requirements.txt)。原项目记录使用 Windows 和 Python 3.11.9。绘图另需 Matplotlib 等依赖，详见[制图说明](versions/README.md)。
2. 按 [dataio.py](code/dataio.py) 在 `user_data/` 准备有权使用的 `附件1.xlsx` 至 `附件4.xlsx`，以及 `result1.xlsx`、`result2.xlsx`、`result3.xlsx`、`result4-2.xlsx` 和 `result4-3.xlsx` 五份空白模板。程序会在根目录写出结果工作簿，请在独立副本中操作。模板与物理时段的对应关系见[时间映射说明](RESULT_TIME_MAPPING.md)。
3. 原工程按 `data_check → problem1 → problem2 → problem3 → problem4 → sensitivity_analysis` 的顺序组织分问脚本。例如从仓库根目录以 `python code/problem1.py` 调用第一问。后续阶段会读取前序文件，图表依赖 `figures/` 下的 JSON 和 NPZ 产物。

**复现范围**　[总入口](code/main.py) 引用的 `_utils/compute_checkpoint.py` 和 `_utils/run_compute.py` 未在留存工程中找到。检查点流程和依赖汇总产物的审计无法直接复现。工作簿核验还需要当时的哈希清单。公开仓库不含原始附件、整篇论文、逐时结果和模型中间数组。归档时核对了源文件和历史汇总，未重新求解。
