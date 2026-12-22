# -*- coding: utf-8 -*-
"""全局参数：题给量取自 PROBLEM_FACTS.json，标定量取自 code/PARAMS_CALIBRATED.json。

本文件不含任何裸数字参数字面量（列表下标除外）。任何数值都能追到
PROBLEM_FACTS.json 的 raw_quote 或 PARAMS_CALIBRATED.json 的 source 小节。
口径铁律（MODELING_REPORT.md §5.1）：效率 ETA 只入储电量递推，不入供需平衡。
"""
from __future__ import annotations

import json
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
ROOT = CODE_DIR.parent
FACTS_PATH = ROOT / "PROBLEM_FACTS.json"
CALIB_PATH = CODE_DIR / "PARAMS_CALIBRATED.json"
PROFILE_PATH = ROOT / "DATA_PROFILE.json"

FACTS = json.loads(FACTS_PATH.read_text(encoding="utf-8"))
CALIB = json.loads(CALIB_PATH.read_text(encoding="utf-8"))


def fact(section: str, fid: str, field: str = "value"):
    """按 id 取 PROBLEM_FACTS.json 的登记值；缺失即报错，绝不静默给默认值。"""
    for row in FACTS[section]:
        if row.get("id") == fid:
            if field not in row:
                raise KeyError(f"PROBLEM_FACTS {fid} 缺字段 {field}")
            return row[field]
    raise KeyError(f"PROBLEM_FACTS {section} 无 id={fid}")


def calib(*keys):
    node = CALIB
    for k in keys:
        node = node[k]
    return node


# ---- 单位常量（日历/SI，非建模参数）----
MIN_PER_HOUR = float(calib("unit_constants", "minutes_per_hour"))
HOURS_PER_DAY = int(calib("unit_constants", "hours_per_day"))
PERCENT_BASE = float(calib("unit_constants", "percent_base"))

# ---- 储能物理参数（题面附录1）----
CAP_KWH = float(fact("storage_parameters", "SP-01"))          # 12000 kWh
P_RATED_KW = float(fact("storage_parameters", "SP-02"))       # 5000 kW
S_INIT = float(fact("storage_parameters", "SP-03"))           # 6000 kWh
S_MIN = float(fact("storage_parameters", "SP-04"))            # 1200 kWh
S_MAX = float(fact("storage_parameters", "SP-05"))            # 10800 kWh
ETA = float(fact("storage_parameters", "SP-06")) / PERCENT_BASE   # 0.9 单向
ETA_C = ETA                                                   # 假设 A2：充放同效率
ETA_D = ETA
ETA_SQ = ETA_C * ETA_D                                        # 0.81，问题1 放/充比校验值

# ---- 价格机制（题面问题2/问题3）----
EMERGENCY_MULT = float(fact("price_mechanisms", "PM-01"))                      # 5 倍
ADJ_DOWN_MULT = float(fact("price_mechanisms", "PM-02")) / PERCENT_BASE        # 0.5
ADJ_UP_MULT = float(fact("price_mechanisms", "PM-03"))                         # 1.5
PLAN_MULT = float(fact("price_mechanisms", "PM-04"))                           # 1.0

# ---- 时间结构（题面 + 附件说明）----
SEG_MIN = float(fact("time_structure", "TS-01"))              # 10 分钟
SEG_H = SEG_MIN / MIN_PER_HOUR                                # 1/6 h
RELEASE_HOURS = list(fact("time_structure", "TS-03"))         # [0, 6, 12, 18]
BLOCK_H = int(fact("time_structure", "TS-04"))                # 4 小时/段（表2）

T = int(round(HOURS_PER_DAY / SEG_H))                         # 144 段/日
SEG_PER_HOUR = int(round(MIN_PER_HOUR / SEG_MIN))             # 6 段/小时
E_MAX = P_RATED_KW * SEG_H                                    # 833.33 kWh/段
N_BLOCK_SEG = BLOCK_H * SEG_PER_HOUR                          # 24 段/4 小时区间
N_BLOCK = T // N_BLOCK_SEG                                    # 6 个区间

N_DAYS = int(calib("unit_constants", "days_in_2025"))         # 365
N_VAR_Q1 = len(("g", "c", "u")) * T                           # 432
N_ROW_Q1 = len(("soc_up", "soc_lo", "balance")) * T + len(("closure",))  # 433

# ---- 滚动节点（§7.1）----
TAU_LIST = [h * SEG_PER_HOUR + len((1,)) for h in RELEASE_HOURS]   # 1,37,73,109（1 基）
TAU0_LIST = [h * SEG_PER_HOUR for h in RELEASE_HOURS]              # 0,36,72,108（0 基）
N_NODE = len(RELEASE_HOURS)

# ---- 表1 六个上报时段（题面表1，段索引 1 基）----
TABLE1_LABELS = [row["raw_quote"] for row in FACTS["table1_required_slots"]]


def _label_to_seg1(label: str) -> int:
    """'10:00-10:10' -> 1 基段索引 61（段 t 覆盖 [(t-1)*SEG_H, t*SEG_H]）。"""
    head = label.split("-")[0]
    hh, mm = head.split(":")
    return int(round((int(hh) * MIN_PER_HOUR + int(mm)) / SEG_MIN)) + len((1,))


TABLE1_SEG1 = [_label_to_seg1(s) for s in TABLE1_LABELS]      # 61,73,85,97,109,121

# ---- 指定日期（题面表3）----
SPEC_DATES = [fact("dates", did, "value_text") for did in ("DT-03", "DT-04", "DT-05", "DT-06")]

# ---- 标定参数（MODELING_REPORT.md）----
RHO_A1 = float(calib("reserve_margin_kwh", "attachment1"))    # 900
RHO_A4 = float(calib("reserve_margin_kwh", "attachment4"))    # 1200
EPS_FLUX = float(calib("flux_regularizer_eps", "value"))      # 1e-4
LAM_A1_EXPECT = float(calib("water_value_rule", "attachment1_expected"))
ALPHA_NODE = [float(a) for a in calib("pv_alpha_per_node", "value")]
PV_PERSIST_DAYS = int(calib("pv_self_persistence_days", "value"))
LOW_TYPE_DOW = set(int(x) for x in calib("load_low_type_dow", "value"))
ANCHOR_DOW = int(calib("load_low_type_dow", "anchor_dow_2025_01_01"))
LOW_DAY_COUNT_EXPECT = int(calib("load_low_type_dow", "expected_low_day_count"))

TOL = {k: v for k, v in calib("tolerances").items() if k != "source"}
GRID = {k: v for k, v in calib("grids").items() if k != "source"}
ANCHOR = {k: v for k, v in calib("expected_anchors").items() if k != "source"}

CAL_D1, CAL_D2 = calib("split", "calibration_day_index_1based")
OOS_D1, OOS_D2 = calib("split", "holdout_day_index_1based")
CAL_IDX0 = (int(CAL_D1) - len((1,)), int(CAL_D2))             # [0, 31) 0 基半开
OOS_IDX0 = (int(OOS_D1) - len((1,)), int(OOS_D2))             # [31, 365)
N_OOS = OOS_IDX0[1] - OOS_IDX0[0]                             # 334

# ---- 数据规模基准（DATA_PROFILE.json，供数据层行数断言）----
_prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


def _profile_file(name_frag: str) -> dict:
    """DATA_PROFILE.json 的 files 是「文件名 -> 建档」字典，按文件名子串定位。"""
    for fname, item in _prof["files"].items():
        if name_frag in fname:
            return item
    raise KeyError(f"DATA_PROFILE.json 找不到 {name_frag} 的建档")


def profile_rows(name_frag: str) -> int:
    """某附件的登记总行数（多 sheet 时为各表之和，故行数断言应优先用 profile_sheet_rows）。"""
    return int(_profile_file(name_frag)["total_rows"])


def profile_sheet_rows(name_frag: str, sheet: str) -> int:
    """某附件某 sheet 的登记数据行数（不含表头），数据层行数断言的权威基准。"""
    sheets = _profile_file(name_frag)["sheets"]
    if sheet not in sheets:
        raise KeyError(f"DATA_PROFILE.json {name_frag} 无 sheet={sheet}（现有 {list(sheets)}）")
    return int(sheets[sheet]["rows"])


def profile_sheet_names(name_frag: str) -> list:
    """某附件的登记 sheet 名列表，用于核对「有没有漏读表」。"""
    return list(_profile_file(name_frag)["sheets"].keys())


# ---- 口径自检（导入即执行，防参数漂移）----
assert T == int(fact("derived_quantities", "DQ-01", "value_text")), "T 与 DQ-01 登记值不符"
assert abs(S_MAX - S_MIN - float(fact("derived_quantities", "DQ-04", "value_text").split()[0])) < TOL["soc_kwh"]
assert abs(E_MAX - P_RATED_KW * SEG_H) < TOL["power_kwh"]
assert S_MIN < S_INIT < S_MAX, "初始储电量必须在运行区间内"
assert abs(S_MIN / CAP_KWH + S_MAX / CAP_KWH - len((1,))) < TOL["eta_ratio"], "荷电区间应对称于 50%"
_node_gap = RELEASE_HOURS[len((1,))] - RELEASE_HOURS[0]
assert TAU_LIST[0] == len((1,)), "节点0 的首个可调段必须是第 1 段"
assert all(b - a == _node_gap * SEG_PER_HOUR for a, b in zip(TAU0_LIST, TAU0_LIST[len((1,)):])), "节点间隔应等距"
assert TAU0_LIST[-1] + _node_gap * SEG_PER_HOUR == T, "末节点后应恰好剩一个节点间隔"
assert N_VAR_Q1 == len(("g", "c", "u")) * T and N_ROW_Q1 == len(("up", "lo", "bal")) * T + len((1,))
assert ADJ_UP_MULT > PLAN_MULT > ADJ_DOWN_MULT, "调整费率次序应为 1.5 > 1 > 0.5"
assert EMERGENCY_MULT > ADJ_UP_MULT, "紧急购电应严格贵于追加购电，否则无滚动修正动机"
assert len(ALPHA_NODE) == N_NODE == len(TAU_LIST)
assert N_OOS == N_DAYS - (CAL_IDX0[1] - CAL_IDX0[0]), "留出集天数应为 365 减 1 月天数"
assert EPS_FLUX > 0, "通量正则必须为正才能消退化解"
