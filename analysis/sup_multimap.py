"""
sup_multimap.py — 补充分析（冻结后追加，GitHub issue #1）：跨地图复现（Dust2 / Mirage / Inferno）

每张地图**单独**跑与 Dust2 主分析相同的流程，不把不同地图混进同一个回归（各图“B 侧重”的含义不同）：
  E1  标签时间稳定性：S_10 vs S_15、S_20 的 Cohen's κ
  RQ0 队伍 B 侧重比例的离散程度（CT 回合 ≥ 50 的队伍）
  RQ1 对局 FE 的 LPM + 地图×队伍双向聚类，TOST(±5pp)
  RQ2 序列 × econ2 分层置换 runs 检验（10,000 次）
  RQ3 按地图分组 10 折 CV，M3 vs M2 的 log-loss 技能分（地图 bootstrap）
  RQ4 下包回合中 T 下 A 的比例 | CT 站位（描述）

各图的站位定义见 data.MAP_CONFIGS，选择规则（只看站位分布与时间稳定性，不看胜负）：
  在地理上合理的 B 区 place 集合中，选 10 秒标签与 15 秒标签 κ ≥ 0.6、且 B 侧重比例最接近 50% 的阈值。
跨地图不做 Holm 合并；每张图内 H1–H3 按主分析同样做 Holm。
输出：results/multimap/
运行：python3 analysis/sup_multimap.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, sample_flow, MAP_CONFIGS, ROOT, SEED  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402
import rq2_serial as rq2  # noqa: E402
import rq3_predict as r3  # noqa: E402
from plotstyle import plt, C, W169, save  # noqa: E402

OUT = ROOT / "results" / "multimap"
OUT.mkdir(parents=True, exist_ok=True)
MAPS = ["de_dust2", "de_mirage", "de_inferno"]
NAME = {"de_dust2": "Dust2", "de_mirage": "Mirage", "de_inferno": "Inferno"}


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe)


def holm(p):
    p = np.asarray(p, float)
    o = np.argsort(p)
    adj = np.empty_like(p)
    run = 0
    for i, j in enumerate(o):
        run = max(run, (len(p) - i) * p[j])
        adj[j] = min(1, run)
    return adj


def one_map(mp):
    d = load_main(map_name=mp)
    cfg = MAP_CONFIGS[mp]
    row = dict(map=NAME[mp], b_places=", ".join(sorted(cfg["b_places"])), threshold=cfg["threshold"],
               rounds=len(d), maps=d.map_uid.nunique(), teams=d.ct_slug.nunique(), halves=d.half_id.nunique(),
               B_share=d.S_10.mean(), ct_win=d.Y.mean(),
               kappa_10v15=kappa(d.S_10, d.S_15), kappa_10v20=kappa(d.S_10, d.S_20))
    row.update({f"flow_{k}": v for k, v in sample_flow(map_name=mp).items()})
    # RQ0
    t = d.groupby("ct_slug").S_10.agg(["mean", "size"])
    t = t[t["size"] >= 50]
    row.update(rq0_teams_ge50=len(t), rq0_share_min=t["mean"].min(), rq0_share_max=t["mean"].max(),
               rq0_share_sd=t["mean"].std())
    # RQ1
    s1 = rq1.summarize(rq1.fit_lpm(d), "primary")
    row.update(H1_beta_pp=s1["beta_pp"], H1_ci_lo=s1["ci95_lo"], H1_ci_hi=s1["ci95_hi"], H1_p=s1["p"],
               H1_tost5_p=s1["tost5_p"], H1_tost5_equiv=s1["tost5_equiv"], H1_df=s1["df_t"])
    # RQ2
    h2 = rq2.run_h2(d, label=mp)
    row.update(H2_Z=h2["Z"], H2_p=h2["p_perm_strat"], H2_p_eqtail=h2["p_perm_strat_eqtail"],
               H2_p_centered=h2["p_perm_strat_centered"], H2_null_mean=h2["Znull_strat_mean"],
               H2_p_unstrat=h2["p_perm_unstrat"], H2_effect_pp=h2["effect_pp"],
               H2_effect_lo=h2["effect_pp_lo"], H2_effect_hi=h2["effect_pp_hi"], H2_seq=h2["n_seq"])
    # RQ3
    d["n_prev"], d["s_prev"] = r3.running_counts(d)
    P, meta = r3.run_cv(d, "map_uid", f"{mp}_map_10fold", verbose=False)
    y, g = d.S_10.values, d.map_uid.values
    L = {m: r3.ll_vec(y, P[m]) for m in P}
    for i, (ref, new) in enumerate([("M0", "M1"), ("M1", "M2"), ("M2", "M3")]):
        est, lo, hi, p, _ = r3.boot_skill(L[ref], L[new], g, SEED + i)
        row.update({f"LLS_{new}v{ref}_pct": 100 * est, f"LLS_{new}v{ref}_lo": 100 * lo,
                    f"LLS_{new}v{ref}_hi": 100 * hi, f"LLS_{new}v{ref}_p": p})
    row["H3_p"] = row["LLS_M3vM2_p"]
    # RQ3b（01 §4 的门槛规则：只有 H3 被拒绝时才做）：越出乎意料的站位是否越容易赢
    row["RQ3b_gate"] = bool(row["LLS_M3vM2_pct"] > 0 and row["H3_p"] < 0.05)
    if row["RQ3b_gate"]:
        p3 = P["M3"]
        dd = d.assign(u=-np.log(np.where(y == 1, p3, 1 - p3)), y1=d.Y_lag1.fillna(0), y1m=d.Y_lag1.isna().astype(int))
        sb = rq1.summarize(rq1.fit_lpm(dd, s_col="u", covs=["S_10", "y1", "y1m"] + rq1.COVS), "RQ3b")
        row.update(RQ3b_gamma_pp_per_nat=sb["beta_pp"], RQ3b_lo=sb["ci95_lo"], RQ3b_hi=sb["ci95_hi"], RQ3b_p=sb["p"],
                   RQ3b_u_sd=float(dd.u.std()))
    # RQ4（描述）
    pl = d[d.plant_site.isin(["A", "B"])]
    a = pl.groupby("S_10").plant_site.apply(lambda s: (s == "A").mean())
    X = sm.add_constant(pl[["S_10"]].astype(float))
    f = sm.Logit((pl.plant_site == "A").astype(float).values, X).fit(
        disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(pl.map_uid)[0]})
    row.update(rq4_planted=len(pl), rq4_shareA_given_Aheavy=a.get(0, np.nan), rq4_shareA_given_Bheavy=a.get(1, np.nan),
               rq4_logit_b=f.params["S_10"], rq4_logit_p=f.pvalues["S_10"])
    ph = holm([row["H1_p"], row["H2_p"], row["H3_p"]])
    row.update(H1_p_holm=ph[0], H2_p_holm=ph[1], H3_p_holm=ph[2])
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    return row


def figure(T):
    fig, ax = plt.subplots(1, 3, figsize=W169)
    y = np.arange(len(T))[::-1]
    cols = [C["ink"]] + [C["B"]] * (len(T) - 1)
    # RQ1
    ax[0].axvspan(-5, 5, color=C["band"], label="SESOI ±5 pp")
    ax[0].errorbar(T.H1_beta_pp, y, xerr=[T.H1_beta_pp - T.H1_ci_lo, T.H1_ci_hi - T.H1_beta_pp],
                   fmt="none", ecolor=C["mute"], capsize=5, lw=2)
    ax[0].scatter(T.H1_beta_pp, y, c=cols, s=90, zorder=3)
    ax[0].axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax[0].set_xlim(-6, 6)
    ax[0].set_title("RQ1 Equal payoffs", fontsize=16)
    ax[0].set_xlabel("Win-rate gap (pp)\nB-heavy − A-heavy")
    ax[0].legend(loc="lower left", fontsize=12, frameon=True, facecolor="white", edgecolor="none")
    # RQ2
    ax[1].errorbar(T.H2_effect_pp, y, xerr=[T.H2_effect_pp - T.H2_effect_lo, T.H2_effect_hi - T.H2_effect_pp],
                   fmt="none", ecolor=C["mute"], capsize=5, lw=2)
    ax[1].scatter(T.H2_effect_pp, y, c=[C["A"] if p < 0.05 else C["grey"] for p in T.H2_p], s=90, zorder=3)
    for yi, (x, z, p) in zip(y, zip(T.H2_effect_pp, T.H2_Z, T.H2_p)):
        ax[1].annotate(f"Z = {z:.2f}, p = {p:.3f}", (x, yi), xytext=(0, 12), textcoords="offset points",
                       ha="center", fontsize=12, color=C["mute"])
    ax[1].axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax[1].set_title("RQ2 Serial independence", fontsize=16)
    ax[1].set_xlabel("Excess switch rate (pp)\nvs. within-economy null")
    # RQ3
    ax[2].errorbar(T.LLS_M3vM2_pct, y, xerr=[T.LLS_M3vM2_pct - T.LLS_M3vM2_lo, T.LLS_M3vM2_hi - T.LLS_M3vM2_pct],
                   fmt="none", ecolor=C["mute"], capsize=5, lw=2)
    ax[2].scatter(T.LLS_M3vM2_pct, y, c=C["T"], s=90, zorder=3)
    ax[2].axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax[2].set_title("RQ3 Excess predictability", fontsize=16)
    ax[2].set_xlabel("Log-loss skill (%)\nhistory model M3 vs. baseline M2")
    for a in ax:
        a.set_yticks(y, [f"{m}\n{r:,} rounds" for m, r in zip(T["map"], T.rounds)])
        a.set_ylim(-0.6, len(T) - 0.3)
    for a in ax[1:]:
        a.set_yticklabels([])
    fig.suptitle("Replication on three maps (each map analysed separately; 95% intervals)",
                 fontsize=18, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(w_pad=3)
    save(fig, OUT / "fig_multimap.png")


def main():
    rows = [one_map(mp) for mp in MAPS]
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "multimap_summary.csv", index=False)
    json.dump({mp: {k: (sorted(v) if isinstance(v, set) else v) for k, v in MAP_CONFIGS[mp].items()} for mp in MAPS},
              open(OUT / "map_configs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    figure(T)
    cols = ["map", "rounds", "maps", "teams", "B_share", "kappa_10v15", "kappa_10v20", "H1_beta_pp", "H1_ci_lo",
            "H1_ci_hi", "H1_tost5_equiv", "H1_p_holm", "H2_Z", "H2_null_mean", "H2_p", "H2_p_eqtail", "H2_p_centered",
            "H2_p_holm", "H2_effect_pp", "LLS_M3vM2_pct", "LLS_M3vM2_lo", "LLS_M3vM2_hi", "H3_p", "H3_p_holm",
            "RQ3b_gate", "rq4_shareA_given_Aheavy", "rq4_shareA_given_Bheavy"]
    cols += [c for c in T.columns if c.startswith("RQ3b_") and c != "RQ3b_gate"]
    print(T[cols].round(4).T.to_string())


if __name__ == "__main__":
    main()
