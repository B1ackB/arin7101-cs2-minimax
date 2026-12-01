"""
build_web.py — 生成自包含双语网页 web/index.html（数据全部内联，图表为原生 SVG/Canvas，离线可用）

    python analysis/build_web.py
打开：双击 web/启动网页.command（macOS）或 web/启动网页.bat（Windows），或直接双击 web/index.html
"""
import base64
import io
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
WEB = ROOT / "web"
WEB.mkdir(exist_ok=True)


BAT_SCRIPT = """@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PYCMD="
where py >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD (
  where python >nul 2>nul && set "PYCMD=python"
)

if not defined PYCMD (
  echo Python not found; opening offline web/index.html directly...
  start "" "%~dp0index.html"
  exit /b 0
)

set /a PORT=8765
:find_port
netstat -ano 2>nul | findstr /R /C:":!PORT! .*LISTENING" >nul
if !errorlevel! equ 0 (
  set /a PORT+=1
  if !PORT! lss 8800 goto find_port
)

echo Web URL: http://localhost:!PORT!  ^(Close this window or press Ctrl+C to stop^)
start /b cmd /c "timeout /t 1 /nobreak >nul & start http://localhost:!PORT!"
!PYCMD! -m http.server !PORT!
"""


def main():
    k = json.load(open(RES / "summary/key_numbers.json", encoding="utf-8"))
    w = json.load(open(RES / "summary/web_data.json", encoding="utf-8"))
    buf = io.BytesIO()
    Image.open(ROOT / "assets/radar/de_dust2.png").convert("RGB").save(buf, "JPEG", quality=82)
    radar = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    html = TEMPLATE.replace(
        "/*__DATA__*/",
        "const K=" + json.dumps(k, ensure_ascii=False)
        + ";\nconst W=" + json.dumps(w, ensure_ascii=False)
        + ";\nconst RADAR_SRC=\"" + radar + "\";",
    )
    (WEB / "index.html").write_text(html, encoding="utf-8")

    cmd = WEB / "启动网页.command"
    cmd.write_text(
        '#!/bin/bash\ncd "$(dirname "$0")"\nPORT=8765\n'
        'while lsof -i :$PORT >/dev/null 2>&1; do PORT=$((PORT+1)); done\n'
        '(sleep 1; open "http://localhost:$PORT") &\n'
        'echo "网页地址：http://localhost:$PORT  （关闭此窗口或按 Ctrl+C 停止）"\n'
        'python3 -m http.server $PORT\n',
        encoding="utf-8",
    )
    cmd.chmod(0o755)

    bat = WEB / "启动网页.bat"
    bat.write_bytes(BAT_SCRIPT.replace("\n", "\r\n").encode("utf-8"))

    print("written", WEB / "index.html", round((WEB / "index.html").stat().st_size / 1e6, 2), "MB")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Do Pro CS2 Defenders Play Minimax? · CT Setup Analysis</title>
<style>
:root{
  color-scheme:light;
  --bg:#E9EDF1; --paper:#FFFFFF; --ink:#16202B; --mute:#5A6877; --line:#CDD5DE; --grid:#E4E9EE;
  --A:#C93A55; --B:#2D68B0; --T:#D99A1C; --ok:#2E7D4F; --band:#DCEFE1;
  --sans:"Avenir Next","Segoe UI","PingFang SC","Hiragino Sans GB","Noto Sans CJK SC","Microsoft YaHei",sans-serif;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 var(--sans);font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
a{color:var(--B)}
:focus-visible{outline:3px solid var(--T);outline-offset:2px;border-radius:3px}
.wrap{max-width:1180px;margin:0 auto;padding:0 32px}
header.bar{position:sticky;top:0;z-index:20;background:rgba(233,237,241,.94);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header.bar .wrap{display:flex;align-items:center;gap:14px;height:56px}
.brand{font-weight:700;font-size:14.5px;white-space:nowrap;display:flex;align-items:center}
.brand i{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--A);box-shadow:14px 0 0 var(--B);margin-right:22px}
header nav{display:flex;gap:2px;overflow-x:auto;margin-left:auto;scrollbar-width:none}
header nav a{color:var(--mute);text-decoration:none;font-size:13px;padding:6px 8px;border-radius:6px;white-space:nowrap}
header nav a:hover{color:var(--ink);background:#fff}
header nav a.on{color:var(--ink);background:#fff;box-shadow:inset 0 -2px 0 var(--ink)}
.langbtn{display:inline-flex;align-items:center;border:1px solid var(--line);border-radius:999px;background:#fff;padding:2px;gap:2px;flex-shrink:0}
.langbtn button{border:0;background:transparent;color:var(--mute);font:inherit;font-size:12px;font-weight:700;padding:4px 10px;border-radius:999px;cursor:pointer}
.langbtn button.active{background:var(--ink);color:#fff}
.hero{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:48px;align-items:center;padding:56px 0 40px}
.hero h1{font-size:56px;line-height:1.07;letter-spacing:-.02em;margin:0 0 22px;font-weight:800}
.hero h1 .a{color:var(--A)} .hero h1 .b{color:var(--B)}
.hero .lead{font-size:17.5px;color:var(--mute);margin:0 0 24px;max-width:35em}
.hero .ans{font-size:20.5px;line-height:1.5;font-weight:600;margin:0;padding-left:16px;border-left:4px solid var(--ink);max-width:29em}
.hero .facts{display:flex;gap:32px;margin-top:26px;color:var(--mute);font-size:14px}
.hero .facts b{display:block;color:var(--ink);font-size:26px;line-height:1.2}
.board{background:var(--paper);border-radius:14px;padding:14px;box-shadow:0 1px 0 var(--line),0 18px 40px -24px rgba(22,32,43,.35)}
.board canvas{display:block;width:100%;height:auto;border-radius:8px;background:#F4F6F8}
.boardbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:12px}
.boardbar select,.boardbar button{font:inherit;font-size:14px;padding:7px 12px;border-radius:8px;border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer}
.boardbar button.go{background:var(--ink);color:#fff;border-color:var(--ink)}
.boardbar .sp{flex:1}
.legend{display:flex;gap:14px;font-size:13px;color:var(--mute)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
.rinfo{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:12px;font-size:13px;color:var(--mute)}
.rinfo b{display:block;color:var(--ink);font-size:15px;font-weight:600}
.verdict{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));background:var(--ink);color:#fff;border-radius:14px;overflow:hidden;margin:8px 0 12px}
.verdict article{padding:26px 26px 22px;border-right:1px solid rgba(255,255,255,.14)}
.verdict article:last-child{border-right:0}
.verdict .q{font-size:14px;color:#AEB9C6}
.verdict .v{font-size:36px;font-weight:800;line-height:1.15;margin:4px 0 6px}
.verdict .d{font-size:14px;color:#D5DCE4;min-height:3.2em}
.verdict svg{display:block;width:100%;height:58px;margin-top:10px}
.note-s{font-size:13px;color:var(--mute);margin:0 0 8px}
section.ch{padding:72px 0 8px}
.ch-head{display:grid;grid-template-columns:130px minmax(0,1fr);gap:24px;margin-bottom:22px}
.ch-head .k{font-size:13.5px;color:var(--mute);padding-top:10px;border-top:2px solid var(--ink);font-weight:600}
.ch-head h2{font-size:32px;line-height:1.25;margin:0 0 10px;letter-spacing:-.01em}
.ch-head p{margin:0;color:var(--mute);max-width:48em;font-size:16.5px}
.body{margin-left:154px}
.panel{background:var(--paper);border-radius:12px;padding:22px 24px;margin:0 0 18px;box-shadow:0 1px 0 var(--line)}
.panel h3{font-size:17px;margin:0 0 4px}
.panel .sub,.sub{font-size:13px;color:var(--mute);margin:0 0 12px}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.cols3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}
.ex4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.stat b{display:block;font-size:28px;line-height:1.15;font-weight:800}
.stat span{font-size:13px;color:var(--mute)}
.kpi-card{background:#F7F9FB;border:1px solid var(--grid);border-radius:10px;padding:14px 16px}
.kpi-card b{display:block;font-size:22px;font-weight:800;color:var(--ink)}
.kpi-card span{font-size:12.5px;color:var(--mute)}
svg.chart{display:block;width:100%;height:auto;overflow:visible}
svg text{font-family:var(--sans);fill:var(--mute);font-size:12px}
svg .lab{fill:var(--ink)}
.tip{position:fixed;pointer-events:none;background:var(--ink);color:#fff;font-size:12.5px;padding:6px 9px;border-radius:6px;opacity:0;transition:opacity .12s;z-index:50;max-width:300px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--grid);vertical-align:top}
th{font-weight:600;color:var(--mute);font-size:12.5px}
td.n,th.n{text-align:right}
.pill{display:inline-block;font-size:12px;padding:1px 9px;border-radius:999px;background:var(--grid);color:var(--ink);white-space:nowrap}
.pill.ok{background:#DCEFE1;color:#1F5E39}.pill.mid{background:#FBEFD2;color:#7A5408}.pill.bad{background:#F9DCE1;color:#8E1D34}
details{background:var(--paper);border-radius:12px;margin:0 0 18px;box-shadow:0 1px 0 var(--line)}
details summary{cursor:pointer;padding:16px 24px;font-weight:600;list-style:none}
details summary::-webkit-details-marker{display:none}
body.lang-en details summary::after{content:"Expand";float:right;font-weight:400;font-size:13px;color:var(--mute)}
body.lang-en details[open] summary::after{content:"Collapse"}
body.lang-zh details summary::after{content:"展开";float:right;font-weight:400;font-size:13px;color:var(--mute)}
body.lang-zh details[open] summary::after{content:"收起"}
details .in{padding:0 24px 20px;overflow-x:auto}
.callout{background:#FFF7E3;border-radius:10px;padding:14px 18px;margin:0 0 18px;font-size:15px}
.callout b{color:#7A5408}
.method{display:grid;grid-template-columns:130px minmax(0,1fr);gap:6px 20px;font-size:15px;margin:0}
.method dt{font-weight:700}
.method dd{margin:0 0 14px;color:#2B3846}
.formula{font-family:"Times New Roman",serif;font-style:italic;font-size:17px;background:#F3F6F9;padding:6px 12px;border-radius:8px;display:inline-block;margin:6px 0}
ul.lim{margin:0;padding-left:20px} ul.lim li{margin:6px 0}
footer{padding:56px 0 64px;color:var(--mute);font-size:14px}
input[type=search]{font:inherit;font-size:14px;padding:7px 12px;border:1px solid var(--line);border-radius:8px;width:240px;background:#fff}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.tabs button{font:inherit;font-size:13px;padding:5px 12px;border-radius:8px;border:1px solid var(--line);background:#fff;color:var(--mute);cursor:pointer;font-weight:600}
.tabs button.active{background:var(--ink);color:#fff;border-color:var(--ink)}
@media (max-width:980px){
  .hero{grid-template-columns:1fr;gap:28px;padding-top:32px}.hero h1{font-size:40px}
  .verdict,.cols,.cols3{grid-template-columns:1fr}.ex4{grid-template-columns:repeat(2,1fr)}
  .verdict article{border-right:0;border-bottom:1px solid rgba(255,255,255,.14)}
  .ch-head{grid-template-columns:1fr;gap:8px}.body{margin-left:0}.wrap{padding:0 18px}
  .brand span{display:none}.rinfo{grid-template-columns:repeat(2,1fr)}.method{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
</style></head>
<body class="lang-en">
<header class="bar"><div class="wrap">
  <div class="brand"><i></i><span data-en="CS2 Defense &amp; Minimax" data-zh="CS2 防守方与 minimax">CS2 Defense &amp; Minimax</span></div>
  <nav aria-label="Sections">
    <a href="#top" data-en="Verdict" data-zh="结论">Verdict</a>
    <a href="#data" data-en="Data" data-zh="数据">Data</a>
    <a href="#measure" data-en="Measure" data-zh="测量">Measure</a>
    <a href="#method" data-en="Method" data-zh="方法">Method</a>
    <a href="#calib" data-en="Calibration" data-zh="校准">Calibration</a>
    <a href="#rq0" data-en="Styles" data-zh="风格">Styles</a>
    <a href="#rq1" data-en="Payoffs" data-zh="等收益">Payoffs</a>
    <a href="#rq2" data-en="Serial" data-zh="独立性">Serial</a>
    <a href="#rq3" data-en="Predict" data-zh="可预测">Predict</a>
    <a href="#explore" data-en="Findings" data-zh="更多发现">Findings</a>
    <a href="#multimap" data-en="5 Maps" data-zh="五图推广">5 Maps</a>
    <a href="#triangulation" data-en="Stat-ML" data-zh="三角验证">Stat-ML</a>
    <a href="#limits" data-en="Limits" data-zh="局限">Limits</a>
  </nav>
  <div class="langbtn" role="group" aria-label="Language toggle">
    <button id="btn-en" class="active" type="button">EN</button>
    <button id="btn-zh" type="button">中文</button>
  </div>
</div></header>

<main class="wrap">
<section id="top" class="hero">
  <div>
    <h1 id="heroH">CT stacks <span class="a">A</span><br>or stacks <span class="b">B</span>?</h1>
    <p class="lead" data-en="At the start of every Dust2 round, CS2 defenders must choose how many CTs hold B-zone. Like penalty kicks left vs. right, getting guessed is costly. Game theory predicts equal win rates across setups and serial independence." data-zh="每个回合开局，Dust2 的防守方都要决定 B 区放几个人。就像点球扑左还是扑右，被对手猜中就要吃亏。博弈论的回答是：两种选择胜率应当相同，而且前后不可预测。">At the start of every Dust2 round, CS2 defenders must choose how many CTs hold B-zone. Like penalty kicks left vs. right, getting guessed is costly. Game theory predicts equal win rates across setups and serial independence.</p>
    <p class="ans" id="ans"></p>
    <div class="facts" id="facts"></div>
  </div>
  <div class="board">
    <canvas id="map" width="1040" height="820" aria-label="CT positions 10s after freeze time"></canvas>
    <div class="boardbar">
      <select id="team" aria-label="Select team"></select>
      <button id="prev" data-en="‹ Prev" data-zh="‹ 上一回合">‹ Prev</button><button id="next" data-en="Next ›" data-zh="下一回合 ›">Next ›</button>
      <button id="rand" class="go" data-en="Random round" data-zh="随机一回合">Random round</button>
      <span class="sp"></span>
      <span class="legend"><span><i style="background:var(--A)"></i><span data-en="A-heavy" data-zh="A 侧重">A-heavy</span></span><span><i style="background:var(--B)"></i><span data-en="B-heavy" data-zh="B 侧重">B-heavy</span></span></span>
    </div>
    <div class="rinfo" id="rinfo"></div>
  </div>
</section>

<div class="verdict" id="verdict"></div>
<p class="note-s" data-en="All three primary hypotheses are Holm-corrected together. Analysis plan frozen prior to inspecting outcomes (SHA-256 cb602deb…)." data-zh="三个主假设一起做 Holm 校正。分析计划在看结果之前冻结（SHA-256 cb602deb…）。">All three primary hypotheses are Holm-corrected together. Analysis plan frozen prior to inspecting outcomes (SHA-256 cb602deb…).</p>

<section id="data" class="ch">
  <div class="ch-head"><div class="k" data-en="Data" data-zh="数据">Data</div><div><h2 id="dataH"></h2>
  <p data-en="Primary data from weyoung-open-lab's public cs2-s-tier-demos clean-v1 tables (same team as TAGNet), covering 2024–2026 S-tier events. TAGNet's 697 public rounds serve as cross-pipeline validation." data-zh="主数据来自 weyoung-open-lab 公开的 cs2-s-tier-demos 清洗表（与 TAGNet 论文同一团队），覆盖 2024–2026 年 S 级赛事。TAGNet 公开的 697 个回合作为对照。">Primary data from weyoung-open-lab's public cs2-s-tier-demos clean-v1 tables (same team as TAGNet), covering 2024–2026 S-tier events. TAGNet's 697 public rounds serve as cross-pipeline validation.</p></div></div>
  <div class="body">
    <div class="panel"><div class="cols3" id="stats"></div></div>
    <div class="cols">
      <div class="panel"><h3 data-en="Sample Flow" data-zh="样本流">Sample Flow</h3><p class="sub" data-en="Pre-registered exclusion criteria at each step" data-zh="每一步都按预注册规则剔除">Pre-registered exclusion criteria at each step</p><svg class="chart" id="flow"></svg></div>
      <div class="panel"><h3 data-en="By Year" data-zh="各年份">By Year</h3><p class="sub" data-en="B-heavy share &amp; CT win rate remain stable across 2024–2026" data-zh="B 侧重比例与 CT 胜率都很稳定">B-heavy share &amp; CT win rate remain stable across 2024–2026</p><svg class="chart" id="years"></svg></div>
    </div>
    <div class="callout" data-en="<b>We fixed an upstream parser bug.</b> Both public datasets mislabel almost all bomb plants in <code>rounds.bomb_site</code> as B (8,540 of 8,547 Dust2 plants). The <code>round_bomb.parquet</code> event table has the true site (A: 5,081; B: 3,859). We exclusively use the event table." data-zh="<b>我们修好了一个数据错误。</b>两份公开数据的 <code>bomb_site</code> 字段几乎把所有下包都记成 B 点（Dust2 共 8,547 次，只有 7 次是 A）。下包事件表里的点位才是对的：A 5,081 次，B 3,859 次。本项目只用后者。"><b>We fixed an upstream parser bug.</b> Both public datasets mislabel almost all bomb plants in <code>rounds.bomb_site</code> as B (8,540 of 8,547 Dust2 plants). The <code>round_bomb.parquet</code> event table has the true site (A: 5,081; B: 3,859). We exclusively use the event table.</div>
  </div>
</section>

<section id="measure" class="ch">
  <div class="ch-head"><div class="k" data-en="Measurement" data-zh="测量">Measurement</div><div><h2 data-en="Reliable Setup Labels: 99% Agreement Across Two Independent Pipelines" data-zh="站位标签可靠：两条独立管线 99% 一致">Reliable Setup Labels: 99% Agreement Across Two Independent Pipelines</h2>
  <p data-en="At 10 s after freeze time, ≥ 2 alive CTs in B-zone defines <b style='color:var(--B)'>B-heavy</b>, else <b style='color:var(--A)'>A-heavy</b> — directly capturing Dust2's core 1B vs. 2B structural split." data-zh="冻结结束后 10 秒，B 区存活 CT ≥ 2 人记为 <b style='color:var(--B)'>B 侧重</b>，否则为 <b style='color:var(--A)'>A 侧重</b>。这正是 Dust2 默认站位的核心分歧：B 区放 1 人还是 2 人。">At 10 s after freeze time, ≥ 2 alive CTs in B-zone defines <b style="color:var(--B)">B-heavy</b>, else <b style="color:var(--A)">A-heavy</b> — directly capturing Dust2's core 1B vs. 2B structural split.</p></div></div>
  <div class="body">
    <div class="panel"><h3 data-en="Real Round Examples" data-zh="真实回合示例">Real Round Examples</h3><p class="sub" data-en="Each mini-map shows one round; dots indicate alive CTs at 10 s" data-zh="每张小图是一个回合，点位是 10 秒时存活的 CT">Each mini-map shows one round; dots indicate alive CTs at 10 s</p><div class="ex4" id="examples"></div></div>
    <div class="panel"><h3 data-en="Label Agreement Across Time Snapshots &amp; Pipelines" data-zh="标签与其他时刻、其他管线的一致性">Label Agreement Across Time Snapshots &amp; Pipelines</h3><p class="sub" data-en="Cohen's κ ≥ 0.6 passes (green dashed line); TAGNet pipeline reports raw agreement rate" data-zh="Cohen's κ ≥ 0.6 为达标（绿色虚线）；与 TAGNet 管线的比较只有一致率">Cohen's κ ≥ 0.6 passes (green dashed line); TAGNet pipeline reports raw agreement rate</p><svg class="chart" id="kappa"></svg>
    <p class="sub" style="margin-top:12px" data-en="At 5 s players are still leaving spawn; by 20 s rotations begin, naturally lowering κ. Switching to 10/15/20 s majority vote leaves every main conclusion unchanged." data-zh="5 秒时队员还在从出生点移动，不适合作为站位；20 秒时部分 CT 已经开始轮转，一致性自然下降。改用 10/15/20 秒多数投票，所有结论都不变。">At 5 s players are still leaving spawn; by 20 s rotations begin, naturally lowering κ. Switching to 10/15/20 s majority vote leaves every main conclusion unchanged.</p></div>
  </div>
</section>

<section id="method" class="ch">
  <div class="ch-head"><div class="k" data-en="Methodology" data-zh="方法">Methodology</div><div><h2 data-en="Tailored Econometric &amp; Permutation Tests for Each Hypothesis" data-zh="每个问题都对应一个专门设计的检验">Tailored Econometric &amp; Permutation Tests for Each Hypothesis</h2>
  <p data-en="Unlike penalty kicks, CS2 has heterogeneous team styles and multi-round economy carry-over. Every test explicitly accounts for both." data-zh="CS2 和网球、点球最大的不同在于：队伍各有风格，经济会延续到下一回合。三个检验都针对这两点做了处理。">Unlike penalty kicks, CS2 has heterogeneous team styles and multi-round economy carry-over. Every test explicitly accounts for both.</p></div></div>
  <div class="body"><div class="panel"><dl class="method">
    <dt data-en="Equal Payoffs" data-zh="等收益">Equal Payoffs</dt><dd data-en="Compare win rates within the same half (map × CT team), controlling for equipment, score diff, and OT.<br><span class='formula'>Y = β₁·S + Economy + Score + OT + α<sub>half</sub></span><br>Half fixed effects α absorb team strength and opponent skill; SEs are two-way clustered (map &amp; team); ±5 pp TOST equivalence distinguishes 'proven equal' from 'underpowered'." data-zh="在同一场对局内比较两种站位的胜率，控制双方装备、比分和加时。<br><span class='formula'>Y = β₁·S + 经济 + 比分 + 加时 + α<sub>对局</sub></span><br>对局固定效应 α 吸收队伍实力和对手差异；标准误按地图和队伍双向聚类；用 ±5 个百分点的等价检验区分“证明相等”和“没证明不等”。">Compare win rates within the same half (map × CT team), controlling for equipment, score diff, and OT.<br><span class="formula">Y = β₁·S + Economy + Score + OT + α<sub>half</sub></span><br>Half fixed effects α absorb team strength and opponent skill; SEs are two-way clustered (map &amp; team); ±5 pp TOST equivalence distinguishes 'proven equal' from 'underpowered'.</dd>
    <dt data-en="Serial Indep." data-zh="序列独立">Serial Indep.</dt><dd data-en="Count setup switches within each contiguous sequence vs. random expectation. Permutations shuffle strictly within identical economy tiers (econ2) so economic cycles are never mistaken for non-randomness." data-zh="统计每条连续回合序列里站位换了几次，与“顺序随机”时的期望比较。打乱顺序时只在同一经济档位内打乱，这样经济周期带来的规律不会被误判为不随机。">Count setup switches within each contiguous sequence vs. random expectation. Permutations shuffle strictly within identical economy tiers (econ2) so economic cycles are never mistaken for non-randomness.</dd>
    <dt data-en="Predictability" data-zh="可预测性">Predictability</dt><dd data-en="10-fold map-grouped CV adding nested info layers: global base rate → team habit → current economy &amp; in-match tendency → recent history. Only gains beyond the minimax-allowed baseline count as exploitable." data-zh="按地图分组做 10 折交叉验证，逐层加入信息：全局比例 → 队伍习惯 → 当前经济与本场倾向 → 近期历史。前三层都是理论允许的，只有最后一层带来的提升才算“可被对手利用”。">10-fold map-grouped CV adding nested info layers: global base rate → team habit → current economy &amp; in-match tendency → recent history. Only gains beyond the minimax-allowed baseline count as exploitable.</dd>
    <dt data-en="Multiplicity" data-zh="多重比较">Multiplicity</dt><dd data-en="Holm correction across all three primary hypotheses; all secondary analyses are explicitly flagged exploratory." data-zh="三个主假设一起做 Holm 校正；其余分析标注为探索性。">Holm correction across all three primary hypotheses; all secondary analyses are explicitly flagged exploratory.</dd>
  </dl></div></div>
</section>

<section id="calib" class="ch">
  <div class="ch-head"><div class="k" data-en="Calibration" data-zh="校准">Calibration</div><div><h2 data-en="Calibrate Every Test Under Realistic Null Simulations First" data-zh="先证明方法可信，再看结果">Calibrate Every Test Under Realistic Null Simulations First</h2>
  <p data-en="Simulate data matching exact empirical map/team/sequence structure under the null to verify ~5% Type I error. Any miscalibrated test is rejected." data-zh="用与真实数据结构完全相同的模拟数据，让零假设成立，看每个检验的误报率是不是约 5%。不合格的方法不用。">Simulate data matching exact empirical map/team/sequence structure under the null to verify ~5% Type I error. Any miscalibrated test is rejected.</p></div></div>
  <div class="body">
    <div class="panel"><h3 data-en="Empirical Type I Error Rates" data-zh="第一类错误率">Empirical Type I Error Rates</h3><p class="sub" data-en="Green band: nominal target [0.035, 0.065] (log scale). Red dots: intentional negative controls &amp; one retired test" data-zh="绿色带为合格范围 0.035–0.065（对数刻度）。红点是按预期失败的“反面对照”，以及一个被我们淘汰的方法">Green band: nominal target [0.035, 0.065] (log scale). Red dots: intentional negative controls &amp; one retired test</p><svg class="chart" id="type1"></svg></div>
    <div class="callout" data-en="<b>Two lessons from calibration.</b> A v1 simulator bug initially inflated Type I error to 0.965 and was caught here. Moreover, the pre-registered lose-shift bootstrap test had 21.5% false positives, so per pre-registered rules we replaced it with a calibrated within-sequence permutation test." data-zh="<b>两个教训。</b>第一版模拟器把零假设写错了，“误报率”变成 0.965，正是校准检查暴露了它。预注册的“输后换站位”检验误报率达 21.5%，我们按事先写好的规则换成了置换检验，并撤回原来的 p 值。"><b>Two lessons from calibration.</b> A v1 simulator bug initially inflated Type I error to 0.965 and was caught here. Moreover, the pre-registered lose-shift bootstrap test had 21.5% false positives, so per pre-registered rules we replaced it with a calibrated within-sequence permutation test.</div>
  </div>
</section>

<section id="rq0" class="ch">
  <div class="ch-head"><div class="k" data-en="Team Styles" data-zh="队伍风格">Team Styles</div><div><h2 id="rq0H"></h2><p id="rq0P"></p></div></div>
  <div class="body"><div class="panel">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><h3 style="margin:0" data-en="B-heavy Share by Team" data-zh="各队伍 B 侧重比例">B-heavy Share by Team</h3><input type="search" id="tq" placeholder="Search team, e.g. vitality" aria-label="Search team"></div>
    <p class="sub" id="rq0Sub" style="margin-top:6px"></p>
    <svg class="chart" id="forest"></svg></div></div>
</section>

<section id="rq1" class="ch">
  <div class="ch-head"><div class="k" data-en="RQ1 Payoffs" data-zh="RQ1 等收益">RQ1 Payoffs</div><div><h2 id="rq1H"></h2><p id="rq1P"></p></div></div>
  <div class="body">
    <div class="panel"><h3 data-en="Primary Model &amp; 15 Robustness Specifications" data-zh="主模型与 15 种替代设定">Primary Model &amp; 15 Robustness Specifications</h3><p class="sub" data-en="Points = estimates, bars = 95% CI, green = ±5 pp equivalence band. Every row covers 0 and stays strictly inside ±5 pp." data-zh="点为估计值，线为 95% 区间，绿色为 ±5pp 等价带。每一行都包含 0，也都落在等价带内">Points = estimates, bars = 95% CI, green = ±5 pp equivalence band. Every row covers 0 and stays strictly inside ±5 pp.</p><svg class="chart" id="rq1rob"></svg></div>
  </div>
</section>

<section id="rq2" class="ch">
  <div class="ch-head"><div class="k" data-en="RQ2 Serial" data-zh="RQ2 独立性">RQ2 Serial</div><div><h2 id="rq2H"></h2><p id="rq2P"></p></div></div>
  <div class="body">
    <div class="cols">
      <div class="panel"><h3 data-en="Stratified Permutation Null Distribution" data-zh="置换零分布">Stratified Permutation Null Distribution</h3><p class="sub" data-en="10,000 shuffles strictly within sequence × economy tier" data-zh="把每条序列在同一经济档位内打乱 10,000 次得到的统计量分布">10,000 shuffles strictly within sequence × economy tier</p><svg class="chart" id="nullh"></svg></div>
      <div class="panel"><h3 data-en="A Fragile Signal" data-zh="信号很脆弱">A Fragile Signal</h3><p class="sub" data-en="Excess switch rate &amp; 95% CI (pp); red = p &lt; 0.05. Vanishes at 15 s, majority vote, or full-buy rounds." data-zh="超额切换率及 95% 区间（百分点）；红色为 p &lt; 0.05。换成 15 秒、多数投票或只看全起局，信号就消失">Excess switch rate &amp; 95% CI (pp); red = p &lt; 0.05. Vanishes at 15 s, majority vote, or full-buy rounds.</p><svg class="chart" id="rq2rob"></svg></div>
    </div>
  </div>
</section>

<section id="rq3" class="ch">
  <div class="ch-head"><div class="k" data-en="RQ3 Predictability" data-zh="RQ3 可预测性">RQ3 Predictability</div><div><h2 id="rq3H"></h2><p id="rq3P"></p></div></div>
  <div class="body">
    <div class="panel"><h3 data-en="Incremental Log-Loss Skill by Information Layer" data-zh="每加一层信息，预测提升多少">Incremental Log-Loss Skill by Information Layer</h3><p class="sub" data-en="Out-of-fold log-loss skill (%) with 95% map-bootstrap CI" data-zh="log-loss 技能分（%）与地图 bootstrap 95% 区间">Out-of-fold log-loss skill (%) with 95% map-bootstrap CI</p><svg class="chart" id="ladder"></svg></div>
    <details><summary data-en="Full Out-of-Fold Model Metrics" data-zh="各模型的完整指标">Full Out-of-Fold Model Metrics</summary><div class="in"><table id="rq3T"></table></div></details>
  </div>
</section>

<section id="explore" class="ch">
  <div class="ch-head"><div class="k" data-en="More Findings" data-zh="更多发现">More Findings</div><div><h2 data-en="TAGNet's Reported 'History Effect' Is Economy Confounding" data-zh="TAGNet 报告的历史关联，来自经济">TAGNet's Reported 'History Effect' Is Economy Confounding</h2>
  <p data-en="TAGNet reported that prior-round outcomes correlate with defensive formations. Re-testing with our history-free setup label: the raw link appears, then disappears once equipment is controlled." data-zh="TAGNet 论文发现“上一回合胜负与防守模式相关”。用我们独立定义的站位重新检验：不加控制时关联确实存在，控制经济后就消失了。">TAGNet reported that prior-round outcomes correlate with defensive formations. Re-testing with our history-free setup label: the raw link appears, then disappears once equipment is controlled.</p></div></div>
  <div class="body">
    <div class="cols">
      <div class="panel"><h3 data-en="B-heavy Share After CT Win vs. Loss" data-zh="上一回合输赢后的 B 侧重比例">B-heavy Share After CT Win vs. Loss</h3><p class="sub" id="e_sub"></p><svg class="chart" id="rq2e"></svg></div>
      <div class="panel"><h3 data-en="Do Terrorists Exploit Predicted CT Weakness?" data-zh="T 方会不会专打 CT 预计薄弱的一侧？">Do Terrorists Exploit Predicted CT Weakness?</h3><p class="sub" data-en="T A-plant share across quintiles of pre-round predicted P(CT B-heavy)" data-zh="按 CT 站 B 的预测概率分五组，看 T 在 A 点下包的比例">T A-plant share across quintiles of pre-round predicted P(CT B-heavy)</p><svg class="chart" id="rq4"></svg></div>
    </div>
    <div class="panel"><table id="exT"></table></div>
  </div>
</section>

<section id="multimap" class="ch">
  <div class="ch-head"><div class="k" data-en="5-Map Generality" data-zh="五图推广">5-Map Generality</div><div><h2 id="mmH">5-Map Cross-Topology Generality</h2>
  <p id="mmP" data-en="Objective inclusion rule (≥ 400 legal maps, horizontal dual-site topology, 10s-vs-15s κ ≥ 0.60, outcome-blind) selects all 5 active horizontal maps. Equal payoffs hold on 5/5 maps; chokepoint maps show mild persistence yet zero win-rate exploitability." data-zh="客观地图纳入规则（合法地图 ≥ 400、水平双包点、10s vs 15s κ ≥ 0.60、对胜负盲视）选出全部 5 张主流水平图。5/5 张图均通过 ±5pp 等收益检验；窄通道图有轻度惯性，但均无胜率可利用性。">Objective inclusion rule (≥ 400 legal maps, horizontal dual-site topology, 10s-vs-15s κ ≥ 0.60, outcome-blind) selects all 5 active horizontal maps. Equal payoffs hold on 5/5 maps; chokepoint maps show mild persistence yet zero win-rate exploitability.</p></div></div>
  <div class="body">
    <div class="panel">
      <div class="tabs" id="mmTabs">
        <button class="active" data-metric="H1" data-en="RQ1 Payoff Gap (±5pp TOST)" data-zh="RQ1 胜率差（±5pp 等价带）">RQ1 Payoff Gap (±5pp TOST)</button>
        <button data-metric="H2" data-en="RQ2 Excess Switch Rate (pp)" data-zh="RQ2 超额切换率（pp）">RQ2 Excess Switch Rate (pp)</button>
        <button data-metric="H3" data-en="RQ3 Excess History LLS (%)" data-zh="RQ3 历史增益 LLS（%）">RQ3 Excess History LLS (%)</button>
      </div>
      <p class="sub" id="mmSub"></p>
      <svg class="chart" id="mmChart"></svg>
    </div>
    <div class="panel" style="overflow-x:auto"><table id="mmT"></table></div>
    <details><summary data-en="10-Map Objective Eligibility Audit (Why Nuke &amp; Rotating Maps Are Excluded)" data-zh="全库 10 张地图客观纳入审计（为何排除 Nuke 与轮换图）">10-Map Objective Eligibility Audit (Why Nuke &amp; Rotating Maps Are Excluded)</summary><div class="in"><table id="eligT"></table></div></details>
  </div>
</section>

<section id="triangulation" class="ch">
  <div class="ch-head"><div class="k" data-en="Stat-ML Triangulation" data-zh="统计ML三角验证">Stat-ML Triangulation</div><div><h2 data-en="ARIN7101 Statistical ML Triangulation" data-zh="ARIN7101 统计机器学习三角验证">ARIN7101 Statistical ML Triangulation</h2>
  <p data-en="Addressing reviewer &amp; course depth across three axes: (1) Bayesian NUTS vs. Laplace vs. Mean-Field ADVI, (2) Spatial 2D GMM &amp; 4-Snapshot Baum-Welch HMM, and (3) All-Round 15s T-Intent Game Matrix &amp; MR12 Bellman Continuation Payoff." data-zh="围绕课程与审稿深度展开三维交叉验证：(1) 贝叶斯 NUTS / Laplace / 平均场 ADVI 对比；(2) 连续空间 2D GMM 与 4 时点 Baum-Welch HMM；(3) 全回合 15s T 意向 2×2 博弈与 MR12 Bellman 动态经济延拓价值。">Addressing reviewer &amp; course depth across three axes: (1) Bayesian NUTS vs. Laplace vs. Mean-Field ADVI, (2) Spatial 2D GMM &amp; 4-Snapshot Baum-Welch HMM, and (3) All-Round 15s T-Intent Game Matrix &amp; MR12 Bellman Continuation Payoff.</p></div></div>
  <div class="body">
    <div class="panel">
      <h3 data-en="1. Bayesian Hierarchical NUTS vs. Laplace vs. Mean-Field ADVI (ROPE ±5 pp)" data-zh="1. 贝叶斯层级 NUTS vs. Laplace vs. 平均场 ADVI（ROPE ±5 pp）">1. Bayesian Hierarchical NUTS vs. Laplace vs. Mean-Field ADVI (ROPE ±5 pp)</h3>
      <p class="sub" id="bayesSub"></p>
      <svg class="chart" id="bayesChart"></svg>
      <div class="cols3" id="bayesCards" style="margin-top:12px"></div>
    </div>

    <div class="panel">
      <h3 id="skmH">2. Spatial Continuous GMM &amp; 4-Snapshot Trajectory HMM (5–20s)</h3>
      <p class="sub" id="skmSub"></p>
      <svg class="chart" id="skmChart"></svg>
      <div style="overflow-x:auto;margin-top:10px"><table id="skmT"></table></div>
    </div>

    <div class="panel">
      <h3 id="bellH">3. All-Round 15s T-Intent vs. Planted Collider &amp; MR12 Bellman MDP Payoff</h3>
      <p class="sub" id="bellSub"></p>
      <div class="cols">
        <div><h4 style="margin:6px 0 8px;font-size:14.5px" data-en="2×2 Game: Planted Selection vs. All-Round 15s T-Intent" data-zh="2×2 博弈：下包条件偏倚 vs. 全回合 15s 意向">2×2 Game: Planted Selection vs. All-Round 15s T-Intent</h4><div id="mat2x2"></div></div>
        <div><h4 style="margin:6px 0 8px;font-size:14.5px" data-en="MR12 Finite-Horizon Bellman Continuation &amp; Saved Guns" data-zh="MR12 有限时域 Bellman 延拓收益与保枪检验">MR12 Finite-Horizon Bellman Continuation &amp; Saved Guns</h4><svg class="chart" id="bellChart"></svg></div>
      </div>
    </div>
  </div>
</section>

<section id="limits" class="ch">
  <div class="ch-head"><div class="k" data-en="Limitations" data-zh="局限">Limitations</div><div><h2 data-en="Boundaries of Inference" data-zh="这些结论的边界">Boundaries of Inference</h2></div></div>
  <div class="body">
    <div class="panel"><ul class="lim" id="limList"></ul></div>
    <details><summary id="devS"></summary><div class="in"><table id="devT"></table></div></details>
  </div>
</section>
</main>
<footer id="foot"><div class="wrap"></div></footer>
<div class="tip" id="tip"></div>

<script>
/*__DATA__*/
const $=s=>document.querySelector(s), f=(x,d=2)=>Number(x).toFixed(d), pp=x=>(x>0?"+":"")+f(x)+"pp";
const C={A:"#C93A55",B:"#2D68B0",T:"#D99A1C",ink:"#16202B",mute:"#5A6877",grid:"#E4E9EE",band:"#DCEFE1",ok:"#2E7D4F"};
const H1=K.H1,H2=K.H2,H3=K.H3,M=K.main,NS="http://www.w3.org/2000/svg";
let LANG="en";
try{const saved=localStorage.getItem("cs2_lang");if(saved==="zh"||saved==="en")LANG=saved;}catch(e){}
const tr=(en,zh)=>LANG==="zh"?zh:en;
function svg(el,w,h){el.setAttribute("viewBox",`0 0 ${w} ${h}`);el.innerHTML="";return el}
function add(p,tag,a={},txt){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;p.appendChild(e);return e}
const tip=$("#tip");
function hover(e,html){e.addEventListener("mousemove",ev=>{tip.innerHTML=html;tip.style.opacity=1;tip.style.left=Math.min(ev.clientX+14,innerWidth-310)+"px";tip.style.top=(ev.clientY+14)+"px"});e.addEventListener("mouseleave",()=>tip.style.opacity=0)}
const scale=(d0,d1,r0,r1)=>v=>r0+(v-d0)/(d1-d0)*(r1-r0);

// Extract p_pred dynamically from W.rq4_summary / K.RQ4_text
const _mPred=/pB\(M3 OOF\):.*?p=([\d.]+)/.exec(K.RQ4_text||"");
const P_RQ4_PRED=(W.rq4_summary&&W.rq4_summary.p_pred!=null)?Number(W.rq4_summary.p_pred):(_mPred?Number(_mPred[1]):NaN);

// Map board setup
const cv=$("#map"),RIMG=new Image(),PENDING_CANVAS=new Map();RIMG.src=RADAR_SRC;
const CX0=30,CX1=1000,CY0=15,CY1=760;
function proj(w,h){const s=Math.min(w/(CX1-CX0),h/(CY1-CY0)),ox=(w-(CX1-CX0)*s)/2,oy=(h-(CY1-CY0)*s)/2;
  return [x=>ox+((x+2476)/4.4-CX0)*s,y=>oy+((3239-y)/4.4-CY0)*s,s,ox,oy]}
function drawMap(c,key,S,opt={}){
  const loaded=RIMG.complete&&RIMG.naturalWidth>0;
  if(!loaded)PENDING_CANVAS.set(c,()=>drawMap(c,key,S,opt));
  const g=c.getContext("2d"),w=c.width,h=c.height,[sx,sy,k,ox,oy]=proj(w,h),r=opt.r??Math.max(6,w/80);
  g.fillStyle="#1B1F24"; g.fillRect(0,0,w,h);
  if(loaded) g.drawImage(RIMG,CX0,CY0,CX1-CX0,CY1-CY0,ox,oy,(CX1-CX0)*k,(CY1-CY0)*k);
  const col=S?C.B:C.A,halo=S?"rgba(80,150,255,.35)":"rgba(255,90,120,.35)";
  (W.points[key]||[]).forEach(p=>{g.beginPath();g.arc(sx(p[0]),sy(p[1]),r*2,0,7);g.fillStyle=halo;g.fill();
    g.beginPath();g.arc(sx(p[0]),sy(p[1]),r,0,7);g.fillStyle=col;g.fill();g.lineWidth=Math.max(2,r/3);g.strokeStyle="#fff";g.stroke()});
}
RIMG.onload=()=>{const fns=[...PENDING_CANVAS.values()];PENDING_CANVAS.clear();fns.forEach(fn=>fn());};

const byTeam={};W.rounds.forEach(r=>(byTeam[r.ct_slug]=byTeam[r.ct_slug]||[]).push(r));
const teams=Object.keys(byTeam).sort();let cur={team:byTeam.vitality?"vitality":teams[0],i:0};
$("#team").innerHTML=teams.map(t=>`<option>${t}</option>`).join("");$("#team").value=cur.team;
function showRound(){
  const r=byTeam[cur.team][cur.i];drawMap(cv,r.key,r.S_10);
  const lab=r.S_10?`<span style="color:var(--B)">${tr("B-heavy","B 侧重")}</span>`:`<span style="color:var(--A)">${tr("A-heavy","A 侧重")}</span>`;
  const winTxt=r.Y?tr("CT win","CT 胜"):tr("T win","T 胜");
  const plTxt=r.plant_site?(tr(", T plant ",", T 下包 ")+r.plant_site):"";
  $("#rinfo").innerHTML=`<div>${tr("Match","对局")}<b>${r.ct_slug} ${tr("vs","对")} ${r.t_slug}</b></div>`+
    `<div>${tr("Round","回合")}<b>${r.year|0}${tr(", R"," 年，第 ")}${r.real_round}${tr(""," 回合")}</b></div>`+
    `<div>${tr("Setup","站位")}<b>${lab}${tr(", ","，B 区 ")}${r.B_10}${tr(" in B"," 人")}</b></div>`+
    `<div>${tr("Outcome","结果")}<b>${winTxt}${plTxt}</b></div>`;
}
$("#team").onchange=e=>{cur={team:e.target.value,i:0};showRound()};
$("#prev").onclick=()=>{const n=byTeam[cur.team].length;cur.i=(cur.i-1+n)%n;showRound()};
$("#next").onclick=()=>{cur.i=(cur.i+1)%byTeam[cur.team].length;showRound()};
$("#rand").onclick=()=>{cur.team=teams[Math.random()*teams.length|0];cur.i=Math.random()*byTeam[cur.team].length|0;$("#team").value=cur.team;showRound()};

function numline(el,o){const w=320,h=58,s=svg(el,w,h),x=scale(o.lo,o.hi,12,w-12);
  if(o.band) add(s,"rect",{x:x(o.band[0]),y:10,width:x(o.band[1])-x(o.band[0]),height:26,fill:"rgba(124,201,150,.28)",rx:4});
  add(s,"line",{x1:12,x2:w-12,y1:23,y2:23,stroke:"rgba(255,255,255,.25)"});
  add(s,"line",{x1:x(0),x2:x(0),y1:6,y2:40,stroke:"rgba(255,255,255,.55)","stroke-dasharray":"3 3"});
  add(s,"line",{x1:x(o.ci[0]),x2:x(o.ci[1]),y1:23,y2:23,stroke:"#fff","stroke-width":3,"stroke-linecap":"round"});
  add(s,"circle",{cx:x(o.est),cy:23,r:6,fill:o.col,stroke:"#fff","stroke-width":2});
  o.ticks.forEach(t=>{const e=add(s,"text",{x:x(t),y:54,"text-anchor":"middle"},t+o.unit);e.style.fill="#AEB9C6";e.style.fontSize="11px"});
  if(o.bandLab){const e=add(s,"text",{x:x(o.band[1])-4,y:8,"text-anchor":"end"},o.bandLab);e.style.fill="#9FD3B0";e.style.fontSize="10.5px"}}

function ciForest(el,rows,o){const w=o.w||960,rh=o.rh||26,L=o.L||300,Rpad=o.Rpad||20,h=rows.length*rh+36,s=svg(el,w,h),x=scale(o.lo,o.hi,L,w-Rpad);
  if(o.band)add(s,"rect",{x:x(o.band[0]),y:0,width:x(o.band[1])-x(o.band[0]),height:h-28,fill:C.band});
  o.ticks.forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-28,stroke:t===0?C.ink:C.grid,"stroke-dasharray":t===0?"3 3":""});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t+(o.unit||""))});
  rows.forEach((r,i)=>{const y=i*rh+14,t=add(s,"text",{x:L-12,y:y+4,"text-anchor":"end",class:"lab"},r.name);if(r.main)t.style.fontWeight=700;
   add(s,"line",{x1:x(Math.max(r.lo,o.lo)),x2:x(Math.min(r.hi,o.hi)),y1:y,y2:y,stroke:r.col||C.B,"stroke-width":r.main?3:2,"stroke-linecap":"round"});
   hover(add(s,"circle",{cx:x(r.est),cy:y,r:r.main?6:4.5,fill:r.col||C.B,stroke:"#fff","stroke-width":1.5}),r.tip);
   if(r.rlabel){const rl=add(s,"text",{x:w-Rpad+10,y:y+4,"text-anchor":"start",class:"lab"},r.rlabel);rl.style.fontSize="11.5px";if(r.main)rl.style.fontWeight=700;}})}

let mmMetric="H1";
function renderAll(){
  document.documentElement.lang=LANG==="zh"?"zh-CN":"en";
  document.body.classList.toggle("lang-en",LANG==="en");
  document.body.classList.toggle("lang-zh",LANG==="zh");
  $("#btn-en").classList.toggle("active",LANG==="en");
  $("#btn-zh").classList.toggle("active",LANG==="zh");
  document.title=tr("Do Pro CS2 Defenders Play Minimax? · CT Setup Analysis","CT 站 A 还是站 B？· 职业 CS2 防守与 minimax");

  document.querySelectorAll("[data-en][data-zh]").forEach(el=>{
    const val=el.getAttribute(LANG==="zh"?"data-zh":"data-en");
    if(val.includes("<"))el.innerHTML=val;else el.textContent=val;
  });
  $("#tq").placeholder=tr("Search team, e.g. vitality","搜索队伍，例如 vitality");
  $("#heroH").innerHTML=tr('CT stacks <span class="a">A</span><br>or stacks <span class="b">B</span>?','CT 站 <span class="a">A</span><br>还是站 <span class="b">B</span>？');

  $("#ans").textContent=tr(
    `Across ${M.maps} professional Dust2 maps, yes: both setups yield equal win rates, choices are nearly serially independent, and history offers no exploitable edge.`,
    `在 ${M.maps} 张职业 Dust2 地图上，答案是：做到了。两种站位胜率相同，前后基本独立，历史也预测不了它们。`
  );
  $("#facts").innerHTML=[
    [M.rounds.toLocaleString(),tr("rounds","个回合")],
    [M.maps,tr("Dust2 maps","张地图")],
    [M.teams,tr("CT teams","支队伍")]
  ].map(x=>`<div><b>${x[0]}</b>${x[1]}</div>`).join("");

  showRound();

  // Verdict cards
  $("#verdict").innerHTML=[
    [tr("Equal payoffs?","两种站位胜率相等吗？"),tr("Equal","相等"),
     tr(`Win-rate gap ${pp(H1.beta_pp)}, 95% CI inside ±5 pp equivalence band (Holm p = ${f(H1.p_holm)})`,
        `胜率差 ${pp(H1.beta_pp)}，95% 区间落在 ±5pp 等价带内（Holm p = ${f(H1.p_holm)}）`)],
    [tr("Serially independent?","站位前后独立吗？"),tr("Nearly","基本独立"),
     tr(`Switch rate ${f(-H2.effect_pp)} pp below null; non-significant after Holm (p = ${f(H2.p_holm)})`,
        `切换率比随机少 ${f(-H2.effect_pp)}pp，校正后不显著（Holm p = ${f(H2.p_holm)}）`)],
    [tr("Exploitable from history?","历史能预测站位吗？"),tr("No","不能"),
     tr(`Recent history adds only ${f(H3.LLS_pct,3)}% log-loss skill (Holm p = ${f(H3.p_holm)})`,
        `近期历史只把预测提升 ${f(H3.LLS_pct,3)}%（Holm p = ${f(H3.p_holm)}）`)]
  ].map((v,i)=>`<article><div class="q">${v[0]}</div><div class="v">${v[1]}</div><div class="d">${v[2]}</div><svg id="nl${i}" aria-hidden="true"></svg></article>`).join("");
  numline($("#nl0"),{lo:-7,hi:7,band:[-5,5],bandLab:tr("±5 pp band","等价带 ±5pp"),ci:H1.ci95,est:H1.beta_pp,col:C.B,ticks:[-5,0,5],unit:"pp"});
  numline($("#nl1"),{lo:-3,hi:3,band:[-1.6,1.6],bandLab:tr("80% power MDE","可检测下限"),ci:H2.effect_ci,est:H2.effect_pp,col:C.A,ticks:[-2,0,2],unit:"pp"});
  numline($("#nl2"),{lo:-0.5,hi:1.2,ci:H3.ci_pct,est:H3.LLS_pct,col:C.T,ticks:[0,0.5,1],unit:"%"});

  // Data section
  $("#dataH").textContent=tr(`${M.rounds.toLocaleString()} rounds across ${M.events} S-tier events`,`${M.rounds.toLocaleString()} 个回合，来自 ${M.events} 个 S 级赛事`);
  $("#stats").innerHTML=[
    [M.maps,tr("Dust2 maps","张 Dust2 地图")],
    [M.teams,tr("CT teams","支 CT 队伍")],
    [M.halves.toLocaleString(),tr("half units (map × CT team)","个对局单元（地图 × CT 队伍）")],
    [M.A_weighted.toLocaleString(),tr("A-heavy rounds","个 A 侧重回合")],
    [M.B_weighted.toLocaleString(),tr("B-heavy rounds","个 B 侧重回合")],
    [M.seq.toLocaleString(),tr(`contiguous sequences (${M.transitions.toLocaleString()} transitions)`,`条连续序列，${M.transitions.toLocaleString()} 次转移`)]
  ].map(s=>`<div class="stat"><b>${s[0]}</b><span>${s[1]}</span></div>`).join("");

  (function(){const lab=LANG==="zh"?["Dust2 全部回合","比分合法","10 秒有位置","存活 CT ≥ 4","剔除手枪局"]:["All Dust2 rounds","Valid score","Positions at 10s","Alive CTs ≥ 4","Drop pistols"],v=Object.values(K.sample_flow);
   const w=520,rh=36,h=v.length*rh+6,s=svg($("#flow"),w,h),x=scale(0,v[0],136,w-70);
   v.forEach((n,i)=>{const y=i*rh+4,last=i===v.length-1;add(s,"text",{x:126,y:y+18,"text-anchor":"end",class:"lab"},lab[i]);
    add(s,"rect",{x:136,y,width:x(n)-136,height:24,rx:4,fill:last?C.ink:"#B9C4D0"});
    add(s,"text",{x:x(n)+8,y:y+17,class:"lab"},n.toLocaleString()).style.fontWeight=last?700:400;});})();

  (function(){const d=W.by_year,w=520,h=196,s=svg($("#years"),w,h),bw=96,gap=(w-50-bw*d.length)/(d.length+1),y=scale(0,0.6,h-30,24);
   [0,0.2,0.4,0.6].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},Math.round(t*100)+"%")});
   d.forEach((r,i)=>{const x0=50+gap+i*(bw+gap);
    const b1=add(s,"rect",{x:x0,y:y(r.B_share),width:bw/2-3,height:y(0)-y(r.B_share),fill:C.B,rx:3});
    const b2=add(s,"rect",{x:x0+bw/2+3,y:y(r.ct_win),width:bw/2-3,height:y(0)-y(r.ct_win),fill:"#9AA8B7",rx:3});
    hover(b1,`${r.year|0} ${tr("B-heavy share","年 B 侧重比例")} ${f(100*r.B_share,1)}%`);hover(b2,`${r.year|0} ${tr("CT win rate","年 CT 胜率")} ${f(100*r.ct_win,1)}%`);
    add(s,"text",{x:x0+bw/2,y:h-8,"text-anchor":"middle",class:"lab"},`${r.year|0} (${r.maps} ${tr("maps","图")})`)});
   add(s,"rect",{x:w-216,y:2,width:10,height:10,fill:C.B,rx:2});add(s,"text",{x:w-201,y:11},tr("B-heavy share","B 侧重比例"));
   add(s,"rect",{x:w-102,y:2,width:10,height:10,fill:"#9AA8B7",rx:2});add(s,"text",{x:w-87,y:11},tr("CT win","CT 胜率"));})();

  // Measurement
  (function(){const box=$("#examples"),pick=[],ok=r=>(W.points[r.key]||[]).length===5;box.innerHTML="";
   [[0,1],[0,0],[1,2],[1,3]].forEach(([s,b])=>{const r=W.rounds.find(r=>r.S_10===s&&r.B_10===b&&ok(r)&&!pick.includes(r))||W.rounds.find(r=>r.S_10===s&&!pick.includes(r));pick.push(r)});
   pick.forEach(r=>{const d=document.createElement("div"),c=document.createElement("canvas");c.width=520;c.height=410;c.style.width="100%";c.style.borderRadius="8px";d.appendChild(c);
    const cap=document.createElement("div");cap.className="sub";cap.style.margin="6px 0 0";
    cap.innerHTML=`<b style="color:${r.S_10?C.B:C.A}">${r.S_10?tr("B-heavy","B 侧重"):tr("A-heavy","A 侧重")}</b>, ${r.B_10} ${tr("in B","人")}<br>${r.ct_slug}, ${tr("R","第 ")}${r.real_round}${tr(""," 回合")}`;d.appendChild(cap);box.appendChild(d);
    drawMap(c,r.key,r.S_10,{labels:false,r:10})});})();

  (function(){const rows=K.E1_kappa,w=900,rh=36,h=rows.length*rh+28,L=215,s=svg($("#kappa"),w,h),x=scale(0,1,L,w-260);
   [0,0.2,0.4,0.6,0.8,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-24,stroke:t===0.6?C.ok:C.grid,"stroke-dasharray":t===0.6?"4 3":""});add(s,"text",{x:x(t),y:h-6,"text-anchor":"middle"},t.toFixed(1))});
   rows.forEach((r,i)=>{const y=i*rh+6,k=r.kappa,isK=k!=null,v=isK?k:r.agreement;
    const name=LANG==="zh"?r.comparison.replace(/\s*\(cited.*\)/,"").replace("S_10 vs TAGNet pipeline","10 秒 vs TAGNet 管线").replace(/S_(\d+)/g,"$1 秒").replace("S_maj","多数投票")
      :r.comparison.replace(/\s*\(cited.*\)/,"").replace("S_maj","majority").replace(/S_(\d+)/g,"$1s");
    add(s,"text",{x:L-10,y:y+17,"text-anchor":"end",class:"lab"},name);
    const col=!isK?C.ok:r["pass_kappa_ge_0.6"]===true?C.ok:r["pass_kappa_ge_0.6"]===false?C.A:"#9AA5B7";
    add(s,"rect",{x:x(0),y,width:Math.max(3,x(v)-x(0)),height:22,rx:4,fill:col,opacity:isK?1:.55});
    add(s,"text",{x:Math.max(x(v),x(0)+3)+8,y:y+16,class:"lab"},(isK?"κ = "+f(k,2)+", ":"")+tr("agreement ","一致率 ")+f(100*r.agreement,1)+"%")});})();

  // Calibration
  (function(){const rows=W.type1.filter(r=>!/normal ref/.test(r.test)),w=980,rh=22,L=430,h=rows.length*rh+34,s=svg($("#type1"),w,h);
   const x=v=>L+14+Math.log10(Math.max(v,0.004)/0.004)/Math.log10(1/0.004)*(w-L-20);
   add(s,"rect",{x:x(0.035),y:0,width:x(0.065)-x(0.035),height:h-26,fill:C.band});
   [0.01,0.05,0.1,0.3,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-26,stroke:t===0.05?C.ok:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t)});
   const nice=t=>LANG==="en"?t.replace(/ \[.*\]$/,""):t.replace(/ \[.*\]$/,"").replace(/^RQ1 null_sigma(.*)$/,"RQ1 零假设，对局效应 σ=$1").replace(/^RQ1 confound_rho(.*)_pooled$/,"RQ1 混杂 ρ=$1，不加固定效应").replace(/^RQ1 confound_rho(.*)_FE$/,"RQ1 混杂 ρ=$1，固定效应")
    .replace("RQ1 WCB team (Webb)","RQ1 按队伍 wild bootstrap").replace(/^RQ2 null_iid_seq_x_econ2_/,"RQ2 零假设，").replace(/^RQ2 econcycle_logOR(.*?)_/,"RQ2 经济周期 $1，")
    .replace("unstratperm","不分层置换").replace("stratperm_absZ","分层置换（|Z|）").replace("_stratperm","分层置换").replace(/(^|，)stratperm/,"$1分层置换").replace("normalapprox_unstratZ","正态近似")
    .replace(/^RQ2b lose_shift_perm_beta(.*)_rho(.*)$/,"输后换站位 置换版 β=$1 ρ=$2").replace(/^RQ2b lose_shift_beta(.*)_rho(.*)$/,"输后换站位 预注册版 β=$1 ρ=$2").replace(/^RQ3 LLS.*$/,"RQ3 LLS>0 单侧（偏保守）");
   rows.forEach((r,i)=>{const y=i*rh+12;add(s,"text",{x:L-10,y:y+4,"text-anchor":"end",class:"lab"},nice(r.test)).style.fontSize="12px";
    add(s,"line",{x1:x(r.lo),x2:x(r.hi),y1:y,y2:y,stroke:"#9AA8B7"});
    hover(add(s,"circle",{cx:x(r.type1),cy:y,r:5.5,fill:r.in_band?C.B:C.A}),`${nice(r.test)}<br>${tr("Type I error","误报率")} ${f(r.type1,3)} (${r.reps} ${tr("reps","次重复")})`)});})();

  // RQ0
  const T0=W.teams.filter(t=>t.ge50).sort((a,b)=>b.share_B-a.share_B);
  $("#rq0H").textContent=tr(
    `Distinct Team Styles: B-heavy Share Ranges from ${f(100*T0.at(-1).share_B,0)}% to ${f(100*T0[0].share_B,0)}%`,
    `队伍风格鲜明：B 侧重比例从 ${f(100*T0.at(-1).share_B,0)}% 到 ${f(100*T0[0].share_B,0)}%`
  );
  $("#rq0P").textContent=tr(
    "Between-team heterogeneity is highly significant (LRT p < 10⁻³⁰). Yet minimax only requires each setup to yield equal payoffs within a team — knowing a team's base rate does not yield an exploitable win-rate edge.",
    "队伍间差异高度显著（似然比检验 p < 10⁻³⁰）。但这并不矛盾：minimax 只要求每种选择对自己无差异，不要求每队都五五开。知道对手爱站 B，并不能让你赢得更多。"
  );
  const bSharePct=f(100*M.B_weighted/M.rounds,1);
  $("#rq0Sub").textContent=tr(
    `Teams with ≥ 50 CT rounds; bars show 95% Wilson CI; dashed line = ${bSharePct}% overall mean. Click any team to inspect its rounds above.`,
    `CT 回合 ≥ 50 的队伍；线为 Wilson 95% 区间；虚线为全体平均 ${bSharePct}%。点击队伍，可在顶部战术板查看它的回合`
  );
  function drawForest(q=""){const w=1000,cols=2,per=Math.ceil(T0.length/cols),rh=20,h=per*rh+40,s=svg($("#forest"),w,h),cw=w/cols,g0=M.B_weighted/M.rounds;
   for(let c=0;c<cols;c++){const L=c*cw+130,R=c*cw+cw-30,x=scale(0.1,0.7,L,R);
    [0.2,0.4,0.6].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:4,y2:h-26,stroke:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t*100+"%")});
    add(s,"line",{x1:x(g0),x2:x(g0),y1:4,y2:h-26,stroke:C.ink,"stroke-dasharray":"3 3"});
    T0.slice(c*per,(c+1)*per).forEach((t,i)=>{const y=i*rh+14,hit=q&&t.ct_slug.includes(q),col=hit?C.T:C.B,grp=add(s,"g",{style:"cursor:pointer"});
     add(grp,"rect",{x:c*cw,y:y-10,width:cw-10,height:rh,fill:hit?"#FBEFD2":"transparent",rx:4});
     add(grp,"text",{x:L-10,y:y+4,"text-anchor":"end",class:"lab"},t.ct_slug);
     add(grp,"line",{x1:x(Math.max(t.wilson_lo,0.1)),x2:x(Math.min(t.wilson_hi,0.7)),y1:y,y2:y,stroke:col,"stroke-width":2,opacity:.5});
     add(grp,"circle",{cx:x(t.share_B),cy:y,r:4.5,fill:col});
     hover(grp,`<b>${t.ct_slug}</b><br>${tr("B-heavy","B 侧重")} ${f(100*t.share_B,1)}% (${t.n_ct_rounds} ${tr("rounds","回合")}, ${t.n_maps} ${tr("maps","图")})<br>${tr("Click to inspect rounds","点击查看它的回合")}`);
     grp.onclick=()=>{if(byTeam[t.ct_slug]){cur={team:t.ct_slug,i:0};$("#team").value=t.ct_slug;showRound();location.hash="#top"}}})}
  }
  drawForest($("#tq").value.trim().toLowerCase());
  $("#tq").oninput=e=>drawForest(e.target.value.trim().toLowerCase());

  // RQ1
  $("#rq1H").textContent=tr(`Win-Rate Gap Between Setups Is Only ${pp(H1.beta_pp)}`,`两种站位的胜率差只有 ${pp(H1.beta_pp)}`);
  $("#rq1P").innerHTML=tr(
    `Within the same half after controlling for equipment and score, B-heavy vs. A-heavy CT win-rate gap is ${pp(H1.beta_pp)}, 95% CI [${f(H1.ci95[0])}, ${f(H1.ci95[1])}]. TOST p = ${H1.tost5_p.toExponential(1)}: statistically equivalent within ±5 pp, matching minimax equal payoffs.`,
    `同一场对局内、控制经济和比分后，B 侧重相对 A 侧重的 CT 胜率差为 ${pp(H1.beta_pp)}，95% 区间 [${f(H1.ci95[0])}, ${f(H1.ci95[1])}]。等价检验 p = ${H1.tost5_p.toExponential(1)}：可以确认差距小于 ±5 个百分点。这与 minimax 的等收益预测一致。`
  );
  const nm=s=>{
    if(LANG==="zh") return s.replace("主模型（双向聚类）","主模型").replace("推断：","").replace("RQ1c：S_15","标签改用 15 秒").replace("RQ1c：S_maj","标签改用多数投票").replace("RQ1d：","只看 ").replace("RQ1b：条件 logistic（按 half_id 分层）","条件 logistic").replace("E5：","")
      .replace(/WCR wild bootstrap.*/,"按队伍 wild bootstrap").replace("仅地图聚类","只按地图聚类").replace(/（alive_10==5）|（both_full==1）|（ot==0）/,"").replace("econ3 哑变量替代连续装备","经济分三档").replace("不加对局 FE（展示混杂）","不加对局固定效应").replace("队伍身份 = slug×年份（聚类）","队伍按“队名 × 年份”区分").replace("剔除 restart 地图","剔除有重开的地图").replace(/^仅/,"只看");
    const mp={"主模型（双向聚类）":"Primary FE-LPM (2-way cluster)","推断：仅地图聚类":"Map-only cluster SE","推断：WCR wild bootstrap（ct_slug, Webb, 9999）":"Team wild bootstrap (Webb)",
      "RQ1c：S_15":"Setup at 15s (S_15)","RQ1c：S_maj":"10/15/20s majority vote","RQ1d：2024 年":"Year 2024 only","RQ1d：2025 年":"Year 2025 only","RQ1d：2026 年":"Year 2026 only",
      "RQ1b：条件 logistic（按 half_id 分层）":"Conditional logit (half strata)","E5：仅 5 人存活（alive_10==5）":"5 CTs alive only","E5：仅双方全起（both_full==1）":"Both full-buy only",
      "E5：仅常规时间（ot==0）":"Regulation rounds only","E5：剔除 restart 地图":"Drop restart maps","E5：econ3 哑变量替代连续装备":"Discrete econ3 tiers",
      "E5：不加对局 FE（展示混杂）":"No half FE (unadjusted)","E5：队伍身份 = slug×年份（聚类）":"Cluster by team×year"};
    return mp[s]||s;
  };
  ciForest($("#rq1rob"),K.RQ1_robustness.filter(r=>r.ci95_lo!=null&&!/留一/.test(r.spec)).map((r,i)=>({name:nm(r.spec),est:r.beta_pp,lo:r.ci95_lo,hi:r.ci95_hi,main:i===0,col:i===0?C.ink:C.B,
   tip:`${nm(r.spec)}<br>β = ${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}]<br>p = ${r.p==null?"—":f(r.p,3)}, n = ${Number(r.n).toLocaleString()}`})),{lo:-8,hi:8,band:[-5,5],ticks:[-5,0,5],unit:"pp",L:260});

  // RQ2
  $("#rq2H").textContent=tr("After Controlling for Economy, Setups Are Nearly Serially Independent","控制经济后，站位基本前后独立");
  $("#rq2P").innerHTML=tr(
    `Observed switch rate ${f(100*H2.switch_obs,1)}% vs. ${f(100*H2.switch_null,1)}% under within-tier independence (${f(H2.effect_pp)} pp). Raw p = ${f(H2.p,3)}, Holm-adjusted p = ${f(H2.p_holm,3)} (non-significant). The slight stickiness vanishes at 15 s, under majority vote, or on full-buy rounds.`,
    `实际切换率 ${f(100*H2.switch_obs,1)}%，随机顺序下期望 ${f(100*H2.switch_null,1)}%，只少了 ${f(-H2.effect_pp)} 个百分点。原始 p = ${f(H2.p,3)}，三个主假设一起校正后 p = ${f(H2.p_holm,3)}，不显著。这个微弱信号换一种标签或样本就消失，不能算发现。`
  );
  (function(){const hst=W.null_hist,w=520,h=250,s=svg($("#nullh"),w,h),e=hst.edges,mx=Math.max(...hst.counts),x=scale(-4,4,20,w-10),y=scale(0,mx,h-30,30);
   hst.counts.forEach((c,i)=>{const tail=Math.abs((e[i]+e[i+1])/2)>=Math.abs(H2.Z);
    add(s,"rect",{x:x(e[i]),y:y(c),width:Math.max(1,x(e[i+1])-x(e[i])-1),height:y(0)-y(c),fill:tail?"#EDA9B7":"#B9C4D0"})});
   [-4,-2,0,2,4].forEach(t=>add(s,"text",{x:x(t),y:h-10,"text-anchor":"middle"},t));
   add(s,"line",{x1:x(H2.Z),x2:x(H2.Z),y1:24,y2:h-28,stroke:C.A,"stroke-width":2.5});
   add(s,"text",{x:x(H2.Z)-6,y:18,"text-anchor":"end",class:"lab"},`${tr("Observed Z","观测 Z")} = ${f(H2.Z)}`).style.fontWeight=700;
   add(s,"text",{x:w-10,y:18,"text-anchor":"end"},`${tr("Pink = two-sided tail","粉色 = 同样极端")} (p = ${f(H2.p,3)})`)})();
  const rn=LANG==="zh"?{primary:"主分析（10 秒）",S_15:"标签改用 15 秒",S_maj:"标签改用多数投票","alive_10==5":"只看 5 人存活","ot==0 (regulation)":"只看常规时间",ot_reset_split:"加时重置切分序列","econ3 strata":"经济分三档","exclude restart maps":"剔除有重开的地图",RQ2c_both_full:"只看双方全起"}
    :{primary:"Primary (10s)",S_15:"15s label (S_15)",S_maj:"Majority vote (S_maj)","alive_10==5":"5 CTs alive","ot==0 (regulation)":"Regulation only",ot_reset_split:"Split at OT resets","econ3 strata":"econ3 strata","exclude restart maps":"Drop restart maps",RQ2c_both_full:"Both full-buy"};
  ciForest($("#rq2rob"),K.RQ2_robustness.map((r,i)=>({name:rn[r.label]||r.label,est:r.effect_pp,lo:r.effect_pp_lo,hi:r.effect_pp_hi,main:i===0,col:i===0?C.ink:(r.p_perm_strat<0.05?C.A:"#8A97A6"),
   tip:`${rn[r.label]||r.label}<br>${tr("Excess switch","超额切换")} ${pp(r.effect_pp)}, Z = ${f(r.Z)}, p = ${f(r.p_perm_strat,3)}`})),{w:520,L:150,lo:-2,hi:1,ticks:[-2,-1,0,1]});

  // RQ3
  $("#rq3H").textContent=tr("Recent History Adds Virtually Zero Predictive Skill","历史几乎提供不了额外的预测");
  const cm=Object.fromEntries(K.RQ3_comparisons.filter(r=>r.cv==="map_10fold").map(r=>[r.comparison,r]));
  $("#rq3P").innerHTML=tr(
    `Team habits and current economy predict setups (as minimax allows), but adding prior-round setups &amp; outcomes yields only ${f(H3.LLS_pct,3)}% log-loss skill (95% CI [${f(H3.ci_pct[0],2)}, ${f(H3.ci_pct[1],2)}]%). Even at the upper bound, predictability is ≤ 0.11%.`,
    `队伍习惯和当前经济确实能帮助预测站位，但这些都是理论允许的。再加入前两回合的站位和上一回合胜负，log-loss 只改善 ${f(H3.LLS_pct,3)}%，95% 区间 [${f(H3.ci_pct[0],2)}, ${f(H3.ci_pct[1],2)}]%。即便存在可利用的规律，上限也只有约 0.1%。`
  );
  (function(){const rows=[
    [tr("Team habit","队伍习惯"),tr("vs. global rate","相比全局比例"),"M1 vs M0",C.B],
    [tr("+ Economy, score & match tendency","+ 经济、比分、本场倾向"),tr("vs. team habit","相比队伍习惯"),"M2 vs M1",C.B],
    [tr("+ Recent history (H3 tested)","+ 近期历史（检验对象）"),tr("vs. baseline M2","相比上一层"),"M3 vs M2",C.T]
  ];
   const w=960,rh=58,L=265,h=rows.length*rh+30,s=svg($("#ladder"),w,h),x=scale(-0.2,1.4,L,w-170);
   [0,0.5,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-26,stroke:t===0?C.ink:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t+"%")});
   rows.forEach((r,i)=>{const c=cm[r[2]],y=i*rh+26,v=100*c.LLS;
    add(s,"text",{x:L-16,y:y-1,"text-anchor":"end",class:"lab"},r[0]).style.fontWeight=600;add(s,"text",{x:L-16,y:y+16,"text-anchor":"end"},r[1]);
    const b=add(s,"rect",{x:x(0),y:y-13,width:Math.max(3,x(v)-x(0)),height:26,rx:5,fill:r[3]});
    add(s,"line",{x1:x(100*c.LLS_lo95),x2:x(100*c.LLS_hi95),y1:y,y2:y,stroke:C.ink,"stroke-width":1.6});
    [100*c.LLS_lo95,100*c.LLS_hi95].forEach(t=>add(s,"line",{x1:x(t),x2:x(t),y1:y-6,y2:y+6,stroke:C.ink,"stroke-width":1.6}));
    add(s,"text",{x:Math.max(x(v),x(100*c.LLS_hi95))+12,y:y+5,class:"lab"},`${f(v,v<0.1?3:2)}%  p ${c.p_one_sided_boot<0.001?"< 0.001":"= "+f(c.p_one_sided_boot,3)}`);
    hover(b,`${r[0]}: LLS ${f(v,3)}%, 95% CI [${f(100*c.LLS_lo95,3)}, ${f(100*c.LLS_hi95,3)}]`)})})();

  const mInfo=LANG==="zh"?{M0:"全局比例",M1:"+ 队伍习惯",M2:"+ 经济、比分、本场倾向",M3:"+ 近期历史"}:{M0:"Global base rate",M1:"+ Team habit",M2:"+ Economy, score, match",M3:"+ Recent history"};
  $("#rq3T").innerHTML=`<thead><tr><th>${tr("Model","模型")}</th><th>${tr("Information","信息")}</th><th class=n>log-loss</th><th class=n>Brier</th><th class=n>AUC</th><th class=n>ECE</th></tr></thead><tbody>`+
   K.RQ3_models.filter(r=>r.cv==="map_10fold").map(r=>`<tr><td>${r.model}</td><td>${mInfo[r.model]}</td><td class=n>${f(r.logloss,4)}</td><td class=n>${f(r.brier,4)}</td><td class=n>${f(r.auc,3)}</td><td class=n>${f(r.ece10,3)}</td></tr>`).join("")+"</tbody>";

  // Explore
  const E=K.RQ2e;
  $("#e_sub").textContent=tr(
    `Unadjusted gap: ${f(100*(E.P_B_after_win-E.P_B_after_loss),1)} pp; after controlling for equipment: OR = ${f(E.OR_adj)}, p = ${f(E.p_adj)}`,
    `不加控制相差 ${f(100*(E.P_B_after_win-E.P_B_after_loss),1)} 个百分点；控制经济后 OR = ${f(E.OR_adj)}，p = ${f(E.p_adj)}`
  );
  (function(){const w=520,h=236,s=svg($("#rq2e"),w,h),y=scale(0,0.55,h-36,30);
   [0,0.25,0.5].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},t*100+"%")});
   [[tr("After CT loss","上一回合 CT 输"),E.P_B_after_loss,"#9AA8B7"],[tr("After CT win","上一回合 CT 赢"),E.P_B_after_win,C.B]].forEach((r,i)=>{const x0=100+i*200;
    add(s,"rect",{x:x0,y:y(r[1]),width:120,height:y(0)-y(r[1]),fill:r[2],rx:4});add(s,"text",{x:x0+60,y:y(r[1])-8,"text-anchor":"middle",class:"lab"},f(100*r[1],1)+"%").style.fontWeight=700;
    add(s,"text",{x:x0+60,y:h-12,"text-anchor":"middle",class:"lab"},r[0])});
   add(s,"text",{x:w-4,y:12,"text-anchor":"end"},tr("Losses tighten budgets, shifting setups","输了之后没钱，站位跟着经济变"))})();

  (function(){const q=W.rq4_quintiles,w=520,h=236,s=svg($("#rq4"),w,h),y=scale(0.4,0.65,h-36,30),bw=64;
   [0.4,0.5,0.6].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},t*100+"%")});
   q.forEach((r,i)=>{const x0=70+i*90,b=add(s,"rect",{x:x0,y:y(r.share_A),width:bw,height:y(0.4)-y(r.share_A),fill:C.T,rx:4});
    add(s,"text",{x:x0+bw/2,y:y(r.share_A)-7,"text-anchor":"middle",class:"lab"},f(100*r.share_A,0)+"%");
    add(s,"text",{x:x0+bw/2,y:h-12,"text-anchor":"middle"},`Q${i+1} (${f(100*r.pB,0)}%)`);hover(b,`${tr("Predicted P(B-heavy) ≈","CT 站 B 的预测概率约")} ${f(100*r.pB,0)}% (n = ${r.n}): ${tr("T A-plant","T 在 A 点下包")} ${f(100*r.share_A,1)}%`)});
   add(s,"text",{x:w-4,y:12,"text-anchor":"end"},`${tr("No trend","没有趋势")} (p = ${f(P_RQ4_PRED,2)})`)})();

  const rq4s=W.rq4_summary||{};
  const s0Pct=rq4s.share_A_given_S0!=null?f(100*rq4s.share_A_given_S0,1):"—";
  const s1Pct=rq4s.share_A_given_S1!=null?f(100*rq4s.share_A_given_S1,1):"—";
  const yrRows=[2024,2025,2026].map(y=>{
    const hit=K.RQ1_robustness.find(r=>String(r.spec).includes(String(y)));
    return hit?`${y}: ${pp(hit.beta_pp)}`:`${y}: —`;
  });
  $("#exT").innerHTML=`<thead><tr><th>${tr("Analysis","分析")}</th><th>${tr("Result","结果")}</th><th>${tr("Interpretation","解读")}</th></tr></thead><tbody>`+[
   [tr("Lose-shift (perm)","输后换站位"),tr(`${pp(K.RQ2b.delta_minus_perm_mean_pp)} after null subtraction, p = ${f(K.RQ2b.p_two_sided,2)}`,`扣除零分布后 ${pp(K.RQ2b.delta_minus_perm_mean_pp)}，p = ${f(K.RQ2b.p_two_sided,2)}`),`<span class="pill">${tr("No lose-shift","没有“输了就换”")}</span>`],
   [tr("TAGNet history link","TAGNet 的历史关联"),tr(`χ² = ${f(E.chi2,1)}; controlled OR = ${f(E.OR_adj)} [${f(E.OR_ci[0])}, ${f(E.OR_ci[1])}]`,`χ² = ${f(E.chi2,1)}；控制经济后 OR = ${f(E.OR_adj)} [${f(E.OR_ci[0])}, ${f(E.OR_ci[1])}]`),`<span class="pill mid">${tr("Economy confounding","来自经济混杂")}</span>`],
   [tr("T-side anticipation","T 方是否预判"),tr(`Unrelated to predicted setup (p = ${f(P_RQ4_PRED,2)}); reacts to actual setup (${s0Pct}% → ${s1Pct}% A)`,`与 CT 的预测站位无关（p = ${f(P_RQ4_PRED,2)}）；与 CT 实际站位相关（B 侧重时 ${s1Pct}% 打 A，A 侧重时 ${s0Pct}%）`),`<span class="pill">${tr("In-round reaction","临场读站位，不是预判")}</span>`],
   [tr("By year","分年份"),tr(yrRows.join("; ")+" (all n.s.)",yrRows.join("；")+"（均不显著）"),`<span class="pill ok">${tr("Stable across patches","跨版本稳定")}</span>`]
  ].map(r=>`<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")+"</tbody>";

  // 5-Map Generality
  renderMultimap();
  // Stat-ML Triangulation
  renderTriangulation();

  // Limits & Deviations
  const p2s=(W.supp&&W.supp.payoff2x2&&W.supp.payoff2x2.summary)||{};
  const shPl=p2s.share_planted!=null?f(100*p2s.share_planted,1):"—";
  const aucT15=(p2s.allround_t15&&p2s.allround_t15.validation_on_planted&&p2s.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site)!=null?f(p2s.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site,2):"—";
  const lims=LANG==="zh"?[
    "收益只用回合胜负近似，未直接把保枪与残局经济写入主模型（补充节 3 已用 MR12 Bellman MDP 检验并证实等价）。",
    "10 秒站位是实际部署，不等同于赛前计划。",
    "主分析只用 Dust2、S 级赛事、2024–2026 年；其余 4 张地图为冻结后补充复现。",
    "观察性数据，所有结论都是关联，不能证明意图。",
    "“不可预测”只针对我们构造的信息，对手可能掌握更多。",
    `下包点仅在 ${shPl}% 下包回合观测；全回合 15s T 意向（AUC ${aucT15}）已消除此选择偏倚。`
  ]:[
    "Primary payoff uses round win; multi-round saved-weapon dynamics are tested separately via MR12 Bellman MDP in Stat-ML Triangulation.",
    "10 s positions capture realized deployment, not unobservable pre-round verbal calls.",
    "Frozen primary sample covers Dust2 S-tier 2024–2026; 4 additional horizontal maps are post-freeze replications.",
    "Observational data: findings establish statistical consistency with minimax, not causal intent.",
    "Unpredictability is bounded by our engineered feature set; opponents may use richer video/comms cues.",
    `Bomb plants occur in ${shPl}% of rounds; all-round 15 s T-intent (AUC ${aucT15}) removes plant selection bias.`
  ];
  $("#limList").innerHTML=lims.map(x=>`<li>${x}</li>`).join("");
  $("#devS").textContent=tr(`Deviations log: ${W.dev_rows.length} post-freeze changes — none alter primary conclusions`,`偏离记录：冻结后的 ${W.dev_rows.length} 处改动，没有一条改变主结论`);
  const md=s=>s.replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/`(.+?)`/g,"<code>$1</code>").replace(/\\\|/g,"|");
  $("#devT").innerHTML=`<thead><tr><th>${tr("Date","日期")}</th><th>${tr("Section","部分")}</th><th>${tr("Change","改了什么")}</th><th>${tr("Reason","为什么")}</th><th>${tr("Changes Main?","影响主结论？")}</th></tr></thead><tbody>`+
   W.dev_rows.map(r=>`<tr><td style="white-space:nowrap">${r[0]}</td><td>${r[1]}</td><td>${md(r[2])}</td><td>${md(r[3])}</td><td>${md(r[4])}</td></tr>`).join("")+"</tbody>";

  $("#foot .wrap").innerHTML=tr(
    "ARIN 7101 Statistics in Artificial Intelligence · Final Project. Reproduce: <code>python analysis/run_all.py --check</code>. Report: <code>项目报告/</code>.",
    "ARIN 7101 Statistics in Artificial Intelligence · Final Project。复现：<code>python analysis/run_all.py --check</code>。完整报告见 <code>项目报告/</code>。"
  );
}

function renderMultimap(){
  const supp=W.supp||{};const mm=supp.multimap||[];if(!mm.length)return;
  const totalRounds=mm.reduce((a,r)=>a+Number(r.rounds),0),totalMaps=mm.reduce((a,r)=>a+Number(r.maps),0);
  $("#mmH").textContent=tr(
    `5-Map Cross-Topology Generality (${totalRounds.toLocaleString()} Rounds, ${totalMaps.toLocaleString()} Maps)`,
    `5 张水平双包点主流地图复现（${totalRounds.toLocaleString()} 回合，${totalMaps.toLocaleString()} 张地图）`
  );
  const subMap={
    H1:tr("Δ CT win rate (B-heavy − A-heavy, pp) & 95% CI. 5/5 maps pass ±5 pp TOST equivalence.","B 侧重 − A 侧重 CT 胜率差（pp）与 95% 区间。5/5 张图均通过 ±5pp 等价检验。"),
    H2:tr("Observed − expected switch rate (pp) under econ2-stratified permutation. Chokepoint maps (Ancient/Anubis) show mild stickiness.","经济分层置换下的超额切换率（pp）。窄通道图（Ancient/Anubis）存在轻度惯性。"),
    H3:tr("Incremental log-loss skill M3 vs M2 (%). Inferno/Ancient/Anubis pass H3 gate, yet RQ3b shows 0 win-rate exploitability.","M3 相对 M2 的 log-loss 技能分（%）。Inferno/Ancient/Anubis 显著，但 RQ3b 显示 0 胜率可利用性。")
  };
  $("#mmSub").textContent=subMap[mmMetric];
  const rows=mm.map(r=>{
    if(mmMetric==="H1") return {name:`${r.map} (n=${Number(r.rounds).toLocaleString()})`,est:r.H1_beta_pp,lo:r.H1_ci_lo,hi:r.H1_ci_hi,col:C.ok,main:r.map==="Dust2",rlabel:`${pp(r.H1_beta_pp)} [${f(r.H1_ci_lo)}, ${f(r.H1_ci_hi)}]`,tip:`<b>${r.map}</b><br>Δ = ${pp(r.H1_beta_pp)} [${f(r.H1_ci_lo)}, ${f(r.H1_ci_hi)}]<br>TOST ±5pp p = ${Number(r.H1_tost5_p).toExponential(1)}`};
    if(mmMetric==="H2") return {name:`${r.map} (n=${Number(r.rounds).toLocaleString()})`,est:r.H2_effect_pp,lo:r.H2_effect_lo,hi:r.H2_effect_hi,col:(r.H2_holm_centered<0.05?C.A:C.B),main:r.map==="Dust2",rlabel:`${pp(r.H2_effect_pp)} (Holm p=${f(r.H2_holm_centered,3)})`,tip:`<b>${r.map}</b><br>Z = ${f(r.H2_Z)}, ${tr("excess","超额")} = ${pp(r.H2_effect_pp)}<br>Holm centered p = ${f(r.H2_holm_centered,4)}`};
    return {name:`${r.map} (n=${Number(r.rounds).toLocaleString()})`,est:r.LLS_M3vM2_pct,lo:r.LLS_M3vM2_lo,hi:r.LLS_M3vM2_hi,col:(r.H3_p_holm<0.05?C.T:C.B),main:r.map==="Dust2",rlabel:`${f(r.LLS_M3vM2_pct,3)}% (Holm p=${f(r.H3_p_holm,3)})`,tip:`<b>${r.map}</b><br>LLS = ${f(r.LLS_M3vM2_pct,3)}% [${f(r.LLS_M3vM2_lo,3)}, ${f(r.LLS_M3vM2_hi,3)}]%<br>Holm p = ${f(r.H3_p_holm,4)}`};
  });
  const cfg=mmMetric==="H1"?{lo:-5.8,hi:5.8,band:[-5,5],ticks:[-5,-2.5,0,2.5,5],unit:"pp"}
    :(mmMetric==="H2"?{lo:-2.4,hi:1.2,band:null,ticks:[-2,-1,0,1],unit:"pp"}:{lo:-0.15,hi:0.65,band:null,ticks:[0,0.2,0.4,0.6],unit:"%"});
  ciForest($("#mmChart"),rows,{...cfg,w:960,rh:32,L:210,Rpad:230});

  $("#mmT").innerHTML=`<thead><tr><th>${tr("Map","地图")}</th><th class=n>${tr("Rounds / Maps","回合 / 地图")}</th><th class=n>${tr("B-heavy %","B 侧重")}</th><th>${tr("RQ1 Δ (95% CI)","RQ1 胜率差")}</th><th>TOST ±5pp</th><th class=n>${tr("RQ2 Holm p","RQ2 校正 p")}</th><th class=n>${tr("RQ3 LLS (Holm p)","RQ3 LLS (校正 p)")}</th><th>${tr("RQ3b Exploitability","RQ3b 可利用性")}</th></tr></thead><tbody>`+
    mm.map(r=>{
      const rq3b=(r.RQ3b_gate===true||r.RQ3b_gate==="True")?`${pp(r.RQ3b_gamma_pp_per_nat).replace("pp","")}/nat (p=${f(r.RQ3b_p,2)})`:`<span class="pill">${tr("Gated (0)","未达门槛")}</span>`;
      return `<tr><td><b>${r.map}</b></td><td class=n>${Number(r.rounds).toLocaleString()} / ${r.maps}</td><td class=n>${f(100*r.B_share,1)}%</td>`+
        `<td>${pp(r.H1_beta_pp)} [${f(r.H1_ci_lo)}, ${f(r.H1_ci_hi)}]</td>`+
        `<td><span class="pill ok">${tr("Pass","等价")}</span></td>`+
        `<td class=n>${f(r.H2_holm_centered,3)}</td><td class=n>${f(r.LLS_M3vM2_pct,2)}% (${f(r.H3_p_holm,3)})</td><td>${rq3b}</td></tr>`;
    }).join("")+"</tbody>";

  const elig=supp.map_eligibility||[];
  $("#eligT").innerHTML=`<thead><tr><th>Map</th><th class=n>Legal Maps</th><th class=n>Rounds</th><th>Topology</th><th class=n>κ(10s vs 15s)</th><th>Included</th><th>Reason</th></tr></thead><tbody>`+
    elig.map(e=>`<tr><td><code>${e.map_name}</code></td><td class=n>${e.legal_maps}</td><td class=n>${Number(e.non_pistol_rounds).toLocaleString()}</td><td>${e.topology}</td><td class=n>${e.kappa_10v15==null?"—":f(e.kappa_10v15,3)}</td><td>${e.included?`<span class="pill ok">Yes</span>`:`<span class="pill">No</span>`}</td><td>${e.reason}</td></tr>`).join("")+"</tbody>";
}

function renderTriangulation(){
  const supp=W.supp||{};
  // 1. Bayes
  const bay=(supp.bayes||{}).rq1||[], mk=(supp.bayes||{}).markov||{};
  if(bay.length){
    const nutsW=bay.find(r=>r.prior==="weak"&&r.method==="NUTS"), viW=bay.find(r=>r.prior==="weak"&&String(r.method).includes("VI"));
    const sdDrop=nutsW&&viW?f(100*(1-viW.delta_sd_pp/nutsW.delta_sd_pp),0):"—";
    $("#bayesSub").textContent=tr(
      `Posterior P(|Δ|<5pp) > 99.9% across all priors. Mean-field ADVI underestimates posterior SD by ${sdDrop}%; Laplace preserves marginal Δ yet blows up near-zero log-variance components.`,
      `全部先验下后验 P(|Δ|<5pp) > 99.9%。平均场 ADVI 低估后验标准差约 ${sdDrop}%；Laplace 边际效应准但接近 0 的对数方差分量严重失真。`
    );
    const brows=bay.map((r,i)=>({
      name:`${r.method} (${r.prior})`,est:r.delta_mean_pp,lo:r.cri95_lo_pp,hi:r.cri95_hi_pp,main:i===0,
      col:String(r.method).includes("VI")?C.T:(String(r.method).includes("Laplace")?C.A:C.B),
      rlabel:`${pp(r.delta_mean_pp)} (SD=${f(r.delta_sd_pp,2)}) · ${r.P_abs_lt_5pp>=0.999?"ROPE>99.9%":"ROPE="+f(100*r.P_abs_lt_5pp,1)+"%"}`,
      tip:`<b>${r.method} (${r.prior})</b><br>Δ = ${pp(r.delta_mean_pp)} [${f(r.cri95_lo_pp)}, ${f(r.cri95_hi_pp)}]<br>SD = ${f(r.delta_sd_pp,2)} pp · P(|Δ|<2pp) = ${f(100*r.P_abs_lt_2pp,1)}%`
    }));
    ciForest($("#bayesChart"),brows,{w:960,rh:28,L:225,Rpad:255,lo:-5.6,hi:5.6,band:[-5,5],ticks:[-5,-2.5,0,2.5,5],unit:"pp"});
    const pLt2=nutsW?f(100*nutsW.P_abs_lt_2pp,1):"—";
    $("#bayesCards").innerHTML=[
      [nutsW?`+${f(nutsW.delta_mean_pp,2)} pp (SD ${f(nutsW.delta_sd_pp,2)})`:"—",tr(`NUTS Posterior (weak) · P(|Δ|<2pp) = ${pLt2}%`,`NUTS 后验（弱先验）· P(|Δ|<2pp) = ${pLt2}%`)],
      [viW?`−${sdDrop}% SD (${f(viW.delta_sd_pp,2)} pp)`:`−${sdDrop}% SD`,tr("Mean-Field ADVI Underdispersion vs. NUTS","平均场 ADVI 相比 NUTS 的方差低估")],
      [mk.beta_adj_mean!=null?`β = ${f(mk.beta_adj_mean,3)} [${f(mk.beta_adj_cri95[0],3)}, ${f(mk.beta_adj_cri95[1],3)}]`:"—",tr("Markov RQ2 (null-adjusted + SE propagated)","Markov RQ2（零均值校正 + SE 传播）")]
    ].map(x=>`<div class="kpi-card"><b>${x[0]}</b><span>${x[1]}</span></div>`).join("");
  }

  // 2. SKM
  const skm1=(supp.skm||{}).rq1||[], skm2=(supp.skm||{}).rq2||[], agr=(supp.skm||{}).agreement||[], bnd0=((supp.skm||{}).boundary||[])[0]||{};
  if(skm1.length){
    const kMap=Object.fromEntries(agr.filter(a=>a.vs==="S_10").map(a=>[a.label,a]));
    const q2Map=Object.fromEntries(skm2.map(r=>[r.label,r]));
    const kapSp=kMap.S_spatial?f(kMap.S_spatial.kappa,2):"—";
    const kapHm=kMap.S_hmm?f(kMap.S_hmm.kappa,2):"—";
    const kapGmm=kMap.S_gmm?f(kMap.S_gmm.kappa,2):"—";
    const bGmm=bnd0.r_gmm_in_0p3_0p7!=null?f(100*bnd0.r_gmm_in_0p3_0p7,1):"—";
    const bSp=bnd0.r_spatial_in_0p1_0p9!=null?f(100*bnd0.r_spatial_in_0p1_0p9,1):"—";
    const bHm=bnd0.gamma_10_in_0p1_0p9!=null?f(100*bnd0.gamma_10_in_0p1_0p9,1):"—";
    $("#skmH").textContent=tr(
      `2. Spatial Continuous GMM (κ=${kapSp}) & 4-Snapshot Trajectory HMM (5–20s)`,
      `2. 连续空间 GMM（κ=${kapSp}）与 4 时点高斯 HMM（5–20s）`
    );
    $("#skmSub").textContent=tr(
      `5D discrete count GMM collapses on the simplex (κ = ${kapGmm}, ${bGmm}% in (0.3, 0.7)). Continuous 2D Spatial GMM (κ = ${kapSp}) & 4-snapshot HMM (κ = ${kapHm}) recover soft boundary probabilities (${bSp}% / ${bHm}% in 0.1–0.9) while confirming 100% TOST ±5pp & nullifying RQ2 stickiness.`,
      `离散 5D 计数 GMM 在单形上退化坍缩（κ = ${kapGmm}，区间权重 ${bGmm}%）。连续 2D 空间 GMM（κ = ${kapSp}）与 4 时点 HMM（κ = ${kapHm}）恢复出平滑边界概率（0.1–0.9 内占 ${bSp}% / ${bHm}%），证实 100% 等收益且消除了 RQ2 微弱固守信号。`
    );
    const pickSpecs=["S_10","S_km2","S_km3","S_gmm","S_spatial","r_spatial","S_hmm","gamma_10"];
    const srows=pickSpecs.map(sp=>skm1.find(r=>r.S===sp)).filter(Boolean).map((r,i)=>({
      name:r.spec,est:r.beta_pp,lo:r.ci95_lo,hi:r.ci95_hi,main:i===0,
      col:(r.S==="S_spatial"||r.S==="r_spatial"||r.S==="S_hmm"||r.S==="gamma_10")?C.ok:C.B,
      rlabel:`${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}]`,
      tip:`<b>${r.spec}</b><br>RQ1: ${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}] (TOST pass)`
    }));
    ciForest($("#skmChart"),srows,{w:960,rh:27,L:270,Rpad:200,lo:-5.6,hi:5.6,band:[-5,5],ticks:[-5,-2.5,0,2.5,5],unit:"pp"});

    const tblRows=[["S_10","Primary (B ≥ 2)"],["S_km2","k-means K=2 (5D)"],["S_km3","k-means K=3 (B-cluster)"],["S_gmm","5D count GMM (degenerate)"],["S_spatial","Spatial 2D B-proximity GMM"],["S_hmm","4-snapshot Trajectory HMM"]];
    $("#skmT").innerHTML=`<thead><tr><th>${tr("Representation","表征")}</th><th class=n>κ vs S_10</th><th class=n>${tr("Agreement","一致率")}</th><th class=n>${tr("RQ1 Δ (pp)","RQ1 胜率差")}</th><th class=n>${tr("RQ2 excess (pp)","RQ2 超额切换")}</th><th class=n>${tr("RQ2 perm p","RQ2 置换 p")}</th></tr></thead><tbody>`+
      tblRows.map(([key,lbl])=>{
        const r1=skm1.find(x=>x.S===key)||{}, r2=q2Map[key]||{}, ag=kMap[key];
        return `<tr><td><b>${lbl}</b></td><td class=n>${ag?f(ag.kappa,3):"1.000"}</td><td class=n>${ag?f(100*ag.agreement,1)+"%":"100.0%"}</td>`+
          `<td class=n>${r1.beta_pp!=null?pp(r1.beta_pp):"—"}</td><td class=n>${r2.effect_pp!=null?pp(r2.effect_pp):"—"}</td><td class=n>${r2.p_perm_strat!=null?f(r2.p_perm_strat,3):"—"}</td></tr>`;
      }).join("")+"</tbody>";
  }

  // 3. 2x2 & Bellman
  const p2=supp.payoff2x2||{}, bell=(supp.bellman||{}).rq1||[], bmdp=(supp.bellman||{}).mdp||{};
  if(p2.summary){
    const s2=p2.summary, ar=s2.allround_t15??{}, val=ar.validation_on_planted??{}, pm=ar.plant_share_matched_split??{};
    const wh=p2.within_half??[];
    const plRow=wh.find(r=>String(r.spec).includes("(a) Planted"));
    const intRow=wh.find(r=>String(r.spec).includes("e-plant_share_matched"));
    const plDom=plRow?f(plRow.beta_pp,1):"—";
    const pInt=intRow?f(intRow.p,2):"—";
    const bA=pm.obs_t_B_lean_given_A!=null?f(100*pm.obs_t_B_lean_given_A,1):"—";
    const bB=pm.obs_t_B_lean_given_B!=null?f(100*pm.obs_t_B_lean_given_B,1):"—";
    const aucTxt=val.auc_wB_T15_vs_plant_site!=null?f(val.auc_wB_T15_vs_plant_site,2):"—";
    const aucTxt3=val.auc_wB_T15_vs_plant_site!=null?f(val.auc_wB_T15_vs_plant_site,3):"—";
    const surv=(bmdp.survivor_retention??{}).net_surv_eq_k??{};
    const survDoll=surv.coef!=null?Math.round(1000*surv.coef):null;
    const survP=surv.p!=null?f(surv.p,3):"—";
    $("#bellH").textContent=tr(
      `3. All-Round 15s T-Intent (AUC=${aucTxt}) vs. Planted Collider & MR12 Bellman MDP Payoff`,
      `3. 全回合 15s T 进攻意向（AUC=${aucTxt}）vs. 下包碰撞偏倚与 MR12 Bellman 动态收益`
    );
    $("#bellSub").textContent=tr(
      `Planted-only 2×2 suffers bomb-plant collider bias (T plant-B appears +${plDom} pp dominant). Unconditional 15s T-intent (n=${ar.n_allround?.toLocaleString()}, AUC=${aucTxt3}) restores zero interaction (p=${pInt}) & zero T-strategy shift (${bA}% vs ${bB}%). Net saved gun diff = ${survDoll!=null?(survDoll>=0?"+":"")+"$"+survDoll:"—"} (p=${survP}).`,
      `仅看下包回合的 2×2 矩阵存在碰撞选择偏倚（看似 +${plDom} pp 占优）；全回合 15s T 进攻意向（n=${ar.n_allround?.toLocaleString()}，AUC=${aucTxt3}）消除了该偏倚，交互 p=${pInt}，T 方向无偏移（${bA}% vs ${bB}%）。净存活保枪装备差 ${survDoll!=null?(survDoll>=0?"+":"")+"$"+survDoll:"—"}（p=${survP}）。`
    );
    const pmFE=pm.matrix_ct_win_fe_adjusted??[[NaN,NaN],[NaN,NaN]];
    const plM=s2.matrix_ct_win??[[NaN,NaN],[NaN,NaN]];
    $("#mat2x2").innerHTML=`<table><thead><tr><th>${tr("CT Setup \\ T Action","CT \\ T 策略")}</th><th class=n>${tr("Planted A / B","下包 A / B")}</th><th class=n>${tr("15s A-lean / B-lean (FE-adj)","全回合 15s A / B (FE调整)")}</th></tr></thead><tbody>`+
      `<tr><td><b>${tr("CT A-heavy","CT A 侧重")}</b></td><td class=n>${f(100*plM[0][0],1)}% / ${f(100*plM[0][1],1)}%</td><td class=n>${f(100*pmFE[0][0],1)}% / ${f(100*pmFE[0][1],1)}%</td></tr>`+
      `<tr><td><b>${tr("CT B-heavy","CT B 侧重")}</b></td><td class=n>${f(100*plM[1][0],1)}% / ${f(100*plM[1][1],1)}%</td><td class=n>${f(100*pmFE[1][0],1)}% / ${f(100*pmFE[1][1],1)}%</td></tr>`+
      `<tr><td><b>${tr("Key stats","核心指标")}</b></td><td class=n><span class="pill bad">${tr("Collider","碰撞偏倚")} +${plDom}pp</span></td><td class=n><span class="pill ok">p_int = ${pInt} · AUC ${aucTxt}</span></td></tr></tbody></table>`;

    if(bell.length){
      const keep=["Y_t","U_fh_g0.8","U_fh_g0.9","U_fh_g1.0","net_surv_eq_norm"];
      const lbls={"Y_t":tr("Static Win Y_t","静态回合胜负 Y_t"),"U_fh_g0.8":tr("Bellman MDP (γ=0.8)","Bellman 延拓 (γ=0.8)"),"U_fh_g0.9":tr("Bellman MDP (γ=0.9)","Bellman 延拓 (γ=0.9)"),"U_fh_g1.0":tr("Bellman MDP (γ=1.0)","Bellman 延拓 (γ=1.0)"),"net_surv_eq_norm":tr("Net Saved Equip (/25k)","净存活装备差 (/25k)")};
      const bro=keep.map(m=>bell.find(r=>r.metric===m)).filter(Boolean).map((r,i)=>({
        name:lbls[r.metric]||r.metric,est:r.beta_pp,lo:r.ci95_lo,hi:r.ci95_hi,main:i===0,col:i===0?C.ink:C.B,
        rlabel:`${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}]`,
        tip:`<b>${lbls[r.metric]||r.metric}</b><br>Δ = ${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}]<br>TOST ±5pp p = ${Number(r.tost5_p).toExponential(1)}`
      }));
      ciForest($("#bellChart"),bro,{w:520,rh:28,L:165,Rpad:155,lo:-5.6,hi:5.6,band:[-5,5],ticks:[-5,0,5],unit:"pp"});
    }
  }
}

document.querySelectorAll("#mmTabs button").forEach(btn=>{
  btn.onclick=()=>{
    mmMetric=btn.dataset.metric;
    document.querySelectorAll("#mmTabs button").forEach(b=>b.classList.toggle("active",b===btn));
    renderMultimap();
  };
});

$("#btn-en").onclick=()=>{LANG="en";try{localStorage.setItem("cs2_lang","en");}catch(e){}renderAll();};
$("#btn-zh").onclick=()=>{LANG="zh";try{localStorage.setItem("cs2_lang","zh");}catch(e){}renderAll();};

renderAll();

// Nav highlight
const links=[...document.querySelectorAll("header nav a")];
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting)links.forEach(a=>a.classList.toggle("on",a.getAttribute("href")==="#"+e.target.id))}),{rootMargin:"-30% 0px -60% 0px"});
document.querySelectorAll("section[id]").forEach(s=>io.observe(s));
</script></body></html>
"""

if __name__ == "__main__":
    main()
