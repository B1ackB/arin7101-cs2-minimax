import sys, json
import numpy as np
"""RQ2b 输后换站位：经 E2 校准的置换版 Δ_MH（预注册 bootstrap 版未通过校准，见 results/deviations.md）。"""
from pathlib import Path
P=str(Path(__file__).resolve().parents[1])
sys.path.insert(0,P+"/analysis")
from data import load_main
import sim_harness as sh
d=load_main(); m=sh.RQ2(d)
x=m.S.astype(int); y=m.d.Y.values.astype(int)
rng=np.random.default_rng(7101)
obs = m.mh_rows(x[None].astype(bool), y)[0]
tp = np.concatenate([m.mh_rows(m.perm_X(x, rng, 500, "strat"), y) for _ in range(20)])
B=len(tp); adj = obs - tp.mean()
p = min(1.0, 2*min((1+(tp<=obs).sum())/(B+1), (1+(tp>=obs).sum())/(B+1)))
lo,hi = np.percentile(tp-tp.mean(),[2.5,97.5])
out={"test":"RQ2b lose-shift, Δ_MH (strata S_{t-1}×econ2_t), permutation within seq×econ2, Y fixed","B":int(B),
     "delta_MH_obs_pp":round(100*obs,3),"delta_minus_perm_mean_pp":round(100*adj,3),"p_two_sided":round(p,4),"null_centered_95pct_band_pp":[round(100*lo,3),round(100*hi,3)]}
print(json.dumps(out,ensure_ascii=False))
json.dump(out,open(P+"/results/rq2/rq2b_permutation.json","w"),ensure_ascii=False,indent=2)
