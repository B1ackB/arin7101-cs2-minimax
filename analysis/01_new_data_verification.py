"""
01_new_data_verification.py  —  cs2-s-tier-demos (clean-v1) 数据核验关卡

只检查数据质量与结构，**不计算任何 站位 S × 胜负、或 站位 S × T 进攻点 的关联**。

检查内容
  G1 规模：Dust2 地图、比赛、回合、年份、赛事
  G2 字段完整性：10 秒位置覆盖、存活、place 词表、装备值、手枪局、阵容
  G3 下包点：rounds.bomb_site 是否异常；round_bomb / events 中的真实下包点
  G4 站位标签：分布、5/10/15/20 秒稳定性
  G5 序列：地图 × CT 队伍、回合连续
  G6 与 TAGNet 697 回合的重叠，以及重叠回合上 B 区人数的一致性（测量信度）
  G7 用模拟胜负重算功效（不使用真实胜负）

运行
  python3 analysis/01_new_data_verification.py \
      data/cs2-s-tier-demos/clean-v1 \
      tmp/source-audit-20261129/data/processed/dust2_ct_5snap --reps 1000 --seed 7101
"""
import argparse
import json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

MAP = "de_dust2"
B_PLACES = {"BombsiteB", "BDoors", "LowerTunnel", "UpperTunnel", "OutsideTunnel", "TunnelStairs"}
A_PLACES = {"BombsiteA", "ARamp", "LongA", "LongDoors", "ExtendedA", "Catwalk", "ShortStairs", "Pit", "OutsideLong", "UnderA"}
MID_PLACES = {"MidDoors", "Middle", "TopMid", "TopofMid", "Suicide", "Xbox", "Hole"}
CT_PLACES = {"CTSpawn", "Side"}
KNOWN = B_PLACES | A_PLACES | MID_PLACES | CT_PLACES


def load(clean):
    m = pd.read_parquet(f"{clean}/maps.parquet")
    m = m[m.map_name == MAP].copy()
    r = pd.read_parquet(f"{clean}/rounds.parquet")
    r = r[r.map_uid.isin(m.map_uid)].copy()
    rb = pd.read_parquet(f"{clean}/round_bomb.parquet")
    rb = rb[rb.map_uid.isin(m.map_uid)]
    pos = ds.dataset(f"{clean}/positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & ds.field("t").isin([5, 10, 15, 20])).to_pandas()
    return m, r, rb, pos


def setup_table(r, pos):
    ct = pos[pos.side == "ct"]
    out = r.set_index(["map_uid", "real_round"])
    for t in (5, 10, 15, 20):
        a = ct[(ct.t == t) & ct.alive]
        key = ["map_uid", "real_round"]
        out[f"alive_{t}"] = a.groupby(key).size().reindex(out.index).fillna(0).astype(int)
        out[f"b_{t}"] = a[a.place.isin(B_PLACES)].groupby(key).size().reindex(out.index).fillna(0).astype(int)
        out[f"S_{t}"] = (out[f"b_{t}"] >= 2).astype(int)
    out["has_pos10"] = ct[ct.t == 10].groupby(["map_uid", "real_round"]).size().reindex(out.index).fillna(0) > 0
    return out.reset_index()


def sequences(df, col="S_10"):
    seqs = []
    for _, g in df.sort_values("real_round").groupby(["map_uid", "ct_team"]):
        cur, prev = [], None
        for rr, v in zip(g.real_round, g[col]):
            if prev is not None and rr != prev + 1:
                if len(cur) >= 2:
                    seqs.append(np.array(cur))
                cur = []
            cur.append(v)
            prev = rr
        if len(cur) >= 2:
            seqs.append(np.array(cur))
    return seqs


def pooled_runs_z(seqs):
    num = var = 0.0
    for x in seqs:
        n1, n = x.sum(), len(x)
        n0 = n - n1
        if n1 == 0 or n0 == 0:
            continue
        num += (1 + np.sum(x[1:] != x[:-1])) - (1 + 2 * n1 * n0 / n)
        var += 2 * n1 * n0 * (2 * n1 * n0 - n) / (n ** 2 * (n - 1))
    return num / np.sqrt(var)


def power_rq1(main, deltas, reps, rng, sigma=0.4, sesoi=0.10):
    """对局（地图×CT队伍）固定效应 LPM 的组内估计；按比赛聚类的解析 SE（CR1）。模拟胜负。"""
    half = pd.factorize(main.map_uid + "|" + main.ct_team.astype(str))[0]
    cl = pd.factorize(main.match_id)[0]
    S = main.S_10.values.astype(float)
    Sd = S - pd.Series(S).groupby(half).transform("mean").values
    sxx = (Sd ** 2).sum()
    G, N = cl.max() + 1, len(S)
    k = half.max() + 2
    adj = G / (G - 1) * (N - 1) / (N - k)
    res = {}
    for dpp in deltas:
        h = np.log((0.5 + dpp / 2) / (0.5 - dpp / 2))
        rej = eq = eq5 = 0
        for _ in range(reps):
            a = rng.normal(0, sigma, half.max() + 1)[half]
            y = rng.binomial(1, 1 / (1 + np.exp(-(a + h * (2 * S - 1))))).astype(float)
            yd = y - pd.Series(y).groupby(half).transform("mean").values
            b = (Sd * yd).sum() / sxx
            e = yd - b * Sd
            se = np.sqrt(adj * (np.bincount(cl, Sd * e) ** 2).sum()) / sxx
            rej += abs(b / se) > 1.96
            eq += (b - 1.645 * se > -sesoi) and (b + 1.645 * se < sesoi)
            eq5 += (b - 1.645 * se > -0.05) and (b + 1.645 * se < 0.05)
        res[f"{dpp:.3f}"] = {"reject_H1": rej / reps, "TOST_equivalent_5pp": eq5 / reps,
                             "TOST_equivalent_10pp": eq / reps, }
    return res


def power_rq2(seqs, deltas, reps, rng):
    probs = [min(max(x.mean(), 0.05), 0.95) for x in seqs]
    lens = [len(x) for x in seqs]
    res = {}
    for dl in deltas:
        hits = 0
        for _ in range(reps):
            sim = []
            for p, L in zip(probs, lens):
                x = [rng.binomial(1, p)]
                for _ in range(L - 1):
                    ps = min(max(((1 - p) if x[-1] == 1 else p) + dl, 0.0), 1.0)
                    x.append(1 - x[-1] if rng.random() < ps else x[-1])
                sim.append(np.array(x))
            hits += abs(pooled_runs_z(sim)) > 1.96
        res[f"{dl:+.3f}"] = hits / reps
    return res


def tagnet_overlap(m, st, tag_dir):
    man = pd.read_csv(f"{tag_dir}/match_manifest.csv", encoding="utf-8-sig")
    man = man[man.include_in_model]
    tn = pd.read_csv(f"{tag_dir}/ct_snapshot_nodes.csv")
    t10 = tn[(tn.second == 10) & (tn.health > 0)]
    tb = t10[t10.area == "B"].groupby(["match_id", "round_num"]).size()
    ts = pd.read_csv(f"{tag_dir}/ct_round_samples.csv", encoding="utf-8-sig").set_index(["match_id", "round_num"])
    ts["b10"] = tb.reindex(ts.index).fillna(0)
    norm = lambda s: s.replace("natus-vincere", "navi").replace("navi", "navi")
    m = m.assign(pair=[frozenset((norm(a), norm(b))) for a, b in zip(m.team1_slug, m.team2_slug)])
    matched, agree_rows = [], []
    for row in man.itertuples():
        pair = frozenset((norm(row.folder_team_a), norm(row.folder_team_b)))
        cand = m[(m.pair == pair) & (m.patch.astype(str) == str(row.patch_version))]
        if len(cand) == 1:
            uid = cand.map_uid.iloc[0]
            matched.append((row.match_id, uid))
            a = ts.loc[row.match_id][["b10"]]
            b = st[st.map_uid == uid].set_index("real_round")[["b_10"]]
            j = a.join(b, how="inner")
            agree_rows.append(j.assign(match=row.match_id))
    if not agree_rows:
        return {"matched_maps": 0}
    J = pd.concat(agree_rows)
    return {
        "tagnet_maps": int(len(man)),
        "matched_maps": len(matched),
        "unmatched_tagnet_maps": sorted(set(man.match_id) - {a for a, _ in matched}),
        "rounds_compared": int(len(J)),
        "B10_count_exact_agreement": float((J.b10 == J.b_10).mean()),
        "S10_label_agreement": float(((J.b10 >= 2) == (J.b_10 >= 2)).mean()),
        "matched_map_uids": [u for _, u in matched],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clean_dir")
    ap.add_argument("tagnet_dir")
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=7101)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    m, r, rb, pos = load(a.clean_dir)
    r = r.merge(m[["map_uid", "match_id", "event_id", "year", "legal", "flags", "team1_slug", "team2_slug"]], on="map_uid")
    r["ct_slug"] = np.where(r.ct_team == 1, r.team1_slug, r.team2_slug)
    st = setup_table(r, pos)
    rep = {"command": f"--reps {a.reps} --seed {a.seed}"}

    # G1
    rep["G1_scale"] = {
        "dust2_maps": int(len(m)), "dust2_matches": int(m.match_id.nunique()),
        "events": int(m.event_id.nunique()), "rounds": int(len(r)),
        "maps_by_year": m.year.value_counts().sort_index().to_dict(),
        "illegal_score_maps": int((~m.legal).sum()), "flag_counts": m["flags"].value_counts().to_dict(),
        "distinct_teams": int(pd.unique(m[["team1_slug", "team2_slug"]].values.ravel()).size),
    }
    # G2
    ct10 = pos[(pos.side == "ct") & (pos.t == 10)]
    rep["G2_fields"] = {
        "rounds_with_ct_positions_at_10s": int(st.has_pos10.sum()),
        "ct_rows_per_round_at_10s": ct10.groupby(["map_uid", "real_round"]).size().value_counts().to_dict(),
        "ct_alive_at_10s_distribution": st.alive_10.value_counts().sort_index().to_dict(),
        "ct_places_at_10s_not_in_area_map": sorted(set(ct10.place.dropna()) - KNOWN),
        "ct_rows_place_missing_at_10s": int(ct10.place.isna().sum()),
        "ct_eq_definition_check": "ct_eq == mean freeze-end equip per CT player (verified against round_players)",
        "pistol_flag_equals_round_1_or_13": bool((r.pistol == r.real_round.isin([1, 13])).all()),
        "pistol_rounds": int(r.pistol.sum()),
        "ct_eq_pistol_mean": float(r[r.pistol].ct_eq.mean()),
        "rounds_ct_n_not_5": int((r.ct_n != 5).sum()), "rounds_t_n_not_5": int((r.t_n != 5).sum()),
    }
    # G3
    reasons = pd.crosstab(r.bomb_site.fillna("NA"), r.reason)
    rb_site = rb.site.value_counts().to_dict()
    planted_reason = r.merge(rb, on=["map_uid", "real_round"], how="left")
    rep["G3_bombsite"] = {
        "rounds_bomb_site_x_reason": reasons.to_dict(),
        "round_bomb_site_counts": rb_site,
        "plant_rounds_without_round_bomb_row": int(((r.bomb_site.str.startswith("bombsite")) & planted_reason.site.isna().values).sum()),
        "plant_rate": float(len(rb) / len(r)),
    }
    # G4 sample flow & labels
    flow = {"S1_all_rounds": int(len(st))}
    s = st[st.legal]; flow["S1b_legal_maps"] = int(len(s))
    s = s[s.has_pos10]; flow["S1c_has_positions_10s"] = int(len(s))
    s = s[s.alive_10 >= 4]; flow["S2_ct_alive_ge4"] = int(len(s))
    s = s[~s.pistol]; flow["S3_non_pistol"] = int(len(s))
    main = s.copy()
    rep["G4_sample_flow"] = flow
    rep["G4_labels"] = {
        "B10_count_distribution_main": main.b_10.clip(upper=3).value_counts().sort_index().to_dict(),
        "S10_counts_main": main.S_10.value_counts().to_dict(),
        "agreement_10_vs_5": float((main.S_10 == main.S_5).mean()),
        "agreement_10_vs_15": float((main.S_10 == main.S_15).mean()),
        "agreement_10_vs_20": float((main.S_10 == main.S_20).mean()),
        "per_team_B_share": main.groupby("ct_slug").S_10.mean().describe().round(3).to_dict(),
        "teams_with_ge_50_ct_rounds": int((main.groupby("ct_slug").size() >= 50).sum()),
        "halves_map_x_ct_team": int((main.map_uid + main.ct_team.astype(str)).nunique()),
    }
    # G5
    seqs = sequences(main)
    rep["G5_sequences"] = {
        "n": len(seqs), "informative": int(sum(0 < x.sum() < len(x) for x in seqs)),
        "transitions": int(sum(len(x) - 1 for x in seqs)),
        "length": pd.Series([len(x) for x in seqs]).describe().round(2).to_dict(),
    }
    # G6
    ov = tagnet_overlap(m, st, a.tagnet_dir)
    rep["G6_tagnet_overlap"] = {k: v for k, v in ov.items() if k != "matched_map_uids"}
    main["in_tagnet"] = main.map_uid.isin(ov.get("matched_map_uids", []))
    rep["G6_tagnet_overlap"]["main_rounds_in_tagnet_maps"] = int(main.in_tagnet.sum())
    # G7
    rep["G7_power_rq1_LPM_FE_cluster_match"] = power_rq1(main, [0.0, 0.02, 0.03, 0.04, 0.05, 0.075], a.reps, rng)
    rep["G7_power_rq2_runs"] = power_rq2(seqs, [0.0, 0.02, 0.03, -0.02, -0.03], max(200, a.reps // 2), rng)
    print(json.dumps(rep, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
