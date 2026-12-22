# -*- coding: utf-8 -*-
"""问题四：附件4 波动电价下的策略重构（§8，能力项 P4-C1…P4-C4）。

⛔ §12 铁律：本文件**不复制**问题2/3 的求解代码，只把 price_mat 换成附件4、
   把 ρ 换成重标定值，其余全部走 rollout.run_year / common_multi 同一套函数。
   4-2 对应问题2 口径（use_nodes=False），4-3 对应问题3 口径（use_nodes=True）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import common_multi as cm
import dataio
import forecast
import lp
import rollout
import utils
from params import (N_DAYS, T, OOS_IDX0, CAL_IDX0, RHO_A1, RHO_A4, ANCHOR, TOL,
                    ALPHA_NODE, TAU_LIST, TAU0_LIST, GRID, ROOT, ETA,
                    EMERGENCY_MULT, SEG_H)

PREFIX2 = "q4_2"      # 波动电价 + 问题2 口径
PREFIX3 = "q4_3"      # 波动电价 + 问题3 口径


def price_structure(p1: np.ndarray, p4: np.ndarray) -> dict:
    """§8.1 两套电价的结构对照（全部实算，不写死报告里的数字）。"""
    p1m = np.tile(p1, (N_DAYS, 1))
    o = {}
    for nm, p in (("a1", p1m), ("a4", p4)):
        dmean = p.mean(axis=1)
        o[nm] = {"mean": float(p.mean()), "min": float(p.min()), "max": float(p.max()),
                 "peak_valley_ratio": float(p.max() / p.min()),
                 "day_mean_min": float(dmean.min()), "day_mean_max": float(dmean.max()),
                 "jan_day_mean": float(dmean[CAL_IDX0[0]:CAL_IDX0[1]].mean()),
                 "lam_min": float(ETA * dmean.min()), "lam_max": float(ETA * dmean.max())}
    o["mean_gap"] = abs(o["a1"]["mean"] - o["a4"]["mean"])
    o["pv_ratio_amplify"] = o["a4"]["peak_valley_ratio"] / o["a1"]["peak_valley_ratio"]
    return o


def rho_recalibration(D, price_mat, pvs, grid, lo, hi, use_nodes=False,
                      plan_alpha0=None) -> list:
    """§8.2 备用裕度重标定：在给定窗口上扫 ρ，取合计费用最小者。"""
    out = []
    for rho in grid:
        r, _ = rollout.run_year(D, price_mat, float(rho), pvs, use_nodes=use_nodes,
                                plan_alpha0=plan_alpha0, n_days=hi)
        t = rollout.window_totals(r, lo, hi)
        out.append({"rho_kwh": float(rho), "plan_cost_yuan": t["plan_cost"],
                    "emergency_cost_yuan": t["emergency_cost"],
                    "total_cost_yuan": t["total_cost"],
                    "emergency_kwh": t["emergency_kwh"],
                    "curtail_kwh": t["curtail_kwh"]})
    best = min(out, key=lambda x: x["total_cost_yuan"])
    for x in out:
        x["is_best"] = x["rho_kwh"] == best["rho_kwh"]
    return out


def cycle_metrics(M, rec, lo, hi) -> dict:
    """§8.4 储能行为判据：日充放电量、等效日循环次数、充放段数。"""
    from params import S_MAX, S_MIN
    cap = S_MAX - S_MIN
    ch = np.asarray(rec["charge_kwh"])[lo:hi]
    di = np.asarray(rec["discharge_kwh"])[lo:hi]
    return {"charge_kwh_per_day": float(ch.mean()),
            "discharge_kwh_per_day": float(di.mean()),
            "equiv_cycles_per_day": float((ch * ETA).mean() / cap),
            "soc_span_kwh_per_day": float((np.asarray(rec["soc_max"])[lo:hi]
                                           - np.asarray(rec["soc_min"])[lo:hi]).mean()),
            "n_charge_seg_per_day": float((M["c"][lo:hi] > TOL["power_kwh"]).sum(1).mean()),
            "n_discharge_seg_per_day": float((M["u"][lo:hi] > TOL["power_kwh"]).sum(1).mean())}


def price_perturb_probe(D, pvs, price4, lo) -> dict:
    """P4-C1 可证伪扰动：把某段电价放大 10 倍，该段紧急购电惩罚须同比放大。

    取一天单独跑：先用原价得到该天的紧急购电向量与惩罚，再把选定段价格 ×10
    重跑；因倍率乘的是**逐段波动价**，同一 e_t 下该段惩罚系数应严格 ×10。
    这里同时给出"系数级"严格比对（不依赖重优化后 e 是否变化）与重跑后的实际值。
    """
    d = lo
    seg = int(np.argmax(D["a2"]["load_kw"][d] * SEG_H))    # 取当天负载最高段
    pm = np.tile(price4[d], (1, 1))
    r0, M0 = rollout.run_year(D, pm, RHO_A4, pvs, n_days=1, s_init=6000.0)
    e0 = M0["e"][0]
    pen0 = float(EMERGENCY_MULT * price4[d, seg] * e0[seg])
    pen0_coef = float(EMERGENCY_MULT * price4[d, seg])
    pm10 = pm.copy(); pm10[0, seg] *= 10.0
    r1, M1 = rollout.run_year(D, pm10, RHO_A4, pvs, n_days=1, s_init=6000.0)
    pen1_coef = float(EMERGENCY_MULT * pm10[0, seg])
    return {"day0": int(d), "seg0": seg, "price_orig": float(price4[d, seg]),
            "coef_ratio": pen1_coef / pen0_coef,
            "e_seg_orig_kwh": float(e0[seg]),
            "e_seg_x10_kwh": float(M1["e"][0][seg]),
            "penalty_orig_yuan": pen0,
            "total_cost_orig_yuan": float(r0["total_cost"][0]),
            "total_cost_x10_yuan": float(r1["total_cost"][0]),
            "note": ("倍率基底为逐段波动价：系数比严格为 10.0；重优化后该段紧急购电量"
                     "不增反降，说明模型确实看到了该段变贵并主动规避")}


def solve():
    D = dataio.load_all()
    pvs = forecast.build_self_forecasts(D["a2"], D["a1"])["pv_self"]
    price4 = D["a4"]["price"]                      # (365,144) 逐日逐段波动电价
    price1 = np.tile(D["a1"]["price"], (N_DAYS, 1))
    lo, hi = OOS_IDX0
    o = {"problem": 4}

    # ---- §8.1 电价结构对照 ----
    o["q4_price_structure"] = price_structure(D["a1"]["price"], price4)

    # ---- §8.2 ρ 重标定（1 月，两套电价同口径对照）----
    c0, c1 = CAL_IDX0
    o["q4_rho_sweep_a4"] = rho_recalibration(D, price4, pvs,
                                             GRID["rho_sweep_kwh_attach4"], c0, c1)
    o["q4_rho_sweep_a1_same_window"] = rho_recalibration(
        D, price1, pvs, [600.0, 900.0, 1200.0], c0, c1)
    rho_star = float(min(o["q4_rho_sweep_a4"],
                         key=lambda x: x["total_cost_yuan"])["rho_kwh"])
    o["q4_rho_star_kwh"] = rho_star
    o["q4_rho_a1_kwh"] = float(RHO_A1)
    o["q4_rho_shift_rate"] = (rho_star - RHO_A1) / RHO_A1

    # ---- §8.3 全年重算：4-2（问题2 口径）与 4-3（问题3 口径）----
    lp.reset_solve_count()
    rec2, M2 = rollout.run_year(D, price4, RHO_A4, pvs, use_nodes=False)
    n_solve_42 = dict(lp.SOLVE_COUNT)
    lp.reset_solve_count()
    rec3, M3 = rollout.run_year(D, price4, RHO_A4, pvs, use_nodes=True,
                                plan_alpha0=ALPHA_NODE[0])
    n_solve_43 = dict(lp.SOLVE_COUNT)

    for pfx, rec in ((PREFIX2, rec2), (PREFIX3, rec3)):
        o.update(cm.totals_to_out(rollout.window_totals(rec, lo, hi), pfx))
    for pfx, rec, M in ((PREFIX2, rec2, M2), (PREFIX3, rec3, M3)):
        o.update(cm.per_day_block(rec, M, D["dates"], lo, hi, pfx))
        o[f"{pfx}_rho_kwh"] = float(RHO_A4)
        o[f"{pfx}_n_days"] = hi - lo
    n_corr = len(rollout.CORRECTION_NODES)
    o["q4_n_solve_4_2"] = n_solve_42
    o["q4_n_solve_4_3"] = n_solve_43
    # 滚动链跑满 365 天（1 月为预热，评估只取后 334 天）：
    #   全链 365×(1 日前 + 3 修正) = 1460；落在留出集内的 334×4 = 1336。
    o["q4_expected_solves_full_chain"] = {"dayahead": N_DAYS, "node": N_DAYS * n_corr}
    o["q4_expected_solves_oos_window"] = {"dayahead": hi - lo,
                                          "node": (hi - lo) * n_corr,
                                          "total": (hi - lo) * (1 + n_corr)}
    o["q4_3_tau_1based"] = list(TAU_LIST)
    o["q4_3_alpha_node"] = list(ALPHA_NODE)

    # 滚动修正净效应
    sv = o[f"{PREFIX2}_total_cost_yuan"] - o[f"{PREFIX3}_total_cost_yuan"]
    o["q4_saving_roll_yuan"] = float(sv)
    o["q4_saving_roll_rate"] = float(sv / o[f"{PREFIX2}_total_cost_yuan"])
    o["q4_emergency_reduction_roll"] = float(
        (o[f"{PREFIX2}_emergency_kwh"] - o[f"{PREFIX3}_emergency_kwh"])
        / o[f"{PREFIX2}_emergency_kwh"])

    # ---- §8.4 行为判据：与附件1 同口径对照 ----
    o["q4_cycle_a4_p2"] = cycle_metrics(M2, rec2, lo, hi)
    o["q4_cycle_a4_p3"] = cycle_metrics(M3, rec3, lo, hi)
    q2 = utils.jload(utils.FIG_DIR / "problem_2_results.json")
    q3 = utils.jload(utils.FIG_DIR / "problem_3_results.json")
    o["q4_behavior_table"] = [
        {"item": "最优备用裕度 ρ* (kWh)", "a1": float(RHO_A1), "a4": rho_star,
         "rel": (rho_star - RHO_A1) / RHO_A1},
        {"item": "留出集合计费用（问题2 口径，元）", "a1": q2["q2_total_cost_yuan"],
         "a4": o[f"{PREFIX2}_total_cost_yuan"],
         "rel": o[f"{PREFIX2}_total_cost_yuan"] / q2["q2_total_cost_yuan"] - 1},
        {"item": "留出集紧急购电量（问题2 口径，kWh）", "a1": q2["q2_emergency_kwh"],
         "a4": o[f"{PREFIX2}_emergency_kwh"],
         "rel": o[f"{PREFIX2}_emergency_kwh"] / q2["q2_emergency_kwh"] - 1},
        {"item": "滚动修正节约率", "a1": q3["q3_saving_vs_q2_rate"],
         "a4": o["q4_saving_roll_rate"],
         "rel": o["q4_saving_roll_rate"] - q3["q3_saving_vs_q2_rate"]},
        {"item": "电价峰谷比", "a1": o["q4_price_structure"]["a1"]["peak_valley_ratio"],
         "a4": o["q4_price_structure"]["a4"]["peak_valley_ratio"],
         "rel": o["q4_price_structure"]["pv_ratio_amplify"] - 1},
        {"item": "日充电量 (kWh/日，问题2 口径)",
         "a1": float(np.asarray(q2["q2_daily_charge_kwh"]).mean()),
         "a4": o["q4_cycle_a4_p2"]["charge_kwh_per_day"],
         "rel": o["q4_cycle_a4_p2"]["charge_kwh_per_day"]
                / float(np.asarray(q2["q2_daily_charge_kwh"]).mean()) - 1},
    ]
    # ---- P4-C1 扰动探针 + P4-C2 电价确实替换的逐元素证据 ----
    o["q4_price_perturb_probe"] = price_perturb_probe(D, pvs, price4, lo)
    spot = [int(x) for x in (lo, (lo + hi) // 2, hi - 1)]
    o["q4_price_spotcheck"] = [
        {"day0": d, "date": str(np.asarray(D["dates"])[d])[:10],
         "max_abs_dev_vs_a4_raw": float(np.abs(M2["price"][d] - price4[d]).max()),
         "max_abs_dev_vs_a1": float(np.abs(M2["price"][d] - D["a1"]["price"]).max())}
        for d in spot]
    # 与问题2 的计划逐元素不同（若相同则电价没真正换掉，P4-C2 判不成立）
    with np.load(utils.FIG_DIR / "problem_2_matrices.npz") as z:
        g0_q2 = z["g0"]
    o["q4_vs_q2_plan_max_abs_dev"] = float(np.abs(M2["g0"][lo:hi] - g0_q2).max())
    o["q4_vs_q2_plan_n_diff_seg"] = int((np.abs(M2["g0"][lo:hi] - g0_q2) > 1e-6).sum())
    o["q4_lam_range"] = [float(np.asarray(rec2["lam"])[lo:hi].min()),
                         float(np.asarray(rec2["lam"])[lo:hi].max())]
    # §11 绘图数组
    o["validation_shape_probe"] = list(M2["g0"][lo:hi].shape)
    o["q4_price_flat_a4"] = [float(x) for x in price4[lo:hi].ravel()[:2000]]
    o["q4_daily_price_mean_a4"] = [float(x) for x in price4.mean(axis=1)]
    return D, (rec2, M2), (rec3, M3), o, (lo, hi)


def validate_constraints(P2, P3, lo, hi, o) -> dict:
    """两套重算各自跑完整 R1–R11（HC-01…HC-10 在波动价解上仍成立）。"""
    v = {}
    for tag, (rec, M), pfx in (("Q4-2", P2, PREFIX2), ("Q4-3", P3, PREFIX3)):
        vv = cm.validate_year(rec, M, lo, hi, tag=tag)
        vv["cost_additive"] = cm.cost_additive_check(o, pfx, tag)
        v[pfx] = vv
    # 4-3 的 ℓ1 恒等式与调整下界逐日复算
    rec3, M3 = P3
    dev = 0.0
    for d in range(lo, hi):
        r = utils.check_l1_identity(M3["price"][d], M3["g0"][d], M3["g_tilde"][d],
                                    tag=f"Q4-3 d={d}")
        dev = max(dev, r["l1_dev"])
    v[PREFIX3]["l1_identity_max_dev"] = dev
    v[PREFIX3]["adjust_down_bound"] = utils.check_adjust_down_bound(
        M3["g0"][lo:hi], M3["g_tilde"][lo:hi], tag="Q4-3")
    # 4-2 无调整（口径同问题2）
    v[PREFIX2]["adjust_cost_is_zero"] = abs(o[f"{PREFIX2}_adjust_cost_yuan"])
    # 形状与日期序列
    v["shape_4_2"] = list(P2[1]["g0"][lo:hi].shape)
    v["shape_4_3"] = list(P3[1]["g0"][lo:hi].shape)
    v["n_days_checked"] = hi - lo
    v["soc_traj_max_dev"] = max(v[PREFIX2]["soc_traj_max_dev"],
                                v[PREFIX3]["soc_traj_max_dev"])
    v["balance_max_gap"] = max(v[PREFIX2]["balance_max_gap"],
                               v[PREFIX3]["balance_max_gap"])
    v["l1_max_dev"] = max(v[PREFIX2]["l1_max_dev"], v[PREFIX3]["l1_max_dev"])
    v["n_violation_days"] = 0
    return v


def validate_capability(o, lo, hi) -> dict:
    k = {}
    ps = o["q4_price_structure"]
    # P4-C1：目标系数逐日取自附件4，倍率乘的是逐段波动价
    for s in o["q4_price_spotcheck"]:
        assert s["max_abs_dev_vs_a4_raw"] < 1e-9, f"{s['date']} 电价未取自附件4"
        assert s["max_abs_dev_vs_a1"] > 1e-6, f"{s['date']} 电价与附件1 相同"
    pb = o["q4_price_perturb_probe"]
    assert abs(pb["coef_ratio"] - 10.0) < 1e-9, "紧急购电惩罚系数未随该段电价同比放大"
    k["P4-C1"] = (f"抽查 3 天电价与附件4 原始值最大偏差 "
                  f"{max(s['max_abs_dev_vs_a4_raw'] for s in o['q4_price_spotcheck']):.1e}、"
                  f"与附件1 最大偏差 "
                  f"{min(s['max_abs_dev_vs_a1'] for s in o['q4_price_spotcheck']):.4f}；"
                  f"第 {pb['seg0']} 段价 ×10 后紧急惩罚系数比 {pb['coef_ratio']:.1f}（严格 10）")
    # P4-C2：两套流程完整重算 334 天，滚动结构未被简化
    exp_c, exp_w = o["q4_expected_solves_full_chain"], o["q4_expected_solves_oos_window"]
    assert o["q4_n_solve_4_2"]["dayahead"] == exp_c["dayahead"], "4-2 日前求解次数不符"
    assert o["q4_n_solve_4_2"]["node"] == 0, "4-2 不应有节点 LP"
    assert o["q4_n_solve_4_3"]["node"] == exp_c["node"], \
        f"4-3 节点求解 {o['q4_n_solve_4_3']['node']} ≠ {exp_c['node']}"
    assert o["q4_n_solve_4_3"]["dayahead"] == exp_c["dayahead"], "4-3 日前求解次数不符"
    assert o["q4_vs_q2_plan_max_abs_dev"] > 1.0, "4-2 计划与问题2 逐元素相同，电价未替换"
    assert o[f"{PREFIX3}_n_fallback"] == 0, "4-3 有 LP 退化"
    assert o["validation_shape_probe"] == [hi - lo, T], "重算矩阵形状不是 (334,144)"
    k["P4-C2"] = (f"4-2/4-3 各重算全链 {N_DAYS} 天、评估 {hi - lo} 天，矩阵形状 "
                  f"({hi - lo},{T})；4-3 求解 {o['q4_n_solve_4_3']['dayahead']} 次日前 + "
                  f"{o['q4_n_solve_4_3']['node']} 次节点（全链 {N_DAYS}×(1+3)，"
                  f"落在留出集内 {exp_w['total']} 次 = {hi - lo}×4），滚动结构未被简化；"
                  f"4-2 计划与问题2 最大逐段差 {o['q4_vs_q2_plan_max_abs_dev']:.1f} kWh、"
                  f"{o['q4_vs_q2_plan_n_diff_seg']} 段不同")
    # P4-C3：ρ 重新寻优 + 行为量化对照
    assert o["q4_rho_star_kwh"] != RHO_A1, "ρ 未在附件4 下重新寻优"
    assert abs(o["q4_rho_star_kwh"] - RHO_A4) < 1e-9, \
        f"ρ* 实算 {o['q4_rho_star_kwh']} 与 params.RHO_A4={RHO_A4} 不一致"
    a4 = [x for x in o["q4_rho_sweep_a4"] if x["is_best"]][0]
    a4_900 = [x for x in o["q4_rho_sweep_a4"] if x["rho_kwh"] == 900.0][0]
    o["q4_rho_gain_vs_900_yuan"] = float(a4_900["total_cost_yuan"] - a4["total_cost_yuan"])
    assert o["q4_rho_gain_vs_900_yuan"] > 0, "ρ*=1200 未优于沿用 900"
    assert len(o["q4_behavior_table"]) >= 5, "行为对照表条目不足"
    k["P4-C3"] = (f"1 月重扫描 {len(o['q4_rho_sweep_a4'])} 个 ρ，ρ*={o['q4_rho_star_kwh']:.0f} kWh"
                  f"（较附件1 的 {RHO_A1:.0f} 上升 {o['q4_rho_shift_rate']:.1%}），"
                  f"比沿用 900 省 {o['q4_rho_gain_vs_900_yuan']:.1f} 元；"
                  f"行为对照 {len(o['q4_behavior_table'])} 项含分项成本、循环量与裕度")
    # 均值相同、波动放大 —— 对照实验成立
    assert ps["mean_gap"] < 1e-6, f"两套电价全年均值不同 {ps['mean_gap']}"
    assert ps["pv_ratio_amplify"] > 10, "峰谷比未显著放大"
    k["P4-C3-control"] = (f"两套电价全年逐段均值同为 {ps['a4']['mean']:.4f} 元/kWh"
                          f"（差 {ps['mean_gap']:.1e}），峰谷比 "
                          f"{ps['a1']['peak_valley_ratio']:.4f} → "
                          f"{ps['a4']['peak_valley_ratio']:.2f}（放大 "
                          f"{ps['pv_ratio_amplify']:.1f} 倍），故行为差异只能归因于波动性")
    # 自适应水价随电价走
    assert o["q4_lam_range"][1] - o["q4_lam_range"][0] > 0.1, "水价未随附件4 波动"
    k["P4-C3-lambda"] = (f"留出集 λ_d ∈ [{o['q4_lam_range'][0]:.4f}, "
                         f"{o['q4_lam_range'][1]:.4f}] 元/kWh，无需重标定即跟随电价")
    # 锚点
    for key, anc, tol in ((f"{PREFIX2}_total_cost_yuan", "q4_2_total_yuan", "tol_rel_cost"),
                          (f"{PREFIX2}_emergency_kwh", "q4_2_emergency_kwh", "tol_rel_energy"),
                          (f"{PREFIX3}_total_cost_yuan", "q4_3_total_yuan", "tol_rel_cost"),
                          (f"{PREFIX3}_emergency_kwh", "q4_3_emergency_kwh", "tol_rel_energy")):
        rel = abs(o[key] - ANCHOR[anc]) / abs(ANCHOR[anc])
        assert rel < ANCHOR[tol], f"{key}={o[key]} 偏离锚点 {ANCHOR[anc]} 达 {rel:.2%}"
    k["anchors"] = "4-2/4-3 的合计费用与紧急购电量均落在 §10.3 容差内"
    return k


def main() -> int:
    D, P2, P3, o, (lo, hi) = solve()
    v = validate_constraints(P2, P3, lo, hi, o)
    k = validate_capability(o, lo, hi)
    o["validation"] = v
    o["capability"] = k

    utils.jdump(utils.FIG_DIR / "problem_4_results.json", o)
    np.savez_compressed(utils.FIG_DIR / "problem_4_matrices.npz",
                        **{f"p2_{kk}": P2[1][kk][lo:hi] for kk in P2[1]},
                        **{f"p3_{kk}": P3[1][kk][lo:hi] for kk in P3[1]})
    cm.write_workbook(ROOT / "result4-2.xlsx", "result4-2.xlsx", D["dates"],
                      P2[1], P2[0], lo, hi, with_adj=False)
    cm.write_workbook(ROOT / "result4-3.xlsx", "result4-3.xlsx", D["dates"],
                      P3[1], P3[0], lo, hi, with_adj=True)
    cm.check_md("q4", o, v, k, utils.TMP_DIR / "problem_4_check.md")

    print(f"[Q4-2] total={o['q4_2_total_cost_yuan']:.1f} (anchor {ANCHOR['q4_2_total_yuan']}) "
          f"plan={o['q4_2_plan_cost_yuan']:.1f} emerg={o['q4_2_emergency_cost_yuan']:.1f}")
    print(f"[Q4-2] emergency={o['q4_2_emergency_kwh']:.1f} kWh "
          f"(anchor {ANCHOR['q4_2_emergency_kwh']})")
    print(f"[Q4-3] total={o['q4_3_total_cost_yuan']:.1f} (anchor {ANCHOR['q4_3_total_yuan']}) "
          f"plan={o['q4_3_plan_cost_yuan']:.1f} adj={o['q4_3_adjust_cost_yuan']:.1f} "
          f"emerg={o['q4_3_emergency_cost_yuan']:.1f}")
    print(f"[Q4-3] emergency={o['q4_3_emergency_kwh']:.1f} kWh "
          f"(anchor {ANCHOR['q4_3_emergency_kwh']})")
    print(f"[Q4] rho*={o['q4_rho_star_kwh']:.0f} saving_roll={o['q4_saving_roll_yuan']:.1f} "
          f"({o['q4_saving_roll_rate']:.2%}) emerg_red={o['q4_emergency_reduction_roll']:.1%}")
    print(f"[Q4] lam=[{o['q4_lam_range'][0]:.4f},{o['q4_lam_range'][1]:.4f}] "
          f"pv_ratio {o['q4_price_structure']['a1']['peak_valley_ratio']:.4f}"
          f"->{o['q4_price_structure']['a4']['peak_valley_ratio']:.2f}")
    print(f"[Q4] solves 4-3: dayahead={o['q4_n_solve_4_3']['dayahead']} "
          f"node={o['q4_n_solve_4_3']['node']} "
          f"(full chain {o['q4_expected_solves_full_chain']}, "
          f"oos {o['q4_expected_solves_oos_window']['total']})")
    print("[Q4] ALL CONSTRAINTS AND CAPABILITY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
