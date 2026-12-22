# -*- coding: utf-8 -*-
"""数据层：四个附件的显式读取 + 行数/结构断言 + 日类型标注（MODELING_REPORT.md §3/§4.2/§12）。

铁律（§12）：
  1. 每个 read_excel 都显式写 sheet_name，禁止依赖"默认只读首表"。
  2. 行数一律与 DATA_PROFILE.json 登记值对断，不靠记忆手填。
  3. 列标签一律原样保留（附件2/4 表头混着 datetime.time 与 '0:00+1' 字符串，
     模板还有 '7:0-7:10' 这种手写体），只按位置取值，绝不规范化。
  4. 功率一律以 kW 返回；换算成 kWh/段由模型层显式乘 SEG_H，避免口径悄悄漂移。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from params import (ROOT, T, N_DAYS, SEG_PER_HOUR, HOURS_PER_DAY, RELEASE_HOURS,
                    LOW_TYPE_DOW, ANCHOR_DOW, LOW_DAY_COUNT_EXPECT,
                    profile_sheet_rows, profile_sheet_names)

DATA_DIR = ROOT / "user_data"
A1, A2, A3, A4 = "附件1.xlsx", "附件2.xlsx", "附件3.xlsx", "附件4.xlsx"

SHEET_LOAD = "小区负载"
SHEET_PV = "光伏发电实际功率"
SHEET1 = "Sheet1"
COL_PRICE, COL_LOAD, COL_PVF = "电价", "小区负载", "光伏发电预测功率"


def _read(fname: str, sheet: str) -> pd.DataFrame:
    """显式指定 sheet 读取，并与 DATA_PROFILE.json 登记行数对断。"""
    df = pd.read_excel(DATA_DIR / fname, sheet_name=sheet)
    want = profile_sheet_rows(fname, sheet)
    if len(df) != want:
        raise AssertionError(f"{fname}[{sheet}] 读到 {len(df)} 行，DATA_PROFILE 登记 {want} 行")
    return df


def _check_all_sheets_seen(fname: str, used: list) -> None:
    """核对"有没有漏读表"：建档里的 sheet 必须都在本次读取清单内。"""
    have = profile_sheet_names(fname)
    missing = [s for s in have if s not in used]
    if missing:
        raise AssertionError(f"{fname} 建档有 {have}，本次只读了 {used}，漏读 {missing}")


def load_attach1() -> dict:
    """附件1 典型日：电价(元/kWh)、负载(kW)、光伏预测(kW)，144 段；时间列为右端点。"""
    df = _read(A1, SHEET1)
    _check_all_sheets_seen(A1, [SHEET1])
    for c in (COL_PRICE, COL_LOAD, COL_PVF):
        if c not in df.columns:
            raise AssertionError(f"{A1} 缺列 {c}，实有 {list(df.columns)}")
    out = {
        "price": df[COL_PRICE].to_numpy(float),
        "load_kw": df[COL_LOAD].to_numpy(float),
        "pv_kw": df[COL_PVF].to_numpy(float),
        "time_labels": [str(x) for x in df["时间"].tolist()],
    }
    for k in ("price", "load_kw", "pv_kw"):
        if out[k].shape != (T,):
            raise AssertionError(f"{A1} {k} 形状 {out[k].shape} != ({T},)")
        if not np.isfinite(out[k]).all():
            raise AssertionError(f"{A1} {k} 含 NaN/Inf")
    return out


def _wide_year(fname: str, sheet: str) -> tuple:
    """读 365×(1+144) 宽表：返回 (日期索引, 144 列数值矩阵, 原始列标签)。

    列位置 j(1..144) 对应"右端点 = j*10min"的那一段（已由标定实测确认偏移为 0）。
    """
    df = _read(fname, sheet)
    dates = pd.to_datetime(df.iloc[:, 0])
    mat = df.iloc[:, 1:].to_numpy(float)
    if mat.shape != (N_DAYS, T):
        raise AssertionError(f"{fname}[{sheet}] 数值块 {mat.shape} != ({N_DAYS},{T})")
    if not np.isfinite(mat).all():
        raise AssertionError(f"{fname}[{sheet}] 含 NaN/Inf")
    if dates.iloc[0].strftime("%Y-%m-%d") != "2025-01-01":
        raise AssertionError(f"{fname}[{sheet}] 首行日期 {dates.iloc[0]} 非 2025-01-01")
    if (dates.diff().dt.days.iloc[1:] != 1).any():
        raise AssertionError(f"{fname}[{sheet}] 日期非逐日连续")
    return dates, mat, list(df.columns)


def load_attach2() -> dict:
    """附件2 全年实测：负载 kW 与光伏实际功率 kW，各 365×144。"""
    d_load, load, lab = _wide_year(A2, SHEET_LOAD)
    d_pv, pv, _ = _wide_year(A2, SHEET_PV)
    _check_all_sheets_seen(A2, [SHEET_LOAD, SHEET_PV])
    if not d_load.equals(d_pv):
        raise AssertionError(f"{A2} 两张表日期列不一致")
    return {"dates": d_load, "load_kw": load, "pv_kw": pv, "col_labels": lab}


def load_attach4() -> dict:
    """附件4 全年分时电价 元/kWh，365×144。"""
    dates, price, lab = _wide_year(A4, SHEET1)
    _check_all_sheets_seen(A4, [SHEET1])
    return {"dates": dates, "price": price, "col_labels": lab}


def load_attach3() -> dict:
    """附件3 官方光伏逐时预报：(365, 4, 24) kW。

    日期列只在每天首行有值、其余 1095 格为空，必须 ffill 才能补齐 4 条发布记录，
    否则 groupby 会静默丢掉 3/4 的数据（§12）。
    """
    df = _read(A3, SHEET1)
    _check_all_sheets_seen(A3, [SHEET1])
    dates = pd.to_datetime(df["日期"].ffill(), format="mixed")
    if dates.isna().any():
        raise AssertionError(f"{A3} 日期 ffill 后仍有空值")
    hh = df["预报时刻"].astype(str).str.split(":").str[0].astype(int)
    if sorted(hh.unique().tolist()) != sorted(RELEASE_HOURS):
        raise AssertionError(f"{A3} 发布时刻 {sorted(hh.unique())} != {sorted(RELEASE_HOURS)}")
    fc_cols = [f"预报{h}小时" for h in range(1, HOURS_PER_DAY + 1)]
    missing = [c for c in fc_cols if c not in df.columns]
    if missing:
        raise AssertionError(f"{A3} 缺预报列 {missing}")

    day_idx = {d: i for i, d in enumerate(sorted(dates.unique()))}
    if len(day_idx) != N_DAYS:
        raise AssertionError(f"{A3} ffill 后仅 {len(day_idx)} 个日期，应为 {N_DAYS}")
    hour_idx = {h: k for k, h in enumerate(RELEASE_HOURS)}

    arr = np.full((N_DAYS, len(RELEASE_HOURS), HOURS_PER_DAY), np.nan)
    vals = df[fc_cols].to_numpy(float)
    for r in range(len(df)):
        arr[day_idx[dates.iloc[r]], hour_idx[hh.iloc[r]], :] = vals[r]
    if not np.isfinite(arr).all():
        n_bad = int((~np.isfinite(arr)).sum())
        raise AssertionError(f"{A3} 展开后有 {n_bad} 个空格，说明存在缺发布或重复发布")
    return {"dates": pd.Series(sorted(dates.unique())), "fc_kw": arr,
            "release_hours": list(RELEASE_HOURS)}


def day_types(dates: pd.Series) -> np.ndarray:
    """日类型标注（§4.2）：dow ∈ {4,5} 记为低负载型（θ=1），其余为高负载型。"""
    dow = pd.to_datetime(pd.Series(list(dates))).dt.dayofweek.to_numpy(int)
    if dow[0] != ANCHOR_DOW:
        raise AssertionError(f"2025-01-01 的 dayofweek={dow[0]}，标定锚点为 {ANCHOR_DOW}")
    theta = np.isin(dow, sorted(LOW_TYPE_DOW)).astype(int)
    if len(theta) == N_DAYS and int(theta.sum()) != LOW_DAY_COUNT_EXPECT:
        raise AssertionError(f"低负载日 {int(theta.sum())} 天，标定登记 {LOW_DAY_COUNT_EXPECT} 天")
    return theta


def load_all() -> dict:
    """一次读齐四个附件并做完结构断言，返回给预测层/模型层的唯一数据入口。"""
    a1, a2, a3, a4 = load_attach1(), load_attach2(), load_attach3(), load_attach4()
    if not a2["dates"].equals(a4["dates"]):
        raise AssertionError("附件2 与附件4 日期列不一致")
    if not a2["dates"].reset_index(drop=True).equals(a3["dates"].reset_index(drop=True)):
        raise AssertionError("附件2 与附件3 日期列不一致")
    return {"a1": a1, "a2": a2, "a3": a3, "a4": a4,
            "dates": a2["dates"], "theta": day_types(a2["dates"])}
