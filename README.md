# 微网储能调度 · 光伏预报更新与滚动优化

**中文摘要**　微网在零点制订购电计划，每次光伏预报更新后，根据实测储电量重算剩余时段的购电和充放电计划。在 334 天留出期仿真中，四节点方案较零点基线节省 **73.16 万元**，总费用下降 **5.21%**，紧急购电量下降 **86.87%**。

**Abstract**　A rolling linear program revises grid purchases and battery schedules as new solar forecasts arrive. Each update starts from the measured battery charge. In a 334-day holdout simulation, the schedule with four decision times reduced total costs by 5.21% and emergency grid purchases by 86.87% relative to the midnight-only baseline.

**个人工作**　2026 年全国大学生数学建模竞赛 C 题团队项目。我参与建模讨论，主要负责论文与图表。

[调度时序图](diagrams/editable/figure-16-editable.svg) · [费用原表](docs/TABLE_voi.tex) · [滚动求解代码](code/rollout.py#L81-L137) · [制图脚本](figures)

## 实验结果 · 购电费用与紧急补购

![四组更新时刻的节省费用与紧急购电量。四节点方案节省 73.16 万元，紧急购电量从 20.55 万 kWh 降至 2.70 万 kWh。](docs/figures/dispatch-costs.png)

在两次决策的方案中，零点和中午各更新一次计划，合计费用比基线低 **63.88 万元**。四节点方案进一步节省 **9.28 万元**，同时将紧急购电量从 68,536.29 kWh 降至 26,981.94 kWh。

[对照实验](code/problem3.py#L48-L67)中，零点基线只使用历史数据构造的光伏预测。其他方案从零点开始就能使用外部预报，并在日内更新计划。因此 5.21% 反映了预报来源和调度时机共同变化后的结果。该数值适用于题设电价和约束下的仿真。

<details>
<summary>四组方案的费用明细与计算口径</summary>

| 决策时刻 | 合计费用（万元） | 其中调整费用（万元） | 紧急购电量（kWh） |
|---|---:|---:|---:|
| 00:00 | 1,403.25 | 0.00 | 205,465.61 |
| 00:00、12:00 | 1,339.37 | 37.96 | 68,536.29 |
| 00:00、12:00、18:00 | 1,336.46 | 46.95 | 53,085.68 |
| 00:00、06:00、12:00、18:00 | **1,330.09** | 57.43 | **26,981.94** |

评估期为 2025 年 2 月 1 日至 12 月 31 日。合计费用已包含调整费用。首页以第一行作为降幅的分母，[原表](docs/TABLE_voi.tex)用最后一行计算各方案相对最优方案多花的费用，因此首行显示 5.50%。

</details>

## 技术方案 · 预测更新与滚动决策

每天划分为 144 个十分钟时段。题设中，紧急补电的单价为计划电价的 5 倍，提前追加购电为 1.5 倍。模型据此权衡提前修正计划的开销与临时缺电的代价。

![四个预报节点的已执行区间、剩余可调整区间和实测储电量反馈](diagrams/editable/figure-16-editable.svg)

**以中午为例**，前 72 段已经执行。程序读取第 72 段末的实测储电量，重算后 72 段计划。到 18:00 时，用新的实测状态重算最后 36 段。调整费用始终相对零点计划结算。

1. [预测](code/forecast.py#L28-L70)用最近同类型日估计负荷，用近三日均值估计光伏出力，再与当前节点可用的外部预报加权组合。整点预报通过 PCHIP 插值对齐到十分钟尺度。
2. [优化](code/lp.py#L134-L176)用线性规划决定追加、下调、充电、放电和紧急购电量，约束供需平衡、储电量与功率上限。
3. [回放](code/rollout.py#L115-L137)只执行到下一节点，记录实际储电量并传给下一轮。节点求解失败时保留零点购电计划，并记录回退次数。

## 代码结构

| 路径 | 职责 |
|---|---|
| [code/forecast.py](code/forecast.py) · [params.py](code/params.py) | 负荷估计、光伏预报插值、参数读取 |
| [code/lp.py](code/lp.py) · [rollout.py](code/rollout.py) | 日前规划、节点修正与跨日状态传递 |
| [code/problem3.py](code/problem3.py) · [docs/TABLE_voi.tex](docs/TABLE_voi.tex) | 决策时刻对照实验和历史汇总表 |
| [figures](figures) · [diagrams/editable](diagrams/editable) | 数据制图、模型时序图与可编辑图稿 |

[日前闭合约束](code/problem1.py) · [跨日储能](code/problem2.py) · [节点对照](code/problem3.py) · [逐日电价](code/problem4.py) · [敏感性分析](code/sensitivity_analysis.py) · [约束审计](code/constraint_audit.py)

[模型体系图](diagrams/editable/figure-2-editable.svg) · [可编辑 draw.io 图稿](diagrams/editable/two-figures-editable.drawio) · [节点费用图](figures/gen_fig_voi_bar.py) · [汇总表生成程序](figures/gen_tables.py) · [版本与图表说明](versions/README.md)

## 技术栈

Python、NumPy 与 SciPy 用于预测和优化。光伏预报采用 PCHIP 插值，线性规划由 `scipy.optimize.linprog` 调用 HiGHS 求解。pandas 和 openpyxl 负责工作簿读写，Matplotlib 与 draw.io 用于制图。

## 运行示例

<details>
<summary>四时段购电修正示例，仅需 NumPy 与 SciPy</summary>

在仓库根目录用 NumPy 和 SciPy 运行。合成场景只有四段，前两段已执行，电池处于最低储电量。后两段负荷均为 10 kWh，预计光伏出力从 4 kWh 降至 1 kWh，原计划每段购电 6 kWh。

```python
import sys
import numpy as np

sys.path.insert(0, "code")
from lp import node_lp
from params import S_MIN

plan = node_lp(
    price=np.ones(4), g0=np.full(4, 6.0),
    load_hat=np.full(4, 10.0), pv_hat=np.array([4., 4., 1., 1.]),
    s_prev=S_MIN, b=2,
)
assert not plan["fallback"]
np.testing.assert_allclose(plan["g_tilde"], [9., 9.])
np.testing.assert_allclose(plan["e"], [0., 0.], atol=1e-8)
print(plan["g_tilde"])
```

求解器只返回剩余两段，将每段计划购电量上调至 9 kWh，紧急购电量为零。这个示例独立验证节点求解逻辑，全年仿真还需要原始附件。

</details>

<details>
<summary>原始工程的运行条件与复现范围</summary>

- 原工程采用 Windows 和 Python 3.11.9。计算依赖见 [requirements.txt](code/requirements.txt)，参数见 [params.py](code/params.py) 与[标定记录](code/PARAMS_CALIBRATED.json)。
- 按 [dataio.py](code/dataio.py) 在 `user_data/` 准备有权使用的附件 1–4 及 `result1.xlsx`、`result2.xlsx`、`result3.xlsx`、`result4-2.xlsx`、`result4-3.xlsx` 五份空白模板。程序会写出同名工作簿，请在独立副本中运行。模板标签见[物理时段映射](RESULT_TIME_MAPPING.md)。
- 原脚本按 `data_check → problem1 → problem2 → problem3 → problem4 → sensitivity_analysis` 顺序组织。例如从根目录执行 `python code/problem1.py`。图表还依赖历史 JSON、NPZ 等文件。
- [总入口](code/main.py)引用的 `_utils/compute_checkpoint.py` 和 `_utils/run_compute.py` 未随工程留存。公开仓库缺少原始附件、逐时结果和工作簿校验清单。上表取自团队历史汇总，本次未重新求解全年数据。

</details>
