"""
e1_label_validity.py — 评估层 E1：站位标签 S_10 的测量有效性（只用位置，不用胜负 Y）

内容（对应 项目文档/02_评估框架.md E1）
  1. 时间稳定性：S_10 vs S_5 / S_15 / S_20 / S_maj 的一致率与 Cohen's kappa
  2. 死亡处理：只计存活 vs 计入死亡球员（t=10 所有 CT 行）→ B_10 / S_10 改变的回合数
  3. 人工核验工具包：按 S_10 分层抽 60 回合（种子 7101），画 10 秒 CT 位置（隐藏标签），
     输出答案表与两名评审的空白评分表（rating_sheet.csv）。
     答案表写到 results/e1_answer_key_DO_NOT_OPEN/answer_key.csv（已加入 .gitignore，评审看不到）；
     rating_sheet.csv 已有评分时不会被覆盖。评分完成后运行 python3 analysis/e1_human_kappa.py。
  4. 边界案例：B_10 ∈ {1,2} 且 ≥1 名存活 CT 位于 Mid/CT 区域
  （跨管线一致性已在 01_new_data_verification.py 完成：S_10 一致 99.0%，此处仅引用）

运行：python3 analysis/e1_label_validity.py   → results/e1/
"""
import argparse
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, CLEAN, MAP, B_PLACES, SEED, ROOT  # noqa: E402

OUT = ROOT / "results" / "e1"
KEY_DIR = ROOT / "results" / "e1_answer_key_DO_NOT_OPEN"
MID_PLACES = {"MidDoors", "Middle", "TopMid", "TopofMid", "Suicide", "Xbox", "Hole"}
CT_PLACES = {"CTSpawn", "Side"}
N_REVIEW = 60
# 2026-11-30：第一批 60 回合（R01–R60，种子 7101）的答案表曾进入公开 git 历史，盲评失效。
# 改用新种子重新抽样，并排除第一批回合；新编号为 V01–V60，避免与旧编号混淆。
REVIEW_SEED = 20261130
OLD_SAMPLE = ROOT / "results" / "e1_answer_key_DO_NOT_OPEN" / "answer_key_v1_leaked.csv"
EXCLUDED_V1 = OUT / "excluded_v1_rounds.csv"


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    cats = np.union1d(a, b)
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in cats)
    return (po - pe) / (1 - pe), po


def stability(d):
    rows = []
    for c in ["S_5", "S_15", "S_20", "S_maj"]:
        k, po = kappa(d.S_10, d[c])
        rows.append({"comparison": f"S_10 vs {c}", "n": len(d), "agreement": round(po, 4),
                     "kappa": round(k, 4), "pass_kappa_ge_0.6": bool(k >= 0.6) if c != "S_maj" else None})
    rows.append({"comparison": "S_10 vs TAGNet pipeline (cited from 01/G6, 582 rounds)", "n": 582,
                 "agreement": 0.990, "kappa": None, "pass_kappa_ge_0.6": None})
    return pd.DataFrame(rows)


def load_pos10():
    return ds.dataset(CLEAN / "positions.parquet").to_table(
        filter=(ds.field("map_name") == MAP) & (ds.field("side") == "ct") & (ds.field("t") == 10)
    ).to_pandas()


def dead_check(d, p10):
    key = ["map_uid", "real_round"]
    p = p10.merge(d[key], on=key)
    b_all = p[p.place.isin(B_PLACES)].groupby(key).size()
    b_alive = p[p.place.isin(B_PLACES) & p.alive].groupby(key).size()
    x = d[key + ["B_10", "S_10"]].set_index(key)
    x["B_alive_recomp"] = b_alive.reindex(x.index).fillna(0).astype(int)
    x["B_incl_dead"] = b_all.reindex(x.index).fillna(0).astype(int)
    x["S_incl_dead"] = (x.B_incl_dead >= 2).astype(int)
    n_dead_rows = int((~p.alive).sum())
    n_dead_rounds = int(p[~p.alive].groupby(key).ngroups)
    return pd.DataFrame([{
        "n_rounds": len(x),
        "dead_ct_rows_at_t10": n_dead_rows,
        "rounds_with_any_dead_ct_at_t10": n_dead_rounds,
        "recomputed_alive_B10_matches_data_py": bool((x.B_alive_recomp == x.B_10).all()),
        "B10_changed_when_counting_dead": int((x.B_incl_dead != x.B_10).sum()),
        "S10_changed_when_counting_dead": int((x.S_incl_dead != x.S_10).sum()),
    }])


def boundary(d, p10):
    key = ["map_uid", "real_round"]
    a = p10[p10.alive].merge(d[key + ["B_10", "S_10"]], on=key)
    midct = a[a.place.isin(MID_PLACES | CT_PLACES)].groupby(key).size().rename("n_midct")
    x = d.set_index(key)[["B_10", "S_10", "ct_slug", "year"]].join(midct).fillna({"n_midct": 0})
    x["boundary"] = x.B_10.isin([1, 2]) & (x.n_midct >= 1)
    tab = x.groupby("B_10").agg(n=("boundary", "size"), n_boundary=("boundary", "sum"))
    tab = tab[tab.index.isin([1, 2])].reset_index()
    tab["B_10"] = tab.B_10.astype(str)
    tab.loc[len(tab)] = ["total(1 or 2)", int(tab.n.sum()), int(tab.n_boundary.sum())]
    tab["share_of_main"] = (tab.n_boundary / len(d)).round(4)
    ex = x[x.boundary].reset_index().sample(20, random_state=SEED)[key + ["B_10", "S_10", "n_midct"]]
    return tab, ex


def backdrop():
    """Dust2 背景：随机抽样的所有位置点（灰色密度）+ place 中心点与名称。"""
    pc = pd.read_parquet(CLEAN / "place_centers.parquet")
    pc = pc[pc.map_name == MAP]
    bg = ds.dataset(CLEAN / "positions.parquet").to_table(
        columns=["X", "Y"], filter=(ds.field("map_name") == MAP) & ds.field("t").isin([10, 20, 30])
    ).to_pandas()
    bg = bg.sample(min(len(bg), 400_000), random_state=SEED)
    return pc, bg


def draw(ax, pc, bg, pts, title):
    """官方 Dust2 小地图为底图（assets/radar），红点 = 10 秒时存活 CT。pc、bg 保留参数以兼容旧调用。"""
    from plotstyle import draw_radar, radar_xy
    draw_radar(ax, crop=(30, 1000, 15, 1010))
    x, y = radar_xy(pts.X.values, pts.Y.values)
    ax.scatter(x, y, s=80, c="#E8173A", edgecolors="white", linewidths=1.3, zorder=5)
    for i, (xi, yi) in enumerate(zip(x, y), 1):
        ax.text(xi + 12, yi - 12, str(i), fontsize=8, color="white", fontweight="bold", zorder=6)
    ax.set_title(title, fontsize=10)


def review_kit(d, p10, regen_review=False):
    key = ["map_uid", "real_round"]
    rng = np.random.default_rng(REVIEW_SEED)
    old = set()
    excl_path = OLD_SAMPLE if OLD_SAMPLE.exists() else EXCLUDED_V1
    if excl_path.exists():
        o = pd.read_csv(excl_path)
        old = set(zip(o.map_uid, o.real_round))
    fresh = ~pd.Series(list(zip(d.map_uid, d.real_round)), index=d.index).isin(old)
    picks = []
    for s in (0, 1):
        idx = d.index[(d.S_10 == s) & fresh].values
        picks.append(d.loc[rng.choice(idx, N_REVIEW // 2, replace=False)])
    smp = pd.concat(picks).sample(frac=1, random_state=REVIEW_SEED).reset_index(drop=True)
    smp["review_id"] = [f"V{i:02d}" for i in range(1, len(smp) + 1)]
    assert not (set(zip(smp.map_uid, smp.real_round)) & old), "新样本不得与已泄露的第一批重叠"
    img = OUT / "review_images"; img.mkdir(parents=True, exist_ok=True)
    if regen_review or not (img / "V01.png").exists():
        pc, bg = backdrop()
        for f_old in img.glob("*.png"):          # 清掉旧图（含已泄露批次 R01–R60）
            f_old.unlink()
        alive = p10[p10.alive]
        sheets = [plt.subplots(3, 4, figsize=(16, 13)) for _ in range(len(smp) // 12)]
        for i, r in smp.iterrows():
            pts = alive[(alive.map_uid == r.map_uid) & (alive.real_round == r.real_round)]
            title = f"{r.review_id}  (CT alive at 10s: {len(pts)})"
            fig, ax = plt.subplots(figsize=(7, 7))
            draw(ax, pc, bg, pts, title)
            fig.tight_layout(); fig.savefig(img / f"{r.review_id}.png", dpi=110); plt.close(fig)
            sf, sa = sheets[i // 12]
            draw(sa.flat[i % 12], pc, bg, pts, title)
        for j, (sf, sa) in enumerate(sheets, 1):
            sf.suptitle(f"Dust2 CT positions at 10s after freeze end - sheet {j} (label hidden)", fontsize=13)
            sf.tight_layout(); sf.savefig(OUT / f"review_sheet_{j}.png", dpi=90); plt.close(sf)
    KEY_DIR.mkdir(exist_ok=True)
    smp[["review_id"] + key + ["ct_slug", "B_10", "S_10"]].to_csv(
        KEY_DIR / "answer_key.csv", index=False, lineterminator="\n"
    )
    sheet = OUT / "rating_sheet.csv"
    cur = pd.read_csv(sheet, dtype=str) if sheet.exists() else None
    if cur is not None and list(cur.review_id) == list(smp.review_id):
        if cur.iloc[:, 1:3].notna().any().any():
            print("rating_sheet.csv 已有评分，保留不覆盖")
        else:
            print("rating_sheet.csv 已存在且编号一致，保留不覆盖")
    else:
        rs = pd.DataFrame({"review_id": smp.review_id})
        for rater in ("rater1", "rater2"):
            rs[f"{rater}_judgment(A/B/U)"] = ""
        rs["notes"] = ""
        rs.to_csv(sheet, index=False, lineterminator="\n")
    return smp


def main(regen_review=False):
    OUT.mkdir(parents=True, exist_ok=True)
    d = load_main()
    p10 = load_pos10()
    st = stability(d); st.to_csv(OUT / "kappa_stability.csv", index=False, lineterminator="\n"); print(st.to_string())
    dc = dead_check(d, p10); dc.to_csv(OUT / "dead_player_check.csv", index=False, lineterminator="\n"); print(dc.T)
    bt, ex = boundary(d, p10)
    bt.to_csv(OUT / "boundary_cases_summary.csv", index=False, lineterminator="\n")
    ex.to_csv(OUT / "boundary_cases_examples.csv", index=False, lineterminator="\n")
    print(bt.to_string())
    smp = review_kit(d, p10, regen_review=regen_review)
    print("review sample S_10 counts:", smp.S_10.value_counts().to_dict())
    pd.crosstab(d.B_10.clip(upper=4), d.S_10).to_csv(OUT / "B10_distribution.csv", lineterminator="\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--regen-review", action="store_true", help="重新生成 V01..V60.png 与 review_sheet_*.png")
    main(regen_review=ap.parse_args().regen_review)
