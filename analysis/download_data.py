"""
download_data.py — 下载主数据（cs2-s-tier-demos 清洗表 clean-v1）并校验 SHA-256

    python3 analysis/download_data.py              # 主分析所需文件（约 270 MB，不含 tracks.npy）
    python3 analysis/download_data.py --all        # 全部 29 个文件（约 1.6 GB，含 1.4 GB 的 tracks.npy）

只用 Python 标准库；已下载且校验通过的文件会跳过，可以断点重跑。
来源：https://github.com/weyoung-open-lab/cs2-s-tier-demos/releases/tag/clean-v1
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPO = "weyoung-open-lab/cs2-s-tier-demos"
TAG = "clean-v1"
OUT = Path(__file__).resolve().parents[1] / "data" / "cs2-s-tier-demos" / "clean-v1"
OPTIONAL = {"tracks.npy"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, dest):
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0)); done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk); done += len(chunk)
            if total:
                print(f"\r  {dest.name}: {done / 1e6:.0f}/{total / 1e6:.0f} MB", end="", flush=True)
    tmp.replace(dest); print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="包括 1.4 GB 的 tracks.npy")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rel = json.load(urllib.request.urlopen(f"https://api.github.com/repos/{REPO}/releases/tags/{TAG}"))
    assets = {x["name"]: x["browser_download_url"] for x in rel["assets"]}
    fetch(assets["clean_SHA256SUMS.txt"], OUT / "clean_SHA256SUMS.txt")
    sums = dict(reversed(l.split()) for l in (OUT / "clean_SHA256SUMS.txt").read_text(encoding="utf-8").splitlines() if l.strip())
    bad = []
    for name, url in assets.items():
        if name == "clean_SHA256SUMS.txt" or (name in OPTIONAL and not a.all):
            continue
        dest = OUT / name
        if dest.exists() and sha256(dest) == sums.get(name):
            print(f"  已存在，跳过：{name}"); continue
        fetch(url, dest)
        if sums.get(name) and sha256(dest) != sums[name]:
            bad.append(name)
    print("校验失败：" + ", ".join(bad) if bad else f"完成，文件位于 {OUT}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
