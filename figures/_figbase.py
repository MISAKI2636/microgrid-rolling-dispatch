"""数据图公共引导：路径注入 + 结果载入 + 口径函数。

所有数值一律来自 figures/*.json 与 figures/*.npz 真实产物，脚本内不硬编码论文数字。

口径提醒（与 RESULTS.md §0 一致）：
  储电量区间 [1200, 10800] kWh；效率 η=0.9 充放各一次；段长 1/6 h；
  留出集 = 2025-02-01..12-31 共 334 天（前 31 天为标定期）。
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from _utils.plot_utils import (  # noqa: E402
    COLORS,
    PALETTE,
    auto_legend,
    consolidate_shared_legends,
    declutter_axes,
    draw_vector_heatmap,
    dynamic_limits,
    save_fig,
    set_paper_placement,
    setup_style,
    smart_labels,
    uncertainty_band,
    _lighten,
)

setup_style()

SEG_H = 1.0 / 6.0
S_MIN, S_MAX = 1200.0, 10800.0
ETA = 0.9


def load(name):
    """按 figures/ → output/ 顺序找结果 JSON。"""
    for base in (HERE, os.path.join(ROOT, 'output')):
        p = os.path.join(base, name)
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                return json.load(f)
    raise FileNotFoundError(name)


def load_npz(name):
    for base in (HERE, os.path.join(ROOT, 'output')):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return np.load(p, allow_pickle=True)
    raise FileNotFoundError(name)


def panel(ax, tag):
    """子图角标 (a)(b)(c) — 贴左上，不是整图标题。"""
    ax.set_title(tag, fontsize=11, fontweight='bold', loc='left', pad=3)


_GLYPH_FIX = (('⇒', '→'), ('≫', r'$\gg$'), ('⛔', '【校核】'), ('✔', '√'), ('⚠', '【注】'))


def cn(s):
    """雅黑/黑体缺字兜底：来自 JSON 的中文标签一律过一遍。"""
    for bad, good in _GLYPH_FIX:
        s = s.replace(bad, good)
    return s


def log_floor(vals, eps=1e-6):
    """贴着真实最小值下方半个数量级取地板；<eps 视为 0。"""
    real = np.asarray(vals, float)
    real = real[real > eps]
    if real.size == 0:
        return eps
    return 10 ** (np.floor(np.log10(real.min())) - 0.5)


def hour_ticks(step=4):
    """144 段的小时刻度：位置(0-based 段号) + 标签。"""
    pos = [h * 6 for h in range(0, 25, step)]
    lab = [f'{h}:00' for h in range(0, 25, step)]
    return pos, lab
