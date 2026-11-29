"""
00_feasibility_check.py  —  可行性检查（不查看 setup 与胜负的关联）

用途
----
在冻结分析计划（项目文档/01）之前，只使用以下信息评估可行性：
  * CT setup 的边际分布、标签稳定性、序列长度（不涉及胜负）
  * 原始数据中 bomb_site 字段的异常
  * 基于真实数据结构的模拟功效（胜负是模拟出来的，不使用真实胜负）

刻意不做：任何 setup × winner_side 的交叉表或回归，也不对真实序列做 runs 检验。
真实胜负只在冻结计划后的主分析脚本中使用。

样本规则与 01 §2 一致：
  S2 10 秒存活 CT >= 4；S3 剔除双方 10 秒装备均 <= 6000 的手枪类回合。
  RQ2 序列 = 主样本内 (match, ct_team_key) 回合号连续的片段。

运行（生成 00_feasibility_output.json 所用命令）
----
python3 analysis/00_feasibility_check.py \
    tmp/source-audit-20261129/data/processed/dust2_ct_5snap --reps 1000 --seed 7101
"""
import argparse
import json
import numpy as np
import pandas as pd
import statsmodels.api as sm

AREA_B = "B"
PISTOL_EQUIP_MAX = 6000


def build_rounds(d):
    s = pd.read_csv(f"{d}/ct_round_samples.csv", encoding="utf-8-sig")
    n = pd.read_csv(f"{d}/ct_snapshot_nodes.csv")
    c = pd.read_csv(f"{d}/ct_round_context.csv", encoding="utf-8-sig")
    out = s.set_index("sample_id")
    for sec in (10, 12, 15):
        alive = n[(n.second == sec) & (n.health > 0)]
        out[f"alive_{sec}"] = alive.groupby("sample_id").size().reindex(out.index).fillna(0)
        out[f"b_{sec}"] = alive[alive.area == AREA_B].groupby("sample_id").size().reindex(out.index).fillna(0)
        out[f"S_{sec}"] = (out[f"b_{sec}"] >= 2).astype(int)  # 1 = B-weighted, 0 = A-weighted
    # 含死亡球员的 B 区人数，用于检查死亡处理是否影响标签
    all10 = n[n.second == 10]
    out["b_10_incl_dead"] = all10[all10.area == AREA_B].groupby("sample_id").size().reindex(out.index).fillna(0)
    c10 = c[c.second == 10].set_index("sample_id")
    out = out.join(c10[["ct_econ_type", "t_econ_type", "ct_total_equip", "t_total_equip"]])
    out["pistol_like"] = (out.ct_total_equip <= PISTOL_EQUIP_MAX) & (out.t_total_equip <= PISTOL_EQUIP_MAX)
    out["main"] = (out.alive_10 >= 4) & (~out.pistol_like)
    out["half_id"] = out.match_id + "|" + out.ct_team_key
    return out.reset_index()


def sequences(df, col="S_10"):
    """按 (match, CT 阵容) 切分，并在回合号不连续处断开。返回 list[np.ndarray]."""
    seqs = []
    for _, g in df.sort_values("round_num").groupby(["match_id", "ct_team_key"]):
        cur, prev = [], None
        for r, v in zip(g.round_num, g[col]):
            if prev is not None and r != prev + 1:
                if len(cur) >= 2:
                    seqs.append(np.array(cur))
                cur = []
            cur.append(v)
            prev = r
        if len(cur) >= 2:
            seqs.append(np.array(cur))
    return seqs


def pooled_runs_z(seqs):
    """Wald–Wolfowitz runs test pooled over sequences (conditional on counts)."""
    num, var = 0.0, 0.0
    for x in seqs:
        n1, n = x.sum(), len(x)
        n0 = n - n1
        if n1 == 0 or n0 == 0:
            continue
        runs = 1 + np.sum(x[1:] != x[:-1])
        mu = 1 + 2 * n1 * n0 / n
        v = 2 * n1 * n0 * (2 * n1 * n0 - n) / (n ** 2 * (n - 1))
        num += runs - mu
        var += v
    return num / np.sqrt(var) if var > 0 else np.nan


def power_equal_payoff(main, deltas, reps, rng, sigma_half=0.4, sesoi=0.10):
    """RQ1 主模型的近似：线性概率模型 + (match×CT 阵容) 固定效应，match 聚类稳健 SE。
    模拟胜负：logit P = a_half + half*(2S-1)，a_half 与 S 无关。
    同时报告 TOST（±sesoi，90% CI）在各真实差值下判定“等价”的比例。
    注：正式校准用 wild cluster bootstrap（sim_harness），这里用解析聚类 SE 近似。"""
    S = main.S_10.values.astype(float)
    hid = pd.factorize(main.half_id)[0]
    groups = pd.factorize(main.match_id)[0]
    fe = pd.get_dummies(hid, drop_first=True).values.astype(float)
    X = np.column_stack([np.ones(len(S)), S, fe])
    res = {}
    for dpp in deltas:
        half = np.log((0.5 + dpp / 2) / (0.5 - dpp / 2))
        rej = eq = 0
        for _ in range(reps):
            a = rng.normal(0, sigma_half, hid.max() + 1)[hid]
            p = 1 / (1 + np.exp(-(a + half * (2 * S - 1))))
            y = rng.binomial(1, p).astype(float)
            fit = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": groups})
            b, se = fit.params[1], fit.bse[1]
            rej += fit.pvalues[1] < 0.05
            eq += (b - 1.645 * se > -sesoi) and (b + 1.645 * se < sesoi)
        res[f"{dpp:.2f}"] = {"reject_H1": rej / reps, "TOST_equivalent": eq / reps}
    return res


def power_serial(seqs, deltas, reps, rng):
    """模拟一阶 Markov：P(switch | prev) = P_iid(另一种 setup) + delta。
    delta=0 即序列独立（检查第一类错误）；delta>0 为过度切换，<0 为过度重复。
    pooled runs z 双侧检验（正态近似；正式分析用序列内置换）。"""
    probs = [x.mean() for x in seqs]
    lens = [len(x) for x in seqs]
    res = {}
    for dl in deltas:
        hits = 0
        for _ in range(reps):
            sim = []
            for p, L in zip(probs, lens):
                p = min(max(p, 0.05), 0.95)
                x = [rng.binomial(1, p)]
                for _ in range(L - 1):
                    base = (1 - p) if x[-1] == 1 else p
                    ps = min(max(base + dl, 0.0), 1.0)
                    x.append(1 - x[-1] if rng.random() < ps else x[-1])
                sim.append(np.array(x))
            hits += abs(pooled_runs_z(sim)) > 1.96
        res[f"{dl:+.2f}"] = hits / reps
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("processed_dir")
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=7101)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    df = build_rounds(a.processed_dir)
    main_df = df[df.main].copy()
    seqs = sequences(main_df)
    informative = [x for x in seqs if 0 < x.sum() < len(x)]
    lineup_matches = df.groupby("ct_team_key").match_id.nunique()

    report = {
        "command": f"--reps {a.reps} --seed {a.seed}",
        "n_rounds_all": int(len(df)),
        "n_after_S2_alive_ge4": int((df.alive_10 >= 4).sum()),
        "n_pistol_like_equipment_rule": int(df.pistol_like.sum()),
        "pistol_like_vs_original_flag": pd.crosstab(df.pistol_like, df.pistol_round_flag).to_dict(),
        "n_main_sample": int(len(main_df)),
        "main_S10_counts": main_df.S_10.value_counts().to_dict(),
        "all_S10_counts": df.S_10.value_counts().to_dict(),
        "label_agreement_main_10_vs_12": float((main_df.S_10 == main_df.S_12).mean()),
        "label_agreement_main_10_vs_15": float((main_df.S_10 == main_df.S_15).mean()),
        "label_agreement_all_10_vs_12": float((df.S_10 == df.S_12).mean()),
        "label_agreement_all_10_vs_15": float((df.S_10 == df.S_15).mean()),
        "labels_changed_if_dead_counted": int(((df.b_10_incl_dead >= 2).astype(int) != df.S_10).sum()),
        "rounds_with_fewer_than_5_alive_at_10s": int((df.alive_10 < 5).sum()),
        "main_sequences": len(seqs),
        "main_sequences_informative": len(informative),
        "main_sequence_length_summary": pd.Series([len(x) for x in seqs]).describe().round(2).to_dict(),
        "main_transitions": int(sum(len(x) - 1 for x in seqs)),
        "all_round_sequences": len(sequences(df)),
        "all_round_transitions": int(sum(len(x) - 1 for x in sequences(df))),
        "per_lineup_B_weighted_share_main": main_df.groupby("ct_team_key").S_10.mean().describe().round(3).to_dict(),
        "lineups_in_only_one_match": int((lineup_matches == 1).sum()),
        "rounds_of_single_match_lineups": int(df.ct_team_key.isin(lineup_matches[lineup_matches == 1].index).sum()),
        "n_match_x_lineup_halves_main": int(main_df.half_id.nunique()),
        "bomb_site_by_end_reason": pd.crosstab(df.bomb_site, df.round_end_reason).to_dict(),
        "prev_round_attack_site_counts": df.prev_round_attack_site.value_counts(dropna=False).to_dict(),
    }
    report["equal_payoff_LPM_FE_power"] = power_equal_payoff(main_df, [0.0, 0.05, 0.10, 0.15, 0.20], a.reps, rng)
    report["serial_runs_power_main"] = power_serial(seqs, [0.0, 0.05, 0.10, 0.15, -0.05, -0.10], a.reps, rng)
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
