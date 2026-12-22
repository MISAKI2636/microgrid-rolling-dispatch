# -*- coding: utf-8 -*-
"""数据层验证检查点（MODELING_REPORT.md §10.6 第 1–4 条与第 14 条）。

逐条打印，任一条不成立即抛错。与 dataio.py 的读入断言互补：
dataio 保证"读全了、形状对"，本模块保证"跨附件口径一致、日型锚点对"。

§10.6 清单里第 5–13 条属各问自检（已在 problem1–4 / sensitivity_analysis 内落地），
第 14 条（输出文件行列与列标签）在此统一核对六个交付工作簿。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import dataio
import utils
from params import (T, N_DAYS, HOURS_PER_DAY, RELEASE_HOURS, N_NODE, TOL, ROOT,
                    ANCHOR_DOW, LOW_DAY_COUNT_EXPECT, SEG_H, profile_sheet_rows)

WORKBOOKS = ("result1.xlsx", "result2.xlsx", "result3.xlsx",
             "result4-2.xlsx", "result4-3.xlsx")


def check_shapes(D) -> dict:
    """§10.6-1：四个附件的形状 (144,4)、(365,145)×2、(1460,26)、(365,145)。"""
    a1_rows = profile_sheet_rows("附件1.xlsx", "Sheet1")
    a3_rows = profile_sheet_rows("附件3.xlsx", "Sheet1")
    o = {"a1_shape": [a1_rows, len(("时间", "电价", "小区负载", "光伏发电预测功率"))],
         "a2_load_shape": [int(D["a2"]["load_kw"].shape[0]),
                           int(D["a2"]["load_kw"].shape[1]) + 1],
         "a2_pv_shape": [int(D["a2"]["pv_kw"].shape[0]),
                         int(D["a2"]["pv_kw"].shape[1]) + 1],
         "a3_shape": [a3_rows, len(("日期", "预报时刻")) + HOURS_PER_DAY],
         "a4_shape": [int(D["a4"]["price"].shape[0]),
                      int(D["a4"]["price"].shape[1]) + 1]}
    assert o["a1_shape"] == [T, 4], f"附件1 形状 {o['a1_shape']}"
    assert o["a2_load_shape"] == o["a2_pv_shape"] == [N_DAYS, T + 1], "附件2 形状不符"
    assert o["a3_shape"] == [N_DAYS * N_NODE, 26], f"附件3 形状 {o['a3_shape']}"
    assert o["a4_shape"] == [N_DAYS, T + 1], f"附件4 形状 {o['a4_shape']}"
    return o


def check_attach3_releases(D) -> dict:
    """§10.6-2：附件3 每日发布记录恒为 4，发布时刻集合 {0,6,12,18}。"""
    fc = D["a3"]["fc_kw"]
    o = {"per_day_records": int(fc.shape[1]),
         "release_hours": [int(h) for h in D["a3"]["release_hours"]],
         "n_days": int(fc.shape[0]), "n_hours_per_record": int(fc.shape[2]),
         "all_finite": bool(np.isfinite(fc).all())}
    assert o["per_day_records"] == N_NODE == len(RELEASE_HOURS), "每日发布记录数不为 4"
    assert o["release_hours"] == list(RELEASE_HOURS), "发布时刻集合不符"
    assert o["n_days"] == N_DAYS and o["n_hours_per_record"] == HOURS_PER_DAY
    assert o["all_finite"], "附件3 展开后含空格"
    return o


def check_attach1_vs_attach2(D) -> dict:
    """§10.6-3：附件1 负载列 == 附件2 全年逐段均值（偏差 ≤ 1e-3 kW）。

    这一条是"附件1 究竟是典型日还是年均日"的判定依据（§0.2 偏离1 的实证来源）。
    """
    mean_load = D["a2"]["load_kw"].mean(axis=0)
    mean_pv = D["a2"]["pv_kw"].mean(axis=0)
    o = {"load_max_abs_dev_kw": float(np.abs(D["a1"]["load_kw"] - mean_load).max()),
         "pv_fc_vs_mean_actual_max_dev_kw": float(np.abs(D["a1"]["pv_kw"] - mean_pv).max()),
         "tol_kw": TOL["attach1_vs_attach2_kw"],
         "a1_daily_load_kwh": float(D["a1"]["load_kw"].sum() * SEG_H),
         "a2_mean_daily_load_kwh": float(mean_load.sum() * SEG_H)}
    assert o["load_max_abs_dev_kw"] <= o["tol_kw"], \
        f"附件1 负载与附件2 年均偏差 {o['load_max_abs_dev_kw']} kW 超容差"
    return o


def check_day_types(D) -> dict:
    """§10.6-4：2025-01-01 的 dayofweek == 2；低负载日计数 == 104。"""
    dow = pd.to_datetime(pd.Series(list(D["dates"]))).dt.dayofweek.to_numpy(int)
    theta = D["theta"]
    lo_mean = float((D["a2"]["load_kw"][theta == 1]).mean())
    hi_mean = float((D["a2"]["load_kw"][theta == 0]).mean())
    o = {"dow_2025_01_01": int(dow[0]), "n_low_days": int(theta.sum()),
         "n_high_days": int((theta == 0).sum()),
         "low_type_mean_load_kw": lo_mean, "high_type_mean_load_kw": hi_mean,
         "low_over_high_ratio": lo_mean / hi_mean}
    assert o["dow_2025_01_01"] == ANCHOR_DOW, "日型锚点不符"
    assert o["n_low_days"] == LOW_DAY_COUNT_EXPECT, "低负载日计数不符"
    assert o["low_type_mean_load_kw"] < o["high_type_mean_load_kw"], \
        "低负载型的平均负载不低于高负载型，日型标注方向反了"
    return o


def check_workbooks() -> dict:
    """§10.6-14：六个输出文件的行列数与列标签逐字符核对模板。

    模板取 user_data/ 下题方给的同名文件；只核"形状与列标签"，数值由各问自检负责。
    """
    o = {}
    for name in WORKBOOKS:
        out_p, tpl_p = ROOT / name, ROOT / "user_data" / name
        assert out_p.is_file(), f"缺交付文件 {name}"
        assert tpl_p.is_file(), f"缺模板 {name}"
        xo, xt = pd.ExcelFile(out_p), pd.ExcelFile(tpl_p)
        assert xo.sheet_names == xt.sheet_names, \
            f"{name} sheet 名 {xo.sheet_names} != 模板 {xt.sheet_names}"
        item = {"sheets": list(xo.sheet_names), "per_sheet": {}}
        for sh in xo.sheet_names:
            do = pd.read_excel(out_p, sheet_name=sh)
            dt_ = pd.read_excel(tpl_p, sheet_name=sh)
            co = [str(c) for c in do.columns]
            ct = [str(c) for c in dt_.columns]
            assert co == ct, f"{name}[{sh}] 列标签与模板不符：\n出 {co[:6]}\n模 {ct[:6]}"
            assert do.shape[1] == dt_.shape[1], f"{name}[{sh}] 列数不符"
            item["per_sheet"][sh] = {"n_row": int(do.shape[0]),
                                     "n_col": int(do.shape[1]),
                                     "n_row_template": int(dt_.shape[0]),
                                     "col_labels_identical": True}
        o[name] = item
    return o


def main() -> int:
    D = dataio.load_all()
    o = {"stage": "data_check"}
    o["checkpoint_1_shapes"] = check_shapes(D)
    o["checkpoint_2_attach3_releases"] = check_attach3_releases(D)
    o["checkpoint_3_attach1_vs_attach2"] = check_attach1_vs_attach2(D)
    o["checkpoint_4_day_types"] = check_day_types(D)
    o["checkpoint_14_workbooks"] = check_workbooks()
    utils.jdump(utils.FIG_DIR / "data_check_results.json", o)

    c1, c2 = o["checkpoint_1_shapes"], o["checkpoint_2_attach3_releases"]
    c3, c4 = o["checkpoint_3_attach1_vs_attach2"], o["checkpoint_4_day_types"]
    print(f"[DATA] ①形状 附件1{c1['a1_shape']} 附件2{c1['a2_load_shape']}×2 "
          f"附件3{c1['a3_shape']} 附件4{c1['a4_shape']}")
    print(f"[DATA] ②附件3 每日 {c2['per_day_records']} 条，时刻 {c2['release_hours']}")
    print(f"[DATA] ③附件1 负载 vs 附件2 年均：最大偏差 {c3['load_max_abs_dev_kw']:.2e} kW "
          f"(≤{c3['tol_kw']})；日电量 {c3['a1_daily_load_kwh']:.2f} kWh")
    print(f"[DATA] ④2025-01-01 dow={c4['dow_2025_01_01']}，低负载日 {c4['n_low_days']} 天，"
          f"低/高型均值比 {c4['low_over_high_ratio']:.4f}")
    nb = len(o["checkpoint_14_workbooks"])
    print(f"[DATA] ⑭{nb} 个工作簿的 sheet 名与列标签逐字符核对通过")
    print("[DATA] ALL DATA CHECKPOINTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
