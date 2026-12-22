# -*- coding: utf-8 -*-
"""§9.2 敏感性与鲁棒性：参数、方案、结构三层扫描（十行全覆盖）。

⛔ 纪律（§9.2 末段）：凡对照方案优于主方案者必须如实落盘并标注，不得省略。
⛔ 标定纪律（§9.1）：全部格搜只在 1 月窗口内完成，留出集只用于报告最终值。

标定窗取 1 月的 d∈[1,31)（0 基）。第 0 天光伏自建预报无任何历史、回退附件1 年均
典型日，其紧急购电量是后续日子的 4 倍以上，属纯预热噪声，不进标定集（与 §4.3 的
α 标定窗一致）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import dataio
import forecast
import lp
import rollout
import utils
from params import (N_DAYS, T, SEG_H, OOS_IDX0, CAL_IDX0, RHO_A1, RHO_A4, GRID,
                    ALPHA_NODE, TAU0_LIST, EPS_FLUX, TOL, S_MIN, S_MAX, S_INIT,
                    E_MAX, CAP_KWH, N_OOS, ETA)

SENS_CAL = (1, 31)          # 敏感性标定窗（0 基半开），跳过纯回退日 d=0


def _run(D, pm, pvs, lo, hi, **kw) -> dict:
    """在给定窗口跑一次并取标量口径（n_days 只跑到 hi，省一半时间）。"""
    rec, M = rollout.run_year(D, pm, kw.pop("rho", RHO_A1), pvs, n_days=hi, **kw)
    t = rollout.window_totals(rec, lo, hi)
    t["_rec"] = rec
    t["_M"] = M
    return t


def _row(t, **extra) -> dict:
    o = {"plan_cost_yuan": t["plan_cost"], "adjust_cost_yuan": t["adjust_cost"],
         "emergency_cost_yuan": t["emergency_cost"], "total_cost_yuan": t["total_cost"],
         "emergency_kwh": t["emergency_kwh"], "curtail_kwh": t["curtail_kwh"],
         "charge_kwh": t["charge_kwh"], "discharge_kwh": t["discharge_kwh"],
         "soc_daily_mean_kwh": t["soc_daily_mean"],
         "n_simultaneous": t["n_simultaneous"]}
    o.update(extra)
    return o


def sweep_rho(D, pm, pvs, grid, lo, hi, lam_fixed=None, tag="") -> list:
    """参数层第 1 行：ρ 扫描。返回逐 ρ 行，并标出内点最优。"""
    out = []
    for rho in grid:
        t = _run(D, pm, pvs, lo, hi, rho=float(rho), lam_fixed=lam_fixed)
        out.append(_row(t, rho_kwh=float(rho)))
    best = min(out, key=lambda x: x["total_cost_yuan"])
    for x in out:
        x["is_best"] = x["rho_kwh"] == best["rho_kwh"]
        x["rel_worse"] = x["total_cost_yuan"] / best["total_cost_yuan"] - 1.0
    return out


def sweep_joint(D, pm, pvs, rho_grid, lam_grid, lo, hi) -> list:
    """参数层：(ρ,λ) 联合扫描 —— §6.3 表的完整复算。"""
    out = []
    for rho in rho_grid:
        for lam in lam_grid:
            t = _run(D, pm, pvs, lo, hi, rho=float(rho), lam_fixed=float(lam))
            out.append(_row(t, rho_kwh=float(rho), lam=float(lam)))
    best = min(out, key=lambda x: x["total_cost_yuan"])
    for x in out:
        x["is_best"] = (x["rho_kwh"], x["lam"]) == (best["rho_kwh"], best["lam"])
    return out


def sweep_eps(D, pm, pvs, lo, hi, rho) -> list:
    """参数层第 3 行：通量正则 ε 开/关（§5.3 口径 —— 留出集 334 天，问题2 口径）。

    ⛔ 判据必须落在**日前 LP 自己的** (c_plan,u_plan) 上：实时物理规则按构造不可能
    同段同时充放，看实时 c/u 恒得 0，等于把这条检验做成了永真式。
    同时给出退化解的等效耗散量 (1/η−η)·min(c,u)，证明 2218 段不是数值残差。
    """
    out = []
    for eps in (EPS_FLUX, 0.0):
        t = _run(D, pm, pvs, lo, hi, rho=rho, eps=float(eps))
        M = t["_M"]
        both = np.minimum(M["c_plan"][lo:hi], M["u_plan"][lo:hi])
        act = both > TOL["simultaneous_kwh"]
        out.append(_row(t, eps=float(eps), n_simultaneous_seg=int(act.sum()),
                        n_simultaneous_realtime=t["n_simultaneous"],
                        share_simultaneous=float(act.sum()) / t["n_seg_total"],
                        max_common_kwh=float(both.max()),
                        dissipation_kwh=float((1.0 / ETA - ETA) * both.sum()),
                        plan_lp_cost_yuan=t["plan_lp_cost"]))
    base = [x for x in out if x["eps"] == EPS_FLUX][0]
    off = [x for x in out if x["eps"] == 0.0][0]
    for x in out:
        x["cost_rel_change_vs_eps_on"] = (x["total_cost_yuan"]
                                          / base["total_cost_yuan"] - 1.0)
        x["plan_lp_cost_rel_change_vs_eps_on"] = (x["plan_lp_cost_yuan"]
                                                  / base["plan_lp_cost_yuan"] - 1.0)
    off["n_sim_reduced_to"] = base["n_simultaneous_seg"]
    return out


# ---------------------------------------------------------------- 方案层：预测器
def _acc(hat_kw, act_kw) -> dict:
    """日电量 MAE / 相对误差 / 段级 RMSE 三指标（§4.2 / §4.3 口径）。"""
    dh = hat_kw.sum(axis=1) * SEG_H
    da = act_kw.sum(axis=1) * SEG_H
    return {"mae_kwh": float(np.abs(dh - da).mean()),
            "rel": float(np.abs(dh - da).mean() / da.mean()),
            "rmse_kw": float(np.sqrt(((hat_kw - act_kw) ** 2).mean()))}


def load_forecaster_variants(D, lo, hi) -> list:
    """方案层第 1 行：四种负载预测器（§4.2 表，留出集 334 天口径）。

    预测器精度是**纯报告量**，不参与任何参数选择，故按 §4.2 在留出集上评估不违反
    §9.1 的留出纪律（被选中的预测器族在标定期即已确定）。
    ⛔ §9.2 报告纪律：同型近 4 日均值的段级 RMSE 优于采用项，必须如实标出。
    """
    load, th = D["a2"]["load_kw"], np.asarray(D["theta"])
    fb = D["a1"]["load_kw"]
    n = load.shape[0]
    out = {}
    same1 = np.vstack([forecast.forecast_load(load, th, d, fb) for d in range(n)])
    out["同型最近日（采用）"] = same1

    def same_mean(k):
        rows = []
        for d in range(n):
            js = [j for j in range(d - 1, -1, -1) if th[j] == th[d]][:k]
            rows.append(load[js].mean(axis=0) if js else fb.copy())
        return np.vstack(rows)

    out[f"同型近 4 日均值"] = same_mean(4)
    out[f"同型近 14 日均值"] = same_mean(14)
    out["不分型近 7 日均值"] = np.vstack(
        [load[max(0, d - 7):d].mean(axis=0) if d else fb.copy() for d in range(n)])
    rows = []
    base = None
    for name, hat in out.items():
        a = _acc(hat[lo:hi], load[lo:hi])
        a["name"] = name
        rows.append(a)
        if base is None:
            base = a
    b_rel = min(a["rel"] for a in rows)
    b_rmse = min(a["rmse_kw"] for a in rows)
    for a in rows:
        a["rel_vs_adopted"] = a["rel"] / base["rel"]
        a["rmse_vs_adopted"] = a["rmse_kw"] / base["rmse_kw"]
        a["is_best_rel"] = a["rel"] == b_rel
        a["is_best_rmse"] = a["rmse_kw"] == b_rmse
        a["beats_adopted_on_rmse"] = a["rmse_kw"] < base["rmse_kw"] - 1e-12
    return rows


def pv_forecaster_variants(D, pvs, lo, hi) -> list:
    """方案层第 2 行：四种光伏预测器（§4.3 表，留出集 334 天口径）。"""
    pv = D["a2"]["pv_kw"]
    off0 = np.vstack([forecast.pv_official_pchip(D["a3"]["fc_kw"][d], pv[d], 0)
                      for d in range(pv.shape[0])])
    prev1 = np.vstack([pv[d - 1] if d else D["a1"]["pv_kw"] for d in range(pv.shape[0])])
    a0 = float(ALPHA_NODE[0])
    variants = [("官方 0:00 预报", off0), ("前 1 日持续", prev1),
                ("前 3 日均值（问题2 采用）", pvs),
                (f"{a0:.1f} 官方 + {1 - a0:.1f} 自建（问题3/4 采用）",
                 a0 * off0 + (1 - a0) * pvs)]
    rows = []
    for name, hat in variants:
        a = _acc(hat[lo:hi], pv[lo:hi])
        a["name"] = name
        rows.append(a)
    best = min(rows, key=lambda x: x["rel"])
    for a in rows:
        a["is_best"] = a["name"] == best["name"]
    return rows


def alpha_grid_detail(D, pvs) -> dict:
    """参数层第 4 行：α_k 的 [0,1] 步长 0.05 全格搜曲线（供 fig_tornado / 复核）。"""
    cal = forecast.calibrate_alpha(D["a2"], D["a3"], pvs)
    d0, d1 = max(CAL_IDX0[0], 1), CAL_IDX0[1]
    curves = []
    for k, tau0 in enumerate(TAU0_LIST):
        off = np.vstack([forecast.pv_official_pchip(D["a3"]["fc_kw"][d],
                                                    D["a2"]["pv_kw"][d], k)
                         for d in range(d0, d1)])
        slf, act = pvs[d0:d1], D["a2"]["pv_kw"][d0:d1]
        rm = []
        for a in cal["grid"]:
            r = (a * off + (1 - a) * slf - act)[:, tau0:]
            rm.append(float(np.sqrt((r ** 2).mean())))
        curves.append({"node": k, "alpha_star": cal["alpha"][k],
                       "rmse_at_star_kw": cal["rmse_kw"][k], "rmse_curve_kw": rm})
    return {"grid": cal["grid"], "alpha_star": cal["alpha"],
            "rmse_kw": cal["rmse_kw"], "remaining_pv_kwh": cal["remaining_pv_kwh"],
            "curves": curves}


def realtime_strategy_variants(D, pm, pvs, lo, hi, rho) -> list:
    """方案层第 3 行：实时策略 物理规则 / MPC λ_rt∈{0,0.40}（§6.4 表）。"""
    rows = []
    t = _run(D, pm, pvs, lo, hi, rho=rho, lam_fixed=0.0)
    rows.append(_row(t, name="电池优先物理规则（主方法）", strategy="rule", lam_rt=None))
    for lam_rt in (0.40, 0.0):
        t = _run(D, pm, pvs, lo, hi, rho=rho, lam_fixed=0.0, rt="mpc",
                 lam_rt=float(lam_rt))
        rows.append(_row(t, name=f"接收视界 MPC，λ_rt={lam_rt:.2f}",
                         strategy="mpc", lam_rt=float(lam_rt)))
    base = rows[0]["total_cost_yuan"]
    for r in rows:
        r["rel_vs_rule"] = r["total_cost_yuan"] / base - 1.0
        r["beats_main_method"] = r["total_cost_yuan"] < base - 1e-9
    return rows


def margin_form_variants(D, pm, pvs, lo, hi) -> list:
    """结构层第 1 行：裕度形态 对称 / 仅下界 / 仅上界（§6.2 表）。"""
    forms = [("对称 1200/1200", 1200.0, 1200.0), ("仅下界 1200/0", 1200.0, 0.0),
             ("仅上界 0/1200", 0.0, 1200.0), ("仅下界 2400/0", 2400.0, 0.0),
             ("仅下界 3200/0", 3200.0, 0.0)]
    rows = []
    for name, rlo, rhi in forms:
        t = _run(D, pm, pvs, lo, hi, rho=rlo, rho_hi=rhi, lam_fixed=0.0)
        rows.append(_row(t, name=name, rho_lo=rlo, rho_hi=rhi))
    sym = rows[0]["total_cost_yuan"]
    for r in rows:
        r["rel_vs_symmetric"] = r["total_cost_yuan"] / sym - 1.0
    return rows


def terminal_condition_variants(D, pm, pvs, lo, hi, rho) -> list:
    """结构层第 2 行：终端条件 日闭合 / 自由 + 水价（§6.3）。"""
    rows = []
    t = _run(D, pm, pvs, lo, hi, rho=rho, closure=True, lam_fixed=0.0)
    rows.append(_row(t, name="日闭合 S_T=S_0（无水价）", closure=True, lam="—"))
    t = _run(D, pm, pvs, lo, hi, rho=rho, lam_fixed=0.0)
    rows.append(_row(t, name="自由终端，无水价", closure=False, lam=0.0))
    t = _run(D, pm, pvs, lo, hi, rho=rho)
    rows.append(_row(t, name="自由终端 + 自适应水价（采用）", closure=False,
                     lam=float(t["lam_min"])))
    base = rows[-1]["total_cost_yuan"]
    for r in rows:
        r["rel_vs_adopted"] = r["total_cost_yuan"] / base - 1.0
    return rows


def node_subset_variants(D, pm, pvs, lo, hi, rho) -> list:
    """结构层第 3 行：节点子集（§7.5，与问题3 同口径）。"""
    rows = []
    for sub in GRID["node_subsets"]:
        sub = list(sub)
        t = _run(D, pm, pvs, lo, hi, rho=rho, use_nodes=bool(sub), node_subset=sub,
                 plan_alpha0=ALPHA_NODE[0] if sub else None)
        rows.append(_row(t, subset=sub, n_nodes=len(sub),
                         label="仅0:00（=问题2）" if not sub else "0:00+" + "+".join(
                             f"{TAU0_LIST[i] // 6}:00" for i in sub)))
    best = min(r["total_cost_yuan"] for r in rows)
    for r in rows:
        r["rel_worse"] = r["total_cost_yuan"] / best - 1.0
    return rows


# ------------------------------------------------------- §9.1 信息因果性哨兵
def leakage_sentinels(D, pm, pvs, d0=1, n=20) -> dict:
    """只把**第 d 天自己**的真值整行置 NaN 重跑，日前计划须逐元素不变。

    口径要点：污染必须逐日单独做，只置第 d 行。若一次性把 [d0,d0+n) 全置 NaN，则
    第 d+1 天的预测器会合法地读到已被污染的第 d 天历史，NaN 传到 LP 右端项直接抛错，
    那检出的不是同日泄漏而是哨兵自己越界。

    三条通道分别检验（任一处变化即为读了同日真值）：
      1) 负载预测 L̂_d —— 只允许用 j<d 的同型日；
      2) 光伏自建预测 P̂^self_d —— 只允许用 j<d 的近 3 日；
      3) 节点 k 的组合预报与 g̃ —— 只允许看 t<τ_k 的当日真值，t≥τ_k 置 NaN。
    另记 nan_reached_lp：若 NaN 渗进 LP 右端项，linprog 会拒解，这本身就是泄漏证据。
    """
    out = {"d0": int(d0), "n_days": int(n), "nan_reached_lp": 0}
    dev_load = dev_pvself = dev_plan = 0.0
    for d in range(d0, d0 + n):
        price, lam = pm[d], lp.water_value(pm[d])
        la = D["a2"]["load_kw"].copy(); pa = D["a2"]["pv_kw"].copy()
        la[d] = np.nan; pa[d] = np.nan          # 只毒化当日，历史保持干净
        lh_a = forecast.forecast_load(D["a2"]["load_kw"], D["theta"], d, D["a1"]["load_kw"])
        lh_b = forecast.forecast_load(la, D["theta"], d, D["a1"]["load_kw"])
        pv_a = forecast.forecast_pv_self(D["a2"]["pv_kw"], d, D["a1"]["pv_kw"])
        pv_b = forecast.forecast_pv_self(pa, d, D["a1"]["pv_kw"])
        dev_load = max(dev_load, float(np.abs(lh_a - lh_b).max()))
        dev_pvself = max(dev_pvself, float(np.abs(pv_a - pv_b).max()))
        try:
            g_a = lp.dayahead_lp(price, lh_a * SEG_H, pv_a * SEG_H, S_INIT,
                                 rho=RHO_A1, lam=lam)["g"]
            g_b = lp.dayahead_lp(price, lh_b * SEG_H, pv_b * SEG_H, S_INIT,
                                 rho=RHO_A1, lam=lam)["g"]
            dev_plan = max(dev_plan, float(np.abs(g_a - g_b).max()))
        except ValueError:                       # NaN 渗进右端项 = 读了当日真值
            out["nan_reached_lp"] += 1
    out["load_forecast_max_dev_kw"] = dev_load
    out["pv_self_forecast_max_dev_kw"] = dev_pvself
    out["dayahead_plan_max_dev_kwh"] = dev_plan

    # 节点 k：只把 t ≥ τ_k 的当日真值置 NaN，组合预报与 g̃ 须不变
    nd, nf = {}, {}
    for k in rollout.CORRECTION_NODES:
        b = TAU0_LIST[k]
        dv = df = 0.0
        for d in range(d0, d0 + n):
            lam = lp.water_value(pm[d])
            lh = forecast.forecast_load(D["a2"]["load_kw"], D["theta"], d,
                                        D["a1"]["load_kw"]) * SEG_H
            g0 = lp.dayahead_lp(pm[d], lh, pvs[d] * SEG_H, S_INIT, rho=RHO_A1,
                                lam=lam)["g"]
            pv_a = D["a2"]["pv_kw"][d].copy()
            pv_b = pv_a.copy(); pv_b[b:] = np.nan
            f_a = forecast.pv_combined(D["a3"]["fc_kw"][d], pv_a, pvs[d], k,
                                       ALPHA_NODE[k]) * SEG_H
            f_b = forecast.pv_combined(D["a3"]["fc_kw"][d], pv_b, pvs[d], k,
                                       ALPHA_NODE[k]) * SEG_H
            df = max(df, float(np.abs(f_a - f_b).max()))
            r_a = lp.node_lp(pm[d], g0, lh, f_a, S_INIT, b, rho=RHO_A1, lam=lam)["g_tilde"]
            r_b = lp.node_lp(pm[d], g0, lh, f_b, S_INIT, b, rho=RHO_A1, lam=lam)["g_tilde"]
            dv = max(dv, float(np.abs(r_a - r_b).max()))
        nd[f"node{k}_tau0_{b}"] = dv
        nf[f"node{k}_tau0_{b}"] = df
    out["node_forecast_max_dev_kwh"] = nf
    out["node_plan_max_dev_kwh"] = nd
    out["max_dev_overall_kwh"] = max([dev_load, dev_pvself, dev_plan]
                                     + list(nd.values()) + list(nf.values()))
    return out


def forecast_residual_quantiles(D, pvs, lo, hi) -> dict:
    """§13 预测区间：段级与日电量残差（实测 − 预测）的经验分位。"""
    load, pv = D["a2"]["load_kw"], D["a2"]["pv_kw"]
    th, fb = np.asarray(D["theta"]), D["a1"]["load_kw"]
    lh = np.vstack([forecast.forecast_load(load, th, d, fb)
                    for d in range(load.shape[0])])
    off0 = np.vstack([forecast.pv_official_pchip(D["a3"]["fc_kw"][d], pv[d], 0)
                      for d in range(pv.shape[0])])
    ph = ALPHA_NODE[0] * off0 + (1 - ALPHA_NODE[0]) * pvs
    o = {}
    for nm, r in (("load_seg_kwh", (load - lh)[lo:hi] * SEG_H),
                  ("pv_seg_kwh", (pv - ph)[lo:hi] * SEG_H),
                  ("netload_seg_kwh", ((load - pv) - (lh - ph))[lo:hi] * SEG_H),
                  ("load_daily_kwh", ((load - lh)[lo:hi] * SEG_H).sum(1)),
                  ("pv_daily_kwh", ((pv - ph)[lo:hi] * SEG_H).sum(1))):
        f = r.ravel()
        o[nm] = {"mean": float(f.mean()), "std": float(f.std(ddof=1)),
                 "q05": float(np.quantile(f, 0.05)), "q95": float(np.quantile(f, 0.95)),
                 "q025": float(np.quantile(f, 0.025)),
                 "q975": float(np.quantile(f, 0.975))}
    # 1 小时（6 段）滑窗内净负载被低估的最大累计量 —— ρ 的独立结构性佐证
    und = ((load - pv) - (lh - ph))[lo:hi] * SEG_H
    k = 6
    csum = np.cumsum(np.pad(und, ((0, 0), (1, 0))), axis=1)
    win = csum[:, k:] - csum[:, :-k]
    mx = win.max(axis=1)
    o["worst_hour_cum_shortfall_kwh"] = {
        "median": float(np.median(mx)), "q95": float(np.quantile(mx, 0.95)),
        "max": float(mx.max()),
        "note": f"ρ*(附件1)={RHO_A1:.0f} 与 ρ*(附件4)={RHO_A4:.0f} 夹住 95 分位"}
    return o


# ------------------------------------------------- §6.3 水价的留出集检验
def lambda_holdout(D, pm, pvs, grid, lo, hi) -> tuple:
    """λ 的留出集表（§6.3 末表）：日均储电量对 λ 的单调性在此判定。

    留出集只用于**报告**，不用于选参（λ 的选择在 1 月联合扫描里已完成，§9.1）。
    返回 (逐 λ 行, 自适应口径的 (rec, M))，后者供约束活动度表复用。
    """
    rows = []
    for lam in grid:
        t = _run(D, pm, pvs, lo, hi, rho=RHO_A1, lam_fixed=float(lam))
        rows.append(_row(t, lam=float(lam), mode="fixed"))
    t = _run(D, pm, pvs, lo, hi, rho=RHO_A1)
    rows.append(_row(t, lam=float(t["lam_min"]), mode="adaptive"))
    return rows, (t["_rec"], t["_M"])


def constraint_activity(t, M, lo, hi) -> dict:
    """§9.4 约束活动度与变量取值范围（留出集，问题2 口径）。"""
    n = t["n_seg_total"]
    return {"n_seg_total": n,
            "n_active_soc_lo": t["n_act_lo"], "share_soc_lo": t["n_act_lo"] / n,
            "n_active_soc_hi": t["n_act_hi"], "share_soc_hi": t["n_act_hi"] / n,
            "n_active_power": t["n_act_pow"], "share_power": t["n_act_pow"] / n,
            "n_simultaneous": t["n_simultaneous"],
            "g_plan_min_kwh": float(M["g0"][lo:hi].min()),
            "g_plan_max_kwh": float(M["g0"][lo:hi].max()),
            "soc_min_kwh": t["soc_min"], "soc_max_kwh": t["soc_max"],
            "curtail_kwh": t["curtail_kwh"],
            "soc_daily_mean_kwh": t["soc_daily_mean"],
            "max_charge_kwh": t["max_c"], "max_discharge_kwh": t["max_u"],
            "swing_share_of_capacity": (S_MAX - S_MIN) / CAP_KWH}


def monotonic_probes(rho_rows, lam_rows, node_rows, rho_star_a1, rho_star_a4) -> list:
    """§9.4 五条可机器核对的单调关系，逐条给 observed_sign 与逐点差分明细。

    符号口径：observed_sign = sign(Σ 相邻差分)，并单独记 strict（每一步同号）。
    """
    def diffs(xs):
        return [b - a for a, b in zip(xs, xs[1:])]

    def pack(more, then, exp, xs, note):
        dd = diffs(xs)
        s = float(np.sign(sum(dd))) if dd else 0.0
        return {"more": more, "then": then, "expect_sign": exp,
                "observed_sign": s, "series": [float(x) for x in xs],
                "diffs": [float(x) for x in dd],
                "strict": bool(dd) and all((x > 0) == (exp > 0) and x != 0 for x in dd),
                "weak": bool(dd) and all((x >= 0) if exp > 0 else (x <= 0) for x in dd),
                "pass": s == exp, "note": note}

    rr = sorted(rho_rows, key=lambda x: x["rho_kwh"])
    lr = [x for x in lam_rows if x["mode"] == "fixed"]
    lr = sorted(lr, key=lambda x: x["lam"])
    nr = sorted(node_rows, key=lambda x: x["n_nodes"])
    return [
        pack("rho", "cost_plan", 1, [x["plan_cost_yuan"] for x in rr],
             "裕度收紧计划自由度，计划购电费必升（1 月，λ=0）"),
        pack("rho", "cost_emergency", -1, [x["emergency_cost_yuan"] for x in rr],
             "裕度留出放电能力，紧急购电费必降（1 月，λ=0）"),
        pack("lambda_water", "soc_daily_mean", 1, [x["soc_daily_mean_kwh"] for x in lr],
             "水价越高越倾向留电，日均储电量必升（留出集，ρ=900）"),
        pack("n_nodes_enabled", "emergency_energy", -1, [x["emergency_kwh"] for x in nr],
             "启用节点越多信息越足，紧急购电量单调不增（留出集）"),
        pack("price_volatility", "rho_star", 1, [rho_star_a1, rho_star_a4],
             "波动放大使最优裕度上移：附件1 的 900 → 附件4 的 1200（各自 1 月标定）"),
    ]


def bound_direction_probes(D, pm, pvs, d0=1, n=8, delta=200.0) -> list:
    """§10.8 合同的界方向探针：把界值本身推 +δ，看最优目标量的符号。

    LP 对偶事实：目标关于**上界**的偏导 ≤ 0（放宽上界不可能变贵），
    关于**下界**的偏导 ≥ 0（抬高下界不可能变便宜）。故
      claim=upper ⇒ probe_delta_sign < 0，claim=lower ⇒ > 0，
    与 _utils/logic_audit.py 的判据同向。四个界各自用能表达该界的入参实现：
      soc_max ← rho_hi 反向（+δ 于 S_max 等于 −δ 于 rho_hi）
      soc_min ← rho   同向（+δ 于 S_min 等于 +δ 于 rho_lo）
      power_per_segment ← e_max
      adjust_down_bound ← node_lp 的 v 上界比例（v ≤ κ·g⁰，κ=1±δ/g⁰ 口径下取比例）
    每个探针在 n 天上累加目标量之差，避免个别日该界不活动导致 0 差分。
    """
    base_rho = RHO_A1
    acc = {k: [0.0, 0.0] for k in ("soc_max", "soc_min", "power", "adjust_down")}
    for d in range(d0, d0 + n):
        price = pm[d]
        lam = lp.water_value(price)
        lh, ph = rollout._day_forecasts(D, pvs, d)
        base = lp.dayahead_lp(price, lh, ph, S_INIT, rho=base_rho, lam=lam)
        # S_max ← rho_hi：S_max 抬高 δ 等价于上界裕度减 δ
        up = lp.dayahead_lp(price, lh, ph, S_INIT, rho=base_rho, lam=lam,
                            rho_hi=base_rho - delta)
        acc["soc_max"][0] += base["plan_cost"]; acc["soc_max"][1] += up["plan_cost"]
        # S_min ← rho_lo：S_min 抬高 δ 等价于下界裕度加 δ
        lo_ = lp.dayahead_lp(price, lh, ph, S_INIT, rho=base_rho + delta, lam=lam,
                             rho_hi=base_rho)
        acc["soc_min"][0] += base["plan_cost"]; acc["soc_min"][1] += lo_["plan_cost"]
        # Ē ← e_max：功率上限抬高 δ
        pw = lp.dayahead_lp(price, lh, ph, S_INIT, rho=base_rho, lam=lam,
                            e_max=E_MAX + delta)
        acc["power"][0] += base["plan_cost"]; acc["power"][1] += pw["plan_cost"]
        # v ≤ g⁰ ← v_scale：下调上界整体抬高 10%（节点1，用实测储电量口径的近似初值）
        b = TAU0_LIST[rollout.CORRECTION_NODES[0]]
        pv_n = forecast.pv_forecast_nodes(D["a2"], D["a3"], pvs[d], d)
        arg = (price, base["g"], lh, pv_n[rollout.CORRECTION_NODES[0]] * SEG_H,
               float(base["soc"][b - 1]), b)
        n0 = lp.node_lp(*arg, rho=base_rho, lam=lam)
        n1 = lp.node_lp(*arg, rho=base_rho, lam=lam, v_scale=1.1)
        cost0 = lp.cost_three_part(price, base["g"],
                                   np.concatenate([base["g"][:b], n0["g_tilde"]]),
                                   np.concatenate([np.zeros(b), n0["e"]]))["total_cost"]
        cost1 = lp.cost_three_part(price, base["g"],
                                   np.concatenate([base["g"][:b], n1["g_tilde"]]),
                                   np.concatenate([np.zeros(b), n1["e"]]))["total_cost"]
        acc["adjust_down"][0] += cost0; acc["adjust_down"][1] += cost1

    def row(q, claim, val, key, unit, how):
        b, p = acc[key]
        dv = p - b
        return {"quantity": q, "claim": claim, "value": val, "unit": unit,
                "delta_bound": float(delta), "objective_base_yuan": float(b),
                "objective_perturbed_yuan": float(p), "objective_delta_yuan": float(dv),
                "probe_delta_sign": int(np.sign(dv)) if abs(dv) > TOL["cost_additive_yuan"] else 0,
                "n_days": int(n), "how": how}

    return [
        row("soc_max", "upper", float(S_MAX), "soc_max", "kWh",
            f"S_max 抬高 {delta:.0f} kWh（等价 rho_hi 减 {delta:.0f}），计划费用应降"),
        row("soc_min", "lower", float(S_MIN), "soc_min", "kWh",
            f"S_min 抬高 {delta:.0f} kWh（等价 rho_lo 加 {delta:.0f}），计划费用应升"),
        row("power_per_segment", "upper", float(E_MAX), "power", "kWh",
            f"Ē 抬高 {delta:.0f} kWh/段，计划费用应降"),
        row("adjust_down_bound", "upper", None, "adjust_down", "kWh",
            "下调上界 v ≤ g⁰ 抬到 1.1·g⁰，节点后总成本应降"),
    ]


# ------------------------------------------------------- fig_tornado_sens
def tornado(rho_rows, lam_joint, eps_rows, rt_rows, form_rows, term_rows,
            node_rows, load_rows, pv_rows) -> list:
    """单因子扰动的成本变化量（相对各自基准口径），按 |Δ| 降序。

    ⚠ 两个基准口径不可混：ρ/λ/ε/实时策略/裕度形态/终端条件都在**问题2 口径**
    （无节点）上比；节点子集在**问题3 口径**上比。故每行显式带 base 字段，
    绘图时按 base 分组，不得把两组的 Δ 画在同一根零线上。
    """
    def find(rows, key, val):
        return [x for x in rows if abs(x[key] - val) < 1e-9][0]

    out = []
    b_rho = find(rho_rows, "rho_kwh", RHO_A1)["total_cost_yuan"]
    for r in rho_rows:
        if r["rho_kwh"] != RHO_A1:
            out.append({"factor": "备用裕度 ρ", "level": f"{r['rho_kwh']:.0f} kWh",
                        "base": "q2_cal_lam0", "base_cost_yuan": b_rho,
                        "cost_yuan": r["total_cost_yuan"],
                        "delta_yuan": r["total_cost_yuan"] - b_rho})
    # λ 的基准取平台值 0.55：§6.3 已证自适应规则 λ_d=η·π̄_d 复现该行数值
    lj = sorted([x for x in lam_joint if abs(x["rho_kwh"] - RHO_A1) < 1e-9],
                key=lambda x: x["lam"])
    lam_base = max(x["lam"] for x in lj if x["total_cost_yuan"]
                   == min(y["total_cost_yuan"] for y in lj))
    b_lam = find(lj, "lam", lam_base)["total_cost_yuan"]
    for r in lj:
        if abs(r["lam"] - lam_base) > 1e-9:
            out.append({"factor": "终端水价 λ", "level": f"{r['lam']:.2f} 元/kWh",
                        "base": f"q2_cal_rho900_lam{lam_base:.2f}",
                        "base_cost_yuan": b_lam,
                        "cost_yuan": r["total_cost_yuan"],
                        "delta_yuan": r["total_cost_yuan"] - b_lam})
    b_eps = [x for x in eps_rows if x["eps"] > 0][0]["total_cost_yuan"]
    for r in eps_rows:
        if r["eps"] == 0.0:
            out.append({"factor": "通量正则 ε", "level": "关（0）",
                        "base": "q2_cal_eps_on", "base_cost_yuan": b_eps,
                        "cost_yuan": r["total_cost_yuan"],
                        "delta_yuan": r["total_cost_yuan"] - b_eps})
    b_rt = rt_rows[0]["total_cost_yuan"]
    for r in rt_rows[1:]:
        out.append({"factor": "实时策略", "level": r["name"],
                    "base": "q2_cal_rule", "base_cost_yuan": b_rt,
                    "cost_yuan": r["total_cost_yuan"],
                    "delta_yuan": r["total_cost_yuan"] - b_rt})
    b_fm = form_rows[0]["total_cost_yuan"]
    for r in form_rows[1:]:
        out.append({"factor": "裕度形态", "level": r["name"],
                    "base": "q2_cal_symmetric", "base_cost_yuan": b_fm,
                    "cost_yuan": r["total_cost_yuan"],
                    "delta_yuan": r["total_cost_yuan"] - b_fm})
    b_tc = term_rows[-1]["total_cost_yuan"]
    for r in term_rows[:-1]:
        out.append({"factor": "终端条件", "level": r["name"],
                    "base": "q2_cal_free_adaptive", "base_cost_yuan": b_tc,
                    "cost_yuan": r["total_cost_yuan"],
                    "delta_yuan": r["total_cost_yuan"] - b_tc})
    b_ns = [x for x in node_rows if x["n_nodes"] == len(rollout.CORRECTION_NODES)][0]
    for r in node_rows:
        if r["n_nodes"] != len(rollout.CORRECTION_NODES):
            out.append({"factor": "节点子集", "level": r["label"],
                        "base": "q3_oos_all_nodes",
                        "base_cost_yuan": b_ns["total_cost_yuan"],
                        "cost_yuan": r["total_cost_yuan"],
                        "delta_yuan": r["total_cost_yuan"] - b_ns["total_cost_yuan"]})
    # 预测器只有精度指标、无费用口径，单独给相对误差倍数（绘图分面用）
    for rows, nm in ((load_rows, "负载预测器"), (pv_rows, "光伏预测器")):
        b = rows[0]["rel"] if nm.startswith("负载") else [
            x for x in rows if x["is_best"]][0]["rel"]
        for r in rows:
            out.append({"factor": nm, "level": r["name"], "base": "forecast_rel_err",
                        "base_cost_yuan": None, "cost_yuan": None,
                        "delta_yuan": None, "rel_err": r["rel"],
                        "rel_err_ratio": r["rel"] / b})
    out.sort(key=lambda x: -abs(x["delta_yuan"] or 0.0))
    return out


def logic_probes(bounds, mono) -> dict:
    """§10.8 合同要求的机器可读探针块（logic_audit.py --stage code 直接读）。"""
    return {"bounds": [{"quantity": b["quantity"], "claim": b["claim"],
                        "probe_delta_sign": b["probe_delta_sign"],
                        "objective_delta_yuan": b["objective_delta_yuan"],
                        "how": b["how"]} for b in bounds],
            "monotonic": [{"more": m["more"], "then": m["then"],
                           "expect_sign": m["expect_sign"],
                           "observed_sign": m["observed_sign"],
                           "expect_dir": "worse" if m["expect_sign"] > 0 else "better",
                           "series": m["series"]} for m in mono]}


# ------------------------------------------------------------------ 装配
def solve() -> dict:
    D = dataio.load_all()
    pvs = forecast.build_self_forecasts(D["a2"], D["a1"])["pv_self"]
    pm1 = np.tile(D["a1"]["price"], (N_DAYS, 1))
    c0, c1 = SENS_CAL
    lo, hi = OOS_IDX0
    o = {"cal_window_0based": [c0, c1], "oos_window_0based": [lo, hi],
         "cal_note": "d=0 为纯回退日（无光伏历史），紧急购电为后续 4 倍以上，不进标定集"}

    # ---- 参数层（1 月标定窗）----
    o["sens_rho_sweep"] = sweep_rho(D, pm1, pvs, GRID["rho_sweep_kwh"], c0, c1,
                                    lam_fixed=0.0)
    o["sens_rho_joint"] = sweep_joint(D, pm1, pvs, GRID["rho_joint_sweep_kwh"],
                                      GRID["lambda_sweep"], c0, c1)
    o["sens_alpha_grid"] = alpha_grid_detail(D, pvs)
    # ε 的判据在 §5.3 是留出集 334 天、问题2 口径（退化顶点只在日前 LP 解里出现）
    o["sens_eps"] = sweep_eps(D, pm1, pvs, lo, hi, RHO_A1)

    # ---- 方案层（预测器精度为纯报告量，按 §4.2/§4.3 在留出集评估）----
    o["sens_load_forecasters"] = load_forecaster_variants(D, lo, hi)
    o["sens_pv_forecasters"] = pv_forecaster_variants(D, pvs, lo, hi)
    o["sens_realtime_strategy"] = realtime_strategy_variants(D, pm1, pvs, c0, c1, RHO_A1)

    # ---- 结构层 ----
    o["sens_margin_form"] = margin_form_variants(D, pm1, pvs, c0, c1)
    o["sens_terminal_condition"] = terminal_condition_variants(D, pm1, pvs, c0, c1, RHO_A1)
    o["sens_node_subsets"] = node_subset_variants(D, pm1, pvs, lo, hi, RHO_A1)

    # ---- §6.3 水价留出集表 + §9.4 约束活动度（自适应口径复用同一次全年跑）----
    lam_rows, (rec_a, M_a) = lambda_holdout(D, pm1, pvs, GRID["lambda_sweep"], lo, hi)
    o["sens_lambda_holdout"] = lam_rows
    t_a = rollout.window_totals(rec_a, lo, hi)
    o["sens_constraint_activity"] = constraint_activity(t_a, M_a, lo, hi)

    # ---- §9.1 信息因果性哨兵 + §13 残差分位 ----
    o["sens_leakage_sentinels"] = leakage_sentinels(D, pm1, pvs)
    o["sens_forecast_residual_quantiles"] = forecast_residual_quantiles(D, pvs, lo, hi)

    # ---- §9.4 单调性与界方向 ----
    q4 = utils.jload(utils.FIG_DIR / "problem_4_results.json")
    o["sens_bound_probes"] = bound_direction_probes(D, pm1, pvs)
    o["sens_monotonic"] = monotonic_probes(o["sens_rho_sweep"], lam_rows,
                                          o["sens_node_subsets"], RHO_A1,
                                          float(q4["q4_rho_star_kwh"]))
    o["logic_probes"] = logic_probes(o["sens_bound_probes"], o["sens_monotonic"])

    # ---- fig_tornado_sens ----
    o["sens_tornado"] = tornado(o["sens_rho_sweep"], o["sens_rho_joint"], o["sens_eps"],
                                o["sens_realtime_strategy"], o["sens_margin_form"],
                                o["sens_terminal_condition"], o["sens_node_subsets"],
                                o["sens_load_forecasters"], o["sens_pv_forecasters"])
    # 对照优于主方案者必须显式登记（§9.2 报告纪律）
    o["sens_comparators_beating_main"] = [
        {"layer": "实时策略", "name": r["name"], "rel_vs_main": r["rel_vs_rule"],
         "reason_still_main": "MPC 需额外标定 λ_rt；λ_rt=0 时劣 3% 以上，"
                              "优势不稳健且每日多解 144 次 LP"}
        for r in o["sens_realtime_strategy"] if r.get("beats_main_method")]
    return o


def validate(o) -> dict:
    """把 §9.4 的三条单调性、活动度区间与哨兵零偏差做成硬断言。"""
    v = {}
    for m in o["sens_monotonic"]:
        assert m["observed_sign"] == m["expect_sign"], \
            f"单调关系破坏：{m['more']}↑ ⇒ {m['then']} 符号 {m['observed_sign']}，" \
            f"应为 {m['expect_sign']}；序列 {m['series']}"
    v["monotonic_all_pass"] = True
    v["monotonic_strict"] = {f"{m['more']}->{m['then']}": m["strict"]
                             for m in o["sens_monotonic"]}
    for b in o["sens_bound_probes"]:
        want = -1 if b["claim"] == "upper" else 1
        assert b["probe_delta_sign"] == want, \
            f"界方向反：{b['quantity']} 声明 {b['claim']}，探针符号 {b['probe_delta_sign']}"
    v["bound_probes_all_pass"] = True

    a = o["sens_constraint_activity"]
    assert a["n_seg_total"] == N_OOS * T, f"段总数 {a['n_seg_total']} ≠ {N_OOS}×{T}"
    assert a["n_simultaneous"] == 0, f"同时充放 {a['n_simultaneous']} 段"
    assert 0.01 < a["share_soc_lo"] < 0.20, f"下界活动率 {a['share_soc_lo']:.2%} 越界"
    assert a["share_soc_hi"] > a["share_soc_lo"], "上界活动率应高于下界"
    assert 0.05 < a["share_power"] < 0.40, f"功率触限率 {a['share_power']:.2%} 越界"
    assert a["g_plan_min_kwh"] >= -TOL["nonneg_kwh"], "计划购电量为负"
    assert a["curtail_kwh"] > 0, "免费弃光必被用到"
    assert abs(a["soc_min_kwh"] - S_MIN) < TOL["soc_kwh"] and \
        abs(a["soc_max_kwh"] - S_MAX) < TOL["soc_kwh"], "储电量两界均应触及"
    assert a["max_charge_kwh"] <= E_MAX + TOL["power_kwh"], "充电超 Ē"
    v["activity"] = {k: a[k] for k in ("share_soc_lo", "share_soc_hi", "share_power",
                                       "n_simultaneous")}

    s = o["sens_leakage_sentinels"]
    assert s["max_dev_overall_kwh"] <= 0.0, f"信息泄漏：最大偏差 {s['max_dev_overall_kwh']}"
    v["leakage_max_dev_kwh"] = s["max_dev_overall_kwh"]

    e = o["sens_eps"]
    off = [x for x in e if x["eps"] == 0.0][0]
    on = [x for x in e if x["eps"] > 0][0]
    assert on["n_simultaneous_seg"] == 0, \
        f"ε 开启后日前 LP 仍有 {on['n_simultaneous_seg']} 段同时充放"
    assert off["n_simultaneous_seg"] > 0, "ε 关闭应暴露退化顶点，否则该正则无必要"
    assert off["dissipation_kwh"] > 1.0, "退化解等效耗散过小，不足以判定为真退化"
    assert abs(off["plan_lp_cost_rel_change_vs_eps_on"]) < TOL["eps_cost_rel"], \
        (f"ε 引入代价 {off['plan_lp_cost_rel_change_vs_eps_on']:.2e} 超 "
         f"{TOL['eps_cost_rel']:.0e}")
    v["eps_degenerate_seg_off"] = off["n_simultaneous_seg"]
    v["eps_degenerate_share_off"] = off["share_simultaneous"]
    v["eps_dissipation_kwh_off"] = off["dissipation_kwh"]
    v["eps_plan_cost_rel_change"] = off["plan_lp_cost_rel_change_vs_eps_on"]
    v["eps_total_cost_rel_change"] = off["cost_rel_change_vs_eps_on"]

    # ρ 严格 U 形：内点最优
    rr = sorted(o["sens_rho_sweep"], key=lambda x: x["rho_kwh"])
    best = min(rr, key=lambda x: x["total_cost_yuan"])
    assert rr[0]["rho_kwh"] < best["rho_kwh"] < rr[-1]["rho_kwh"], \
        f"ρ 最优在端点 {best['rho_kwh']}，备用裕度将失去依据"
    v["rho_star_cal_lam0"] = best["rho_kwh"]
    v["rho_endpoint_worse"] = [rr[0]["rel_worse"], rr[-1]["rel_worse"]]

    # 自适应水价复现平台值（§10.8 等价声明）
    lam_rows = o["sens_lambda_holdout"]
    ad = [x for x in lam_rows if x["mode"] == "adaptive"][0]
    plateau = min(x["total_cost_yuan"] for x in lam_rows if x["mode"] == "fixed")
    rel = abs(ad["total_cost_yuan"] - plateau) / plateau
    assert rel < 1e-6, f"自适应水价未复现平台值：相对差 {rel:.2e}"
    v["adaptive_vs_plateau_rel"] = rel
    v["lambda_soc_daily_mean_range"] = [
        min(x["soc_daily_mean_kwh"] for x in lam_rows if x["mode"] == "fixed"),
        max(x["soc_daily_mean_kwh"] for x in lam_rows if x["mode"] == "fixed")]

    # 结构层：双侧裕度必需、自由终端 + 水价必需
    fm = o["sens_margin_form"]
    assert all(r["rel_vs_symmetric"] > 0 for r in fm[1:]), "非对称裕度形态未劣于对称"
    v["margin_form_all_worse_than_symmetric"] = True
    tc = o["sens_terminal_condition"]
    assert all(r["rel_vs_adopted"] > 0 for r in tc[:-1]), "自由终端+水价未优于对照"
    v["terminal_adopted_best"] = True

    # 方案层：日型分层必需（不分型劣化 >10 倍），采用项在日电量口径最优
    lf = o["sens_load_forecasters"]
    assert lf[0]["is_best_rel"], "采用的负载预测器在日电量口径不是最优"
    unstrat = [r for r in lf if r["name"].startswith("不分型")][0]
    assert unstrat["rel_vs_adopted"] > 10.0, \
        f"不分型仅劣化 {unstrat['rel_vs_adopted']:.1f} 倍，日型分层的必要性未被证实"
    v["load_unstratified_ratio"] = unstrat["rel_vs_adopted"]
    v["load_worst_ratio"] = max(r["rel_vs_adopted"] for r in lf)
    # §4.2 的权衡必须如实登记：段级 RMSE 更优者存在但日电量 MAE 更差
    v["load_beats_adopted_on_rmse"] = [
        {"name": r["name"], "rmse_ratio": r["rmse_vs_adopted"],
         "mae_ratio": r["mae_kwh"] / lf[0]["mae_kwh"]}
        for r in lf if r["beats_adopted_on_rmse"]]
    pf = o["sens_pv_forecasters"]
    assert pf[-1]["is_best"], "光伏组合预报未取最优"
    assert pf[2]["rel"] < pf[0]["rel"], "自建持续法应优于官方 0:00 预报（α₀=0.30 的依据）"
    v["pv_best_rel"] = pf[-1]["rel"]
    v["pv_self_vs_official"] = pf[2]["rel"] / pf[0]["rel"]
    return v


def main() -> int:
    o = solve()
    v = validate(o)
    o["validation"] = v
    utils.jdump(utils.FIG_DIR / "sensitivity_results.json", o)

    rr = sorted(o["sens_rho_sweep"], key=lambda x: x["rho_kwh"])
    a = o["sens_constraint_activity"]
    print(f"[SENS] cal window {o['cal_window_0based']} rho* (λ=0) = "
          f"{v['rho_star_cal_lam0']:.0f} kWh，端点劣化 "
          f"{v['rho_endpoint_worse'][0]:.2%}/{v['rho_endpoint_worse'][1]:.2%}")
    print(f"[SENS] joint (ρ,λ) best = "
          f"{[(x['rho_kwh'], x['lam']) for x in o['sens_rho_joint'] if x['is_best']]}")
    print(f"[SENS] eps off: degenerate plan segs = {v['eps_degenerate_seg_off']} "
          f"({v['eps_degenerate_share_off']:.2%}), dissipation "
          f"{v['eps_dissipation_kwh_off']:.0f} kWh, plan cost rel change "
          f"{v['eps_plan_cost_rel_change']:.2e}")
    print(f"[SENS] activity: soc_lo {a['share_soc_lo']:.2%} soc_hi {a['share_soc_hi']:.2%} "
          f"power {a['share_power']:.2%} simultaneous {a['n_simultaneous']} "
          f"/{a['n_seg_total']} segs")
    print(f"[SENS] soc_daily_mean over λ = {v['lambda_soc_daily_mean_range']}, "
          f"adaptive vs plateau rel = {v['adaptive_vs_plateau_rel']:.2e}")
    print(f"[SENS] leakage sentinel max dev = {v['leakage_max_dev_kwh']:.3e} kWh")
    print(f"[SENS] monotonic 5/5 pass, strict = {v['monotonic_strict']}")
    print(f"[SENS] bound probes = "
          f"{[(b['quantity'], b['probe_delta_sign']) for b in o['sens_bound_probes']]}")
    print(f"[SENS] comparators beating main = "
          f"{[(x['name'], round(x['rel_vs_main'], 5)) for x in o['sens_comparators_beating_main']]}")
    print(f"[SENS] tornado rows = {len(o['sens_tornado'])}, "
          f"load worst ratio = {v['load_worst_ratio']:.1f}x, "
          f"pv best rel = {v['pv_best_rel']:.4f}")
    print("[SENS] ALL SENSITIVITY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
