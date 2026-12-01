"""
run_all.py — 一键复现全部结果（E6 可复现性）

    python3 analysis/run_all.py            # 主分析 + 汇总 + 网页（约 2–4 分钟）
    python3 analysis/run_all.py --full     # 另外重跑检验校准仿真（多进程并行；4 核约 20–30 分钟，单核约 1.5 小时）
    python3 analysis/run_all.py --check    # 跑完后与 results/summary/key_numbers_reference.json 比对
    python3 analysis/run_all.py --update-ref  # 跑完后将 key_numbers.json 复制更新为 key_numbers_reference.json
    python3 analysis/run_all.py --supp     # 另外运行冻结后补充分析（S_km、贝叶斯、2×2；需先 pip install -r requirements-supp.txt，约 3–5 分钟）

步骤
  1  data.py                  样本流
  2  e1_label_validity.py     标签有效性（E1）
  3  rq1_equal_payoff.py      RQ0 / RQ1
  4  rq2_serial.py --skip-sim RQ2 / RQ2b（置换版，经校准）/ RQ2c / RQ2e
  6  rq3_predict.py           RQ3 / RQ3b / RQ4
  7  sim_harness.py           （--full）E2 校准
  8  make_summary.py          关键数字（含 Holm）+ 补充图
  9  build_web.py             生成 web/index.html
 10  build_report.js          生成 项目报告/项目报告.docx（需要 node 与 npm 包 docx；没有则跳过）
 S   （--supp）sup_skm.py / sup_payoff2x2.py / sup_multimap.py / sup_bayes.py   冻结后补充分析（GitHub issue #1–#4）
      贝叶斯仿真较慢，单独运行：sup_bayes.py --sim 8 --sim-part k（k = 0..4），再 --sim-summary
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

STEPS = [
    ["data.py"],
    ["e1_label_validity.py"],
    ["rq1_equal_payoff.py"],
    ["rq2_serial.py", "--skip-sim"],          # 含 RQ2b 置换版（rq2b_permutation.rq2b_perm）
    ["rq3_predict.py"],
]
CALIB = [
    ["sim_harness.py", "rq1", "--reps", "10000"],
    *[["sim_harness.py", "rq2", "--part", p, "--reps", "1000"]
      for p in ["null", "econ1", "econ2", "power_a", "power_b", "mh", "mhperm0", "mhperm1", "mhperm2", "mhperm3",
                "centered"]],
    ["sim_harness.py", "rq3", "--reps", "1000"],   # 与已提交结果一致：零模型 1,000 次，备择各 300 次
    *[["sim_harness.py", "rq3aligned", "--part", str(k)] for k in range(9)],
]
CALIB_PLOTS = [["sim_harness.py", "plots"]]
FINAL = [["make_summary.py"], ["build_web.py"]]
SUPP = [["sup_skm.py"], ["sup_payoff2x2.py"], ["sup_multimap.py"], ["sup_bayes.py"]]


def _env():
    return {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
            "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", "1")}


def run_parallel(cmds, jobs):
    """校准各段互相独立（各写各的 CSV、各有自己的随机种子），并行运行；结果与串行完全相同（issue #4）。"""
    t = time.time()
    logdir = ROOT / "results" / "calibration" / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    pending, running, failed = list(cmds), [], []
    print(f"\n>>> 并行运行 {len(cmds)} 个校准分段（{jobs} 个进程，日志在 results/calibration/logs/）", flush=True)
    while pending or running:
        while pending and len(running) < jobs:
            c = pending.pop(0)
            log = open(logdir / ("_".join(c).replace(".py", "").replace("--", "") + ".log"), "w", encoding="utf-8")
            pr = subprocess.Popen([sys.executable, str(HERE / c[0]), *c[1:]], env=_env(), stdout=log, stderr=log,
                                  cwd=tempfile.gettempdir())
            running.append((c, pr, log))
        time.sleep(1)
        for item in running[:]:
            c, pr, log = item
            if pr.poll() is not None:
                log.close(); running.remove(item)
                print(f"    {'完成' if pr.returncode == 0 else '失败'}：{' '.join(c)}", flush=True)
                if pr.returncode:
                    failed.append(c)
    if failed:
        sys.exit(f"失败：{failed}")
    print(f"    校准全部完成（{time.time() - t:.0f}s）")


def run(cmd):
    t = time.time()
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    # PYTHONUTF8：中文 Windows（cp936）下子进程的 print/open 也统一用 UTF-8
    r = subprocess.run([sys.executable, str(HERE / cmd[0]), *cmd[1:]], env=_env(),
                       cwd=tempfile.gettempdir())
    if r.returncode:
        sys.exit(f"失败：{cmd}")
    print(f"    完成（{time.time() - t:.0f}s）")


# 只有置换 / bootstrap 得到的 p 值允许蒙特卡洛误差（±0.01）
MC_P_KEYS = {"p", "p_eqtail", "p_centered", "p_holm", "wcb_p"}


def _close(v, c, mc):
    if c is None:
        return False
    if isinstance(v, (list, tuple)):
        import numpy as np
        return len(v) == len(c) and bool(np.allclose(v, c, rtol=1e-3, atol=1e-3 + (0.01 if mc else 0)))
    if isinstance(v, float):
        return abs(v - c) <= 1e-3 * max(1, abs(v)) + (0.01 if mc else 0)
    return v == c


def check():
    cur = json.load(open(ROOT / "results/summary/key_numbers.json", encoding="utf-8"))
    ref = json.load(open(ROOT / "results/summary/key_numbers_reference.json", encoding="utf-8"))
    bad = []
    for sec in ["main", "H1", "H2", "H3", "holm_family", "RQ0", "RQ2b", "RQ2e"]:
        for k, v in ref[sec].items():
            if not isinstance(v, (int, float, bool, list, tuple)):
                continue
            mc = (k in MC_P_KEYS) or (sec in {"holm_family", "RQ2b"} and k != "B")
            if not _close(v, cur[sec].get(k), mc):
                bad.append((sec, k, v, cur[sec].get(k)))

    cur_rq3 = {r["comparison"]: r for r in cur.get("RQ3_comparisons", []) if r.get("cv") == "map_10fold"}
    ref_rq3 = {r["comparison"]: r for r in ref.get("RQ3_comparisons", []) if r.get("cv") == "map_10fold"}
    for comp in ["M1 vs M0", "M2 vs M1", "M3 vs M2"]:
        rr, cc = ref_rq3.get(comp, {}), cur_rq3.get(comp, {})
        for k in ["LLS", "LLS_lo95", "LLS_hi95", "p_one_sided_boot"]:
            if not _close(rr.get(k), cc.get(k), mc=(k != "LLS")):
                bad.append(("RQ3", f"{comp}:{k}", rr.get(k), cc.get(k)))

    cur_e1 = {r["comparison"]: r for r in cur.get("E1_kappa", [])}
    ref_e1 = {r["comparison"]: r for r in ref.get("E1_kappa", [])}
    for comp in ["S_10 vs S_15", "S_10 vs S_20", "S_10 vs S_maj"]:
        rr, cc = ref_e1.get(comp, {}), cur_e1.get(comp, {})
        for k in ["agreement", "kappa"]:
            if not _close(rr.get(k), cc.get(k), mc=False):
                bad.append(("E1", f"{comp}:{k}", rr.get(k), cc.get(k)))

    print("\n复现检查：", "全部一致" if not bad else bad)
    return not bad


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--update-ref", action="store_true", help="将 key_numbers.json 复制更新为 key_numbers_reference.json")
    ap.add_argument("--supp", action="store_true")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help="--full 时并行的进程数")
    a = ap.parse_args()
    if not (ROOT / "data/cs2-s-tier-demos/clean-v1/rounds.parquet").exists():
        sys.exit("找不到主数据 data/cs2-s-tier-demos/clean-v1/。请先运行：python3 analysis/download_data.py")
    if not a.full and not (ROOT / "results/calibration/type1_summary.csv").exists():
        print("提示：results/calibration/ 中没有校准结果，汇总图会缺少校准部分；需要时加 --full 重跑校准（多进程并行）")
    for c in STEPS:
        run(c)
    if a.full:
        run_parallel(CALIB, a.jobs)
        for c in CALIB_PLOTS:
            run(c)
    for c in (SUPP if a.supp else []) + FINAL:
        run(c)
    if a.update_ref:
        src = (ROOT / "results/summary/key_numbers.json").read_text(encoding="utf-8")
        with open(ROOT / "results/summary/key_numbers_reference.json", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(src)
        print("    已更新 results/summary/key_numbers_reference.json")
    import shutil
    if shutil.which("node"):
        r = subprocess.run(["node", str(HERE / "build_report.js")], cwd=str(ROOT))
        print("    报告", "完成" if r.returncode == 0 else "跳过（缺少 npm 包 docx：cd analysis && npm install）")
    if a.check and not check():
        sys.exit(1)


if __name__ == "__main__":
    main()
