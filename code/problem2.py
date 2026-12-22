# -*- coding: utf-8 -*-
"""问题二：全年滚动日前计划 + 双侧备用裕度（§6，能力项 P2-C1…P2-C5）。

附件1 电价平铺全年；跨日储电量连续传递（无日闭合）；ρ=900 对称裕度只收紧日前界，
实时用完整物理区间；终端自适应水价 λ_d = η·mean(π_d)。
⛔ 禁读附件3（能力项 P2-C4）：光伏预测只用近 3 日均值持续法。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import common_multi as cm
import dataio
import forecast
import rollout
import utils
from params import (N_DAYS, OOS_IDX0, RHO_A1, S_INIT, S_MIN, S_MAX, ANCHOR, TOL,
                    LAM_A1_EXPECT, ROOT, EMERGENCY_MULT)

PREFIX = "q2"


def solve():
    D = dataio.load_all()
    pvs = forecast.build_self_forecasts(D["a2"], D["a1"])["pv_self"]
    price_mat = np.tile(D["a1"]["price"], (N_DAYS, 1))
    rec, M = rollout.run_year(D, price_mat, RHO_A1, pvs, use_nodes=False)
    lo, hi = OOS_IDX0
    tot = rollout.window_totals(rec, lo, hi)

    o = cm.totals_to_out(tot, PREFIX)
    o["problem"] = 2
    o[f"{PREFIX}_rho_kwh"] = float(RHO_A1)
    o[f"{PREFIX}_n_days"] = hi - lo
    o[f"{PREFIX}_uses_attachment3"] = False
    o[f"{PREFIX}_lam_expected"] = float(LAM_A1_EXPECT)
    # 无储能基线（同期，实时无电池）
    load_a, pv_a = M["load_act"], M["pv_act"]
    base = np.maximum(load_a - pv_a, 0.0)
    o[f"{PREFIX}_baseline_nostorage_yuan"] = float(
        (M["price"][lo:hi] * base[lo:hi]).sum())
    # ---- P2-C4 泄漏哨兵：附件3 整份置 NaN 重跑前 40 天，结果须逐位不变 ----
    D_nan = dict(D)
    D_nan["a3"] = dict(D["a3"])
    D_nan["a3"]["fc_kw"] = np.full_like(D["a3"]["fc_kw"], np.nan)
    rec_n, _ = rollout.run_year(D_nan, price_mat, RHO_A1, pvs, use_nodes=False,
                                n_days=40)
    dev = max(float(np.abs(np.asarray(rec_n[key])[:40]
                           - np.asarray(rec[key])[:40]).max())
              for key in ("plan_cost", "emergency_kwh", "s_end"))
    if dev != 0.0:
        raise AssertionError(f"附件3 置 NaN 后问题2 结果改变 {dev}，说明确实读了附件3")
    o[f"{PREFIX}_a3_nan_sentinel"] = (
        f"附件3 整份置 NaN 重跑 40 天，计划费/紧急量/末储电量最大偏差 {dev:.1f}"
        "（严格为 0），证明附件3 未进入问题2 计算路径")
    o[f"{PREFIX}_a3_nan_max_dev"] = dev

    o.update(cm.per_day_block(rec, M, D["dates"], lo, hi, PREFIX))
    # §11 绘图：全年 365 天日负载电量、θ 分组均值曲线
    o["load_daily_kwh_year"] = [float(x) for x in rec["load_act_kwh"]]
    o["pv_daily_kwh_year"] = [float(x) for x in rec["pv_act_kwh"]]
    o["theta_year"] = [int(x) for x in D["theta"]]
    th = np.asarray(D["theta"])
    o["load_mean_high_kw"] = [float(x) for x in D["a2"]["load_kw"][th == 0].mean(0)]
    o["load_mean_low_kw"] = [float(x) for x in D["a2"]["load_kw"][th == 1].mean(0)]
    o["net_load_duration_a2"] = [float(x) for x in
                                 np.sort((load_a - pv_a).ravel())[::-1][:1000]]
    # 逐日紧急购电量 vs 光伏预测误差（fig_emergency_scatter）
    o[f"{PREFIX}_daily_pv_forecast_err_kwh"] = [
        float(a - b) for a, b in zip(np.asarray(rec["pv_hat_kwh"])[lo:hi],
                                     np.asarray(rec["pv_act_kwh"])[lo:hi])]
    return D, rec, M, o, (lo, hi)


def validate_constraints(rec, M, lo, hi, o) -> dict:
    v = cm.validate_year(rec, M, lo, hi, tag="Q2")
    v["cost_additive"] = cm.cost_additive_check(o, PREFIX, "Q2")
    v["carry_first_day"] = {"s0_day0": float(rec["s0"][0]),
                            "expected": float(S_INIT)}
    return v


def validate_capability(o, rec, lo, hi) -> dict:
    k = {}
    # P2-C1：计划一经发布即锁定计费 —— 问题2 无调整费用
    assert abs(o[f"{PREFIX}_adjust_cost_yuan"]) < TOL["cost_additive_yuan"], "问题2 不应有调整费"
    k["P2-C1"] = f"调整费 {o[f'{PREFIX}_adjust_cost_yuan']:.2e} 元（计划锁定计费）"
    # P2-C2：跨日传递，非日闭合
    s0 = np.asarray(rec["s0"]); se = np.asarray(rec["s_end"])
    dev = float(np.abs(se[:-1] - s0[1:]).max())
    n_closed = int((np.abs(se - s0) < TOL["soc_kwh"]).sum())
    assert dev < TOL["carry_kwh"], f"跨日传递断裂 {dev}"
    assert n_closed < (hi - lo), "每天都闭合，说明误加了日闭合约束"
    k["P2-C2"] = f"跨日传递偏差 {dev:.2e} kWh，全年仅 {n_closed} 天恰好闭合"
    # P2-C3：储电量始终在物理区间内
    assert o[f"{PREFIX}_soc_viol_up_max"] <= TOL["soc_kwh"]
    assert o[f"{PREFIX}_soc_viol_lo_max"] <= TOL["soc_kwh"]
    k["P2-C3"] = (f"储电量 [{o[f'{PREFIX}_soc_min_kwh']:.1f}, "
                  f"{o[f'{PREFIX}_soc_max_kwh']:.1f}] 全程在 [{S_MIN}, {S_MAX}] 内")
    # P2-C4：未用附件3 —— 可反驳检验：把官方预报整份置为 NaN 重跑一天，
    # 若结果逐位不变，则附件3 确未进入问题2 的计算路径。
    assert o[f"{PREFIX}_uses_attachment3"] is False
    k["P2-C4"] = o[f"{PREFIX}_a3_nan_sentinel"]
    # P2-C5：裕度确实留出了实时吸纳空间 —— 紧急购电量有限且储能被真正调用
    assert o[f"{PREFIX}_charge_kwh"] > 0 and o[f"{PREFIX}_discharge_kwh"] > 0
    k["P2-C5"] = (f"ρ={RHO_A1:.0f} kWh，紧急购电 {o[f'{PREFIX}_emergency_kwh']:.1f} kWh，"
                  f"充 {o[f'{PREFIX}_charge_kwh']:.0f}/放 {o[f'{PREFIX}_discharge_kwh']:.0f} kWh")
    # 锚点
    for key, anc, tol in ((f"{PREFIX}_total_cost_yuan", "q2_total_yuan", "tol_rel_cost"),
                          (f"{PREFIX}_emergency_kwh", "q2_emergency_kwh", "tol_rel_energy")):
        rel = abs(o[key] - ANCHOR[anc]) / abs(ANCHOR[anc])
        assert rel < ANCHOR[tol], f"{key} 偏离锚点 {rel:.2%}"
    k["anchors"] = "合计费用与紧急购电量均落在 §10.3 容差内"
    return k


def main() -> int:
    D, rec, M, o, (lo, hi) = solve()
    v = validate_constraints(rec, M, lo, hi, o)
    k = validate_capability(o, rec, lo, hi)
    o["validation"] = v
    o["capability"] = k

    utils.jdump(utils.FIG_DIR / "problem_2_results.json", o)
    np.savez_compressed(utils.FIG_DIR / "problem_2_matrices.npz",
                        **{kk: M[kk][lo:hi] for kk in M})
    cm.write_workbook(ROOT / "result2.xlsx", "result2.xlsx", D["dates"], M, rec,
                      lo, hi, with_adj=False)
    cm.check_md("q2", o, v, k, utils.TMP_DIR / "problem_2_check.md")

    print(f"[Q2] total={o['q2_total_cost_yuan']:.1f} (anchor {ANCHOR['q2_total_yuan']})")
    print(f"[Q2] plan={o['q2_plan_cost_yuan']:.1f} adjust={o['q2_adjust_cost_yuan']:.2e} "
          f"emergency={o['q2_emergency_cost_yuan']:.1f}")
    print(f"[Q2] emergency={o['q2_emergency_kwh']:.1f} kWh "
          f"(anchor {ANCHOR['q2_emergency_kwh']}) curtail={o['q2_curtail_kwh']:.1f} kWh")
    print(f"[Q2] SOC[{o['q2_soc_min_kwh']:.1f},{o['q2_soc_max_kwh']:.1f}] "
          f"balance_gap={o['q2_balance_gap_max']:.2e} sim={o['q2_n_simultaneous']}")
    print(f"[Q2] days={o['q2_n_days']} traj_dev={v['soc_traj_max_dev']:.2e}")
    print("[Q2] ALL CONSTRAINTS AND CAPABILITY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
