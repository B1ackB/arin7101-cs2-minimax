"""
rq2_serial.py — RQ2 序列独立（H2 主检验 + RQ2b/RQ2c/RQ2e + E5 稳健性 + 置换检验校准）

实现 项目文档/01_分析计划_预注册.md §4 RQ2（冻结版）。
运行：python analysis/rq2_serial.py [--skip-sim]
输出：results/rq2/*.csv, *.png；校准仿真结果 results/rq2/calibration_sim.csv

要点
----
* 序列：data.load_main() 的 seq_id（S4 规则），只用 seq_len>=2。
* 主统计量：合并 runs Z = Σ(R_k−E R_k)/sqrt(ΣVar R_k)，E/Var 为给定 n0,n1 的精确条件矩。
* 主 p 值：分层置换（序列内、同 econ2 档位内打乱 S），10,000 次，双侧
  p = (#{|Z_perm| ≥ |Z_obs|}+1)/(B+1)。另报等尾双侧 p（2·min 尾概率，+1 校正）、不分层置换 p、正态近似 p。
* 效应量：观测切换率 − 分层置换零分布下期望切换率（解析：同档位内可交换时的精确期望），
  95% CI：地图层面 bootstrap（10,000 次，重抽 map_uid，每次重算 观测切换 − 解析期望切换）。
* 子样本（RQ2c、仅 5 人存活、仅常规时间）：在子样本上用同一 S4 规则重新切分序列（要求真实回合号连续）。
"""
import sys
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, _add_sequences, SEED, ROOT  # noqa: E402

OUT = ROOT / "results" / "rq2"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 13, "axes.titlesize": 14, "axes.labelsize": 13,
                     "xtick.labelsize": 12, "ytick.labelsize": 12, "legend.fontsize": 12})
B_PERM = 10_000
B_BOOT = 10_000


# ----------------------------------------------------------------------------- 核心工具
def prep(df, scol="S_10", strat="econ2"):
    """只保留 seq_len>=2，按 (seq_id, seq_pos) 排序，返回检验所需数组。"""
    d = df[df.seq_len >= 2].sort_values(["seq_id", "seq_pos"]).reset_index(drop=True)
    seq = d.seq_id.to_numpy()
    S = d[scol].to_numpy().astype(np.int8)
    st = d[strat].to_numpy() if strat is not None else np.zeros(len(d), int)
    g = pd.factorize(pd.Series(seq).astype(str) + "_" + pd.Series(st).astype(str))[0]
    gu = pd.factorize(seq)[0]  # 不分层：只按序列
    adj = seq[1:] == seq[:-1]
    return dict(d=d, seq=seq, S=S, g=g, gu=gu, adj=adj, maps=d.map_uid.to_numpy())


def runs_moments(seq, S):
    """每条序列的 n, n1；返回 Σ(E[R]-1) 与 ΣVar[R]（给定 n0,n1 的精确条件矩）。"""
    t = pd.DataFrame({"seq": seq, "S": S}).groupby("seq").S.agg(["size", "sum"])
    n = t["size"].to_numpy(float); n1 = t["sum"].to_numpy(float); n0 = n - n1
    ER_m1 = 2 * n0 * n1 / n
    VR = 2 * n0 * n1 * (2 * n0 * n1 - n) / (n ** 2 * (n - 1))
    return ER_m1.sum(), VR.sum(), len(t), int(((n0 > 0) & (n1 > 0)).sum())


def switches(S, adj):
    return int(((S[1:] != S[:-1]) & adj).sum())


def zstat(sw, Em1, V):
    return (sw - Em1) / np.sqrt(V)


def perm_switches(S, g, adj, B, rng, batch=250):
    """分组内置换：对每次置换返回总切换数。向量化：随机键 g+U 排序。"""
    N = len(S)
    base = np.argsort(g, kind="stable")
    gf = g.astype(np.float64)
    out = np.empty(B, np.int64)
    for s in range(0, B, batch):
        b = min(batch, B - s)
        idx = np.argsort(gf + rng.random((b, N)), axis=1)
        newS = np.empty((b, N), np.int8)
        newS[:, base] = S[idx]
        out[s:s + b] = ((newS[:, 1:] != newS[:, :-1]) & adj).sum(axis=1)
    return out


def expected_switch_pairs(S, g, adj):
    """组内可交换零假设下每个相邻对 (i,i+1) 的精确切换概率。"""
    t = pd.DataFrame({"g": g, "S": S}).groupby("g").S.agg(["size", "sum"])
    m = t["size"].reindex(g).to_numpy(float); k = t["sum"].reindex(g).to_numpy(float)
    p = k / m
    a, b = slice(0, -1), slice(1, None)
    same = g[a] == g[b]
    with np.errstate(divide="ignore", invalid="ignore"):
        e_same = np.where(m[a] > 1, 2 * k[a] * (m[a] - k[a]) / (m[a] * (m[a] - 1)), 0.0)
    e_diff = p[a] * (1 - p[b]) + p[b] * (1 - p[a])
    e = np.where(same, e_same, e_diff)
    return np.where(adj, e, 0.0)


def boot_weights(n_units, B, rng):
    """地图 bootstrap：返回 (B, n_units) 计数矩阵。"""
    idx = rng.integers(0, n_units, size=(B, n_units))
    W = np.zeros((B, n_units), np.int32)
    for i in range(B):
        W[i] = np.bincount(idx[i], minlength=n_units)
    return W


def pvals_from_null(z_obs, z_null):
    B = len(z_null)
    p_abs = (np.sum(np.abs(z_null) >= abs(z_obs)) + 1) / (B + 1)
    lo = (np.sum(z_null <= z_obs) + 1) / (B + 1); hi = (np.sum(z_null >= z_obs) + 1) / (B + 1)
    return p_abs, min(1.0, 2 * min(lo, hi))


def run_h2(df, scol="S_10", strat="econ2", B=B_PERM, seed=SEED, label="", boot=True, keep_null=False):
    rng = np.random.default_rng(seed)
    P = prep(df, scol, strat)
    S, g, gu, adj = P["S"], P["g"], P["gu"], P["adj"]
    Em1, V, K, K_inf = runs_moments(P["seq"], S)
    sw = switches(S, adj); T = int(adj.sum())
    z = zstat(sw, Em1, V)
    sw_s = perm_switches(S, g, adj, B, rng); z_s = zstat(sw_s, Em1, V)
    sw_u = perm_switches(S, gu, adj, B, rng); z_u = zstat(sw_u, Em1, V)
    p_s_abs, p_s_eq = pvals_from_null(z, z_s)
    p_u_abs, p_u_eq = pvals_from_null(z, z_u)
    e_pair = expected_switch_pairs(S, g, adj)
    e_pair_u = expected_switch_pairs(S, gu, adj)
    eff = (sw - e_pair.sum()) / T
    eff_u = (sw - e_pair_u.sum()) / T
    res = dict(label=label, S=scol, strat=strat, n_rounds=len(S), n_seq=K, n_seq_informative=K_inf,
               n_trans=T, n_maps=len(np.unique(P["maps"])),
               switches_obs=sw, switch_rate_obs=sw / T,
               Z=z, p_normal=2 * stats.norm.sf(abs(z)),
               p_perm_strat=p_s_abs, p_perm_strat_eqtail=p_s_eq,
               p_perm_unstrat=p_u_abs, p_perm_unstrat_eqtail=p_u_eq,
               Znull_strat_mean=z_s.mean(), Znull_strat_sd=z_s.std(ddof=1),
               Znull_unstrat_mean=z_u.mean(), Znull_unstrat_sd=z_u.std(ddof=1),
               Z_centered_strat=(z - z_s.mean()) / z_s.std(ddof=1),
               switch_rate_null_strat_analytic=e_pair.sum() / T,
               switch_rate_null_strat_perm=sw_s.mean() / T,
               effect_pp=100 * eff,
               switch_rate_null_unstrat_analytic=e_pair_u.sum() / T,
               effect_unstrat_pp=100 * eff_u)
    if boot:
        maps = P["maps"][:-1]
        mcode, muniq = pd.factorize(maps)
        obs_m = np.bincount(mcode, weights=((S[1:] != S[:-1]) & adj).astype(float), minlength=len(muniq))
        exp_m = np.bincount(mcode, weights=e_pair, minlength=len(muniq))
        n_m = np.bincount(mcode, weights=adj.astype(float), minlength=len(muniq))
        W = boot_weights(len(muniq), B_BOOT, np.random.default_rng(seed + 1))
        bt = 100 * (W @ (obs_m - exp_m)) / (W @ n_m)
        res["effect_pp_lo"], res["effect_pp_hi"] = np.percentile(bt, [2.5, 97.5])
        res["effect_pp_boot_se"] = bt.std(ddof=1)
    if keep_null:
        res["_z_s"], res["_z_u"] = z_s, z_u
    return res


def reform(sub):
    """子样本上按 S4 规则重新切分序列（要求真实回合号连续）。"""
    return _add_sequences(sub.drop(columns=["seq_id", "seq_pos", "seq_len", "S_lag1", "S_lag2", "Y_lag1"]))


def holm(p):
    p = np.asarray(p, float); m = len(p); o = np.argsort(p)
    adj = np.empty(m); run = 0
    for r, i in enumerate(o):
        run = max(run, (m - r) * p[i]); adj[i] = min(1, run)
    return adj


# ----------------------------------------------------------------------------- RQ2b lose-shift
def lose_shift(df, B=B_BOOT, seed=SEED):
    d = df[df.S_lag1.notna() & df.Y_lag1.notna()].copy()
    d["sw"] = (d.S_10 != d.S_lag1).astype(int)
    d["stratum"] = "S_lag1=" + d.S_lag1.astype(int).astype(str) + ", econ2=" + d.econ2.astype(str)
    strata = sorted(d.stratum.unique())
    d["k"] = d.stratum.map({s: i for i, s in enumerate(strata)})
    mcode, muniq = pd.factorize(d.map_uid)
    M, Kk = len(muniq), len(strata)
    # 每图每层 4 个计数：n_loss, sw_loss, n_win, sw_win
    C = np.zeros((M, Kk, 4))
    loss = (d.Y_lag1 == 0).to_numpy(); swv = d.sw.to_numpy(); k = d.k.to_numpy()
    np.add.at(C, (mcode, k, 0), loss.astype(float))
    np.add.at(C, (mcode, k, 1), (loss & (swv == 1)).astype(float))
    np.add.at(C, (mcode, k, 2), (~loss).astype(float))
    np.add.at(C, (mcode, k, 3), ((~loss) & (swv == 1)).astype(float))

    def mh(Ct):  # Ct: (..., K, 4)
        nl, sl, nw, sw_ = Ct[..., 0], Ct[..., 1], Ct[..., 2], Ct[..., 3]
        n = nl + nw
        with np.errstate(divide="ignore", invalid="ignore"):
            num = np.where(n > 0, (sl * nw - sw_ * nl) / n, 0).sum(-1)
            den = np.where(n > 0, nl * nw / n, 0).sum(-1)
            rl = sl / nl; rw = sw_ / nw
        return num / den, rl - rw, rl, rw

    tot = C.sum(0)
    dmh, dk, rl, rw = mh(tot)
    W = boot_weights(M, B, np.random.default_rng(seed + 2)).astype(float)
    Cb = np.einsum("bm,mkc->bkc", W, C)
    dmh_b, dk_b, rl_b, rw_b = mh(Cb)
    se = dmh_b.std(ddof=1)
    tab = pd.DataFrame({"stratum": strata, "n_after_loss": tot[:, 0].astype(int), "switch_after_loss": tot[:, 1].astype(int),
                        "rate_after_loss": rl, "n_after_win": tot[:, 2].astype(int), "switch_after_win": tot[:, 3].astype(int),
                        "rate_after_win": rw, "diff_pp": 100 * dk,
                        "diff_pp_lo": 100 * np.nanpercentile(dk_b, 2.5, axis=0),
                        "diff_pp_hi": 100 * np.nanpercentile(dk_b, 97.5, axis=0),
                        "rate_loss_lo": np.nanpercentile(rl_b, 2.5, axis=0), "rate_loss_hi": np.nanpercentile(rl_b, 97.5, axis=0),
                        "rate_win_lo": np.nanpercentile(rw_b, 2.5, axis=0), "rate_win_hi": np.nanpercentile(rw_b, 97.5, axis=0),
                        "mh_weight": (tot[:, 0] * tot[:, 2] / tot[:, :4:2].sum(1))})
    summ = dict(n=len(d), n_maps=M, delta_MH_pp=100 * dmh, lo=100 * np.percentile(dmh_b, 2.5),
                hi=100 * np.percentile(dmh_b, 97.5), boot_se_pp=100 * se, z=dmh / se,
                p_wald_boot=2 * stats.norm.sf(abs(dmh / se)), B=B,
                crude_diff_pp=100 * (d.loc[loss, "sw"].mean() - d.loc[~loss, "sw"].mean()))
    # 异质性（描述性）：econ2=1 下 S_lag1=1 与 S_lag1=0 两层差值之差
    i0, i1 = strata.index("S_lag1=0, econ2=1"), strata.index("S_lag1=1, econ2=1")
    h = dk[i1] - dk[i0]; hb = dk_b[:, i1] - dk_b[:, i0]
    summ.update(hetero_econ2eq1_pp=100 * h, hetero_lo=100 * np.percentile(hb, 2.5), hetero_hi=100 * np.percentile(hb, 97.5),
                hetero_p_wald_boot=2 * stats.norm.sf(abs(h / hb.std(ddof=1))))
    return tab, summ


# ----------------------------------------------------------------------------- RQ2e
def rq2e(df):
    d = df[df.Y_lag1.notna()].copy()
    ct = pd.crosstab(d.Y_lag1.astype(int), d.S_10)
    chi2, p, dof, exp = stats.chi2_contingency(ct, correction=False)
    V = np.sqrt(chi2 / (len(d) * (min(ct.shape) - 1)))
    out = dict(n=len(d), chi2=chi2, df=dof, p_chi2=p, cramers_V=V, min_expected=exp.min(),
               P_B_after_ctloss=ct.loc[0, 1] / ct.loc[0].sum(), P_B_after_ctwin=ct.loc[1, 1] / ct.loc[1].sum())
    X = sm.add_constant(d[["Y_lag1", "ct_eq_z", "t_eq_z", "score_diff"]].astype(float))
    m = sm.Logit(d.S_10.astype(float), X).fit(disp=0, cov_type="cluster",
                                              cov_kwds={"groups": pd.factorize(d.map_uid)[0]})
    out.update(logit_b_Ylag1=m.params["Y_lag1"], logit_se=m.bse["Y_lag1"], logit_p=m.pvalues["Y_lag1"],
               logit_OR=np.exp(m.params["Y_lag1"]),
               logit_OR_lo=np.exp(m.conf_int().loc["Y_lag1", 0]), logit_OR_hi=np.exp(m.conf_int().loc["Y_lag1", 1]))
    # 可选：对局（half）固定效应 LPM（组内变换），按地图聚类
    cols = ["S_10", "Y_lag1", "ct_eq_z", "t_eq_z", "score_diff"]
    dm = d[cols].astype(float) - d.groupby("half_id")[cols].transform("mean").astype(float)
    mf = sm.OLS(dm.S_10, dm[cols[1:]]).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d.map_uid)[0]})
    out.update(lpm_halfFE_b_Ylag1_pp=100 * mf.params["Y_lag1"], lpm_halfFE_se_pp=100 * mf.bse["Y_lag1"],
               lpm_halfFE_p=mf.pvalues["Y_lag1"])
    # 参照：同时控制 S_lag1（区分“胜负效应”与“站位惯性 × 胜负相关”）
    X2 = sm.add_constant(d[["Y_lag1", "S_lag1", "ct_eq_z", "t_eq_z", "score_diff"]].astype(float))
    m2 = sm.Logit(d.S_10.astype(float), X2).fit(disp=0, cov_type="cluster",
                                                cov_kwds={"groups": pd.factorize(d.map_uid)[0]})
    out.update(logit_ctrlSlag1_b_Ylag1=m2.params["Y_lag1"], logit_ctrlSlag1_p=m2.pvalues["Y_lag1"],
               logit_ctrlSlag1_b_Slag1=m2.params["S_lag1"])
    ct.to_csv(OUT / "rq2e_crosstab.csv")
    return out


# ----------------------------------------------------------------------------- 校准仿真
def calibration(df, n_sim=200, B=999, seed=SEED):
    """零模型（02 E2），真实序列长度/经济序列不变：
    scenario 'iid_seq'  ：S 在每条序列内 iid，概率 = 该序列真实 B 侧重比例；
    scenario 'iid_strat'：S 在“序列 × econ2”内 iid，概率 = 真实层内比例（经济周期情形，层间异质性比真实数据更强）。"""
    rng = np.random.default_rng(seed + 100)
    P = prep(df)
    g, gu, adj, seq = P["g"], P["gu"], P["adj"], P["seq"]
    rows = []
    for scen, grp in [("iid_seq", gu), ("iid_strat", g)]:
        pg = pd.Series(P["S"]).groupby(grp).mean().reindex(grp).to_numpy()
        rows += _calib_loop(scen, pg, g, gu, adj, seq, n_sim, B, rng)
    r = pd.DataFrame(rows)
    r.to_csv(OUT / "calibration_sim.csv", index=False)
    keys = ["p_strat", "p_strat_eqtail", "p_unstrat", "p_unstrat_eqtail", "p_normal"]
    summ = r.groupby("scenario")[keys].agg(lambda x: (x <= 0.05).mean())
    summ["mean_Z"] = r.groupby("scenario").Z.mean(); summ["n_sim"] = n_sim; summ["B"] = B
    summ.to_csv(OUT / "calibration_summary.csv")
    return summ


def _calib_loop(scen, pg, g, gu, adj, seq, n_sim, B, rng):
    rows = []
    for s in range(n_sim):
        S = (rng.random(len(g)) < pg).astype(np.int8)
        Em1, V, _, _ = runs_moments(seq, S)
        z = zstat(switches(S, adj), Em1, V)
        zs = zstat(perm_switches(S, g, adj, B, rng), Em1, V)
        zu = zstat(perm_switches(S, gu, adj, B, rng), Em1, V)
        a, b = pvals_from_null(z, zs); c, e = pvals_from_null(z, zu)
        rows.append(dict(scenario=scen, sim=s, Z=z, p_strat=a, p_strat_eqtail=b, p_unstrat=c, p_unstrat_eqtail=e,
                         p_normal=2 * stats.norm.sf(abs(z))))
    return rows


# ----------------------------------------------------------------------------- 主流程
def main(skip_sim=False):
    df = load_main()
    print("main:", df.shape, "seqs(len>=2):", df[df.seq_len >= 2].seq_id.nunique())

    # H2 主检验
    prim = run_h2(df, label="primary", keep_null=True)
    z_s, z_u = prim.pop("_z_s"), prim.pop("_z_u")
    pd.Series(prim).to_csv(OUT / "h2_primary.csv", header=["value"])
    np.save(OUT / "h2_null_strat.npy", z_s); np.save(OUT / "h2_null_unstrat.npy", z_u)
    print(pd.Series(prim))

    # RQ2c：仅双方全起；子样本重切序列
    bf = reform(df[df.both_full == 1].copy())
    rq2c = run_h2(bf, label="RQ2c_both_full", seed=SEED + 10)

    # E5 稳健性
    rob = [prim,
           run_h2(df, scol="S_15", label="S_15", seed=SEED + 11),
           run_h2(df, scol="S_maj", label="S_maj", seed=SEED + 12),
           run_h2(reform(df[df.alive_10 == 5].copy()), label="alive_10==5", seed=SEED + 13),
           run_h2(reform(df[df.ot == 0].copy()), label="ot==0 (regulation)", seed=SEED + 14),
           run_h2(df, strat="econ3", label="econ3 strata", seed=SEED + 15),
           run_h2(df[~df.restart].copy(), label="exclude restart maps", seed=SEED + 16),
           rq2c]
    rob = pd.DataFrame(rob)
    rob.to_csv(OUT / "h2_robustness.csv", index=False)

    # RQ2b
    tab, ls = lose_shift(df)
    tab.to_csv(OUT / "rq2b_loseshift_strata.csv", index=False)
    pd.Series(ls).to_csv(OUT / "rq2b_loseshift_summary.csv", header=["value"])
    print(tab); print(ls)

    # RQ2e
    e = rq2e(df)
    pd.Series(e).to_csv(OUT / "rq2e_tagnet_compare.csv", header=["value"])
    print(e)

    # 探索性族 Holm（RQ2b、RQ2c、RQ2e 卡方、RQ2e logistic）
    fam = pd.DataFrame({"test": ["RQ2b lose-shift Δ_MH (bootstrap Wald)", "RQ2c both_full stratified perm",
                                 "RQ2e chi2 Y_lag1×S_10", "RQ2e logit Y_lag1 (cluster map)"],
                        "p_raw": [ls["p_wald_boot"], rq2c["p_perm_strat"], e["p_chi2"], e["logit_p"]]})
    fam["p_holm"] = holm(fam.p_raw)
    fam.to_csv(OUT / "exploratory_holm.csv", index=False)
    print(fam)

    # ---------------- 图
    # (a) 分层置换零分布
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(z_s, bins=60, color="#4C72B0", alpha=.8, label=f"Stratified permutation null (B={B_PERM:,})")
    ax.axvline(prim["Z"], color="crimson", lw=2.5, label=f"Observed Z = {prim['Z']:.2f}")
    ax.set_xlabel("Pooled runs Z"); ax.set_ylabel("Count")
    ax.set_title(f"H2: stratified (seq × econ2) permutation, p = {prim['p_perm_strat']:.4f}")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT / "fig_a_strat_null.png", dpi=150); plt.close(fig)
    # (b) 分层 vs 不分层
    fig, ax = plt.subplots(figsize=(8, 5))
    lo = min(z_s.min(), z_u.min(), prim["Z"]) - .5; hi = max(z_s.max(), z_u.max(), prim["Z"]) + .5
    bins = np.linspace(lo, hi, 80)
    ax.hist(z_u, bins=bins, alpha=.6, color="gray", label=f"Unstratified null (p = {prim['p_perm_unstrat']:.4f})")
    ax.hist(z_s, bins=bins, alpha=.6, color="#4C72B0", label=f"Stratified null (p = {prim['p_perm_strat']:.4f})")
    ax.axvline(prim["Z"], color="crimson", lw=2.5, label=f"Observed Z = {prim['Z']:.2f}")
    ax.axvline(0, color="k", ls=":", lw=1)
    ax.set_xlabel("Pooled runs Z"); ax.set_ylabel("Count"); ax.set_title("Stratified vs unstratified permutation null")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT / "fig_b_strat_vs_unstrat.png", dpi=150); plt.close(fig)
    # (c) lose-shift
    fig, ax = plt.subplots(figsize=(9, 5.5))
    x = np.arange(len(tab)); w = .38
    for off, col, lab, c, l_, h_ in [(-w / 2, "rate_after_loss", "After CT loss", "#C44E52", "rate_loss_lo", "rate_loss_hi"),
                                     (w / 2, "rate_after_win", "After CT win", "#55A868", "rate_win_lo", "rate_win_hi")]:
        ax.bar(x + off, 100 * tab[col], w, color=c, label=lab,
               yerr=[100 * (tab[col] - tab[l_]), 100 * (tab[h_] - tab[col])], capsize=4)
    ax.set_xticks(x); ax.set_xticklabels([s.replace(", ", "\n") + f"\nn={a}/{b}" for s, a, b in
                                          zip(tab.stratum, tab.n_after_loss, tab.n_after_win)])
    ax.set_ylabel("P(switch) (%)")
    ax.set_title(f"RQ2b lose-shift: Δ_MH = {ls['delta_MH_pp']:.2f} pp [{ls['lo']:.2f}, {ls['hi']:.2f}]")
    ax.legend(); fig.tight_layout(); fig.savefig(OUT / "fig_c_loseshift.png", dpi=150); plt.close(fig)
    # (d) 稳健性森林图
    fig, ax = plt.subplots(figsize=(8, 5))
    y = np.arange(len(rob))[::-1]
    ax.errorbar(rob.effect_pp, y, xerr=[rob.effect_pp - rob.effect_pp_lo, rob.effect_pp_hi - rob.effect_pp],
                fmt="o", color="#4C72B0", capsize=4)
    ax.axvline(0, color="k", ls=":"); ax.set_yticks(y); ax.set_yticklabels(rob.label)
    ax.set_xlabel("Excess switch rate vs stratified null (pp, 95% map bootstrap)")
    ax.set_title("H2 robustness (E5)"); fig.tight_layout(); fig.savefig(OUT / "fig_d_robustness.png", dpi=150); plt.close(fig)

    if not skip_sim:
        print("calibration:", calibration(df))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--skip-sim", action="store_true")
    main(ap.parse_args().skip_sim)
