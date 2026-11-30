"""
plotstyle.py — 全部图表的统一样式（英文标签、16:9、统一配色与字号）

用法：
    from plotstyle import plt, apply, C, W169, save
    apply()
    fig, ax = plt.subplots(figsize=W169)
    ...
    save(fig, OUT / "fig.png")

* 图中文字一律英文（汇报 Slides 为英文）。字体列表仍保留 CJK 字体（含 Windows 的 Microsoft YaHei / SimHei），
  以防个别标签含中文时出现方框。
* 配色：A 侧重 = 红，B 侧重 = 蓝，T = 橙（与网页一致）；避免红绿对比（色盲友好）。
* 16:9：W169 = (13.33, 7.5) 英寸，按 150 dpi 输出为 2000×1125 像素，可直接铺满一页幻灯片。
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

C = dict(A="#C93A55", B="#2D68B0", T="#D99A1C", ink="#16202B", mute="#5A6877", grid="#E4E9EE",
         band="#DCEFE1", ok="#2E7D4F", grey="#9AA5B1", light="#B9C4D0")
W169 = (13.33, 7.5)          # 整页 16:9
W169_HALF = (6.67, 5.0)      # 半页
FONTS = ["Arial", "Helvetica", "DejaVu Sans", "Noto Sans CJK SC", "PingFang SC",
         "Microsoft YaHei", "SimHei", "Arial Unicode MS"]


def apply(base=15):
    have = {f.name for f in font_manager.fontManager.ttflist}
    fam = [f for f in FONTS if f in have] or ["DejaVu Sans"]
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": fam, "axes.unicode_minus": False,
        "font.size": base, "axes.titlesize": base + 3, "axes.titleweight": "bold", "axes.labelsize": base + 1,
        "xtick.labelsize": base, "ytick.labelsize": base, "legend.fontsize": base - 1,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": C["mute"],
        "axes.grid": False, "figure.dpi": 100, "savefig.dpi": 150, "savefig.bbox": "tight",
        "savefig.pad_inches": 0.14,
        "axes.prop_cycle": matplotlib.cycler(color=[C["B"], C["A"], C["T"], C["ok"], C["grey"]]),
    })


def save(fig, path, pad_inches=0.14):
    fig.savefig(path, facecolor="white", bbox_inches="tight", pad_inches=pad_inches)
    plt.close(fig)


TEAM_NAMES = {
    "virtus-pro": "Virtus.pro", "natus-vincere": "NAVI", "the-mongolz": "The MongolZ",
    "bc-game": "BC.Game", "spirit": "Spirit", "g2": "G2", "vitality": "Vitality",
    "mouz": "MOUZ", "faze": "FaZe", "furia": "FURIA", "falcons": "Falcons",
    "eternal-fire": "Eternal Fire", "ninjas-in-pyjamas": "NIP", "3dmax": "3DMAX",
    "big": "BIG", "saw": "SAW", "og": "OG", "m80": "M80", "b8": "B8", "9z": "9z",
    "gaimin-gladiators": "Gaimin Gladiators", "imperial": "Imperial", "parivision": "PARIVISION",
    "lynn-vision": "Lynn Vision", "hotu": "HOTU", "flyquest": "FlyQuest", "liquid": "Liquid",
    "nemiga": "Nemiga", "aurora": "Aurora", "heroic": "HEROIC", "fut": "FUT",
    "astralis": "Astralis", "betboom": "BetBoom", "pain": "paiN", "wildcard": "Wildcard",
    "nrg": "NRG", "legacy": "Legacy", "complexity": "Complexity", "passion-ua": "Passion UA",
    "gamerlegion": "GamerLegion", "monte": "Monte", "magic": "Magic",
    "ence": "ENCE", "mibr": "MIBR", "cloud9": "Cloud9", "1win": "1win", "9-pandas": "9 Pandas",
    "imperial-fe": "Imperial fe", "red-canids": "RED Canids", "100-thieves": "100 Thieves",
    "k27": "K27", "jijiehao": "JiJieHao", "fnatic": "Fnatic", "the-huns": "The Huns",
}


def pretty_team(slug):
    """Format ct_slug for clean axis display without modifying data.py."""
    s = str(slug)
    if s in TEAM_NAMES:
        return TEAM_NAMES[s]
    return " ".join(w.upper() if len(w) <= 3 and w.isalpha() else w.capitalize() for w in s.split("-"))


apply()


# ---------------------------------------------------------------- Dust2 官方小地图（radar）
# 图片来自 Awpy 1.2.3（MIT 许可）打包的 CS:GO/CS2 overview，原始素材版权属于 Valve；仅用于非商业教学展示。
# CS2 的 Dust2 与 CS:GO 共用同一 overview 坐标变换（pos_x = −2476, pos_y = 3239, scale = 4.4），
# 已用 4 万个真实位置点核对对齐（见 assets/radar/README.txt）。
from pathlib import Path as _Path  # noqa: E402

RADAR_DIR = _Path(__file__).resolve().parents[1] / "assets" / "radar"
RADAR = {"de_dust2": dict(pos_x=-2476.0, pos_y=3239.0, scale=4.4, file="de_dust2.png")}


def radar_xy(x, y, map_name="de_dust2"):
    """游戏坐标 → radar 像素坐标（1024×1024，y 向下）。"""
    import numpy as _np
    r = RADAR[map_name]
    return (_np.asarray(x) - r["pos_x"]) / r["scale"], (r["pos_y"] - _np.asarray(y)) / r["scale"]


def draw_radar(ax, map_name="de_dust2", crop=None, alpha=1.0):
    """在 ax 上画官方小地图；crop = (x0, x1, y0, y1) 像素范围。之后用 radar_xy 转换坐标再 scatter。"""
    from PIL import Image
    im = Image.open(RADAR_DIR / RADAR[map_name]["file"])
    ax.imshow(im, alpha=alpha, zorder=0)
    if crop:
        ax.set_xlim(crop[0], crop[1]); ax.set_ylim(crop[3], crop[2])
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
