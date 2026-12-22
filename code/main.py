# -*- coding: utf-8 -*-
"""全流程编排：数据层 → 预测层 → 问题1 → 问题2 → 问题3 → 问题4 → 敏感性 → 汇总。

用法：
  python _utils/run_compute.py code/main.py            # 全跑（带检查点复用）
  python _utils/run_compute.py code/main.py --force    # 忽略检查点强制重算
  python _utils/run_compute.py code/main.py --only assemble   # 只重装 all_results.json

检查点（_utils/compute_checkpoint.py）按"输入 + 源码 + 参数"指纹复用：
任一被依赖的 .py / JSON / 附件变了，指纹变，该阶段自动重算；未变则跳过重算，
但**仍然重新校验落盘产物**（validator 逐条复算标量，绝不只看文件在不在）。

⛔ 汇总层铁律：合同命名的裸标量键（logic_audit 的 constraints_with_margin /
   equivalence_claims 直接按名取值）只允许出现在 all_results.json 一处，
   避免同名量在不同问的文件里取到不同数值而被判 NEEDS_EVIDENCE。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_utils"))

import numpy as np

import utils
from compute_checkpoint import CaseCheckpoint
from params import (ROOT, CODE_DIR, T, N_DAYS, N_OOS, ETA, ETA_SQ, S_MIN, S_MAX,
                    E_MAX, RHO_A1, RHO_A4, EPS_FLUX, TOL, ANCHOR, OOS_IDX0,
                    CAL_IDX0, SEG_H)

PY = sys.executable
STAGES = ("data_check", "problem1", "problem2", "problem3", "problem4",
          "sensitivity_analysis")
# 各阶段的落盘结果文件（汇总层与检查点校验都从这里取）
RESULT_OF = {
    "data_check": "data_check_results.json",
    "problem1": "problem_1_results.json",
    "problem2": "problem_2_results.json",
    "problem3": "problem_3_results.json",
    "problem4": "problem_4_results.json",
    "sensitivity_analysis": "sensitivity_results.json",
}
# 阶段依赖：源码 + 数据 + 上游结果（指纹里只放文件，参数走 parameters）
COMMON_SRC = ["code/params.py", "code/PARAMS_CALIBRATED.json", "code/utils.py",
              "code/dataio.py", "code/forecast.py", "PROBLEM_FACTS.json",
              "DATA_PROFILE.json"]
DATA_FILES = [f"user_data/附件{i}.xlsx" for i in (1, 2, 3, 4)]
MODEL_SRC = ["code/lp.py", "code/rollout.py", "code/common_multi.py",
             "code/deliver.py"]
DEPS = {
    "data_check": COMMON_SRC + DATA_FILES + ["code/data_check.py"],
    "problem1": COMMON_SRC + DATA_FILES + MODEL_SRC + ["code/problem1.py"],
    "problem2": COMMON_SRC + DATA_FILES + MODEL_SRC + ["code/problem2.py"],
    "problem3": COMMON_SRC + DATA_FILES + MODEL_SRC + ["code/problem3.py"],
    "problem4": COMMON_SRC + DATA_FILES + MODEL_SRC + ["code/problem4.py"],
    "sensitivity_analysis": COMMON_SRC + DATA_FILES + MODEL_SRC
                            + ["code/sensitivity_analysis.py"],
}


def _params(stage: str) -> dict:
    """进指纹的参数：改了裕度/正则/划分，检查点必须失效。"""
    return {"stage": stage, "rho_a1": RHO_A1, "rho_a4": RHO_A4, "eps": EPS_FLUX,
            "T": T, "n_days": N_DAYS, "cal": list(CAL_IDX0), "oos": list(OOS_IDX0),
            "numpy": np.__version__, "tol": TOL}


# ---------------- 阶段校验器：复算标量，不看"文件在不在" ----------------

def _v_data(_d) -> bool:
    o = utils.jload(utils.FIG_DIR / RESULT_OF["data_check"])
    c1, c3, c4 = (o["checkpoint_1_shapes"], o["checkpoint_3_attach1_vs_attach2"],
                  o["checkpoint_4_day_types"])
    return bool(c1["a2_load_shape"] == [N_DAYS, T + 1]
                and c3["load_max_abs_dev_kw"] <= c3["tol_kw"]
                and c4["n_low_days"] == 104)


def _v_q1(_d) -> bool:
    o = utils.jload(utils.FIG_DIR / RESULT_OF["problem1"])
    return bool(abs(o["q1_discharge_over_charge"] - ETA_SQ) < TOL["eta_ratio"]
                and o["q1_n_simultaneous"] == 0
                and abs(o["q1_soc_end_kwh"] - o["table2_soc_start_kwh"]) < TOL["closure_kwh"]
                and abs(o["q1_plan_cost_yuan"] - ANCHOR["q1_cost_yuan"])
                < ANCHOR["tol_rel_cost"] * ANCHOR["q1_cost_yuan"])


def _v_multi(pfx: str, key: str, anchor: str):
    def _v(_d) -> bool:
        o = utils.jload(utils.FIG_DIR / RESULT_OF[key])
        tot = o[f"{pfx}_total_cost_yuan"]
        parts = (o[f"{pfx}_plan_cost_yuan"] + o[f"{pfx}_adjust_cost_yuan"]
                 + o[f"{pfx}_emergency_cost_yuan"])
        return bool(abs(tot - parts) <= TOL["cost_additive_yuan"] * max(1.0, abs(tot))
                    and o[f"{pfx}_soc_max_kwh"] <= S_MAX + TOL["soc_kwh"]
                    and o[f"{pfx}_soc_min_kwh"] >= S_MIN - TOL["soc_kwh"]
                    and o[f"{pfx}_n_simultaneous"] == 0
                    and o[f"{pfx}_balance_gap_max"] <= TOL["balance_kwh"]
                    and abs(tot - ANCHOR[anchor]) < ANCHOR["tol_rel_cost"] * ANCHOR[anchor])
    return _v


def _v_q4(_d) -> bool:
    o = utils.jload(utils.FIG_DIR / RESULT_OF["problem4"])
    if abs(o["q4_rho_star_kwh"] - RHO_A4) > TOL["soc_kwh"]:
        return False
    return bool(_v_multi("q4_2", "problem4", "q4_2_total_yuan")(None)
                and _v_multi("q4_3", "problem4", "q4_3_total_yuan")(None))


def _v_sens(_d) -> bool:
    o = utils.jload(utils.FIG_DIR / RESULT_OF["sensitivity_analysis"])
    v = o["validation"]
    signs = {b["quantity"]: b["probe_delta_sign"] for b in o["logic_probes"]["bounds"]}
    return bool(v["monotonic_all_pass"] and v["bound_probes_all_pass"]
                and v["leakage_max_dev_kwh"] <= 0.0
                and v["activity"]["n_simultaneous"] == 0
                and signs["soc_max"] < 0 and signs["soc_min"] > 0
                and signs["power_per_segment"] < 0 and signs["adjust_down_bound"] < 0)


VALIDATOR = {"data_check": _v_data, "problem1": _v_q1,
             "problem2": _v_multi("q2", "problem2", "q2_total_yuan"),
             "problem3": _v_multi("q3", "problem3", "q3_total_yuan"),
             "problem4": _v_q4, "sensitivity_analysis": _v_sens}


def run_stage(stage: str, force: bool) -> dict:
    """跑一个阶段；检查点命中且校验通过则跳过重算。"""
    ck = CaseCheckpoint(ROOT, f"comp-code/{stage}", dependencies=DEPS[stage],
                        parameters=_params(stage))
    val = VALIDATOR[stage]
    out_p = utils.FIG_DIR / RESULT_OF[stage]
    if not force and out_p.is_file():
        hit = ck.load(val)
        if hit is not None:
            print(f"[main] {stage}: 检查点命中且落盘产物复算通过，跳过重算 "
                  f"({hit.get('elapsed_s', 0):.1f}s 原耗时)")
            return hit
    t0 = time.time()
    r = subprocess.run([PY, str(ROOT / "_utils" / "run_compute.py"),
                        f"code/{stage}.py"], cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    sys.stdout.write(r.stdout)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-4000:])
        raise RuntimeError(f"{stage} 失败，returncode={r.returncode}")
    rec = {"stage": stage, "elapsed_s": time.time() - t0,
           "result_file": RESULT_OF[stage]}
    ck.save(rec, val)
    return rec


# ---------------- 特征探测：observed_model_features 按代码实际入模项重写 ----------------
# 每项给出「文件 + 正则」双锚：正则必须命中该特征真正入模的那行，命中不了就减项，
# 让 logic_audit 的特征完整性闸抓到实现缺项（禁止照抄建模报告的声明值）。
FEATURE_EVIDENCE = {
    "prefix_sum_soc_elimination":
        [("code/lp.py", r"LAM_TRIL\s*=\s*np\.tril")],
    "epsilon_flux_regularizer":
        [("code/lp.py", r"cost\[n:2 \* n\]\s*=\s*eps\s*-\s*lam \* ETA_C")],
    "two_sided_reserve_margin":
        [("code/lp.py", r"lb\s*=\s*max\(S_MIN,\s*min\(S_MIN \+ rho_lo,\s*s0\)\)"),
         ("code/lp.py", r"ub\s*=\s*min\(S_MAX,\s*max\(S_MAX - rho_up,\s*s0\)\)")],
    "adaptive_terminal_water_value":
        [("code/lp.py", r"def water_value"),
         ("code/lp.py", r"cost\[2 \* n:\]\s*=\s*eps\s*\+\s*lam / ETA_D")],
    "explicit_emergency_variable_in_node_lp":
        [("code/lp.py", r"EMERGENCY_MULT \* pi\]\)")],
    "l1_identity_linearization":
        [("code/lp.py", r"ADJ_UP_MULT \* pi,\s*-ADJ_DOWN_MULT \* pi")],
    "measured_soc_as_node_initial_state":
        [("code/rollout.py", r"nd\s*=\s*lp\.node_lp\(.*s_cur"),
         ("code/rollout.py", r"s_cur\s*=\s*rk\[\"s_end\"\]")],
    "pchip_monotone_interpolation":
        [("code/forecast.py", r"PchipInterpolator\(xs,\s*ys\)\(SEG_RIGHT_H\[m\]\)")],
    "weekday_type_stratified_load_forecast":
        [("code/forecast.py", r"if theta\[j\] == theta\[d\]")],
    "per_node_convex_combination_alpha":
        [("code/forecast.py",
          r"alpha \* pv_official_pchip\(.*\) \+ \(1\.0 - alpha\) \* pv_self")],
}


def detect_features() -> dict:
    """按正则在源码里逐项找证据；命中则计入 observed，未命中如实减项。"""
    import re
    cache, observed, missing = {}, [], []
    for feat, anchors in FEATURE_EVIDENCE.items():
        hits = []
        for rel, pat in anchors:
            p = ROOT / rel
            if rel not in cache:
                cache[rel] = p.read_text(encoding="utf-8") if p.is_file() else ""
            m = re.search(pat, cache[rel])
            if m:
                ln = cache[rel][:m.start()].count("\n") + 1
                hits.append(f"{rel}:{ln}")
        if len(hits) == len(anchors):
            observed.append(feat)
        else:
            missing.append(feat)
    return {"observed_model_features": observed,
            "missing_model_features": missing,
            "evidence": {f: [f"{r}::{p}" for r, p in FEATURE_EVIDENCE[f]]
                         for f in FEATURE_EVIDENCE}}


# ---------------- 汇总层 ----------------

def _contract_scalars(res: dict) -> dict:
    """从落盘矩阵/结果复算合同命名的裸标量（logic_audit 按名取值）。

    ⛔ 只在 all_results.json 出现一次；数值一律复算或从各问结果取原值，不手抄。
    """
    p1, p2, p3, p4 = (res["problem1"], res["problem2"], res["problem3"],
                      res["problem4"])
    sens, dchk = res["sensitivity_analysis"], res["data_check"]
    fig = utils.FIG_DIR

    soc_max, soc_min = [], []
    c_max, u_max, g_min, bal, n_sim = [], [], [], [], 0
    for o, pfxs in ((p1, ["q1"]), (p2, ["q2"]), (p3, ["q3"]), (p4, ["q4_2", "q4_3"])):
        for q in pfxs:
            soc_max.append(o[f"{q}_soc_max_kwh"])
            soc_min.append(o[f"{q}_soc_min_kwh"])
            n_sim += int(o[f"{q}_n_simultaneous"])
    # 功率/购电下界/平衡缺口：从落盘决策矩阵逐段复算，不用各问自报的汇总
    for z_name, keys in (("problem_2_matrices.npz", [("c", "u", "g_tilde")]),
                         ("problem_3_matrices.npz", [("c", "u", "g_tilde")]),
                         ("problem_4_matrices.npz", [("p2_c", "p2_u", "p2_g_tilde"),
                                                     ("p3_c", "p3_u", "p3_g_tilde")])):
        z = np.load(fig / z_name)
        for kc, ku, kg in keys:
            c_max.append(float(z[kc].max())); u_max.append(float(z[ku].max()))
            g_min.append(float(z[kg].min()))
    c_max.append(float(np.max(p1["c_kwh"]))); u_max.append(float(np.max(p1["u_kwh"])))
    g_min.append(float(np.min(p1["g_kwh"])))
    bal = [p1["validation"]["balance"]["max_shortfall"], p2["q2_balance_gap_max"],
           p3["q3_balance_gap_max"], p4["q4_2_balance_gap_max"],
           p4["q4_3_balance_gap_max"]]

    # ℓ1 恒等式：分段不对称罚 vs 半价对称 ℓ1，跨 Q3/Q4-3 全留出集合并复算
    asym = ident = 0.0
    for z_name, (kp, k0, kt) in (("problem_3_matrices.npz", ("price", "g0", "g_tilde")),
                                 ("problem_4_matrices.npz",
                                  ("p3_price", "p3_g0", "p3_g_tilde"))):
        z = np.load(fig / z_name)
        pi, g0, gt = z[kp], z[k0], z[kt]
        asym += float((pi * np.minimum(g0, gt)).sum()
                      + 0.5 * (pi * np.maximum(g0 - gt, 0.0)).sum()
                      + 1.5 * (pi * np.maximum(gt - g0, 0.0)).sum())
        ident += float((pi * gt).sum() + 0.5 * (pi * np.abs(gt - g0)).sum())

    # 三段成本相加闭合：四个方案的合计 vs 分项和
    tot_rep = tot_part = 0.0
    for o, q in ((p2, "q2"), (p3, "q3"), (p4, "q4_2"), (p4, "q4_3")):
        tot_rep += o[f"{q}_total_cost_yuan"]
        tot_part += (o[f"{q}_plan_cost_yuan"] + o[f"{q}_adjust_cost_yuan"]
                     + o[f"{q}_emergency_cost_yuan"])

    lam_row = [r for r in sens["sens_lambda_holdout"] if r["mode"] == "adaptive"][0]
    l055 = [r for r in sens["sens_lambda_holdout"]
            if r["mode"] == "fixed" and abs(r["lam"] - 0.55) < 1e-12][0]
    eps_on = [r for r in sens["sens_eps"] if r["eps"] > 0][0]
    eps_off = [r for r in sens["sens_eps"] if r["eps"] == 0][0]
    c3 = dchk["checkpoint_3_attach1_vs_attach2"]

    return {
        # constraints_with_margin（9 项）
        "soc_max_observed": max(soc_max),
        "soc_min_observed": min(soc_min),
        "charge_max_observed": max(c_max),
        "discharge_max_observed": max(u_max),
        "purchase_min_observed": min(g_min),
        "balance_violation_max": max(bal),
        "simultaneous_charge_discharge_count": n_sim,
        "q1_soc_closure_abs_error": p1["validation"]["closure"]["closure_dev"],
        "leakage_sentinel_max_dev": sens["validation"]["leakage_max_dev_kwh"],
        # equivalence_claims（6 项）
        "cost_adjust_asymmetric": asym,
        "cost_adjust_l1_identity": ident,
        "q1_discharge_over_charge": p1["q1_discharge_over_charge"],
        "eta_squared": p1["q1_eta_squared"],
        "holdout_total_adaptive_lambda": lam_row["total_cost_yuan"],
        "holdout_total_lambda_055": l055["total_cost_yuan"],
        "plan_cost_with_eps": eps_on["plan_lp_cost_yuan"],
        "plan_cost_without_eps": eps_off["plan_lp_cost_yuan"],
        "attach1_daily_load_kwh": c3["a1_daily_load_kwh"],
        "attach2_mean_daily_load_kwh": c3["a2_mean_daily_load_kwh"],
        "cost_total_reported": tot_rep,
        "cost_plan_plus_adjust_plus_emergency": tot_part,
    }


def assemble() -> dict:
    """写 figures/all_results.json：合同裸标量 + 方向探针 + 各问关键量索引。"""
    res = {s: utils.jload(utils.FIG_DIR / RESULT_OF[s]) for s in STAGES}
    p1, p2, p3, p4 = (res["problem1"], res["problem2"], res["problem3"],
                      res["problem4"])
    sens = res["sensitivity_analysis"]
    feats = detect_features()
    out = dict(_contract_scalars(res))
    out["logic_probes"] = sens["logic_probes"]          # 方向/界探针上提
    out["observed_model_features"] = feats["observed_model_features"]
    out["feature_detection"] = feats
    out["headline"] = {
        "q1_plan_cost_yuan": p1["q1_plan_cost_yuan"],
        "q1_baseline_nostorage_yuan": p1["q1_baseline_nostorage_yuan"],
        "q1_saving_yuan": p1["q1_saving_yuan"],
        "q1_saving_rate": p1["q1_saving_rate"],
        "q2_total_cost_yuan": p2["q2_total_cost_yuan"],
        "q2_emergency_kwh": p2["q2_emergency_kwh"],
        "q2_baseline_nostorage_yuan": p2["q2_baseline_nostorage_yuan"],
        "q3_total_cost_yuan": p3["q3_total_cost_yuan"],
        "q3_emergency_kwh": p3["q3_emergency_kwh"],
        "q3_saving_vs_q2_yuan": p3["q3_saving_vs_q2_yuan"],
        "q3_emergency_reduction_vs_q2": p3["q3_emergency_reduction_vs_q2"],
        "q4_rho_star_kwh": p4["q4_rho_star_kwh"],
        "q4_2_total_cost_yuan": p4["q4_2_total_cost_yuan"],
        "q4_3_total_cost_yuan": p4["q4_3_total_cost_yuan"],
        "q4_saving_roll_yuan": p4["q4_saving_roll_yuan"],
    }
    out["validation_rollup"] = {
        "monotonic_all_pass": sens["validation"]["monotonic_all_pass"],
        "bound_probes_all_pass": sens["validation"]["bound_probes_all_pass"],
        "activity": sens["validation"]["activity"],
        "eps_degenerate_seg_off": sens["validation"]["eps_degenerate_seg_off"],
        "q2_uses_attachment3": p2["q2_uses_attachment3"],
        "n_fallback_total": int(p2["q2_n_fallback"] + p3["q3_n_fallback"]),
    }
    out["stage_index"] = {s: RESULT_OF[s] for s in STAGES}
    utils.jdump(utils.FIG_DIR / "all_results.json", out)
    print(f"[main] all_results.json 已写出：{len(out)} 字段，"
          f"入模特征 {len(feats['observed_model_features'])}/"
          f"{len(FEATURE_EVIDENCE)}（缺项 {feats['missing_model_features']}）")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="2026C 微网调控：全流程编排")
    ap.add_argument("--force", action="store_true", help="忽略检查点强制重算")
    ap.add_argument("--only", default=None,
                    help=f"只跑一个阶段：{'|'.join(STAGES)}|assemble")
    a = ap.parse_args()
    t0 = time.time()
    if a.only == "assemble":
        assemble()
    else:
        stages = STAGES if a.only is None else (a.only,)
        for s in stages:
            if s not in STAGES:
                raise SystemExit(f"未知阶段 {s!r}，可选 {STAGES} 或 assemble")
            run_stage(s, a.force)
        if a.only is None:
            assemble()
    print(f"[main] 完成，总耗时 {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
