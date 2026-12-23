# -*- coding: utf-8 -*-
"""交付层：按 user_data/result*.xlsx 模板原样写六个竞赛工作簿（§5.5 / §10.2 R12–R14）。

⛔ 模板铁律：
  1. 表头一律从模板原样复制，包括手写体 '7:0-7:10'（第 42 列）与
     末两列 '23:50-0:00+1' / '0:00-0:10+1' 的错位写法。绝不规范化列名。
  2. 数据按**位置**填：第 j 个数据列放第 j 段的值（标签整体前移一段是模板自身的
     写法，附件2 表头同此约定，已由偏移实测确认对齐偏移为 0）。
  3. 日期列写 datetime，与模板一致（模板为 datetime.datetime(2025,2,1)）。
  4. 模板里「充放电量」「紧急购电量」是缩略示例（只给 2~4 天），真实交付要写满
     334 天；行数以 DATA_PROFILE.json 登记的模板行数为**模板**基准，不是交付基准。
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from params import ROOT, T, N_BLOCK, N_BLOCK_SEG, SEG_H, S_INIT

TPL_DIR = ROOT / "user_data"
OUT_DIR = ROOT
SH_PLAN, SH_ADJ, SH_CD, SH_EM = "计划购电量", "调整购电量", "充放电量", "紧急购电量"


def _tpl_header(fname: str, sheet: str) -> list:
    """取模板首行作为表头（原样，不做任何清洗）。"""
    d = pd.read_excel(TPL_DIR / fname, sheet_name=sheet, header=None)
    return d.iloc[0].tolist()


def _tpl_col0(fname: str, sheet: str) -> list:
    d = pd.read_excel(TPL_DIR / fname, sheet_name=sheet, header=None)
    return d.iloc[1:, 0].tolist()


def block_label(k: int) -> str:
    """表2 的 4 小时区间标签，如 '0:00-4:00'。"""
    h0, h1 = k * (N_BLOCK_SEG // 6), (k + 1) * (N_BLOCK_SEG // 6)
    return f"{h0}:00-{h1}:00"


def block_sums(arr: np.ndarray) -> list:
    """把 144 段序列按 6 个 4 小时区间求和。"""
    a = np.asarray(arr, float).reshape(N_BLOCK, N_BLOCK_SEG)
    return [float(x) for x in a.sum(axis=1)]


def merge_emergency(e: np.ndarray, eps: float = 1e-6) -> list:
    """把逐段紧急购电量并成连续区间（§6.5）。

    连续的 e_t > ε 段并为一组 [t1,t2]（1 基），输出区间 [(t1−1)Δ, t2Δ] 的
    '起-止' 标签与区间总量。全天无紧急购电则返回空列表（上报 '无'）。
    """
    e = np.asarray(e, float)
    out, t = [], 0
    n = e.size
    while t < n:
        if e[t] <= eps:
            t += 1
            continue
        j = t
        while j + 1 < n and e[j + 1] > eps:
            j += 1
        out.append({"seg1": t + 1, "seg2": j + 1,
                    "label": f"{_hm(t * SEG_H)}-{_hm((j + 1) * SEG_H)}",
                    "kwh": float(e[t:j + 1].sum())})
        t = j + 1
    return out


def _hm(hours: float) -> str:
    """小时浮点转 'H:MM'，24:00 保留为 '24:00'（不回卷成 0:00）。"""
    m = int(round(hours * 60))
    return f"{m // 60}:{m % 60:02d}"


def write_result1(path, g, c, u, soc, price) -> None:
    """result1.xlsx：144 段计划购电量 + 6 个 4 小时区间充放电量与两端储电量。"""
    hdr_p = _tpl_header("result1.xlsx", SH_PLAN)
    labels = _tpl_col0("result1.xlsx", SH_PLAN)
    plan = pd.DataFrame({hdr_p[0]: labels, hdr_p[1]: [float(x) for x in g]})

    hdr_c = _tpl_header("result1.xlsx", SH_CD)
    cs, us = block_sums(c), block_sums(u)
    soc_col = [None] * N_BLOCK
    soc_col[0] = float(S_INIT)
    soc_col[1] = float(np.asarray(soc, float)[-1])
    cd = pd.DataFrame({
        hdr_c[0]: [block_label(k) for k in range(N_BLOCK)],
        hdr_c[1]: cs, hdr_c[2]: us,
        hdr_c[3]: ["0:00", "24:00"] + [None] * (N_BLOCK - 2),
        hdr_c[4]: soc_col})
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        plan.to_excel(w, sheet_name=SH_PLAN, index=False)
        cd.to_excel(w, sheet_name=SH_CD, index=False)


def _wide_sheet(tpl_file, sheet, dates, mat, price_mat) -> pd.DataFrame:
    """写 334×(1+144+2) 宽表：日期 + 144 段 + 全天购电量 + 全天购电费。"""
    hdr = _tpl_header(tpl_file, sheet)
    mat = np.asarray(mat, float)
    rows = []
    for i, d in enumerate(dates):
        day = float(mat[i].sum())
        fee = float((np.asarray(price_mat, float)[i] * mat[i]).sum())
        rows.append([d] + [float(x) for x in mat[i]] + [day, fee])
    return pd.DataFrame(rows, columns=hdr)


def _cd_sheet(tpl_file, dates, c_mat, u_mat, soc_mat, s0_list) -> pd.DataFrame:
    """写「充放电量」：每天 6 个区间，日期只在当天首行，时刻两行 0:00/24:00。"""
    hdr = _tpl_header(tpl_file, SH_CD)
    rows = []
    for i, d in enumerate(dates):
        cs, us = block_sums(c_mat[i]), block_sums(u_mat[i])
        for k in range(N_BLOCK):
            rows.append([
                d if k == 0 else None,
                block_label(k), cs[k], us[k],
                dt.time(0, 0) if k == 0 else ("24:00" if k == 1 else None),
                float(s0_list[i]) if k == 0
                else (float(np.asarray(soc_mat[i], float)[-1]) if k == 1 else None)])
    return pd.DataFrame(rows, columns=hdr)


def _em_sheet(tpl_file, dates, e_mat) -> pd.DataFrame:
    """写「紧急购电量」：逐日合并区间，日期只在当天首行；全天无则写 '无'。"""
    hdr = _tpl_header(tpl_file, SH_EM)
    rows = []
    for i, d in enumerate(dates):
        segs = merge_emergency(e_mat[i])
        if not segs:
            rows.append([d, "无", 0.0])
            continue
        for j, s in enumerate(segs):
            rows.append([d if j == 0 else None, s["label"], s["kwh"]])
    return pd.DataFrame(rows, columns=hdr)


def write_result_multi(path, tpl_file, dates, price_mat, plan_mat, c_mat, u_mat,
                       soc_mat, s0_list, e_mat, adj_mat=None) -> None:
    """result2/3/4-2/4-3：宽表 + 充放电量 + 紧急购电量（result3/4-3 多一张调整表）。"""
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        _wide_sheet(tpl_file, SH_PLAN, dates, plan_mat, price_mat).to_excel(
            w, sheet_name=SH_PLAN, index=False)
        if adj_mat is not None:
            _wide_sheet(tpl_file, SH_ADJ, dates, adj_mat, price_mat).to_excel(
                w, sheet_name=SH_ADJ, index=False)
        _cd_sheet(tpl_file, dates, c_mat, u_mat, soc_mat, s0_list).to_excel(
            w, sheet_name=SH_CD, index=False)
        _em_sheet(tpl_file, dates, e_mat).to_excel(w, sheet_name=SH_EM, index=False)
