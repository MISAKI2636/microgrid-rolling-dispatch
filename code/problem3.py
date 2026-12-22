# -*- coding: utf-8 -*-
"""问题三：四节点滚动修正 + 不对称调整费用的 ℓ1 线性化（§7，能力项 P3-C1…P3-C5）。

在问题2 的日前计划上，于 0:00/6:00/12:00/18:00 四个发布节点用**实测**储电量与
附件3 组合预报重优化剩余时段；调整费按 ℓ1 恒等式计，罚基准恒为 0:00 的 g⁰。
节点 LP 显式含紧急购电变量 e（系数 5π），故会主动用 1.5π 的追加购电替代它。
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
from params import (N_DAYS, OOS_IDX0, RHO_A1, S_INIT, S_MIN, S_MAX, ANCHOR, TOL,
                    TAU_LIST, TAU0_LIST, ALPHA_NODE, GRID, ROOT, ADJ_UP_MULT,
                    EMERGENCY_MULT, ADJ_DOWN_MULT, CAL_IDX0, SEG_H)

PREFIX = "q3"


def solve():
    D = dataio.load_all()
    pvs = forecast.build_self_forecasts(D["a2"], D["a1"])["pv_self"]
    price_mat = np.tile(D["a1"]["price"], (N_DAYS, 1))
    rec, M = rollout.run_year(D, price_mat, RHO_A1, pvs, use_nodes=True,
                              plan_alpha0=ALPHA_NODE[0])
    lo, hi = OOS_IDX0
    tot = rollout.window_totals(rec, lo, hi)

    o = cm.totals_to_out(tot, PREFIX)
    o["problem"] = 3
    o[f"{PREFIX}_rho_kwh"] = float(RHO_A1)
    o[f"{PREFIX}_n_days"] = hi - lo
    o[f"{PREFIX}_tau_1based"] = list(TAU_LIST)
    o[f"{PREFIX}_alpha_node"] = list(ALPHA_NODE)
    o.update(cm.per_day_block(rec, M, D["dates"], lo, hi, PREFIX))

    # ---- §7.5 信息价值分解：四种节点子集 ----
    # 空子集 = 无任何修正节点，此时附件3 完全不可用（连 0:00 组合预报也没有），
    # 即退化为问题2 本身，故 plan_alpha0=None；非空子集用 α₀ 组合计划。
    voi = []
    for sub in GRID["node_subsets"]:
        sub = list(sub)
        r_s, _ = rollout.run_year(D, price_mat, RHO_A1, pvs, use_nodes=bool(sub),
                                  node_subset=sub,
                                  plan_alpha0=ALPHA_NODE[0] if sub else None)
        t_s = rollout.window_totals(r_s, lo, hi)
        voi.append({"subset": sub,
                    "label": "仅0:00（=问题2）" if not sub else "0:00+" + "+".join(
                        f"{TAU0_LIST[i] // 6}:00" for i in sub),
                    "total_cost_yuan": t_s["total_cost"],
                    "emergency_kwh": t_s["emergency_kwh"],
                    "adjust_cost_yuan": t_s["adjust_cost"]})
    best = min(x["total_cost_yuan"] for x in voi)
    for x in voi:
        x["rel_worse"] = (x["total_cost_yuan"] - best) / best
    o[f"{PREFIX}_voi_subsets"] = voi

    # ---- §7.5 四节点段级 RMSE 随提前期（fig_forecast_decay）----
    # remaining_pv 同时给留出集与 1 月标定集：§4.3 表的 0.0 kWh 是 1 月口径，
    # 留出集含夏季日落更晚的日子，18:00 后仍有小量尾巴（占日光伏 ~0.2%）。
    c0, c1 = max(CAL_IDX0[0], 1), CAL_IDX0[1]
    decay = []
    for k, tau0 in enumerate(TAU0_LIST):
        off = np.vstack([forecast.pv_official_pchip(D["a3"]["fc_kw"][d],
                                                   D["a2"]["pv_kw"][d], k)
                         for d in range(lo, hi)])
        comb = ALPHA_NODE[k] * off + (1 - ALPHA_NODE[k]) * pvs[lo:hi]
        act = D["a2"]["pv_kw"][lo:hi]
        r = (comb - act)[:, tau0:]
        rem = float(act[:, tau0:].sum(1).mean() * SEG_H)
        decay.append({"node": k, "tau0": int(tau0), "alpha": float(ALPHA_NODE[k]),
                      "rmse_kw": float(np.sqrt((r ** 2).mean())),
                      "remaining_pv_kwh": rem,
                      "remaining_pv_share": rem / float(act.sum(1).mean() * SEG_H),
                      "remaining_pv_kwh_cal": float(
                          D["a2"]["pv_kw"][c0:c1][:, tau0:].sum(1).mean() * SEG_H)})
    o[f"{PREFIX}_forecast_decay"] = decay
    o[f"{PREFIX}_pv_resid_kw"] = [float(x) for x in
                                  (ALPHA_NODE[0] * np.vstack(
                                      [forecast.pv_official_pchip(
                                          D["a3"]["fc_kw"][d], D["a2"]["pv_kw"][d], 0)
                                       for d in range(lo, hi)])
                                   + (1 - ALPHA_NODE[0]) * pvs[lo:hi]
                                   - D["a2"]["pv_kw"][lo:hi]).ravel()[:2000]]
    return D, rec, M, o, (lo, hi)


def validate_constraints(rec, M, lo, hi, o) -> dict:
    v = cm.validate_year(rec, M, lo, hi, tag="Q3")
    v["cost_additive"] = cm.cost_additive_check(o, PREFIX, "Q3")
    # ℓ1 恒等式逐日复算（R9）
    dev = 0.0
    for d in range(lo, hi):
        r = utils.check_l1_identity(M["price"][d], M["g0"][d], M["g_tilde"][d],
                                    tag=f"Q3 d={d}")
        dev = max(dev, r["l1_dev"])
    v["l1_identity_max_dev"] = dev
    # R10：调整后购电量非负
    v["adjust_down_bound"] = utils.check_adjust_down_bound(
        M["g0"][lo:hi], M["g_tilde"][lo:hi], tag="Q3")
    return v


def validate_capability(o, rec, lo, hi) -> dict:
    k = {}
    # P3-C1：四节点确实介入 —— 存在非零调整量
    assert o[f"{PREFIX}_adjust_cost_yuan"] > 0, "调整费为 0，节点未介入"
    assert o[f"{PREFIX}_n_fallback"] == 0, f"有 {o[f'{PREFIX}_n_fallback']} 次 LP 退化"
    k["P3-C1"] = (f"四节点 τ={TAU_LIST} 全部求解成功（退化 0 次），"
                  f"调整费 {o[f'{PREFIX}_adjust_cost_yuan']:.1f} 元")
    # P3-C2：滚动修正确实降低紧急购电
    q2 = utils.jload(utils.FIG_DIR / "problem_2_results.json")
    red = (q2["q2_emergency_kwh"] - o[f"{PREFIX}_emergency_kwh"]) / q2["q2_emergency_kwh"]
    assert red > 0.6, f"紧急购电降幅仅 {red:.2%}，应 > 60%"
    k["P3-C2"] = (f"紧急购电 {q2['q2_emergency_kwh']:.1f} → "
                  f"{o[f'{PREFIX}_emergency_kwh']:.1f} kWh，降幅 {red:.1%}")
    o[f"{PREFIX}_emergency_reduction_vs_q2"] = float(red)
    # P3-C3：ℓ1 恒等式成立
    assert o[f"{PREFIX}_l1_dev_max"] < TOL["l1_identity_yuan"] * 1e6
    k["P3-C3"] = f"ℓ1 恒等式最大偏差 {o[f'{PREFIX}_l1_dev_max']:.2e} 元"
    # P3-C4：三段成本相加闭合，且总成本低于问题2
    assert o[f"{PREFIX}_total_cost_yuan"] < q2["q2_total_cost_yuan"], "滚动修正没省钱"
    save = q2["q2_total_cost_yuan"] - o[f"{PREFIX}_total_cost_yuan"]
    o[f"{PREFIX}_saving_vs_q2_yuan"] = float(save)
    o[f"{PREFIX}_saving_vs_q2_rate"] = float(save / q2["q2_total_cost_yuan"])
    k["P3-C4"] = (f"合计 {o[f'{PREFIX}_total_cost_yuan']:.1f} 元，比问题2 省 "
                  f"{save:.1f} 元（{save / q2['q2_total_cost_yuan']:.2%}）")
    # P3-C5：信息价值单调 —— 节点越多越省，且 18:00 的价值来自状态反馈
    voi = o[f"{PREFIX}_voi_subsets"]
    costs = [x["total_cost_yuan"] for x in voi]
    assert costs == sorted(costs, reverse=True), f"节点子集费用非单调递减：{costs}"
    dec = o[f"{PREFIX}_forecast_decay"]
    assert dec[3]["remaining_pv_kwh_cal"] < 1.0, "1 月 18:00 后剩余光伏应约为 0"
    assert dec[3]["remaining_pv_share"] < 0.01, "留出集 18:00 后剩余光伏占比应 <1%"
    assert dec[2]["rmse_kw"] < dec[0]["rmse_kw"], "12:00 段级 RMSE 应低于 0:00"
    k["P3-C5"] = (f"节点子集费用单调递减 {[round(c, 1) for c in costs]}；"
                  f"18:00 后剩余光伏 1 月 {dec[3]['remaining_pv_kwh_cal']:.2f} kWh、"
                  f"留出集 {dec[3]['remaining_pv_kwh']:.1f} kWh"
                  f"（占日光伏 {dec[3]['remaining_pv_share']:.2%}）"
                  "，故 18:00 的价值来自状态反馈而非预报信息")
    # 锚点
    for key, anc, tol in ((f"{PREFIX}_total_cost_yuan", "q3_total_yuan", "tol_rel_cost"),
                          (f"{PREFIX}_emergency_kwh", "q3_emergency_kwh", "tol_rel_energy")):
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

    utils.jdump(utils.FIG_DIR / "problem_3_results.json", o)
    np.savez_compressed(utils.FIG_DIR / "problem_3_matrices.npz",
                        **{kk: M[kk][lo:hi] for kk in M})
    cm.write_workbook(ROOT / "result3.xlsx", "result3.xlsx", D["dates"], M, rec,
                      lo, hi, with_adj=True)
    cm.check_md("q3", o, v, k, utils.TMP_DIR / "problem_3_check.md")

    print(f"[Q3] total={o['q3_total_cost_yuan']:.1f} (anchor {ANCHOR['q3_total_yuan']})")
    print(f"[Q3] plan={o['q3_plan_cost_yuan']:.1f} adjust={o['q3_adjust_cost_yuan']:.1f} "
          f"emergency={o['q3_emergency_cost_yuan']:.1f}")
    print(f"[Q3] emergency={o['q3_emergency_kwh']:.1f} kWh "
          f"(anchor {ANCHOR['q3_emergency_kwh']}) reduction={o['q3_emergency_reduction_vs_q2']:.1%}")
    print(f"[Q3] saving vs Q2 = {o['q3_saving_vs_q2_yuan']:.1f} yuan "
          f"({o['q3_saving_vs_q2_rate']:.2%})")
    print(f"[Q3] l1_dev={o['q3_l1_dev_max']:.2e} fallback={o['q3_n_fallback']} "
          f"SOC[{o['q3_soc_min_kwh']:.1f},{o['q3_soc_max_kwh']:.1f}]")
    print(f"[Q3] VOI costs={[round(x['total_cost_yuan'], 1) for x in o['q3_voi_subsets']]}")
    print("[Q3] ALL CONSTRAINTS AND CAPABILITY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
