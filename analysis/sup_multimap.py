"""
sup_multimap.py — 补充分析（GitHub issue #1 扩展）：跨地图复现（5 张水平双包点主流地图）

入选规则（只看样本量、拓扑与站位时间稳定性，不看胜负）：
  1) legal_maps >= 400
  2) 水平双包点拓扑（非垂直上下两层结构）
  3) 10 秒标签与 15 秒标签 Cohen's κ >= 0.60
输出全库 10 张地图的资格审计表 map_eligibility_audit.csv。

每张入选地图**单独**跑与 Dust2 主分析相同的流程：
  E1  标签时间稳定性：S_10 vs S_15、S_20 的 Cohen's κ
  RQ0 队伍 B 侧重比例的离散程度（CT 回合 ≥ 50 的队伍）
  RQ1 对局 FE 的 LPM + 地图×队伍双向聚类，TOST(±5pp)
  RQ2 序列 × econ2 分层置换 runs 检验（10,000 次），含非中心化与中心化 p 值
  RQ3 按地图分组 10 折 CV，M3 vs M2 的 log-loss 技能分（地图 bootstrap）
  RQ3b 门槛检验（仅当 H3 经 Holm 校正且 bootstrap 拒绝时执行）
  RQ4 下包回合中 T 下 A 的比例 | CT 站位（描述）

每张图内 H1–H3 做 Holm 校正（分别给出基于 |Z| 与中心化 H2 p 值的两套 Holm p）。
输出：results/multimap/
运行：python analysis/sup_multimap.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, sample_flow, MAP_CONFIGS, CLEAN, ROOT, SEED  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402
import rq2_serial as rq2  # noqa: E402
import rq3_predict as r3  # noqa: E402
from plotstyle import plt, C, save  # noqa: E402

OUT = ROOT / "results" / "multimap"
OUT.mkdir(parents=True, exist_ok=True)
MAPS = ["de_dust2", "de_mirage", "de_inferno", "de_ancient", "de_anubis"]
NAME = {
    "de_dust2": "Dust2",
    "de_mirage": "Mirage",
    "de_inferno": "Inferno",
    "de_ancient": "Ancient",
    "de_anubis": "Anubis",
}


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


def map_eligibility_audit(summary_df):
    """审计 clean-v1 全部 10 张地图的纳入/排除条件，导出 map_eligibility_audit.csv。"""
    m = pd.read_parquet(CLEAN / "maps.parquet", columns=["map_uid", "map_name", "legal"])
    rounds = pd.read_parquet(CLEAN / "rounds.parquet", columns=["map_uid", "real_round", "pistol"])
    sum_by_name = summary_df.set_index("map_name") if "map_name" in summary_df.columns else None

    # 预先为 de_nuke 评估垂直拓扑下最优候选 B/下层区域定义的时间稳定性
    nuke_places = {"BombsiteB", "Ramp", "Outside", "Secret"}
    nuke_th = 3

    meta = {
        "de_dust2": ("horizontal", "Frozen primary map; legal_maps>=400, horizontal, kappa>=0.60"),
        "de_mirage": ("horizontal", "Included; legal_maps>=400, horizontal, kappa>=0.60"),
        "de_inferno": ("horizontal", "Included; legal_maps>=400, horizontal, kappa>=0.60"),
        "de_ancient": ("horizontal", "Included; legal_maps>=400, horizontal, kappa>=0.60"),
        "de_anubis": ("horizontal", "Included; legal_maps>=400, horizontal, kappa>=0.60"),
        "de_nuke": ("vertical", "Excluded: vertical two-level topology; BombsiteB has 0% CT at t=10 and candidate B-approach kappa_10v15 < 0.45"),
        "de_overpass": ("horizontal", "Excluded: legal_maps=296 < 400 (rotated out of active pool)"),
        "de_vertigo": ("vertical", "Excluded: legal_maps=172 < 400 and vertical two-level topology"),
        "de_train": ("horizontal", "Excluded: legal_maps=153 < 400 (late pool re-entry; insufficient sample)"),
        "de_cache": ("horizontal", "Excluded: legal_maps=69 < 400 (outside active S-tier pool)"),
    }

    rows = []
    order = MAPS + ["de_nuke", "de_overpass", "de_vertigo", "de_train", "de_cache"]
    for mp in order:
        mm = m[(m.map_name == mp) & m.legal]
        r = rounds[rounds.map_uid.isin(mm.map_uid)].copy()
        pos = ds.dataset(CLEAN / "positions.parquet").to_table(
            filter=(ds.field("map_name") == mp) & (ds.field("side") == "ct") & ds.field("t").isin([10, 15])
        ).to_pandas()
        key = ["map_uid", "real_round"]
        r = r.set_index(key)
        r["has_pos10"] = pos[pos.t == 10].groupby(key).size().reindex(r.index).fillna(0) > 0
        r["alive_10"] = pos[(pos.t == 10) & pos.alive].groupby(key).size().reindex(r.index).fillna(0).astype(int)
        r_np = r[r.has_pos10 & (r.alive_10 >= 4) & (~r.pistol)].copy()

        topo, reason = meta[mp]
        if sum_by_name is not None and mp in sum_by_name.index:
            srow = sum_by_name.loc[mp]
            cand_th = int(srow["threshold"])
            b_share = float(srow["B_share"])
            kap = float(srow["kappa_10v15"])
            included = True
        elif mp == "de_nuke":
            for t in (10, 15):
                a = pos[(pos.t == t) & pos.alive]
                r_np[f"B_{t}"] = a[a.place.isin(nuke_places)].groupby(key).size().reindex(r_np.index).fillna(0).astype(int)
            s10 = (r_np.B_10 >= nuke_th).astype(int)
            s15 = (r_np.B_15 >= nuke_th).astype(int)
            cand_th = nuke_th
            b_share = float(s10.mean())
            kap = float(kappa(s10, s15))
            included = False
        else:
            cand_th = np.nan
            b_share = np.nan
            kap = np.nan
            included = False

        rows.append(dict(
            map_name=mp,
            legal_maps=int(len(mm)),
            non_pistol_rounds=int(len(r_np)),
            topology=topo,
            candidate_threshold=cand_th,
            B_share=b_share,
            kappa_10v15=kap,
            included=included,
            reason=reason,
        ))
    audit = pd.DataFrame(rows)
    audit.to_csv(OUT / "map_eligibility_audit.csv", index=False)
    return audit


def one_map(mp):
    d = load_main(map_name=mp)
    cfg = MAP_CONFIGS[mp]
    row = dict(map=NAME[mp], map_name=mp, b_places=", ".join(sorted(cfg["b_places"])), threshold=cfg["threshold"],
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
    # 每张图内 Holm 校正（分别按非中心化 H2_p 与中心化 H2_p_centered）
    ph = holm([row["H1_p"], row["H2_p"], row["H3_p"]])
    ph_c = holm([row["H1_p"], row["H2_p_centered"], row["H3_p"]])
    row.update(
        H1_p_holm=ph[0],
        H2_p_holm=ph[1],
        H2_holm=ph[1],
        H2_holm_centered=ph_c[1],
        H3_p_holm=ph[2],
    )
    # RQ3b（01 §4 门槛规则：只有 H3 经 Holm 与 bootstrap 拒绝时才做）：越出乎意料的站位是否越容易赢
    row["RQ3b_gate"] = bool(row["LLS_M3vM2_pct"] > 0 and row["H3_p"] < 0.05 and row["H3_p_holm"] < 0.05)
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
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    return row


def _fmt_p(p, digits=3):
    thr = 10 ** (-digits)
    if p < thr:
        return f"<{thr:.{digits}f}"
    return f"={p:.{digits}f}"


def figure(T):
    fig, ax = plt.subplots(1, 3, figsize=(14.4, 5.6))
    y = np.arange(len(T))[::-1]

    # RQ1: Equal payoffs
    ax[0].axvspan(-5, 5, color=C["band"], label="SESOI ±5 pp")
    ax[0].errorbar(T.H1_beta_pp, y, xerr=[T.H1_beta_pp - T.H1_ci_lo, T.H1_ci_hi - T.H1_beta_pp],
                   fmt="none", ecolor=C["mute"], capsize=4, lw=2.0)
    cols_rq1 = [C["ink"] if m == "Dust2" else C["B"] for m in T["map"]]
    ax[0].scatter(T.H1_beta_pp, y, c=cols_rq1, s=85, zorder=3)
    ax[0].scatter([], [], c=C["ink"], s=65, label="Dust2 (primary)")
    ax[0].scatter([], [], c=C["B"], s=65, label="Replication")
    for yi, (x, p_h) in zip(y, zip(T.H1_beta_pp, T.H1_p_holm)):
        ax[0].annotate(f"{x:+.2f} pp (p_H{_fmt_p(p_h, 2)})", (x, yi), xytext=(0, 11), textcoords="offset points",
                       ha="center", fontsize=10.5, color=C["ink"], zorder=4,
                       bbox=dict(facecolor=C["band"], edgecolor="none", alpha=0.9, pad=0.8))
    ax[0].axvline(0, color=C["ink"], lw=0.9, ls=":")
    ax[0].set_xlim(-6.2, 6.6)
    ax[0].set_xticks([-5, -2.5, 0, 2.5, 5])
    ax[0].set_title("RQ1 Equal payoffs", fontsize=15, pad=8)
    ax[0].set_xlabel("Win-rate gap (pp)\nB-heavy − A-heavy", fontsize=12.5)
    ax[0].legend(loc="lower right", fontsize=10, frameon=True, facecolor="white", edgecolor="none")

    # RQ2: Serial independence (symmetric x-axis, Holm-centered significance color)
    ax[1].errorbar(T.H2_effect_pp, y, xerr=[T.H2_effect_pp - T.H2_effect_lo, T.H2_effect_hi - T.H2_effect_pp],
                   fmt="none", ecolor=C["mute"], capsize=4, lw=2.0)
    sig2 = T.H2_holm_centered < 0.05
    ax[1].scatter(T.H2_effect_pp, y, c=[C["A"] if s else C["grey"] for s in sig2], s=85, zorder=3)
    ax[1].scatter([], [], c=C["A"], s=65, label="p_H < 0.05")
    ax[1].scatter([], [], c=C["grey"], s=65, label="n.s.")
    for yi, (x, z, pc, phc) in zip(y, zip(T.H2_effect_pp, T.H2_Z, T.H2_p_centered, T.H2_holm_centered)):
        ha = "left" if x < -1.1 else "center"
        x_txt = max(x, -2.05) if ha == "left" else (-0.85 if yi == 0 else x)
        ax[1].annotate(f"Z={z:.2f}, p_H{_fmt_p(phc)}", (x_txt, yi),
                       xytext=(0, 11), textcoords="offset points", ha=ha, fontsize=10.5, color=C["ink"], zorder=4,
                       bbox=dict(facecolor="white", edgecolor="none", alpha=0.9, pad=0.8))
    ax[1].axvline(0, color=C["ink"], lw=0.9, ls=":")
    ax[1].set_xlim(-2.35, 2.35)
    ax[1].set_xticks([-2, -1, 0, 1, 2])
    ax[1].set_title("RQ2 Serial independence", fontsize=15, pad=8)
    ax[1].set_xlabel("Excess switch rate (pp)\nvs. within-economy null", fontsize=12.5)
    ax[1].legend(loc="lower right", fontsize=10, frameon=True, facecolor="white", edgecolor="none")

    # RQ3: Excess predictability
    ax[2].errorbar(T.LLS_M3vM2_pct, y, xerr=[T.LLS_M3vM2_pct - T.LLS_M3vM2_lo, T.LLS_M3vM2_hi - T.LLS_M3vM2_pct],
                   fmt="none", ecolor=C["mute"], capsize=4, lw=2.0)
    sig3 = (T.LLS_M3vM2_pct > 0) & (T.H3_p_holm < 0.05)
    ax[2].scatter(T.LLS_M3vM2_pct, y, c=[C["T"] if s else C["grey"] for s in sig3], s=85, zorder=3)
    ax[2].scatter([], [], c=C["T"], s=65, label="p_H < 0.05")
    ax[2].scatter([], [], c=C["grey"], s=65, label="n.s.")
    for yi, (x, ph3) in zip(y, zip(T.LLS_M3vM2_pct, T.H3_p_holm)):
        ax[2].annotate(f"{x:+.2f}% (p_H{_fmt_p(ph3)})", (x, yi), xytext=(0, 11), textcoords="offset points",
                       ha="center", fontsize=10.5, color=C["ink"], zorder=4,
                       bbox=dict(facecolor="white", edgecolor="none", alpha=0.9, pad=0.8))
    ax[2].axvline(0, color=C["ink"], lw=0.9, ls=":")
    ax[2].set_xlim(-0.14, 0.48)
    ax[2].set_xticks([-0.1, 0.0, 0.1, 0.2, 0.3, 0.4])
    ax[2].set_title("RQ3 Excess predictability", fontsize=15, pad=8)
    ax[2].set_xlabel("Log-loss skill (%)\nM3 (history) vs. M2 (baseline)", fontsize=12.5)
    ax[2].legend(loc="upper right", fontsize=10, frameon=True, facecolor="white", edgecolor="none")

    for a in ax:
        a.set_yticks(y, [f"{m}\n{r:,} rds" for m, r in zip(T["map"], T.rounds)], fontsize=12.5)
        a.set_ylim(-0.65, len(T) - 0.25)
        a.tick_params(axis="x", labelsize=11.5)
    for a in ax[1:]:
        a.set_yticklabels([])
    fig.suptitle("Cross-map replication across five horizontal S-tier maps (each analysed separately; 95% CIs)",
                 fontsize=16, fontweight="bold", x=0.5, y=0.97, ha="center")
    fig.tight_layout(rect=[0, 0, 1, 0.91], w_pad=2.4)
    fig.savefig(OUT / "fig_multimap.png", facecolor="white", bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot-only", action="store_true", help="Regenerate fig_multimap.png from saved CSV")
    args = ap.parse_args()
    if args.plot_only:
        T = pd.read_csv(OUT / "multimap_summary.csv")
        figure(T)
        return
    rows = [one_map(mp) for mp in MAPS]
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "multimap_summary.csv", index=False)
    audit = map_eligibility_audit(T)
    json.dump({mp: {k: (sorted(v) if isinstance(v, set) else v) for k, v in MAP_CONFIGS[mp].items()} for mp in MAPS},
              open(OUT / "map_configs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    figure(T)
    cols = ["map", "rounds", "maps", "teams", "B_share", "kappa_10v15", "kappa_10v20", "H1_beta_pp", "H1_ci_lo",
            "H1_ci_hi", "H1_tost5_equiv", "H1_p", "H1_p_holm", "H2_Z", "H2_null_mean", "H2_p", "H2_p_eqtail",
            "H2_p_centered", "H2_holm", "H2_holm_centered", "H2_effect_pp", "LLS_M3vM2_pct", "LLS_M3vM2_lo",
            "LLS_M3vM2_hi", "H3_p", "H3_p_holm", "RQ3b_gate", "rq4_shareA_given_Aheavy", "rq4_shareA_given_Bheavy"]
    cols += [c for c in T.columns if c.startswith("RQ3b_") and c != "RQ3b_gate"]
    print(T[cols].round(4).T.to_string())
    print("\n--- map_eligibility_audit.csv ---")
    print(audit.to_string(index=False))


if __name__ == "__main__":
    main()
