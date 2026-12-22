"""A synthetic daily dispatch with a fixed terminal state."""
import numpy as np
import lp
import forecast
import rollout
from params import S_INIT, S_MIN, S_MAX, T, E_MAX
price = np.repeat([.2,.5,.9],48)
load = np.full(T,260.)
pv = np.maximum(0, 320*np.sin((np.arange(T)-36)*np.pi/72))
plan = lp.dayahead_lp(price, load, pv, S_INIT, closure=True)
soc = plan["soc"]
assert abs(soc[-1]-S_INIT)<1e-5
assert soc.min()>=S_MIN-1e-5 and soc.max()<=S_MAX+1e-5
assert max(plan["c"].max(),plan["u"].max()) <= E_MAX+1e-5
assert (plan["g"] + pv + plan["u"] - plan["c"] - load).min() >= -1e-5
assert plan["plan_cost"] <= price @ np.maximum(load-pv,0) + 1e-4
actual = lp.realtime_rule(plan["g"],load+10,pv,S_INIT)
assert (actual["e"]>=-1e-6).all()
print("PASS | HiGHS |",T,"intervals | end",soc[-1],"| synthetic cost",round(plan["plan_cost"],2))

updated = lp.node_lp(price, plan["g"], load+10, pv, s_prev=float(soc[35]), b=36)
assert not updated["fallback"] and len(updated["g_tilde"]) == T-36
assert updated["g_tilde"].min() >= -1e-6
print("PASS | intraday schedule |", T-36, "intervals")
