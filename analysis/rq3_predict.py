"""
rq3_predict.py — RQ3 可预测性（超出 minimax 允许基线），RQ3b（门槛），RQ4（探索性）

实现 项目文档/01_分析计划_预注册.md §4 RQ3/RQ3b/RQ4 与 02_评估框架.md §E3。
运行：python analysis/rq3_predict.py   （输出到 results/rq3/）

实现要点（均在 notes.md 记录）：
- 样本：load_main() 全部 14,851 个主样本回合；序列起点/断点处历史特征 NaN→0 + 缺失指示。
- 外层：按 map_uid 分组 10 折（地图随机打乱，种子 7101，按打乱顺序轮流分配到折）。
- M1：训练折内 CT 队伍 B 侧重比例，Beta 先验均值=训练折全局比例，集中度用矩估计；
  未见队伍→M0。训练折行的 M1 特征用训练折内 5 折（按同一分组变量）交叉拟合得到，
  使训练行与测试行的信息条件一致（避免训练行“看见自己”）。
- 本场此前比例：同一 half_id 中真实回合号更早的主样本回合，(k·M1 + ΣS_prev)/(k + n_prev)，k=5 固定。
- M2/M3：L2 logistic，StandardScaler 与 C 均只在训练折内拟合/选择；
  C ∈ 10^{-3..2}，训练折内按同一分组变量 5 折内层 CV，以 log-loss 选择。
- 2026-11-30 修订（issue #4）：M1 交叉拟合与 C 选择改用同一个内层种子（原为 SEED+k 与 SEED+100+k）；
  bootstrap 单侧 p 加 (1+#)/(B+1) 校正；新增按年份的前瞻验证（2024→2025，2024–25→2026）作敏感性。
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, ROOT  # noqa: E402
from plotstyle import plt, C, W169, save  # noqa: E402

SEED = 7101
OUT = ROOT / "results" / "rq3"
OUT.mkdir(parents=True, exist_ok=True)
K_RUN = 5.0
CS = 10.0 ** np.arange(-3, 3)
EPS = 1e-6
NBOOT = 10_000


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def group_folds(groups, k, seed):
    """打乱唯一分组后轮流分配到 k 折；返回每行的折编号。"""
    rng = np.random.default_rng(seed)
    u = np.array(sorted(pd.unique(groups)))
    rng.shuffle(u)
    f = dict(zip(u, np.arange(len(u)) % k))
    return np.array([f[g] for g in groups])


# ---------------------------------------------------------------- M1 (EB Beta)
def fit_eb(team, s):
    """训练数据上拟合：返回 (global_rate, dict team->posterior mean, prior strength a+b)。"""
    g = pd.DataFrame({"team": team, "s": s}).groupby("team").s.agg(["sum", "count"])
    m = s.mean()
    p = g["sum"] / g["count"]
    tau2 = p.var(ddof=1) - np.mean(m * (1 - m) / g["count"])  # 去除二项抽样方差
    if not np.isfinite(tau2) or tau2 <= 1e-8:
        ab = 1e8  # 无队伍间异质性 → 完全收缩到全局
    else:
        ab = max(m * (1 - m) / tau2 - 1, 1e-3)
    post = (ab * m + g["sum"]) / (ab + g["count"])
    return m, post.to_dict(), ab


def predict_eb(model, team):
    m, post, _ = model
    return np.array([post.get(t, m) for t in team])


# ---------------------------------------------------------------- features
def running_counts(df):
    """同一 half_id 中更早（真实回合号更小）的主样本回合的 n_prev, s_prev。"""
    d = df.sort_values(["half_id", "real_round"])
    g = d.groupby("half_id").S_10
    s_prev = g.cumsum() - d.S_10
    n_prev = g.cumcount()
    return n_prev.reindex(df.index).values, s_prev.reindex(df.index).values


def build_X(df, m1, model):
    run = (K_RUN * m1 + df.s_prev.values) / (K_RUN + df.n_prev.values)
    X = np.column_stack([logit(m1), df.ct_eq.values, df.t_eq.values,
                         df.score_diff.values, df.ot.values, logit(run)])
    if model == "M3":
        s1 = df.S_lag1.fillna(0).values; s2 = df.S_lag2.fillna(0).values
        y1 = df.Y_lag1.fillna(0).values
        X = np.column_stack([X, s1, s2, y1, s1 * y1,
                             df.S_lag1.isna().astype(int).values,
                             df.S_lag2.isna().astype(int).values])
    return X


def crossfit_m1(tr, gcol, seed):
    """训练折内按分组 5 折交叉拟合 M1，供训练行使用。"""
    f = group_folds(tr[gcol].values, 5, seed)
    out = np.empty(len(tr))
    for j in range(5):
        mdl = fit_eb(tr.ct_slug.values[f != j], tr.S_10.values[f != j])
        out[f == j] = predict_eb(mdl, tr.ct_slug.values[f == j])
    return out


def fit_lr(X, y, C):
    sc = StandardScaler().fit(X)
    lr = LogisticRegression(C=C, max_iter=5000).fit(sc.transform(X), y)
    return sc, lr


def ll_vec(y, p):
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def choose_C(X, y, groups, seed):
    f = group_folds(groups, 5, seed)
    loss = np.zeros(len(CS))
    for j in range(5):
        tr, va = f != j, f == j
        for i, C in enumerate(CS):
            sc, lr = fit_lr(X[tr], y[tr], C)
            loss[i] += ll_vec(y[va], lr.predict_proba(sc.transform(X[va]))[:, 1]).sum()
    return CS[int(np.argmin(loss))]


def splits_group10(df, gcol):
    """按 gcol 分组 10 折；按队伍分组时，测试队伍所在地图的另一半回合也从训练中剔除（地图不跨折）。"""
    folds = group_folds(df[gcol].values, 10, SEED)
    out = []
    for k in range(10):
        te_idx = np.where(folds == k)[0]
        te_maps = set(df.map_uid.values[te_idx])
        tr_idx = np.where((folds != k) & ~df.map_uid.isin(te_maps).values)[0]
        out.append((tr_idx, te_idx))
    return out


def splits_time_forward(df):
    """前瞻验证（issue #4 建议的敏感性检查）：用更早年份训练、预测下一年。2024 只作训练。"""
    yr = df.year.values
    return [(np.where(yr < y)[0], np.where(yr == y)[0]) for y in sorted(np.unique(yr))[1:]]


def run_cv(df, gcol, tag, splits=None, verbose=True):
    """外层交叉验证。内层的 M1 交叉拟合与 C 选择使用同一个种子（同一套内层分折）。"""
    if splits is None:
        splits = splits_group10(df, gcol)
    P = {m: np.full(len(df), np.nan) for m in ("M0", "M1", "M2", "M3")}
    meta = []
    for k, (tr_idx, te_idx) in enumerate(splits):
        tr, te = df.iloc[tr_idx], df.iloc[te_idx]
        # 泄漏检查
        assert not set(tr.map_uid) & set(te.map_uid), "map_uid 同时出现在训练/测试折"
        if gcol == "ct_slug":
            assert not set(tr.ct_slug) & set(te.ct_slug)
        y_tr = tr.S_10.values
        eb = fit_eb(tr.ct_slug.values, y_tr)
        P["M0"][te_idx] = y_tr.mean()
        m1_te = predict_eb(eb, te.ct_slug.values)
        P["M1"][te_idx] = m1_te
        inner_gcol = "map_uid" if gcol == "year" else gcol
        m1_tr = crossfit_m1(tr, inner_gcol, SEED + k)
        row = {"cv": tag, "fold": k, "n_test": len(te), "n_maps_test": te.map_uid.nunique(),
               "n_teams_unseen": int(len(set(te.ct_slug) - set(tr.ct_slug))),
               "eb_prior_strength": eb[2], "train_rate": y_tr.mean()}
        for m in ("M2", "M3"):
            Xtr, Xte = build_X(tr, m1_tr, m), build_X(te, m1_te, m)
            C = choose_C(Xtr, y_tr, tr[inner_gcol].values, SEED + k)
            sc, lr = fit_lr(Xtr, y_tr, C)
            P[m][te_idx] = lr.predict_proba(sc.transform(Xte))[:, 1]
            row[f"C_{m}"] = C
        yt = te.S_10.values
        for m in P:
            row[f"LL_{m}"] = ll_vec(yt, P[m][te_idx]).mean()
            row[f"Brier_{m}"] = np.mean((yt - P[m][te_idx]) ** 2)
            row[f"AUC_{m}"] = roc_auc_score(yt, P[m][te_idx]) if m != "M0" else 0.5
        meta.append(row)
        if verbose:
            print(tag, k, {kk: round(v, 4) if isinstance(v, float) else v for kk, v in row.items()
                           if kk.startswith(("LL_", "C_"))}, flush=True)
    return P, pd.DataFrame(meta)


# ---------------------------------------------------------------- evaluation
def ece(y, p, nb=10):
    q = pd.qcut(pd.Series(p).rank(method="first"), nb, labels=False)
    d = pd.DataFrame({"y": y, "p": p, "b": q.values})
    g = d.groupby("b").agg(y=("y", "mean"), p=("p", "mean"), n=("y", "size"))
    return float(np.sum(g.n * np.abs(g.y - g.p)) / len(d)), g


def boot_skill(loss_ref, loss_new, groups, rng_seed, nboot=NBOOT):
    """地图层 bootstrap：skill = 1 - Σloss_new/Σloss_ref。返回 (点估计, lo, hi, p_one_sided, boot)。"""
    d = pd.DataFrame({"g": groups, "r": loss_ref, "n": loss_new}).groupby("g").sum()
    R, N = d.r.values, d.n.values
    G = len(d)
    rng = np.random.default_rng(rng_seed)
    bs = np.empty(nboot)
    for b0 in range(0, nboot, 1000):
        idx = rng.integers(0, G, size=(min(1000, nboot - b0), G))
        bs[b0:b0 + idx.shape[0]] = 1 - N[idx].sum(1) / R[idx].sum(1)
    est = 1 - N.sum() / R.sum()
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return est, lo, hi, float((1 + np.sum(bs <= 0)) / (nboot + 1)), bs


def map_ttest(loss_ref, loss_new, groups):
    d = pd.DataFrame({"g": groups, "d": loss_ref - loss_new}).groupby("g").d.mean()
    t, p2 = stats.ttest_1samp(d.values, 0.0)
    return float(t), float(p2 / 2 if t > 0 else 1 - p2 / 2), len(d)


def evaluate(df, P, tag):
    ok = ~np.isnan(P["M3"])                      # 前瞻验证中 2024 年只作训练，没有预测
    if not ok.all():
        df = df[ok]
        P = {m: v[ok] for m, v in P.items()}
    y = df.S_10.values
    g = df.map_uid.values
    L = {m: ll_vec(y, P[m]) for m in P}
    B = {m: (y - P[m]) ** 2 for m in P}
    rows = []
    for m in P:
        e, _ = ece(y, P[m]) if m != "M0" else (abs(y.mean() - P[m].mean()), None)
        rows.append({"cv": tag, "model": m, "logloss": L[m].mean(), "brier": B[m].mean(),
                     "auc": roc_auc_score(y, P[m]) if m != "M0" else 0.5, "ece10": e,
                     "mean_pred": P[m].mean()})
    tab = pd.DataFrame(rows)
    comps = []
    for i, (ref, new) in enumerate([("M0", "M1"), ("M1", "M2"), ("M2", "M3"), ("M0", "M3")]):
        est, lo, hi, p, _ = boot_skill(L[ref], L[new], g, SEED + i)
        best, blo, bhi, bp, _ = boot_skill(B[ref], B[new], g, SEED + 50 + i)
        t, pt, nmaps = map_ttest(L[ref], L[new], g)
        comps.append({"cv": tag, "comparison": f"{new} vs {ref}", "LLS": est, "LLS_lo95": lo,
                      "LLS_hi95": hi, "p_one_sided_boot": p, "t_map": t,
                      "p_one_sided_t": pt, "n_maps": nmaps,
                      "BSS": best, "BSS_lo95": blo, "BSS_hi95": bhi, "p_one_sided_boot_BSS": bp})
    return tab, pd.DataFrame(comps)


def main():
    df = load_main()
    df["n_prev"], df["s_prev"] = running_counts(df)
    # 本场此前比例只用更早回合：抽查
    chk = df.sort_values(["half_id", "real_round"])
    first = chk.groupby("half_id").head(1)
    assert (first.n_prev == 0).all() and (first.s_prev == 0).all()
    assert (chk.groupby("half_id").real_round.diff().dropna() > 0).all()

    results = {}
    for gcol, tag in [("map_uid", "map_10fold"), ("ct_slug", "team_10fold"), ("year", "time_forward")]:
        P, meta = run_cv(df, gcol, tag, splits=splits_time_forward(df) if gcol == "year" else None)
        tab, comp = evaluate(df, P, tag)
        results[tag] = (P, meta, tab, comp)
        meta.to_csv(OUT / f"per_fold_{tag}.csv", index=False)
        for m in P:
            df[f"p_{m}_{tag}"] = P[m]

    tab = pd.concat([results[t][2] for t in results])
    comp = pd.concat([results[t][3] for t in results])
    tab.to_csv(OUT / "model_metrics.csv", index=False)
    comp.to_csv(OUT / "model_comparison.csv", index=False)
    df[["map_uid", "real_round", "half_id", "ct_slug", "S_10", "Y"]
       + [c for c in df.columns if c.startswith("p_M")]].to_csv(OUT / "oof_predictions.csv", index=False)

    # sanity: M0 vs binary entropy
    r = df.S_10.mean()
    H = -(r * np.log(r) + (1 - r) * np.log(1 - r))
    sanity = {"global_rate": r, "binary_entropy": H,
              "M0_oof_logloss": float(tab.query("cv=='map_10fold' and model=='M0'").logloss.iloc[0]),
              "n_rounds": len(df), "n_maps": df.map_uid.nunique(), "n_teams": df.ct_slug.nunique()}
    pd.Series(sanity).to_csv(OUT / "sanity.csv", header=["value"])
    print(tab.round(4).to_string()); print(comp.round(4).to_string()); print(sanity)

    # ------------------------------------------------ figures（英文，16:9）
    P = results["map_10fold"][0]
    c_main = results["map_10fold"][3]
    c_team = results["team_10fold"][3]
    c_time = results["time_forward"][3]
    fig, axes = plt.subplots(1, 2, figsize=W169)
    labs = ["M1 vs M0", "M2 vs M1", "M3 vs M2"]
    xl = ["+ team habit\n(M1 vs M0)", "+ economy, score,\nthis-map tendency\n(M2 vs M1)",
          "+ recent history\n(M3 vs M2, tested)"]
    for ax, metric in zip(axes, ["LLS", "BSS"]):
        for off, cc, lab, col in [(-0.22, c_main, "map-grouped 10-fold CV (primary)", C["B"]),
                                  (0.0, c_team, "team-grouped CV (unseen teams)", C["T"]),
                                  (0.22, c_time, "time-forward (train earlier years)", C["grey"])]:
            sub = cc.set_index("comparison").loc[labs]
            est = sub[metric].values * 100
            err = np.vstack([est - sub[f"{metric}_lo95"].values * 100,
                             sub[f"{metric}_hi95"].values * 100 - est])
            ax.errorbar(np.arange(3) + off, est, yerr=err, fmt="o", capsize=5, color=col, label=lab, ms=8, lw=2)
        ax.axhline(0, color=C["ink"], lw=1)
        lo_y, hi_y = ax.get_ylim()
        span_y = hi_y - lo_y
        ax.set_ylim(lo_y - 0.18 * span_y, hi_y + 0.12 * span_y)
        ax.set_xticks(range(3), xl, fontsize=13)
        ax.set_ylabel(f"{'Log-loss' if metric == 'LLS' else 'Brier'} skill (%), 95% map bootstrap")
        ax.set_title("Log-loss skill" if metric == "LLS" else "Brier skill", fontsize=16)
    axes[0].annotate("0.0 (by design:\nunseen teams)", xy=(0.0, 0.02), xytext=(0.10, 0.24),
                     fontsize=10.5, color=C["T"], fontweight="bold", ha="left", va="bottom",
                     arrowprops=dict(arrowstyle="->", color=C["T"], lw=1.2, shrinkA=2, shrinkB=4))
    axes[1].annotate("0.0 (by design:\nunseen teams)", xy=(0.0, 0.02), xytext=(0.10, 0.30),
                     fontsize=10.5, color=C["T"], fontweight="bold", ha="left", va="bottom",
                     arrowprops=dict(arrowstyle="->", color=C["T"], lw=1.2, shrinkA=2, shrinkB=4))
    axes[0].legend(fontsize=11, frameon=False, loc="lower right")
    fig.suptitle("RQ3: Allowed information predicts setups; recent history adds almost nothing",
                 fontsize=17, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "skill_scores.png", pad_inches=0.14)

    y = df.S_10.values
    fig, ax = plt.subplots(figsize=(8, 7.5))
    for m, col in [("M1", C["T"]), ("M2", C["B"]), ("M3", C["A"])]:
        e, g = ece(y, P[m])
        ax.plot(g.p, g.y, "o-", color=col, label=f"{m} (ECE = {e:.3f})", lw=2)
    ax.plot([0, 1], [0, 1], "--", color=C["ink"], lw=1)
    ax.set_xlim(0.20, 0.65); ax.set_ylim(0.20, 0.65)
    ax.set_xlabel("Mean predicted P(B-heavy)"); ax.set_ylabel("Observed B-heavy share")
    ax.set_title("Reliability (10 equal-frequency bins, out-of-fold)", fontsize=15)
    ax.legend(frameon=False); fig.tight_layout(); save(fig, OUT / "reliability.png", pad_inches=0.14)

    # ------------------------------------------------ RQ3b (gate)
    h3 = c_main.set_index("comparison").loc["M3 vs M2"]
    gate = (h3.LLS > 0) and (h3.p_one_sided_boot < 0.05)
    lines = [f"H3 gate: LLS={h3.LLS:.5f}, p_boot={h3.p_one_sided_boot:.4f} -> gate={'PASS' if gate else 'FAIL'}"]
    if gate:
        p3 = P["M3"]
        u = -np.log(np.where(y == 1, p3, 1 - p3))
        d = df.assign(u=u, y1=df.Y_lag1.fillna(0), y1m=df.Y_lag1.isna().astype(int))
        X = d[["u", "S_10", "y1", "y1m", "ct_eq_z", "t_eq_z", "score_diff", "ot"]].astype(float)
        X = pd.concat([X, pd.get_dummies(d.half_id, drop_first=False, dtype=float)], axis=1)
        mod = sm.OLS(d.Y.astype(float).values, X.values)
        names = list(X.columns)
        cm = pd.factorize(d.map_uid)[0]; ct = pd.factorize(d.ct_slug)[0]
        for lab, kw in [("map", dict(groups=cm)), ("map x team (two-way)", dict(groups=np.column_stack([cm, ct])))]:
            f = mod.fit(cov_type="cluster", cov_kwds=kw)
            i = names.index("u")
            lines.append(f"RQ3b LPM [{lab}]: gamma1(u)={f.params[i]:.4f}, SE={f.bse[i]:.4f}, "
                         f"p(two-sided)={f.pvalues[i]:.4f}; gamma(S)={f.params[names.index('S_10')]:.4f}")
    else:
        lines.append("RQ3b: 不可估计（H3 未被拒绝，门槛未通过）")

    # ------------------------------------------------ RQ4 (exploratory)
    d4 = df[df.plant_site.isin(["A", "B"])].copy()
    d4["A"] = (d4.plant_site == "A").astype(int)
    d4["pB"] = P["M3"][d4.index]
    cl = pd.factorize(d4.map_uid)[0]
    for lab, cols in [("pB(M3 OOF)", ["pB"]), ("S_10 actual", ["S_10"]), ("pB + S_10", ["pB", "S_10"])]:
        Xr = sm.add_constant(d4[cols].astype(float))
        f = sm.Logit(d4.A.values, Xr).fit(disp=0, cov_type="cluster", cov_kwds={"groups": cl})
        lines.append("RQ4 logit plant==A ~ " + lab + ": " + "; ".join(
            f"{c}: b={f.params[c]:.3f} (SE {f.bse[c]:.3f}, p={f.pvalues[c]:.4f})" for c in cols))
    q = pd.qcut(d4.pB, 5, labels=False)
    tq = d4.groupby(q).agg(pB=("pB", "mean"), share_A=("A", "mean"), n=("A", "size"))
    tq.to_csv(OUT / "rq4_quintiles.csv")
    lines.append("RQ4 n planted=%d; A-share by pB quintile: %s" % (len(d4), tq.share_A.round(3).tolist()))
    lines.append("RQ4 A-share | S_10=0: %.3f, | S_10=1: %.3f" % tuple(d4.groupby("S_10").A.mean()))
    (OUT / "rq3b_rq4_results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
