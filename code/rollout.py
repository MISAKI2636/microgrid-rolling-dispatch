# -*- coding: utf-8 -*-
"""全年滚动引擎：问题2（日前 + 实时）与问题3（日前 + 四节点重优化 + 实时）共用。

⛔ 问题4 必须复用本模块（§12：禁止把问题2/3 的代码复制一遍改电价），
   差异只由 price_mat / rho / use_nodes 三个入参表达。

落盘策略：365×144 的逐日矩阵体积过大（JSON 会到数十 MB），故
  - JSON 存逐日聚合量 + 逐日**约束残差极值**（审计据此复算每一天每一约束）；
  - 完整矩阵存 .npz，供交付层写工作簿与绘图阶段取用。
"""
from __future__ import annotations

import numpy as np

import forecast
import lp
import utils
from params import (T, SEG_H, S_INIT, S_MIN, S_MAX, E_MAX, ETA_C, ETA_D, N_DAYS,
                    EMERGENCY_MULT, ADJ_DOWN_MULT, ADJ_UP_MULT, TAU0_LIST, TOL,
                    EPS_FLUX, ETA)


def _day_forecasts(D, pvs, d):
    """第 d 天的负载/光伏自建预测（kWh/段）。"""
    load_hat = forecast.forecast_load(D["a2"]["load_kw"], D["theta"], d,
                                      D["a1"]["load_kw"]) * SEG_H
    pv_hat = pvs[d] * SEG_H
    return load_hat, pv_hat


CORRECTION_NODES = [1, 2, 3]      # 节点0 是 0:00 发布的计划本身，不是修正节点（§7.5）


def run_year(D, price_mat, rho, pvs, use_nodes=False, node_subset=None,
             eps=EPS_FLUX, n_days=N_DAYS, s_init=S_INIT, plan_alpha0=None,
             lam_fixed=None, rho_hi=None, closure=False, rt="rule", lam_rt=0.0,
             load_hats=None):
    """跑全年链。返回 (逐日标量表 dict-of-array, 完整矩阵 dict)。

    price_mat: (n_days, T) 元/kWh —— 问题2/3 用附件1 平铺，问题4 用附件4。
    rho:       备用裕度，只收紧**日前**储电量界；实时用完整物理区间（裕度留出的
               正是实时吸纳空间，§6.2）。
    use_nodes: True 则在 τ_k 处做节点重优化（问题3/4-3），并按 ℓ1 恒等式计调整费。
    node_subset: 参与重优化的节点序号列表；None 表示全部修正节点 [1,2,3]。
                 节点0（0:00）是发布计划本身，不做"修正"，故不在此列（§7.5）。
    plan_alpha0: 非 None 时 0:00 日前计划改用节点0 的组合预报（α=plan_alpha0），
                 即发布计划时已可用附件3 的 0:00 官方预报（问题3/4-3）；
                 None 则只用自建预报（问题2/4-2，禁读附件3）。

    以下四个入参只服务 §9.2 敏感性对照，主方法一律取默认值：
    lam_fixed: 固定水价常数（主方法为自适应 λ_d = η·mean(π_d)）。
    rho_hi:    上界裕度单独给值 —— 构成"仅下界/仅上界"非对称形态。
    closure:   日前 LP 加日闭合 S_T=S_0（主方法为自由终端 + 水价）。
    rt:        "rule" 物理规则（主方法）或 "mpc" 接收视界 MPC（配 lam_rt）。
    load_hats: 外部给定的逐日负载预测矩阵（kW），用于负载预测器方案对照。
    """
    load_act_all = D["a2"]["load_kw"] * SEG_H
    pv_act_all = D["a2"]["pv_kw"] * SEG_H
    nodes = list(CORRECTION_NODES) if node_subset is None else sorted(node_subset)

    # c_plan/u_plan 是**日前 LP 自己的**充放电解，与实时执行的 c/u 不同：
    # §5.3 的退化顶点（同段同时充放）只出现在 LP 解里，实时物理规则按构造不可能同时
    # 充放，故 ε 通量正则的效果必须在 c_plan/u_plan 上核对，不能看 c/u。
    M = {k: np.zeros((n_days, T)) for k in
         ("g0", "g_tilde", "c", "u", "e", "w", "soc", "price", "load_act",
          "pv_act", "load_hat", "pv_hat", "c_plan", "u_plan", "soc_plan")}
    rec = {k: np.zeros(n_days) for k in
           ("plan_cost", "adjust_cost", "adjust_up", "adjust_down", "emergency_cost",
            "total_cost", "emergency_kwh", "curtail_kwh", "charge_kwh", "discharge_kwh",
            "purchase_kwh", "s0", "s_end", "soc_min", "soc_max", "lam",
            "balance_gap", "max_c", "max_u", "n_simultaneous", "soc_viol_up",
            "soc_viol_lo", "g_min", "gtilde_min", "l1_dev", "n_fallback",
            "load_act_kwh", "pv_act_kwh", "load_hat_kwh", "pv_hat_kwh",
            "soc_mean", "g_max", "n_act_lo", "n_act_hi", "n_act_pow",
            "n_sim_plan", "plan_lp_cost")}

    s = float(s_init)
    for d in range(n_days):
        price = price_mat[d]
        load_hat, pv_hat = _day_forecasts(D, pvs, d)
        if load_hats is not None:
            load_hat = load_hats[d] * SEG_H
        load_act, pv_act = load_act_all[d], pv_act_all[d]
        lam = lp.water_value(price) if lam_fixed is None else float(lam_fixed)
        if plan_alpha0 is not None:
            # 0:00 发布计划时已握有节点0 的官方预报，按 α₀ 组合后再做日前 LP
            pv_hat = forecast.pv_combined(D["a3"]["fc_kw"][d], D["a2"]["pv_kw"][d],
                                          pvs[d], 0, float(plan_alpha0)) * SEG_H

        # ---- 0:00 日前计划（锁定计费基准 g0）----
        pl = lp.dayahead_lp(price, load_hat, pv_hat, s, rho=rho, lam=lam, eps=eps,
                            closure=closure, rho_hi=rho_hi)
        g0 = pl["g"]

        if not use_nodes:
            g_tilde = g0.copy()
            n_fb = 0
            if rt == "mpc":
                r = lp.realtime_mpc(g0, load_act, pv_act, load_hat, pv_hat, price,
                                    s, lam_rt=lam_rt, eps=eps)
            else:
                r = lp.realtime_rule(g0, load_act, pv_act, s, rho=0.0)
            c, u, e, w = r["c"], r["u"], r["e"], r["w"]
            soc = r["soc"]
        else:
            # ---- 节点滚动：每节点用实测储电量与组合预报重优化剩余段 ----
            g_tilde = g0.copy()
            c = np.zeros(T); u = np.zeros(T); e = np.zeros(T); w = np.zeros(T)
            soc = np.zeros(T)
            n_fb = 0
            b0 = TAU0_LIST[nodes[0]] if nodes else T
            # 首个修正节点之前的段按 0:00 计划执行，其末储电量才是首节点的实测初值
            r0 = lp.realtime_rule(g0[:b0], load_act[:b0], pv_act[:b0], s, rho=0.0)
            c[:b0], u[:b0] = r0["c"], r0["u"]
            e[:b0], w[:b0] = r0["e"], r0["w"]
            soc[:b0] = r0["soc"]
            s_cur = r0["s_end"]
            pv_nodes = forecast.pv_forecast_nodes(D["a2"], D["a3"], pvs[d], d)
            for i, k in enumerate(nodes):
                b = TAU0_LIST[k]
                nxt = TAU0_LIST[nodes[i + 1]] if i + 1 < len(nodes) else T
                nd = lp.node_lp(price, g0, load_hat, pv_nodes[k] * SEG_H, s_cur, b,
                                rho=rho, lam=lam, eps=eps)
                n_fb += int(nd["fallback"])
                g_tilde[b:] = nd["g_tilde"]
                # 该节点的决策只执行到下一节点，之后由下一节点重算
                rk = lp.realtime_rule(g_tilde[b:nxt], load_act[b:nxt], pv_act[b:nxt],
                                      s_cur, rho=0.0)
                c[b:nxt], u[b:nxt] = rk["c"], rk["u"]
                e[b:nxt], w[b:nxt] = rk["e"], rk["w"]
                soc[b:nxt] = rk["soc"]
                s_cur = rk["s_end"]

        cost = lp.cost_three_part(price, g0, g_tilde, e)

        for key, arr in (("g0", g0), ("g_tilde", g_tilde), ("c", c), ("u", u),
                         ("e", e), ("w", w), ("soc", soc), ("price", price),
                         ("load_act", load_act), ("pv_act", pv_act),
                         ("load_hat", load_hat), ("pv_hat", pv_hat),
                         ("c_plan", pl["c"]), ("u_plan", pl["u"]),
                         ("soc_plan", pl["soc"])):
            M[key][d] = arr

        recon = s + np.cumsum(ETA_C * c - u / ETA_D)
        supply = g_tilde + (pv_act - w) + u - c + e
        rec["plan_cost"][d] = cost["plan_cost"]
        rec["adjust_cost"][d] = cost["adjust_cost"]
        rec["adjust_up"][d] = cost["adjust_up"]
        rec["adjust_down"][d] = cost["adjust_down"]
        rec["emergency_cost"][d] = cost["emergency_cost"]
        rec["total_cost"][d] = cost["total_cost"]
        rec["emergency_kwh"][d] = float(e.sum())
        rec["curtail_kwh"][d] = float(w.sum())
        rec["charge_kwh"][d] = float(c.sum())
        rec["discharge_kwh"][d] = float(u.sum())
        rec["purchase_kwh"][d] = float(g_tilde.sum())
        rec["s0"][d] = s
        rec["s_end"][d] = float(soc[-1])
        rec["soc_min"][d] = float(soc.min())
        rec["soc_max"][d] = float(soc.max())
        rec["lam"][d] = lam
        rec["balance_gap"][d] = float(np.maximum(load_act - supply, 0.0).max())
        rec["max_c"][d] = float(c.max())
        rec["max_u"][d] = float(u.max())
        rec["n_simultaneous"][d] = int((np.minimum(c, u) > TOL["simultaneous_kwh"]).sum())
        rec["soc_viol_up"][d] = float(max(0.0, soc.max() - S_MAX))
        rec["soc_viol_lo"][d] = float(max(0.0, S_MIN - soc.min()))
        rec["g_min"][d] = float(g0.min())
        rec["gtilde_min"][d] = float(g_tilde.min())
        rec["l1_dev"][d] = abs(cost["phi_full"] - cost["l1_identity"])
        rec["n_fallback"][d] = n_fb
        rec["load_act_kwh"][d] = float(load_act.sum())
        rec["pv_act_kwh"][d] = float(pv_act.sum())
        rec["load_hat_kwh"][d] = float(load_hat.sum())
        rec["pv_hat_kwh"][d] = float(pv_hat.sum())
        # §9.4 约束活动度（实时轨迹上逐段判定，容差取 TOL）
        rec["soc_mean"][d] = float(soc.mean())
        rec["g_max"][d] = float(g_tilde.max())
        rec["n_act_lo"][d] = int((soc <= S_MIN + TOL["active_kwh"]).sum())
        rec["n_act_hi"][d] = int((soc >= S_MAX - TOL["active_kwh"]).sum())
        rec["n_act_pow"][d] = int((np.maximum(c, u) >= E_MAX - TOL["active_kwh"]).sum())
        # §5.3 退化顶点只可能出现在日前 LP 解里，故单独计 c_plan/u_plan 的同时充放段
        rec["n_sim_plan"][d] = int((np.minimum(pl["c"], pl["u"])
                                    > TOL["simultaneous_kwh"]).sum())
        rec["plan_lp_cost"][d] = float(pl["plan_cost"])

        s = float(soc[-1])
    return rec, M


def window_totals(rec, lo, hi) -> dict:
    """把逐日量在 [lo,hi) 上汇总成标量口径。"""
    o = {}
    for k in ("plan_cost", "adjust_cost", "adjust_up", "adjust_down", "emergency_cost",
              "total_cost", "emergency_kwh", "curtail_kwh", "charge_kwh",
              "discharge_kwh", "purchase_kwh", "load_act_kwh", "pv_act_kwh"):
        o[k] = float(np.asarray(rec[k])[lo:hi].sum())
    o["soc_min"] = float(np.asarray(rec["soc_min"])[lo:hi].min())
    o["soc_max"] = float(np.asarray(rec["soc_max"])[lo:hi].max())
    o["balance_gap_max"] = float(np.asarray(rec["balance_gap"])[lo:hi].max())
    o["n_simultaneous"] = int(np.asarray(rec["n_simultaneous"])[lo:hi].sum())
    o["n_sim_plan"] = int(np.asarray(rec["n_sim_plan"])[lo:hi].sum())
    o["plan_lp_cost"] = float(np.asarray(rec["plan_lp_cost"])[lo:hi].sum())
    o["soc_viol_up_max"] = float(np.asarray(rec["soc_viol_up"])[lo:hi].max())
    o["soc_viol_lo_max"] = float(np.asarray(rec["soc_viol_lo"])[lo:hi].max())
    o["max_c"] = float(np.asarray(rec["max_c"])[lo:hi].max())
    o["max_u"] = float(np.asarray(rec["max_u"])[lo:hi].max())
    o["g_min"] = float(np.asarray(rec["g_min"])[lo:hi].min())
    o["gtilde_min"] = float(np.asarray(rec["gtilde_min"])[lo:hi].min())
    o["l1_dev_max"] = float(np.asarray(rec["l1_dev"])[lo:hi].max())
    o["n_fallback"] = int(np.asarray(rec["n_fallback"])[lo:hi].sum())
    o["lam_min"] = float(np.asarray(rec["lam"])[lo:hi].min())
    o["lam_max"] = float(np.asarray(rec["lam"])[lo:hi].max())
    # §9.4 结构性验证：日均储电量、购电极值、三类约束活动段数
    o["soc_daily_mean"] = float(np.asarray(rec["soc_mean"])[lo:hi].mean())
    o["g_max"] = float(np.asarray(rec["g_max"])[lo:hi].max())
    for k in ("n_act_lo", "n_act_hi", "n_act_pow"):
        o[k] = int(np.asarray(rec[k])[lo:hi].sum())
    o["n_seg_total"] = int((hi - lo) * T)
    return o
