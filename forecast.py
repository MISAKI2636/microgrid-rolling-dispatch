# -*- coding: utf-8 -*-
"""预测层（MODELING_REPORT.md §4.2 / §4.3）。

三个预测器：
  1. 负载：同型最近日持续法（θ_d = 1[dow ∈ {4,5}]）。
  2. 光伏自建：近 3 日均值持续法 —— 问题2 唯一可用（禁读附件3）。
  3. 光伏组合：附件3 官方整点预报经 PCHIP 保形插值到段右端点，锚点取发布时刻
     **实测** 光伏，再与自建预报按节点 α_k 凸组合 —— 问题3/4 用。

⛔ 无泄漏铁律：
  - 预测第 d 天只允许用 j < d 的实测；节点 k 的锚点只取"右端点 ≤ h_k"的最后一段
    （0 基下标 h_k*6-1），绝不取 h_k*6（那一段在发布时刻尚未发生）。
  - 冷启动（第 1 天无同型历史 / 前 3 天不足 3 日光伏）回退到附件1 年均典型日曲线。
    该回退只影响 1 月预热，不进入 334 天留出集评估。
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator

from params import (T, SEG_H, SEG_PER_HOUR, HOURS_PER_DAY, RELEASE_HOURS, TAU0_LIST,
                    PV_PERSIST_DAYS, ALPHA_NODE, GRID, CAL_IDX0)

# 段右端点小时刻度：t(0 基) 段覆盖 [t*Δ, (t+1)*Δ]，右端点为 (t+1)*Δ
SEG_RIGHT_H = (np.arange(T) + 1) * SEG_H


def forecast_load(load_kw: np.ndarray, theta: np.ndarray, d: int,
                  fallback_kw: np.ndarray) -> np.ndarray:
    """同型最近日持续法：取 j<d 中 θ_j==θ_d 的最大 j 的实测负载曲线。"""
    for j in range(d - 1, -1, -1):
        if theta[j] == theta[d]:
            return load_kw[j].copy()
    return fallback_kw.copy()


def forecast_pv_self(pv_kw: np.ndarray, d: int, fallback_kw: np.ndarray) -> np.ndarray:
    """近 3 日均值持续法（§4.3）。

    冷启动：d=0 无任何历史，回退附件1 年均典型日；d=1,2 取已有的 1~2 天均值
    （而非回退典型日）。此约定经标定复现验证：α* 与段级 RMSE 三列同时精确复现
    §4.3 表（0.30/0.55/0.85/0.00 与 173.59/173.23/90.00/0.01）。
    """
    if d <= 0:
        return fallback_kw.copy()
    return pv_kw[max(0, d - PV_PERSIST_DAYS):d].mean(axis=0)


def pv_official_pchip(fc_kw_day: np.ndarray, pv_meas_day: np.ndarray, k: int) -> np.ndarray:
    """节点 k 的官方预报插值到 144 段右端点（§4.3）。

    插值节点 {h_k} ∪ {h_k+1..h_k+24} 小时，函数值 {发布时刻实测} ∪ {24 个整点预报}；
    求值点 {t*Δ ≥ h_k}，截断非负。返回 (144,)，h_k 之前的位置填 0（不参与组合）。
    """
    h_k = RELEASE_HOURS[k]
    anchor_idx = h_k * SEG_PER_HOUR - 1          # 右端点 == h_k 的那一段（最后一段实测）
    anchor = float(pv_meas_day[anchor_idx]) if anchor_idx >= 0 else 0.0
    xs = np.concatenate(([h_k], h_k + np.arange(1, HOURS_PER_DAY + 1, dtype=float)))
    ys = np.concatenate(([anchor], fc_kw_day[k].astype(float)))
    out = np.zeros(T)
    m = SEG_RIGHT_H >= h_k
    out[m] = np.clip(PchipInterpolator(xs, ys)(SEG_RIGHT_H[m]), 0.0, None)
    return out


def pv_combined(fc_kw_day: np.ndarray, pv_meas_day: np.ndarray,
                pv_self: np.ndarray, k: int, alpha: float) -> np.ndarray:
    """节点 k 的组合预报 α·官方 + (1−α)·自建（§4.3）。"""
    return alpha * pv_official_pchip(fc_kw_day, pv_meas_day, k) + (1.0 - alpha) * pv_self


def build_self_forecasts(a2: dict, a1: dict) -> dict:
    """全年逐日的负载/光伏自建预测（供问题2 与标定使用）。"""
    load, pv = a2["load_kw"], a2["pv_kw"]
    n = load.shape[0]
    return {
        "pv_self": np.vstack([forecast_pv_self(pv, d, a1["pv_kw"]) for d in range(n)]),
    }


def calibrate_alpha(a2: dict, a3: dict, pv_self: np.ndarray) -> dict:
    """1 月标定集上以 0.05 步长格搜 α_k，最小化 t ≥ τ_k 的段级均方误差（§4.3）。"""
    step = float(GRID["alpha_grid_step"])
    grid = np.round(np.arange(0.0, 1.0 + step / 2, step), 10)
    d0, d1 = CAL_IDX0
    d0 = max(d0, 1)      # d=0 是纯回退日（无任何历史），不进 α 标定集
    pv_meas, fc = a2["pv_kw"], a3["fc_kw"]
    best, rmse_tab, remain = [], [], []
    for k, tau0 in enumerate(TAU0_LIST):
        off = np.vstack([pv_official_pchip(fc[d], pv_meas[d], k) for d in range(d0, d1)])
        slf = pv_self[d0:d1]
        act = pv_meas[d0:d1]
        errs = []
        for a in grid:
            r = (a * off + (1 - a) * slf - act)[:, tau0:]
            errs.append(float(np.sqrt((r ** 2).mean())))
        i = int(np.argmin(errs))
        best.append(float(grid[i]))
        rmse_tab.append(errs[i])
        remain.append(float(act[:, tau0:].sum(axis=1).mean() * SEG_H))
    return {"alpha": best, "rmse_kw": rmse_tab, "remaining_pv_kwh": remain,
            "grid": grid.tolist()}


def pv_forecast_nodes(a2: dict, a3: dict, pv_self_d: np.ndarray, d: int,
                      alpha=None) -> list:
    """第 d 天四个节点的组合光伏预报列表（长度 4，各 (144,)）。"""
    al = ALPHA_NODE if alpha is None else alpha
    return [pv_combined(a3["fc_kw"][d], a2["pv_kw"][d], pv_self_d, k, al[k])
            for k in range(len(RELEASE_HOURS))]
