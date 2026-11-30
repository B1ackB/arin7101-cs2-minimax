"""
rq1_equal_payoff.py — RQ0（站位描述）与 RQ1（等收益检验）

实现 项目文档/01_分析计划_预注册.md §4 RQ0、RQ1 及 02 E4/E5 中与 RQ1 相关的稳健性行。
数据一律经 data.load_main() 获得。

运行：
    python3 analysis/rq1_equal_payoff.py
输出：results/rq1/*.csv, *.png, sanity_checks.txt
"""
import sys
import time
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats, optimize, special

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, SEED  # noqa: E402

from plotstyle import plt, C, W169, save, pretty_team  # noqa: E402  （统一英文 16:9 样式）

OUT = HERE.parent / "results" / "rq1"
OUT.mkdir(parents=True, exist_ok=True)

# 图中使用的英文标签（CSV 里的 spec 保持中文，网页按中文 spec 取数）
EN = {"主模型（双向聚类）": "Primary: half FE, 2-way cluster", "推断：仅地图聚类": "Inference: map cluster only",
      "推断：WCR wild bootstrap（ct_slug, Webb, 9999）": "Inference: wild bootstrap by team",
      "RQ1c：S_15": "Label at 15 s", "RQ1c：S_maj": "Label: majority of 10/15/20 s",
      "RQ1d：2024 年": "Year 2024 only", "RQ1d：2025 年": "Year 2025 only", "RQ1d：2026 年": "Year 2026 only",
      "RQ1b：条件 logistic（按 half_id 分层）": "Conditional logit",
      "E5：仅 5 人存活（alive_10==5）": "All 5 CTs alive", "E5：仅双方全起（both_full==1）": "Both teams full buy",
      "E5：仅常规时间（ot==0）": "Regulation only", "E5：剔除 restart 地图": "Drop maps with restarts",
      "E5：econ3 哑变量替代连续装备": "Economy as 3 bins", "E5：不加对局 FE（展示混杂）": "No half FE (confounded)",
      "E5：队伍身份 = slug×年份（聚类）": "Team = name × year", "E5：留一队伍（β 范围）": "Leave-one-team-out (min–max range)"}


COVS = ["ct_eq_z", "t_eq_z", "score_diff", "ot"]
SESOI = (0.05, 0.10)
N_BOOT = 9999
LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------------------
# 1. 估计工具
# ---------------------------------------------------------------------------
def demean(df, cols, fe):
    """按 fe 做组内变换。"""
    g = df.groupby(fe)[cols].transform("mean")
    return df[cols].to_numpy(float) - g.to_numpy(float)


def _meat(X, u, groups):
    """Σ_g (X_g'u_g)(X_g'u_g)'，返回 meat 与聚类数。"""
    codes, uniq = pd.factorize(pd.Series(groups), sort=False)
    G = len(uniq)
    s = np.zeros((G, X.shape[1]))
    np.add.at(s, codes, X * u[:, None])
    return s.T @ s, G


def cluster_vcov(X, u, groups, XtX_inv, n, k):
    """单向聚类方差，Stata/statsmodels 小样本校正 G/(G-1)·(N-1)/(N-K)。"""
    M, G = _meat(X, u, groups)
    c = G / (G - 1) * (n - 1) / (n - k)
    return c * XtX_inv @ M @ XtX_inv, G


def twoway_vcov(X, u, g1, g2, XtX_inv):
    """Cameron–Gelbach–Miller 双向聚类：V1 + V2 − V12；非正定时特征值截断。"""
    n, k = X.shape
    g1 = np.asarray(g1).astype(str)
    g2 = np.asarray(g2).astype(str)
    g12 = np.char.add(np.char.add(g1, "##"), g2)
    V1, G1 = cluster_vcov(X, u, g1, XtX_inv, n, k)
    V2, G2 = cluster_vcov(X, u, g2, XtX_inv, n, k)
    V12, G12 = cluster_vcov(X, u, g12, XtX_inv, n, k)
    V = V1 + V2 - V12
    w, Q = np.linalg.eigh((V + V.T) / 2)
    clipped = bool((w < 0).any())
    if clipped:
        V = Q @ np.diag(np.clip(w, 0, None)) @ Q.T
    return V, dict(G1=G1, G2=G2, G12=G12, min_eig=float(w.min()), clipped=clipped)


def fit_lpm(df, s_col="S_10", covs=COVS, fe="half_id", cluster="twoway"):
    """LPM：Y ~ S + covs + α_fe（组内变换）。fe=None 时为不加固定效应的混合 OLS（含截距）。
    返回 dict(beta, se, df_t, n, ...) — β 以概率单位。"""
    d = df.copy()
    xcols = [s_col] + list(covs)
    if fe is not None:
        # 去掉单元素组（组内变换后全为 0，不提供信息；与 reghdfe 一致）
        sz = d.groupby(fe)[s_col].transform("size")
        d = d[sz > 1]
        X = demean(d, xcols, fe)
        y = demean(d, ["Y"], fe)[:, 0]
    else:
        X = np.column_stack([d[xcols].to_numpy(float), np.ones(len(d))])
        y = d["Y"].to_numpy(float)
    # 去掉组内无变异的列（例如子样本中 ot 全为 0）
    keep = np.where(np.abs(X).sum(0) > 1e-10)[0]
    names = [(xcols + (["const"] if fe is None else []))[i] for i in keep]
    X = X[:, keep]
    n, k = X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    u = y - X @ b
    info = {}
    if cluster == "twoway":
        V, info = twoway_vcov(X, u, d.map_uid.values, d.ct_slug.values, XtX_inv)
        G = min(info["G1"], info["G2"])
    elif cluster in ("map_uid", "ct_slug"):
        V, G = cluster_vcov(X, u, d[cluster].values, XtX_inv, n, k)
    elif cluster == "iid":
        sig2 = u @ u / (n - k - (d[fe].nunique() if fe else 0))
        V, G = sig2 * XtX_inv, None
    se = np.sqrt(np.diag(V))
    j = names.index(s_col)
    df_t = (G - 1) if G else (n - k)
    return dict(beta=b[j], se=se[j], df_t=df_t, n=n, k=k, names=names, b=b, V=V,
                X=X, y=y, u=u, d=d, j=j, n_half=d[fe].nunique() if fe else np.nan,
                n_map=d.map_uid.nunique(), n_team=d.ct_slug.nunique(), **info)


def summarize(r, label, extra=None):
    b, se, dft = r["beta"], r["se"], r["df_t"]
    t = b / se
    q95, q90 = stats.t.ppf(0.975, dft), stats.t.ppf(0.95, dft)
    row = dict(spec=label, beta_pp=100 * b, se_pp=100 * se,
               ci95_lo=100 * (b - q95 * se), ci95_hi=100 * (b + q95 * se),
               ci90_lo=100 * (b - q90 * se), ci90_hi=100 * (b + q90 * se),
               t=t, df_t=dft, p=2 * stats.t.sf(abs(t), dft),
               n=r["n"], n_half=r["n_half"], n_map=r["n_map"], n_team=r["n_team"])
    for m in SESOI:
        p_lo = stats.t.sf((b + m) / se, dft)      # H0: β ≤ −m
        p_hi = stats.t.cdf((b - m) / se, dft)     # H0: β ≥ +m
        row[f"tost{int(m*100)}_p"] = max(p_lo, p_hi)
        row[f"tost{int(m*100)}_equiv"] = bool(max(p_lo, p_hi) < 0.05)
    if extra:
        row.update(extra)
    return row


# ---------------------------------------------------------------------------
# 2. Wild cluster restricted bootstrap（Webb 6 点权重，按 ct_slug 聚类）
# ---------------------------------------------------------------------------
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])


def wild_bootstrap(r, cluster_col="ct_slug", B=N_BOOT, seed=SEED, ci=True):
    """WCR：在 H0: β1=0 下估计受限模型，按 cluster_col 乘 Webb 权重生成 y*，
    重新估计无约束模型，以单向（cluster_col）聚类 t 统计量为枢轴。
    ci=True 时用 test inversion 求 95% 区间（在 β1=b0 下受限）。"""
    X, y, j, d = r["X"], r["y"], r["j"], r["d"]
    n, k = X.shape
    codes, uniq = pd.factorize(d[cluster_col].values)
    G = len(uniq)
    XtX_inv = np.linalg.inv(X.T @ X)
    c = G / (G - 1) * (n - 1) / (n - k)
    rng = np.random.default_rng(seed)
    W = WEBB[rng.integers(0, 6, size=(B, G))]          # B × G
    XgXg = np.zeros((G, k, k))
    np.add.at(XgXg, codes, X[:, :, None] * X[:, None, :])
    others = [i for i in range(k) if i != j]
    Xr = X[:, others]
    x0 = X[:, j]
    h = XtX_inv[j]
    H = XgXg @ h                                                          # G × k

    # Factor yr(b0) = y - b0 * x0 outside brentq: ur(b0) = u0 - b0 * x0_perp
    if ci:
        G_ols = np.linalg.lstsq(Xr, np.column_stack([y, x0]), rcond=None)[0]
        u0 = y - Xr @ G_ols[:, 0]
        x0_perp = x0 - Xr @ G_ols[:, 1]
    else:
        g0 = np.linalg.lstsq(Xr, y, rcond=None)[0]
        u0 = y - Xr @ g0

    S0 = np.zeros((G, k))
    np.add.at(S0, codes, X * u0[:, None])
    D0 = W @ (S0 @ XtX_inv)                                               # B × k
    P0 = W * (S0 @ h)[None, :] - D0 @ H.T                                 # B × G
    d0 = D0[:, j]
    q0 = c * np.sum(P0 * P0, axis=1)

    if ci:
        S1 = np.zeros((G, k))
        np.add.at(S1, codes, X * x0_perp[:, None])
        D1 = W @ (S1 @ XtX_inv)                                           # B × k
        P1 = W * (S1 @ h)[None, :] - D1 @ H.T                             # B × G
        d1 = D1[:, j]
        q1 = c * np.sum(P0 * P1, axis=1)
        q2 = c * np.sum(P1 * P1, axis=1)

    def t_stats(b0):
        if b0 == 0.0:
            return d0 / np.sqrt(q0)
        var = np.maximum(q0 - (2.0 * b0) * q1 + (b0 * b0) * q2, 0.0)
        return (d0 - b0 * d1) / np.sqrt(var)

    b_hat = r["b"][j]
    V1, _ = cluster_vcov(X, r["u"], d[cluster_col].values, XtX_inv, n, k)
    se1 = np.sqrt(V1[j, j])

    def pval(b0):
        t_obs = (b_hat - b0) / se1
        tb = t_stats(b0)
        return (np.sum(np.abs(tb) >= abs(t_obs)) + 1) / (B + 1)

    p0 = pval(0.0)
    out = dict(p=p0, t_obs=b_hat / se1, se_team=se1, G=G, B=B)
    if ci:
        f = lambda b0: pval(b0) - 0.05
        lo_guess, hi_guess = b_hat - 4 * se1, b_hat + 4 * se1
        try:
            lo = optimize.brentq(f, lo_guess, b_hat, xtol=1e-5)
            hi = optimize.brentq(f, b_hat, hi_guess, xtol=1e-5)
        except ValueError:
            lo = hi = np.nan
        out.update(ci_lo=lo, ci_hi=hi)
    return out


# ---------------------------------------------------------------------------
# 3. RQ0：队伍 B 侧重比例 + 随机截距 logistic
# ---------------------------------------------------------------------------
def wilson(k, n, z=1.959964):
    p = k / n
    den = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return c - h, c + h


def ri_logit_ml(y, groups, n_quad=30):
    """S ~ 1 + (1|group) 的最大似然（自适应前先用普通 Gauss–Hermite，30 点；按组的二项充分统计量）。"""
    gdf = pd.DataFrame({"y": y, "g": groups}).groupby("g").y.agg(["sum", "size"])
    k, n = gdf["sum"].to_numpy(float), gdf["size"].to_numpy(float)
    xq, wq = np.polynomial.hermite.hermgauss(n_quad)

    def nll(th):
        mu, ls = th
        sd = np.exp(ls)
        eta = mu + np.sqrt(2) * sd * xq[None, :]                 # 1 × Q
        ll = k[:, None] * eta - n[:, None] * np.logaddexp(0, eta)  # G × Q
        lg = special.logsumexp(ll + np.log(wq)[None, :], axis=1) - 0.5 * np.log(np.pi)
        return -lg.sum()

    res = optimize.minimize(nll, x0=[0.0, np.log(0.5)], method="Nelder-Mead",
                            options=dict(xatol=1e-8, fatol=1e-10, maxiter=4000))
    # 数值 Hessian -> SE（log σ 尺度）
    h = 1e-4
    H = np.zeros((2, 2))
    for a in range(2):
        for b in range(2):
            e_a, e_b = np.eye(2)[a] * h, np.eye(2)[b] * h
            H[a, b] = (nll(res.x + e_a + e_b) - nll(res.x + e_a - e_b)
                       - nll(res.x - e_a + e_b) + nll(res.x - e_a - e_b)) / (4 * h * h)
    cov = np.linalg.inv(H)
    # LRT vs σ=0（边界，χ²_0:1 混合 → p/2）
    ll0 = -(k * np.log(k.sum() / n.sum()) + (n - k) * np.log(1 - k.sum() / n.sum())).sum()
    lrt = 2 * (ll0 - res.fun)
    return dict(mu=res.x[0], sigma=np.exp(res.x[1]), log_sigma_se=np.sqrt(cov[1, 1]),
                mu_se=np.sqrt(cov[0, 0]), lrt=lrt, lrt_p=0.5 * stats.chi2.sf(lrt, 1),
                converged=bool(res.success))


def run_rq0(df):
    log("\n=== RQ0 ===")
    t = df.groupby("ct_slug").agg(n_ct_rounds=("S_10", "size"), n_B=("S_10", "sum"),
                                  n_maps=("map_uid", "nunique")).reset_index()
    t["share_B"] = t.n_B / t.n_ct_rounds
    t["wilson_lo"], t["wilson_hi"] = wilson(t.n_B, t.n_ct_rounds)
    t["ge50"] = t.n_ct_rounds >= 50
    t = t.sort_values("share_B", ascending=False)
    t.to_csv(OUT / "rq0_team_shares.csv", index=False)
    t50 = t[t.ge50].sort_values("share_B")
    log(f"teams with >=50 CT rounds: {len(t50)}; share_B range {t50.share_B.min():.3f}–{t50.share_B.max():.3f}; "
        f"pooled {df.S_10.mean():.3f}")

    # forest plot（双栏，16:9）
    t50d = t50.sort_values("share_B", ascending=False).reset_index(drop=True)
    half_n = int(np.ceil(len(t50d) / 2))
    fig, axs = plt.subplots(1, 2, figsize=W169, sharex=True)
    for a, part in zip(axs, (t50d.iloc[:half_n], t50d.iloc[half_n:])):
        yy = np.arange(len(part))[::-1]
        a.axvline(df.S_10.mean(), color=C["ink"], ls="--", lw=1.2)
        a.errorbar(part.share_B, yy, xerr=[part.share_B - part.wilson_lo, part.wilson_hi - part.share_B],
                   fmt="o", color=C["B"], ecolor="#9DB7D5", capsize=2, ms=5)
        a.set_yticks(yy, [f"{pretty_team(s)}  ({n})" for s, n in zip(part.ct_slug, part.n_ct_rounds)], fontsize=11.5)
        a.set_ylim(-0.8, half_n + 0.55)
        a.set_xlim(0, 0.85)
        a.set_xlabel("Share of B-heavy rounds (Wilson 95% CI)")
    axs[0].text(df.S_10.mean() + 0.015, half_n - 0.1, f"all teams {df.S_10.mean():.0%}",
                fontsize=12, color=C["ink"], va="center",
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.9, pad=1.0))
    fig.suptitle(f"RQ0: Team styles differ — B-heavy share by CT team ({len(t50d)} teams with ≥ 50 CT rounds)",
                 fontsize=17, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, OUT / "fig_rq0_forest.png")

    # 随机截距 logistic
    ml = ri_logit_ml(df.S_10.values, df.ct_slug.values)
    icc = ml["sigma"] ** 2 / (ml["sigma"] ** 2 + np.pi ** 2 / 3)
    lo_s = np.exp(np.log(ml["sigma"]) - 1.96 * ml["log_sigma_se"])
    hi_s = np.exp(np.log(ml["sigma"]) + 1.96 * ml["log_sigma_se"])
    log(f"RI logit (ML, Gauss–Hermite 30): mu={ml['mu']:.3f}, sigma={ml['sigma']:.3f} "
        f"[{lo_s:.3f},{hi_s:.3f}], var={ml['sigma']**2:.3f}, ICC(latent)={icc:.3f}, "
        f"LRT={ml['lrt']:.1f}, p={ml['lrt_p']:.2e}")
    # 交叉验证：statsmodels BinomialBayesMixedGLM (VB)
    vb = {}
    try:
        from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM
        m = BinomialBayesMixedGLM.from_formula("S_10 ~ 1", {"team": "0 + C(ct_slug)"}, df)
        f = m.fit_vb()
        vb = dict(vb_mu=float(f.fe_mean[0]), vb_sigma=float(np.exp(f.vcp_mean[0])),
                  vb_log_sigma_sd=float(f.vcp_sd[0]))
        log(f"BinomialBayesMixedGLM (VB): mu={vb['vb_mu']:.3f}, sigma={vb['vb_sigma']:.3f}")
    except Exception as e:  # pragma: no cover
        log("VB failed:", e)
    res = dict(method="ML (Gauss–Hermite 30 点, 自写) ; 交叉验证 statsmodels BinomialBayesMixedGLM.fit_vb",
               mu=ml["mu"], mu_se=ml["mu_se"], sigma=ml["sigma"], sigma_ci_lo=lo_s, sigma_ci_hi=hi_s,
               var_between=ml["sigma"] ** 2, icc_latent=icc, lrt=ml["lrt"], lrt_p=ml["lrt_p"],
               n_teams=df.ct_slug.nunique(), n=len(df), **vb)
    pd.DataFrame([res]).to_csv(OUT / "rq0_random_intercept.csv", index=False)
    return t, res


# ---------------------------------------------------------------------------
# 4. 模拟数据上核对双向聚类代码
# ---------------------------------------------------------------------------
def sanity_checks():
    import statsmodels.api as sm
    log("\n=== Sanity checks (simulated) ===")
    rng = np.random.default_rng(SEED)
    n, G1, G2 = 3000, 150, 25
    g1 = rng.integers(0, G1, n); g2 = rng.integers(0, G2, n)
    x = rng.normal(size=(n, 2)) + rng.normal(size=G1)[g1, None] + rng.normal(size=G2)[g2, None]
    e = rng.normal(size=n) + rng.normal(size=G1)[g1] + rng.normal(size=G2)[g2]
    y = x @ np.array([0.5, -0.2]) + e
    X = np.column_stack([np.ones(n), x])
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y; u = y - X @ b
    V1, _ = cluster_vcov(X, u, g1, XtX_inv, n, 3)
    sm1 = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": g1})
    d1 = np.max(np.abs(np.sqrt(np.diag(V1)) - sm1.bse))
    V2w, info = twoway_vcov(X, u, g1, g2, XtX_inv)
    sm2 = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": np.column_stack([g1, g2])})
    d2 = np.max(np.abs(np.sqrt(np.diag(V2w)) - sm2.bse))
    log(f"one-way: own SE {np.sqrt(np.diag(V1)).round(5)} vs statsmodels {sm1.bse.round(5)}; max|diff|={d1:.2e}")
    log(f"two-way: own SE {np.sqrt(np.diag(V2w)).round(5)} vs statsmodels {sm2.bse.round(5)}; max|diff|={d2:.2e}"
        f"  (statsmodels also applies per-dimension G/(G-1) corrections)")
    # 组内变换 vs 虚拟变量 OLS
    h = rng.integers(0, 200, n)
    dd = pd.DataFrame({"Y": y + rng.normal(size=200)[h], "S_10": x[:, 0], "c": x[:, 1], "half_id": h,
                       "map_uid": g1, "ct_slug": g2})
    r = fit_lpm(dd, covs=["c"], cluster="map_uid")
    Xd = np.column_stack([x, pd.get_dummies(h).to_numpy(float)])
    bd = np.linalg.lstsq(Xd, dd.Y.values, rcond=None)[0]
    log(f"within vs dummy-LSDV beta: {r['beta']:.6f} vs {bd[0]:.6f}")
    # 野 bootstrap 在零假设下的粗略水平（500 次 × 199 抽样）。
    # 结构与真实数据一致：对局单元嵌套在队伍聚类内；含队伍层面的斜率异质性（较难情形）。
    gt = rng.integers(0, G2, n)
    hn = gt * 8 + rng.integers(0, 8, n)
    xn = rng.normal(size=(n, 2)) + rng.normal(size=G2)[gt, None] + rng.normal(size=8 * G2)[hn, None]
    rej = rej_a = 0
    R = 500
    for rep in range(R):
        yy = rng.normal(size=n) + rng.normal(size=G2)[gt] * 0.5 + rng.normal(size=G2)[gt] * xn[:, 0] * 0.3
        dd2 = pd.DataFrame({"Y": yy, "S_10": xn[:, 0], "c": xn[:, 1], "half_id": hn, "map_uid": hn,
                            "ct_slug": gt})
        rr = fit_lpm(dd2, covs=["c"], cluster="ct_slug")
        wb = wild_bootstrap(rr, B=199, seed=rep, ci=False)
        rej += wb["p"] < 0.05
        rej_a += 2 * stats.t.sf(abs(rr["beta"] / rr["se"]), rr["df_t"]) < 0.05
    log(f"null rejection (G_team=25, halves nested, {R} reps): WCR(B=199) {rej / R:.3f}; "
        f"analytic team-cluster t {rej_a / R:.3f}  (MC SE ≈ 0.010)")
    return dict(oneway_maxdiff=d1, twoway_maxdiff=d2, wcr_null_rej=rej / R, analytic_null_rej=rej_a / R)


# ---------------------------------------------------------------------------
# 5. 主流程
# ---------------------------------------------------------------------------
def holm(p):
    p = np.asarray(p, float)
    o = np.argsort(p); m = len(p)
    adj = np.empty(m); run = 0
    for i, idx in enumerate(o):
        run = max(run, (m - i) * p[idx]); adj[idx] = min(1, run)
    return adj


def main():
    t0 = time.time()
    df = load_main()
    log(f"main sample: n={len(df)}, maps={df.map_uid.nunique()}, teams={df.ct_slug.nunique()}, "
        f"halves={df.half_id.nunique()}; S_10=1 share={df.S_10.mean():.4f}; CT win={df.Y.mean():.4f}")
    sc = sanity_checks()
    run_rq0(df)

    # ---------------- RQ1 主模型 ----------------
    log("\n=== RQ1 primary ===")
    r = fit_lpm(df)
    prim = summarize(r, "主模型：LPM + 对局FE，双向聚类(map×team)")
    log(f"two-way info: G_map={r['G1']}, G_team={r['G2']}, G_int={r['G12']}, "
        f"min eig={r['min_eig']:.3e}, clipped={r['clipped']}")
    # 全部系数
    se_all = np.sqrt(np.diag(r["V"]))
    coef = pd.DataFrame({"term": r["names"], "coef": r["b"], "se_twoway": se_all,
                         "t": r["b"] / se_all,
                         "p": 2 * stats.t.sf(np.abs(r["b"] / se_all), r["df_t"])})
    coef.to_csv(OUT / "rq1_primary_all_coefs.csv", index=False)
    log(coef.to_string(index=False))
    # 其它 SE
    r_map = fit_lpm(df, cluster="map_uid")
    r_team = fit_lpm(df, cluster="ct_slug")
    r_iid = fit_lpm(df, cluster="iid")
    deff = (r["se"] / r_iid["se"]) ** 2
    q = stats.t.ppf(0.975, r["df_t"]) + stats.norm.ppf(0.8)
    mde = q * r["se"]
    prim.update(se_map_pp=100 * r_map["se"], se_team_pp=100 * r_team["se"], se_iid_pp=100 * r_iid["se"],
                design_effect=deff, mde80_pp=100 * mde, min_eig=r["min_eig"], psd_clipped=r["clipped"],
                df_note="t 分布, df = min(G_map, G_team) − 1")
    log("WCR bootstrap (team clusters, Webb, 9999)...")
    wb = wild_bootstrap(r)
    prim.update(wcr_p=wb["p"], wcr_ci_lo_pp=100 * wb["ci_lo"], wcr_ci_hi_pp=100 * wb["ci_hi"])
    log(json.dumps({k: (round(v, 5) if isinstance(v, float) else v) for k, v in prim.items()}, ensure_ascii=False, indent=1))
    pd.DataFrame([prim]).to_csv(OUT / "rq1_primary.csv", index=False)

    # ---------------- 稳健性与探索性 ----------------
    log("\n=== Robustness / exploratory ===")
    rows = []

    def add(label, rr, group, extra=None):
        row = summarize(rr, label, extra); row["group"] = group
        rows.append(row)
        log(f"{label:45s} β={row['beta_pp']:6.2f}pp [{row['ci95_lo']:6.2f},{row['ci95_hi']:6.2f}] "
            f"p={row['p']:.3f} n={row['n']}")
        return row

    add("主模型（双向聚类）", r, "primary")
    add("推断：仅地图聚类", r_map, "inference")
    rows.append(dict(spec="推断：WCR wild bootstrap（ct_slug, Webb, 9999）", group="inference",
                     beta_pp=prim["beta_pp"], ci95_lo=prim["wcr_ci_lo_pp"], ci95_hi=prim["wcr_ci_hi_pp"],
                     p=wb["p"], n=r["n"], n_team=wb["G"]))
    # RQ1c
    add("RQ1c：S_15", fit_lpm(df, s_col="S_15"), "exploratory")
    add("RQ1c：S_maj", fit_lpm(df, s_col="S_maj"), "exploratory")
    # RQ1d
    for yv in (2024, 2025, 2026):
        add(f"RQ1d：{yv} 年", fit_lpm(df[df.year == yv]), "exploratory")
    # RQ1b 条件 logistic
    from statsmodels.discrete.conditional_models import ConditionalLogit
    dcl = df[df.groupby("half_id").Y.transform("nunique") > 1]
    cl = ConditionalLogit(dcl.Y.values, dcl[["S_10"] + COVS].values.astype(float),
                          groups=dcl.half_id.values).fit(disp=0)
    b_cl, se_cl = cl.params[0], cl.bse[0]
    p_cl = 2 * stats.norm.sf(abs(b_cl / se_cl))
    or_row = dict(spec="RQ1b：条件 logistic（按 half_id 分层）", group="exploratory",
                  OR=np.exp(b_cl), OR_lo=np.exp(b_cl - 1.96 * se_cl), OR_hi=np.exp(b_cl + 1.96 * se_cl),
                  logit_beta=b_cl, logit_se=se_cl, p=p_cl, n=len(dcl), n_half=dcl.half_id.nunique(),
                  sign_agree=bool(np.sign(b_cl) == np.sign(r["beta"])))
    # 用平均边际效应近似换算成 pp：β·p̄(1−p̄)
    pbar = df.Y.mean()
    or_row.update(beta_pp=100 * b_cl * pbar * (1 - pbar),
                  ci95_lo=100 * (b_cl - 1.96 * se_cl) * pbar * (1 - pbar),
                  ci95_hi=100 * (b_cl + 1.96 * se_cl) * pbar * (1 - pbar),
                  note="pp 为 β·p̄(1−p̄) 近似换算；SE 为模型 SE（未聚类）")
    rows.append(or_row)
    log(f"RQ1b CL: OR={or_row['OR']:.3f} [{or_row['OR_lo']:.3f},{or_row['OR_hi']:.3f}] p={p_cl:.3f} "
        f"sign agree={or_row['sign_agree']}")
    # E5 样本/模型稳健性
    add("E5：仅 5 人存活（alive_10==5）", fit_lpm(df[df.alive_10 == 5]), "robustness")
    add("E5：仅双方全起（both_full==1）", fit_lpm(df[df.both_full == 1]), "robustness")
    add("E5：仅常规时间（ot==0）", fit_lpm(df[df.ot == 0], covs=["ct_eq_z", "t_eq_z", "score_diff"]), "robustness")
    add("E5：剔除 restart 地图", fit_lpm(df[~df.restart]), "robustness")
    de = df.copy()
    t_econ3 = np.select([de.t_eq < 2000, de.t_eq < 4000], [0, 1], 2)
    de["ct_e1"] = (de.econ3 == 1).astype(int); de["ct_e2"] = (de.econ3 == 2).astype(int)
    de["t_e1"] = (t_econ3 == 1).astype(int); de["t_e2"] = (t_econ3 == 2).astype(int)
    add("E5：econ3 哑变量替代连续装备", fit_lpm(de, covs=["ct_e1", "ct_e2", "t_e1", "t_e2", "score_diff", "ot"]),
        "robustness")
    add("E5：不加对局 FE（展示混杂）", fit_lpm(df, fe=None), "robustness")
    # 队伍身份 slug×年份：half 已嵌套在 slug×年份内，FE 不变，仅聚类定义变
    dsy = df.copy(); dsy["ct_slug"] = dsy.ct_slug + "_" + dsy.year.astype(int).astype(str)
    add("E5：队伍身份 = slug×年份（聚类）", fit_lpm(dsy), "robustness")
    # LOO (half_id is nested in ct_slug, so within-half demeaning is invariant when dropping one team)
    log("leave-one-team-out ...")
    assert (df.groupby("half_id").ct_slug.nunique() == 1).all(), "half_id must be nested inside ct_slug"
    sz_all = df.groupby("half_id")["S_10"].transform("size")
    d_full = df[sz_all > 1]
    xcols_full = ["S_10"] + COVS
    X_full = demean(d_full, xcols_full, "half_id")
    y_full = demean(d_full, ["Y"], "half_id")[:, 0]
    g_map, u_map = pd.factorize(d_full.map_uid.values, sort=False)
    g_team, u_team = pd.factorize(d_full.ct_slug.values, sort=False)
    g12_raw = np.char.add(np.char.add(d_full.map_uid.values.astype(str), "##"), d_full.ct_slug.values.astype(str))
    g_12, u_12 = pd.factorize(g12_raw, sort=False)
    G1_all, G2_all, G12_all = len(u_map), len(u_team), len(u_12)
    team_to_id = {s: i for i, s in enumerate(u_team)}

    def _fast_vcov(Xm, u, g_sub, G_tot, XtX_inv, n, k):
        s_mat = np.zeros((G_tot, k))
        np.add.at(s_mat, g_sub, Xm * u[:, None])
        G = int(np.count_nonzero(np.bincount(g_sub, minlength=G_tot)))
        c = G / (G - 1) * (n - 1) / (n - k)
        return c * XtX_inv @ (s_mat.T @ s_mat) @ XtX_inv, G

    loo = []
    for s in sorted(df.ct_slug.unique()):
        if s in team_to_id:
            mask = g_team != team_to_id[s]
            Xm, ym = X_full[mask], y_full[mask]
            keep = np.where(np.abs(Xm).sum(0) > 1e-10)[0]
            Xm = Xm[:, keep]
            n, k = Xm.shape
            XtX_inv = np.linalg.inv(Xm.T @ Xm)
            b = XtX_inv @ (Xm.T @ ym)
            u = ym - Xm @ b
            V1, G1 = _fast_vcov(Xm, u, g_map[mask], G1_all, XtX_inv, n, k)
            V2, G2 = _fast_vcov(Xm, u, g_team[mask], G2_all, XtX_inv, n, k)
            V12, _ = _fast_vcov(Xm, u, g_12[mask], G12_all, XtX_inv, n, k)
            V = V1 + V2 - V12
            w, Q = np.linalg.eigh((V + V.T) / 2)
            if (w < 0).any():
                V = Q @ np.diag(np.clip(w, 0, None)) @ Q.T
            beta = b[0]
            se = np.sqrt(np.diag(V))[0]
            dft = min(G1, G2) - 1
            p_loo = 2 * stats.t.sf(abs(beta / se), dft)
        else:
            rr = fit_lpm(df[df.ct_slug != s])
            beta, se, p_loo, n = rr["beta"], rr["se"], 2 * stats.t.sf(abs(rr["beta"] / rr["se"]), rr["df_t"]), rr["n"]
        loo.append(dict(dropped=s, beta_pp=100 * beta, se_pp=100 * se, p=p_loo, n=n))
    loo = pd.DataFrame(loo)
    loo.to_csv(OUT / "rq1_loo_team.csv", index=False)
    imin, imax = loo.beta_pp.idxmin(), loo.beta_pp.idxmax()
    rows.append(dict(spec="E5：留一队伍（β 范围）", group="robustness",
                     beta_pp=prim["beta_pp"], ci95_lo=loo.beta_pp.min(), ci95_hi=loo.beta_pp.max(),
                     p=loo.p.max(), n=int(loo.n.min()),
                     note=f"区间列为 LOO β 的 min/max（min 剔除 {loo.dropped[imin]}，max 剔除 {loo.dropped[imax]}）；"
                          f"p 列为 LOO 中最大 p；LOO p<0.05 的次数={int((loo.p < 0.05).sum())}/{len(loo)}"))
    log(f"LOO β range: {loo.beta_pp.min():.2f} – {loo.beta_pp.max():.2f} pp; max p={loo.p.max():.3f}")

    rob = pd.DataFrame(rows)
    # 探索性族 Holm：RQ1b + RQ1c(2) + RQ1d(3)
    ex = rob.group == "exploratory"
    rob["p_holm_exploratory"] = np.nan
    rob.loc[ex, "p_holm_exploratory"] = holm(rob.loc[ex, "p"].values)
    rob["same_sign_as_primary"] = np.sign(rob.beta_pp) == np.sign(prim["beta_pp"])
    rob.loc[rob.spec.str.startswith("E5：留一"), "same_sign_as_primary"] = bool(
        (np.sign(loo.beta_pp) == np.sign(prim["beta_pp"])).all())
    rob.to_csv(OUT / "rq1_robustness.csv", index=False)

    # ---------------- 图 ----------------
    def _fmt_p(p):
        if p < 1e-10:
            return r"$p < 10^{-10}$"
        if p < 1e-3:
            exp = int(np.floor(np.log10(p)))
            mant = p / (10 ** exp)
            return rf"$p = {mant:.1f} \times 10^{{{exp}}}$"
        return f"p = {p:.2f}"

    # 图 1：β1 + 90/95% CI + 等价带
    fig, ax = plt.subplots(figsize=(13.33, 4.4))
    ax.axvspan(-10, 10, color="#F6ECD2", label="±10 pp")
    ax.axvspan(-5, 5, color=C["band"], label="equivalence band ±5 pp (SESOI)")
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    yb = 0.05
    ax.plot([prim["ci95_lo"], prim["ci95_hi"]], [yb, yb], color=C["B"], lw=2.5, label="95% CI (2-way cluster)")
    ax.plot([prim["ci90_lo"], prim["ci90_hi"]], [yb, yb], color=C["A"], lw=8, alpha=0.85,
            solid_capstyle="butt", label="90% CI (used by TOST)")
    ax.plot(prim["beta_pp"], yb, "o", color="white", mec=C["ink"], ms=11, zorder=5)
    ax.text(prim["beta_pp"], yb + 0.23,
            f"gap = {prim['beta_pp']:+.2f} pp  (95% CI: [{prim['ci95_lo']:+.2f}, {prim['ci95_hi']:+.2f}])",
            ha="center", va="bottom", fontsize=12, fontweight="bold", color=C["ink"])
    ax.plot([wb["ci_lo"] * 100, wb["ci_hi"] * 100], [yb - 0.45] * 2, color=C["mute"], lw=2.5, ls=":",
            label="95% CI (wild bootstrap by team)")
    ax.text(prim["beta_pp"], yb - 0.56,
            f"wild bootstrap 95% CI: [{wb['ci_lo']*100:+.2f}, {wb['ci_hi']*100:+.2f}]",
            ha="center", va="top", fontsize=10.5, color=C["mute"])
    ax.set_ylim(-1.0, 1.0); ax.set_yticks([])
    ax.set_xlim(-11, 11)
    ax.set_xlabel("Win-rate gap, B-heavy − A-heavy (percentage points)")
    ax.set_title(f"RQ1: Equal payoffs — gap = {prim['beta_pp']:+.2f} pp (p = {prim['p']:.2f}); "
                 f"equivalent within ±5 pp (TOST {_fmt_p(prim['tost5_p'])})", fontsize=16, pad=12)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=3, frameon=False, fontsize=12)
    fig.tight_layout()
    save(fig, OUT / "fig_rq1_primary.png", pad_inches=0.14)

    # 图 2：稳健性系数图
    pr = rob[rob.beta_pp.notna()].copy().iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=W169)
    ax.axvspan(-5, 5, color=C["band"])
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.axvline(prim["beta_pp"], color=C["B"], ls="--", lw=1)
    colors = {"primary": C["ink"], "inference": C["mute"], "exploratory": C["T"], "robustness": C["B"]}
    for i, rw in pr.iterrows():
        c = colors[rw.group]
        ax.plot([rw.ci95_lo, rw.ci95_hi], [i, i], color=c, lw=2)
        mk = "s" if "留一" in rw.spec else "o"
        if "留一" in rw.spec:
            ax.plot([rw.ci95_lo, rw.ci95_hi], [i, i], "|", color=c, ms=10)
        ax.plot(rw.beta_pp, i, mk, color=c, ms=6)
    ax.set_yticks(range(len(pr)), [f"{EN.get(s, s)}  (n={int(n):,})" for s, n in zip(pr.spec, pr.n)], fontsize=12)
    ax.set_xlabel("Win-rate gap (pp), 95% CI (square = leave-one-team-out min–max range)\ngreen = ±5 pp equivalence band")
    ax.set_title("RQ1: Every specification stays inside the ±5 pp equivalence band", fontsize=17, pad=28)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], color=v, marker="o", lw=2, label=f"{k} (95% CI)") for k, v in colors.items()]
    handles.append(Line2D([], [], color=C["B"], marker="s", lw=2, label="LOO (min–max range)"))
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.005), ncol=5, fontsize=10.5, frameon=False)
    fig.tight_layout()
    save(fig, OUT / "fig_rq1_robustness.png", pad_inches=0.14)

    log(f"\ndone in {time.time() - t0:.1f}s")
    (OUT / "run_log.txt").write_text("\n".join(LOG), encoding="utf-8")


if __name__ == "__main__":
    main()
