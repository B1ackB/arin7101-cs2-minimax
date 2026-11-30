"""
data.py — 共享数据模块（所有 RQ 脚本必须从这里取数据，保证定义一致）

实现 项目文档/01_分析计划_预注册.md 的 §2 样本规则与 §3 变量定义。

用法
----
    import sys; sys.path.insert(0, "analysis")
    from data import load_main, sample_flow
    df = load_main()            # 主样本（14,851 回合），一行一个 CT 回合
    flow = sample_flow()        # 样本流各步剩余回合数

主要列
------
map_uid, match_id, event_id, year, real_round, ct_team(1/2), ct_slug, t_slug,
half_id (= map_uid|ct_team, 对局单元), Y (CT 胜=1),
B_5/B_10/B_15/B_20, alive_10, S_10 (主定义), S_15, S_20, S_maj, S_3,
ct_eq, t_eq (冻结结束人均装备), ct_eq_z, t_eq_z (主样本内标准化),
econ2 (ct_eq>=4000), econ3 (0:<2000,1:2000-4000,2:>=4000), both_full,
score_diff (CT-T 开局前比分), ot (加时), restart (地图有 restart 标记),
seq_id (序列编号，S4 规则), seq_pos (序列内位置，0 起),
S_lag1, S_lag2, Y_lag1 (同一序列内上一/上二回合；无则 NaN),
plant_site ('A'/'B'/NaN，来自 round_bomb，未下包为 NaN)
"""
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "cs2-s-tier-demos" / "clean-v1"
MAP = "de_dust2"
B_PLACES = {"BombsiteB", "BDoors", "LowerTunnel", "UpperTunnel", "OutsideTunnel", "TunnelStairs"}
FULL_BUY = 4000
SEED = 7101

_cache = {}


def _load_all(clean=CLEAN):
    if "all" in _cache:
        return _cache["all"]
    m = pd.read_parquet(clean / "maps.parquet")
    m = m[m.map_name == MAP].copy()
    r = pd.read_parquet(clean / "rounds.parquet")
    r = r[r.map_uid.isin(m.map_uid)].copy()
    r = r.merge(m[["map_uid", "match_id", "event_id", "year", "legal", "flags",
                   "team1_slug", "team2_slug"]], on="map_uid", how="left")
    pos = ds.dataset(clean / "positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & (ds.field("side") == "ct")
        & ds.field("t").isin([5, 10, 15, 20])).to_pandas()
    key = ["map_uid", "real_round"]
    r = r.set_index(key)
    r["has_pos10"] = pos[pos.t == 10].groupby(key).size().reindex(r.index).fillna(0) > 0
    for t in (5, 10, 15, 20):
        a = pos[(pos.t == t) & pos.alive]
        r[f"alive_{t}"] = a.groupby(key).size().reindex(r.index).fillna(0).astype(int)
        r[f"B_{t}"] = a[a.place.isin(B_PLACES)].groupby(key).size().reindex(r.index).fillna(0).astype(int)
    r = r.reset_index()
    rb = pd.read_parquet(clean / "round_bomb.parquet")
    rb = rb[rb.site.isin(["A", "B"])].drop_duplicates(key)[key + ["site"]].rename(columns={"site": "plant_site"})
    r = r.merge(rb, on=key, how="left")
    _cache["all"] = r
    return r


def sample_flow(clean=CLEAN):
    r = _load_all(clean)
    f = {"S1_all": len(r)}
    r = r[r.legal]; f["S1b_legal"] = len(r)
    r = r[r.has_pos10]; f["S1c_pos10"] = len(r)
    r = r[r.alive_10 >= 4]; f["S2_alive_ge4"] = len(r)
    r = r[~r.pistol]; f["S3_non_pistol"] = len(r)
    return f


def _add_sequences(df):
    df = df.sort_values(["map_uid", "ct_team", "real_round"]).copy()
    new = (df.map_uid != df.map_uid.shift()) | (df.ct_team != df.ct_team.shift()) | \
          (df.real_round != df.real_round.shift() + 1)
    df["seq_id"] = new.cumsum() - 1
    df["seq_pos"] = df.groupby("seq_id").cumcount()
    g = df.groupby("seq_id")
    df["S_lag1"] = g.S_10.shift(1)
    df["S_lag2"] = g.S_10.shift(2)
    df["Y_lag1"] = g.Y.shift(1)
    seq_len = g.S_10.transform("size")
    df["seq_len"] = seq_len
    return df


def load_main(clean=CLEAN):
    """主样本（01 §2 S1–S3），附变量与序列字段。"""
    if "main" in _cache:
        return _cache["main"].copy()
    r = _load_all(clean)
    r = r[r.legal & r.has_pos10 & (r.alive_10 >= 4) & (~r.pistol)].copy()
    r["Y"] = (r.winner_side == "ct").astype(int)
    r["ct_slug"] = np.where(r.ct_team == 1, r.team1_slug, r.team2_slug)
    r["t_slug"] = np.where(r.ct_team == 1, r.team2_slug, r.team1_slug)
    r["half_id"] = r.map_uid + "|" + r.ct_team.astype(str)
    for t in (5, 10, 15, 20):
        r[f"S_{t}"] = (r[f"B_{t}"] >= 2).astype(int)
    r["S_maj"] = ((r.S_10 + r.S_15 + r.S_20) >= 2).astype(int)
    r["S_3"] = np.select([r.B_10 <= 1, r.B_10 == 2], [0, 1], 2)
    ct_score = np.where(r.ct_team == 1, r.score1_before, r.score2_before)
    t_score = np.where(r.ct_team == 1, r.score2_before, r.score1_before)
    r["score_diff"] = ct_score - t_score
    r["ot"] = (r.ot_index > 0).astype(int)
    r["restart"] = r["flags"].fillna("").str.contains("restart")
    r["econ2"] = (r.ct_eq >= FULL_BUY).astype(int)
    r["econ3"] = np.select([r.ct_eq < 2000, r.ct_eq < FULL_BUY], [0, 1], 2)
    r["both_full"] = ((r.ct_eq >= FULL_BUY) & (r.t_eq >= FULL_BUY)).astype(int)
    for c in ("ct_eq", "t_eq"):
        r[f"{c}_z"] = (r[c] - r[c].mean()) / r[c].std()
    r = _add_sequences(r)
    keep = ["map_uid", "match_id", "event_id", "year", "real_round", "half", "ot_index", "ct_team",
            "ct_slug", "t_slug", "half_id", "Y", "winner_side", "reason",
            "alive_10", "B_5", "B_10", "B_15", "B_20", "S_5", "S_10", "S_15", "S_20", "S_maj", "S_3",
            "ct_eq", "t_eq", "ct_eq_z", "t_eq_z", "econ2", "econ3", "both_full",
            "score_diff", "ot", "restart", "plant_site",
            "seq_id", "seq_pos", "seq_len", "S_lag1", "S_lag2", "Y_lag1"]
    r = r[keep].reset_index(drop=True)
    _cache["main"] = r
    return r.copy()


if __name__ == "__main__":
    print(sample_flow())
    d = load_main()
    print(d.shape, d.S_10.value_counts().to_dict(), d.seq_id.nunique(), int((d.seq_len >= 2).sum()))
