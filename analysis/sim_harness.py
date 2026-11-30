"""
sim_harness.py — 评估层 E2：检验校准（仿真）

原则：只使用真实数据的“结构”（地图、队伍、对局单元、序列、经济序列、协变量、站位比例），
胜负 Y 一律模拟生成；**从不读取真实 Y**。RQ2/RQ3 的站位 S 也由模拟生成（RQ1 保持真实 S，Y 模拟）。

对应 项目文档/02_评估框架.md E2 与 01 §4。
  rq1 : 对局 FE 的 LPM（组内变换），CGM 双向聚类（地图 × CT 队伍，特征值截断）；
        零模型 σ_half ∈ {0.2,0.4,0.6} + σ_team=0.2；混杂 ρ ∈ {0.3,0.6}（FE vs 不加 FE）；
        功效 1–5pp、TOST(±5pp)、95% CI 覆盖率；按队伍聚类的 wild cluster bootstrap（Webb, 399）
  rq2 : 按 econ2 分层的序列内置换 runs 检验（999 次置换）；零模型、经济周期情形（分层 vs 不分层）、
        Markov 功效 δ；RQ2b lose-shift Δ_MH（地图 bootstrap 399）在 “H1 不成立、H2 成立” 下的水平
  rq3 : M2 生成过程下的 M2 vs M3 按地图分组 CV（轻量版：5 折、固定 C=1），LLS>0 单侧检验的拒绝率
  rq3aligned : 同一生成过程，但直接调用 rq3_predict.run_cv（10 折 + 内层选 C + M1 交叉拟合，与正式管线一致；
               issue #4 指出轻量版与正式管线不一致）。--part 0..8，各段约 3–5 分钟
  plots : 汇总图表

运行（每段单独运行以控制时长）：
  python3 analysis/sim_harness.py rq1 --reps 10000   (很快，~1 分钟)
  for p in null econ1 econ2 power_a power_b mh mhperm0 mhperm1 mhperm2 mhperm3; do python3 analysis/sim_harness.py rq2 --part $p --reps 1000; done
  python3 analysis/sim_harness.py rq3 --reps 300
  python3 analysis/sim_harness.py plots
"""
import argparse
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.special import expit, logit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data import load_main, SEED, ROOT  # noqa: E402

OUT = ROOT / "results" / "calibration"
COVS = ["ct_eq_z", "t_eq_z", "score_diff", "ot"]
# 模拟胜负的协变量效应（logit 尺度，先验设定，非估计值）
GAMMA_Y = np.array([0.5, -0.5, 0.03, 0.0])
SIGMA_TEAM = 0.2
WEBB = np.array([-np.sqrt(1.5), -1, -np.sqrt(0.5), np.sqrt(0.5), 1, np.sqrt(1.5)])
LO, HI = 0.035, 0.065
G_MIN = 69   # min(地图数 763, CT 队伍数)；section_rq1 运行时按数据重新设定


def load_structure():
    """主样本结构；删除真实胜负相关列，保证不会误用。"""
    d = load_main().drop(columns=["Y", "winner_side", "reason", "Y_lag1", "plant_site"])
    return d.sort_values(["seq_id", "seq_pos"]).reset_index(drop=True)


def indicator(codes):
    n = len(codes)
    return sp.csr_matrix((np.ones(n), (np.arange(n), codes)), shape=(n, codes.max() + 1))


def binom_ci(k, n):
    p = k / n
    h = 1.96 * np.sqrt(p * (1 - p) / n)
    return p - h, p + h


# =============================================================== RQ1
class RQ1:
    def __init__(self, d):
        self.N = len(d)
        self.half = pd.factorize(d.half_id)[0]
        self.mp = pd.factorize(d.map_uid)[0]
        self.tm = pd.factorize(d.ct_slug)[0]
        self.S = d.S_10.values.astype(float)
        self.C = d[COVS].values.astype(float)
        X = np.column_stack([self.S, self.C])
        self.H = indicator(self.half)
        self.hn = np.bincount(self.half).astype(float)
        self.Xd = X - self.H @ ((self.H.T @ X) / self.hn[:, None])
        self.XtXi = np.linalg.inv(self.Xd.T @ self.Xd)
        self.A = self.XtXi @ self.Xd.T                       # k × N
        Xp = np.column_stack([np.ones(self.N), X])            # pooled (no FE)
        self.Xp = Xp
        self.XtXip = np.linalg.inv(Xp.T @ Xp)
        self.Ap = self.XtXip @ Xp.T
        self.Cm, self.Ct, self.Ch = indicator(self.mp), indicator(self.tm), indicator(self.half)
        sb = np.bincount(self.half, self.S) / self.hn          # half B-share
        self.zB = (sb - sb.mean()) / sb.std()
        self.nh, self.nt = self.half.max() + 1, self.tm.max() + 1

    def gen_y(self, rng, R, sigma_h, beta=0.0, rho=0.0):
        e = rng.normal(size=(self.nh, R))
        a = sigma_h * (rho * self.zB[:, None] + np.sqrt(1 - rho ** 2) * e)
        u = rng.normal(0, SIGMA_TEAM, (self.nt, R))
        eta = a[self.half] + u[self.tm] + (self.C @ GAMMA_Y)[:, None]
        p = np.clip(expit(eta) + beta * self.S[:, None], 0.001, 0.999)
        return (rng.random((self.N, R)) < p).astype(float)

    def _vcov(self, X, XtXi, E, clusters):
        """返回 {name: V(R×k×k)}，CR1 调整：G/(G-1)·(N-1)/(N-K)。"""
        N, k = X.shape
        out = {}
        for name, Cmat in clusters.items():
            G = Cmat.shape[1]
            sc = np.stack([Cmat.T @ (X[:, [j]] * E) for j in range(k)], axis=1)  # G×k×R
            meat = np.einsum("gjr,glr->rjl", sc, sc)
            adj = G / (G - 1) * (N - 1) / (N - k)
            out[name] = adj * XtXi[None] @ meat @ XtXi[None]
        return out

    @staticmethod
    def _clip(V):
        w, Q = np.linalg.eigh(V)
        return (Q * np.clip(w, 0, None)[:, None, :]) @ np.swapaxes(Q, 1, 2)

    def fit(self, Y, fe=True):
        if fe:
            Yd = Y - self.H @ ((self.H.T @ Y) / self.hn[:, None])
            X, A, XtXi = self.Xd, self.A, self.XtXi
            j = 0
        else:
            Yd, X, A, XtXi, j = Y, self.Xp, self.Ap, self.XtXip, 1
        B = A @ Yd
        E = Yd - X @ B
        V = self._vcov(X, XtXi, E, {"map": self.Cm, "team": self.Ct, "half": self.Ch})
        V2 = self._clip(V["map"] + V["team"] - V["half"])
        return B[j], np.sqrt(V2[:, j, j]), np.sqrt(V["map"][:, j, j]), np.sqrt(V["team"][:, j, j])

    def run(self, rng, reps, sigma_h, beta=0.0, rho=0.0, fe=True, chunk=250):
        res = []
        for s in range(0, reps, chunk):
            Y = self.gen_y(rng, min(chunk, reps - s), sigma_h, beta, rho)
            for f in ([True, False] if fe == "both" else [fe]):
                b, se2, sem, set_ = self.fit(Y, f)
                res.append(pd.DataFrame({"fe": f, "b": b, "se2": se2, "se_map": sem, "se_team": set_}))
        r = pd.concat(res, ignore_index=True)
        return r

    def wcb_team(self, rng, Y, B=399):
        """按 CT 队伍聚类、施加零假设的 wild cluster bootstrap（Webb），统计量为队伍聚类 CR1 t。"""
        a0 = self.A[0]
        Yd = Y - self.H @ ((self.H.T @ Y) / self.hn[:, None])
        G, N, k = self.nt, self.N, self.Xd.shape[1]
        adj = G / (G - 1) * (N - 1) / (N - k)
        Xr = self.Xd[:, 1:]
        Ar = np.linalg.solve(Xr.T @ Xr, Xr.T)
        M = np.stack([np.bincount(self.tm, a0 * self.Xd[:, j], G) for j in range(k)], 1)  # G×k
        pvals = []
        for r in range(Y.shape[1]):
            y = Yd[:, r]
            b = self.A @ y
            e = y - self.Xd @ b
            se = np.sqrt(adj * (np.bincount(self.tm, a0 * e, G) ** 2).sum())
            t = b[0] / se
            g = Ar @ y
            u = y - Xr @ g
            fit_r = Xr @ g
            s_g = np.bincount(self.tm, a0 * u, G)                     # G
            Q = np.stack([np.bincount(self.tm, self.A[j] * u, G) for j in range(k)], 0)  # k×G
            W = WEBB[rng.integers(0, 6, (G, B))]                      # G×B
            Bst = np.r_[0.0, g][:, None] + Q @ W                      # k×B
            ay_g = np.bincount(self.tm, a0 * fit_r, G)[:, None] + W * s_g[:, None]  # G×B
            sc = ay_g - M @ Bst
            se_b = np.sqrt(adj * (sc ** 2).sum(0))
            tb = Bst[0] / se_b
            pvals.append((1 + np.sum(np.abs(tb) >= abs(t))) / (B + 1))
        return np.array(pvals)


def summarize_rq1(r, beta, label, extra, G_min=None):
    """主推断：双向聚类 SE + t(G_min−1) 参照分布（G_min = min(地图数, CT 队伍数)，归一化后为 69）；同时报告正态参照。"""
    if G_min is None:
        G_min = G_MIN
    from scipy.stats import t as tdist
    c975, c95 = tdist.ppf(0.975, G_min - 1), tdist.ppf(0.95, G_min - 1)
    z = np.abs(r.b / r.se2)
    lo, hi = r.b - c975 * r.se2, r.b + c975 * r.se2
    tost = (r.b - c95 * r.se2 > -0.05) & (r.b + c95 * r.se2 < 0.05)
    row = dict(scenario=label, reps=len(r), true_beta=beta, mean_b=r.b.mean(), bias=r.b.mean() - beta,
               sd_b=r.b.std(), mean_se_2way=r.se2.mean(), mean_se_map=r.se_map.mean(),
               mean_se_team=r.se_team.mean(),
               reject_2way_tG=(z > c975).mean(), reject_2way_normal=(z > 1.96).mean(),
               reject_map_only=(np.abs(r.b / r.se_map) > 1.96).mean(),
               reject_team_only_tG=(np.abs(r.b / r.se_team) > c975).mean(),
               coverage_2way_tG=((lo <= beta) & (beta <= hi)).mean(),
               coverage_2way_normal=((r.b - 1.96 * r.se2 <= beta) & (beta <= r.b + 1.96 * r.se2)).mean(),
               tost5_equiv=tost.mean())
    row.update(extra)
    return row


def section_rq1(d, reps, rng):
    global G_MIN
    G_MIN = min(d.map_uid.nunique(), d.ct_slug.nunique())
    m = RQ1(d)
    rows = []
    t0 = time.time()
    for sh in (0.2, 0.4, 0.6):
        r = m.run(rng, reps, sh)
        rows.append(summarize_rq1(r, 0.0, f"null_sigma{sh}", dict(model="FE", sigma_half=sh, rho=0)))
        print(rows[-1], time.time() - t0, flush=True)
    for rho in (0.0, 0.3, 0.6):
        r = m.run(rng, reps, 0.4, rho=rho, fe="both")
        for f, g in r.groupby("fe"):
            rows.append(summarize_rq1(g, 0.0, f"confound_rho{rho}_{'FE' if f else 'pooled'}",
                                      dict(model="FE" if f else "pooled_noFE", sigma_half=0.4, rho=rho)))
            print(rows[-1], flush=True)
    for dpp in (1, 2, 3, 4, 5):
        r = m.run(rng, reps, 0.4, beta=dpp / 100)
        rows.append(summarize_rq1(r, dpp / 100, f"power_{dpp}pp", dict(model="FE", sigma_half=0.4, rho=0)))
        print(rows[-1], time.time() - t0, flush=True)
    tab = pd.DataFrame(rows)
    tab.to_csv(OUT / "rq1_calibration.csv", index=False)
    # wild cluster bootstrap by team (robustness inference), null σ=0.4
    nwb = 2000
    p = np.concatenate([m.wcb_team(rng, m.gen_y(rng, min(250, nwb - s), 0.4)) for s in range(0, nwb, 250)])
    wb = pd.DataFrame([dict(scenario="null_sigma0.4_WCB_team_Webb399", reps=nwb, reject=(p <= 0.05).mean())])
    wb.to_csv(OUT / "rq1_wcb_team.csv", index=False)
    print(wb, time.time() - t0)
    # power curve 0..5pp
    pw = tab[tab.scenario.str.startswith("power") | (tab.scenario == "null_sigma0.4")][
        ["true_beta", "reject_2way_tG", "reject_2way_normal", "tost5_equiv", "coverage_2way_tG"]].sort_values("true_beta")
    x, y = pw.true_beta.values, pw.reject_2way_tG.values
    mde = np.interp(0.8, y, x) if y.max() >= 0.8 else np.nan
    pw.assign(MDE80_2way_tG=mde).to_csv(OUT / "rq1_power_curve.csv", index=False)
    print("MDE80:", mde)


# =============================================================== RQ2
class RQ2:
    def __init__(self, d):
        d = d[d.seq_len >= 2].sort_values(["seq_id", "seq_pos"]).reset_index(drop=True)
        self.d = d
        self.N = len(d)
        self.seq = pd.factorize(d.seq_id)[0]
        self.e = d.econ2.values
        self.pos = d.seq_pos.values
        self.S = d.S_10.values
        self.map = pd.factorize(d.map_uid)[0]
        self.half = pd.factorize(d.half_id)[0]
        self.tm = pd.factorize(d.ct_slug)[0]
        self.C = d[COVS].values.astype(float)
        nxt = np.r_[self.seq[1:] == self.seq[:-1], False]
        self.pa = np.where(nxt)[0]
        self.pb = self.pa + 1
        self.designs = {"strat": self._design(pd.factorize(self.seq * 2 + self.e)[0]),
                        "unstrat": self._design(self.seq)}
        # 真实站位比例（结构）
        st = self.designs["strat"]["code"]
        self.p_strat = (np.bincount(st, self.S) / np.bincount(st))[st]
        self.p_seq = (np.bincount(self.seq, self.S) / np.bincount(self.seq))[self.seq]
        self.nseq = self.seq.max() + 1

    def _design(self, code):
        m = np.bincount(code)
        order = np.argsort(code, kind="stable")
        j = np.empty(self.N, int)
        start = np.r_[0, np.cumsum(m)[:-1]]
        j[order] = np.arange(self.N) - start[code[order]]
        steps = [(np.where(j == s)[0], code[j == s]) for s in range(m.max())]
        return dict(code=code, m=m, steps=steps)

    def perm_X(self, x, rng, B, design):
        """同一层内无放回抽样实现层内置换，返回 B×N 的置换站位矩阵。"""
        D = self.designs[design]
        rem = np.tile(np.bincount(D["code"], x, len(D["m"])).astype(np.float32), (B, 1))
        X = np.empty((B, self.N), dtype=bool)
        for s, (idx, cs) in enumerate(D["steps"]):
            p = rem[:, cs] / (D["m"][cs] - s)
            draw = rng.random((B, len(idx)), dtype=np.float32) < p
            X[:, idx] = draw
            rem[:, cs] -= draw  # cs 在同一步内唯一（每层每步只有一个位置）
        return X

    def perm_T(self, x, rng, B, design):
        X = self.perm_X(x, rng, B, design)
        return (X[:, self.pa] != X[:, self.pb]).sum(1)

    def T(self, x):
        return int((x[self.pa] != x[self.pb]).sum())

    def runs_z(self, x):
        n = np.bincount(self.seq).astype(float)
        n1 = np.bincount(self.seq, x)
        n0 = n - n1
        R = np.bincount(self.seq[self.pa], (x[self.pa] != x[self.pb]).astype(float), self.nseq) + 1
        ok = (n1 > 0) & (n0 > 0)
        ER = 1 + 2 * n1 * n0 / n
        VR = 2 * n1 * n0 * (2 * n1 * n0 - n) / (n ** 2 * (n - 1))
        return (R - ER)[ok].sum() / np.sqrt(VR[ok].sum())

    def perm_p(self, x, rng, B, design, both=False):
        """双侧置换 p。eq-tail：2·min 尾概率；absZ：|Z_perm| ≥ |Z_obs|（Z 为合并 runs 统计量，分母在置换下不变）。"""
        Tp = self.perm_T(x, rng, B, design)
        t = self.T(x)
        p_eq = min(1.0, 2 * min((1 + (Tp <= t).sum()) / (B + 1), (1 + (Tp >= t).sum()) / (B + 1)))
        if not both:
            return p_eq
        n = np.bincount(self.seq).astype(float)
        n1 = np.bincount(self.seq, x)
        n0 = n - n1
        ok = (n1 > 0) & (n0 > 0)
        c = ok.sum() - (1 + 2 * n1 * n0 / n)[ok].sum()          # Z = (T + c) / sd
        sd = np.sqrt((2 * n1 * n0 * (2 * n1 * n0 - n) / (n ** 2 * (n - 1)))[ok].sum())
        p_abs = (1 + (np.abs((Tp + c) / sd) >= abs((t + c) / sd) - 1e-12).sum()) / (B + 1)
        if both == "all":
            # 中心化口径：按置换零分布的均值/标准差标准化后取 |·|（issue #4）
            Zp = (Tp + c) / sd
            mu, s_ = Zp.mean(), Zp.std(ddof=1)
            p_cen = (1 + (np.abs((Zp - mu) / s_) >= abs(((t + c) / sd - mu) / s_) - 1e-12).sum()) / (B + 1)
            return p_eq, p_abs, p_cen
        return p_eq, p_abs

    def markov(self, rng, p, delta):
        x = np.empty(self.N, int)
        for s in range(self.pos.max() + 1):
            idx = np.where(self.pos == s)[0]
            if s == 0:
                x[idx] = rng.random(len(idx)) < p[idx]
            else:
                prev = x[idx - 1]
                psw = np.where(prev == 1, 1 - p[idx], p[idx]) + delta
                sw = rng.random(len(idx)) < np.clip(psw, 0, 1)
                x[idx] = np.where(sw, 1 - prev, prev)
        return x

    # ---- RQ2b lose-shift Δ_MH
    def gen_y(self, rng, x, beta, sigma_h=0.4, rho=0.0, zB=None):
        nh, nt = self.half.max() + 1, self.tm.max() + 1
        e = rng.normal(size=nh)
        a = sigma_h * (rho * zB + np.sqrt(1 - rho ** 2) * e) if rho else sigma_h * e
        eta = a[self.half] + rng.normal(0, SIGMA_TEAM, nt)[self.tm] + self.C @ GAMMA_Y
        p = np.clip(expit(eta) + beta * x, 0.001, 0.999)
        return (rng.random(self.N) < p).astype(int)

    def mh_counts(self, x, y):
        b = self.pb
        h = 2 * x[self.pa] + self.e[b]                     # S_{t-1} × econ2_t
        loss = (y[self.pa] == 0).astype(int)
        sw = (x[b] != x[self.pa]).astype(float)
        cell = h * 2 + loss                                # 8 cells
        G = self.map.max() + 1
        n = np.zeros((G, 8)); s = np.zeros((G, 8))
        np.add.at(n, (self.map[b], cell), 1)
        np.add.at(s, (self.map[b], cell), sw)
        return n, s

    @staticmethod
    def mh_delta(n, s):
        # n, s: (..., 8) aggregated counts; cell = h*2+loss
        nL, nW = n[..., 1::2], n[..., 0::2]
        sL, sW = s[..., 1::2], s[..., 0::2]
        with np.errstate(invalid="ignore", divide="ignore"):
            w = nL * nW / (nL + nW)
            num = np.nansum(w * (sL / nL - sW / nW), -1)
        return num / np.nansum(w, -1)

    def mh_rows(self, X, y):
        """X: B×N 站位矩阵（Y 固定）→ 每行的 Δ_MH（层 = S_{t-1} × econ2_t）。"""
        Bn = X.shape[0]
        xa = X[:, self.pa].astype(np.int64)
        sw = (X[:, self.pa] != X[:, self.pb])
        cell = (2 * xa + self.e[self.pb][None]) * 2 + (y[self.pa] == 0)[None]
        flat = (np.arange(Bn)[:, None] * 8 + cell).ravel()
        n = np.bincount(flat, minlength=Bn * 8).reshape(Bn, 8).astype(float)
        s = np.bincount(flat, sw.ravel().astype(float), Bn * 8).reshape(Bn, 8)
        return self.mh_delta(n, s)

    def mh_perm_test(self, x, y, rng, B=499):
        """序列 × econ2 内置换 S（Y 固定）的 Δ_MH 置换检验；返回 (Δ_obs, Δ_obs − 置换均值, p)。"""
        t = self.mh_rows(x[None].astype(bool), y)[0]
        tp = self.mh_rows(self.perm_X(x, rng, B, "strat"), y)
        p = min(1.0, 2 * min((1 + (tp <= t).sum()) / (B + 1), (1 + (tp >= t).sum()) / (B + 1)))
        return t, t - tp.mean(), p

    def mh_test(self, x, y, rng, B=399):
        n, s = self.mh_counts(x, y)
        est = self.mh_delta(n.sum(0), s.sum(0))
        G = n.shape[0]
        W = rng.multinomial(G, np.full(G, 1 / G), size=B).astype(float)
        bs = self.mh_delta(W @ n, W @ s)
        lo, hi = np.percentile(bs, [2.5, 97.5])
        return est, lo, hi


def section_rq2(d, reps, rng, part, B=999, power_reps=500):
    """part ∈ null | econ1 | econ2 | power_a | power_b | mh ；每部分写独立 CSV，plots 汇总。"""
    from scipy.stats import norm
    m = RQ2(d)
    rows = []
    t0 = time.time()

    def rec(label, ps, extra):
        k = int((np.asarray(ps) <= 0.05).sum())
        lo, hi = binom_ci(k, len(ps))
        rows.append(dict(scenario=label, reps=len(ps), perms=B, reject=k / len(ps), ci_lo=lo, ci_hi=hi, **extra))
        print(rows[-1], round(time.time() - t0), flush=True)

    if part == "null":
        # 零模型：序列 × econ2 内独立，比例取真实层内比例
        ps, pa, pz = [], [], []
        for _ in range(reps):
            x = (rng.random(m.N) < m.p_strat).astype(int)
            pe_, pa_ = m.perm_p(x, rng, B, "strat", both=True)
            ps.append(pe_); pa.append(pa_)
            pz.append(2 * (1 - norm.cdf(abs(m.runs_z(x)))))
        rec("null_iid_seq_x_econ2_stratperm", ps, dict(test="stratified perm (equal-tail)"))
        rec("null_iid_seq_x_econ2_stratperm_absZ", pa, dict(test="stratified perm (|Z|)"))
        rec("null_iid_seq_x_econ2_normalapprox_unstratZ", pz, dict(test="normal approx (unstratified Z)"))
    elif part.startswith("econ"):
        # 经济周期：站位概率依赖 econ2（log-OR = lam），econ2 用真实（持续的）序列
        lam = {"econ1": 1.0, "econ2": 2.0}[part]
        base = logit(np.clip(m.p_seq, 0.05, 0.95))
        pe = expit(base + lam * (m.e - 0.5))
        ps, pa, pu, pz = [], [], [], []
        for _ in range(reps):
            x = (rng.random(m.N) < pe).astype(int)
            pe_, pa_ = m.perm_p(x, rng, B, "strat", both=True)
            ps.append(pe_); pa.append(pa_)
            pu.append(m.perm_p(x, rng, B, "unstrat"))
            pz.append(2 * (1 - norm.cdf(abs(m.runs_z(x)))))
        rec(f"econcycle_logOR{lam}_stratperm", ps, dict(test="stratified perm (equal-tail)"))
        rec(f"econcycle_logOR{lam}_stratperm_absZ", pa, dict(test="stratified perm (|Z|)"))
        rec(f"econcycle_logOR{lam}_unstratperm", pu, dict(test="unstratified perm"))
        rec(f"econcycle_logOR{lam}_normalapprox_unstratZ", pz, dict(test="normal approx (unstratified Z)"))
    elif part.startswith("power"):
        # 备择：一阶 Markov，切换概率偏离 δ；基础比例 = 层内真实比例截断到 [0.05,0.95]
        pc = np.clip(m.p_strat, 0.05, 0.95)
        dls = (0.0, -0.01, 0.01, -0.02, 0.02) if part == "power_a" else (-0.03, 0.03, -0.05, 0.05)
        for dl in dls:
            # 与主检验同一口径（|Z| 双侧，issue #4）；等尾版本一并记录
            pp_ = np.array([m.perm_p(m.markov(rng, pc, dl), rng, B, "strat", both="all") for _ in range(power_reps)])
            rec(f"markov_delta{dl:+.2f}", pp_[:, 1], dict(test="stratified perm |Z| (primary)", delta=dl,
                                                          reject_eqtail=float((pp_[:, 0] <= 0.05).mean()),
                                                          reject_centered=float((pp_[:, 2] <= 0.05).mean())))
    elif part == "centered":
        # 中心化口径的第一类错误（零模型与强经济周期），单独成段，不改变已有各段的随机数流
        base = logit(np.clip(m.p_seq, 0.05, 0.95))
        for lab, prob in (("null_iid_seq_x_econ2", lambda: m.p_strat),
                          ("econcycle_logOR2.0", lambda: expit(base + 2.0 * (m.e - 0.5)))):
            pc_ = [m.perm_p((rng.random(m.N) < prob()).astype(int), rng, B, "strat", both="all")[2]
                   for _ in range(reps)]
            rec(f"{lab}_stratperm_centered", pc_, dict(test="stratified perm (centered |Z|)"))
    elif part == "mh":
        # RQ2b：H2 成立（层内独立），H1 可不成立（站位使胜率 +beta），可选对局截距与 B 比例相关
        sb = np.bincount(m.half, m.p_strat) / np.bincount(m.half)
        zB = (sb - sb.mean()) / sb.std()
        for beta, rho in ((0.0, 0.0), (0.05, 0.0), (0.05, 0.3), (0.05, 0.6)):
            res = []
            for _ in range(reps):
                x = (rng.random(m.N) < m.p_strat).astype(int)
                y = m.gen_y(rng, x, beta, rho=rho, zB=zB)
                res.append(m.mh_test(x, y, rng))
            r = np.array(res)
            cover = ((r[:, 1] <= 0) & (0 <= r[:, 2])).mean()
            rows.append(dict(scenario=f"lose_shift_beta{beta}_rho{rho}", reps=reps, boot=399,
                             mean_delta=r[:, 0].mean(), sd_delta=r[:, 0].std(), coverage_of_0=cover,
                             reject=1 - cover))
            print(rows[-1], round(time.time() - t0), flush=True)
        pd.DataFrame(rows).to_csv(OUT / "rq2b_lose_shift_calibration.csv", index=False)
        return
    elif part.startswith("mhperm"):
        # 修正版 RQ2b：层内置换（Y 固定）检验 Δ_MH；499 次置换
        beta, rho = [(0.0, 0.0), (0.05, 0.0), (0.05, 0.3), (0.05, 0.6)][int(part[-1])]
        sb = np.bincount(m.half, m.p_strat) / np.bincount(m.half)
        zB = (sb - sb.mean()) / sb.std()
        res = []
        for _ in range(reps):
            x = (rng.random(m.N) < m.p_strat).astype(int)
            y = m.gen_y(rng, x, beta, rho=rho, zB=zB)
            res.append(m.mh_perm_test(x, y, rng, B=499))
        r = np.array(res)
        k = int((r[:, 2] <= 0.05).sum())
        lo, hi = binom_ci(k, reps)
        rows.append(dict(scenario=f"lose_shift_perm_beta{beta}_rho{rho}", reps=reps, perms=499,
                         mean_delta_raw=r[:, 0].mean(), mean_delta_centered=r[:, 1].mean(),
                         reject=k / reps, ci_lo=lo, ci_hi=hi))
        print(rows[-1], round(time.time() - t0), flush=True)
    pd.DataFrame(rows).to_csv(OUT / f"rq2_part_{part}.csv", index=False)


# =============================================================== RQ3
def section_rq3(d, reps, rng, folds=5, C=1.0, B=399, m_half=5.0, kappas=(0.0, 0.1, 0.2, 0.3), power_reps=300):
    """kappa = 0：零模型（M2 型生成过程）；kappa > 0：备择，logit 额外加 kappa·(2·S_{t-1}−1)（同序列内）。"""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    d = d.sort_values(["half_id", "real_round"]).reset_index(drop=True)
    N = len(d)
    half = pd.factorize(d.half_id)[0]
    tm = pd.factorize(d.ct_slug)[0]
    mp = pd.factorize(d.map_uid)[0]
    nt, nh, G = tm.max() + 1, half.max() + 1, mp.max() + 1
    Xs = d[COVS].values.astype(float)
    seqid = d.seq_id.values
    same1 = np.r_[False, seqid[1:] == seqid[:-1]]
    same2 = np.r_[False, False, seqid[2:] == seqid[:-2]] & same1 & np.r_[False, same1[:-1]]
    first_in_half = np.r_[True, half[1:] != half[:-1]]
    # DGP（M2 型）：队伍基础比例（真实队伍比例，收缩）+ 状态 + 对局特定偏移；无滞后依赖
    tk, tn = np.bincount(tm, d.S_10.values, nt), np.bincount(tm, minlength=nt)
    team_logit = logit((tk + 10 * d.S_10.mean()) / (tn + 10))
    gamma_s = np.array([0.3, -0.2, 0.05, 0.0])
    folds_idx = list(GroupKFold(n_splits=folds).split(np.zeros(N), groups=mp))
    rows = []
    t0 = time.time()

    def cumprev(v):
        c = np.cumsum(v)
        start = np.maximum.accumulate(np.where(first_in_half, np.arange(N), 0))
        base = np.where(start > 0, c[start - 1], 0)
        return c - v - base  # sum of previous rounds in same half

    nprev = cumprev(np.ones(N))
    spos = d.seq_pos.values
    pos_idx = [np.where(spos == k)[0] for k in range(spos.max() + 1)]
    summ = []
    for kappa in kappas:
      rows = []
      for rep in range(reps if kappa == 0 else power_reps):
        eta = team_logit[tm] + Xs @ gamma_s + rng.normal(0, 0.6, nh)[half]
        if kappa == 0:
            S = (rng.random(N) < expit(eta)).astype(float)
        else:
            S = np.zeros(N)
            for k, idx in enumerate(pos_idx):
                e_ = eta[idx] + (kappa * (2 * S[idx - 1] - 1) if k > 0 else 0)
                S[idx] = rng.random(len(idx)) < expit(e_)
        Y = (rng.random(N) < expit(rng.normal(0, 0.4, nh)[half] + Xs @ GAMMA_Y)).astype(float)
        kprev = cumprev(S)
        l1 = np.where(same1, np.r_[0, S[:-1]], 0); l2 = np.where(same2, np.r_[0, 0, S[:-2]], 0)
        y1 = np.where(same1, np.r_[0, Y[:-1]], 0)
        ll2 = np.empty(N); ll3 = np.empty(N)
        for tr, te in folds_idx:
            k_t = np.bincount(tm[tr], S[tr], nt); n_t = np.bincount(tm[tr], minlength=nt)
            p0 = S[tr].mean()
            seen = n_t > 0
            r_ = k_t[seen] / n_t[seen]
            v = max(np.var(r_) - np.mean(p0 * (1 - p0) / n_t[seen]), 1e-4)
            a_b = max(p0 * (1 - p0) / v - 1, 1.0)           # EB Beta prior strength (MoM)
            p1 = np.where(seen, (k_t + a_b * p0) / (n_t + a_b), p0)[tm]
            run = (kprev + m_half * p1) / (nprev + m_half)
            F2 = np.column_stack([logit(p1), logit(run), Xs])
            F3 = np.column_stack([F2, l1, l2, y1, l1 * y1, ~same1, ~same2])
            mu, sd = F3[tr].mean(0), F3[tr].std(0) + 1e-9
            for F, ll in ((F2, ll2), (F3, ll3)):
                k = F.shape[1]
                Z = (F - mu[:k]) / sd[:k]
                mdl = LogisticRegression(C=C, max_iter=500).fit(Z[tr], S[tr])
                pr = np.clip(mdl.predict_proba(Z[te])[:, 1], 1e-6, 1 - 1e-6)
                ll[te] = -(S[te] * np.log(pr) + (1 - S[te]) * np.log(1 - pr))
        L2, L3 = np.bincount(mp, ll2, G), np.bincount(mp, ll3, G)
        lls = 1 - L3.sum() / L2.sum()
        W = rng.multinomial(G, np.full(G, 1 / G), size=B).astype(float)
        bs = 1 - (W @ L3) / (W @ L2)
        lo1 = np.percentile(bs, 5)
        lo, hi = np.percentile(bs, [2.5, 97.5])
        rows.append(dict(rep=rep, LLS=lls, lo1=lo1, lo=lo, hi=hi))
        if rep % 50 == 0:
            print(rep, rows[-1], round(time.time() - t0), flush=True)
      r = pd.DataFrame(rows)
      k = int((r.lo1 > 0).sum())
      lo, hi = binom_ci(k, len(r))
      mu = r.LLS.mean()   # 蒙特卡洛估计的真实期望 LLS（该流程在此 DGP 下的估计目标）
      summ.append(dict(scenario=("null_M2_dgp" if kappa == 0 else f"lag_kappa{kappa}") + "_onesided_LLS>0",
                       kappa=kappa, reps=len(r), folds=folds, C=C, boot=B, mean_LLS=mu, sd_LLS=r.LLS.std(),
                       reject=k / len(r), ci_lo=lo, ci_hi=hi,
                       coverage_of_0_two_sided=((r.lo <= 0) & (0 <= r.hi)).mean(),
                       coverage_of_true_ELLS=((r.lo <= mu) & (mu <= r.hi)).mean()))
      print(summ[-1], round(time.time() - t0), flush=True)
      if kappa == 0:
          r.to_csv(OUT / "rq3_reps.csv", index=False)
    pd.DataFrame(summ).to_csv(OUT / "rq3_calibration.csv", index=False)


# =============================================================== RQ3（与正式管线对齐，issue #4）
RQ3A_PARTS = {**{k: (0.0, 50) for k in range(6)}, 6: (0.1, 100), 7: (0.2, 100), 8: (0.3, 100)}


def section_rq3_aligned(d, part, rng, B=399):
    """直接调用 rq3_predict.run_cv（10 折、内层 5 折选 C、训练折内交叉拟合 M1），与正式管线逐行相同。
    part 0–5：零模型（M2 型生成过程）各 50 次；part 6/7/8：κ = 0.1/0.2/0.3 各 100 次。"""
    import rq3_predict as r3
    kappa, reps = RQ3A_PARTS[part]
    d = d.sort_values(["half_id", "real_round"]).reset_index(drop=True)
    N = len(d)
    half = pd.factorize(d.half_id)[0]
    tm = pd.factorize(d.ct_slug)[0]
    nt, nh = tm.max() + 1, half.max() + 1
    Xs = d[COVS].values.astype(float)
    seqid = d.seq_id.values
    same1 = np.r_[False, seqid[1:] == seqid[:-1]]
    same2 = np.r_[False, False, seqid[2:] == seqid[:-2]] & same1 & np.r_[False, same1[:-1]]
    # 与 section_rq3 相同的 M2 型生成过程（队伍比例需要真实 S，只在这里读一次）
    S_real = load_main().set_index(["map_uid", "real_round"]).S_10
    s_real = S_real.loc[list(zip(d.map_uid, d.real_round))].values
    tk, tn = np.bincount(tm, s_real, nt), np.bincount(tm, minlength=nt)
    team_logit = logit((tk + 10 * s_real.mean()) / (tn + 10))
    gamma_s = np.array([0.3, -0.2, 0.05, 0.0])
    pos_idx = [np.where(d.seq_pos.values == k)[0] for k in range(d.seq_pos.max() + 1)]
    f_out = OUT / f"rq3aligned_part{part}.csv"
    rows = pd.read_csv(f_out).to_dict("records") if f_out.exists() else []   # 可断点续跑
    t0 = time.time()
    for rep in range(len(rows), reps):
        rng = np.random.default_rng([SEED, 40 + part, rep])                  # 每次重复独立的种子
        eta = team_logit[tm] + Xs @ gamma_s + rng.normal(0, 0.6, nh)[half]
        if kappa == 0:
            S = (rng.random(N) < expit(eta)).astype(float)
        else:
            S = np.zeros(N)
            for k, idx in enumerate(pos_idx):
                e_ = eta[idx] + (kappa * (2 * S[idx - 1] - 1) if k > 0 else 0)
                S[idx] = rng.random(len(idx)) < expit(e_)
        Y = (rng.random(N) < expit(rng.normal(0, 0.4, nh)[half] + Xs @ GAMMA_Y)).astype(float)
        df = d.copy()
        df["S_10"] = S.astype(int)
        df["Y"] = Y.astype(int)
        df["S_lag1"] = np.where(same1, np.r_[np.nan, S[:-1]], np.nan)
        df["S_lag2"] = np.where(same2, np.r_[np.nan, np.nan, S[:-2]], np.nan)
        df["Y_lag1"] = np.where(same1, np.r_[np.nan, Y[:-1]], np.nan)
        df["n_prev"], df["s_prev"] = r3.running_counts(df)
        P, meta = r3.run_cv(df, "map_uid", "sim", verbose=False)
        y = df.S_10.values
        est, lo, hi, p, bs = r3.boot_skill(r3.ll_vec(y, P["M2"]), r3.ll_vec(y, P["M3"]), df.map_uid.values,
                                           int(rng.integers(1 << 30)), nboot=B)
        rows.append(dict(part=part, kappa=kappa, rep=rep, LLS=est, lo=lo, hi=hi, p_one_sided=p,
                         C_M3_median=float(meta.C_M3.median())))
        if rep % 10 == 0:
            print(part, rows[-1], round(time.time() - t0), flush=True)
        pd.DataFrame(rows).to_csv(f_out, index=False)


def summarize_rq3_aligned():
    fs = sorted(OUT.glob("rq3aligned_part*.csv"))
    if not fs:
        return None
    r = pd.concat([pd.read_csv(f) for f in fs])
    out = []
    for kappa, g in r.groupby("kappa"):
        k = int((g.p_one_sided < 0.05).sum())
        lo, hi = binom_ci(k, len(g))
        mu = g.LLS.mean()
        out.append(dict(scenario=("null_M2_dgp" if kappa == 0 else f"lag_kappa{kappa}") + "_aligned",
                        kappa=kappa, reps=len(g), folds=10, C="inner 5-fold CV", boot=399,
                        mean_LLS=mu, sd_LLS=g.LLS.std(), reject=k / len(g), ci_lo=lo, ci_hi=hi,
                        coverage_of_0_two_sided=((g.lo <= 0) & (0 <= g.hi)).mean(),
                        coverage_of_true_ELLS=((g.lo <= mu) & (mu <= g.hi)).mean(),
                        median_C_M3=g.C_M3_median.median()))
    out = pd.DataFrame(out)
    out.to_csv(OUT / "rq3_calibration_aligned.csv", index=False)
    print(out.to_string())
    return out


# =============================================================== plots
def section_plots():
    from plotstyle import plt, C as PC, W169, save
    pts = []
    q1 = pd.read_csv(OUT / "rq1_calibration.csv")
    for r in q1[q1.true_beta == 0].itertuples():
        pts.append((f"RQ1 {r.scenario} [2-way, t(G-1)]", r.reject_2way_tG, r.reps))
    for r in q1[(q1.true_beta == 0) & (q1.model == "FE")].itertuples():
        pts.append((f"RQ1 {r.scenario} [2-way, normal ref]", r.reject_2way_normal, r.reps))
    q1n = q1[q1.scenario == "null_sigma0.4"].iloc[0]
    pts.append(("RQ1 null_sigma0.4 [map-only SE]", q1n.reject_map_only, q1n.reps))
    if (OUT / "rq1_wcb_team.csv").exists():
        w = pd.read_csv(OUT / "rq1_wcb_team.csv").iloc[0]
        pts.append(("RQ1 WCB team (Webb)", w.reject, w.reps))
    q2 = pd.concat([pd.read_csv(OUT / f"rq2_part_{p}.csv") for p in ("null", "econ1", "econ2")])
    q2.to_csv(OUT / "rq2_calibration.csv", index=False)
    for r in q2.itertuples():
        pts.append((f"RQ2 {r.scenario}", r.reject, r.reps))
    if (OUT / "rq2_part_centered.csv").exists():
        for r in pd.read_csv(OUT / "rq2_part_centered.csv").itertuples():
            pts.append((f"RQ2 {r.scenario}", r.reject, r.reps))
    for r in pd.read_csv(OUT / "rq2b_lose_shift_calibration.csv").itertuples():
        pts.append((f"RQ2b {r.scenario} [map bootstrap CI, as pre-registered]", r.reject, r.reps))
    mp_ = pd.concat([pd.read_csv(OUT / f"rq2_part_mhperm{i}.csv") for i in range(4)])
    mp_.to_csv(OUT / "rq2b_lose_shift_perm_calibration.csv", index=False)
    for r in mp_.itertuples():
        pts.append((f"RQ2b {r.scenario} [stratified perm, fix]", r.reject, r.reps))
    if (OUT / "rq3_calibration.csv").exists():
        r = pd.read_csv(OUT / "rq3_calibration.csv").iloc[0]
        pts.append(("RQ3 LLS>0 one-sided (null, 5-fold, C=1)", r.reject, r.reps))
    ra = summarize_rq3_aligned()
    if ra is not None:
        r = ra[ra.kappa == 0].iloc[0]
        pts.append(("RQ3 LLS>0 one-sided (null, aligned: 10-fold + inner CV)", r.reject, r.reps))
    T = pd.DataFrame(pts, columns=["test", "type1", "reps"])
    T["lo"], T["hi"] = binom_ci(T.type1 * T.reps, T.reps)
    T["in_band"] = T.type1.between(LO, HI)
    T.to_csv(OUT / "type1_summary.csv", index=False)

    # 精简版（汇报用）：每类检验一行，英文标签；“预期失败”的反面对照单独标色
    pick = [("RQ1 null_sigma0.4 [2-way, t(G-1)]", "RQ1  half FE + 2-way cluster (primary)", "use"),
            ("RQ1 confound_rho0.6_FE [2-way, t(G-1)]", "RQ1  same, strong team-style confounding", "use"),
            ("RQ1 WCB team (Webb)", "RQ1  wild cluster bootstrap by team", "use"),
            ("RQ1 confound_rho0.6_pooled [2-way, t(G-1)]", "RQ1  no half FE, strong confounding", "control"),
            ("RQ2 null_iid_seq_x_econ2_stratperm_absZ", "RQ2  within-economy permutation (primary)", "use"),
            ("RQ2 econcycle_logOR2.0_stratperm_absZ", "RQ2  same, strong economy cycles", "use"),
            ("RQ2 econcycle_logOR2.0_unstratperm", "RQ2  ignoring economy, strong cycles", "control"),
            ("RQ2b lose_shift_beta0.0_rho0.0 [map bootstrap CI, as pre-registered]",
             "RQ2b pre-registered bootstrap (dropped)", "dropped"),
            ("RQ2b lose_shift_perm_beta0.0_rho0.0 [stratified perm, fix]", "RQ2b permutation version (used)", "use"),
            ("RQ3 LLS>0 one-sided (null, aligned: 10-fold + inner CV)", "RQ3  one-sided skill test (conservative)",
             "use")]
    S = pd.DataFrame([dict(label=lab, kind=k, **T.set_index("test").loc[t][["type1", "lo", "hi"]].to_dict())
                      for t, lab, k in pick if t in set(T.test)])
    fig, ax = plt.subplots(figsize=W169)
    yy = np.arange(len(S))[::-1]
    x = lambda v: np.maximum(v, 0.003)  # noqa: E731  对数轴下 0 画在 0.003 处
    ax.axvspan(LO, HI, color=PC["band"], label="acceptable 0.035–0.065")
    ax.axvline(0.05, color=PC["ink"], lw=0.8)
    col = {"use": PC["B"], "control": PC["grey"], "dropped": PC["A"]}
    ax.errorbar(x(S.type1), yy, xerr=[x(S.type1) - x(S.lo), x(S.hi) - x(S.type1)], fmt="none", ecolor=PC["mute"])
    ax.scatter(x(S.type1), yy, c=[col[k] for k in S.kind], s=115, zorder=3)
    for yi, v in zip(yy, S.type1):
        bg = PC["band"] if LO <= v <= HI else "white"
        ax.annotate(f"{v:.3f}", (x(v), yi), xytext=(0, 11), textcoords="offset points", fontsize=12.5,
                    color=PC["ink"], ha="center", zorder=5,
                    bbox=dict(facecolor=bg, edgecolor="none", alpha=0.92, pad=1.0))
    ax.set_xscale("log"); ax.set_xlim(0.0025, 1.4)
    ax.set_xticks([0.003, 0.01, 0.05, 0.2, 1], ["0", "0.01", "0.05", "0.2", "1"])
    ax.set_yticks(yy, S.label, fontsize=13.5)
    ax.set_xlabel("False-positive rate under the null (α = 0.05), simulated on the real data structure", fontsize=15)
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=v, ms=10, label=k_) for k_, v in
                       (("test used", col["use"]), ("negative control (expected to fail)", col["control"]),
                        ("pre-registered, failed and replaced", col["dropped"]))],
              loc="lower right", fontsize=12.5, frameon=True, facecolor="white", edgecolor="none")
    ax.set_title("Calibration: no test we report over-rejects; negative controls fail as they should", fontsize=16.5)
    fig.tight_layout(); save(fig, OUT / "type1_dotplot.png")

    # power curves
    fig, axs = plt.subplots(1, 3, figsize=W169)
    p1 = pd.read_csv(OUT / "rq1_power_curve.csv")
    axs[0].plot(p1.true_beta * 100, p1.reject_2way_tG, "o-", color=PC["B"], lw=2, label="reject H1")
    axs[0].plot(p1.true_beta * 100, p1.tost5_equiv, "s--", color=PC["T"], lw=2, label="declared equivalent (±5 pp)")
    axs[0].axhline(0.8, ls=":", c=PC["ink"]); axs[0].axhline(0.05, ls=":", c=PC["grey"])
    mde = p1.MDE80_2way_tG.iloc[0]
    if np.isfinite(mde):
        axs[0].axvline(mde * 100, ls=":", c=PC["A"])
        axs[0].text(mde * 100 + 0.1, 0.3, f"MDE80 = {mde*100:.1f} pp", color=PC["A"], fontsize=13)
    axs[0].set_xlabel("True win-rate gap (pp)"); axs[0].set_ylabel("Probability")
    axs[0].set_title("RQ1 equal payoffs", fontsize=15); axs[0].legend(fontsize=11, frameon=True, facecolor="white", edgecolor="none", loc="center right")
    p2 = pd.concat([pd.read_csv(OUT / f"rq2_part_{p}.csv") for p in ("power_a", "power_b")]).sort_values("delta")
    p2.to_csv(OUT / "rq2_power_curve.csv", index=False)
    axs[1].plot(p2.delta * 100, p2.reject, "o-", color=PC["B"], lw=2, label="|Z| (reported p)")
    if "reject_centered" in p2:
        axs[1].plot(p2.delta * 100, p2.reject_centered, "s--", color=PC["T"], lw=2, label="centered |Z|")
        axs[1].plot(p2.delta * 100, p2.reject_eqtail, "^:", color=PC["grey"], lw=2, label="equal-tail")
        axs[1].legend(fontsize=11, frameon=True, facecolor="white", edgecolor="none", loc="lower left")
    axs[1].axhline(0.8, ls=":", c=PC["ink"]); axs[1].axhline(0.05, ls=":", c=PC["grey"])
    axs[1].set_xlabel("True switch-prob. change (pp)"); axs[1].set_ylabel("Power")
    axs[1].set_title("RQ2 serial independence", fontsize=15)
    if ra is not None:
        axs[2].plot(ra.kappa, ra.reject, "o-", color=PC["B"], lw=2, label="aligned with real pipeline")
    if (OUT / "rq3_calibration.csv").exists():
        p3 = pd.read_csv(OUT / "rq3_calibration.csv").sort_values("kappa")
        axs[2].plot(p3.kappa, p3.reject, "s--", color=PC["grey"], lw=1.5, label="earlier light version")
    axs[2].axhline(0.8, ls=":", c=PC["ink"]); axs[2].axhline(0.05, ls=":", c=PC["grey"])
    axs[2].set_xlabel("Lag dependence κ (logit)"); axs[2].set_ylabel("Power")
    axs[2].set_title("RQ3 excess predictability", fontsize=15); axs[2].legend(fontsize=11, frameon=False)
    fig.suptitle("Power of each test on the real data structure", fontsize=17, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); save(fig, OUT / "power_curves.png")
    # coverage table
    cov = [dict(target="RQ1 beta1 (2-way CI, t(G-1))", true=r.true_beta, reps=r.reps, coverage=r.coverage_2way_tG)
           for r in q1[q1.scenario.str.startswith(("null_sigma", "power"))].itertuples()]
    for r in pd.read_csv(OUT / "rq2b_lose_shift_calibration.csv").itertuples():
        cov.append(dict(target=f"RQ2b Delta_MH ({r.scenario})", true=0.0, reps=r.reps, coverage=r.coverage_of_0))
    if ra is not None:
        for r in ra.itertuples():
            cov.append(dict(target=f"RQ3 LLS CI covers E[LLS] (aligned, kappa={r.kappa})", true=r.mean_LLS,
                            reps=r.reps, coverage=r.coverage_of_true_ELLS))
    if (OUT / "rq3_calibration.csv").exists():
        for r in pd.read_csv(OUT / "rq3_calibration.csv").itertuples():
            cov.append(dict(target=f"RQ3 LLS CI covers E[LLS] (kappa={r.kappa})", true=r.mean_LLS, reps=r.reps,
                            coverage=r.coverage_of_true_ELLS))
            if r.kappa == 0:
                cov.append(dict(target="RQ3 LLS CI covers 0 (null; E[LLS]<0 due to overfit)", true=0.0,
                                reps=r.reps, coverage=r.coverage_of_0_two_sided))
    C = pd.DataFrame(cov)
    C["pass_[0.93,0.97]"] = C.coverage.between(0.93, 0.97)
    C.to_csv(OUT / "coverage_table.csv", index=False)
    print(T.to_string()); print(C.to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("section", choices=["rq1", "rq2", "rq3", "rq3aligned", "plots"])
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--power-reps", type=int, default=500)
    ap.add_argument("--perms", type=int, default=999)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--part", default="null", help="rq2: null|econ1|econ2|power_a|power_b|mh|mhperm0..3")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    offs = {"rq1": 1, "rq2": 2, "rq3": 3, "rq3aligned": 40, "plots": 0}[a.section]
    if a.section == "rq3aligned":
        offs = 40 + int(a.part)
    if a.section == "rq2":
        offs = 20 + ["null", "econ1", "econ2", "power_a", "power_b", "mh",
                     "mhperm0", "mhperm1", "mhperm2", "mhperm3", "centered"].index(a.part)
    rng = np.random.default_rng([a.seed, offs])
    if a.section == "plots":
        return section_plots()
    d = load_structure()
    if a.section == "rq1":
        section_rq1(d, a.reps, rng)
    elif a.section == "rq2":
        section_rq2(d, a.reps, rng, a.part, B=a.perms, power_reps=a.power_reps)
    elif a.section == "rq3aligned":
        section_rq3_aligned(d, int(a.part), rng)
        summarize_rq3_aligned()
    else:
        section_rq3(d, a.reps, rng)


if __name__ == "__main__":
    main()
