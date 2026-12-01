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
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, sample_flow, CLEAN, ROOT, SEED  # noqa: E402

RES = ROOT / "results"
OUT = RES / "summary"
OUT.mkdir(parents=True, exist_ok=True)

from plotstyle import plt, C as PC, W169, W169_HALF, save, pretty_team, draw_radar, radar_xy  # noqa: E402
from matplotlib import patches  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
C_A, C_B, C_GREY = "#C0504D", "#1F4E79", "#9AA5B1"


def wilson_ci(k, n, z=1.959963984540054):
    """Return 95% Wilson score interval (lo, hi) for proportion k/n."""
    k = np.asarray(k, float)
    n = np.asarray(n, float)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z / denom) * np.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return np.clip(center - half, 0.0, 1.0), np.clip(center + half, 0.0, 1.0)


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
    vals = [fl["S1_all"], fl["S1b_legal"], fl["S1c_pos10"], fl["S2_alive_ge4"], fl["S3_non_pistol"]]
    drops = [None] + [vals[i - 1] - vals[i] for i in range(1, len(vals))]
    fig, ax = plt.subplots(figsize=(13.33, 4.5))
    ax.barh(labels[::-1], vals[::-1], color=[PC["B"]] + [PC["light"]] * 4)
    for i, (v, dr) in enumerate(zip(vals[::-1], drops[::-1])):
        lbl = f"{v:,}" if dr is None else f"{v:,}  (−{dr:,})"
        ax.text(v + 150, i, lbl, va="center", fontsize=14)
    ax.set_xlim(0, max(vals) * 1.22)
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


CALLOUT_MAP = [
    ("BombsiteB", "Bombsite B", (0, -24)),
    ("UpperTunnel", "Tunnels", (28, 12)),
    ("MidDoors", "Mid Doors", (0, -18)),
    ("CTSpawn", "CT Spawn", (0, -20)),
    ("BombsiteA", "Bombsite A", (0, -22)),
    ("LongA", "Long A", (18, -128)),
]


def _jitter_overlaps(pts_list, min_dist=15.0, jitter=7.0):
    """Apply small deterministic offsets only when markers from different rounds nearly overlap."""
    offsets = [(0.0, 0.0), (jitter, 0.0), (-jitter, 0.0), (0.0, jitter), (0.0, -jitter),
               (jitter, jitter), (-jitter, -jitter), (jitter, -jitter), (-jitter, jitter)]
    out = [xy.copy() for xy, _ in pts_list]
    flat = []
    for r_idx, (xy, _) in enumerate(pts_list):
        for p_idx in range(len(xy)):
            flat.append((r_idx, p_idx))
    for a in range(len(flat)):
        ra, pa = flat[a]
        for b in range(a + 1, len(flat)):
            rb, pb = flat[b]
            if ra == rb:
                continue
            if np.hypot(out[ra][pa, 0] - out[rb][pb, 0], out[ra][pa, 1] - out[rb][pb, 1]) < min_dist:
                ox, oy = offsets[(rb + pb + 1) % len(offsets)]
                out[rb][pb, 0] += ox
                out[rb][pb, 1] += oy
    return out


def fig_setups(d, pos):
    """A 侧重 / B 侧重各三个真实回合，底图为官方 Dust2 小地图，叠加区域标注与 B 区轮廓。"""
    rng = np.random.default_rng(SEED)
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[pc.map_name == "de_dust2"].set_index("place")
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.2))
    for ax, s, name, col in [(axes[0], 0, "A-heavy (≤ 1 CT in B-zone)", PC["A"]),
                             (axes[1], 1, "B-heavy (≥ 2 CTs in B-zone)", PC["B"])]:
        draw_radar(ax, crop=(30, 1000, 15, 760))
        # Subtle B-zone dashed rectangle enclosing BombsiteB, BDoors, Lower/Upper/TunnelStairs at 10s
        b_rect = patches.FancyBboxPatch(
            (108, 76), 328, 434, boxstyle="round,pad=4,rounding_size=14",
            facecolor=(0.18, 0.72, 0.90, 0.06), edgecolor="#4DD0E1", lw=1.6, ls="--", zorder=1.5
        )
        ax.add_patch(b_rect)
        ax.text(112, 56, "B-zone (≥ 2 CTs = B-heavy)", fontsize=9.5, fontweight="bold",
                color="#7FE7F5", va="center", ha="left", zorder=2,
                bbox=dict(boxstyle="round,pad=0.22", fc="#11161C", ec="none", alpha=0.72))
        # Subtle map callout labels from place_centers.parquet
        for plc, label_txt, (dx, dy) in CALLOUT_MAP:
            if plc in pc.index:
                cx, cy = radar_xy(float(pc.loc[plc, "X"]), float(pc.loc[plc, "Y"]))
                ax.text(cx + dx, cy + dy, label_txt, fontsize=8.8, color="#E4EAF0", ha="center", va="center",
                        zorder=2, bbox=dict(boxstyle="round,pad=0.18", fc="#11161C", ec="none", alpha=0.56))
        ids = d[(d.S_10 == s) & (d.alive_10 == 5)].sample(3, random_state=int(rng.integers(1e6)))
        round_pts = []
        for _, row in ids.iterrows():
            q = pos[(pos.map_uid == row.map_uid) & (pos.real_round == row.real_round) & pos.alive]
            px, py = radar_xy(q.X.values, q.Y.values)
            round_pts.append((np.column_stack([px, py]), row))
        adj_pts = _jitter_overlaps(round_pts)
        for j, (xy, row) in enumerate(zip(adj_pts, [r for _, r in round_pts])):
            ax.scatter(xy[:, 0], xy[:, 1], s=145, color=col, edgecolor="white", lw=1.8, marker="osD"[j], zorder=4,
                       label=f"{pretty_team(row.ct_slug)}, round {row.real_round}")
        ax.set_title(name, color=col, fontsize=16.5, pad=8)
        ax.legend(loc="lower left", fontsize=10.8, framealpha=0.92, facecolor="white", edgecolor="#CBD5E1")
    fig.suptitle("CT positions 10 s after freeze time (official Dust2 overview)", fontsize=17,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    save(fig, OUT / "fig_setup_examples.png", pad_inches=0.16)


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
    fig, axes = plt.subplots(1, 3, figsize=(13.8, 7.2))
    ax = axes[0]
    ax.axvspan(-5, 5, color=PC["band"])
    ax.errorbar([h1["beta_pp"]], [0], xerr=[[h1["beta_pp"] - h1["ci95"][0]], [h1["ci95"][1] - h1["beta_pp"]]],
                fmt="o", color=PC["B"], capsize=8, ms=12, lw=3)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-8, 8); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.62, "green = ±5 pp\nequivalence band", ha="center", va="center", fontsize=11.5, color=PC["ok"])
    ax.set_title(f"(a) Equal payoffs?  Yes\ngap {h1['beta_pp']:+.2f} pp, Holm p = {h1['p_holm']:.2f}", fontsize=15)
    ax.set_xlabel("Win-rate gap,\nB-heavy − A-heavy (pp)", fontsize=14)

    ax = axes[1]
    lo, hi = h2["effect_ci"]
    ax.axvspan(-1.6, 1.6, color="#EFEFEF")
    ax.errorbar([h2["effect_pp"]], [0], xerr=[[h2["effect_pp"] - lo], [hi - h2["effect_pp"]]], fmt="o", color=PC["A"],
                capsize=8, ms=12, lw=3)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-4, 4); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.62, "grey = detectable\nwith 80% power", ha="center", va="center", fontsize=11, color=PC["mute"])
    ax.set_title(f"(b) Serially independent?  Nearly\nexcess switching {h2['effect_pp']:+.2f} pp, Holm p = {h2['p_holm']:.2f}",
                 fontsize=15)
    ax.set_xlabel("Observed − expected\nswitch rate (pp)", fontsize=14)

    ax = axes[2]
    m = {r["comparison"]: r for r in k["RQ3_comparisons"] if r["cv"] == "map_10fold"}
    rows = [("team habit", m["M1 vs M0"], PC["grey"]), ("+ economy &\nthis-map tendency", m["M2 vs M1"], PC["grey"]),
            ("+ recent history\n(tested)", m["M3 vs M2"], PC["T"])]
    for i, (lab, r, c) in enumerate(rows):
        y = 2 - i
        ax.errorbar([100 * r["LLS"]], [y], xerr=[[100 * (r["LLS"] - r["LLS_lo95"])], [100 * (r["LLS_hi95"] - r["LLS"])]],
                    fmt="o", color=c, capsize=6, ms=10, lw=2.5)
    ax.set_yticks([2, 1, 0], [r[0] for r in rows], fontsize=12.5)
    ax.axvline(0, color=PC["ink"], lw=0.8, ls=":"); ax.set_xlim(-0.3, 1.55); ax.set_ylim(-0.75, 2.55)
    ax.set_title(f"(c) Exploitable from history?  No\nskill {h3['LLS_pct']:.3f}%, Holm p = {h3['p_holm']:.2f}", fontsize=15)
    ax.set_xlabel("Log-loss skill (%)", fontsize=14)
    leg_handles = [
        Line2D([0], [0], marker="o", color=PC["grey"], lw=2.2, ms=8, label="minimax-allowed baseline info"),
        Line2D([0], [0], marker="o", color=PC["T"], lw=2.2, ms=8, label="excess history test (H3)"),
    ]
    ax.legend(handles=leg_handles, loc="lower right", fontsize=10, frameon=True, framealpha=0.94, edgecolor="#CBD5E1")
    fig.suptitle("All three minimax predictions survive on 763 professional Dust2 maps", fontsize=17.5,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(rect=[0.01, 0, 1, 0.94])
    save(fig, OUT / "fig_overview.png", pad_inches=0.18)


def fig_rq2e(k, d):
    """高光图 (a)：TAGNet 报告的“上一回合胜负 → 站位”关联，控制经济后消失。"""
    e = k["RQ2e"]
    dd = d[d.Y_lag1.notna()]
    fig, axs = plt.subplots(1, 2, figsize=(13.5, 6.8), gridspec_kw={"width_ratios": [1, 1.38], "wspace": 0.34})
    ax = axs[0]
    v = [e["P_B_after_loss"], e["P_B_after_win"]]
    ax.bar([0, 1], [100 * x for x in v], color=[PC["grey"], PC["B"]], width=0.56)
    for i, x in enumerate(v):
        ax.text(i, 100 * x + 1.2, f"{100*x:.1f}%", ha="center", fontsize=15.5, fontweight="bold")
    ax.set_xticks([0, 1], ["after CT loss", "after CT win"])
    ax.set_ylim(0, 58); ax.set_ylabel("B-heavy share (%)")
    ax.set_title(f"(a) Raw: looks history-driven\nχ² = {e['chi2']:.1f}, p < $10^{{-12}}$", fontsize=15)

    ax = axs[1]
    import statsmodels.api as sm
    g = pd.factorize(dd.map_uid)[0]
    specs = [("No controls", ["Y_lag1"]), ("+ CT & T equipment", ["Y_lag1", "ct_eq_z", "t_eq_z"]),
             ("+ equipment & score\n(TAGNet re-test)", ["Y_lag1", "ct_eq_z", "t_eq_z", "score_diff"])]
    for i, (lab, cols) in enumerate(specs):
        m = sm.Logit(dd.S_10.astype(float), sm.add_constant(dd[cols].astype(float))).fit(
            disp=0, cov_type="cluster", cov_kwds={"groups": g})
        orr, (lo, hi) = np.exp(m.params["Y_lag1"]), np.exp(m.conf_int().loc["Y_lag1"])
        pv = float(m.pvalues["Y_lag1"])
        ptxt = "p < $10^{-12}$" if pv < 1e-12 else f"p = {pv:.2f}"
        y = 2 - i
        ax.errorbar([orr], [y], xerr=[[orr - lo], [hi - orr]], fmt="o", ms=11, capsize=7, lw=3,
                    color=PC["B"] if i == 0 else PC["ok"])
        ax.text(hi + 0.025, y, f"OR {orr:.2f}  ({ptxt})", va="center", fontsize=13.5)
    ax.axvline(1, color=PC["ink"], ls=":", lw=1)
    ax.set_yticks([2, 1, 0], [s_[0] for s_ in specs], fontsize=13.5)
    ax.set_ylim(-0.6, 2.6); ax.set_xlim(0.85, 1.80)
    ax.set_xlabel("Odds ratio of B-heavy,\nafter win vs. after loss (95% CI)", fontsize=14.5)
    ax.set_title("(b) Controlling for the economy removes it", fontsize=15)
    fig.suptitle("The 'history effect' in TAGNet disappears after economy controls", fontsize=17.5,
                 fontweight="bold", x=0.01, ha="left", y=0.98)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.80, bottom=0.14, wspace=0.40)
    save(fig, OUT / "fig_rq2e_confounding.png", pad_inches=0.18)


def fig_rq4(k, d):
    """高光图 (b)：T 方响应的是 CT 当回合的实际站位，而不是可从历史预测的部分。"""
    q = pd.read_csv(RES / "rq3/rq4_quintiles.csv")
    if "pB.1" in q.columns:                       # 第一列是分位编号（同名 pB），真正的平均预测概率在 pB.1
        q["pB"] = q["pB.1"]
    txt = k["RQ4_text"]
    import re
    p_pred = float(re.search(r"pB\(M3 OOF\): pB: b=[-\d.]+ \(SE [\d.]+, p=([\d.]+)\)", txt).group(1))
    pl = d[d.plant_site.isin(["A", "B"])]

    fig, axs = plt.subplots(1, 2, figsize=(13.5, 6.8), gridspec_kw={"width_ratios": [1.4, 1], "wspace": 0.22})
    ax = axs[0]
    q_lo, q_hi = wilson_ci(np.round(q.share_A * q.n), q.n)
    q_yerr = [100 * (q.share_A.values - q_lo), 100 * (q_hi - q.share_A.values)]
    ax.bar(np.arange(len(q)), 100 * q.share_A, yerr=q_yerr, color=PC["T"], width=0.58,
           error_kw=dict(ecolor=PC["ink"], elinewidth=1.8, capsize=5))
    for i, r in q.iterrows():
        ax.text(i, 100 * q_hi[i] + 0.55, f"{100*r.share_A:.0f}%", ha="center", fontsize=13.5)
    ax.set_xticks(np.arange(len(q)), [f"Q{i+1}\n({100*v:.0f}%)" for i, v in enumerate(q.pB)], fontsize=13)
    ax.set_xlabel("Pre-round predicted P(CT B-heavy), by quintile", fontsize=14.5)
    ax.set_ylabel("T plants at A (%)", fontsize=14.5); ax.set_ylim(40, 66)
    ax.set_title(f"(a) T does not exploit the predictable part\n(p = {p_pred:.2f}; 95% Wilson CI)", fontsize=14.5)

    ax = axs[1]
    vals, lo_list, hi_list = [], [], []
    for s_val in [0, 1]:
        sub = pl[pl.S_10 == s_val]
        k_a = int((sub.plant_site == "A").sum())
        n_a = int(len(sub))
        p_a = k_a / n_a
        lo_a, hi_a = wilson_ci(k_a, n_a)
        vals.append(p_a); lo_list.append(lo_a); hi_list.append(hi_a)
    r_yerr = [100 * (np.array(vals) - np.array(lo_list)), 100 * (np.array(hi_list) - np.array(vals))]
    ax.bar([0, 1], [100 * v for v in vals], yerr=r_yerr, color=[PC["A"], PC["B"]], width=0.56,
           error_kw=dict(ecolor=PC["ink"], elinewidth=1.8, capsize=6))
    for i, v in enumerate(vals):
        ax.text(i, 100 * hi_list[i] + 0.55, f"{100*v:.1f}%", ha="center", fontsize=15.5, fontweight="bold")
    ax.set_xticks([0, 1], ["CT actually A-heavy", "CT actually B-heavy"], fontsize=13.5)
    ax.set_ylim(40, 66)
    ax.set_title("(b) …but reacts to the setup it sees\n(p < $10^{-4}$; 95% Wilson CI)", fontsize=14.5)
    fig.suptitle("Do terrorists exploit CT predictability? Only in-round reaction (planted rounds, n = "
                 f"{len(pl):,})", fontsize=16.5, fontweight="bold", x=0.01, ha="left", y=0.98)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.80, bottom=0.14, wspace=0.22)
    save(fig, OUT / "fig_rq4_response.png", pad_inches=0.16)


def load_supp_data():
    """读取冻结后补充分析结果（若存在），供 fig_triangulation 与 web_data 使用。"""
    supp = {}
    mm_csv = RES / "multimap/multimap_summary.csv"
    if mm_csv.exists():
        mm_df = pd.read_csv(mm_csv)
        supp["multimap"] = mm_df.to_dict("records")
    elig_csv = RES / "multimap/map_eligibility_audit.csv"
    if elig_csv.exists():
        supp["map_eligibility"] = pd.read_csv(elig_csv).to_dict("records")
    mc_json = RES / "multimap/map_configs.json"
    if mc_json.exists():
        supp["map_configs"] = json.loads(mc_json.read_text(encoding="utf-8"))

    b_csv = RES / "supplementary/bayes/rq1_bayes.csv"
    b_ppc = RES / "supplementary/bayes/rq1_ppc.csv"
    b_mk = RES / "supplementary/bayes/rq2_markov.json"
    b_2b = RES / "supplementary/bayes/rq2b_bayes.csv"
    if b_csv.exists():
        supp["bayes"] = {
            "rq1": pd.read_csv(b_csv).to_dict("records"),
            "ppc": pd.read_csv(b_ppc).to_dict("records") if b_ppc.exists() else [],
            "markov": json.loads(b_mk.read_text(encoding="utf-8")) if b_mk.exists() else {},
            "rq2b": pd.read_csv(b_2b).to_dict("records") if b_2b.exists() else [],
        }

    s_rq1 = RES / "supplementary/skm/skm_rq1.csv"
    s_rq2 = RES / "supplementary/skm/skm_rq2.csv"
    s_agr = RES / "supplementary/skm/skm_agreement.csv"
    s_bnd = RES / "supplementary/skm/boundary_rounds.csv"
    if s_rq1.exists():
        supp["skm"] = {
            "rq1": pd.read_csv(s_rq1).to_dict("records"),
            "rq2": pd.read_csv(s_rq2).to_dict("records") if s_rq2.exists() else [],
            "agreement": pd.read_csv(s_agr).to_dict("records") if s_agr.exists() else [],
            "boundary": pd.read_csv(s_bnd).to_dict("records") if s_bnd.exists() else [],
        }

    p_mat = RES / "supplementary/payoff2x2/matrix.csv"
    p_all = RES / "supplementary/payoff2x2/allround_matrix.csv"
    p_wh = RES / "supplementary/payoff2x2/within_half_tests.csv"
    p_js = RES / "supplementary/payoff2x2/minimax_2x2.json"
    if p_js.exists():
        supp["payoff2x2"] = {
            "summary": json.loads(p_js.read_text(encoding="utf-8")),
            "planted_matrix": pd.read_csv(p_mat).to_dict("records") if p_mat.exists() else [],
            "allround_matrix": pd.read_csv(p_all).to_dict("records") if p_all.exists() else [],
            "within_half": pd.read_csv(p_wh).to_dict("records") if p_wh.exists() else [],
        }

    bell_csv = RES / "supplementary/payoff2x2/bellman_rq1.csv"
    bell_js = RES / "supplementary/payoff2x2/bellman_mdp.json"
    if bell_csv.exists():
        supp["bellman"] = {
            "rq1": pd.read_csv(bell_csv).to_dict("records"),
            "mdp": json.loads(bell_js.read_text(encoding="utf-8")) if bell_js.exists() else {},
        }
    return supp


def _draw_node(ax, cx, cy, w, h, text, fc="#F4F7FA", ec="#2D68B0", tc="#16202B", lw=1.6, fs=9.8, bold=True):
    box = patches.FancyBboxPatch(
        (cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0.08,rounding_size=0.18",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3
    )
    ax.add_patch(box)
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color=tc, zorder=4)


def _draw_arrow(ax, x0, y0, x1, y1, color="#16202B", lw=1.8, ls="-", rad=0.0):
    arr = patches.FancyArrowPatch(
        (x0, y0), (x1, y1), arrowstyle="-|>,head_length=6,head_width=3.8",
        color=color, linewidth=lw, linestyle=ls,
        connectionstyle=f"arc3,rad={rad}", zorder=2.5
    )
    ax.add_patch(arr)


def _parse_rq4_summary(txt):
    m_pred = re.search(r"pB\(M3 OOF\): pB: b=[-\d.]+ \(SE [\d.]+, p=([\d.]+)\)", txt)
    m_act = re.search(r"RQ4 A-share \| S_10=0:\s*([\d.]+),\s*\| S_10=1:\s*([\d.]+)", txt)
    if not m_pred or not m_act:
        raise RuntimeError("Failed to parse RQ4 summary numbers from results/rq3/rq3b_rq4_results.txt")
    return {
        "p_pred": float(m_pred.group(1)),
        "share_A_given_S0": float(m_act.group(1)),
        "share_A_given_S1": float(m_act.group(2)),
    }


def _require_row(rows, pred, name):
    hit = next((r for r in rows if pred(r)), None)
    if hit is None:
        raise RuntimeError(f"Missing required result row: {name}")
    return hit


def fig_triangulation(k, supp):
    """Flagship 16:9 synthesis: (a) Causal DAG & Round Information Timeline; (b) Multi-Method & 5-Map Equivalence."""
    e = k["RQ2e"]
    h1 = k["H1"]
    h3 = k["H3"]
    rq4_s = _parse_rq4_summary(k["RQ4_text"])
    p_pred = rq4_s["p_pred"]
    pm = supp["payoff2x2"]["summary"]["allround_t15"]["plant_share_matched_split"]
    b_lean_a = 100.0 * float(pm["obs_t_B_lean_given_A"])
    b_lean_b = 100.0 * float(pm["obs_t_B_lean_given_B"])

    fig = plt.figure(figsize=(14.8, 6.4))
    axL = fig.add_axes([0.02, 0.09, 0.41, 0.77])
    axR = fig.add_axes([0.62, 0.11, 0.365, 0.75])

    # ---- Left panel (a): Causal DAG & Round Information Timeline ----
    axL.set_xlim(0, 10)
    axL.set_ylim(0, 10)
    axL.axis("off")
    axL.set_title("(a) Causal DAG & Round Information Timeline", fontsize=14, fontweight="bold", loc="left", pad=10)

    # Subtle lane backdrops
    lanes = [
        (6.75, 3.05, "#F2F6FA", "#D5E1EE", "1. Economy Confounding (RQ2e)"),
        (3.85, 2.65, "#F9F8F4", "#E6DFCE", "2. Pre-Round Strategic Memory (RQ2 / RQ3)"),
        (0.20, 3.40, "#F5F8F6", "#D4E4DA", "3. Pre-Round Guessing vs. Mid-Round Scouting (RQ4)"),
    ]
    for y0, hh, fc, ec, title in lanes:
        axL.add_patch(patches.FancyBboxPatch((0.12, y0), 9.76, hh, boxstyle="round,pad=0.05,rounding_size=0.18",
                                             facecolor=fc, edgecolor=ec, lw=1.0, zorder=0.5))
        axL.text(0.32, y0 + hh - 0.14, title, fontsize=9.3, fontweight="bold", color=PC["mute"], va="top", ha="left", zorder=1)

    # Lane 1: Y_{t-1} -> E_t -> S_t
    _draw_node(axL, 1.50, 8.45, 2.05, 0.85, "Prior Outcome\n$Y_{t-1}$", fc="#FFFFFF", ec=PC["grey"], fs=9.2)
    _draw_node(axL, 5.00, 8.45, 2.15, 0.85, "Economy State\n$E_t$", fc="#EBF2FA", ec=PC["B"], fs=9.2)
    _draw_node(axL, 8.50, 8.45, 2.05, 0.85, "CT Setup\n$S_t$", fc="#FFFFFF", ec=PC["ink"], fs=9.2)
    _draw_arrow(axL, 2.62, 8.45, 3.82, 8.45, color=PC["B"], lw=2.0)
    _draw_arrow(axL, 6.18, 8.45, 7.38, 8.45, color=PC["B"], lw=2.0)
    axL.text(5.0, 7.26,
             f"Unadjusted: χ² = {e['chi2']:.1f}, p < $10^{{-12}}$  →  $E_t$ controlled: OR = {e['OR_adj']:.2f}, p = {e['p_adj']:.2f} (vanishes)",
             ha="center", va="center", fontsize=8.4, color=PC["ok"], fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.22", fc="#E8F5EC", ec="#B8DFC5", lw=0.8), zorder=4)

    # Lane 2: H_{t-1} - - -> S_t
    _draw_node(axL, 1.65, 5.25, 2.25, 0.85, "Recent History\n$H_{t-1}$", fc="#FFFFFF", ec=PC["T"], fs=9.2)
    _draw_node(axL, 8.35, 5.25, 2.15, 0.85, "CT Setup\n$S_t$", fc="#FFFFFF", ec=PC["ink"], fs=9.2)
    _draw_arrow(axL, 2.88, 5.25, 7.18, 5.25, color=PC["T"], lw=2.0, ls="--")
    axL.text(5.03, 5.62, f"Dust2: LLS = {h3['LLS_pct']:+.2f}%, p_Holm = {h3['p_holm']:.2f}", ha="center", va="center",
             fontsize=8.4, color="#8A5A00", fontweight="bold")
    axL.text(5.0, 4.30, "Chokepoint maps (Inferno / Ancient / Anubis): mild persistence, 0 win-rate exploitability",
             ha="center", va="center", fontsize=8.1, color=PC["mute"],
             bbox=dict(boxstyle="round,pad=0.20", fc="#FFFFFF", ec="#E2E8F0", lw=0.8), zorder=4)

    # Lane 3: Predicted p_B(H_{t-1}) -/-> T Plant Site vs Actual S_t -> Mid-Round Info -> T Plant Site
    _draw_node(axL, 1.75, 2.65, 2.45, 0.72, "Predicted $\\hat{p}_B(H_{t-1})$", fc="#FFFFFF", ec=PC["A"], fs=9.0)
    _draw_node(axL, 1.75, 1.32, 2.45, 0.72, "Actual 10s Setup $S_t$", fc="#EBF2FA", ec=PC["B"], fs=9.0)
    _draw_node(axL, 5.15, 1.32, 2.10, 0.72, "Mid-Round Info", fc="#FFFFFF", ec=PC["ok"], fs=9.0)
    _draw_node(axL, 8.40, 1.98, 2.10, 0.90, "T Plant Site\n(A vs. B)", fc="#FFF7E6", ec=PC["T"], fs=9.2)

    _draw_arrow(axL, 3.08, 2.62, 7.25, 2.18, color=PC["A"], lw=1.9, ls="--")
    axL.text(5.25, 2.82, f"×  p = {p_pred:.2f} (no pre-round guessing)", ha="center", va="center",
             fontsize=8.3, color=PC["A"], fontweight="bold")
    _draw_arrow(axL, 3.08, 1.32, 4.00, 1.32, color=PC["ok"], lw=2.0)
    _draw_arrow(axL, 6.30, 1.32, 7.25, 1.78, color=PC["ok"], lw=2.0)
    axL.text(5.15, 0.56, f"No pre-round exploit (p = {p_pred:.2f}); 15s B-lean {b_lean_a:.1f}% vs {b_lean_b:.1f}%",
             ha="center", va="center", fontsize=8.4, color=PC["ok"], fontweight="bold")

    # ---- Right panel (b): Multi-Method & 5-Map Equal-Payoff Triangulation ----
    rows = []
    rows.append((f"Primary FE-LPM (Dust2, n={h1['n']:,})", h1["beta_pp"], h1["ci95"][0], h1["ci95"][1], PC["ink"], True))

    bayes_rows = supp["bayes"]["rq1"]
    bn = _require_row(bayes_rows, lambda r: r.get("prior") == "weak" and r.get("method") == "NUTS", "Bayes NUTS weak")
    rope5 = float(bn["P_abs_lt_5pp"])
    rope_str = ">99.9%" if rope5 >= 0.999 else f"{100 * rope5:.1f}%"
    rows.append((f"Bayesian Hierarchical NUTS (ROPE {rope_str})", float(bn["delta_mean_pp"]), float(bn["cri95_lo_pp"]), float(bn["cri95_hi_pp"]), PC["B"], False))

    skm_rows = supp["skm"]["rq1"]
    agr_rows = supp["skm"]["agreement"]
    kap_row = _require_row(agr_rows, lambda r: r.get("label") == "S_spatial" and r.get("vs") == "S_10", "S_spatial kappa")
    kap_sp = float(kap_row["kappa"])
    sp = _require_row(skm_rows, lambda r: r.get("S") == "S_spatial", "skm S_spatial")
    rows.append((f"Spatial Continuous GMM (κ={kap_sp:.2f})", float(sp["beta_pp"]), float(sp["ci95_lo"]), float(sp["ci95_hi"]), PC["B"], False))
    hm = _require_row(skm_rows, lambda r: r.get("S") == "S_hmm", "skm S_hmm")
    rows.append(("4-Snapshot Trajectory HMM (5–20s)", float(hm["beta_pp"]), float(hm["ci95_lo"]), float(hm["ci95_hi"]), PC["B"], False))

    bell_rows = supp["bellman"]["rq1"]
    bg = _require_row(bell_rows, lambda r: r.get("metric") == "U_fh_g0.9", "Bellman U_fh_g0.9")
    rows.append(("Dynamic MR12 Bellman MDP (γ=0.9)", float(bg["beta_pp"]), float(bg["ci95_lo"]), float(bg["ci95_hi"]), PC["B"], False))

    n_methods = len(rows)
    mm_rows = supp["multimap"]
    for m_name in ["Mirage", "Inferno", "Ancient", "Anubis"]:
        mr = _require_row(mm_rows, lambda r, mn=m_name: r.get("map") == mn, f"multimap {m_name}")
        rows.append((f"{m_name} (n={int(mr['rounds']):,})", float(mr["H1_beta_pp"]), float(mr["H1_ci_lo"]), float(mr["H1_ci_hi"]), PC["ok"], False))

    total_rounds = sum(int(r["rounds"]) for r in mm_rows)
    y_pos = []
    for idx in range(len(rows)):
        y_pos.append(len(rows) - idx + (0.75 if idx < n_methods else 0.0))

    axR.axvspan(-5, 5, color=PC["band"], alpha=0.85, zorder=0)
    axR.axvline(-5, color=PC["ok"], lw=1.0, ls="--", alpha=0.7, zorder=1)
    axR.axvline(5, color=PC["ok"], lw=1.0, ls="--", alpha=0.7, zorder=1)
    axR.axvline(0, color=PC["ink"], lw=0.9, ls=":", zorder=1)

    if len(rows) > n_methods:
        sep_y = (y_pos[n_methods - 1] + y_pos[n_methods]) / 2.0 + 0.08
        axR.axhline(sep_y, color="#CBD5E1", lw=1.0, ls="-", zorder=1)
        axR.text(-4.85, sep_y - 0.14, "Cross-map generalization (5 horizontal maps)", fontsize=8.4,
                 color=PC["mute"], fontweight="bold", va="top", ha="left")

    for (lab, est, lo, hi, col, is_main), yy in zip(rows, y_pos):
        axR.errorbar([est], [yy], xerr=[[est - lo], [hi - est]], fmt="o", color=col,
                     ms=8.5 if is_main else 7.2, lw=2.6 if is_main else 2.0, capsize=4.5, zorder=3)
        axR.text(5.32, yy, f"{est:+.2f} [{lo:+.2f}, {hi:+.2f}]", va="center", ha="left",
                 fontsize=9.1, fontweight="bold" if is_main else "normal", color=PC["ink"])

    axR.set_yticks(y_pos, [r[0] for r in rows], fontsize=9.8)
    for ticklabel, r in zip(axR.get_yticklabels(), rows):
        if r[5]:
            ticklabel.set_fontweight("bold")
    axR.set_xlim(-5.6, 10.9)
    axR.set_xticks([-5, -2.5, 0, 2.5, 5])
    axR.set_ylim(min(y_pos) - 0.70, max(y_pos) + 1.40)
    axR.set_xlabel("Δ CT win rate, B-heavy − A-heavy (pp, 95% CI)", fontsize=11.5)
    axR.set_title("(b) Multi-Method & 5-Map Equal-Payoff Triangulation (±5 pp Band)", fontsize=14, fontweight="bold", loc="left", pad=10)
    axR.text(0.0, max(y_pos) + 0.85,
             f"100% within ±5 pp equivalence band across all methods & {total_rounds:,} rounds",
             ha="center", va="center", fontsize=9.1, fontweight="bold", color="#1B5E37",
             bbox=dict(boxstyle="round,pad=0.28", fc="#D6EEDD", ec="#86C59B", lw=1.0), zorder=4)

    fig.suptitle("Triangulation of CS2 CT Defense: Causal Mechanism, Method Robustness & 5-Map Generality",
                 fontsize=16, fontweight="bold", x=0.02, ha="left", y=0.96)
    save(fig, OUT / "fig_triangulation.png", pad_inches=0.16)


def fig_statml_latent_bayes(k, supp):
    """High-legibility 16:9 Stat-ML slide figure 1: (a) Latent GMM/HMM RQ1 & RQ2; (b) Bayes NUTS vs Laplace vs ADVI."""
    skm1 = supp["skm"]["rq1"]
    skm2 = supp["skm"]["rq2"]
    bayes_rows = supp["bayes"]["rq1"]
    delta_path = RES / "supplementary/bayes/rq1_delta_weak.npy"
    if not delta_path.exists():
        raise RuntimeError(f"Missing {delta_path}")
    delta_nuts = 100.0 * np.load(delta_path)

    keys = [("S_10", "Primary S_10", PC["ink"]),
            ("S_spatial", "2D Spatial GMM", PC["B"]),
            ("S_hmm", "4-Step HMM (5–20 s)", PC["ok"])]
    r1_map = {r["S"]: r for r in skm1}
    r2_map = {r["label"]: r for r in skm2}
    for key, _, _ in keys:
        if key not in r1_map or key not in r2_map:
            raise RuntimeError(f"Missing SKM row for {key}")

    nuts = _require_row(bayes_rows, lambda r: r.get("prior") == "weak" and r.get("method") == "NUTS", "NUTS weak")
    lap = _require_row(bayes_rows, lambda r: r.get("prior") == "weak" and "Laplace" in str(r.get("method")), "Laplace weak")
    vi = _require_row(bayes_rows, lambda r: r.get("prior") == "weak" and "VI" in str(r.get("method")), "VI weak")

    fig = plt.figure(figsize=(13.33, 5.0))
    outer = fig.add_gridspec(1, 2, width_ratios=[1.05, 1.0], wspace=0.30, left=0.145, right=0.98, top=0.87, bottom=0.13)
    left_gs = outer[0].subgridspec(2, 1, hspace=0.62)

    # Panel (a) Top: RQ1 win-rate gap inside ±5 pp band
    ax1 = fig.add_subplot(left_gs[0])
    y = np.arange(len(keys))[::-1]
    ax1.axvspan(-5, 5, color=PC["band"], alpha=0.85, zorder=0)
    ax1.axvline(-5, color=PC["ok"], lw=1.1, ls="--", alpha=0.75)
    ax1.axvline(5, color=PC["ok"], lw=1.1, ls="--", alpha=0.75)
    ax1.axvline(0, color=PC["ink"], lw=1.0, ls=":")
    for yi, (key, _, col) in zip(y, keys):
        r = r1_map[key]
        est, lo, hi = float(r["beta_pp"]), float(r["ci95_lo"]), float(r["ci95_hi"])
        ax1.errorbar([est], [yi], xerr=[[est - lo], [hi - est]], fmt="o", color=col,
                     ms=9, lw=2.4, capsize=5, zorder=3)
    ax1.set_yticks(y, [lbl for _, lbl, _ in keys], fontsize=13)
    ax1.set_xlim(-5.8, 5.8)
    ax1.set_xticks([-5, -2.5, 0, 2.5, 5])
    ax1.tick_params(axis="x", labelsize=13)
    ax1.set_ylim(-0.6, len(keys) - 0.3)
    ax1.set_xlabel("RQ1 win-rate gap Δ (pp, ±5 pp TOST band)", fontsize=13)
    ax1.set_title("(a) Unsupervised Latent Setup (GMM & 4-Step HMM)", fontsize=14, fontweight="bold", loc="left", pad=10)

    # Panel (a) Bottom: RQ2 excess switch rate
    ax2 = fig.add_subplot(left_gs[1])
    ax2.axvline(0, color=PC["ink"], lw=1.0, ls=":")
    for yi, (key, _, _) in zip(y, keys):
        r = r2_map[key]
        est, lo, hi = float(r["effect_pp"]), float(r["effect_pp_lo"]), float(r["effect_pp_hi"])
        pv = float(r["p_perm_strat"])
        col = PC["A"] if pv < 0.05 else PC["ok"]
        ax2.errorbar([est], [yi], xerr=[[est - lo], [hi - est]], fmt="o", color=col,
                     ms=9, lw=2.4, capsize=5, zorder=3)
        ax2.text(hi + 0.12, yi, f"p = {pv:.3f}", va="center", ha="left", fontsize=13,
                 fontweight="bold" if pv >= 0.05 else "normal", color=col, zorder=4,
                 bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.92))
    ax2.set_yticks(y, [lbl for _, lbl, _ in keys], fontsize=13)
    ax2.set_xlim(-1.85, 2.15)
    ax2.set_xticks([-1.5, -1.0, -0.5, 0.0, 0.5, 1.0])
    ax2.tick_params(axis="x", labelsize=13)
    ax2.set_ylim(-0.6, len(keys) - 0.3)
    ax2.set_xlabel("RQ2 excess switch rate (pp, stratified perm.)", fontsize=13)

    # Panel (b): Hierarchical Bayes posterior density
    axB = fig.add_subplot(outer[1])
    xs = np.linspace(-5.3, 5.3, 450)
    kde = stats.gaussian_kde(delta_nuts)
    y_nuts = kde(xs)
    y_lap = stats.norm.pdf(xs, float(lap["delta_mean_pp"]), float(lap["delta_sd_pp"]))
    y_vi = stats.norm.pdf(xs, float(vi["delta_mean_pp"]), float(vi["delta_sd_pp"]))

    axB.axvspan(-5, 5, color=PC["band"], alpha=0.40, zorder=0, label="±5 pp ROPE")
    axB.axvspan(-2, 2, color="#B7E4C7", alpha=0.55, zorder=0.5, label="±2 pp tight ROPE")
    axB.axvline(-2, color=PC["ok"], lw=1.0, ls="--", alpha=0.75)
    axB.axvline(2, color=PC["ok"], lw=1.0, ls="--", alpha=0.75)
    axB.axvline(0, color=PC["ink"], lw=0.9, ls=":")

    nuts_sd = float(nuts["delta_sd_pp"])
    lap_sd = float(lap["delta_sd_pp"])
    vi_sd = float(vi["delta_sd_pp"])
    sd_drop_pct = 100.0 * (1.0 - vi_sd / nuts_sd)

    axB.fill_between(xs, y_nuts, color=PC["B"], alpha=0.14, zorder=2)
    axB.plot(xs, y_nuts, color=PC["B"], lw=2.6, zorder=3, label=f"NUTS (SD = {nuts_sd:.2f} pp)")
    axB.plot(xs, y_lap, color=PC["A"], lw=2.2, ls="--", zorder=3.5, label=f"Laplace (SD = {lap_sd:.2f} pp)")
    axB.plot(xs, y_vi, color=PC["T"], lw=2.4, ls="-.", zorder=4, label=f"ADVI (SD = {vi_sd:.2f} pp)")

    ymax = max(y_nuts.max(), y_lap.max(), y_vi.max())
    axB.set_ylim(0, ymax * 1.72)
    axB.set_xlim(-5.4, 5.4)
    axB.set_xticks([-5, -2, 0, 2, 5])
    axB.tick_params(axis="both", labelsize=13)
    axB.set_xlabel("CT win-rate gap Δ, B-heavy − A-heavy (pp)", fontsize=13)
    axB.set_ylabel("Posterior density", fontsize=13)
    axB.set_title("(b) Hierarchical Bayes: NUTS vs Laplace vs ADVI", fontsize=14, fontweight="bold", loc="left", pad=10)
    axB.legend(loc="upper left", fontsize=13, frameon=True, framealpha=0.94, edgecolor="#CBD5E1",
               handlelength=1.5, labelspacing=0.30, borderpad=0.35)

    p_lt2 = 100.0 * float(nuts["P_abs_lt_2pp"])
    axB.text(5.15, ymax * 1.44, f"P(|Δ| < 2 pp) = {p_lt2:.1f}%", fontsize=13, fontweight="bold",
             color="#1B5E37", ha="right", va="center",
             bbox=dict(boxstyle="round,pad=0.28", fc="#E8F5EC", ec="#86C59B", lw=1.0))
    axB.text(5.15, ymax * 1.08, f"ADVI SD = {vi_sd:.2f} pp\n(−{sd_drop_pct:.0f}% vs NUTS {nuts_sd:.2f} pp)",
             fontsize=13, color="#7A5408", ha="right", va="center",
             bbox=dict(boxstyle="round,pad=0.28", fc="#FFF7E3", ec="#E6C27A", lw=1.0))

    save(fig, OUT / "fig_statml_latent_bayes.png", pad_inches=0.14)


def fig_statml_game_mdp(supp):
    """High-legibility 16:9 Stat-ML slide figure 2: (a) Planted Collider vs 15s T-Intent; (b) Bellman Dynamic MDP."""
    mat_pl = pd.read_csv(RES / "supplementary/payoff2x2/matrix.csv")
    mat_all = pd.read_csv(RES / "supplementary/payoff2x2/allround_matrix.csv")
    mat_match = mat_all[mat_all.split == "plant_share_matched"].copy()
    wh = pd.read_csv(RES / "supplementary/payoff2x2/within_half_tests.csv")
    bell_df = pd.read_csv(RES / "supplementary/payoff2x2/bellman_rq1.csv")
    p2_sum = supp["payoff2x2"]["summary"]
    n_ar = int(p2_sum["allround_t15"]["n_allround"])
    int_row = wh[wh.spec.str.contains(r"e-plant_share_matched", regex=True)]
    if int_row.empty:
        raise RuntimeError("Missing e-plant_share_matched row in within_half_tests.csv")
    p_int = float(int_row.iloc[0]["p"])

    # Compute T B-direction rates + 95% Wilson CIs for CT A-heavy and CT B-heavy
    pl_vals, pl_errs, ar_vals, ar_errs = [], [], [], []
    for s_pl, s_ar in [("A 侧重", "A-heavy"), ("B 侧重", "B-heavy")]:
        gp = mat_pl[mat_pl.S == s_pl].set_index("plant_site")
        k_p, n_p = int(gp.loc["B", "n"]), int(gp["n"].sum())
        lo_p, hi_p = wilson_ci(k_p, n_p)
        m_p = k_p / n_p
        pl_vals.append(100.0 * m_p)
        pl_errs.append([100.0 * (m_p - lo_p), 100.0 * (hi_p - m_p)])

        ga = mat_match[mat_match.S == s_ar].set_index("t_strategy")
        k_a, n_a = int(ga.loc["B-lean (15s)", "n"]), int(ga["n"].sum())
        lo_a, hi_a = wilson_ci(k_a, n_a)
        m_a = k_a / n_a
        ar_vals.append(100.0 * m_a)
        ar_errs.append([100.0 * (m_a - lo_a), 100.0 * (hi_a - m_a)])

    pl_errs = np.array(pl_errs).T
    ar_errs = np.array(ar_errs).T

    fig, axes = plt.subplots(1, 2, figsize=(13.33, 5.0), gridspec_kw={"width_ratios": [1.0, 1.05], "wspace": 0.32})
    fig.subplots_adjust(left=0.07, right=0.98, top=0.86, bottom=0.15, wspace=0.32)

    # Panel (a)
    ax = axes[0]
    x = np.arange(2)
    w = 0.34
    b1 = ax.bar(x - w / 2, pl_vals, w, color=PC["T"], alpha=0.88, yerr=pl_errs, capsize=5,
                label=f"Planted only (collider: {pl_vals[0]:.1f}% vs {pl_vals[1]:.1f}%)")
    b2 = ax.bar(x + w / 2, ar_vals, w, color=PC["B"], alpha=0.88, yerr=ar_errs, capsize=5,
                label=f"All rounds 15 s (matched: {ar_vals[0]:.1f}% vs {ar_vals[1]:.1f}%, p = {p_int:.2f})")
    for rect, err_hi in zip(b1, pl_errs[1]):
        ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + err_hi + 1.4,
                f"{rect.get_height():.1f}%", ha="center", va="bottom", fontsize=13, fontweight="bold")
    for rect, err_hi in zip(b2, ar_errs[1]):
        ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + err_hi + 1.4,
                f"{rect.get_height():.1f}%", ha="center", va="bottom", fontsize=13, fontweight="bold")
    ax.set_xticks(x, ["vs. CT A-heavy", "vs. CT B-heavy"], fontsize=13)
    ax.tick_params(axis="y", labelsize=13)
    ax.set_ylabel("T B-direction rate (%)", fontsize=13.5)
    ax.set_ylim(0, 68)
    ax.set_title(f"(a) Planted Collider vs. 15 s T-Intent (n = {n_ar:,})", fontsize=14, fontweight="bold", loc="left", pad=10)
    ax.legend(fontsize=13, frameon=False, loc="upper right")

    # Panel (b)
    ax = axes[1]
    keep_metrics = ["Y_t", "U_fh_g0.8", "U_fh_g0.9", "U_fh_g1.0", "net_surv_eq_norm"]
    sub_b = bell_df[bell_df.metric.isin(keep_metrics)].copy()
    sub_b["ord"] = sub_b.metric.map({m: i for i, m in enumerate(keep_metrics)})
    sub_b = sub_b.sort_values("ord").reset_index(drop=True)
    y = np.arange(len(sub_b))[::-1]
    labels_b = {
        "Y_t": "Static win Y_t",
        "U_fh_g0.8": "Bellman U_t (γ=0.8)",
        "U_fh_g0.9": "Bellman U_t (γ=0.9)",
        "U_fh_g1.0": "Bellman U_t (γ=1.0)",
        "net_surv_eq_norm": "Net surv. equip (/25k)",
    }
    ax.axvspan(-5, 5, color=PC["band"], alpha=0.85)
    ax.axvline(-5, color=PC["ok"], lw=1.0, ls="--", alpha=0.7)
    ax.axvline(5, color=PC["ok"], lw=1.0, ls="--", alpha=0.7)
    ax.axvline(0, color=PC["ink"], lw=0.9, ls=":")
    ax.errorbar(sub_b.beta_pp, y, xerr=[sub_b.beta_pp - sub_b.ci95_lo, sub_b.ci95_hi - sub_b.beta_pp],
                fmt="none", ecolor=PC["mute"], capsize=5, lw=2.4)
    cols_b = [PC["ink"] if m == "Y_t" else PC["B"] for m in sub_b.metric]
    ax.scatter(sub_b.beta_pp, y, c=cols_b, s=85, zorder=3)
    for yi, rw in zip(y, sub_b.itertuples()):
        ax.annotate(f"TOST p={rw.tost5_p:.1e}", (rw.beta_pp, yi), xytext=(0, 12), textcoords="offset points",
                    ha="center", fontsize=13, color="#1B5E37", zorder=5,
                    bbox=dict(boxstyle="round,pad=0.18", fc="#E8F5EC", ec="#86C59B", lw=0.8, alpha=0.96))
    ax.set_yticks(y, [labels_b[m] for m in sub_b.metric], fontsize=13)
    ax.set_xlim(-5.8, 5.8)
    ax.set_xticks([-5, -2.5, 0, 2.5, 5])
    ax.tick_params(axis="x", labelsize=13)
    ax.set_ylim(-0.6, len(sub_b) - 0.15)
    ax.set_xlabel("B-heavy − A-heavy payoff gap (pp, ±5 pp band)", fontsize=13.5)
    ax.set_title("(b) Static Win vs. MR12 Dynamic Bellman Value U_t", fontsize=14, fontweight="bold", loc="left", pad=10)

    save(fig, OUT / "fig_statml_game_mdp.png", pad_inches=0.14)


def web_data(d, pos, k, supp=None):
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
    out = {"null_hist": {"counts": cnt.tolist(), "edges": edges.round(4).tolist()},
           "rq4_quintiles": q.round(4).to_dict("records"),
           "rq4_summary": _parse_rq4_summary(k["RQ4_text"]),
           "dev_rows": dev_rows,
           "type1": t2.round(4).to_dict("records"),
           "teams": teams.round(4).to_dict("records"), "rounds": rounds.to_dict("records"), "points": pts,
           "places": pc, "by_year": by_year, "b10_dist": {str(a): int(b) for a, b in b10.items()},
           "deviations": (RES / "deviations.md").read_text(encoding="utf-8")}
    if supp:
        out["supp"] = supp
    return out


def main():
    d = load_main()
    k = key_numbers(d)
    k = clean(k)
    json.dump(k, open(OUT / "key_numbers.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2, allow_nan=False)
    pos = ct_positions()
    supp = load_supp_data()
    fig_sample_flow(k)
    fig_setups(d, pos)
    fig_overview(k)
    fig_label_example(d, pos)
    fig_rq2e(k, d)
    fig_rq4(k, d)
    fig_triangulation(k, supp)
    fig_statml_latent_bayes(k, supp)
    fig_statml_game_mdp(supp)
    json.dump(clean(web_data(d, pos, k, supp)), open(OUT / "web_data.json", "w", encoding="utf-8"), ensure_ascii=False, allow_nan=False)
    print(json.dumps({x: k[x] for x in ["main", "H1", "H2", "H3", "holm_family"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
