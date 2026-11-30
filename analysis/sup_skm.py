"""
sup_skm.py — 补充分析（冻结后追加，GitHub issue #3）：无监督站位表征 S_km（k-means）与 S_gmm（GMM / EM）

用途：检验主结论是否依赖 S_10 的人为阈值（B_10 ≥ 2），并看 59% 的“边界回合”在数据驱动表征下怎么归属。
属于冻结后、看过主结果之后追加的稳健性检查，不进入 H1–H3 的 Holm 族，记录在 results/deviations.md。

特征（只用 10 秒时存活 CT 的位置，不用胜负、不用历史）
--------------------------------------------------
五个区域的人数（issue #3 的划分）：
    A        A 区（TAGNet 映射的 A 区 place）
    Mid      中路（MidDoors、Middle、TopofMid、Suicide、Xbox）
    CT       CT 出生点（CTSpawn、Side）
    B_link   中路通往 B 的连接（BDoors、Hole）
    B_core   B 包点与隧道（BombsiteB、Upper/Lower/OutsideTunnel、TunnelStairs）
B_10 = B_link 中的 BDoors + B_core（Hole 不在 B_10 中），脚本里有断言核对。

表征
----
* S_km2（主）：k-means，K = 2，n_init = 50，种子 7101；B 区（B_link + B_core）中心人数较高的簇 = B 侧重。
* S_km3：K = 3，B 中心最高的簇 = B 侧重，其余合并。
* S_gmm：高斯混合（EM，K = 2，full 协方差，reg_covar = 0.1——人数是离散的，需要正则），
  r_it = P(B 侧重簇 | x_it) 为连续的后验责任度；S_gmm = 1(r_it > 0.5)。
* 拟合方式（issue #3 要求）：**主设定为折内拟合**——与 rq3_predict 相同的按地图分组 10 折，训练折拟合、
  留出折分配；全样本拟合作为对照（k-means/GMM 不用胜负，两者应几乎一致）。
* 可选项：对冻结结束时的人均装备值 ct_eq 做一维 GMM（K = 2），看自动学到的经济分档阈值与硬编码 4,000 的差别。

检验
----
RQ1 主模型（LPM + 对局 FE + 地图×队伍双向聚类，TOST ±5pp）：S_km2 / S_km3 / S_gmm（二元）/ r_it（连续）。
RQ2 主检验（序列 × econ2 分层置换 runs，10,000 次）：S_km2 / S_km3 / S_gmm。
输出：results/supplementary/skm/
运行：python3 analysis/sup_skm.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from sklearn.cluster import KMeans
from sklearn.mixture import GaussianMixture

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, CLEAN, ROOT, SEED, MAP  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402
import rq2_serial as rq2  # noqa: E402
from rq3_predict import group_folds  # noqa: E402
from plotstyle import plt, C, W169, save  # noqa: E402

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
N_INIT, N_FOLDS = 50, 10


def region_counts(d):
    p = ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & (ds.field("side") == "ct") & (ds.field("t") == 10)).to_pandas()
    p = p[p.alive]
    p["region"] = "other"
    for a, places in REGIONS.items():
        p.loc[p.place.isin(places), "region"] = a
    p["b10"] = p.place.isin({"BDoors"} | REGIONS["B_core"])
    key = ["map_uid", "real_round"]
    cnt = p.groupby(key + ["region"]).size().unstack(fill_value=0)
    for a in FEATS + ["other"]:
        if a not in cnt:
            cnt[a] = 0
    cnt["b10"] = p.groupby(key).b10.sum()
    X = d[key].merge(cnt.reset_index(), how="left", on=key).fillna(0)
    assert (X.b10.to_numpy() == d.B_10.to_numpy()).all(), "BDoors + B_core 应等于 data.B_10"
    return X[FEATS].to_numpy(float), X


def b_score(centers):
    return centers[:, B_COLS].sum(1)


def fit_km(F, K):
    km = KMeans(K, n_init=N_INIT, random_state=SEED).fit(F)
    return km, int(np.argmax(b_score(km.cluster_centers_)))


def fit_gmm(F):
    g = GaussianMixture(2, covariance_type="full", reg_covar=0.1, n_init=10, random_state=SEED).fit(F)
    return g, int(np.argmax(b_score(g.means_)))


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe), po


def label_all(d, F, how):
    """how = 'fold'（主）或 'full'。返回 S_km2, S_km3, r_gmm 以及拟合记录。"""
    n = len(d)
    out = {k: np.full(n, np.nan) for k in ("S_km2", "S_km3", "r_gmm")}
    info = []
    splits = [(np.ones(n, bool), np.ones(n, bool))] if how == "full" else \
        [((f := group_folds(d.map_uid.values, N_FOLDS, SEED)) != k, f == k) for k in range(N_FOLDS)]
    for tr, te in splits:
        km2, b2 = fit_km(F[tr], 2)
        km3, b3 = fit_km(F[tr], 3)
        gm, bg = fit_gmm(F[tr])
        out["S_km2"][te] = km2.predict(F[te]) == b2
        out["S_km3"][te] = km3.predict(F[te]) == b3
        out["r_gmm"][te] = gm.predict_proba(F[te])[:, bg]
        info.append(dict(km2_centers=np.round(km2.cluster_centers_[[1 - b2, b2]], 3).tolist(),
                         km3_centers=np.round(km3.cluster_centers_, 3).tolist(), km3_B=b3,
                         gmm_means=np.round(gm.means_[[1 - bg, bg]], 3).tolist(),
                         gmm_weights=np.round(gm.weights_[[1 - bg, bg]], 3).tolist()))
    out["S_km2"], out["S_km3"] = out["S_km2"].astype(int), out["S_km3"].astype(int)
    out["S_gmm"] = (out["r_gmm"] > 0.5).astype(int)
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
    F, Xc = region_counts(d)
    lab, info_fold = label_all(d, F, "fold")
    lab_full, info_full = label_all(d, F, "full")
    for k, v in lab.items():
        d[k] = v
    for k in ("S_km2", "S_km3", "S_gmm"):
        d[k + "_full"] = lab_full[k]
    d["r_gmm_full"] = lab_full["r_gmm"]
    econ_info, d["econ2_gmm"] = econ_gmm(d)
    json.dump(dict(features=FEATS, regions={k: sorted(v) for k, v in REGIONS.items()}, n_init=N_INIT, seed=SEED,
                   folds=N_FOLDS, full_sample=info_full[0], fold_fits=info_fold, econ_gmm=econ_info),
              open(OUT / "skm_definition.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ---- 一致性（描述性，不作为 E1 判定依据）
    # 与 e1 的边界定义一致：B_10 ∈ {1,2} 且至少 1 名存活 CT 在 Mid/CT 区（Hole 属于 TAGNet 的 Mid）
    mid_ct = Xc.Mid.to_numpy() + Xc.CT.to_numpy() + (Xc.B_link.to_numpy() - (Xc.b10 - Xc.B_core).to_numpy())
    bnd = d.B_10.isin([1, 2]).to_numpy() & (mid_ct > 0)
    assert bnd.sum() == 8769, f"边界回合数应与 results/e1 一致（8,769），实际 {bnd.sum()}"
    rows = []
    for c in ["S_km2", "S_km3", "S_gmm", "S_km2_full", "S_km3_full", "S_gmm_full"]:
        k, po = kappa(d.S_10, d[c])
        kb, pob = kappa(d.S_10[bnd], d[c][bnd])
        rows.append(dict(label=c, vs="S_10", agreement=po, kappa=k, B_share=d[c].mean(),
                         boundary_agreement=pob, boundary_kappa=kb))
    for c in ["S_km2", "S_km3", "S_gmm"]:
        k, po = kappa(d[c], d[c + "_full"])
        rows.append(dict(label=c, vs=c + "_full", agreement=po, kappa=k, B_share=d[c].mean()))
    agr = pd.DataFrame(rows)
    agr.to_csv(OUT / "skm_agreement.csv", index=False)
    print(agr.round(4).to_string(index=False))

    b = d[bnd]
    bsum = pd.DataFrame([dict(n_boundary=int(bnd.sum()), share_of_sample=bnd.mean(),
                              S10_B_share=b.S_10.mean(), Skm2_B_share=b.S_km2.mean(), Sgmm_B_share=b.S_gmm.mean(),
                              r_gmm_mean=b.r_gmm.mean(), r_gmm_in_0p3_0p7=((b.r_gmm > 0.3) & (b.r_gmm < 0.7)).mean(),
                              r_gmm_in_0p3_0p7_nonboundary=((d.r_gmm[~bnd] > 0.3) & (d.r_gmm[~bnd] < 0.7)).mean())])
    bsum.to_csv(OUT / "boundary_rounds.csv", index=False)
    print(bsum.round(4).T.to_string())
    pd.crosstab([d.B_10, bnd], d.S_km2, margins=True).to_csv(OUT / "skm_crosstab_B10_boundary_x_Skm2.csv")
    pd.crosstab(d.S_10, d.S_km2, margins=True).to_csv(OUT / "skm_crosstab_S10_x_Skm2.csv")
    pd.crosstab(d.S_3, d.S_km3, margins=True).to_csv(OUT / "skm_crosstab_S3_x_Skm3.csv")

    # ---- RQ1
    specs = [("S_10", "S_10 (primary, reference)"), ("S_km2", "S_km2 k-means K=2 (fold-fitted)"),
             ("S_km3", "S_km3 k-means K=3 merged"), ("S_gmm", "S_gmm GMM hard label"),
             ("r_gmm", "r_gmm GMM responsibility (continuous)"), ("S_km2_full", "S_km2 full-sample fit")]
    r1 = pd.DataFrame([rq1.summarize(rq1.fit_lpm(d, s_col=c), lab_, extra={"S": c}) for c, lab_ in specs])
    r1.to_csv(OUT / "skm_rq1.csv", index=False)
    print(r1[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "tost5_equiv", "n"]].round(4).to_string(index=False))

    # ---- RQ2
    r2 = []
    for c in ["S_10", "S_km2", "S_km3", "S_gmm", "S_km2_full"]:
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
    fig = plt.figure(figsize=W169)
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 1], width_ratios=[1, 1, 1], hspace=0.6, wspace=1.05)
    # (a) 原型中心
    ax = fig.add_subplot(gs[0, 0])
    cen = np.array(info["km2_centers"])
    x = np.arange(len(FEATS))
    ax.bar(x - 0.2, cen[0], 0.4, color=C["A"], label="A-heavy prototype")
    ax.bar(x + 0.2, cen[1], 0.4, color=C["B"], label="B-heavy prototype")
    ax.set_xticks(x, ["A", "Mid", "CT", "B\nlink", "B\ncore"], fontsize=12)
    ax.set_ylabel("CTs at 10 s")
    ax.set_title("k-means (K=2) centres", fontsize=15)
    ax.legend(fontsize=10, frameon=False, loc="upper right")
    # (b) 边界回合的 GMM 责任度
    ax = fig.add_subplot(gs[1, 0])
    bins = np.linspace(0, 1, 21)
    ax.hist(d.r_gmm[~bnd], bins=bins, color=C["grey"], alpha=0.8, label="clear rounds")
    ax.hist(d.r_gmm[bnd], bins=bins, color=C["T"], alpha=0.75, label=f"boundary rounds ({bnd.mean():.0%})")
    ax.set_xlabel("GMM P(B-heavy | x)")
    ax.set_ylabel("rounds")
    ax.set_title("Soft labels on boundary rounds", fontsize=15)
    ax.legend(fontsize=10, frameon=False, loc="upper center")
    # (c) RQ1
    ax = fig.add_subplot(gs[:, 1])
    y = np.arange(len(r1))[::-1]
    ax.axvspan(-5, 5, color=C["band"])
    ax.errorbar(r1.beta_pp, y, xerr=[r1.beta_pp - r1.ci95_lo, r1.ci95_hi - r1.beta_pp], fmt="none",
                ecolor=C["mute"], capsize=4, lw=2)
    ax.scatter(r1.beta_pp, y, c=[C["ink"]] + [C["B"]] * (len(r1) - 1), s=70, zorder=3)
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.set_yticks(y, ["S_10 (primary)", "k-means K=2", "k-means K=3", "GMM hard", "GMM soft r", "k-means full fit"],
                  fontsize=13)
    ax.set_xlim(-6, 6)
    ax.set_xlabel("Win-rate gap (pp)\ngreen = ±5 pp band")
    ax.set_title("RQ1 Equal payoffs", fontsize=15)
    # (d) RQ2
    ax = fig.add_subplot(gs[:, 2])
    y = np.arange(len(r2))[::-1]
    ax.errorbar(r2.effect_pp, y, xerr=[r2.effect_pp - r2.effect_pp_lo, r2.effect_pp_hi - r2.effect_pp], fmt="none",
                ecolor=C["mute"], capsize=4, lw=2)
    ax.scatter(r2.effect_pp, y, c=[C["A"] if p < 0.05 else C["grey"] for p in r2.p_perm_strat], s=70, zorder=3)
    for yi, (xv, p) in zip(y, zip(r2.effect_pp, r2.p_perm_strat)):
        ax.annotate(f"p = {p:.3f}", (xv, yi), xytext=(0, 9), textcoords="offset points", ha="center",
                    fontsize=11, color=C["mute"])
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.set_yticks(y, ["S_10 (primary)", "k-means K=2", "k-means K=3", "GMM hard", "k-means full fit",
                      "S_10, GMM econ\nstrata"], fontsize=13)
    ax.set_ylim(-0.6, len(r2) - 0.3)
    ax.set_xlabel("Excess switching (pp)\nred = p < 0.05")
    ax.set_title("RQ2 Serial independence", fontsize=15)
    fig.suptitle("Is the result an artefact of the B ≥ 2 threshold? Unsupervised setup labels",
                 fontsize=18, fontweight="bold", x=0.01, ha="left")
    save(fig, OUT / "fig_skm.png")


if __name__ == "__main__":
    main()
