# -*- coding: utf-8 -*-
"""模型层：日前 LP、实时物理规则、节点重优化 LP、三段成本口径。

对应 MODELING_REPORT.md §5（问题1）、§6（问题2）、§7（问题3）、§8（问题4）。

口径铁律（§5.1）：效率 η 只出现在储电量递推 S_t = S_{t-1} + η·c_t − u_t/η，
绝不出现在供需平衡 g_t + P_t + u_t − c_t ≥ L_t。母线侧计量，充放电损耗记在电池内部。

结构（§5.2 前缀和消去）：决策向量 x = [g; c; u] ∈ R^{3T}，储电量不再是显式变量。
约束按固定块序拼装：储电量上界 T 行、储电量下界 T 行、供需平衡 T 行、（可选）闭合 1 行。
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linprog

from params import (T, SEG_H, E_MAX, S_MIN, S_MAX, S_INIT, ETA, ETA_C, ETA_D,
                    EPS_FLUX, EMERGENCY_MULT, ADJ_DOWN_MULT, ADJ_UP_MULT, TOL)

# 全局复用（§12）：Λ 下三角全一、I 单位阵，按需切片 Λ[:n,:n]，不在循环里重建
LAM_TRIL = np.tril(np.ones((T, T)))
EYE_T = np.eye(T)
METHOD = "highs"

# 求解次数计数器：供 P4-C2「滚动结构未被简化为单次」的可证伪检验读取
SOLVE_COUNT = {"dayahead": 0, "node": 0}


def reset_solve_count() -> None:
    SOLVE_COUNT["dayahead"] = 0
    SOLVE_COUNT["node"] = 0


def soc_bounds(rho: float, s0: float, rho_hi: float = None) -> tuple:
    """双侧对称备用裕度收紧储电量界，并自动放松以保证初值可行（§6.2）。

    主方法为 symmetric（rho_lo == rho_hi == rho）。rho_hi 显式给值时构成
    "仅下界 / 仅上界" 的非对称裕度形态，只用于 §9.2 结构敏感性对照。
    """
    rho_lo = rho
    rho_up = rho if rho_hi is None else rho_hi
    lb = max(S_MIN, min(S_MIN + rho_lo, s0))
    ub = min(S_MAX, max(S_MAX - rho_up, s0))
    if not lb <= s0 <= ub:
        raise AssertionError(f"裕度放松失败：s0={s0} 不在 [{lb},{ub}]")
    return lb, ub


def water_value(price_day: np.ndarray) -> float:
    """自适应终端水价 λ_d = η · mean(π_d)（§6.3），随电价水平自动跟随。"""
    return float(ETA * np.mean(price_day))


def dayahead_lp(price: np.ndarray, load_kwh: np.ndarray, pv_kwh: np.ndarray,
                s0: float, rho: float = 0.0, lam: float = 0.0,
                closure: bool = False, eps: float = EPS_FLUX,
                rho_hi: float = None, e_max: float = None) -> dict:
    """日前购电 LP（§5.1–5.3 / §6.1–6.3）。

    min Σ π_t g_t + ε Σ(c_t+u_t) − λ·S_T
    s.t. 储电量带、供需平衡 g+P+u−c ≥ L、（问题1）日闭合 S_T=S_0
    终端水价 −λ·S_T 折进系数：S_T = s0 + Σ(η c − u/η) 为常数加线性，
    故 c 的系数减 λη、u 的系数加 λ/η，不新增变量。

    e_max 仅服务 §9.4 界方向探针（把功率上限推 ±δ 看目标量符号）；
    主方法一律取 None，即题给 Ē = 额定功率 × 段长。
    """
    n = len(price)
    lam_tril, eye = LAM_TRIL[:n, :n], EYE_T[:n, :n]
    lb, ub = soc_bounds(rho, s0, rho_hi)

    cost = np.zeros(3 * n)
    cost[:n] = price
    cost[n:2 * n] = eps - lam * ETA_C
    cost[2 * n:] = eps + lam / ETA_D

    zero = np.zeros((n, n))
    soc = np.hstack([zero, ETA_C * lam_tril, -lam_tril / ETA_D])
    balance = np.hstack([-eye, eye, -eye])
    a_ub = np.vstack([soc, -soc, balance])
    b_ub = np.concatenate([np.full(n, ub - s0), np.full(n, s0 - lb), pv_kwh - load_kwh])

    a_eq = b_eq = None
    if closure:
        a_eq = np.hstack([np.zeros(n), ETA_C * np.ones(n), -np.ones(n) / ETA_D])[None, :]
        b_eq = np.array([0.0])

    emax = E_MAX if e_max is None else float(e_max)
    bounds = [(0.0, None)] * n + [(0.0, emax)] * (2 * n)
    res = linprog(cost, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq,
                  bounds=bounds, method=METHOD)
    SOLVE_COUNT["dayahead"] += 1
    if not res.success:
        raise RuntimeError(f"日前 LP 未取得最优解：status={res.status} {res.message}")

    g, c, u = res.x[:n], res.x[n:2 * n], res.x[2 * n:]
    soc_traj = s0 + np.cumsum(ETA_C * c - u / ETA_D)
    return {"g": g, "c": c, "u": u, "soc": soc_traj, "s_end": float(soc_traj[-1]),
            "plan_cost": float(price @ g), "status": int(res.status),
            "n_var": 3 * n, "n_row": a_ub.shape[0] + (0 if a_eq is None else 1),
            "soc_lb": lb, "soc_ub": ub, "lam": lam, "eps": eps}


def realtime_rule(g_plan: np.ndarray, load_act: np.ndarray, pv_act: np.ndarray,
                  s0: float, rho: float = 0.0) -> dict:
    """实时"电池优先"物理规则（§6.4）。

    净缺口 r_t = L_t − P_t − g_t。缺口为正先放电、为负先充电，功率与储电量双重限幅：
      c̄ = min(Ē, (S_max−S_{t−1})/η)，  ū = min(Ē, (S_{t−1}−S_min)·η)
    残余缺口走紧急购电 e，残余富余弃光 w。
    """
    n = len(g_plan)
    lb, ub = soc_bounds(rho, s0)
    c = np.zeros(n)
    u = np.zeros(n)
    e = np.zeros(n)
    w = np.zeros(n)
    soc = np.empty(n)
    s = s0
    for t in range(n):
        r = load_act[t] - pv_act[t] - g_plan[t]
        if r > 0.0:
            u[t] = min(E_MAX, max(0.0, (s - lb) * ETA_D), r)
            e[t] = max(0.0, r - u[t])
        elif r < 0.0:
            c[t] = min(E_MAX, max(0.0, (ub - s) / ETA_C), -r)
            w[t] = max(0.0, -r - c[t])
        s = min(ub, max(lb, s + ETA_C * c[t] - u[t] / ETA_D))
        soc[t] = s
    return {"c": c, "u": u, "e": e, "w": w, "soc": soc, "s_end": float(soc[-1]),
            "soc_lb": lb, "soc_ub": ub}


def node_lp(price: np.ndarray, g0: np.ndarray, load_hat: np.ndarray, pv_hat: np.ndarray,
            s_prev: float, b: int, rho: float = 0.0, lam: float = 0.0,
            eps: float = EPS_FLUX, v_scale: float = 1.0) -> dict:
    """节点 k 重优化 LP（§7.3）。变量序 [u⁺; v; c; u^d; e]，5n 变量 × 3n 行。

    b 为首个可调段的 0 基下标；s_prev 为 b−1 段末的**实测**储电量。
    显式保留 e_t（系数 5π_t）：节点在优化时就知道紧急购电贵，会主动用 1.5π_t 的
    追加购电替代（1.5 < 5），这是问题3 相对问题2 的主要节约来源。
    LP 若非最优则退化为不调整 g̃ = g⁰，保证算法永不失败。

    v_scale 仅服务 §9.4 界方向探针（把下调上界 v ≤ g⁰ 推 ±δ）；主方法恒为 1.0，
    即题面要求的 v_t ≤ g⁰_t，保证 g̃ ≥ 0。
    """
    n = len(price) - b
    if n <= 0:
        raise ValueError(f"节点首段 b={b} 越界，price 长度 {len(price)}")
    pi = price[b:]
    g0b, lh, ph = g0[b:], load_hat[b:], pv_hat[b:]
    lb, ub = soc_bounds(rho, s_prev)
    lam_tril, eye, zero = LAM_TRIL[:n, :n], EYE_T[:n, :n], np.zeros((n, n))

    cost = np.concatenate([ADJ_UP_MULT * pi, -ADJ_DOWN_MULT * pi,
                           np.full(n, eps - lam * ETA_C),
                           np.full(n, eps + lam / ETA_D),
                           EMERGENCY_MULT * pi])
    soc = np.hstack([zero, zero, ETA_C * lam_tril, -lam_tril / ETA_D, zero])
    balance = np.hstack([-eye, eye, eye, -eye, -eye])
    a_ub = np.vstack([soc, -soc, balance])
    b_ub = np.concatenate([np.full(n, ub - s_prev), np.full(n, s_prev - lb),
                           ph + g0b - lh])
    bounds = ([(0.0, None)] * n + [(0.0, float(x) * float(v_scale)) for x in g0b]
              + [(0.0, E_MAX)] * (2 * n) + [(0.0, None)] * n)
    res = linprog(cost, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method=METHOD)
    SOLVE_COUNT["node"] += 1
    if not res.success:
        return {"g_tilde": g0b.copy(), "c": np.zeros(n), "u_d": np.zeros(n),
                "e": np.zeros(n), "fallback": True, "status": int(res.status),
                "n_var": 5 * n, "n_row": 3 * n}
    up, v = res.x[:n], res.x[n:2 * n]
    c, u_d, e = res.x[2 * n:3 * n], res.x[3 * n:4 * n], res.x[4 * n:]
    return {"g_tilde": g0b + up - v, "up": up, "v": v, "c": c, "u_d": u_d, "e": e,
            "fallback": False, "status": int(res.status),
            "n_var": 5 * n, "n_row": 3 * n, "soc_lb": lb, "soc_ub": ub}


def realtime_mpc(g_plan: np.ndarray, load_act: np.ndarray, pv_act: np.ndarray,
                 load_hat: np.ndarray, pv_hat: np.ndarray, price: np.ndarray,
                 s0: float, lam_rt: float, eps: float = EPS_FLUX) -> dict:
    """接收视界 MPC 实时策略（§6.4 敏感性对照，非主方法）。

    每段 t 用「本段实测 + 后续预测」求剩余视界的 min 5π e − λ_rt S_T，
    只执行 t 段的 (c,u,e)，下一段用新实测重解。g 已锁定为计划，不可调。
    λ_rt 是第二个水价参数：λ_rt=0 会把电池排空（§6.4 实测劣 3.5%），
    正是"MPC 优势依赖额外参数正确标定"的证据。
    """
    n = len(g_plan)
    c = np.zeros(n); u = np.zeros(n); e = np.zeros(n); w = np.zeros(n)
    soc = np.empty(n)
    s = float(s0)
    for t in range(n):
        m = n - t
        # 视界内净缺口：本段用实测，后续用预测
        need = np.empty(m)
        need[0] = load_act[t] - pv_act[t] - g_plan[t]
        if m > 1:
            need[1:] = load_hat[t + 1:] - pv_hat[t + 1:] - g_plan[t + 1:]
        lam_tril, eye = LAM_TRIL[:m, :m], EYE_T[:m, :m]
        cost = np.concatenate([np.full(m, eps - lam_rt * ETA_C),
                               np.full(m, eps + lam_rt / ETA_D),
                               EMERGENCY_MULT * price[t:]])
        socm = np.hstack([ETA_C * lam_tril, -lam_tril / ETA_D, np.zeros((m, m))])
        balance = np.hstack([eye, -eye, -eye])       # c − u − e ≤ −need
        a_ub = np.vstack([socm, -socm, balance])
        b_ub = np.concatenate([np.full(m, S_MAX - s), np.full(m, s - S_MIN), -need])
        bounds = [(0.0, E_MAX)] * (2 * m) + [(0.0, None)] * m
        res = linprog(cost, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method=METHOD)
        SOLVE_COUNT["node"] += 1
        if res.success:
            c[t], u[t], e[t] = res.x[0], res.x[m], res.x[2 * m]
        else:   # 退化为物理规则的单段动作
            r = need[0]
            if r > 0:
                u[t] = min(E_MAX, max(0.0, (s - S_MIN) * ETA_D), r); e[t] = max(0.0, r - u[t])
            elif r < 0:
                c[t] = min(E_MAX, max(0.0, (S_MAX - s) / ETA_C), -r)
        w[t] = max(0.0, -(need[0]) - c[t]) if need[0] < 0 else 0.0
        s = min(S_MAX, max(S_MIN, s + ETA_C * c[t] - u[t] / ETA_D))
        soc[t] = s
    return {"c": c, "u": u, "e": e, "w": w, "soc": soc, "s_end": float(soc[-1]),
            "soc_lb": S_MIN, "soc_ub": S_MAX}


def cost_three_part(price: np.ndarray, g0: np.ndarray, g_tilde: np.ndarray,
                    e: np.ndarray) -> dict:
    """三段总成本口径（§7.4）：计划 + 调整 + 紧急，并校验 ℓ1 恒等式（§7.2）。"""
    plan = float((price * np.minimum(g0, g_tilde)).sum())
    down = float(ADJ_DOWN_MULT * (price * np.maximum(g0 - g_tilde, 0.0)).sum())
    up = float(ADJ_UP_MULT * (price * np.maximum(g_tilde - g0, 0.0)).sum())
    emer = float(EMERGENCY_MULT * (price * e).sum())
    phi = plan + down + up
    ident = float((price * g_tilde).sum() + ADJ_DOWN_MULT * (price * np.abs(g_tilde - g0)).sum())
    if abs(phi - ident) > TOL["l1_identity_yuan"] * max(1.0, abs(phi)):
        raise AssertionError(f"ℓ1 恒等式不成立：分段 {phi} vs 恒等式 {ident}")
    return {"plan_cost": plan, "adjust_cost": down + up, "adjust_down": down,
            "adjust_up": up, "emergency_cost": emer, "total_cost": phi + emer,
            "phi_full": phi, "l1_identity": ident,
            "emergency_kwh": float(e.sum())}
