"""
e1_human_kappa.py — E1 人工核验收尾：两名评审独立填写 results/e1/rating_sheet.csv 后运行

    python3 analysis/e1_human_kappa.py

读取评分表与 results/e1_answer_key_DO_NOT_OPEN/answer_key.csv，计算：
  * 评审 1、评审 2 各自与 S_10 的一致率和 Cohen's κ（“U = 无法判断”的回合单独计数，不计入 κ）
  * 两名评审之间的 κ（只用两人都给出 A/B 的回合）
通过标准（02 E1）：人工与 S_10 的 κ ≥ 0.7。输出 results/e1/human_kappa.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "results/e1/rating_sheet.csv"
KEY = ROOT / "results/e1_answer_key_DO_NOT_OPEN/answer_key.csv"


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in np.union1d(a, b))
    return (po - pe) / (1 - pe) if pe < 1 else np.nan, po


def main():
    rs = pd.read_csv(SHEET, dtype=str)
    c1, c2 = rs.columns[1], rs.columns[2]
    for c in (c1, c2):
        rs[c] = rs[c].fillna("").str.strip().str.upper()
    filled = (rs[c1] != "") & (rs[c2] != "")
    if not filled.all():
        sys.exit(f"评分未完成：还有 {int((~filled).sum())} 行缺少评分")
    bad = ~rs[[c1, c2]].isin(["A", "B", "U"]).all(axis=1)
    if bad.any():
        sys.exit(f"只允许 A / B / U，问题行：{rs.review_id[bad].tolist()}")
    key = pd.read_csv(KEY)
    d = rs.merge(key[["review_id", "S_10"]], on="review_id")
    d["label"] = np.where(d.S_10 == 1, "B", "A")
    rows = []
    for name, c in (("评审 1 vs S_10", c1), ("评审 2 vs S_10", c2)):
        m = d[c] != "U"
        k, po = kappa(d.loc[m, c], d.loc[m, "label"])
        rows.append(dict(comparison=name, n_used=int(m.sum()), n_unsure=int((~m).sum()),
                         agreement=round(po, 4), kappa=round(k, 4), pass_kappa_ge_0_7=bool(k >= 0.7)))
    m = (d[c1] != "U") & (d[c2] != "U")
    k, po = kappa(d.loc[m, c1], d.loc[m, c2])
    rows.append(dict(comparison="评审 1 vs 评审 2", n_used=int(m.sum()), n_unsure=int((~m).sum()),
                     agreement=round(po, 4), kappa=round(k, 4), pass_kappa_ge_0_7=None))
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "results/e1/human_kappa.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
