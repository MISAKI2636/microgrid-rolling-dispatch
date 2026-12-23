"""把四个附件的原始阵列落盘成 figures/derived_raw_arrays.npz，供画图脚本直接读。

为什么要这一层：fig_load_weekday / fig_load_calendar / fig_price_heatmap /
fig_forecast_decay / fig_pv_pred_vs_actual 需要的是**附件原始全年矩阵**（365×144、
365×4×24），这些不在任何结果 JSON 里。让 18 个画图脚本各自开 xlsx 会重复读盘
十几秒，且容易各写一套解析口径。这里统一复用 code/dataio.py 的既有读取器
（含全部形状/日期断言），落成一个 npz。

⛔ 不做任何抽样或截断：负载/光伏/电价全年 365 天 × 144 段全量落盘。
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# code/ 无 __init__.py 且与内置 code 模块同名，只能把它挂进 sys.path 直接导 dataio
sys.path.insert(0, os.path.join(ROOT, 'code'))

from dataio import load_all  # noqa: E402

D = load_all()
a2, a3, a4 = D['a2'], D['a3'], D['a4']
dates = D['dates']

out = {
    'dates_str': np.array([d.strftime('%Y-%m-%d') for d in dates]),
    'dow': np.array([d.dayofweek for d in dates], dtype=int),
    'theta': D['theta'].astype(int),
    'a1_price': D['a1']['price'],
    'a1_load_kw': D['a1']['load_kw'],
    'a1_pv_kw': D['a1']['pv_kw'],
    'a2_load_kw': a2['load_kw'],
    'a2_pv_kw': a2['pv_kw'],
    'a4_price': a4['price'],
    'a3_fc_kw': a3['fc_kw'],
    'a3_release_hours': np.array(a3['release_hours'], dtype=int),
}

for k, v in out.items():
    print(f'{k:18s} {str(v.shape):14s} {v.dtype}')

assert out['a2_load_kw'].shape == (365, 144)
assert out['a2_pv_kw'].shape == (365, 144)
assert out['a4_price'].shape == (365, 144)
assert out['a3_fc_kw'].shape == (365, 4, 24)
assert out['dow'][0] == 2, out['dow'][0]

# 与 data_check_results.json 的标定量交叉校验，防止解析口径漂移
with open(os.path.join(HERE, 'data_check_results.json'), encoding='utf-8') as f:
    dc = json.load(f)
c4 = dc['checkpoint_4_day_types']
low = out['theta'] == 1
dev_low = abs(float(out['a2_load_kw'][low].mean()) - c4['low_type_mean_load_kw'])
dev_high = abs(float(out['a2_load_kw'][~low].mean()) - c4['high_type_mean_load_kw'])
print(f'\n日类型均值偏差：低 {dev_low:.3e} kW，高 {dev_high:.3e} kW；'
      f'低负载日 {int(low.sum())} 天（登记 {c4["n_low_days"]}）')
assert dev_low < 1e-6 and dev_high < 1e-6
assert int(low.sum()) == c4['n_low_days']

# 附件1 = 附件2/附件4 全年均值剖面（PROBLEM_ANALYSIS §3.1 A? 的裁定，复核一次）
dev_a1_load = float(np.abs(out['a2_load_kw'].mean(0) - out['a1_load_kw']).max())
dev_a1_price = float(np.abs(out['a4_price'].mean(0) - out['a1_price']).max())
print(f'附件1 vs 全年均值：负载 {dev_a1_load:.3e} kW，电价 {dev_a1_price:.3e} 元/kWh')
assert dev_a1_load < 1e-3 and dev_a1_price < 1e-3

dst = os.path.join(HERE, 'derived_raw_arrays.npz')
np.savez_compressed(dst, **out)
print('written ->', dst, f'({os.path.getsize(dst) / 1e6:.2f} MB)')
