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

战队实体归一化（2026-11-30 追加，GitHub issue #1/#4）
------------------------------------------------
上游 team1_slug/team2_slug 中同一支战队有多个写法（virtus-pro / virtuspro / virtus.pro，
bc-game / bcgame，gamerlegion / gamer-legion，the-mongolz / themongolz）。去掉非字母数字后相同的 slug
视为同一战队，统一成全库出现次数最多的写法（slug_aliases()）。Dust2 主样本的 CT 队伍数因此从 72 变为 69。
真正不同的队伍（如 imperial 与 imperial-fe）去掉符号后不同，不受影响。

多地图（2026-11-30 追加，issue #1 跨地图复现）
--------------------------------------------
load_main(map_name=...) 按 MAP_CONFIGS 取各图的 B 区 place 集合与阈值。Dust2 的定义与冻结计划完全相同；
Mirage / Inferno 的定义只依据站位分布与时间稳定性选定，没有看胜负（见 results/multimap/notes.md）。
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

# 各地图的“B 侧重”定义：B 区 place 集合 + 阈值（B_10 ≥ threshold → S = 1）
MAP_CONFIGS = {
    "de_dust2": dict(b_places=B_PLACES, threshold=2,
                     note="冻结计划 01 §3.1：B 区（含 B 门与隧道）存活 CT ≥ 2"),
    "de_inferno": dict(b_places={"BombsiteB", "Banana", "Ruins"}, threshold=3,
                       note="B 包点 + 香蕉道 + 废墟（不含 CT 出生点）存活 CT ≥ 3：2B 与 3B（堆 B）之争"),
    "de_mirage": dict(b_places={"BombsiteB", "Truck", "Apartments", "Shop", "Catwalk", "Ladder", "Underpass"},
                      threshold=2,
                      note="B 半场（B 包点、Truck、公寓、商店 + 短道/梯子/下水道）存活 CT ≥ 2。"
                           "上游 Mirage 在 t=10 的 place 词表较粗（没有 Truck/Apartments），只用 B 包点时 κ 不达标"),
    "de_ancient": dict(b_places={"BombsiteB", "Alley", "Ruins", "SideEntrance", "Ramp"},
                       threshold=3,
                       note="B 区（B 包点、Alley、废墟、SideEntrance/Cave、Ramp，X > +425）存活 CT ≥ 3：2B 与 3B 之争"),
    "de_anubis": dict(b_places={"BombsiteB", "BackofB", "Connector", "Bricks", "Alley", "Ruins", "OutsideLong"},
                      threshold=3,
                      note="B 区（B 包点、BackofB、Connector/E-box、Bricks、Alley、废墟、OutsideLong，X ≤ -685）存活 CT ≥ 3"),
}

# 按 (map_uid, team1/team2) 核对选手花名册后的精确修正（先于 slug_aliases 应用）
MAP_TEAM_OVERRIDES = {
    # Match 2391759: Liquid (NAF, EliGE, malbsMd, siuhy, ultimate) vs NIP (Snappi, sjuush, r1nkle, xKacpersky, cairne); Mirage 上 team1/team2 对调
    "2391759_de_ancient": {1: "liquid", 2: "ninjas-in-pyjamas"},
    "2391759_de_mirage": {1: "ninjas-in-pyjamas", 2: "liquid"},
    "2391759_de_nuke": {1: "liquid", 2: "ninjas-in-pyjamas"},
    # Match 2396582: team1/team2 原始值为 None；roster1=BetBoom (zorte, Boombl4, S1ren, Magnojez, d1Ledez), roster2=NIP (Snappi, stavn, sjuush, n0te, xKacpersky)
    "2396582_de_anubis": {1: "betboom", 2: "ninjas-in-pyjamas"},
    "2396582_de_nuke": {1: "betboom", 2: "ninjas-in-pyjamas"},
}

# 显式战队别名（非标点差异导致的拼写错误或战队更名，同队伍同一花名册）
EXPLICIT_SLUG_ALIASES = {
    "themonglz": "the-mongolz",
    "imperial-valkyries": "imperial-fe",
}

TEAM_DISPLAY = {
    "virtus-pro": "Virtus.pro",
    "natus-vincere": "NAVI",
    "ninjas-in-pyjamas": "NIP",
    "the-mongolz": "The MongolZ",
    "bc-game": "BC.Game",
    "g2": "G2",
    "3dmax": "3DMAX",
    "m80": "M80",
    "b8": "B8",
    "9z": "9z",
    "og": "OG",
    "saw": "SAW",
    "big": "BIG",
    "fnatic": "Fnatic",
    "vitality": "Vitality",
    "spirit": "Spirit",
    "faze": "FaZe",
    "mouz": "MOUZ",
    "furia": "FURIA",
    "falcons": "Falcons",
    "liquid": "Liquid",
    "astralis": "Astralis",
    "heroic": "Heroic",
    "eternal-fire": "Eternal Fire",
    "imperial-fe": "Imperial fe",
    "mibr": "MIBR",
    "nrg": "NRG",
    "ence": "ENCE",
    "fut": "FUT",
    "pain": "paiN",
    "tyloo": "TYLOO",
    "gamerlegion": "GamerLegion",
    "parivision": "PARIVISION",
    "betboom": "BetBoom",
    "flyquest": "FlyQuest",
    "passion-ua": "Passion UA",
    "lynn-vision": "Lynn Vision",
    "cloud9": "Cloud9",
    "complexity": "Complexity",
    "ecstatic": "ECSTATIC",
    "hotu": "HOTU",
    "1win": "1WIN",
    "9ine": "9INE",
    "k27": "K27",
    "atox": "ATOX",
    "forze": "FORZE",
    "koi": "KOI",
    "boss": "BOSS",
    "oddik": "ODDIK",
    "amkal": "AMKAL",
    "apogee": "Apogee",
    "jijiehao": "JiJieHao",
    "semperfi": "SemperFi",
    "5star": "5STAR",
    "alternate-attax": "ALTERNATE aTTaX",
}

_cache = {}


def pretty_team(slug):
    """将规范化的战队 slug 转为图表展示名，不改变底层 ct_slug ID。"""
    s = str(slug)
    if s in TEAM_DISPLAY:
        return TEAM_DISPLAY[s]
    return " ".join(w.capitalize() for w in s.split("-"))


def _norm_key(slug):
    return "".join(ch for ch in str(slug).lower() if ch.isalnum())


def slug_aliases(clean=CLEAN):
    """{原始 slug: 规范 slug}。合并标点差异及显式战队别名（如拼写错误与更名）。"""
    if "aliases" in _cache:
        return _cache["aliases"]
    m = pd.read_parquet(clean / "maps.parquet", columns=["team1_slug", "team2_slug"])
    cnt = pd.concat([m.team1_slug, m.team2_slug]).dropna().value_counts()
    canon = {}
    for slug in cnt.index:                      # 按出现次数从多到少
        canon.setdefault(_norm_key(slug), slug)
    al = {slug: canon[_norm_key(slug)] for slug in cnt.index}
    for src, dst in EXPLICIT_SLUG_ALIASES.items():
        al[src] = al.get(dst, dst)
    _cache["aliases"] = al
    return al


def _load_all(clean=CLEAN, map_name=MAP):
    key_ = ("all", map_name)
    if key_ in _cache:
        return _cache[key_]
    b_places = MAP_CONFIGS[map_name]["b_places"]
    al = slug_aliases(clean)
    m = pd.read_parquet(clean / "maps.parquet")
    m = m[m.map_name == map_name].copy()
    m["team1_slug_raw"], m["team2_slug_raw"] = m.team1_slug, m.team2_slug
    for uid, ov in MAP_TEAM_OVERRIDES.items():
        mask = m.map_uid == uid
        if mask.any():
            if 1 in ov:
                m.loc[mask, "team1_slug"] = ov[1]
            if 2 in ov:
                m.loc[mask, "team2_slug"] = ov[2]
    m["team1_slug"] = m.team1_slug.map(al).fillna(m.team1_slug)
    m["team2_slug"] = m.team2_slug.map(al).fillna(m.team2_slug)
    r = pd.read_parquet(clean / "rounds.parquet")
    r = r[r.map_uid.isin(m.map_uid)].copy()
    r = r.merge(m[["map_uid", "match_id", "event_id", "year", "legal", "flags",
                   "team1_slug", "team2_slug"]], on="map_uid", how="left")
    pos = ds.dataset(clean / "positions.parquet").to_table(
        filter=(ds.field("map_name") == map_name) & (ds.field("side") == "ct")
        & ds.field("t").isin([5, 10, 15, 20])).to_pandas()
    key = ["map_uid", "real_round"]
    r = r.set_index(key)
    r["has_pos10"] = pos[pos.t == 10].groupby(key).size().reindex(r.index).fillna(0) > 0
    for t in (5, 10, 15, 20):
        a = pos[(pos.t == t) & pos.alive]
        r[f"alive_{t}"] = a.groupby(key).size().reindex(r.index).fillna(0).astype(int)
        r[f"B_{t}"] = a[a.place.isin(b_places)].groupby(key).size().reindex(r.index).fillna(0).astype(int)
    r = r.reset_index()
    rb = pd.read_parquet(clean / "round_bomb.parquet")
    rb = rb[rb.site.isin(["A", "B"])].drop_duplicates(key)[key + ["site"]].rename(columns={"site": "plant_site"})
    r = r.merge(rb, on=key, how="left")
    _cache[key_] = r
    return r


def sample_flow(clean=CLEAN, map_name=MAP):
    r = _load_all(clean, map_name)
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


def load_main(clean=CLEAN, map_name=MAP):
    """主样本（01 §2 S1–S3），附变量与序列字段。map_name 默认 Dust2（冻结主分析）。"""
    if ("main", map_name) in _cache:
        return _cache[("main", map_name)].copy()
    th = MAP_CONFIGS[map_name]["threshold"]
    r = _load_all(clean, map_name)
    r = r[r.legal & r.has_pos10 & (r.alive_10 >= 4) & (~r.pistol)].copy()
    r["Y"] = (r.winner_side == "ct").astype(int)
    r["ct_slug"] = np.where(r.ct_team == 1, r.team1_slug, r.team2_slug)
    r["t_slug"] = np.where(r.ct_team == 1, r.team2_slug, r.team1_slug)
    r["half_id"] = r.map_uid + "|" + r.ct_team.astype(str)
    for t in (5, 10, 15, 20):
        r[f"S_{t}"] = (r[f"B_{t}"] >= th).astype(int)
    r["S_maj"] = ((r.S_10 + r.S_15 + r.S_20) >= 2).astype(int)
    r["S_3"] = np.select([r.B_10 <= th - 1, r.B_10 == th], [0, 1], 2)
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
    _cache[("main", map_name)] = r
    return r.copy()


if __name__ == "__main__":
    print(sample_flow())
    d = load_main()
    print(d.shape, d.S_10.value_counts().to_dict(), d.seq_id.nunique(), int((d.seq_len >= 2).sum()))
