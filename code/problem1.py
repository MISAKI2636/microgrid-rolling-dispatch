# -*- coding: utf-8 -*-
"""问题一：确定性日前购电线性规划（MODELING_REPORT.md §5，能力项 P1-C1…P1-C4）。

附件1 典型日，144 段，日闭合 S_T = S_0，无备用裕度、无水价。
前缀和消去储电量后为 432 变量 × 433 行 LP，method='highs'。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import dataio
import deliver
import lp
import utils
from params import (T, SEG_H, S_INIT, S_MIN, S_MAX, E_MAX, ETA, ETA_SQ, EPS_FLUX,
                    TABLE1_SEG1, TABLE1_LABELS, N_BLOCK, ANCHOR, TOL, ROOT)


def solve() -> dict:
    a1 = dataio.load_attach1()
    price, load_kw, pv_kw = a1["price"], a1["load_kw"], a1["pv_kw"]
    load, pv = load_kw * SEG_H, pv_kw * SEG_H

    r = lp.dayahead_lp(price, load, pv, S_INIT, rho=0.0, lam=0.0, closure=True)
    g, c, u, soc = r["g"], r["c"], r["u"], r["soc"]

    # 对照口径：无储能基线，以及关掉 ε 正则的退化解
    base_g = np.maximum(load - pv, 0.0)
    base_cost = float(price @ base_g)
    r_noeps = lp.dayahead_lp(price, load, pv, S_INIT, closure=True, eps=0.0)
    sim_noeps = int((np.minimum(r_noeps["c"], r_noeps["u"]) > TOL["simultaneous_kwh"]).sum())

    out = {
        "problem": 1,
        "q1_plan_cost_yuan": r["plan_cost"],
        "q1_baseline_nostorage_yuan": base_cost,
        "q1_saving_yuan": base_cost - r["plan_cost"],
        "q1_saving_rate": (base_cost - r["plan_cost"]) / base_cost,
        "q1_charge_kwh": float(c.sum()),
        "q1_discharge_kwh": float(u.sum()),
        "q1_discharge_over_charge": float(u.sum() / c.sum()),
        "q1_eta_squared": float(ETA_SQ),
        "q1_purchase_kwh": float(g.sum()),
        "q1_soc_min_kwh": float(soc.min()),
        "q1_soc_max_kwh": float(soc.max()),
        "q1_soc_end_kwh": r["s_end"],
        "q1_n_var": r["n_var"],
        "q1_n_row": r["n_row"],
        "q1_lp_status": r["status"],
        "q1_n_simultaneous": int((np.minimum(c, u) > TOL["simultaneous_kwh"]).sum()),
        "q1_n_simultaneous_no_eps": sim_noeps,
        "q1_cost_no_eps_yuan": r_noeps["plan_cost"],
        "q1_eps_cost_rel_change": (r_noeps["plan_cost"] - r["plan_cost"]) / r["plan_cost"],
        "q1_charge_weighted_price": float((price * c).sum() / c.sum()),
        "q1_discharge_weighted_price": float((price * u).sum() / u.sum()),
        # ---- §11 绘图数组 ----
        "seg_index_1based": list(range(1, T + 1)),
        "price": price, "load_kw": load_kw, "pv_kw": pv_kw,
        "load_kwh": load, "pv_kwh": pv,
        "g_kwh": g, "c_kwh": c, "u_kwh": u, "soc_kwh": soc,
        "net_load_kwh": load - pv,
        "net_load_duration_a1": np.sort(load - pv)[::-1],
        "baseline_g_kwh": base_g,
        "time_labels": a1["time_labels"],
        # 表1 六个上报时段（§5.5）
        "table1_labels": TABLE1_LABELS,
        "table1_seg1": TABLE1_SEG1,
        "table1_g_kwh": [float(g[s - 1]) for s in TABLE1_SEG1],
        "table1_c_kwh": [float(c[s - 1]) for s in TABLE1_SEG1],
        "table1_u_kwh": [float(u[s - 1]) for s in TABLE1_SEG1],
        "table1_soc_kwh": [float(soc[s - 1]) for s in TABLE1_SEG1],
        # 表2 六个 4 小时区间
        "table2_labels": [deliver.block_label(k) for k in range(N_BLOCK)],
        "table2_charge_kwh": deliver.block_sums(c),
        "table2_discharge_kwh": deliver.block_sums(u),
        "table2_soc_start_kwh": float(S_INIT),
        "table2_soc_end_kwh": r["s_end"],
    }
    return out, (price, load, pv, g, c, u, soc, base_cost)


def validate_constraints(o: dict, arrs) -> dict:
    """R1–R7 全部从数组复算，不看求解器状态码。"""
    price, load, pv, g, c, u, soc, base_cost = arrs
    v = {}
    v["soc"] = utils.check_soc(c, u, S_INIT, soc, tag="Q1")
    v["balance"] = utils.check_balance(g, pv, u, c, load, tag="Q1")
    v["power"] = utils.check_power(c, u, tag="Q1")
    v["nonneg"] = utils.check_nonneg(g=g, c=c, u=u, tag="Q1")
    v["simultaneous"] = utils.check_simultaneous(c, u, tag="Q1")
    v["closure"] = utils.check_closure(o["q1_soc_end_kwh"], S_INIT, tag="Q1")
    # 弃光为 0（问题1 无弃光）：供给恰好覆盖，光伏全用
    v["curtail_zero"] = {"max_surplus_unused": float(
        np.maximum(g + pv + u - c - load, 0.0).max())}
    return v


def validate_capability(o: dict) -> dict:
    """能力项 falsifiable_check 的硬断言（P1-C1…P1-C4）。"""
    k = {}
    # P1-C1：LP 规模与状态
    assert o["q1_n_var"] == ANCHOR["q1_n_var"], f"变量数 {o['q1_n_var']}"
    assert o["q1_n_row"] == ANCHOR["q1_n_row"], f"行数 {o['q1_n_row']}"
    assert o["q1_lp_status"] == 0, "LP 未取最优"
    k["P1-C1"] = f"LP {o['q1_n_var']}var×{o['q1_n_row']}row status=0"
    # P1-C2：母线侧口径 —— 放/充比恒为 η²
    assert abs(o["q1_discharge_over_charge"] - ETA_SQ) < TOL["eta_ratio"], \
        f"放/充比 {o['q1_discharge_over_charge']} 应为 η²={ETA_SQ}"
    k["P1-C2"] = f"Σu/Σc={o['q1_discharge_over_charge']:.6f}=η²"
    # P1-C3：储能确有经济价值，且低价充高价放
    assert o["q1_plan_cost_yuan"] < o["q1_baseline_nostorage_yuan"], "储能未省钱"
    assert o["q1_charge_weighted_price"] < o["q1_discharge_weighted_price"], "未低买高卖"
    k["P1-C3"] = (f"省 {o['q1_saving_yuan']:.2f} 元 ({o['q1_saving_rate']:.2%})，"
                  f"充均价 {o['q1_charge_weighted_price']:.4f} < 放均价 "
                  f"{o['q1_discharge_weighted_price']:.4f}")
    # P1-C4：ε 正则消除退化，且代价可忽略
    assert o["q1_n_simultaneous"] == 0, "仍有同时充放段"
    assert abs(o["q1_eps_cost_rel_change"]) < ANCHOR["tol_rel_cost"], "ε 代价过大"
    k["P1-C4"] = (f"同时充放 {o['q1_n_simultaneous_no_eps']}→0，"
                  f"费用相对变化 {o['q1_eps_cost_rel_change']:.2e}")
    # 锚点核对（§10.3）
    for key, anc in (("q1_plan_cost_yuan", "q1_cost_yuan"),
                     ("q1_baseline_nostorage_yuan", "q1_baseline_nostorage_yuan"),
                     ("q1_charge_kwh", "q1_charge_kwh"),
                     ("q1_discharge_kwh", "q1_discharge_kwh")):
        rel = abs(o[key] - ANCHOR[anc]) / abs(ANCHOR[anc])
        assert rel < ANCHOR["tol_rel_cost"], f"{key} 偏离锚点 {rel:.2%}"
    k["anchors"] = "四个 §10.3 锚点全部落在 2% 内"
    return k


def main() -> int:
    o, arrs = solve()
    v = validate_constraints(o, arrs)
    k = validate_capability(o)
    o["validation"] = v
    o["capability"] = k

    utils.jdump(utils.FIG_DIR / "problem_1_results.json", o)
    price, load, pv, g, c, u, soc, _ = arrs
    deliver.write_result1(ROOT / "result1.xlsx", g, c, u, soc, price)

    lines = ["# 问题1 自检", "",
             f"- LP 规模 {o['q1_n_var']} 变量 × {o['q1_n_row']} 行，status={o['q1_lp_status']}",
             f"- 计划购电费 {o['q1_plan_cost_yuan']:.2f} 元（锚点 {ANCHOR['q1_cost_yuan']}）",
             f"- 无储能基线 {o['q1_baseline_nostorage_yuan']:.2f} 元，省 {o['q1_saving_rate']:.2%}",
             f"- 充 {o['q1_charge_kwh']:.2f} / 放 {o['q1_discharge_kwh']:.2f} kWh，"
             f"比值 {o['q1_discharge_over_charge']:.6f} = η²",
             f"- 储电量 [{o['q1_soc_min_kwh']:.1f}, {o['q1_soc_max_kwh']:.1f}]，"
             f"末值 {o['q1_soc_end_kwh']:.4f}（闭合偏差 {v['closure']['closure_dev']:.2e}）",
             f"- 供需平衡最大缺口 {v['balance']['max_shortfall']:.2e} kWh",
             f"- 同时充放 {o['q1_n_simultaneous']} 段（关 ε 时 {o['q1_n_simultaneous_no_eps']} 段）",
             ""]
    lines += [f"- {kk}: {vv}" for kk, vv in k.items()]
    utils.TMP_DIR.mkdir(parents=True, exist_ok=True)
    (utils.TMP_DIR / "problem_1_check.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"[Q1] cost={o['q1_plan_cost_yuan']:.2f} baseline={o['q1_baseline_nostorage_yuan']:.2f} "
          f"saving={o['q1_saving_rate']:.2%}")
    print(f"[Q1] LP {o['q1_n_var']}x{o['q1_n_row']} status={o['q1_lp_status']} "
          f"sim={o['q1_n_simultaneous']} (no-eps {o['q1_n_simultaneous_no_eps']})")
    print(f"[Q1] Σu/Σc={o['q1_discharge_over_charge']:.6f} eta^2={ETA_SQ:.6f}")
    print(f"[Q1] SOC[{o['q1_soc_min_kwh']:.1f},{o['q1_soc_max_kwh']:.1f}] "
          f"end={o['q1_soc_end_kwh']:.4f} balance_gap={v['balance']['max_shortfall']:.2e}")
    print("[Q1] ALL CONSTRAINTS AND CAPABILITY CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
