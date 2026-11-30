"""
sup_payoff2x2.py — 补充分析（冻结后追加，GitHub issue #1 的剩余部分）：CT 站位 × T 下包点 的 2×2 收益矩阵

issue #1 想通过重新解析 demo 修复 bomb_site，从而估计 2×2 收益矩阵。主数据换成 cs2-s-tier-demos 后，
round_bomb.site 已经给出真实下包点（data.load_main() 的 plant_site），不需要再解析 demo。

内容（全部为探索性、描述性，不进入任何 Holm 族）
------------------------------------------------
1. 2×2 矩阵：下包回合中，CT 站位 S（A/B 侧重）× 下包点（A/B）的回合数、CT 胜率（Wilson 95% 区间）。
2. 对局内比较（LPM + 对局 FE + 地图×队伍双向聚类，与 RQ1 主模型同一套工具）：
   (a) T 方等收益：下包回合中，下 B 与下 A 的 T 胜率差；
   (b) 交互：Y ~ S + siteB + S×siteB —— “CT 重兵的一侧，T 去打是否更吃亏”。
3. 由 2×2 矩阵解出的 minimax 混合比例（零和 2×2 博弈的闭式解）与实际比例对照（纯描述）。

**局限（必须披露）：** 只有下包回合（约 54%）能观察到进攻点；是否下包本身受双方行为影响，存在选择偏差。
下包点是 10 秒之后的结果，T 可能是看到 CT 站位后才决定去哪边，所以这里的“T 策略”是“实现的进攻点”，
不是回合开始时的计划。
输出：results/supplementary/payoff2x2/
运行：python3 analysis/sup_payoff2x2.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, ROOT  # noqa: E402
import rq1_equal_payoff as rq1  # noqa: E402

from plotstyle import plt, C, W169, save  # noqa: E402

OUT = ROOT / "results" / "supplementary" / "payoff2x2"
OUT.mkdir(parents=True, exist_ok=True)


def solve_2x2(M):
    """零和 2×2：M[i,j] = CT 胜率（CT 选行 i，T 选列 j）。返回 (CT 选行 1 的概率, T 选列 1 的概率, 博弈值)；
    有纯策略鞍点时返回 None。"""
    a, b, c, d = M[0, 0], M[0, 1], M[1, 0], M[1, 1]
    den = a - b - c + d
    if abs(den) < 1e-12:
        return None
    p = (a - c) / den          # CT 选行 1（B 侧重）的概率，使 T 两列无差异
    q = (a - b) / den          # T 选列 1（下 B）的概率，使 CT 两行无差异
    if not (0 < p < 1 and 0 < q < 1):
        return None
    v = (a * d - b * c) / den
    return float(p), float(q), float(v)


def main():
    d = load_main()
    pl = d[d.plant_site.isin(["A", "B"])].copy()
    pl["siteB"] = (pl.plant_site == "B").astype(int)
    pl["SxB"] = pl.S_10 * pl.siteB
    pl["T_win"] = 1 - pl.Y

    # 1. 矩阵
    rows = []
    M = np.zeros((2, 2))
    for s in (0, 1):
        for j, site in enumerate(["A", "B"]):
            g = pl[(pl.S_10 == s) & (pl.plant_site == site)]
            lo, hi = rq1.wilson(int(g.Y.sum()), len(g))
            M[s, j] = g.Y.mean()
            rows.append(dict(S=("B 侧重" if s else "A 侧重"), plant_site=site, n=len(g),
                             ct_win=g.Y.mean(), ct_win_lo=lo, ct_win_hi=hi))
    mat = pd.DataFrame(rows)
    mat.to_csv(OUT / "matrix.csv", index=False)
    print(mat.to_string(index=False))
    share = pd.crosstab(pl.S_10, pl.plant_site, normalize="index")
    print("T 下包点比例 | S：\n", share)

    # 2. 对局内比较
    reg = []
    r = rq1.fit_lpm(pl.assign(Y=pl.T_win), s_col="siteB")
    reg.append(rq1.summarize(r, "(a) T 方等收益：下 B − 下 A 的 T 胜率差（下包回合）"))
    for s in (0, 1):
        sub = pl[pl.S_10 == s].assign(Y=lambda x: x.T_win)
        r = rq1.fit_lpm(sub, s_col="siteB")
        reg.append(rq1.summarize(r, f"(a{s}) 同上，仅 CT {'B' if s else 'A'} 侧重回合"))
    r = rq1.fit_lpm(pl, s_col="SxB", covs=["S_10", "siteB"] + rq1.COVS)
    reg.append(rq1.summarize(r, "(b) 交互 S×下B（CT 胜率，控制 S、下B 主效应）"))
    r = rq1.fit_lpm(pl, s_col="S_10", covs=rq1.COVS)
    reg.append(rq1.summarize(r, "(c) 参照：下包回合中 B 侧重 − A 侧重 的 CT 胜率差"))
    reg = pd.DataFrame(reg)
    reg.to_csv(OUT / "within_half_tests.csv", index=False)
    print(reg[["spec", "beta_pp", "ci95_lo", "ci95_hi", "p", "n"]].to_string(index=False))

    # 3. minimax 混合比例
    sol = solve_2x2(M)
    obs_ct_B = float(d.S_10.mean())
    obs_ct_B_planted = float(pl.S_10.mean())
    obs_t_B = float(pl.siteB.mean())
    info = dict(n_planted=int(len(pl)), share_planted=float(len(pl) / len(d)), matrix_ct_win=M.round(4).tolist(),
                minimax=None if sol is None else dict(p_ct_B=sol[0], q_t_B=sol[1], value_ct=sol[2]),
                observed=dict(ct_B_all=obs_ct_B, ct_B_planted=obs_ct_B_planted, t_B_planted=obs_t_B,
                              ct_win_planted=float(pl.Y.mean())),
                note="minimax 比例由下包回合的 2×2 矩阵闭式求解，仅作描述；受下包选择偏差影响。")
    json.dump(info, open(OUT / "minimax_2x2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(info, ensure_ascii=False, indent=1))
    fig(mat, share, info)


def fig(mat, share, info):
    fig, ax = plt.subplots(1, 2, figsize=W169, gridspec_kw={"width_ratios": [1.1, 1]})
    M = mat.ct_win.to_numpy().reshape(2, 2)
    N = mat.n.to_numpy().reshape(2, 2)
    im = ax[0].imshow(M, cmap="Blues", vmin=0.0, vmax=0.4)
    for i in range(2):
        for j in range(2):
            r = mat.iloc[2 * i + j]
            ax[0].text(j, i, f"{100*r.ct_win:.1f}%\n[{100*r.ct_win_lo:.1f}, {100*r.ct_win_hi:.1f}]\nn = {r.n:,}",
                       ha="center", va="center", fontsize=15)
    ax[0].set_xticks([0, 1], ["T plants A", "T plants B"])
    ax[0].set_yticks([0, 1], ["CT A-heavy", "CT B-heavy"])
    ax[0].set_title("CT win rate in planted rounds", fontsize=16)
    plt.colorbar(im, ax=ax[0], fraction=0.046)

    x = np.arange(2)
    v = 100 * share["B"].to_numpy()
    ax[1].bar(x, v, 0.5, color=[C["A"], C["B"]])
    for xi, vi in zip(x, v):
        ax[1].text(xi, vi + 1, f"{vi:.1f}%", ha="center", fontsize=16, fontweight="bold")
    if info["minimax"]:
        ax[1].axhline(100 * info["minimax"]["q_t_B"], color="#C0504D", ls="--",
                      label=f"2×2 minimax prediction {100*info['minimax']['q_t_B']:.1f}%")
        ax[1].legend(fontsize=10, loc="lower right")
    else:
        ax[1].text(0.5, 62, "Planting B dominates in this conditional matrix:\nno interior minimax solution (plant-selection bias)",
                   ha="center", fontsize=12, color=C["mute"])
    ax[1].set_xticks(x, ["vs. CT A-heavy", "vs. CT B-heavy"])
    ax[1].set_ylabel("T plants at B (%)")
    ax[1].set_ylim(0, 70)
    ax[1].set_title("T site choice follows the CT setup", fontsize=16)
    for s in ("top", "right"):
        ax[1].spines[s].set_visible(False)
    fig.suptitle("CT setup × T plant site (planted rounds only; descriptive)", fontsize=17, fontweight="bold",
                 x=0.01, ha="left")
    fig.tight_layout()
    save(fig, OUT / "fig_payoff2x2.png")


if __name__ == "__main__":
    main()
