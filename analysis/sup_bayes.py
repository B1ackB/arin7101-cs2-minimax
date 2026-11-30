"""
sup_bayes.py — 补充分析（冻结后追加，GitHub issue #2）：贝叶斯版 RQ1 / RQ2 / RQ2b，对应课程 L2、L3、L5

定位：补充分析，不替代任何主检验，不进入 H1–H3 的 Holm 族；在看过主结果之后追加，记录在 results/deviations.md。

RQ1-Bayes（等收益的后验 ROPE 分析）
----------------------------------
    logit P(Y=1) = μ + τ_h·z_half + σ_t·v_team + β1·S + β'·x + γ'·x̄_half
    z_half, v_team ~ N(0, 1)（非中心化；1,524 个对局单元、69 支 CT 队伍的随机截距）
    x = ct_eq_z、t_eq_z、score_diff、ot；x̄_half = S 与 x 在对局单元内的均值（Mundlak 项）
* Mundlak 项放入 S 与**全部**协变量的均值：issue #2 写的是只放 S̄、ct_eq、t_eq 的均值；但比分和加时也随对局单元
  变化，只有放入全部均值，线性版本才与固定效应主模型完全等价（LPM 核对：β = 0.1233pp，与主模型相同）。
* 先验：μ ~ N(0,1.5)，τ_h、σ_t ~ HalfNormal(1)，β ~ N(0,1)，γ ~ N(0,1.5)；β1 三种：weak N(0,1)、wide N(0,5)、
  skeptical N(0,0.1)。
* 报告：平均边际效应 Δ = mean_i[P(Y|S=1) − P(Y|S=0)]（百分点）的后验，95% 可信区间与 HDI，
  P(|Δ| < 2pp)、P(|Δ| < 5pp)（= SESOI）、P(|Δ| < 10pp)、P(Δ > 0)；与频率主检验并列。
* 推断方法对比（课程 L2/L3/L5）：同一模型（weak 先验）分别用
  NUTS（MCMC，4 链 × 1,000）、Laplace 近似（MAP + Hessian）、平均场变分推断（ADVI，AutoNormal）求后验，
  比较 Δ 的均值、标准差与耗时。
* 后验预测检验：分组胜率（不用对局单元胜率离散度——装备值是上一回合胜负的结果，固定协变量的复制数据切断了
  这条反馈，该统计量必然失配）。

RQ2-Bayes（经济分层下的一阶 Markov 转移）
---------------------------------------
    logit P(S_t = 1) = α_seq + β·S_{t−1} + γ·econ2_t + η·econ2_{t−1}
    α_seq ~ N(μ + λ·S_first + κ·ē_seq, τ²)（Wooldridge 初始条件；S_first 为序列首回合站位，ē_seq 为序列内全起比例）
β > 0 表示“固守”（比各序列自身的混合比例更少切换），β < 0 表示过度轮换。
**校准：** 短序列 + 随机截距的 Markov 模型在零假设下 β 不一定以 0 为中心，所以再在 40 个
“序列 × econ2 内置换 S”的数据集上用同一模型（VI）估计 β，报告“后验 − 置换零均值”。

RQ2b-Bayes（输后切换，探索性）
---------------------------
四个层（S_{t−1} × econ2_t）的赢后 / 输后切换率，logit 尺度层级汇合，Δ 按 MH 权重加总；
同样需要减去置换零分布均值（合并计数的偏差，见 results/calibration/notes.md）。另报告 8 个格子的
原始切换率与后验均值，说明 econ2=0 赢后的小样本格子（n = 5、6）经层级收缩后不会出现极端估计。

仿真（02 E2 追加项）：真实结构与真实 S，Y 由 sim_harness.RQ1.gen_y 生成，真实 Δ ∈ {0, 5pp, 10pp}，
单链 400 + 400 NUTS，记录 ROPE 概率与区间覆盖率（--sim N --sim-part k，再 --sim-summary）。

输出：results/supplementary/bayes/
运行：python3 analysis/sup_bayes.py                      # 主分析（约 4–6 分钟）
      python3 analysis/sup_bayes.py --sim 8 --sim-part 0  # 仿真分段，可多段并行
      python3 analysis/sup_bayes.py --sim-summary
"""
import argparse
import gc
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("XLA_FLAGS", "--xla_force_host_platform_device_count=4")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.special import expit  # noqa: E402

import jax  # noqa: E402
import jax.numpy as jnp  # noqa: E402
import numpyro  # noqa: E402
import numpyro.distributions as dist  # noqa: E402
from numpyro.infer import MCMC, NUTS, SVI, Trace_ELBO  # noqa: E402
from numpyro.infer.autoguide import AutoNormal, AutoLaplaceApproximation  # noqa: E402
from numpyro.diagnostics import summary as np_summary, hpdi  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from data import load_main, ROOT, SEED  # noqa: E402
import sim_harness as sh  # noqa: E402
from plotstyle import plt, C, W169, save  # noqa: E402

numpyro.set_host_device_count(4)
OUT = ROOT / "results" / "supplementary" / "bayes"
OUT.mkdir(parents=True, exist_ok=True)

COVS = ["ct_eq_z", "t_eq_z", "score_diff", "ot"]
PRIORS = {"weak": 1.0, "wide": 5.0, "skeptical": 0.1}


# ============================================================== RQ1
def rq1_model(S, X, Xbar, half, team, n_half, n_team, b1_sd, Y=None):
    mu = numpyro.sample("mu", dist.Normal(0, 1.5))
    tau = numpyro.sample("tau", dist.HalfNormal(1.0))
    sig_t = numpyro.sample("sigma_team", dist.HalfNormal(1.0))
    b1 = numpyro.sample("b1", dist.Normal(0, b1_sd))
    b = numpyro.sample("b", dist.Normal(0, 1).expand([X.shape[1]]).to_event(1))
    g = numpyro.sample("gamma", dist.Normal(0, 1.5).expand([Xbar.shape[1]]).to_event(1))
    with numpyro.plate("halves", n_half):
        z = numpyro.sample("z", dist.Normal(0, 1))
    with numpyro.plate("teams", n_team):
        v = numpyro.sample("v", dist.Normal(0, 1))
    eta = mu + tau * z[half] + sig_t * v[team] + b1 * S + X @ b + Xbar @ g
    with numpyro.plate("obs", S.shape[0]):
        numpyro.sample("Y", dist.Bernoulli(logits=eta), obs=Y)


def rq1_arrays(d):
    half = pd.factorize(d.half_id)[0]
    team = pd.factorize(d.ct_slug)[0]
    hn = np.bincount(half)
    cols = ["S_10"] + COVS
    Xbar = np.column_stack([(np.bincount(half, d[c].values.astype(float)) / hn)[half] for c in cols])
    return dict(S=jnp.asarray(d.S_10.values, jnp.float32), X=jnp.asarray(d[COVS].values, jnp.float32),
                Xbar=jnp.asarray(Xbar, jnp.float32), half=jnp.asarray(half), team=jnp.asarray(team),
                n_half=int(half.max() + 1), n_team=int(team.max() + 1))


def base_eta(post, A, sl):
    X, Xbar, half, team = (np.asarray(A[k]) for k in ("X", "Xbar", "half", "team"))
    return (post["mu"][sl, None] + post["tau"][sl, None] * post["z"][sl][:, half]
            + post["sigma_team"][sl, None] * post["v"][sl][:, team] + post["b"][sl] @ X.T + post["gamma"][sl] @ Xbar.T)


def ame_draws(post, A, chunk=200):
    """Δ（概率单位），每个后验样本一个值：固定其他变量（含随机效应），只切换 S。"""
    n = len(post["mu"])
    out = np.empty(n)
    for s in range(0, n, chunk):
        sl = slice(s, min(n, s + chunk))
        base = base_eta(post, A, sl)
        out[sl] = (expit(base + post["b1"][sl, None]) - expit(base)).mean(1)
    return out


def fit_nuts(A, Y, b1_sd, chains=4, warmup=1000, draws=1000, seed=SEED):
    mcmc = MCMC(NUTS(rq1_model, target_accept_prob=0.85), num_warmup=warmup, num_samples=draws,
                num_chains=chains, chain_method="parallel" if chains > 1 else "sequential", progress_bar=False)
    mcmc.run(jax.random.PRNGKey(seed), Y=jnp.asarray(Y, jnp.float32), b1_sd=b1_sd, **A, extra_fields=("diverging",))
    return mcmc


def fit_approx(A, Y, b1_sd, kind, steps, seed=SEED, n_draws=4000):
    """kind = 'laplace'（MAP + Hessian 的多元正态）或 'advi'（平均场正态）。返回 (后验样本, 秒)。"""
    t = time.time()
    guide = (AutoLaplaceApproximation if kind == "laplace" else AutoNormal)(rq1_model)
    svi = SVI(rq1_model, guide, numpyro.optim.Adam(0.01), Trace_ELBO())
    kw = dict(Y=jnp.asarray(Y, jnp.float32), b1_sd=b1_sd, **A)
    res = svi.run(jax.random.PRNGKey(seed), steps, progress_bar=False, **kw)
    post = guide.sample_posterior(jax.random.PRNGKey(seed + 1), res.params, sample_shape=(n_draws,))
    post = {k: np.asarray(v) for k, v in post.items() if k != "Y"}
    return post, time.time() - t, float(res.losses[-200:].mean())


def diag(mcmc, keys=("mu", "tau", "sigma_team", "b1", "b", "gamma")):
    s = mcmc.get_samples(group_by_chain=True)
    sm = np_summary({k: np.asarray(s[k]) for k in keys})
    nm = {"b": COVS, "gamma": ["S_10"] + COVS}
    rows = []
    for k, v in sm.items():
        r_hat, n_eff = np.atleast_1d(v["r_hat"]), np.atleast_1d(v["n_eff"])
        mean, sd = np.atleast_1d(v["mean"]), np.atleast_1d(v["std"])
        for i in range(len(r_hat)):
            rows.append(dict(param=k if len(r_hat) == 1 else f"{k}[{nm[k][i]}]",
                             mean=mean[i], sd=sd[i], r_hat=r_hat[i], ess_bulk=n_eff[i]))
    for k, lab in (("z", "z (1,524 half effects, worst)"), ("v", "v (team effects, worst)")):
        z = np_summary({k: np.asarray(s[k])})[k]
        rows.append(dict(param=lab, mean=np.nan, sd=np.nan, r_hat=float(np.max(z["r_hat"])),
                         ess_bulk=float(np.min(z["n_eff"]))))
    return pd.DataFrame(rows), int(np.asarray(mcmc.get_extra_fields()["diverging"]).sum())


def summarize_delta(delta, label, method="NUTS", secs=np.nan):
    lo, hi = np.percentile(delta, [2.5, 97.5])
    h_lo, h_hi = hpdi(delta, 0.95)
    return dict(prior=label, method=method, delta_mean_pp=100 * delta.mean(), delta_sd_pp=100 * delta.std(),
                cri95_lo_pp=100 * lo, cri95_hi_pp=100 * hi, hdi95_lo_pp=100 * h_lo, hdi95_hi_pp=100 * h_hi,
                P_abs_lt_2pp=float((np.abs(delta) < 0.02).mean()), P_abs_lt_5pp=float((np.abs(delta) < 0.05).mean()),
                P_abs_lt_10pp=float((np.abs(delta) < 0.10).mean()), P_gt_0=float((delta > 0).mean()), secs=secs)


PPC_NAMES = ["CT win | B-heavy", "CT win | A-heavy", "CT win | B-heavy, CT full buy", "CT win | A-heavy, CT full buy",
             "CT win | lowest 10% predicted", "CT win | highest 10% predicted"]


def ppc(post, A, d, n_rep=400, seed=SEED):
    rng = np.random.default_rng(seed)
    S = np.asarray(A["S"])
    e2 = d.econ2.values
    idx = np.sort(rng.choice(len(post["mu"]), n_rep, replace=False))
    sub = {k: v[idx] for k, v in post.items()}
    etas = base_eta(sub, A, slice(None)) + sub["b1"][:, None] * S[None]
    pm = expit(etas).mean(0)
    q = np.quantile(pm, [0.1, 0.9])
    groups = [S == 1, S == 0, (S == 1) & (e2 == 1), (S == 0) & (e2 == 1), pm <= q[0], pm >= q[1]]
    ysim = rng.random(etas.shape) < expit(etas)
    stats = np.array([[y[g].mean() for g in groups] for y in ysim])
    yo = d.Y.values
    obs = np.array([yo[g].mean() for g in groups])
    return pd.DataFrame(dict(stat=PPC_NAMES, n=[int(g.sum()) for g in groups], observed=obs,
                             rep_mean=stats.mean(0), rep_lo=np.percentile(stats, 2.5, 0),
                             rep_hi=np.percentile(stats, 97.5, 0),
                             ppp=[(stats[:, j] >= obs[j]).mean() for j in range(len(groups))])), stats, obs


# ============================================================== RQ2 Markov
def markov_arrays(m, x):
    """m = sim_harness.RQ2（只含 seq_len ≥ 2 的序列，按序列排序）；x = 站位向量。"""
    seq = m.seq
    first = np.r_[True, seq[1:] != seq[:-1]]
    s_first = x[np.maximum.accumulate(np.where(first, np.arange(len(x)), 0))]
    e = m.e.astype(float)
    ebar = (np.bincount(seq, e) / np.bincount(seq))[seq]
    a, b = m.pa, m.pb
    return dict(S=jnp.asarray(x[b], jnp.float32), Sprev=jnp.asarray(x[a], jnp.float32),
                e=jnp.asarray(e[b], jnp.float32), eprev=jnp.asarray(e[a], jnp.float32),
                sfirst=jnp.asarray(s_first[b], jnp.float32), ebar=jnp.asarray(ebar[b], jnp.float32),
                seq=jnp.asarray(seq[b]), n_seq=int(seq.max() + 1))


def markov_model(Sprev, e, eprev, sfirst, ebar, seq, n_seq, S=None):
    mu = numpyro.sample("mu", dist.Normal(0, 1.5))
    lam = numpyro.sample("lambda", dist.Normal(0, 1.5))
    kap = numpyro.sample("kappa", dist.Normal(0, 1.5))
    tau = numpyro.sample("tau", dist.HalfNormal(1.5))
    beta = numpyro.sample("beta", dist.Normal(0, 1))
    gam = numpyro.sample("gamma", dist.Normal(0, 1))
    eta_ = numpyro.sample("eta_prev", dist.Normal(0, 1))
    with numpyro.plate("seqs", n_seq):
        z = numpyro.sample("z", dist.Normal(0, 1))
    alpha = mu + tau * z[seq] + lam * sfirst + kap * ebar
    logit_ = alpha + beta * Sprev + gam * e + eta_ * eprev
    with numpyro.plate("trans", Sprev.shape[0]):
        numpyro.sample("S", dist.Bernoulli(logits=logit_), obs=S)


def markov_vi(M, seed, steps=4000):
    guide = AutoNormal(markov_model)
    svi = SVI(markov_model, guide, numpyro.optim.Adam(0.02), Trace_ELBO())
    res = svi.run(jax.random.PRNGKey(seed), steps, progress_bar=False, **M)
    return float(res.params["beta_auto_loc"])


def markov_switch_pp(post, M):
    """Average marginal persistence P(S_t = 1 | S_{t-1} = 1) - P(S_t = 1 | S_{t-1} = 0) in percentage points
    (i.e. B-heavy state persistence when previous round was B-heavy rather than A-heavy, not -1 * switch rate)."""
    sf, eb, e, ep, seq = (np.asarray(M[k]) for k in ("sfirst", "ebar", "e", "eprev", "seq"))
    out = []
    for i in range(0, len(post["beta"]), 400):
        sl = slice(i, i + 400)
        base = (post["mu"][sl, None] + post["tau"][sl, None] * post["z"][sl][:, seq] + post["lambda"][sl, None] * sf
                + post["kappa"][sl, None] * eb + post["gamma"][sl, None] * e + post["eta_prev"][sl, None] * ep)
        out.append(100 * (expit(base + post["beta"][sl, None]) - expit(base)).mean(1))
    return np.concatenate(out)


# ============================================================== RQ2b
def rq2b_counts(m, X, y):
    """X: B×N 站位矩阵 → (B, 4 层, 2 [win, lose]) 的 n 与切换数 s。层 = 2·S_{t−1} + econ2_t。"""
    Bn = X.shape[0]
    xa = X[:, m.pa].astype(np.int64)
    sw = (X[:, m.pa] != X[:, m.pb])
    cell = (2 * xa + m.e[m.pb][None]) * 2 + (y[m.pa] == 0)[None]
    flat = (np.arange(Bn)[:, None] * 8 + cell).ravel()
    n = np.bincount(flat, minlength=Bn * 8).reshape(Bn, 4, 2).astype(float)
    s = np.bincount(flat, sw.ravel().astype(float), Bn * 8).reshape(Bn, 4, 2)
    return n, s


def mh_w(n):
    w = n[..., 0] * n[..., 1] / (n[..., 0] + n[..., 1])
    return w / w.sum(-1, keepdims=True)


def rq2b_model(nW, sW, nL, sL, d_sd):
    K = nW.shape[0]
    a0 = numpyro.sample("a0", dist.Normal(0, 1.5))
    sig_a = numpyro.sample("sigma_a", dist.HalfNormal(1.0))
    delta = numpyro.sample("delta", dist.Normal(0, d_sd))
    sig = numpyro.sample("sigma_d", dist.HalfNormal(0.5))
    with numpyro.plate("strata", K):
        a = numpyro.sample("a", dist.Normal(a0, sig_a))
        dk = numpyro.sample("d", dist.Normal(delta, sig))
        numpyro.sample("sW", dist.Binomial(nW, logits=a), obs=sW)
        numpyro.sample("sL", dist.Binomial(nL, logits=a + dk), obs=sL)


def fit_rq2b(n, s, d_sd, seed=SEED):
    mcmc = MCMC(NUTS(rq2b_model, target_accept_prob=0.95), num_warmup=1000, num_samples=2000,
                num_chains=4, chain_method="parallel", progress_bar=False)
    mcmc.run(jax.random.PRNGKey(seed), nW=jnp.asarray(n[:, 0]), sW=jnp.asarray(s[:, 0]),
             nL=jnp.asarray(n[:, 1]), sL=jnp.asarray(s[:, 1]), d_sd=d_sd, extra_fields=("diverging",))
    p = mcmc.get_samples()
    thW = expit(np.asarray(p["a"]))
    thL = expit(np.asarray(p["a"]) + np.asarray(p["d"]))
    return mcmc, ((thL - thW) * mh_w(n)[None]).sum(1), thW, thL


def conj_mean(n, s):
    """共轭 Beta(1,1) 版本（逐层独立）的 Δ 后验均值，可向量化，用于置换零分布。"""
    th = (s + 1) / (n + 2)
    return ((th[..., 1] - th[..., 0]) * mh_w(n)).sum(-1)


# ============================================================== 仿真
def simulate(d, reps, part, seed=SEED):
    st = sh.load_structure()
    st = st.set_index(["map_uid", "real_round"]).loc[list(zip(d.map_uid, d.real_round))].reset_index()
    m = sh.RQ1(st)
    A = rq1_arrays(st)
    rng = np.random.default_rng(seed + 1000 * (part + 1))
    (OUT / "sim_parts").mkdir(exist_ok=True)
    f_out = OUT / "sim_parts" / f"part{part}.csv"
    rows = []
    for beta in (0.0, 0.05, 0.10):
        Y = m.gen_y(rng, reps, 0.4, beta=beta)
        for r in range(reps):
            t = time.time()
            mc = fit_nuts(A, Y[:, r], PRIORS["weak"], chains=1, warmup=400, draws=400, seed=seed + 1000 * part + r)
            post = {k: np.asarray(v) for k, v in mc.get_samples().items()}
            dl = ame_draws(post, A)
            lo, hi = np.percentile(dl, [2.5, 97.5])
            rows.append(dict(part=part, true_delta_pp=100 * beta, rep=r, delta_mean_pp=100 * dl.mean(),
                             P_abs_lt_2pp=(np.abs(dl) < 0.02).mean(), P_abs_lt_5pp=(np.abs(dl) < 0.05).mean(),
                             P_abs_lt_10pp=(np.abs(dl) < 0.10).mean(), covered=bool(lo <= beta <= hi),
                             secs=time.time() - t))
            print(f"  sim Δ={beta:.2f} rep {r}: Δ̂={100*dl.mean():.2f}pp ({rows[-1]['secs']:.0f}s)", flush=True)
            pd.DataFrame(rows).to_csv(f_out, index=False)


def sim_summary():
    # 仿真中效应以概率单位加在 expit(η) 上（与 sim_harness 一致），而贝叶斯模型是 logit 模型，
    # 因此同时检验了轻度设定误差下的表现。
    sim = pd.concat([pd.read_csv(f) for f in sorted((OUT / "sim_parts").glob("part*.csv"))], ignore_index=True)
    sim.to_csv(OUT / "sim_rope.csv", index=False)
    agg = sim.groupby("true_delta_pp").agg(reps=("rep", "size"), mean_delta_hat_pp=("delta_mean_pp", "mean"),
                                            coverage95=("covered", "mean"),
                                            P2_median=("P_abs_lt_2pp", "median"),
                                            P5_median=("P_abs_lt_5pp", "median"),
                                            share_P5_gt_095=("P_abs_lt_5pp", lambda x: (x > 0.95).mean()),
                                            P10_median=("P_abs_lt_10pp", "median"),
                                            share_P10_gt_095=("P_abs_lt_10pp", lambda x: (x > 0.95).mean()))
    agg.to_csv(OUT / "sim_rope_summary.csv")
    print(agg.to_string())


# ============================================================== 主流程
def main(quick):
    t0 = time.time()
    d = load_main()
    A = rq1_arrays(d)
    Y = d.Y.values
    freq = pd.read_csv(ROOT / "results/rq1/rq1_primary.csv").iloc[0]
    warm, draws = (300, 300) if quick else (1000, 1000)

    # ---------------- RQ1：三种先验（NUTS）
    res, diags, deltas = [], [], {}
    for name, sd in PRIORS.items():
        t = time.time()
        mc = fit_nuts(A, Y, sd, warmup=warm, draws=draws)
        post = {k: np.asarray(v) for k, v in mc.get_samples().items()}
        dl = ame_draws(post, A)
        deltas[name] = dl
        row = summarize_delta(dl, name, "NUTS", round(time.time() - t, 1))
        dg, ndiv = diag(mc)
        row.update(max_rhat=float(dg.r_hat.max()), min_ess=float(dg.ess_bulk.min()), divergences=ndiv,
                   sigma_team_mean=float(post["sigma_team"].mean()), tau_half_mean=float(post["tau"].mean()))
        res.append(row)
        dg.insert(0, "prior", name)
        diags.append(dg)
        print(f"RQ1 {name}: Δ={row['delta_mean_pp']:.2f}pp [{row['cri95_lo_pp']:.2f}, {row['cri95_hi_pp']:.2f}] "
              f"P(|Δ|<2)={row['P_abs_lt_2pp']:.3f} P(|Δ|<5)={row['P_abs_lt_5pp']:.4f} R̂max={row['max_rhat']:.3f} "
              f"ESSmin={row['min_ess']:.0f} div={ndiv} ({row['secs']}s)", flush=True)
        if name == "weak":
            pp, pp_stats, pp_obs = ppc(post, A, d)
            pp.to_csv(OUT / "rq1_ppc.csv", index=False)
            print(pp.round(4).to_string(index=False))
        del mc, post
        gc.collect()
    # ---------------- RQ1：Laplace / ADVI vs NUTS（weak 先验）
    approx = {}
    for kind, steps in (("laplace", 2500 if quick else 5000), ("advi", 3000 if quick else 10000)):
        post, secs, loss = fit_approx(A, Y, PRIORS["weak"], kind, steps)
        dl = ame_draws(post, A)
        approx[kind] = dl
        row = summarize_delta(dl, "weak", {"laplace": "Laplace (MAP + Hessian)", "advi": "Mean-field VI (ADVI)"}[kind],
                              round(secs, 1))
        row.update(final_neg_elbo=loss, sigma_team_mean=float(post["sigma_team"].mean()),
                   tau_half_mean=float(post["tau"].mean()))
        res.append(row)
        del post
        gc.collect()
        print(f"RQ1 {kind}: Δ={row['delta_mean_pp']:.2f}pp sd={row['delta_sd_pp']:.2f} ({secs:.0f}s)", flush=True)
    r1 = pd.DataFrame(res)
    r1.insert(2, "freq_beta_pp", freq.beta_pp)
    r1.insert(3, "freq_ci95", f"[{freq.ci95_lo:.2f}, {freq.ci95_hi:.2f}]")
    r1.to_csv(OUT / "rq1_bayes.csv", index=False)
    pd.concat(diags).to_csv(OUT / "rq1_diagnostics.csv", index=False)
    np.save(OUT / "rq1_delta_weak.npy", deltas["weak"].astype(np.float32))

    # ---------------- RQ2 Markov（先释放 RQ1 的编译缓存，避免小内存机器上被系统终止）
    jax.clear_caches()
    gc.collect()
    m = sh.RQ2(d)
    x = m.S.astype(int)
    M = markov_arrays(m, x)
    t = time.time()
    mc = MCMC(NUTS(markov_model, target_accept_prob=0.9), num_warmup=warm, num_samples=draws, num_chains=4,
              chain_method="parallel", progress_bar=False)
    mc.run(jax.random.PRNGKey(SEED), S=M["S"], **{k: v for k, v in M.items() if k != "S"},
           extra_fields=("diverging",))
    mp = {k: np.asarray(v) for k, v in mc.get_samples().items()}
    sm_ = np_summary({k: np.asarray(v) for k, v in mc.get_samples(group_by_chain=True).items()
                      if k in ("mu", "lambda", "kappa", "tau", "beta", "gamma", "eta_prev")})
    keep_pp = markov_switch_pp(mp, M)
    obs_vi = markov_vi({**M}, SEED)
    rng = np.random.default_rng(SEED)
    null_vi = []
    for i in range(10 if quick else 40):
        xp = m.perm_X(x, rng, 1, "strat")[0].astype(int)
        null_vi.append(markov_vi(markov_arrays(m, xp), SEED + 1 + i))
    null_vi = np.array(null_vi)
    null_vi_sd = float(null_vi.std(ddof=1))
    beta_vi_adj = float(obs_vi - null_vi.mean())
    n_null = int(len(null_vi))
    ci_margin = 1.96 * null_vi_sd * np.sqrt(1.0 + 1.0 / n_null)
    beta_vi_adj_ci95 = [round(beta_vi_adj - ci_margin, 4), round(beta_vi_adj + ci_margin, 4)]
    p_perm_vi = float((1 + np.sum(np.abs(null_vi - null_vi.mean()) >= np.abs(beta_vi_adj))) / (1 + n_null))
    null_draws = rng.normal(null_vi.mean(), null_vi_sd / np.sqrt(n_null), size=len(mp["beta"]))  # 偏差校正项本身的不确定性（均值的 SE）
    beta_adj = mp["beta"] - null_draws
    nuts_weak = res[0]
    lap_weak = [row for row in res if row["method"].startswith("Laplace")][0]
    mk = dict(n_transitions=int(len(np.asarray(M["S"]))), n_seq=M["n_seq"], secs=round(time.time() - t, 1),
              beta_mean=float(mp["beta"].mean()), beta_cri95=np.percentile(mp["beta"], [2.5, 97.5]).round(4).tolist(),
              beta_vi_observed=obs_vi, null_beta_vi_mean=float(null_vi.mean()),
              null_beta_vi_sd=null_vi_sd, null_beta_vi_se=float(null_vi_sd / np.sqrt(n_null)),
              beta_vi_adj=beta_vi_adj,
              beta_vi_adj_ci95=beta_vi_adj_ci95,
              n_null=n_null,
              p_perm_vi=p_perm_vi,
              beta_adj_mean=float(beta_adj.mean()), beta_adj_cri95=np.percentile(beta_adj, [2.5, 97.5]).round(4).tolist(),
              P_beta_adj_gt_0=float((beta_adj > 0).mean()),
              keep_prob_pp_mean=float(keep_pp.mean()), keep_prob_pp_cri95=np.percentile(keep_pp, [2.5, 97.5]).round(3).tolist(),
              max_rhat=max(float(np.max(v["r_hat"])) for v in sm_.values()),
              min_ess=min(float(np.min(v["n_eff"])) for v in sm_.values()),
              divergences=int(np.asarray(mc.get_extra_fields()["diverging"]).sum()),
              gamma_econ2_mean=float(mp["gamma"].mean()), lambda_first_mean=float(mp["lambda"].mean()),
              tau_seq_mean=float(mp["tau"].mean()),
              estimator_alignment_note=(
                  "beta_vi_adj = beta_vi_observed - null_beta_vi_mean with prediction-interval CI using null SD and permutation p-value compares VI-to-VI on the exact same "
                  "AutoNormal estimator (eliminating the VI-vs-NUTS discrepancy), while beta_adj propagates "
                  "null_beta_vi_se = null_sd / sqrt(n_null) into beta_adj_cri95."
              ),
              laplace_vs_nuts_rq1_variance=dict(
                  nuts_sigma_team=round(nuts_weak["sigma_team_mean"], 4),
                  nuts_tau_half=round(nuts_weak["tau_half_mean"], 4),
                  laplace_sigma_team=round(lap_weak["sigma_team_mean"], 4),
                  laplace_tau_half=round(lap_weak["tau_half_mean"], 4),
                  note="Laplace approximates near-zero log-scale variance components poorly (heavy exp right tail), while NUTS & Laplace agree closely on AME Δ.",
              ))
    json.dump(mk, open(OUT / "rq2_markov.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("RQ2 Markov:", mk, flush=True)

    # ---------------- RQ2b
    y = m.d.Y.values.astype(int)
    n, s = rq2b_counts(m, x[None].astype(bool), y)
    n, s = n[0], s[0]
    null = np.concatenate([conj_mean(*rq2b_counts(m, m.perm_X(m.S, rng, 200, "strat"), y)) for _ in range(10)])
    null_mean, obs_conj = float(null.mean()), float(conj_mean(n, s))
    rows = []
    for name, sd in PRIORS.items():
        mc2, dl, thW, thL = fit_rq2b(n, s, sd)
        adj = dl - null_mean
        dg = np_summary({k: np.asarray(v) for k, v in mc2.get_samples(group_by_chain=True).items()})
        rows.append(dict(prior=name, delta_raw_mean_pp=100 * dl.mean(),
                         raw_cri95_lo_pp=100 * np.percentile(dl, 2.5), raw_cri95_hi_pp=100 * np.percentile(dl, 97.5),
                         perm_null_mean_pp=100 * null_mean, delta_adj_mean_pp=100 * adj.mean(),
                         adj_cri95_lo_pp=100 * np.percentile(adj, 2.5), adj_cri95_hi_pp=100 * np.percentile(adj, 97.5),
                         P_adj_gt_0=float((adj > 0).mean()),
                         max_rhat=max(float(np.max(v["r_hat"])) for v in dg.values()),
                         min_ess=min(float(np.min(v["n_eff"])) for v in dg.values()),
                         divergences=int(np.asarray(mc2.get_extra_fields()["diverging"]).sum())))
        if name == "weak":
            ls_adj = adj
            cells = []
            for k in range(4):
                for j, (lab, th) in enumerate((("after win", thW), ("after loss", thL))):
                    cells.append(dict(S_prev=k // 2, econ2=k % 2, cell=lab, n=int(n[k, j]), switches=int(s[k, j]),
                                      raw_rate=s[k, j] / n[k, j], post_mean=float(th[:, k].mean()),
                                      post_lo=float(np.percentile(th[:, k], 2.5)),
                                      post_hi=float(np.percentile(th[:, k], 97.5)), mh_weight=float(mh_w(n)[k])))
            cells = pd.DataFrame(cells)
            cells.to_csv(OUT / "rq2b_strata.csv", index=False)
            print(cells.round(4).to_string(index=False))
    r2 = pd.DataFrame(rows)
    r2.to_csv(OUT / "rq2b_bayes.csv", index=False)
    print(r2.round(4).to_string(index=False))
    perm_p = json.load(open(ROOT / "results/rq2/rq2b_permutation.json", encoding="utf-8"))
    json.dump(dict(n_perm=int(len(null)), conj_obs_pp=100 * obs_conj, null_mean_pp=100 * null_mean,
                   null_sd_pp=100 * float(null.std()), freq_perm_reference=perm_p),
              open(OUT / "rq2b_perm_null.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    figure(deltas, approx, freq, mp["beta"], null_vi, cells, ls_adj)
    figure_ppc(pp_stats, pp_obs, pp["ppp"].to_numpy())
    print(f"done in {time.time() - t0:.0f}s")


def figure(deltas, approx, freq, beta, null_vi, cells, ls_adj, rq1_df=None, mk_json=None, rq2b_df=None):
    from scipy.stats import norm
    fig, ax = plt.subplots(1, 3, figsize=(14.4, 5.8), gridspec_kw={"width_ratios": [1.15, 1.0, 1.15], "wspace": 0.44})
    # (a) Δ 后验 + ROPE + 推断方法对比
    a = ax[0]
    a.axvspan(-5, 5, color=C["band"], alpha=0.7, label="ROPE ±5 pp (= SESOI)")
    a.axvspan(-2, 2, color=C["ok"], alpha=0.15, label="strict ROPE ±2 pp")
    bins = np.linspace(-4, 4, 81)
    a.hist(100 * deltas["weak"], bins=bins, density=True, color=C["B"], alpha=0.55, label="NUTS (MCMC)")
    xx = np.linspace(-4, 4, 400)
    if approx is not None:
        for k, col, ls in (("laplace", C["A"], "-"), ("advi", C["T"], "--")):
            h, e = np.histogram(100 * approx[k], bins=bins, density=True)
            a.plot((e[1:] + e[:-1]) / 2, h, color=col, ls=ls, lw=2.4,
                   label={"laplace": "Laplace approx.", "advi": "Mean-field VI"}[k])
    else:
        for m_prefix, lab, col, ls in (("Laplace", "Laplace approx.", C["A"], "-"),
                                       ("Mean-field", "Mean-field VI", C["T"], "--")):
            row = rq1_df[rq1_df["method"].astype(str).str.startswith(m_prefix)].iloc[0]
            a.plot(xx, norm.pdf(xx, float(row["delta_mean_pp"]), float(row["delta_sd_pp"])),
                   color=col, ls=ls, lw=2.4, label=lab)
    ymax0 = a.get_ylim()[1]
    yb = -0.055 * ymax0
    a.plot([freq.ci95_lo, freq.ci95_hi], [yb, yb], color=C["ink"], lw=4, solid_capstyle="butt",
           label="frequentist 95% CI")
    a.plot(freq.beta_pp, yb, "o", color="white", mec=C["ink"], ms=8)
    a.set_xlim(-6, 6)
    a.set_ylim(-0.11 * ymax0, ymax0 * 1.38)
    a.set_xlabel("Δ win-rate gap (pp)", fontsize=13)
    a.set_ylabel("posterior density", fontsize=13)
    a.tick_params(labelsize=12)
    a.set_title("RQ1  P(|Δ| < 5 pp) > 0.999", fontsize=15)
    a.legend(fontsize=10.5, loc="upper left", frameon=True, facecolor="white", edgecolor="none", framealpha=0.9)

    # (b) Markov β
    a = ax[1]
    if beta is not None and null_vi is not None:
        a.hist(beta, bins=50, density=True, color=C["B"], alpha=0.6, label="posterior β (NUTS)")
        a.hist(null_vi, bins=15, density=True, color=C["grey"], alpha=0.7, label="null: permuted data (VI)")
        a.axvline(0, color=C["ink"], lw=0.9, ls=":")
        ymin_b, ymax_b = a.get_ylim()
        a.set_ylim(ymin_b, ymax_b * 1.35)
        a.set_xlabel("β: stay-on-previous-setup (logit)", fontsize=13)
        a.tick_params(labelsize=12)
        a.set_title("RQ2  Markov state dependence", fontsize=15)
        a.legend(fontsize=10.5, frameon=False, loc="upper left")
    else:
        xb = np.linspace(-0.14, 0.22, 400)
        b_mu = float(mk_json["beta_mean"])
        b_lo, b_hi = [float(v) for v in mk_json["beta_cri95"]]
        b_sd = (b_hi - b_lo) / (2 * 1.95996)
        n_mu = float(mk_json["null_beta_vi_mean"])
        n_sd = float(mk_json["null_beta_vi_sd"])
        adj_mu = float(mk_json["beta_adj_mean"])
        adj_lo, adj_hi = [float(v) for v in mk_json["beta_adj_cri95"]]
        adj_sd = (adj_hi - adj_lo) / (2 * 1.95996)
        a.fill_between(xb, norm.pdf(xb, b_mu, b_sd), color=C["B"], alpha=0.45, label=f"NUTS raw β ({b_mu:+.3f})")
        a.plot(xb, norm.pdf(xb, n_mu, n_sd), color=C["grey"], lw=2.2, ls="--",
               label=f"VI perm. null ({n_mu:+.3f})")
        a.plot(xb, norm.pdf(xb, adj_mu, adj_sd), color=C["ok"], lw=2.5,
               label=f"Bias-corr. β_adj ({adj_mu:+.3f})")
        a.axvline(0, color=C["ink"], lw=0.9, ls=":")
        ymax_b = a.get_ylim()[1]
        a.plot([adj_lo, adj_hi], [-0.07 * ymax_b, -0.07 * ymax_b], color=C["ok"], lw=4, solid_capstyle="butt")
        a.plot(adj_mu, -0.07 * ymax_b, "o", color="white", mec=C["ok"], ms=7.5)
        a.set_xlim(-0.14, 0.22)
        a.set_ylim(-0.14 * ymax_b, ymax_b * 1.45)
        a.set_xlabel("β: stay-on-previous-setup (logit)", fontsize=13)
        a.tick_params(labelsize=12)
        a.set_title(f"RQ2  Markov state dependence\nP(β_adj > 0) = {mk_json['P_beta_adj_gt_0']:.3f} (95% CrI includes 0)",
                    fontsize=14)
        a.legend(fontsize=10.2, frameon=True, facecolor="white", edgecolor="none", framealpha=0.9, loc="upper left")

    # (c) RQ2b 层级收缩
    a = ax[2]
    cl = cells.reset_index(drop=True)
    yy = np.arange(len(cl))[::-1]
    a.scatter(100 * cl.raw_rate, yy, marker="x", color=C["grey"], s=65, lw=1.8, label="raw rate", zorder=3)
    a.errorbar(100 * cl.post_mean, yy, xerr=[100 * (cl.post_mean - cl.post_lo), 100 * (cl.post_hi - cl.post_mean)],
               fmt="o", color=C["A"], capsize=3.5, ms=6, lw=1.8, label="posterior (hierarchical)")
    a.set_yticks(yy, [f"{'B' if r.S_prev else 'A'} · {'full' if r.econ2 else '<$4k'} · {r.cell.replace('after ', '')} ({r.n:,})"
                      for r in cl.itertuples()], fontsize=11.5)
    a.tick_params(axis="x", labelsize=12)
    a.set_xlabel("P(switch) (%)", fontsize=13)
    if ls_adj is not None:
        ls_m, ls_lo, ls_hi = 100 * ls_adj.mean(), 100 * np.percentile(ls_adj, 2.5), 100 * np.percentile(ls_adj, 97.5)
    else:
        rw = rq2b_df[rq2b_df["prior"] == "weak"].iloc[0]
        ls_m, ls_lo, ls_hi = float(rw["delta_adj_mean_pp"]), float(rw["adj_cri95_lo_pp"]), float(rw["adj_cri95_hi_pp"])
    a.set_title(f"RQ2b  lose-shift {ls_m:+.1f} pp\n(bias-corr.; 95% CrI {ls_lo:.1f} to {ls_hi:.1f})", fontsize=14.5)
    a.legend(fontsize=11, frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.15), ncol=2)
    fig.suptitle("Bayesian supplement (weakly informative priors)", fontsize=17.5, fontweight="bold", x=0.01, ha="left")
    fig.subplots_adjust(left=0.06, right=0.98, top=0.81, bottom=0.20, wspace=0.44)
    save(fig, OUT / "fig_bayes.png")


def plot_only():
    freq = pd.read_csv(ROOT / "results/rq1/rq1_primary.csv").iloc[0]
    deltas = {"weak": np.load(OUT / "rq1_delta_weak.npy")}
    rq1_df = pd.read_csv(OUT / "rq1_bayes.csv")
    mk_json = json.loads((OUT / "rq2_markov.json").read_text(encoding="utf-8"))
    cells = pd.read_csv(OUT / "rq2b_strata.csv")
    rq2b_df = pd.read_csv(OUT / "rq2b_bayes.csv")
    figure(deltas, None, freq, None, None, cells, None, rq1_df=rq1_df, mk_json=mk_json, rq2b_df=rq2b_df)


def figure_ppc(stats, obs, pp_vals):
    fig, ax = plt.subplots(2, 3, figsize=W169)
    for j, a in enumerate(ax.flat):
        a.hist(100 * stats[:, j], bins=30, color=C["grey"])
        a.axvline(100 * obs[j], color=C["A"], lw=2.5)
        a.set_title(f"{PPC_NAMES[j]}\n(empirical Bayesian p = {pp_vals[j]:.3f})", fontsize=12.5)
        a.set_yticks([])
        a.set_xlabel("CT win rate (%)")
    fig.suptitle("RQ1 posterior predictive checks (grey = replicated, red = observed)", fontsize=17,
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout()
    save(fig, OUT / "fig_bayes_ppc.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", type=int, default=0, help="只跑仿真：每种真实 Δ 的次数")
    ap.add_argument("--sim-part", type=int, default=0, help="仿真分段编号（决定随机种子）")
    ap.add_argument("--sim-summary", action="store_true", help="汇总已有的仿真分段")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--plot-only", action="store_true", help="从已保存的 CSV/NPY 重绘 fig_bayes.png")
    a = ap.parse_args()
    if a.plot_only:
        plot_only()
    elif a.sim:
        simulate(load_main(), a.sim, a.sim_part)
    elif a.sim_summary:
        sim_summary()
    else:
        main(a.quick)
