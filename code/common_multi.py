# -*- coding: utf-8 -*-
"""问题2/3/4 共用的落盘、校验与交付装配（避免四个脚本各写一遍）。

§12 要求问题4 复用问题2/3 的函数而非复制代码，本模块即那层复用面。
"""
from __future__ import annotations

import numpy as np

import deliver
import utils
from params import (T, S_MIN, S_MAX, E_MAX, N_DAYS, OOS_IDX0, SPEC_DATES, TOL,
                    ETA_C, ETA_D, ROOT, ANCHOR)

SPEC_ROWS0 = None      # 四个指定日期的 0 基行号，首次调用时按日期解析


def spec_rows(dates) -> list:
    """题面表3 四个指定日期在全年数组中的 0 基行号。"""
    ds = [str(x)[:10] for x in dates]
    out = []
    for want in SPEC_DATES:
        if want not in ds:
            raise AssertionError(f"指定日期 {want} 不在数据日期列内")
        out.append(ds.index(want))
    return out


def per_day_block(rec, M, dates, lo, hi, prefix) -> dict:
    """逐日聚合 + 逐日约束残差 + 四个指定日的整日轨迹，构成可审计的落盘块。"""
    idx = np.arange(lo, hi)
    o = {f"{prefix}_dates": [str(x)[:10] for x in np.asarray(dates)[idx]]}
    for k in ("plan_cost", "adjust_cost", "emergency_cost", "total_cost",
              "emergency_kwh", "curtail_kwh", "charge_kwh", "discharge_kwh",
              "purchase_kwh", "s0", "s_end", "soc_min", "soc_max", "lam",
              "balance_gap", "max_c", "max_u", "n_simultaneous", "soc_viol_up",
              "soc_viol_lo", "g_min", "gtilde_min", "l1_dev", "n_fallback",
              "load_act_kwh", "pv_act_kwh", "load_hat_kwh", "pv_hat_kwh"):
        o[f"{prefix}_daily_{k}"] = [float(x) for x in np.asarray(rec[k])[idx]]
    rows = spec_rows(dates)
    o[f"{prefix}_spec_dates"] = list(SPEC_DATES)
    o[f"{prefix}_spec_rows0"] = rows
    for name in ("g0", "g_tilde", "c", "u", "e", "w", "soc", "price",
                 "load_act", "pv_act"):
        o[f"{prefix}_spec_{name}"] = [[float(x) for x in M[name][r]] for r in rows]
    return o


def validate_year(rec, M, lo, hi, tag, closure=False) -> dict:
    """R1–R11 逐日复算（从矩阵重算，不看 LP 状态码）。"""
    v = {}
    n_bad_soc = n_bad_bal = n_bad_pow = n_bad_sim = 0
    max_traj_dev = max_bal = max_l1 = 0.0
    min_g = float("inf")
    for d in range(lo, hi):
        c, u, soc = M["c"][d], M["u"][d], M["soc"][d]
        recon = rec["s0"][d] + np.cumsum(ETA_C * c - u / ETA_D)
        max_traj_dev = max(max_traj_dev, float(np.abs(recon - soc).max()))
        if soc.max() > S_MAX + TOL["soc_kwh"] or soc.min() < S_MIN - TOL["soc_kwh"]:
            n_bad_soc += 1
        supply = M["g_tilde"][d] + (M["pv_act"][d] - M["w"][d]) + u - c + M["e"][d]
        gap = float(np.maximum(M["load_act"][d] - supply, 0.0).max())
        max_bal = max(max_bal, gap)
        if gap > TOL["balance_kwh"]:
            n_bad_bal += 1
        if max(c.max(), u.max()) > E_MAX + TOL["power_kwh"]:
            n_bad_pow += 1
        if (np.minimum(c, u) > TOL["simultaneous_kwh"]).any():
            n_bad_sim += 1
        min_g = min(min_g, float(M["g0"][d].min()), float(M["g_tilde"][d].min()))
        max_l1 = max(max_l1, float(rec["l1_dev"][d]))
        if d > lo:
            utils.check_carry(rec["s_end"][d - 1], rec["s0"][d], tag=f"{tag} d={d}")
    for nm, n in (("soc", n_bad_soc), ("balance", n_bad_bal),
                  ("power", n_bad_pow), ("simultaneous", n_bad_sim)):
        if n:
            raise AssertionError(f"{tag} {nm} 违反 {n} 天")
    if max_traj_dev > TOL["soc_kwh"]:
        raise AssertionError(f"{tag} 储电量轨迹与递推不符 {max_traj_dev}")
    if min_g < -TOL["nonneg_kwh"]:
        raise AssertionError(f"{tag} 购电量为负 {min_g}")
    if max_l1 > TOL["l1_identity_yuan"] * 1e6:
        raise AssertionError(f"{tag} ℓ1 恒等式偏差过大 {max_l1}")
    v["n_days_checked"] = hi - lo
    v["soc_traj_max_dev"] = max_traj_dev
    v["balance_max_gap"] = max_bal
    v["l1_max_dev"] = max_l1
    v["min_purchase"] = min_g
    v["n_violation_days"] = 0
    return v


def cost_additive_check(o, prefix, tag) -> dict:
    """R11：计划 + 调整 + 紧急 == 合计。"""
    return utils.check_cost_additive(
        [o[f"{prefix}_plan_cost_yuan"], o[f"{prefix}_adjust_cost_yuan"],
         o[f"{prefix}_emergency_cost_yuan"]], o[f"{prefix}_total_cost_yuan"], tag=tag)


def totals_to_out(tot, prefix) -> dict:
    """window_totals 的标量表改成带前缀的落盘键（防跨文件同名标量冲突）。"""
    m = {"plan_cost": "plan_cost_yuan", "adjust_cost": "adjust_cost_yuan",
         "adjust_up": "adjust_up_yuan", "adjust_down": "adjust_down_yuan",
         "emergency_cost": "emergency_cost_yuan", "total_cost": "total_cost_yuan",
         "emergency_kwh": "emergency_kwh", "curtail_kwh": "curtail_kwh",
         "charge_kwh": "charge_kwh", "discharge_kwh": "discharge_kwh",
         "purchase_kwh": "purchase_kwh", "load_act_kwh": "load_act_kwh",
         "pv_act_kwh": "pv_act_kwh", "soc_min": "soc_min_kwh",
         "soc_max": "soc_max_kwh", "balance_gap_max": "balance_gap_max",
         "n_simultaneous": "n_simultaneous", "soc_viol_up_max": "soc_viol_up_max",
         "soc_viol_lo_max": "soc_viol_lo_max", "max_c": "max_charge_kwh",
         "max_u": "max_discharge_kwh", "g_min": "g_min_kwh",
         "gtilde_min": "gtilde_min_kwh", "l1_dev_max": "l1_dev_max",
         "n_fallback": "n_fallback", "lam_min": "lam_min", "lam_max": "lam_max"}
    return {f"{prefix}_{v}": tot[k] for k, v in m.items()}


def write_workbook(path, tpl, dates, M, rec, lo, hi, with_adj) -> None:
    """按模板写多日工作簿（问题2/3/4-2/4-3）。"""
    idx = np.arange(lo, hi)
    import datetime as dt
    ds = [dt.datetime(int(str(x)[:4]), int(str(x)[5:7]), int(str(x)[8:10]))
          for x in np.asarray(dates)[idx]]
    deliver.write_result_multi(
        path, tpl, ds, M["price"][idx], M["g0"][idx], M["c"][idx], M["u"][idx],
        M["soc"][idx], np.asarray(rec["s0"])[idx], M["e"][idx],
        adj_mat=M["g_tilde"][idx] if with_adj else None)


def check_md(prefix, o, v, k, path) -> None:
    lines = [f"# {prefix} 自检", ""]
    for key in (f"{prefix}_total_cost_yuan", f"{prefix}_plan_cost_yuan",
                f"{prefix}_adjust_cost_yuan", f"{prefix}_emergency_cost_yuan",
                f"{prefix}_emergency_kwh", f"{prefix}_curtail_kwh"):
        if key in o:
            lines.append(f"- {key} = {o[key]:.2f}")
    lines += [f"- 校验天数 {v['n_days_checked']}，违反 {v['n_violation_days']} 天",
              f"- 储电量轨迹最大偏差 {v['soc_traj_max_dev']:.2e} kWh",
              f"- 供需平衡最大缺口 {v['balance_max_gap']:.2e} kWh",
              f"- ℓ1 恒等式最大偏差 {v['l1_max_dev']:.2e} 元", ""]
    lines += [f"- {kk}: {vv}" for kk, vv in k.items()]
    utils.TMP_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
