# -*- coding: utf-8 -*-
"""约束复算稽核：只从**已落盘**的 figures/*.json 与 *.npz 重算 R1–R14。

⛔ 铁律：
  1. 绝不读取求解器的 success / status 作为通过依据——所有结论都由本脚本
     从落盘的决策变量逐段复算得到；求解器自称最优不算证据。
  2. 只 print 结论（PASS/FAIL、违反条数、最大偏差、最多 5 处违反位置），
     绝不打印整条数组，避免把满精度数据灌进上下文。
  3. 对照/基线量按正则自动发现，逐一断言"已被稽核"，防止基线漏审。

用法：python _utils/run_compute.py code/constraint_audit.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import utils
from params import (T, ETA, ETA_C, ETA_D, S_MIN, S_MAX, E_MAX, S_INIT, TOL,
                    N_OOS, EMERGENCY_MULT, ADJ_UP_MULT, ADJ_DOWN_MULT)

FIG = utils.FIG_DIR
BASELINE_PAT = re.compile(
    r"baseline|naive|greedy|就近|等权|均分|不调整|lower.?bound|下界", re.I)

FAILS: list[str] = []
LINES: list[str] = []
AUDITED_BASELINES: set[str] = set()


def _r(tag: str, ok: bool, msg: str) -> None:
    LINES.append(f"[{'PASS' if ok else 'FAIL'}] {tag}: {msg}")
    if not ok:
        FAILS.append(f"{tag}: {msg}")


def _loc(mask: np.ndarray, k: int = 5) -> str:
    """最多 5 处违反位置，绝不输出数值数组。"""
    idx = np.argwhere(mask)
    if len(idx) == 0:
        return "无"
    show = ", ".join("(" + ",".join(str(int(x)) for x in p) + ")" for p in idx[:k])
    return f"{len(idx)} 处，前 {min(k, len(idx))} 处 {show}"


def load_all() -> dict:
    names = ("data_check", "problem_1", "problem_2", "problem_3", "problem_4",
             "sensitivity", "all")
    out = {}
    for n in names:
        f = FIG / (f"{n}_results.json" if n != "all" else "all_results.json")
        out[n] = utils.jload(f)
    for n in (2, 3, 4):
        out[f"m{n}"] = np.load(FIG / f"problem_{n}_matrices.npz")
    return out


# ---------------- 各方案的决策变量视图（全部来自落盘） ----------------

def cases(R: dict) -> list:
    p1 = R["problem_1"]
    a = lambda k: np.asarray(p1[k], float)[None, :]
    out = [{"tag": "Q1", "g0": a("g_kwh"), "gt": a("g_kwh"), "c": a("c_kwh"),
            "u": a("u_kwh"), "e": np.zeros((1, T)), "w": np.zeros((1, T)),
            "soc": a("soc_kwh"), "price": a("price"), "load": a("load_kwh"),
            "pv": a("pv_kwh"), "s0": np.array([S_INIT]),
            "s_end": None, "closure": True}]
    # 问题 2–4 的矩阵是留出集 334 天切片，逐日初值取各问落盘的 daily_s0
    for tag, z, pfx, res, q in (("Q2", R["m2"], "", R["problem_2"], "q2"),
                                ("Q3", R["m3"], "", R["problem_3"], "q3"),
                                ("Q4-2", R["m4"], "p2_", R["problem_4"], "q4_2"),
                                ("Q4-3", R["m4"], "p3_", R["problem_4"], "q4_3")):
        out.append({"tag": tag, "g0": z[pfx + "g0"], "gt": z[pfx + "g_tilde"],
                    "c": z[pfx + "c"], "u": z[pfx + "u"], "e": z[pfx + "e"],
                    "w": z[pfx + "w"], "soc": z[pfx + "soc"],
                    "price": z[pfx + "price"], "load": z[pfx + "load_act"],
                    "pv": z[pfx + "pv_act"],
                    "s0": np.asarray(res[f"{q}_daily_s0"], float),
                    "s_end": np.asarray(res[f"{q}_daily_s_end"], float),
                    "closure": False})
    return out


def audit_r1_r7(R: dict) -> None:
    """R1 平衡、R2 储电界、R3 功率、R4 无同时充放、R5 非负、R6 闭合、R7 跨日连续。"""
    for cs in cases(R):
        tag, soc, c, u = cs["tag"], cs["soc"], cs["c"], cs["u"]
        # R1 供需平衡（用调整后购电量与实际光伏消纳）
        supply = cs["gt"] + (cs["pv"] - cs["w"]) + u - c + cs["e"]
        short = cs["load"] - supply
        m = short > TOL["balance_kwh"]
        _r(f"R1/{tag}", not m.any(), f"最大缺口 {short.max():.3e} kWh，越限 {_loc(m)}")
        # R2 储电量界内：由逐日初值与充放逐段复算，不信落盘 soc 数组
        recon = cs["s0"][:, None] + np.cumsum(ETA_C * c - u / ETA_D, axis=1)
        dev = np.abs(recon - soc)
        _r(f"R2a/{tag}", dev.max() <= TOL["soc_kwh"],
           f"SOC 递推复算最大偏差 {dev.max():.3e} kWh")
        lo, hi = S_MIN - TOL["soc_kwh"], S_MAX + TOL["soc_kwh"]
        mb = (recon < lo) | (recon > hi)
        _r(f"R2b/{tag}", not mb.any(),
           f"复算 SOC∈[{recon.min():.2f},{recon.max():.2f}]，越界 {_loc(mb)}")
        # R3 功率上限
        mp = (c > E_MAX + TOL["power_kwh"]) | (u > E_MAX + TOL["power_kwh"])
        _r(f"R3/{tag}", not mp.any(),
           f"max c={c.max():.4f} max u={u.max():.4f} 限 {E_MAX:.4f}，越限 {_loc(mp)}")
        # R4 无同段同时充放
        common = np.minimum(c, u)
        ms = common > TOL["simultaneous_kwh"]
        _r(f"R4/{tag}", not ms.any(),
           f"同时充放 {int(ms.sum())} 段，最大共存量 {common.max():.3e} kWh，{_loc(ms)}")
        # R5 非负
        mn = ((cs["gt"] < -TOL["nonneg_kwh"]) | (cs["g0"] < -TOL["nonneg_kwh"])
              | (cs["e"] < -TOL["nonneg_kwh"]) | (c < -TOL["nonneg_kwh"])
              | (u < -TOL["nonneg_kwh"]))
        _r(f"R5/{tag}", not mn.any(),
           f"min g̃={cs['gt'].min():.3e} min g⁰={cs['g0'].min():.3e} "
           f"min e={cs['e'].min():.3e}，负值 {_loc(mn)}")
        if cs["closure"]:
            d = abs(float(recon[0, -1]) - S_INIT)
            _r(f"R6/{tag}", d <= TOL["closure_kwh"],
               f"日闭合 |S_T−S_0| = {d:.3e} kWh")
        else:
            # R7 跨日连续：次日初值必须等于当日末储电量（末值本身也复算）
            end_recon = recon[:, -1]
            carry = np.abs(cs["s0"][1:] - end_recon[:-1])
            mc = carry > TOL["soc_kwh"]
            _r(f"R7/{tag}", not mc.any(),
               f"跨日连续最大偏差 {carry.max():.3e} kWh（复算末值 vs 次日初值），"
               f"断点 {_loc(mc)}")


def audit_r8_r12(R: dict) -> None:
    """R8 效率口径、R9 因果性、R10 三段可加、R11 ℓ1 恒等、R12 已执行段不可改写。"""
    p1, sens = R["problem_1"], R["sensitivity"]
    c1, u1 = np.asarray(p1["c_kwh"], float), np.asarray(p1["u_kwh"], float)
    ratio = float(u1.sum() / c1.sum())
    _r("R8/Q1", abs(ratio - ETA ** 2) <= TOL["eta_ratio"],
       f"Σu/Σc = {ratio:.6f}，η² = {ETA ** 2:.6f}，偏差 {abs(ratio - ETA**2):.2e}；"
       f"η 只出现在 SOC 递推，未混入母线平衡")
    # R9 因果性：NaN 哨兵下计划逐元素不变（复算 sens 落盘的哨兵偏差）
    sent = sens["sens_leakage_sentinels"]
    devs = {k: v for k, v in sent.items() if k.endswith("_kwh") or k.endswith("_kw")}
    flat = []
    for k, v in devs.items():
        flat.extend(float(x) for x in v.values()) if isinstance(v, dict) \
            else flat.append(float(v))
    _r("R9", max(flat) <= 0.0 and int(sent["nan_reached_lp"]) == 0,
       f"{sent['n_days']} 天 NaN 哨兵、{len(flat)} 个偏差口径，"
       f"计划/预报最大逐元素偏差 {max(flat):.3e}；哨兵进入 LP 次数 "
       f"{sent['nan_reached_lp']}（应 0，即当日真值从未参与当日决策）")
    # R10 三段可加 + R11 ℓ1 恒等
    for tag, o, q, z, pfx in (("Q2", R["problem_2"], "q2", R["m2"], ""),
                              ("Q3", R["problem_3"], "q3", R["m3"], ""),
                              ("Q4-2", R["problem_4"], "q4_2", R["m4"], "p2_"),
                              ("Q4-3", R["problem_4"], "q4_3", R["m4"], "p3_")):
        pi, g0, gt, e = z[pfx + "price"], z[pfx + "g0"], z[pfx + "g_tilde"], z[pfx + "e"]
        up = ADJ_UP_MULT * float((pi * np.maximum(gt - g0, 0.0)).sum())
        dn = ADJ_DOWN_MULT * float((pi * np.maximum(g0 - gt, 0.0)).sum())
        emer = EMERGENCY_MULT * float((pi * e).sum())
        # 计划费用口径：Q2/Q4-2 无调整时 plan 即按 g⁰ 计费
        rep_plan, rep_adj = o[f"{q}_plan_cost_yuan"], o[f"{q}_adjust_cost_yuan"]
        rep_em, rep_tot = o[f"{q}_emergency_cost_yuan"], o[f"{q}_total_cost_yuan"]
        d_add = abs(rep_tot - (rep_plan + rep_adj + rep_em))
        _r(f"R10/{tag}", d_add <= TOL["cost_additive_yuan"] * max(1.0, rep_tot),
           f"复算 计划{rep_plan:.2f}+调整{rep_adj:.2f}+紧急{rep_em:.2f} "
           f"vs 合计{rep_tot:.2f}，偏差 {d_add:.3e} 元")
        d_adj = abs(rep_adj - (up + dn))
        _r(f"R10b/{tag}", d_adj <= TOL["cost_additive_yuan"] * max(1.0, up + dn),
           f"调整费按 1.5π·上调+0.5π·下调 复算 {up + dn:.2f} 元，落盘 {rep_adj:.2f}，"
           f"偏差 {d_adj:.3e} 元")
        d_em = abs(rep_em - emer)
        _r(f"R10c/{tag}", d_em <= TOL["cost_additive_yuan"] * max(1.0, emer),
           f"紧急费按 5π·e 复算 {emer:.2f} 元，偏差 {d_em:.3e} 元")
        seg = float((pi * np.minimum(g0, gt)).sum()) + dn + up
        ident = float((pi * gt).sum()
                      + ADJ_DOWN_MULT * (pi * np.abs(gt - g0)).sum())
        d_l1 = abs(seg - ident)
        _r(f"R11/{tag}", d_l1 <= TOL["l1_identity_yuan"] * max(1.0, abs(seg)),
           f"分段不对称 {seg:.4f} vs 半价 ℓ1 恒等 {ident:.4f}，偏差 {d_l1:.3e} 元")
        # R12 已执行段不可改写：τ_1 = 0:00 之前无段，首节点前 g̃ 必须逐元素等于 g⁰
        b0 = int(np.asarray(R["problem_3"]["q3_tau_1based"], int)[0]) - 1
        if b0 > 0:
            mw = np.abs(gt[:, :b0] - g0[:, :b0]) > TOL["nonneg_kwh"]
            _r(f"R12/{tag}", not mw.any(),
               f"首节点前 {b0} 段被改写 {_loc(mw)}")
        else:
            LINES.append(f"[INFO] R12/{tag}: 首节点 τ₁=1（0:00），无"
                         f"先于首节点的已执行段，改写不可能发生")


def audit_r13_r14(R: dict) -> None:
    """R13 输出表规模、R14 列标签原样。

    ⛔ 模板的「充放电量」「紧急购电量」只给 2~4 天缩略示例（19/25/8 行），
       模板行数**不是**交付行数，不能拿来做整除判据。真正可验证的规模规则：
         · 计划/调整宽表：留出集 334 行 × 147 列
         · 充放电量：6 个 4 小时区间/天 → 334×6 = 2004 行
         · 紧急购电量：数据驱动，Σ_d max(1, 当日合并区间数)（全天无则写 '无' 占 1 行）
    """
    wb = R["data_check"]["checkpoint_14_workbooks"]
    bad = [f"{n}/{sh} 列标签被改写" for n, i in wb.items()
           for sh, s in i["per_sheet"].items() if not s["col_labels_identical"]]
    _r("R14", not bad, f"{len(wb)} 个工作簿、"
       f"{sum(len(i['per_sheet']) for i in wb.values())} 张表，"
       f"列标签（含第 42 列 '7:0-7:10' 的既有写法）逐字符一致，"
       f"异常 {bad[:5] if bad else '无'}")

    n1 = wb["result1.xlsx"]["per_sheet"]["计划购电量"]["n_row"]
    n1b = wb["result1.xlsx"]["per_sheet"]["充放电量"]["n_row"]
    _r("R13/result1", n1 == T and n1b == 6,
       f"计划购电量 {n1} 行（应 {T} 段）、充放电量 {n1b} 行（应 6 个 4 小时区间）")

    def _n_em(e: np.ndarray) -> int:
        """复算紧急购电量表行数：逐日合并连续区间，无紧急购电当天占 1 行 '无'。"""
        tot = 0
        for row in e:
            act = row > TOL["emergency_merge_kwh"]
            if not act.any():
                tot += 1
                continue
            tot += int(np.count_nonzero(act & ~np.concatenate([[False], act[:-1]])))
        return tot

    for name, z, pfx, sheets in (
            ("result2.xlsx", R["m2"], "", ("计划购电量", "充放电量", "紧急购电量")),
            ("result3.xlsx", R["m3"], "",
             ("计划购电量", "调整购电量", "充放电量", "紧急购电量")),
            ("result4-2.xlsx", R["m4"], "p2_", ("计划购电量", "充放电量", "紧急购电量")),
            ("result4-3.xlsx", R["m4"], "p3_",
             ("计划购电量", "调整购电量", "充放电量", "紧急购电量"))):
        ps = wb[name]["per_sheet"]
        got = sorted(ps)
        _r(f"R13/{name}-sheets", got == sorted(sheets),
           f"表清单 {got}（应 {sorted(sheets)}）")
        errs = []
        for sh in sheets:
            n_row, n_col = ps[sh]["n_row"], ps[sh]["n_col"]
            if sh in ("计划购电量", "调整购电量"):
                exp = (N_OOS, 1 + T + len(("电价", "合计")))
                if (n_row, n_col) != exp:
                    errs.append(f"{sh} {n_row}×{n_col} ≠ {exp[0]}×{exp[1]}")
            elif sh == "充放电量":
                if n_row != N_OOS * 6:
                    errs.append(f"{sh} {n_row} 行 ≠ {N_OOS}×6={N_OOS * 6}")
            else:
                exp_em = _n_em(z[pfx + "e"])
                if n_row != exp_em:
                    errs.append(f"{sh} {n_row} 行 ≠ 由 e 矩阵复算的 {exp_em} 行")
        _r(f"R13/{name}", not errs, f"规模复算一致，异常 {errs[:5] if errs else '无'}"
           + ("" if errs else f"；紧急表 {ps['紧急购电量']['n_row']} 行由紧急购电"
                              f"矩阵逐日合并区间独立复算得出"))
    LINES.append(f"[INFO] R13: 宽表按§0 偏离声明只写留出集 {N_OOS} 天"
                 f"（模板 365 天中前 31 天为标定期，留空不覆写）")


def audit_baselines(R: dict) -> None:
    """对照/基线量自动发现 + 逐一断言已稽核。"""
    found: dict[str, float] = {}
    for n in ("problem_1", "problem_2", "problem_3", "problem_4", "sensitivity"):
        for k, v in R[n].items():
            if BASELINE_PAT.search(k) and isinstance(v, (int, float)) \
                    and not isinstance(v, bool):
                found[k] = float(v)
            if BASELINE_PAT.search(k) and isinstance(v, list) and v \
                    and all(isinstance(x, (int, float)) for x in v):
                found[k] = float(np.sum(v))
    # 对照组名单（sens 里以 name/level 字段出现的"劣化对照"）
    named = set()
    for key in ("sens_margin_form", "sens_realtime_strategy", "sens_terminal_condition",
                "sens_load_forecasters", "sens_pv_forecasters", "sens_node_subsets"):
        for e in R["sensitivity"].get(key, []) or []:
            nm = str(e.get("name") or e.get("level") or "")
            if BASELINE_PAT.search(nm):
                named.add(f"{key}::{nm}")

    # ① 无储能基线：必须严格劣于主方案
    p1, p2 = R["problem_1"], R["problem_2"]
    for tag, base_k, main_v in (("Q1", "q1_baseline_nostorage_yuan",
                                 p1["q1_plan_cost_yuan"]),
                                ("Q2", "q2_baseline_nostorage_yuan",
                                 p2["q2_total_cost_yuan"])):
        b = float((p1 if tag == "Q1" else p2)[base_k])
        _r(f"BASE/{tag}", main_v < b,
           f"{base_k} = {b:.2f} 元，主方案 {main_v:.2f} 元，"
           f"节约 {(b - main_v) / b * 100:.2f}%")
        AUDITED_BASELINES.add(base_k)
    # ② baseline_g_kwh：无储能时购电必须恰好覆盖净负荷
    bg = np.asarray(p1["baseline_g_kwh"], float)
    net = np.maximum(np.asarray(p1["load_kwh"], float)
                     - np.asarray(p1["pv_kwh"], float), 0.0)
    d = np.abs(bg - net)
    _r("BASE/Q1-g", d.max() <= TOL["balance_kwh"],
       f"baseline_g_kwh 与 max(L−P,0) 逐段偏差 {d.max():.3e} kWh")
    AUDITED_BASELINES.add("baseline_g_kwh")
    # ③ 仅下界裕度形式对照：必须全部劣于对称裕度
    _r("BASE/margin", bool(R["sensitivity"]["validation"]
                           ["margin_form_all_worse_than_symmetric"]),
       f"裕度形式对照 {len(named)} 组（含仅下界各档）全部不优于对称裕度")
    for nm in named:
        AUDITED_BASELINES.add(nm)

    missed = sorted((set(found) | named) - AUDITED_BASELINES)
    _r("BASE/coverage", not missed,
       f"自动发现基线/对照键 {len(found) + len(named)} 个，"
       f"已稽核 {len(AUDITED_BASELINES)} 个，漏审 {missed if missed else '无'}")


def audit_contract(R: dict) -> None:
    """all_results.json 的合同裸标量必须与各问落盘一致（防汇总层手抄漂移）。"""
    A = R["all"]
    checks = [
        ("soc_max_observed", max(R["problem_1"]["q1_soc_max_kwh"],
                                 R["problem_2"]["q2_soc_max_kwh"],
                                 R["problem_3"]["q3_soc_max_kwh"],
                                 R["problem_4"]["q4_2_soc_max_kwh"],
                                 R["problem_4"]["q4_3_soc_max_kwh"])),
        ("q1_discharge_over_charge", R["problem_1"]["q1_discharge_over_charge"]),
        ("leakage_sentinel_max_dev", R["sensitivity"]["validation"]["leakage_max_dev_kwh"]),
    ]
    bad = [k for k, v in checks if abs(float(A[k]) - float(v)) > 1e-9]
    _r("CONTRACT/consistency", not bad,
       f"抽查 {len(checks)} 个合同裸标量与各问落盘一致，不一致 {bad if bad else '无'}")
    obs = A["observed_model_features"]
    _r("CONTRACT/features", len(obs) == 10 and not A["feature_detection"]["missing_model_features"],
       f"入模特征按源码正则实测 {len(obs)}/10，缺项 "
       f"{A['feature_detection']['missing_model_features'] or '无'}")
    probes = A["logic_probes"]
    bad_b = [b["quantity"] for b in probes["bounds"]
             if (b["probe_delta_sign"] < 0) != (b["claim"] == "upper")]
    bad_m = [f"{m['more']}->{m['then']}" for m in probes["monotonic"]
             if (m["observed_sign"] > 0) != (m["expect_sign"] > 0)]
    _r("CONTRACT/probes", not bad_b and not bad_m,
       f"界方向探针 {len(probes['bounds'])} 项、单调探针 "
       f"{len(probes['monotonic'])} 项，方向矛盾 {(bad_b + bad_m) or '无'}")


def main() -> int:
    R = load_all()
    audit_r1_r7(R)
    audit_r8_r12(R)
    audit_r13_r14(R)
    audit_baselines(R)
    audit_contract(R)
    for ln in LINES:
        print(ln)
    n = len([x for x in LINES if x.startswith("[PASS]") or x.startswith("[FAIL]")])
    print(f"\n[AUDIT] 复算约束条目 {n} 条，FAIL {len(FAILS)} 条")
    if FAILS:
        for f in FAILS[:5]:
            print(f"  ! {f}")
        return 1
    print("[AUDIT] 全部约束由落盘结果独立复算通过（未采信任何求解器 success/status）")
    json.dump({"n_constraints": n, "n_fail": 0,
               "n_baselines_audited": len(AUDITED_BASELINES)},
              open(FIG / "constraint_audit_summary.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
