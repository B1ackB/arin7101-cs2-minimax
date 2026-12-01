"""
sup_payoff2x2.py — 补充分析（冻结后追加，GitHub issue #1 扩展）：
1. 下包回合 2×2 矩阵（保留向后兼容，揭示下包碰撞偏倚 collider bias）
2. 全回合开局 15s T 进攻意向 2×2 博弈（n = 14,842, 覆盖率 99.94%，消除下包选择偏倚）
3. 动态 MDP / Bellman 延拓价值检验与存活装备保留检验（回应 01 局限 #1：单回合胜负忽略保枪与经济连动）

全部为探索性/稳健性补充，不进入 Holm 族。
输出：results/supplementary/payoff2x2/
运行：python analysis/sup_payoff2x2.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy import stats
from sklearn.metrics import roc_auc_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, CLEAN, MAP, ROOT  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402
from plotstyle import plt, C, save  # noqa: E402

OUT = ROOT / "results" / "supplementary" / "payoff2x2"
OUT.mkdir(parents=True, exist_ok=True)


def solve_2x2(M):
    """零和 2×2：M[i,j] = CT 胜率（CT 选行 i，T 选列 j）。返回 (CT 选行 1 的概率, T 选列 1 的概率, 博弈值)；
    有纯策略鞍点时返回 None。"""
    a, b, c, d = M[0, 0], M[0, 1], M[1, 0], M[1, 1]
    den = a - b - c + d
    if abs(den) < 1e-12:
        return None
    p = (a - c) / den
    q = (a - b) / den
    if not (0 < p < 1 and 0 < q < 1):
        return None
    v = (a * d - b * c) / den
    return float(p), float(q), float(v)


def _matrix_df(df, row_col, col_col, col_names, split_label=None):
    rows = []
    M = np.zeros((2, 2))
    N = np.zeros((2, 2), dtype=int)
    for s in (0, 1):
        for j, cname in enumerate(col_names):
            g = df[(df[row_col] == s) & (df[col_col] == j)]
            lo, hi = rq1.wilson(int(g.Y.sum()), len(g))
            M[s, j] = g.Y.mean()
            N[s, j] = len(g)
            row = dict(
                S=("B-heavy" if s else "A-heavy"),
                t_strategy=cname,
                n=len(g),
                ct_win=float(g.Y.mean()),
                ct_win_lo=float(lo),
                ct_win_hi=float(hi),
            )
            if split_label is not None:
                row["split"] = split_label
            rows.append(row)
    return pd.DataFrame(rows), M, N


def _fe_adjusted_matrix(df, col_col):
    """控制 half FE 与协变量后的交互回归，构造边际均值中心化的 2×2 调整胜率矩阵。"""
    tmp = df.copy()
    tmp["SxB"] = tmp["S_10"] * tmp[col_col]
    r = rq1.fit_lpm(tmp, s_col="SxB", covs=["S_10", col_col] + rq1.COVS)
    b_s = r["b"][r["names"].index("S_10")]
    b_a = r["b"][r["names"].index(col_col)]
    b_sa = r["b"][r["names"].index("SxB")]
    p00 = tmp.Y.mean() - b_s * tmp.S_10.mean() - b_a * tmp[col_col].mean() - b_sa * tmp["SxB"].mean()
    M_fe = np.array([[p00, p00 + b_a], [p00 + b_s, p00 + b_s + b_a + b_sa]])
    return M_fe, r


def load_t_intent_15s(d):
    """读取 de_dust2 在 t=15s 的 T 方存活位置，计算连续 B-邻近度团队均值 wB_T15。"""
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[(pc.map_name == MAP) & pc.place.isin(["BombsiteA", "BombsiteB"])].set_index("place")
    xA, yA = float(pc.loc["BombsiteA", "X"]), float(pc.loc["BombsiteA", "Y"])
    xB, yB = float(pc.loc["BombsiteB", "X"]), float(pc.loc["BombsiteB", "Y"])

    pos_t = ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & (ds.field("side") == "t") & (ds.field("t") == 15),
        columns=["map_uid", "real_round", "alive", "X", "Y"],
    ).to_pandas()
    pos_t = pos_t[pos_t.alive].copy()
    dA = np.hypot(pos_t.X.to_numpy(float) - xA, pos_t.Y.to_numpy(float) - yA)
    dB = np.hypot(pos_t.X.to_numpy(float) - xB, pos_t.Y.to_numpy(float) - yB)
    pos_t["wB"] = dA / (dA + dB + 1e-12)
    wt = pos_t.groupby(["map_uid", "real_round"])["wB"].mean()
    idx = pd.MultiIndex.from_arrays([d.map_uid, d.real_round])
    return wt.reindex(idx).to_numpy(float)


def _est_P(sub):
    P = np.zeros((9, 9))
    for s in range(9):
        ss = sub[sub.state == s]
        if len(ss) == 0:
            continue
        for sp, cnt in ss.next_state_int.value_counts().items():
            if sp >= 0:
                P[s, int(sp)] = cnt / len(ss)
    return P


def run_bellman_mdp(d):
    """构造 9 状态半场经济 MDP，求解 MR12 有限时域后向归纳值函数 V_h(s) 并检验动态 Bellman 回合收益 U_t。"""
    r_all = pd.read_parquet(
        CLEAN / "rounds.parquet",
        columns=["map_uid", "real_round", "half", "ot_index", "ct_team", "winner_side", "ct_eq", "t_eq", "pistol"],
    )
    r_all = r_all[r_all.map_uid.isin(d.map_uid.unique())].copy()
    r_all["Y"] = (r_all.winner_side == "ct").astype(int)
    r_all["ct_e3"] = np.select([r_all.ct_eq < 2000, r_all.ct_eq < 4000], [0, 1], 2)
    r_all["t_e3"] = np.select([r_all.t_eq < 2000, r_all.t_eq < 4000], [0, 1], 2)
    r_all["state"] = 3 * r_all["ct_e3"] + r_all["t_e3"]
    r_all["seg_id"] = np.where(
        r_all.ot_index == 0,
        r_all.map_uid + "|reg" + r_all.half.astype(str),
        r_all.map_uid + "|ot" + r_all.ot_index.astype(str) + "_t" + r_all.ct_team.astype(str),
    )
    r_all["h"] = np.where(
        r_all.ot_index == 0,
        r_all.real_round - 12 * (r_all.half - 1),
        (r_all.real_round - 25) % 3 + 1,
    )
    r_all = r_all.sort_values(["seg_id", "real_round"]).reset_index(drop=True)
    r_all["next_state"] = r_all.groupby("seg_id")["state"].shift(-1)
    r_all["next_state_int"] = r_all["next_state"].fillna(-1).astype(int)

    reg = r_all[r_all.ot_index == 0]
    ot_df = r_all[r_all.ot_index > 0]
    Ybar_all = np.array([r_all[r_all.state == s].Y.mean() for s in range(9)])
    Ybar_reg = np.array([reg[reg.state == s].Y.mean() for s in range(9)])
    Ybar_ot = np.array([ot_df[ot_df.state == s].Y.mean() if (ot_df.state == s).any() else Ybar_reg[s] for s in range(9)])

    P_all = _est_P(r_all)
    P_reg_lt12 = _est_P(reg[reg.h < 12])
    P_ot_lt3 = _est_P(ot_df[ot_df.h < 3])

    # Action-conditioned transitions on main sample (regulation h < 12)
    r_idx = r_all.set_index(["map_uid", "real_round"])
    idx = pd.MultiIndex.from_arrays([d.map_uid, d.real_round])
    d_mdp = d.copy()
    d_mdp["state"] = r_idx["state"].reindex(idx).to_numpy(int)
    d_mdp["next_state_int"] = r_idx["next_state_int"].reindex(idx).to_numpy(int)
    d_mdp["h"] = r_idx["h"].reindex(idx).to_numpy(int)
    P_A = _est_P(d_mdp[(d_mdp.ot == 0) & (d_mdp.h < 12) & (d_mdp.S_10 == 0)])
    P_B = _est_P(d_mdp[(d_mdp.ot == 0) & (d_mdp.h < 12) & (d_mdp.S_10 == 1)])
    trans_max_diff = float(np.max(np.abs(P_B - P_A)))
    trans_frob_diff = float(np.linalg.norm(P_B - P_A))

    # Survivor equipment retention from player_rounds.parquet
    pr = pd.read_parquet(
        CLEAN / "player_rounds.parquet",
        columns=["map_uid", "real_round", "side", "equip", "survived"],
    )
    pr = pr[pr.map_uid.isin(d.map_uid.unique())].copy()
    pr["surv_eq"] = pr["equip"] * pr["survived"].fillna(0)
    agg = pr.groupby(["map_uid", "real_round", "side"]).agg(
        n_surv=("survived", "sum"),
        surv_eq_sum=("surv_eq", "sum"),
    ).reset_index()
    for side in ("ct", "t"):
        sub = agg[agg.side == side].set_index(["map_uid", "real_round"])
        d_mdp[f"{side}_surv"] = sub["n_surv"].reindex(idx).to_numpy(float)
        d_mdp[f"{side}_surv_eq"] = sub["surv_eq_sum"].reindex(idx).to_numpy(float)
    d_mdp["ct_surv_eq_k"] = d_mdp["ct_surv_eq"] / 1000.0
    d_mdp["net_surv_eq_k"] = (d_mdp["ct_surv_eq"] - d_mdp["t_surv_eq"]) / 1000.0
    d_mdp["net_surv_eq_norm"] = (d_mdp["ct_surv_eq"] - d_mdp["t_surv_eq"]) / 25000.0

    # Static baseline + Bellman dynamic payoffs + survivor metrics
    rq1_rows = [rq1.summarize(rq1.fit_lpm(d_mdp, s_col="S_10"), "Static round win Y_t (primary)",
                              extra={"metric": "Y_t", "gamma": np.nan})]

    s_t = d_mdp["state"].to_numpy(int)
    ns_t = d_mdp["next_state_int"].to_numpy(int)
    h_t = d_mdp["h"].to_numpy(int)
    ot_t = d_mdp["ot"].to_numpy(int)
    ar_idx = np.arange(len(d_mdp))

    bellman_summary = {}
    for gamma in (0.8, 0.9, 1.0):
        # Exact MR12 finite-horizon backward induction: V_13 = 0 (reg), V_4 = 0 (OT)
        V_fh = np.zeros((14, 9))
        for h in range(12, 0, -1):
            Ph = np.zeros((9, 9)) if h == 12 else P_reg_lt12
            V_fh[h] = Ybar_reg + gamma * (Ph @ V_fh[h + 1])

        V_ot = np.zeros((5, 9))
        for h in range(3, 0, -1):
            Ph = np.zeros((9, 9)) if h == 3 else P_ot_lt3
            V_ot[h] = Ybar_ot + gamma * (Ph @ V_ot[h + 1])

        v_next_fh = np.where(
            ot_t == 0,
            np.where(ns_t >= 0, V_fh[np.clip(h_t + 1, 1, 13), np.clip(ns_t, 0, 8)], 0.0),
            np.where(ns_t >= 0, V_ot[np.clip(h_t + 1, 1, 4), np.clip(ns_t, 0, 8)], 0.0),
        )
        ev_next_fh = np.where(
            ot_t == 0,
            np.where(h_t == 12, 0.0, (P_reg_lt12 @ V_fh[np.clip(h_t + 1, 1, 13)].T)[s_t, ar_idx]),
            np.where(h_t == 3, 0.0, (P_ot_lt3 @ V_ot[np.clip(h_t + 1, 1, 4)].T)[s_t, ar_idx]),
        )
        U_fh = d_mdp.Y.to_numpy(float) + gamma * (v_next_fh - ev_next_fh)
        res_fh = rq1.summarize(
            rq1.fit_lpm(d_mdp.assign(Y=U_fh), s_col="S_10"),
            f"Dynamic Bellman payoff U_t (FH, gamma={gamma:.1f})",
            extra={"metric": f"U_fh_g{gamma:.1f}", "gamma": gamma},
        )
        rq1_rows.append(res_fh)

        # Regulation-only sensitivity
        d_reg = d_mdp[ot_t == 0].copy()
        d_reg["Y"] = U_fh[ot_t == 0]
        res_reg = rq1.summarize(
            rq1.fit_lpm(d_reg, s_col="S_10", covs=["ct_eq_z", "t_eq_z", "score_diff"]),
            f"Dynamic Bellman payoff U_t (reg-only, gamma={gamma:.1f})",
            extra={"metric": f"U_fh_reg_g{gamma:.1f}", "gamma": gamma},
        )
        rq1_rows.append(res_reg)

        # Stationary comparison
        V_stat = np.linalg.solve(np.eye(9) - gamma * P_all, Ybar_all)
        bellman_summary[f"gamma_{gamma:.1f}"] = dict(
            V_fh_round2=np.round(V_fh[2], 4).tolist(),
            V_fh_round7=np.round(V_fh[7], 4).tolist(),
            V_fh_round12=np.round(V_fh[12], 4).tolist(),
            V_stationary=np.round(V_stat, 4).tolist(),
            beta_pp=float(res_fh["beta_pp"]),
            ci95=[float(res_fh["ci95_lo"]), float(res_fh["ci95_hi"])],
            p=float(res_fh["p"]),
            tost5_p=float(res_fh["tost5_p"]),
            tost5_equiv=bool(res_fh["tost5_equiv"]),
        )

    # Survivor retention LPMs (stored in JSON & CSV with clear unit note)
    surv_results = {}
    for col, desc in [
        ("ct_surv", "Surviving CT count (players)"),
        ("ct_surv_eq_k", "Surviving CT equipment ($k)"),
        ("net_surv_eq_k", "Net CT-T surviving equipment ($k)"),
        ("net_surv_eq_norm", "Net CT-T surviving equipment (/25k normalized)"),
    ]:
        r_s = rq1.fit_lpm(d_mdp.assign(Y=d_mdp[col]), s_col="S_10")
        s_s = rq1.summarize(r_s, desc, extra={"metric": col, "gamma": np.nan})
        surv_results[col] = dict(
            coef=float(r_s["beta"]),
            se=float(r_s["se"]),
            ci95=[float(s_s["ci95_lo"] / 100.0), float(s_s["ci95_hi"] / 100.0)],
            p=float(s_s["p"]),
            desc=desc,
        )
        if col == "net_surv_eq_norm":
            rq1_rows.append(s_s)

    bellman_df = pd.DataFrame(rq1_rows)
    bellman_df.to_csv(OUT / "bellman_rq1.csv", index=False)

    state_labels = [f"CT={c},T={t}" for c in (0, 1, 2) for t in (0, 1, 2)]
    mdp_json = dict(
        n_total_rounds_used=int(len(r_all)),
        n_main_rounds=int(len(d_mdp)),
        state_labels=state_labels,
        Ybar_reg=np.round(Ybar_reg, 4).tolist(),
        P_reg_lt12=np.round(P_reg_lt12, 4).tolist(),
        transition_action_diff=dict(
            max_abs_diff_P_B_minus_A=trans_max_diff,
            frobenius_norm_P_B_minus_A=trans_frob_diff,
        ),
        bellman_fh=bellman_summary,
        survivor_retention=surv_results,
        note=(
            "9-state economy MDP s_t=(econ3_CT, econ3_T) solved via exact MR12 finite-horizon backward induction "
            "(V_13=0 in regulation, V_4=0 in OT). Dynamic round payoff U_t = Y_t + gamma*(V_{h+1}(s_{t+1}) - "
            "E[V_{h+1}(s_{t+1})|s_t,h_t]) preserves win-probability scale so TOST(±5pp) tests whether multi-round "
            "economic continuation creates any setup gap."
        ),
    )
    json.dump(mdp_json, open(OUT / "bellman_mdp.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return bellman_df, mdp_json


def main():
    d = load_main()

    # ================================================================
    # 1. Planted-only 2x2 (backward compatible, collider-conditioned)
    # ================================================================
    pl = d[d.plant_site.isin(["A", "B"])].copy()
    pl["siteB"] = (pl.plant_site == "B").astype(int)
    pl["SxB"] = pl.S_10 * pl.siteB
    pl["T_win"] = 1 - pl.Y

    rows = []
    M_pl = np.zeros((2, 2))
    for s in (0, 1):
        for j, site in enumerate(["A", "B"]):
            g = pl[(pl.S_10 == s) & (pl.plant_site == site)]
            lo, hi = rq1.wilson(int(g.Y.sum()), len(g))
            M_pl[s, j] = g.Y.mean()
            rows.append(dict(S=("B 侧重" if s else "A 侧重"), plant_site=site, n=len(g),
                             ct_win=g.Y.mean(), ct_win_lo=lo, ct_win_hi=hi))
    mat_pl = pd.DataFrame(rows)
    mat_pl.to_csv(OUT / "matrix.csv", index=False)
    share_pl = pd.crosstab(pl.S_10, pl.plant_site, normalize="index")

    # ================================================================
    # 2. All-round pre-plant T-intent at t=15s (n=14,842, 99.94%)
    # ================================================================
    d["wB_T15"] = load_t_intent_15s(d)
    ar = d[d.wB_T15.notna()].copy()
    ar["T_win"] = 1 - ar.Y

    # Validate T 15s B-proximity against ultimate plant_site on planted rounds
    pl_val = ar[ar.plant_site.isin(["A", "B"])].copy()
    siteB_val = (pl_val.plant_site == "B").astype(int)
    auc_t15 = float(roc_auc_score(siteB_val, pl_val.wB_T15))
    r_pb, p_pb = stats.pointbiserialr(siteB_val, pl_val.wB_T15)

    thr_med = float(ar.wB_T15.median())
    b_plant_rate = float(pl.siteB.mean())
    thr_match = float(ar.wB_T15.quantile(1.0 - b_plant_rate))

    ar["A_T_med"] = (ar.wB_T15 >= thr_med).astype(int)
    ar["A_T_match"] = (ar.wB_T15 >= thr_match).astype(int)

    mat_med, M_med, _ = _matrix_df(ar, "S_10", "A_T_med", ["A-lean (15s)", "B-lean (15s)"], split_label="median")
    mat_match, M_match, _ = _matrix_df(ar, "S_10", "A_T_match", ["A-lean (15s)", "B-lean (15s)"],
                                       split_label="plant_share_matched")
    mat_allround = pd.concat([mat_med, mat_match], ignore_index=True)
    mat_allround.to_csv(OUT / "allround_matrix.csv", index=False)

    share_med = pd.crosstab(ar.S_10, ar.A_T_med, normalize="index")
    share_match = pd.crosstab(ar.S_10, ar.A_T_match, normalize="index")

    # Within-half FE regression tests (planted + all-round)
    reg = []
    r = rq1.fit_lpm(pl.assign(Y=pl.T_win), s_col="siteB")
    reg.append(rq1.summarize(r, "(a) Planted: T equal payoff (plant B - plant A)"))
    for s in (0, 1):
        sub = pl[pl.S_10 == s].assign(Y=lambda x: x.T_win)
        r = rq1.fit_lpm(sub, s_col="siteB")
        reg.append(rq1.summarize(r, f"(a{s}) Planted: T equal payoff, CT {'B-heavy' if s else 'A-heavy'}"))
    r = rq1.fit_lpm(pl, s_col="SxB", covs=["S_10", "siteB"] + rq1.COVS)
    reg.append(rq1.summarize(r, "(b) Planted: interaction S_10 x siteB (CT win)"))
    r = rq1.fit_lpm(pl, s_col="S_10", covs=rq1.COVS)
    reg.append(rq1.summarize(r, "(c) Planted: CT B-heavy - A-heavy gap"))

    for sp_name, col in [("median", "A_T_med"), ("plant_share_matched", "A_T_match")]:
        ar_tmp = ar.copy()
        ar_tmp["SxB"] = ar_tmp.S_10 * ar_tmp[col]
        reg.append(rq1.summarize(
            rq1.fit_lpm(ar_tmp.assign(Y=ar_tmp.T_win), s_col=col),
            f"(d-{sp_name}) All-round 15s: T equal payoff (B-lean - A-lean)",
        ))
        reg.append(rq1.summarize(
            rq1.fit_lpm(ar_tmp, s_col="SxB", covs=["S_10", col] + rq1.COVS),
            f"(e-{sp_name}) All-round 15s: interaction S_10 x A_T (CT win)",
        ))
        reg.append(rq1.summarize(
            rq1.fit_lpm(ar_tmp, s_col="S_10", covs=rq1.COVS),
            f"(f-{sp_name}) All-round 15s: CT B-heavy - A-heavy gap",
        ))
    reg_df = pd.DataFrame(reg)
    reg_df.to_csv(OUT / "within_half_tests.csv", index=False)

    M_fe_med, _ = _fe_adjusted_matrix(ar, "A_T_med")
    M_fe_match, _ = _fe_adjusted_matrix(ar, "A_T_match")

    sol_pl = solve_2x2(M_pl)
    sol_med = solve_2x2(M_med)
    sol_match = solve_2x2(M_match)
    sol_fe_med = solve_2x2(M_fe_med)
    sol_fe_match = solve_2x2(M_fe_match)

    def _sol_dict(sol):
        return None if sol is None else dict(p_ct_B=sol[0], q_t_B=sol[1], value_ct=sol[2])

    info = dict(
        n_planted=int(len(pl)),
        share_planted=float(len(pl) / len(d)),
        matrix_ct_win=M_pl.round(4).tolist(),
        minimax=_sol_dict(sol_pl),
        observed=dict(
            ct_B_all=float(d.S_10.mean()),
            ct_B_planted=float(pl.S_10.mean()),
            t_B_planted=b_plant_rate,
            ct_win_planted=float(pl.Y.mean()),
        ),
        allround_t15=dict(
            n_allround=int(len(ar)),
            coverage=float(len(ar) / len(d)),
            validation_on_planted=dict(
                n_val=int(len(pl_val)),
                auc_wB_T15_vs_plant_site=auc_t15,
                point_biserial_r=float(r_pb),
                point_biserial_p=float(p_pb),
            ),
            median_split=dict(
                threshold_wB_T15=thr_med,
                matrix_ct_win_raw=M_med.round(4).tolist(),
                matrix_ct_win_fe_adjusted=M_fe_med.round(4).tolist(),
                minimax_raw=_sol_dict(sol_med),
                minimax_fe_adjusted=_sol_dict(sol_fe_med),
                obs_t_B_lean_given_A=float(share_med.loc[0, 1]),
                obs_t_B_lean_given_B=float(share_med.loc[1, 1]),
                obs_t_B_lean_overall=float(ar.A_T_med.mean()),
                ct_win_allround=float(ar.Y.mean()),
            ),
            plant_share_matched_split=dict(
                threshold_wB_T15=thr_match,
                matrix_ct_win_raw=M_match.round(4).tolist(),
                matrix_ct_win_fe_adjusted=M_fe_match.round(4).tolist(),
                minimax_raw=_sol_dict(sol_match),
                minimax_fe_adjusted=_sol_dict(sol_fe_match),
                obs_t_B_lean_given_A=float(share_match.loc[0, 1]),
                obs_t_B_lean_given_B=float(share_match.loc[1, 1]),
                obs_t_B_lean_overall=float(ar.A_T_match.mean()),
            ),
        ),
        note="Planted-only matrix suffers from bomb-plant collider bias; all-round t=15s T-intent removes plant selection.",
    )
    json.dump(info, open(OUT / "minimax_2x2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ================================================================
    # 3. Dynamic MDP / Bellman Continuation Payoff
    # ================================================================
    bellman_df, mdp_json = run_bellman_mdp(d)

    print("=== Planted-only 2x2 ===")
    print(mat_pl.to_string(index=False))
    print("=== All-round T-intent (15s, median) 2x2 ===")
    print(mat_med.to_string(index=False))
    print("=== Within-half tests ===")
    print(reg_df[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "n"]].round(3).to_string(index=False))
    print("=== Bellman MDP & Survivor Retention RQ1 ===")
    print(bellman_df[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "tost5_p", "tost5_equiv"]].round(4).to_string(index=False))

    figure(mat_pl, mat_med, pl, ar, bellman_df)


def figure(mat_pl, mat_med, pl, ar, bellman_df):
    fig, axes = plt.subplots(1, 3, figsize=(14.4, 5.2), gridspec_kw={"width_ratios": [1.0, 0.98, 1.05], "wspace": 0.56})

    # (a) Planted-Only vs All-Round 2x2 CT Win Rates with 95% Wilson CI error bars
    ax = axes[0]
    x = np.arange(2)
    w = 0.34
    for s, off, col, lab in [(0, -w / 2, C["A"], "CT A-heavy"), (1, w / 2, C["B"], "CT B-heavy")]:
        sub_pl = mat_pl[mat_pl.S == ("B 侧重" if s else "A 侧重")].reset_index(drop=True)
        y_pl = 100 * sub_pl.ct_win.to_numpy()
        err_pl = np.vstack([100 * (sub_pl.ct_win - sub_pl.ct_win_lo), 100 * (sub_pl.ct_win_hi - sub_pl.ct_win)])
        ax.bar(x + off, y_pl, w, color=col, alpha=0.45, edgecolor=col, lw=1.2, yerr=err_pl, capsize=3.5,
               label=f"{lab} (planted)")

        sub_ar = mat_med[mat_med.S == ("B-heavy" if s else "A-heavy")].reset_index(drop=True)
        y_ar = 100 * sub_ar.ct_win.to_numpy()
        err_ar = np.vstack([100 * (sub_ar.ct_win - sub_ar.ct_win_lo), 100 * (sub_ar.ct_win_hi - sub_ar.ct_win)])
        ax.errorbar(x + off, y_ar, yerr=err_ar, fmt="o", color=col, capsize=3.5, ms=7, lw=2.2,
                    label=f"{lab} (all rounds)")

    ax.set_xticks(x, ["T: A-plant / A-lean", "T: B-plant / B-lean"], fontsize=11.5)
    ax.set_ylabel("CT win rate (%)", fontsize=13)
    ax.set_ylim(10, 63)
    ax.set_title("(a) 2×2 payoffs: planted vs. all rounds", fontsize=14)
    ax.legend(fontsize=9.5, frameon=False, loc="center right", ncol=1)

    # (b) T direction share (Planted B-plant vs All-round 15s B-lean) with 95% Wilson CI
    ax = axes[1]
    x = np.arange(2)
    w = 0.34
    pl_vals, pl_errs = [], []
    ar_vals, ar_errs = [], []
    for s in (0, 1):
        gp = pl[pl.S_10 == s]
        lo, hi = rq1.wilson(int(gp.siteB.sum()), len(gp))
        m_p = gp.siteB.mean()
        pl_vals.append(100 * m_p)
        pl_errs.append([100 * (m_p - lo), 100 * (hi - m_p)])

        ga = ar[ar.S_10 == s]
        lo_a, hi_a = rq1.wilson(int(ga.A_T_match.sum()), len(ga))
        m_a = ga.A_T_match.mean()
        ar_vals.append(100 * m_a)
        ar_errs.append([100 * (m_a - lo_a), 100 * (hi_a - m_a)])

    pl_errs = np.array(pl_errs).T
    ar_errs = np.array(ar_errs).T
    b1 = ax.bar(x - w / 2, pl_vals, w, color=C["T"], alpha=0.85, yerr=pl_errs, capsize=4,
                label="Planted B-site (collider-selected)")
    b2 = ax.bar(x + w / 2, ar_vals, w, color=C["B"], alpha=0.85, yerr=ar_errs, capsize=4,
                label="All-round 15 s B-lean (matched)")
    for rect, err_hi in zip(b1, pl_errs[1]):
        ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + err_hi + 1.2,
                f"{rect.get_height():.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    for rect, err_hi in zip(b2, ar_errs[1]):
        ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + err_hi + 1.2,
                f"{rect.get_height():.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    ax.set_xticks(x, ["vs. CT A-heavy", "vs. CT B-heavy"], fontsize=11.5)
    ax.set_ylabel("T B-direction share (%)", fontsize=13)
    ax.set_ylim(0, 68)
    ax.set_title("(b) T site choice: collider vs. 15 s intent", fontsize=14)
    ax.legend(fontsize=9.5, frameon=False, loc="upper right")

    # (c) Static Y_t vs Dynamic Bellman Continuation Payoff U_t Equal-Payoff comparison
    ax = axes[2]
    keep_metrics = ["Y_t", "U_fh_g0.8", "U_fh_g0.9", "U_fh_g1.0", "net_surv_eq_norm"]
    sub_b = bellman_df[bellman_df.metric.isin(keep_metrics)].copy()
    sub_b["ord"] = sub_b.metric.map({m: i for i, m in enumerate(keep_metrics)})
    sub_b = sub_b.sort_values("ord").reset_index(drop=True)
    y = np.arange(len(sub_b))[::-1]
    labels_b = {
        "Y_t": "Static win Y_t",
        "U_fh_g0.8": "Bellman U_t\n(γ = 0.8)",
        "U_fh_g0.9": "Bellman U_t\n(γ = 0.9)",
        "U_fh_g1.0": "Bellman U_t\n(γ = 1.0)",
        "net_surv_eq_norm": "Net surv. equip.\n(CT − T / $25k)",
    }
    ax.axvspan(-5, 5, color=C["band"], label="±5 pp TOST band")
    ax.axvline(0, color=C["ink"], lw=0.8, ls=":")
    ax.errorbar(sub_b.beta_pp, y, xerr=[sub_b.beta_pp - sub_b.ci95_lo, sub_b.ci95_hi - sub_b.beta_pp],
                fmt="none", ecolor=C["mute"], capsize=4, lw=2.2)
    cols_b = [C["ink"] if m == "Y_t" else C["B"] for m in sub_b.metric]
    ax.scatter(sub_b.beta_pp, y, c=cols_b, s=75, zorder=3)
    for yi, rw in zip(y, sub_b.itertuples()):
        ax.annotate(f"TOST p={rw.tost5_p:.1e}", (rw.beta_pp, yi), xytext=(0, 9), textcoords="offset points",
                    ha="center", fontsize=9.8, color=C["ink"], zorder=5,
                    bbox=dict(facecolor=C["band"], edgecolor="none", alpha=0.92, pad=0.8))
    ax.set_yticks(y, [labels_b[m] for m in sub_b.metric], fontsize=11.5)
    ax.set_xlim(-6, 6)
    ax.set_ylim(-0.6, len(sub_b) - 0.2)
    ax.set_xlabel("B-heavy − A-heavy payoff gap (pp)", fontsize=13)
    ax.set_title("(c) Static vs. dynamic Bellman payoff", fontsize=14)

    fig.suptitle("All-round 2×2 game & MR12 dynamic Bellman continuation confirm equal payoffs",
                 fontsize=16, fontweight="bold", x=0.01, ha="left", y=1.01)
    save(fig, OUT / "fig_payoff2x2.png")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot-only", action="store_true", help="Regenerate fig_payoff2x2.png from saved CSVs")
    args = ap.parse_args()
    if args.plot_only:
        d = load_main()
        pl = d[d.plant_site.isin(["A", "B"])].copy()
        pl["siteB"] = (pl.plant_site == "B").astype(int)
        d["wB_T15"] = load_t_intent_15s(d)
        ar = d[d.wB_T15.notna()].copy()
        ar["A_T_med"] = (ar.wB_T15 >= float(ar.wB_T15.median())).astype(int)
        thr_match = float(ar.wB_T15.quantile(1.0 - float(pl.siteB.mean())))
        ar["A_T_match"] = (ar.wB_T15 >= thr_match).astype(int)
        mat_pl = pd.read_csv(OUT / "matrix.csv")
        mat_all = pd.read_csv(OUT / "allround_matrix.csv")
        mat_med = mat_all[mat_all.split == "median"].copy()
        bellman_df = pd.read_csv(OUT / "bellman_rq1.csv")
        figure(mat_pl, mat_med, pl, ar, bellman_df)
    else:
        main()
