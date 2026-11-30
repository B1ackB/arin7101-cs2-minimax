"""
rq2b_permutation.py — RQ2b 输后换站位：经 E2 校准的置换版 Δ_MH

预注册的 bootstrap 版未通过校准（零假设下误报 0.215，见 results/deviations.md），已撤回。
本文件提供 rq2b_perm()，rq2_serial.py 直接调用它来写探索性族 Holm 表；单独运行时写 results/rq2/rq2b_permutation.json。
"""
import json
import sys
from pathlib import Path

import numpy as np

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P / "analysis"))
from data import load_main, SEED  # noqa: E402
import sim_harness as sh  # noqa: E402


def rq2b_perm(d, B_batches=20, batch=500, seed=SEED):
    """序列 × econ2 内置换 S（Y 固定），统计量 Δ_MH（层 = S_{t−1} × econ2_t）。"""
    m = sh.RQ2(d)
    x = m.S.astype(int)
    y = m.d.Y.values.astype(int)
    rng = np.random.default_rng(seed)
    obs = m.mh_rows(x[None].astype(bool), y)[0]
    tp = np.concatenate([m.mh_rows(m.perm_X(x, rng, batch, "strat"), y) for _ in range(B_batches)])
    B = len(tp)
    adj = obs - tp.mean()
    p = min(1.0, 2 * min((1 + (tp <= obs).sum()) / (B + 1), (1 + (tp >= obs).sum()) / (B + 1)))
    lo, hi = np.percentile(tp - tp.mean(), [2.5, 97.5])
    return {"test": "RQ2b lose-shift, Δ_MH (strata S_{t-1}×econ2_t), permutation within seq×econ2, Y fixed",
            "B": int(B), "delta_MH_obs_pp": round(100 * obs, 3), "delta_minus_perm_mean_pp": round(100 * adj, 3),
            "p_two_sided": round(p, 4), "null_centered_95pct_band_pp": [round(100 * lo, 3), round(100 * hi, 3)]}


if __name__ == "__main__":
    out = rq2b_perm(load_main())
    print(json.dumps(out, ensure_ascii=False))
    json.dump(out, open(P / "results/rq2/rq2b_permutation.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
