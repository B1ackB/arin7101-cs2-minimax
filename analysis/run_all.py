"""
run_all.py — 一键复现全部结果（E6 可复现性）

    python3 analysis/run_all.py            # 主分析 + 汇总 + 网页（约 2–4 分钟）
    python3 analysis/run_all.py --full     # 另外重跑检验校准仿真（约 1 小时）
    python3 analysis/run_all.py --check    # 跑完后与 results/summary/key_numbers_reference.json 比对

步骤
  1  data.py                  样本流
  2  e1_label_validity.py     标签有效性（E1）
  3  rq1_equal_payoff.py      RQ0 / RQ1
  4  rq2_serial.py --skip-sim RQ2 / RQ2c / RQ2e（RQ2b 预注册版仅存档）
  5  rq2b_permutation.py      RQ2b 置换版（经校准）
  6  rq3_predict.py           RQ3 / RQ3b / RQ4
  7  sim_harness.py           （--full）E2 校准
  8  make_summary.py          关键数字（含 Holm）+ 补充图
  9  build_web.py             生成 web/index.html
 10  build_report.js          生成 项目报告/项目报告.docx（需要 node 与 npm 包 docx；没有则跳过）
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

STEPS = [
    ["data.py"],
    ["e1_label_validity.py"],
    ["rq1_equal_payoff.py"],
    ["rq2_serial.py", "--skip-sim"],
    ["rq2b_permutation.py"],
    ["rq3_predict.py"],
]
CALIB = [
    ["sim_harness.py", "rq1", "--reps", "10000"],
    *[["sim_harness.py", "rq2", "--part", p, "--reps", "1000"]
      for p in ["null", "econ1", "econ2", "power_a", "power_b", "mh", "mhperm0", "mhperm1", "mhperm2", "mhperm3"]],
    ["sim_harness.py", "rq3", "--reps", "300"],
    ["sim_harness.py", "plots"],
]
FINAL = [["make_summary.py"], ["build_web.py"]]


def run(cmd):
    t = time.time()
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    r = subprocess.run([sys.executable, str(HERE / cmd[0]), *cmd[1:]], cwd="/tmp" if Path("/tmp").exists() else None)
    if r.returncode:
        sys.exit(f"失败：{cmd}")
    print(f"    完成（{time.time() - t:.0f}s）")


def check():
    cur = json.load(open(ROOT / "results/summary/key_numbers.json"))
    ref = json.load(open(ROOT / "results/summary/key_numbers_reference.json"))
    bad = []
    for sec in ["main", "H1", "H2", "H3", "holm_family"]:
        for k, v in ref[sec].items():
            c = cur[sec].get(k)
            if isinstance(v, float):
                ok = abs(v - c) <= 1e-3 * max(1, abs(v)) + (0.01 if "p" in k else 0)  # 置换 p 有蒙特卡洛误差
            else:
                ok = v == c
            if not ok:
                bad.append((sec, k, v, c))
    print("\n复现检查：", "全部一致" if not bad else bad)
    return not bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    for c in STEPS + (CALIB if a.full else []) + FINAL:
        run(c)
    import shutil
    if shutil.which("node"):
        r = subprocess.run(["node", str(HERE / "build_report.js")])
        print("    报告", "完成" if r.returncode == 0 else "跳过（缺少 npm 包 docx：npm i docx）")
    if a.check and not check():
        sys.exit(1)


if __name__ == "__main__":
    main()
