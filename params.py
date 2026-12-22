"""Numerical parameters for the dispatch case. No original contest attachments required."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
T = 144
SEG_H = 0.16666666666666666
S_INIT = 6000.0
S_MIN = 1200.0
S_MAX = 10800.0
E_MAX = 833.3333333333334
ETA = 0.9
ETA_C = 0.9
ETA_D = 0.9
N_DAYS = 365
EMERGENCY_MULT = 5.0
ADJ_DOWN_MULT = 0.5
ADJ_UP_MULT = 1.5
TAU0_LIST = [0, 36, 72, 108]
SEG_PER_HOUR = 6
HOURS_PER_DAY = 24
RELEASE_HOURS = [0, 6, 12, 18]
CAL_IDX0 = (0, 31)
PV_PERSIST_DAYS = 3
ALPHA_NODE = [0.3, 0.55, 0.85, 0.0]
EPS_FLUX = 0.0001
TOL = {'balance_kwh': 1e-06, 'soc_kwh': 1e-06, 'power_kwh': 1e-06, 'nonneg_kwh': 1e-09, 'closure_kwh': 1e-06, 'eta_ratio': 0.0001, 'cost_additive_yuan': 1e-06, 'l1_identity_yuan': 1e-08, 'carry_kwh': 1e-09, 'simultaneous_kwh': 1e-06, 'emergency_merge_kwh': 1e-06, 'attach1_vs_attach2_kw': 0.001, 'eps_cost_rel': 1e-10, 'active_kwh': 1e-06}
GRID = {'rho_sweep_kwh': [0.0, 300.0, 600.0, 900.0, 1200.0, 1600.0, 2000.0, 2600.0, 3200.0, 4000.0], 'rho_sweep_kwh_attach4': [0.0, 300.0, 600.0, 900.0, 1200.0, 1500.0, 1800.0, 2400.0, 3200.0], 'lambda_sweep': [0.0, 0.4, 0.55, 0.69], 'rho_joint_sweep_kwh': [600.0, 900.0, 1200.0, 1500.0, 1800.0, 2400.0], 'alpha_grid_step': 0.05, 'node_subsets': [[], [2], [2, 3], [1, 2, 3]]}
