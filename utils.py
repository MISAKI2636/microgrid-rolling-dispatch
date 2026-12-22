# -*- coding: utf-8 -*-
"""公共工具：numpy 感知的 JSON 落盘 + 硬约束复算校验器。

校验器铁律（MODELING_REPORT.md §10.2）：一律从数组**重新计算**约束残差，
绝不读取求解器的 success/status 当作"约束满足"的证据。求解器只保证它自己那套
矩阵的可行性，不保证我拼的矩阵就是题面要求的那套约束。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from params import (T, S_MIN, S_MAX, S_INIT, E_MAX, ETA_C, ETA_D, TOL,
                    ROOT, EMERGENCY_MULT, ADJ_DOWN_MULT, ADJ_UP_MULT)

FIG_DIR = ROOT / "figures"
TMP_DIR = ROOT / "_tmp"


class NpEncoder(json.JSONEncoder):
    """把 numpy 标量/数组转成原生 JSON 类型，避免 'not JSON serializable'。"""

    def default(self, o):
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return super().default(o)


def jdump(path, obj) -> Path:
    """落盘 JSON（UTF-8、保留中文、numpy 感知），返回路径。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1, cls=NpEncoder),
                 encoding="utf-8")
    return p


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------- 硬约束复算校验器（§10.2 R1–R14）----------------

def check_soc(c, u, s0, soc=None, lb=S_MIN, ub=S_MAX, tag="") -> dict:
    """R1/R2：从 c、u 重算储电量递推，核对上下界与轨迹自洽。"""
    c, u = np.asarray(c, float), np.asarray(u, float)
    recon = s0 + np.cumsum(ETA_C * c - u / ETA_D)
    out = {"n": int(c.size),
           "soc_min": float(recon.min()), "soc_max": float(recon.max()),
           "viol_up": float(max(0.0, recon.max() - ub)),
           "viol_lo": float(max(0.0, lb - recon.min()))}
    if soc is not None:
        out["traj_dev"] = float(np.abs(recon - np.asarray(soc, float)).max())
        if out["traj_dev"] > TOL["soc_kwh"]:
            raise AssertionError(f"{tag} 储电量轨迹与递推不符：max dev {out['traj_dev']}")
    if out["viol_up"] > TOL["soc_kwh"] or out["viol_lo"] > TOL["soc_kwh"]:
        raise AssertionError(f"{tag} 储电量越界：up {out['viol_up']} lo {out['viol_lo']}")
    return out


def check_balance(g, pv_used, u, c, load, e=None, tag="") -> dict:
    """R3：供需平衡 g + P_used + u − c + e ≥ L，母线侧口径（不含 η）。"""
    g, u, c = np.asarray(g, float), np.asarray(u, float), np.asarray(c, float)
    pv_used, load = np.asarray(pv_used, float), np.asarray(load, float)
    supply = g + pv_used + u - c + (0.0 if e is None else np.asarray(e, float))
    short = np.maximum(load - supply, 0.0)
    out = {"max_shortfall": float(short.max()), "n_shortfall": int((short > TOL["balance_kwh"]).sum())}
    if out["max_shortfall"] > TOL["balance_kwh"]:
        raise AssertionError(f"{tag} 供需平衡违反 {out['max_shortfall']} kWh "
                             f"于 {out['n_shortfall']} 段")
    return out


def check_power(c, u, tag="") -> dict:
    """R4：单段充放电量不超过额定功率折算的 Ē，且非负。"""
    c, u = np.asarray(c, float), np.asarray(u, float)
    out = {"c_max": float(c.max()), "u_max": float(u.max()),
           "viol_cap": float(max(c.max(), u.max()) - E_MAX),
           "min_val": float(min(c.min(), u.min()))}
    if out["viol_cap"] > TOL["power_kwh"]:
        raise AssertionError(f"{tag} 充放电量超 Ē={E_MAX}：{out['viol_cap']}")
    if out["min_val"] < -TOL["nonneg_kwh"]:
        raise AssertionError(f"{tag} 充放电量为负：{out['min_val']}")
    return out


def check_nonneg(tag="", **arrays) -> dict:
    """R5：购电量/紧急购电量/弃光量非负。"""
    out = {}
    for k, v in arrays.items():
        m = float(np.asarray(v, float).min())
        out[f"{k}_min"] = m
        if m < -TOL["nonneg_kwh"]:
            raise AssertionError(f"{tag} {k} 为负：{m}")
    return out


def check_simultaneous(c, u, tag="") -> dict:
    """R6：同段同时充放必须为 0（ε 通量正则应已消除退化顶点）。"""
    c, u = np.asarray(c, float), np.asarray(u, float)
    both = np.minimum(c, u)
    n = int((both > TOL["simultaneous_kwh"]).sum())
    out = {"n_simultaneous": n, "max_common_kwh": float(both.max())}
    if n:
        raise AssertionError(f"{tag} 有 {n} 段同时充放，最大公共量 {both.max()} kWh")
    return out


def check_closure(soc_end, s0=S_INIT, tag="") -> dict:
    """R7：问题1 日闭合 S_T = S_0。"""
    dev = float(abs(soc_end - s0))
    if dev > TOL["closure_kwh"]:
        raise AssertionError(f"{tag} 日闭合违反：S_T−S_0 = {dev}")
    return {"closure_dev": dev}


def check_carry(soc_end_prev, s0_next, tag="") -> dict:
    """R8：跨日储电量连续传递 S_{d,0} = S_{d−1,T}。"""
    dev = float(abs(soc_end_prev - s0_next))
    if dev > TOL["carry_kwh"]:
        raise AssertionError(f"{tag} 跨日传递断裂：{dev}")
    return {"carry_dev": dev}


def check_l1_identity(price, g0, g_tilde, tag="") -> dict:
    """R9：不对称罚 ≡ 按实际量计费 + 半价对称 ℓ1 罚（§7.2）。"""
    price, g0, g_tilde = (np.asarray(x, float) for x in (price, g0, g_tilde))
    seg = float((price * np.minimum(g0, g_tilde)).sum()
                + ADJ_DOWN_MULT * (price * np.maximum(g0 - g_tilde, 0.0)).sum()
                + ADJ_UP_MULT * (price * np.maximum(g_tilde - g0, 0.0)).sum())
    ident = float((price * g_tilde).sum()
                  + ADJ_DOWN_MULT * (price * np.abs(g_tilde - g0)).sum())
    dev = abs(seg - ident)
    if dev > TOL["l1_identity_yuan"] * max(1.0, abs(seg)):
        raise AssertionError(f"{tag} ℓ1 恒等式偏差 {dev}")
    return {"phi_segmented": seg, "phi_identity": ident, "l1_dev": dev}


def check_adjust_down_bound(g0, g_tilde, tag="") -> dict:
    """R10：下调不得使调整量为负（v_t ≤ g⁰_t 保证 g̃ ≥ 0）。"""
    g_tilde = np.asarray(g_tilde, float)
    m = float(g_tilde.min())
    if m < -TOL["nonneg_kwh"]:
        raise AssertionError(f"{tag} 调整后购电量为负：{m}")
    return {"g_tilde_min": m}


def check_cost_additive(parts, total, tag="") -> dict:
    """R11：三段成本严格相加等于合计，不重不漏（§7.4）。"""
    s = float(sum(parts))
    dev = abs(s - float(total))
    if dev > TOL["cost_additive_yuan"] * max(1.0, abs(s)):
        raise AssertionError(f"{tag} 成本三分不闭合：分项和 {s} vs 合计 {total}")
    return {"parts_sum": s, "total": float(total), "additive_dev": dev}
