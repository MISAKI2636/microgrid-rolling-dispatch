# 微网储能与外部电网购电调度

全国大学生数学建模竞赛 C 题团队项目。我参与建模讨论，主要负责论文和图表工作。这里保留团队最终工作目录中的分问代码、调度求解器、回放与参数文件。

微网每 10 分钟决策一次。日前计划决定分时购电量，日内节点根据新预报重新安排剩余时段，实时策略再处理实际负荷与光伏偏差。比较不同策略时，要同时计入购电、调整和临时补购，并检查日末储能是否可比。

## 从哪里读

| 环节 | 原文件 |
|---|---|
| 题给参数、标定值和附件读取 | [params.py](code/params.py) · [PARAMS_CALIBRATED.json](code/PARAMS_CALIBRATED.json) · [dataio.py](code/dataio.py) |
| 负荷与光伏预报 | [forecast.py](code/forecast.py) |
| 日前计划、节点优化和实时规则 | [lp.py](code/lp.py) |
| 跨时段储能状态与成本回放 | [rollout.py](code/rollout.py) · [common_multi.py](code/common_multi.py) |
| 四问建模与输出 | [第一问](code/problem1.py) · [第二问](code/problem2.py) · [第三问](code/problem3.py) · [第四问](code/problem4.py) |
| 可靠性与敏感性 | [约束审计](code/constraint_audit.py) · [敏感性分析](code/sensitivity_analysis.py) |

## 输入与执行条件

原程序使用 NumPy、SciPy、pandas 和 openpyxl。根目录的 [问题参数](PROBLEM_FACTS.json) 与 [表结构统计](DATA_PROFILE.json) 供代码读取。原始 Excel 附件及填报模板需自行放入 `user_data/`，文件名为 `附件1.xlsx` 至 `附件4.xlsx` 和对应的 `result*.xlsx`。交付代码会写入工作簿，应保留原模板副本。

[main.py](code/main.py) 依赖 `_utils/compute_checkpoint.py` 和 `_utils/run_compute.py`。留存目录缺少这两个文件，无法按原命令复现整套检查点流程。分问脚本有各自的入口，后续分问还会读取前序结果。此次未执行比赛数据回放。
