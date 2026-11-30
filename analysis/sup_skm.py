"""
sup_skm.py — 补充分析（冻结后追加，GitHub issue #3）：无监督站位表征 S_km（k-means）、
离散 5D 计数 GMM（基线对照）、连续空间 B-邻近度 GMM（S_spatial）与 4 时点隐马尔可夫模型（S_hmm）

用途：检验主结论是否依赖 S_10 的人为阈值（B_10 ≥ 2），并看 59% 的“边界回合”在数据驱动表征下怎么归属。
属于冻结后、看过主结果之后追加的稳健性检查，不进入 H1–H3 的 Holm 族，记录在 results/deviations.md。

表征
----
* S_km2 / S_km3：10s 五区域人数 [A, Mid, CT, B_link, B_core] 的 k-means（K=2, 3；n_init=50；种子 7101）。
* r_gmm / S_gmm：5D 整数区域人数 GMM（因 sum=5 位于 4 维单形格点，作为“退化基线对照”保留）。
* r_spatial / S_spatial：连续空间 B-邻近度 GMM（ARIN7101 T7）：
    基于 place_centers.parquet 中 de_dust2 的 BombsiteA / BombsiteB 坐标，对 10s 存活 CT 计算
    w_B = d_A / (d_A + d_B) ∈ (0, 1)，提取 2D 连续特征 x_i = (w_{B,(2)}, mean(w_B))
    （其中 w_{B,(2)} 为存活 CT 中第 2 高的 w_B，即 B_10 ≥ 2 的连续空间对应量），
    按地图分组 10 折折内 EM 拟合 K=2 full-covariance GMM，以 w_{B,(2)} 均值更高者为 B 侧重分量。
* gamma_10 / S_hmm：4 时点高斯隐马尔可夫模型（ARIN7101 L5 HMM）：
    观测序列 y_{i,t} = w_{B,(2)}(t), t ∈ {5, 10, 15, 20}s（缺失时点在似然中自然边缘化），
    在训练折上用对数空间 Baum-Welch EM 拟合 2 状态高斯 HMM（锚定 μ_1 > μ_0），
    用前向-后向平滑计算留出折的后验责任度 γ_{i,10} = P(Z_{i,10} = 1 | y_{i,5:20})，
    S_hmm = 1(γ_{i,10} ≥ 0.5)，利用 5–20s 轨迹上下文过滤 10s 短暂前压/探点噪声。
* econ_gmm：10s 人均装备值 ct_eq 的一维 GMM（K = 2），对照硬编码 4,000 阈值。

输出：results/supplementary/skm/
运行：python analysis/sup_skm.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy.special import logsumexp
from sklearn.cluster import KMeans
from sklearn.mixture import GaussianMixture

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, CLEAN, ROOT, SEED, MAP  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402
import rq2_serial as rq2  # noqa: E402
from rq3_predict import group_folds  # noqa: E402
from plotstyle import plt, C, save  # noqa: E402

OUT = ROOT / "results" / "supplementary" / "skm"
OUT.mkdir(parents=True, exist_ok=True)

REGIONS = {
    "A": {"BombsiteA", "ARamp", "LongA", "LongDoors", "ExtendedA", "Catwalk", "ShortStairs", "Pit",
          "OutsideLong", "UnderA"},
    "Mid": {"MidDoors", "Middle", "TopMid", "TopofMid", "Suicide", "Xbox"},
    "CT": {"CTSpawn", "Side"},
    "B_link": {"BDoors", "Hole"},
    "B_core": {"BombsiteB", "UpperTunnel", "LowerTunnel", "OutsideTunnel", "TunnelStairs"},
}
FEATS = list(REGIONS)
B_COLS = [FEATS.index("B_link"), FEATS.index("B_core")]
SNAP_TS = (5, 10, 15, 20)
N_INIT, N_FOLDS = 50, 10


def load_ct_features(d):
    """一次读取 positions.parquet，同时构造 10s 区域人数矩阵 F、连续空间 2D 特征 X_sp 与 4 时点序列 Y_seq。"""
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[(pc.map_name == MAP) & pc.place.isin(["BombsiteA", "BombsiteB"])].set_index("place")
    xA, yA = float(pc.loc["BombsiteA", "X"]), float(pc.loc["BombsiteA", "Y"])
    xB, yB = float(pc.loc["BombsiteB", "X"]), float(pc.loc["BombsiteB", "Y"])

    pos = ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & (ds.field("side") == "ct") & ds.field("t").isin(list(SNAP_TS)),
        columns=["map_uid", "real_round", "t", "alive", "place", "X", "Y"],
    ).to_pandas()
    pos = pos[pos.alive].copy()

    # 1) 10s 五区域人数
    key = ["map_uid", "real_round"]
    p10 = pos[pos.t == 10].copy()
    p10["region"] = "other"
    for a, places in REGIONS.items():
        p10.loc[p10.place.isin(places), "region"] = a
    p10["b10"] = p10.place.isin({"BDoors"} | REGIONS["B_core"])
    cnt = p10.groupby(key + ["region"]).size().unstack(fill_value=0)
    for a in FEATS + ["other"]:
        if a not in cnt:
            cnt[a] = 0
    cnt["b10"] = p10.groupby(key).b10.sum()
    Xc = d[key].merge(cnt.reset_index(), how="left", on=key).fillna(0)
    assert (Xc.b10.to_numpy() == d.B_10.to_numpy()).all(), "BDoors + B_core 应等于 data.B_10"
    F = Xc[FEATS].to_numpy(float)

    # 2) 连续 B-邻近度 w_B = d_A / (d_A + d_B)
    dA = np.hypot(pos.X.to_numpy(float) - xA, pos.Y.to_numpy(float) - yA)
    dB = np.hypot(pos.X.to_numpy(float) - xB, pos.Y.to_numpy(float) - yB)
    pos["wB"] = dA / (dA + dB + 1e-12)

    pos_sorted = pos.sort_values(["map_uid", "real_round", "t", "wB"], ascending=[True, True, True, False])
    pos_sorted["rk"] = pos_sorted.groupby(["map_uid", "real_round", "t"]).cumcount()
    w2 = pos_sorted[pos_sorted.rk == 1].set_index(["map_uid", "real_round", "t"])["wB"]
    wm = pos.groupby(["map_uid", "real_round", "t"])["wB"].mean()

    idx10 = pd.MultiIndex.from_arrays([d.map_uid, d.real_round, np.full(len(d), 10)])
    X_sp = np.column_stack([w2.reindex(idx10).to_numpy(float), wm.reindex(idx10).to_numpy(float)])
    assert not np.isnan(X_sp).any(), "主样本 t=10s 至少有 4 名存活 CT，不应出现缺失"

    Y_seq = np.column_stack([
        w2.reindex(pd.MultiIndex.from_arrays([d.map_uid, d.real_round, np.full(len(d), t)])).to_numpy(float)
        for t in SNAP_TS
    ])
    centers_meta = {"BombsiteA": [xA, yA], "BombsiteB": [xB, yB]}
    return F, Xc, X_sp, Y_seq, centers_meta


def b_score(centers):
    return centers[:, B_COLS].sum(1)


def fit_km(F, K):
    km = KMeans(K, n_init=N_INIT, random_state=SEED).fit(F)
    return km, int(np.argmax(b_score(km.cluster_centers_)))


def fit_gmm_counts(F):
    g = GaussianMixture(2, covariance_type="full", reg_covar=0.1, n_init=10, random_state=SEED).fit(F)
    return g, int(np.argmax(b_score(g.means_)))


def fit_gmm_spatial(X_sp):
    g = GaussianMixture(2, covariance_type="full", reg_covar=1e-5, n_init=20, random_state=SEED).fit(X_sp)
    return g, int(np.argmax(g.means_[:, 0]))


def _hmm_emit_logprob(Y, mu, var):
    obs = ~np.isnan(Y)
    Yv = np.where(obs, Y, 0.0)[:, :, None]
    lp = -0.5 * (np.log(2.0 * np.pi * var[None, None, :]) + (Yv - mu[None, None, :]) ** 2 / var[None, None, :])
    return np.where(obs[:, :, None], lp, 0.0)


def _hmm_forward_backward(log_emit, log_pi, log_A):
    n_seq, n_t, n_k = log_emit.shape
    log_alpha = np.empty((n_seq, n_t, n_k))
    log_alpha[:, 0, :] = log_pi[None, :] + log_emit[:, 0, :]
    for t in range(1, n_t):
        log_alpha[:, t, :] = logsumexp(log_alpha[:, t - 1, :, None] + log_A[None, :, :], axis=1) + log_emit[:, t, :]
    ll = logsumexp(log_alpha[:, -1, :], axis=1)
    log_beta = np.zeros((n_seq, n_t, n_k))
    for t in range(n_t - 2, -1, -1):
        log_beta[:, t, :] = logsumexp(
            log_A[None, :, :] + log_emit[:, t + 1, None, :] + log_beta[:, t + 1, None, :], axis=2
        )
    gamma = np.exp(log_alpha + log_beta - ll[:, None, None])
    log_xi = (
        log_alpha[:, :-1, :, None] + log_A[None, None, :, :] + log_emit[:, 1:, None, :]
        + log_beta[:, 1:, None, :] - ll[:, None, None, None]
    )
    xi = np.exp(log_xi)
    return gamma, xi, float(ll.sum())


def fit_hmm_2state(Y, max_iter=150, tol=1e-5, min_var=1e-4):
    """2-state Gaussian HMM fitted via log-space Baum-Welch EM; state 1 anchored to higher mu."""
    vals = Y[~np.isnan(Y)]
    pi = np.array([0.65, 0.35])
    A = np.array([[0.85, 0.15], [0.15, 0.85]])
    mu = np.array([np.quantile(vals, 0.30), np.quantile(vals, 0.80)])
    var = np.array([np.var(vals) * 0.5, np.var(vals) * 0.5])
    obs = ~np.isnan(Y)
    Yv = np.where(obs, Y, 0.0)[:, :, None]
    prev_ll = -np.inf
    ll = -np.inf
    n_iter = 0
    for it in range(max_iter):
        n_iter = it + 1
        log_emit = _hmm_emit_logprob(Y, mu, var)
        gamma, xi, ll = _hmm_forward_backward(log_emit, np.log(pi + 1e-12), np.log(A + 1e-12))
        if abs(ll - prev_ll) < tol:
            break
        prev_ll = ll
        pi = np.clip(gamma[:, 0, :].mean(0), 1e-6, None)
        pi /= pi.sum()
        A_num = xi.sum(axis=(0, 1))
        A = A_num / np.clip(A_num.sum(axis=1, keepdims=True), 1e-12, None)
        A = np.clip(A, 1e-6, None)
        A /= A.sum(axis=1, keepdims=True)
        w = gamma * obs[:, :, None]
        wsum = np.clip(w.sum(axis=(0, 1)), 1e-12, None)
        mu = (w * Yv).sum(axis=(0, 1)) / wsum
        var = np.maximum((w * (Yv - mu[None, None, :]) ** 2).sum(axis=(0, 1)) / wsum, min_var)
    if mu[0] > mu[1]:
        mu, var, pi, A = mu[::-1], var[::-1], pi[::-1], A[::-1, ::-1]
    return dict(pi=pi, A=A, mu=mu, var=var, ll=ll, n_iter=n_iter)


def predict_hmm_gamma10(model, Y):
    """Forward-backward smoothed P(Z_{i,10}=1 | y_{i,5:20}); t=10s is snapshot index 1."""
    log_emit = _hmm_emit_logprob(Y, model["mu"], model["var"])
    gamma, _, _ = _hmm_forward_backward(log_emit, np.log(model["pi"] + 1e-12), np.log(model["A"] + 1e-12))
    return gamma[:, 1, 1]


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe), po


def label_all(d, F, X_sp, Y_seq, how):
    """how = 'fold'（主）或 'full'。返回全部表征字典与拟合记录。"""
    n = len(d)
    out = {k: np.full(n, np.nan) for k in ("S_km2", "S_km3", "r_gmm", "r_spatial", "gamma_10")}
    info = []
    splits = [(np.ones(n, bool), np.ones(n, bool))] if how == "full" else \
        [((f := group_folds(d.map_uid.values, N_FOLDS, SEED)) != k, f == k) for k in range(N_FOLDS)]
    for tr, te in splits:
        km2, b2 = fit_km(F[tr], 2)
        km3, b3 = fit_km(F[tr], 3)
        gm, bg = fit_gmm_counts(F[tr])
        gsp, bsp = fit_gmm_spatial(X_sp[tr])
        hmm = fit_hmm_2state(Y_seq[tr])

        out["S_km2"][te] = km2.predict(F[te]) == b2
        out["S_km3"][te] = km3.predict(F[te]) == b3
        out["r_gmm"][te] = gm.predict_proba(F[te])[:, bg]
        out["r_spatial"][te] = gsp.predict_proba(X_sp[te])[:, bsp]
        out["gamma_10"][te] = predict_hmm_gamma10(hmm, Y_seq[te])

        info.append(dict(
            km2_centers=np.round(km2.cluster_centers_[[1 - b2, b2]], 3).tolist(),
            km3_centers=np.round(km3.cluster_centers_, 3).tolist(),
            km3_B=b3,
            gmm_means=np.round(gm.means_[[1 - bg, bg]], 3).tolist(),
            gmm_weights=np.round(gm.weights_[[1 - bg, bg]], 3).tolist(),
            spatial_gmm_means=np.round(gsp.means_[[1 - bsp, bsp]], 4).tolist(),
            spatial_gmm_weights=np.round(gsp.weights_[[1 - bsp, bsp]], 4).tolist(),
            hmm_mu=np.round(hmm["mu"], 4).tolist(),
            hmm_sd=np.round(np.sqrt(hmm["var"]), 4).tolist(),
            hmm_pi=np.round(hmm["pi"], 4).tolist(),
            hmm_A=np.round(hmm["A"], 4).tolist(),
            hmm_n_iter=hmm["n_iter"],
        ))
    out["S_km2"] = out["S_km2"].astype(int)
    out["S_km3"] = out["S_km3"].astype(int)
    out["S_gmm"] = (out["r_gmm"] > 0.5).astype(int)
    out["S_spatial"] = (out["r_spatial"] >= 0.5).astype(int)
    out["S_hmm"] = (out["gamma_10"] >= 0.5).astype(int)
    return out, info


def econ_gmm(d):
    x = d.ct_eq.to_numpy(float)[:, None]
    g = GaussianMixture(2, random_state=SEED, n_init=5).fit(x)
    hi = int(np.argmax(g.means_[:, 0]))
    grid = np.linspace(x.min(), x.max(), 20001)[:, None]
    post = g.predict_proba(grid)[:, hi]
    thr = float(grid[np.argmax(post > 0.5), 0])
    econ_g = (d.ct_eq >= thr).astype(int)
    k, po = kappa(d.econ2, econ_g)
    return dict(threshold=thr, means=np.round(g.means_[:, 0], 1).tolist(), weights=np.round(g.weights_, 3).tolist(),
                agreement_with_4000=po, kappa_with_4000=k), econ_g


def main():
    d = load_main()
    F, Xc, X_sp, Y_seq, centers_meta = load_ct_features(d)
    lab, info_fold = label_all(d, F, X_sp, Y_seq, "fold")
    lab_full, info_full = label_all(d, F, X_sp, Y_seq, "full")
    for k, v in lab.items():
        d[k] = v
    for k in ("S_km2", "S_km3", "S_gmm", "S_spatial", "S_hmm"):
        d[k + "_full"] = lab_full[k]
    d["r_gmm_full"] = lab_full["r_gmm"]
    d["r_spatial_full"] = lab_full["r_spatial"]
    d["gamma_10_full"] = lab_full["gamma_10"]
    econ_info, d["econ2_gmm"] = econ_gmm(d)

    json.dump(
        dict(
            features=FEATS,
            regions={k: sorted(v) for k, v in REGIONS.items()},
            spatial_features=["w_B_2nd_highest_10s", "w_B_team_mean_10s"],
            hmm_snapshots_s=list(SNAP_TS),
            place_centers=centers_meta,
            n_init=N_INIT,
            seed=SEED,
            folds=N_FOLDS,
            full_sample=info_full[0],
            fold_fits=info_fold,
            econ_gmm=econ_info,
        ),
        open(OUT / "skm_definition.json", "w", encoding="utf-8"),
        ensure_ascii=False,
        indent=2,
    )

    # ---- 一致性（描述性，不作为 E1 判定依据）
    mid_ct = Xc.Mid.to_numpy() + Xc.CT.to_numpy() + (Xc.B_link.to_numpy() - (Xc.b10 - Xc.B_core).to_numpy())
    bnd = d.B_10.isin([1, 2]).to_numpy() & (mid_ct > 0)
    assert bnd.sum() == 8769, f"边界回合数应与 results/e1 一致（8,769），实际 {bnd.sum()}"
    rows = []
    for c in ["S_km2", "S_km3", "S_gmm", "S_spatial", "S_hmm",
              "S_km2_full", "S_km3_full", "S_gmm_full", "S_spatial_full", "S_hmm_full"]:
        k, po = kappa(d.S_10, d[c])
        kb, pob = kappa(d.S_10[bnd], d[c][bnd])
        rows.append(dict(label=c, vs="S_10", agreement=po, kappa=k, B_share=d[c].mean(),
                         boundary_agreement=pob, boundary_kappa=kb))
    for c in ["S_km2", "S_km3", "S_gmm", "S_spatial", "S_hmm"]:
        k, po = kappa(d[c], d[c + "_full"])
        rows.append(dict(label=c, vs=c + "_full", agreement=po, kappa=k, B_share=d[c].mean()))
    agr = pd.DataFrame(rows)
    agr.to_csv(OUT / "skm_agreement.csv", index=False)
    print(agr.round(4).to_string(index=False))

    b = d[bnd]
    nb = d[~bnd]
    bsum = pd.DataFrame([dict(
        n_boundary=int(bnd.sum()),
        share_of_sample=bnd.mean(),
        S10_B_share=b.S_10.mean(),
        Skm2_B_share=b.S_km2.mean(),
        Sgmm_B_share=b.S_gmm.mean(),
        Sspatial_B_share=b.S_spatial.mean(),
        Shmm_B_share=b.S_hmm.mean(),
        r_gmm_mean=b.r_gmm.mean(),
        r_gmm_in_0p3_0p7=((b.r_gmm > 0.3) & (b.r_gmm < 0.7)).mean(),
        r_gmm_in_0p3_0p7_nonboundary=((nb.r_gmm > 0.3) & (nb.r_gmm < 0.7)).mean(),
        r_spatial_mean=b.r_spatial.mean(),
        r_spatial_in_0p3_0p7=((b.r_spatial > 0.3) & (b.r_spatial < 0.7)).mean(),
        r_spatial_in_0p1_0p9=((b.r_spatial > 0.1) & (b.r_spatial < 0.9)).mean(),
        r_spatial_in_0p3_0p7_nonboundary=((nb.r_spatial > 0.3) & (nb.r_spatial < 0.7)).mean(),
        gamma_10_mean=b.gamma_10.mean(),
        gamma_10_in_0p3_0p7=((b.gamma_10 > 0.3) & (b.gamma_10 < 0.7)).mean(),
        gamma_10_in_0p1_0p9=((b.gamma_10 > 0.1) & (b.gamma_10 < 0.9)).mean(),
        gamma_10_in_0p3_0p7_nonboundary=((nb.gamma_10 > 0.3) & (nb.gamma_10 < 0.7)).mean(),
    )])
    bsum.to_csv(OUT / "boundary_rounds.csv", index=False)
    print(bsum.round(4).T.to_string())
    pd.crosstab([d.B_10, bnd], d.S_km2, margins=True).to_csv(OUT / "skm_crosstab_B10_boundary_x_Skm2.csv")
    pd.crosstab(d.S_10, d.S_km2, margins=True).to_csv(OUT / "skm_crosstab_S10_x_Skm2.csv")
    pd.crosstab(d.S_3, d.S_km3, margins=True).to_csv(OUT / "skm_crosstab_S3_x_Skm3.csv")

    # ---- RQ1
    specs = [
        ("S_10", "Primary (B >= 2 at 10s)"),
        ("S_km2", "k-means K=2 (5D counts, fold)"),
        ("S_km3", "k-means K=3 (B-cluster, fold)"),
        ("S_gmm", "GMM count (hard, degenerate baseline)"),
        ("r_gmm", "GMM count (soft r, degenerate baseline)"),
        ("S_spatial", "Spatial B-proximity GMM (hard, fold)"),
        ("r_spatial", "Spatial B-proximity GMM (soft r, fold)"),
        ("S_hmm", "4-snapshot HMM (hard, 5-20s)"),
        ("gamma_10", "4-snapshot HMM (smoothed gamma_10)"),
        ("S_km2_full", "k-means K=2 (full-sample fit)"),
    ]
    r1 = pd.DataFrame([rq1.summarize(rq1.fit_lpm(d, s_col=c), lab_, extra={"S": c}) for c, lab_ in specs])
    r1.to_csv(OUT / "skm_rq1.csv", index=False)
    print(r1[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "tost5_equiv", "n"]].round(4).to_string(index=False))

    # ---- RQ2
    r2 = []
    for c in ["S_10", "S_km2", "S_km3", "S_gmm", "S_spatial", "S_hmm", "S_km2_full"]:
        res = rq2.run_h2(d, scol=c, strat="econ2", label=c)
        r2.append({k: v for k, v in res.items() if not k.startswith("_")})
    res = rq2.run_h2(d, scol="S_10", strat="econ2_gmm", label="S_10, econ strata from 1-D GMM")
    r2.append({k: v for k, v in res.items() if not k.startswith("_")})
    r2 = pd.DataFrame(r2)
    r2.to_csv(OUT / "skm_rq2.csv", index=False)
    print(r2[["label", "Z", "p_perm_strat", "p_perm_strat_centered", "effect_pp", "effect_pp_lo",
              "effect_pp_hi"]].round(4).to_string(index=False))
    figure(d, info_full[0], r1, r2, bnd)


def figure(d, info, r1, r2, bnd):
    fig = plt.figure(figsize=(13.5, 7.2))
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 1], width_ratios=[1.05, 1.0, 1.0], hspace=0.58, wspace=0.95)

    # (a) K-means prototype centres
    ax = fig.add_subplot(gs[0, 0])
    cen = np.array(info["km2_centers"])
    x = np.arange(len(FEATS))
    ax.bar(x - 0.2, cen[0], 0.4, color=C["A"], label="A-heavy prototype")
    ax.bar(x + 0.2, cen[1], 0.4, color=C["B"], label="B-heavy prototype")
    ax.set_xticks(x, ["A\nsite", "Mid", "CT\nspawn", "B\nlink", "B\ncore"], fontsize=11)
    ax.set_ylabel("Mean alive CTs at 10 s", fontsize=12)
    ax.set_ylim(0, cen.max() * 1.32)
    ax.set_title("(a) k-means (K=2) prototypes", fontsize=13.5)
    ax.legend(fontsize=10, frameon=False, loc="upper right", ncol=1)

    # (b) Boundary-round responsibility distributions: collapsed Count-GMM vs smooth Spatial-GMM & HMM
    ax = fig.add_subplot(gs[1, 0])
    bins = np.linspace(0, 1, 21)
    b = d[bnd]
    w_pct = 100.0 / len(b)
    ax.hist(b.r_gmm, bins=bins, weights=np.full(len(b), w_pct), histtype="step", lw=2.0, ls="--",
            color=C["grey"], label=f"Count GMM 5D ({((b.r_gmm > 0.3) & (b.r_gmm < 0.7)).mean()*100:.1f}% in 0.3–0.7)")
    ax.hist(b.r_spatial, bins=bins, weights=np.full(len(b), w_pct), color=C["B"], alpha=0.45,
            label=f"Spatial GMM 2D ({((b.r_spatial > 0.3) & (b.r_spatial < 0.7)).mean()*100:.1f}% in 0.3–0.7)")
    ax.hist(b.gamma_10, bins=bins, weights=np.full(len(b), w_pct), histtype="step", lw=2.0,
            color=C["T"], label=f"4-Snapshot HMM ({((b.gamma_10 > 0.3) & (b.gamma_10 < 0.7)).mean()*100:.1f}% in 0.3–0.7)")
    ax.axvspan(0.3, 0.7, color=C["band"], alpha=0.35, zorder=0)
    ax.set_yscale("log")
    ax.set_ylim(0.08, 1500)
    ax.set_xlabel("Posterior P(B-heavy | setup)", fontsize=12)
    ax.set_ylabel("Boundary rounds (%, log)", fontsize=11.5)
    ax.set_title(f"(b) Boundary rounds (n = {len(b):,})", fontsize=13.5)
    ax.legend(fontsize=8.6, frameon=False, loc="upper center")

    # (c) RQ1 Equal-Payoff forest plot across all representations
    r1_labels = {
        "S_10": "Primary (B ≥ 2 at 10 s)",
        "S_km2": "k-means (K = 2, fold)",
        "S_km3": "k-means (K = 3, B-cluster)",
        "S_gmm": "Count GMM (hard, 5D)",
        "r_gmm": "Count GMM (soft, 5D)",
        "S_spatial": "Spatial GMM (hard, 2D)",
        "r_spatial": "Spatial GMM (soft, 2D)",
        "S_hmm": "4-Snapshot HMM (hard)",
        "gamma_10": "4-Snapshot HMM (smoothed)",
        "S_km2_full": "k-means (K = 2, full-fit)",
    }
    ax = fig.add_subplot(gs[:, 1])
    y = np.arange(len(r1))[::-1]
    ax.axvspan(-5, 5, color=C["band"])
    ax.errorbar(r1.beta_pp, y, xerr=[r1.beta_pp - r1.ci95_lo, r1.ci95_hi - r1.beta_pp], fmt="none",
                ecolor=C["mute"], capsize=3.5, lw=1.8)
    cols_r1 = [C["ink"] if s == "S_10" else (C["T"] if s in ("S_spatial", "r_spatial", "S_hmm", "gamma_10") else C["B"])
               for s in r1.S]
    ax.scatter(r1.beta_pp, y, c=cols_r1, s=60, zorder=3)
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.set_yticks(y, [r1_labels.get(s, s) for s in r1.S], fontsize=10.5)
    ax.set_xlim(-6, 6)
    ax.set_ylim(-0.6, len(r1) - 0.4)
    ax.set_xlabel("Win-rate gap (pp)\ngreen = ±5 pp equivalence band", fontsize=12)
    ax.set_title("(c) RQ1 Equal payoffs", fontsize=13.5)

    # (d) RQ2 Serial independence forest plot
    r2_labels = {
        "S_10": "Primary (B ≥ 2 at 10 s)",
        "S_km2": "k-means (K = 2, fold)",
        "S_km3": "k-means (K = 3, B-cluster)",
        "S_gmm": "Count GMM (hard, 5D)",
        "S_spatial": "Spatial GMM (hard, 2D)",
        "S_hmm": "4-Snapshot HMM (hard)",
        "S_km2_full": "k-means (K = 2, full-fit)",
        "S_10, econ strata from 1-D GMM": "Primary, 1D-GMM\necon strata",
    }
    ax = fig.add_subplot(gs[:, 2])
    y = np.arange(len(r2))[::-1]
    ax.errorbar(r2.effect_pp, y, xerr=[r2.effect_pp - r2.effect_pp_lo, r2.effect_pp_hi - r2.effect_pp], fmt="none",
                ecolor=C["mute"], capsize=3.5, lw=1.8)
    ax.scatter(r2.effect_pp, y, c=[C["A"] if p < 0.05 else C["grey"] for p in r2.p_perm_strat], s=60, zorder=3)
    for yi, (xv, p) in zip(y, zip(r2.effect_pp, r2.p_perm_strat)):
        ax.annotate(f"p = {p:.3f}", (xv, yi), xytext=(0, 8), textcoords="offset points", ha="center",
                    fontsize=9.5, color=C["mute"])
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.set_yticks(y, [r2_labels.get(l_, l_) for l_ in r2.label], fontsize=10.5)
    ax.set_ylim(-0.6, len(r2) - 0.3)
    ax.set_xlabel("Excess switching (pp)\nred = p < 0.05", fontsize=12)
    ax.set_title("(d) RQ2 Serial independence", fontsize=13.5)

    fig.suptitle("Unsupervised spatial & trajectory setup representations confirm equal payoffs",
                 fontsize=16, fontweight="bold", x=0.01, ha="left")
    save(fig, OUT / "fig_skm.png")


if __name__ == "__main__":
    main()
