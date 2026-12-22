# -*- coding: utf-8 -*-
"""结果 JSON 的字段级摘要器 —— 满足"绝不整份读结果 JSON"的自检铁律。

只打印每个字段的类型/长度/极值/前几项，KB 量级输出，不倾泻数组内容。

用法：
  python code/summarize.py figures/problem_1_results.json [--key q1_plan_cost_yuan] [--max 60]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _fmt_scalar(v) -> str:
    if isinstance(v, float):
        return f"{v:.6g}"
    return repr(v)[:80]


def _summarize(obj, name="", depth=0, out=None, max_rows=60):
    if out is None:
        out = []
    if len(out) >= max_rows:
        return out
    pad = "  " * depth
    if isinstance(obj, dict):
        out.append(f"{pad}{name or '/'}: dict[{len(obj)}] keys={list(obj)[:8]}"
                   + ("..." if len(obj) > 8 else ""))
        for k, v in obj.items():
            _summarize(v, k, depth + 1, out, max_rows)
    elif isinstance(obj, list):
        n = len(obj)
        nums = [x for x in obj if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if nums and len(nums) == n:
            out.append(f"{pad}{name}: list[{n}] num min={min(nums):.6g} "
                       f"max={max(nums):.6g} sum={sum(nums):.6g} head={[round(float(x), 4) for x in obj[:3]]}")
        elif n and isinstance(obj[0], list):
            inner = {len(x) for x in obj if isinstance(x, list)}
            out.append(f"{pad}{name}: list[{n}] of list, inner_len={sorted(inner)[:3]}")
        else:
            out.append(f"{pad}{name}: list[{n}] head={[_fmt_scalar(x) for x in obj[:3]]}")
    else:
        out.append(f"{pad}{name}: {_fmt_scalar(obj)}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--key", default=None, help="只看某个顶层字段")
    ap.add_argument("--max", type=int, default=60)
    a = ap.parse_args()
    p = Path(a.path)
    if not p.is_file():
        print(f"[summarize] 文件不存在：{p}")
        return 2
    data = json.loads(p.read_text(encoding="utf-8"))
    print(f"[summarize] {p.as_posix()}  {p.stat().st_size / 1024:.1f} KB")
    if a.key is not None:
        if a.key not in data:
            print(f"  无字段 {a.key}；顶层键 {list(data)[:20]}")
            return 1
        for ln in _summarize(data[a.key], a.key, 0, None, a.max):
            print("  " + ln)
        return 0
    for ln in _summarize(data, "", 0, None, a.max):
        print("  " + ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
