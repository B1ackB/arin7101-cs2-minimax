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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, sample_flow, CLEAN, ROOT, SEED  # noqa: E402

RES = ROOT / "results"
OUT = RES / "summary"
OUT.mkdir(parents=True, exist_ok=True)

for f in ["Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Zen Hei", "PingFang SC", "Heiti SC", "Arial Unicode MS"]:
    from matplotlib import font_manager
    if any(f in x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [f, "DejaVu Sans"]
        break
plt.rcParams.update({"font.size": 13, "axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False})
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
    b = json.load(open(RES / "rq2/rq2b_permutation.json"))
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
               "wcb_p": f(r1.wcr_p), "n": int(r1.n), "mde80_calibrated_pp": f(100 * p1pc.MDE80_2way_t71.iloc[0])},
        "H2": {"Z": f(h2["Z"]), "p": f(h2["p_perm_strat"]), "p_eqtail": f(h2["p_perm_strat_eqtail"]),
               "p_holm": f(p_holm[1]), "switch_obs": f(h2["switch_rate_obs"]), "switch_null": f(h2["switch_rate_null_strat_analytic"]),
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
    labels = ["Dust2 全部回合", "比分合法", "10 秒有位置", "存活 CT ≥ 4", "剔除手枪局\n(主样本)"]
    vals = list(fl.values())
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.barh(labels[::-1], vals[::-1], color=[C_B] + [C_GREY] * 4)
    for i, v in enumerate(vals[::-1]):
        ax.text(v + 150, i, f"{v:,}", va="center", fontsize=12)
    ax.set_xlim(0, max(vals) * 1.15)
    ax.set_xlabel("回合数")
    ax.set_title(f"样本流：{k['main']['maps']} 张地图 · {k['main']['seq']:,} 条序列 · {k['main']['transitions']:,} 次转移", fontsize=13)
    fig.tight_layout(); fig.savefig(OUT / "fig_sample_flow.png", dpi=200); plt.close(fig)


def ct_positions():
    return ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == "de_dust2") & (ds.field("side") == "ct") & (ds.field("t") == 10)
    ).to_pandas()[["map_uid", "real_round", "X", "Y", "place", "alive"]]


def fig_setups(d, pos):
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[pc.map_name == "de_dust2"]
    rng = np.random.default_rng(SEED)
    fig, axes = plt.subplots(1, 2, figsize=(12, 6))
    bg = pos[pos.alive].sample(60000, random_state=SEED)
    for ax, s, name, col in [(axes[0], 0, "A 侧重（B 区 ≤ 1 人）", C_A), (axes[1], 1, "B 侧重（B 区 ≥ 2 人）", C_B)]:
        ax.hexbin(bg.X, bg.Y, gridsize=70, cmap="Greys", bins="log", mincnt=1, alpha=0.55)
        x0, x1, y0, y1 = bg.X.min(), bg.X.max(), bg.Y.min(), bg.Y.max()
        for _, p in pc.iterrows():
            if p.n > 2000 and x0 <= p.X <= x1 and y0 <= p.Y <= y1:
                ax.text(p.X, p.Y, p.place, fontsize=7.5, color="#555", ha="center", clip_on=True)
        ax.set_xlim(x0 - 100, x1 + 100); ax.set_ylim(y0 - 100, y1 + 100)
        ids = d[(d.S_10 == s) & (d.alive_10 == 5)].sample(3, random_state=int(rng.integers(1e6)))
        for j, (_, row) in enumerate(ids.iterrows()):
            q = pos[(pos.map_uid == row.map_uid) & (pos.real_round == row.real_round) & pos.alive]
            ax.scatter(q.X, q.Y, s=90, color=col, edgecolor="white", lw=1.2, marker="osD"[j], zorder=3,
                       label=f"{row.ct_slug} r{row.real_round}")
        ax.set_title(name, color=col, fontsize=14)
        ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
        ax.legend(loc="lower left", fontsize=9, frameon=False)
    fig.suptitle("冻结结束后 10 秒的 CT 位置（灰色底图 = 全部回合 CT 位置密度）", fontsize=13)
    fig.tight_layout(); fig.savefig(OUT / "fig_setup_examples.png", dpi=200); plt.close(fig)


def fig_overview(k):
    h1, h2, h3 = k["H1"], k["H2"], k["H3"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), constrained_layout=True)
    ax = axes[0]
    ax.axvspan(-5, 5, color="#C6E0B4", alpha=0.7)
    ax.errorbar([h1["beta_pp"]], [0], xerr=[[h1["beta_pp"] - h1["ci95"][0]], [h1["ci95"][1] - h1["beta_pp"]]],
                fmt="o", color=C_B, capsize=6, ms=9)
    ax.axvline(0, color="k", lw=0.8); ax.set_xlim(-8, 8); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.6, "绿色 = 等价带 ±5pp", ha="center", fontsize=10, color="#3A6B35")
    ax.set_title(f"RQ1 等收益\nβ1 = {h1['beta_pp']:+.2f}pp，Holm p = {h1['p_holm']:.2f}", fontsize=12)
    ax.set_xlabel("B 侧重 − A 侧重 的 CT 胜率差（pp）")
    ax = axes[1]
    lo, hi = h2["effect_ci"]
    ax.axvspan(-1.6, 1.6, color="#EFEFEF")
    ax.errorbar([h2["effect_pp"]], [0], xerr=[[h2["effect_pp"] - lo], [hi - h2["effect_pp"]]], fmt="o", color=C_A, capsize=6, ms=9)
    ax.axvline(0, color="k", lw=0.8); ax.set_xlim(-4, 4); ax.set_ylim(-1, 1); ax.set_yticks([])
    ax.text(0, 0.6, "灰色 = 80% 功效 MDE ±1.6pp", ha="center", fontsize=10, color="#666")
    ax.set_title(f"RQ2 序列独立\n超额切换 = {h2['effect_pp']:+.2f}pp，Holm p = {h2['p_holm']:.2f}", fontsize=12)
    ax.set_xlabel("观测切换率 − 独立期望（pp）")
    ax = axes[2]
    m = {r["comparison"]: r for r in k["RQ3_comparisons"] if r["cv"] == "map_10fold"}
    rows = [("队伍比例 vs 全局 (M1/M0)", m["M1 vs M0"], C_GREY), ("+状态与本场倾向 (M2/M1)", m["M2 vs M1"], C_GREY),
            ("+近期历史 (M3/M2) = H3", m["M3 vs M2"], "#7F6000")]
    for i, (lab, r, c) in enumerate(rows):
        y = 2 - i
        ax.errorbar([100 * r["LLS"]], [y], xerr=[[100 * (r["LLS"] - r["LLS_lo95"])], [100 * (r["LLS_hi95"] - r["LLS"])]],
                    fmt="o", color=c, capsize=5, ms=8)
    ax.set_yticks([2, 1, 0]); ax.set_yticklabels([r[0] for r in rows], fontsize=10)
    ax.axvline(0, color="k", lw=0.8); ax.set_xlim(-0.3, 1.5); ax.set_ylim(-0.6, 2.6)
    ax.set_title(f"RQ3 超额可预测性\nLLS = {h3['LLS_pct']:.3f}%，Holm p = {h3['p_holm']:.2f}", fontsize=12)
    ax.set_xlabel("log-loss 技能分（%）")
    fig.suptitle("三个主假设均未被拒绝：职业 CT 站位与 minimax 预测一致", fontsize=14)
    fig.savefig(OUT / "fig_overview.png", dpi=200); plt.close(fig)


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
    bg = pos.sample(20000, random_state=SEED)[["X", "Y"]].round(0).values.tolist()
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[(pc.map_name == "de_dust2") & (pc.n > 2000)][["place", "X", "Y"]].round(0).values.tolist()
    by_year = d.groupby("year").agg(rounds=("Y", "size"), maps=("map_uid", "nunique"), B_share=("S_10", "mean"),
                                    ct_win=("Y", "mean")).round(3).reset_index().to_dict("records")
    b10 = d.B_10.clip(upper=4).value_counts().sort_index().to_dict()
    null = np.load(RES / "rq2/h2_null_strat.npy")
    cnt, edges = np.histogram(null, bins=48)
    q = pd.read_csv(RES / "rq3/rq4_quintiles.csv")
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
            "background": bg, "places": pc, "by_year": by_year, "b10_dist": {str(a): int(b) for a, b in b10.items()},
            "deviations": (RES / "deviations.md").read_text(encoding="utf-8")}


def main():
    d = load_main()
    k = key_numbers(d)
    k = clean(k)
    json.dump(k, open(OUT / "key_numbers.json", "w"), ensure_ascii=False, indent=2, allow_nan=False)
    pos = ct_positions()
    fig_sample_flow(k)
    fig_setups(d, pos)
    fig_overview(k)
    json.dump(clean(web_data(d, pos, k)), open(OUT / "web_data.json", "w"), ensure_ascii=False, allow_nan=False)
    print(json.dumps({x: k[x] for x in ["main", "H1", "H2", "H3", "holm_family"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
