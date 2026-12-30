"""Verify the documented microgrid four-period LP example."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from lp import node_lp
from params import S_MIN

plan = node_lp(
    price=np.ones(4), g0=np.full(4, 6.0),
    load_hat=np.full(4, 10.0), pv_hat=np.array([4., 4., 1., 1.]),
    s_prev=S_MIN, b=2,
)
assert not plan["fallback"]
np.testing.assert_allclose(plan["g_tilde"], [9., 9.])
np.testing.assert_allclose(plan["e"], [0., 0.], atol=1e-8)
print("g_tilde:", plan["g_tilde"], "| emergency:", plan["e"])
print("OK")
