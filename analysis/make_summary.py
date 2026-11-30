"""
make_summary.py — 汇总关键数字 + 生成报告/网页用的补充图

输出
  results/summary/key_numbers.json   所有报告引用的关键数字（Holm 校正在这里做）
  results/summary/fig_sample_flow.png
  results/summary/fig_setup_examples.png   A 侧重 / B 侧重 示例（10 秒 CT 位置，Dust2 底图=全部 CT 位置密度）
  results/summary/fig_overview.png         三个主假设一图总览
  results/summary/web_data.json            网页用数据（队伍比例、回合查看器样本、表格）
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, sample_flow, CLEAN, ROOT, SEED  # noqa: E402

RES = ROOT / "results"
OUT = RES / "summary"
OUT.mkdir(parents=True, exist_ok=True)

from plotstyle import plt, C as PC, W169, W169_HALF, save  # noqa: E402
C_A, C_B, C_GREY = "#C0504D", "#1F4E79", "#9AA5B1"


def clean(o):
    """NaN/inf → None，保证输出是合法 JSON。"""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def holm(ps):
    ps = np.asarray(ps, float)
    order = np.argsort(ps)
    adj = np.empty_like(ps)
    run = 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[k]))
        adj[k] = run
    return adj


def key_numbers(d):
    r1 = pd.read_csv(RES / "rq1/rq1_primary.csv").iloc[0]
    r1rob = pd.read_csv(RES / "rq1/rq1_robustness.csv")
    r0 = pd.read_csv(RES / "rq1/rq0_random_intercept.csv").iloc[0]
    h2 = pd.read_csv(RES / "rq2/h2_primary.csv", index_col=0)["value"]
    h2rob = pd.read_csv(RES / "rq2/h2_robustness.csv")
    e = pd.read_csv(RES / "rq2/rq2e_tagnet_compare.csv", index_col=0)["value"]
    b = json.load(open(RES / "rq2/rq2b_permutation.json", encoding="utf-8"))
    mc = pd.read_csv(RES / "rq3/model_comparison.csv")
    mm = pd.read_csv(RES / "rq3/model_metrics.csv")
    kap = pd.read_csv(RES / "e1/kappa_stability.csv")
    t1 = pd.read_csv(RES / "calibration/type1_summary.csv")
    p1pc = pd.read_csv(RES / "calibration/rq1_power_curve.csv")
    h3 = mc[(mc.cv == "map_10fold") & (mc.comparison == "M3 vs M2")].iloc[0]
    p_raw = [float(r1.p), float(h2["p_perm_strat"]), float(h3.p_one_sided_boot)]
    p_holm = holm(p_raw)
    f = lambda x: round(float(x), 4)
    k = {
        "sample_flow": sample_flow(),
        "main": {"rounds": len(d), "maps": int(d.map_uid.nunique()), "teams": int(d.ct_slug.nunique()),
                 "halves": int(d.half_id.nunique()), "events": int(d.event_id.nunique()),
                 "A_weighted": int((d.S_10 == 0).sum()), "B_weighted": int((d.S_10 == 1).sum()),
                 "ct_win_rate": f(d.Y.mean()), "seq": int(d[d.seq_len >= 2].seq_id.nunique()),
                 "transitions": int(((d.seq_len >= 2) & (d.seq_pos > 0)).sum())},
        "H1": {"beta_pp": f(r1.beta_pp), "ci95": [f(r1.ci95_lo), f(r1.ci95_hi)], "ci90": [f(r1.ci90_lo), f(r1.ci90_hi)],
               "p": f(r1.p), "p_holm": f(p_holm[0]), "tost5_p": float(r1.tost5_p), "tost5_equiv": bool(r1.tost5_equiv),
               "wcb_p": f(r1.wcr_p), "n": int(r1.n), "mde80_calibrated_pp": f(100 * p1pc.MDE80_2way_tG.iloc[0])},
        "H2": {"Z": f(h2["Z"]), "p": f(h2["p_perm_strat"]), "p_eqtail": f(h2["p_perm_strat_eqtail"]),
               "p_centered": f(h2["p_perm_strat_centered"]), "p_holm": f(p_holm[1]), "switch_obs": f(h2["switch_rate_obs"]), "switch_null": f(h2["switch_rate_null_strat_analytic"]),
               "effect_pp": f(h2["effect_pp"]), "effect_ci": [f(h2["effect_pp_lo"]), f(h2["effect_pp_hi"])]},
        "H3": {"LLS_pct": f(100 * h3.LLS), "ci_pct": [f(100 * h3.LLS_lo95), f(100 * h3.LLS_hi95)],
               "p": f(h3.p_one_sided_boot), "p_holm": f(p_holm[2])},
        "RQ0": {"sigma_team": f(r0.sigma), "sigma_ci": [f(r0.sigma_ci_lo), f(r0.sigma_ci_hi)], "lrt_p": float(r0.lrt_p)},
        "RQ1_robustness": r1rob[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "n"]].round(3).to_dict("records"),
        "RQ2_robustness": h2rob[["label", "Z", "p_perm_strat", "effect_pp", "effect_pp_lo", "effect_pp_hi"]].round(4).to_dict("records"),
        "RQ2b": b,
        "RQ2e": {"chi2": f(e["chi2"]), "V": f(e["cramers_V"]), "P_B_after_loss": f(e["P_B_after_ctloss"]),
                 "P_B_after_win": f(e["P_B_after_ctwin"]), "OR_adj": f(e["logit_OR"]),
                 "OR_ci": [f(e["logit_OR_lo"]), f(e["logit_OR_hi"])], "p_adj": f(e["logit_p"])},
        "RQ3_models": mm.round(4).to_dict("records"),
        "RQ3_comparisons": mc.round(5).to_dict("records"),
        "E1_kappa": kap.round(4).to_dict("records"),
        "E2_type1": t1.round(4).to_dict("records"),
        "holm_family": {"p_raw": [round(x, 4) for x in p_raw], "p_holm": [round(float(x), 4) for x in p_holm]},
    }
    txt = (RES / "rq3/rq3b_rq4_results.txt").read_text(encoding="utf-8")
    k["RQ4_text"] = txt
    return k


def fig_sample_flow(k):
    fl = k["sample_flow"]
    labels = ["All Dust2 rounds", "Valid score", "Positions at 10 s", "≥ 4 CTs alive", "Drop pistol rounds\n(main sample)"]
    vals = list(fl.values())
    fig, ax = plt.subplots(figsize=(13.33, 4.5))
    ax.barh(labels[::-1], vals[::-1], color=[PC["B"]] + [PC["light"]] * 4)
    for i, v in enumerate(vals[::-1]):
        ax.text(v + 150, i, f"{v:,}", va="center", fontsize=14)
    ax.set_xlim(0, max(vals) * 1.15)
    ax.set_xlabel("Rounds")
    ax.set_title(f"Sample: {k['main']['maps']} maps · {k['main']['teams']} teams · {k['main']['seq']:,} sequences · "
                 f"{k['main']['transitions']:,} transitions", fontsize=16)
    fig.tight_layout(); save(fig, OUT / "fig_sample_flow.png")


def ct_positions():
    return ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == "de_dust2") & (ds.field("side") == "ct") & (ds.field("t") == 10)
    ).to_pandas()[["map_uid", "real_round", "X", "Y", "place", "alive"]]


LABEL_PLACES = {"LongA", "BombsiteA", "ShortStairs", "Catwalk", "MidDoors", "BombsiteB", "BDoors", "LowerTunnel",
                "CTSpawn", "UnderA", "Hole", "UpperTunnel"}


def fig_setups(d, pos):
    """A 侧重 / B 侧重各三个真实回合，底图为官方 Dust2 小地图。"""
    from plotstyle import draw_radar, radar_xy
    rng = np.random.default_rng(SEED)
    fig, axes = plt.subplots(1, 2, figsize=(13.33, 6.0))
    for ax, s, name, col in [(axes[0], 0, "A-heavy (≤ 1 CT in B area)", PC["A"]),
                             (axes[1], 1, "B-heavy (≥ 2 CTs in B area)", PC["B"])]:
        draw_radar(ax, crop=(30, 1000, 15, 760))
        ids = d[(d.S_10 == s) & (d.alive_10 == 5)].sample(3, random_state=int(rng.integers(1e6)))
        for j, (_, row) in enumerate(ids.iterrows()):
            q = pos[(pos.map_uid == row.map_uid) & (pos.real_round == row.real_round) & pos.alive]
            x, y = radar_xy(q.X.values, q.Y.values)
            ax.scatter(x, y, s=150, color=col, edgecolor="white", lw=1.8, marker="osD"[j], zorder=3,
                       label=f"{row.ct_slug}, round {row.real_round}")
        ax.set_title(name, color=col, fontsize=17)
        ax.legend(loc="lower left", fontsize=11, framealpha=0.9)
    fig.suptitle("CT positions 10 s after freeze time (official Dust2 overview)", fontsize=17,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "fig_setup_examples.png")


def fig_label_example(d, pos):
    """幻灯片用的标签示例：一个 B 侧重回合，B 区内的 CT 用蓝色、其余用灰色（不取自人工核验样本）。"""
    from plotstyle import draw_radar, radar_xy
    from data import B_PLACES
    key = RES / "e1_answer_key_DO_NOT_OPEN" / "answer_key.csv"
    used = set()
    if key.exists():
        kk = pd.read_csv(key); used = set(zip(kk.map_uid, kk.real_round))
    cand = d[(d.S_10 == 1) & (d.B_10 == 2) & (d.alive_10 == 5)]
    cand = cand[[(m_, r_) not in used for m_, r_ in zip(cand.map_uid, cand.real_round)]]
    row = cand.sample(1, random_state=SEED).iloc[0]
    q = pos[(pos.map_uid == row.map_uid) & (pos.real_round == row.real_round) & pos.alive]
    inB = q.place.isin(B_PLACES).values
    fig, ax = plt.subplots(figsize=(7, 7.3))
    draw_radar(ax, crop=(30, 1000, 15, 1010))
    x, y = radar_xy(q.X.values, q.Y.values)
    ax.scatter(x[~inB], y[~inB], s=160, c=PC["grey"], edgecolors="white", linewidths=1.8, zorder=3, label="other CTs")
    ax.scatter(x[inB], y[inB], s=160, c=PC["B"], edgecolors="white", linewidths=1.8, zorder=4,
               label=f"CTs in the B area ({int(inB.sum())})")
    ax.set_title(f"{row.ct_slug}, round {row.real_round}: B area = {int(inB.sum())} → B-heavy", fontsize=15)
    ax.legend(loc="lower left", fontsize=12, framealpha=0.9)
    fig.tight_layout(); save(fig, OUT / "fig_label_example.png")


def fig_overview(k):
    h1, h2, h3 = k["H1"], k["H2"], k["H3"]
    fig, axes = plt.subplots(1, 3, figsize=W169)
    ax = axes[0]
    ax.axvspan(-5, 5, color=PC["band"])
    ax.errorbar([h1["beta_pp"]], [0], xerr=[[h1["beta_pp"] - h1["ci95"][0]], [h1["ci95"][1] - h1["beta_pp"]]],
                fmt="o", color=PC["B"], capsize=8, ms=12, lw=3)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-8, 8); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.6, "green = ±5 pp equivalence band", ha="center", fontsize=12, color=PC["ok"])
    ax.set_title(f"Equal payoffs?  Yes\ngap {h1['beta_pp']:+.2f} pp, Holm p = {h1['p_holm']:.2f}", fontsize=16)
    ax.set_xlabel("Win-rate gap, B-heavy − A-heavy (pp)")
    ax = axes[1]
    lo, hi = h2["effect_ci"]
    ax.axvspan(-1.6, 1.6, color="#EFEFEF")
    ax.errorbar([h2["effect_pp"]], [0], xerr=[[h2["effect_pp"] - lo], [hi - h2["effect_pp"]]], fmt="o", color=PC["A"],
                capsize=8, ms=12, lw=3)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-4, 4); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.6, "grey = detectable with 80% power", ha="center", fontsize=12, color=PC["mute"])
    ax.set_title(f"Serially independent?  Nearly\nexcess switching {h2['effect_pp']:+.2f} pp, Holm p = {h2['p_holm']:.2f}",
                 fontsize=16)
    ax.set_xlabel("Observed − expected switch rate (pp)")
    ax = axes[2]
    m = {r["comparison"]: r for r in k["RQ3_comparisons"] if r["cv"] == "map_10fold"}
    rows = [("team habit", m["M1 vs M0"], PC["grey"]), ("+ economy &\nthis-map tendency", m["M2 vs M1"], PC["grey"]),
            ("+ recent history\n(tested)", m["M3 vs M2"], PC["T"])]
    for i, (lab, r, c) in enumerate(rows):
        y = 2 - i
        ax.errorbar([100 * r["LLS"]], [y], xerr=[[100 * (r["LLS"] - r["LLS_lo95"])], [100 * (r["LLS_hi95"] - r["LLS"])]],
                    fmt="o", color=c, capsize=6, ms=10, lw=2.5)
    ax.set_yticks([2, 1, 0], [r[0] for r in rows], fontsize=13)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-0.3, 1.5); ax.set_ylim(-0.6, 2.6)
    ax.set_title(f"Exploitable from history?  No\nskill {h3['LLS_pct']:.3f}%, Holm p = {h3['p_holm']:.2f}", fontsize=16)
    ax.set_xlabel("Log-loss skill (%)")
    fig.suptitle("All three minimax predictions survive on 763 professional Dust2 maps", fontsize=18,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "fig_overview.png")


def fig_rq2e(k, d):
    """高光图 (a)：TAGNet 报告的“上一回合胜负 → 站位”关联，控制经济后消失。"""
    e = k["RQ2e"]
    dd = d[d.Y_lag1.notna()]
    by = dd.groupby(["econ2", "Y_lag1"]).S_10.mean().unstack()
    fig, axs = plt.subplots(1, 2, figsize=W169, gridspec_kw={"width_ratios": [1, 1.3]})
    ax = axs[0]
    v = [e["P_B_after_loss"], e["P_B_after_win"]]
    ax.bar([0, 1], [100 * x for x in v], color=[PC["grey"], PC["B"]], width=0.6)
    for i, x in enumerate(v):
        ax.text(i, 100 * x + 1, f"{100*x:.1f}%", ha="center", fontsize=16, fontweight="bold")
    ax.set_xticks([0, 1], ["after CT loss", "after CT win"])
    ax.set_ylim(0, 60); ax.set_ylabel("B-heavy share (%)")
    ax.set_title(f"Raw: looks history-driven\nχ² = {e['chi2']:.1f}, p < 10⁻¹²", fontsize=16)
    ax = axs[1]
    import statsmodels.api as sm
    g = pd.factorize(dd.map_uid)[0]
    specs = [("No controls", ["Y_lag1"]), ("+ CT & T equipment", ["Y_lag1", "ct_eq_z", "t_eq_z"]),
             ("+ equipment & score\n(TAGNet re-test)", ["Y_lag1", "ct_eq_z", "t_eq_z", "score_diff"])]
    for i, (lab, cols) in enumerate(specs):
        m = sm.Logit(dd.S_10.astype(float), sm.add_constant(dd[cols].astype(float))).fit(
            disp=0, cov_type="cluster", cov_kwds={"groups": g})
        orr, (lo, hi) = np.exp(m.params["Y_lag1"]), np.exp(m.conf_int().loc["Y_lag1"])
        y = 2 - i
        ax.errorbar([orr], [y], xerr=[[orr - lo], [hi - orr]], fmt="o", ms=12, capsize=7, lw=3,
                    color=PC["B"] if i == 0 else PC["ok"])
        ax.text(hi + 0.02, y, f"OR {orr:.2f}  (p = {m.pvalues['Y_lag1']:.1g})", va="center", fontsize=14)
    ax.axvline(1, color=PC["ink"], ls=":", lw=1)
    ax.set_yticks([2, 1, 0], [s_[0] for s_ in specs], fontsize=14)
    ax.set_ylim(-0.6, 2.6); ax.set_xlim(0.85, 1.75)
    ax.set_xlabel("Odds ratio of B-heavy, after win vs. after loss (95% CI)")
    ax.set_title("Controlling for the economy removes it", fontsize=16)
    fig.suptitle("The 'history effect' reported by TAGNet is economy confounding", fontsize=18,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "fig_rq2e_confounding.png")


def fig_rq4(k, d):
    """高光图 (b)：T 方响应的是 CT 当回合的实际站位，而不是可从历史预测的部分。"""
    q = pd.read_csv(RES / "rq3/rq4_quintiles.csv")
    if "pB.1" in q.columns:                       # 第一列是分位编号（同名 pB），真正的平均预测概率在 pB.1
        q["pB"] = q["pB.1"]
    txt = k["RQ4_text"]
    import re
    p_pred = float(re.search(r"pB\(M3 OOF\): pB: b=[-\d.]+ \(SE [\d.]+, p=([\d.]+)\)", txt).group(1))
    pl = d[d.plant_site.isin(["A", "B"])]
    shareA = pl.groupby("S_10").plant_site.apply(lambda s_: (s_ == "A").mean())
    fig, axs = plt.subplots(1, 2, figsize=W169, gridspec_kw={"width_ratios": [1.4, 1]})
    ax = axs[0]
    ax.bar(np.arange(len(q)), 100 * q.share_A, color=PC["T"], width=0.6)
    for i, r in q.iterrows():
        ax.text(i, 100 * r.share_A + 0.6, f"{100*r.share_A:.0f}%", ha="center", fontsize=14)
    ax.set_xticks(np.arange(len(q)), [f"{100*v:.0f}%" for v in q.pB])
    ax.set_xlabel("Pre-round predicted P(CT B-heavy), by quintile")
    ax.set_ylabel("T plants at A (%)"); ax.set_ylim(40, 65)
    ax.set_title(f"T does not exploit the predictable part\n(p = {p_pred:.2f})", fontsize=16)
    ax = axs[1]
    ax.bar([0, 1], [100 * shareA[0], 100 * shareA[1]], color=[PC["A"], PC["B"]], width=0.6)
    for i, v in enumerate([shareA[0], shareA[1]]):
        ax.text(i, 100 * v + 0.6, f"{100*v:.1f}%", ha="center", fontsize=16, fontweight="bold")
    ax.set_xticks([0, 1], ["CT actually A-heavy", "CT actually B-heavy"])
    ax.set_ylim(40, 65)
    ax.set_title("…but reacts to the setup it sees\n(p < 10⁻⁴)", fontsize=16)
    fig.suptitle("Do terrorists exploit CT predictability? Only in-round reaction (planted rounds, n = "
                 f"{len(pl):,})", fontsize=17, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "fig_rq4_response.png")


def web_data(d, pos, k):
    teams = pd.read_csv(RES / "rq1/rq0_team_shares.csv")
    # 回合查看器：每队最多 12 回合，固定种子
    pick = d[d.alive_10 >= 4].groupby("ct_slug", group_keys=False).apply(
        lambda g: g.sample(min(len(g), 12), random_state=SEED))
    pos = pos[pos.alive]
    pp = pos.merge(pick[["map_uid", "real_round"]], on=["map_uid", "real_round"])
    pts = {f"{u}|{r}": g[["X", "Y", "place"]].round(0).values.tolist() for (u, r), g in pp.groupby(["map_uid", "real_round"])}
    rounds = pick[["map_uid", "real_round", "ct_slug", "t_slug", "year", "event_id", "S_10", "B_10", "Y", "ct_eq", "t_eq",
                   "score_diff", "plant_site"]].copy()
    rounds["plant_site"] = rounds.plant_site.fillna("")
    rounds["key"] = rounds.map_uid + "|" + rounds.real_round.astype(str)
    # 网页底图改用官方小地图（assets/radar），不再内嵌位置点云
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[(pc.map_name == "de_dust2") & (pc.n > 2000)][["place", "X", "Y"]].round(0).values.tolist()
    by_year = d.groupby("year").agg(rounds=("Y", "size"), maps=("map_uid", "nunique"), B_share=("S_10", "mean"),
                                    ct_win=("Y", "mean")).round(3).reset_index().to_dict("records")
    b10 = d.B_10.clip(upper=4).value_counts().sort_index().to_dict()
    null = np.load(RES / "rq2/h2_null_strat.npy")
    cnt, edges = np.histogram(null, bins=48)
    q = pd.read_csv(RES / "rq3/rq4_quintiles.csv")
    if "pB.1" in q.columns:                       # 第一列是分位编号（同名 pB），真正的平均预测概率在 pB.1
        q["pB"] = q["pB.1"]
    q.columns = ["q", "pB", "share_A", "n"]
    dev_rows = []
    for line in (RES / "deviations.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| 20"):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if len(cells) >= 5:
                dev_rows.append(cells[:5])
    t2 = pd.read_csv(RES / "calibration/type1_summary.csv")
    return {"null_hist": {"counts": cnt.tolist(), "edges": edges.round(4).tolist()},
            "rq4_quintiles": q.round(4).to_dict("records"), "dev_rows": dev_rows,
            "type1": t2.round(4).to_dict("records"),
            "teams": teams.round(4).to_dict("records"), "rounds": rounds.to_dict("records"), "points": pts,
            "places": pc, "by_year": by_year, "b10_dist": {str(a): int(b) for a, b in b10.items()},
            "deviations": (RES / "deviations.md").read_text(encoding="utf-8")}


def main():
    d = load_main()
    k = key_numbers(d)
    k = clean(k)
    json.dump(k, open(OUT / "key_numbers.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2, allow_nan=False)
    pos = ct_positions()
    fig_sample_flow(k)
    fig_setups(d, pos)
    fig_overview(k)
    fig_label_example(d, pos)
    fig_rq2e(k, d)
    fig_rq4(k, d)
    json.dump(clean(web_data(d, pos, k)), open(OUT / "web_data.json", "w", encoding="utf-8"), ensure_ascii=False, allow_nan=False)
    print(json.dumps({x: k[x] for x in ["main", "H1", "H2", "H3", "holm_family"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
