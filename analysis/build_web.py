"""
build_web.py — 生成自包含网页 web/index.html（数据全部内联，图表为原生 SVG/Canvas，离线可用）

    python3 analysis/build_web.py
打开：双击 web/启动网页.command（macOS），或 cd web && python3 -m http.server 8765 → http://localhost:8765
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
WEB = ROOT / "web"
WEB.mkdir(exist_ok=True)


def main():
    k = json.load(open(RES / "summary/key_numbers.json", encoding="utf-8"))
    w = json.load(open(RES / "summary/web_data.json", encoding="utf-8"))
    import base64
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.open(ROOT / "assets/radar/de_dust2.png").convert("RGB").save(buf, "JPEG", quality=82)
    radar = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    html = TEMPLATE.replace("/*__DATA__*/", "const K=" + json.dumps(k, ensure_ascii=False) + ";\nconst W="
                            + json.dumps(w, ensure_ascii=False) + ";\nconst RADAR_SRC=\"" + radar + "\";")
    (WEB / "index.html").write_text(html, encoding="utf-8")
    cmd = WEB / "启动网页.command"
    cmd.write_text('#!/bin/bash\ncd "$(dirname "$0")"\nPORT=8765\n'
                   'while lsof -i :$PORT >/dev/null 2>&1; do PORT=$((PORT+1)); done\n'
                   '(sleep 1; open "http://localhost:$PORT") &\n'
                   'echo "网页地址：http://localhost:$PORT  （关闭此窗口或按 Ctrl+C 停止）"\n'
                   'python3 -m http.server $PORT\n', encoding="utf-8")
    cmd.chmod(0o755)
    print("written", WEB / "index.html", round((WEB / "index.html").stat().st_size / 1e6, 2), "MB")


TEMPLATE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CT 站 A 还是站 B？· 职业 CS2 防守与 minimax</title>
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
header.bar{position:sticky;top:0;z-index:20;background:rgba(233,237,241,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header.bar .wrap{display:flex;align-items:center;gap:24px;height:56px}
.brand{font-weight:700;font-size:15px;white-space:nowrap;display:flex;align-items:center}
.brand i{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--A);box-shadow:14px 0 0 var(--B);margin-right:24px}
header nav{display:flex;gap:2px;overflow-x:auto;margin-left:auto;scrollbar-width:none}
header nav a{color:var(--mute);text-decoration:none;font-size:14px;padding:6px 10px;border-radius:6px;white-space:nowrap}
header nav a:hover{color:var(--ink);background:#fff}
header nav a.on{color:var(--ink);background:#fff;box-shadow:inset 0 -2px 0 var(--ink)}
.hero{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:48px;align-items:center;padding:56px 0 40px}
.hero h1{font-size:64px;line-height:1.05;letter-spacing:-.02em;margin:0 0 22px;font-weight:800}
.hero h1 .a{color:var(--A)} .hero h1 .b{color:var(--B)}
.hero .lead{font-size:18px;color:var(--mute);margin:0 0 26px;max-width:34em}
.hero .ans{font-size:22px;line-height:1.5;font-weight:600;margin:0;padding-left:16px;border-left:4px solid var(--ink);max-width:28em}
.hero .facts{display:flex;gap:32px;margin-top:28px;color:var(--mute);font-size:14px}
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
.verdict .v{font-size:40px;font-weight:800;line-height:1.15;margin:4px 0 6px}
.verdict .d{font-size:14px;color:#D5DCE4;min-height:3.2em}
.verdict svg{display:block;width:100%;height:58px;margin-top:10px}
.note-s{font-size:13px;color:var(--mute);margin:0 0 8px}
section.ch{padding:72px 0 8px}
.ch-head{display:grid;grid-template-columns:120px minmax(0,1fr);gap:24px;margin-bottom:22px}
.ch-head .k{font-size:14px;color:var(--mute);padding-top:10px;border-top:2px solid var(--ink)}
.ch-head h2{font-size:34px;line-height:1.25;margin:0 0 10px;letter-spacing:-.01em}
.ch-head p{margin:0;color:var(--mute);max-width:46em;font-size:17px}
.body{margin-left:144px}
.panel{background:var(--paper);border-radius:12px;padding:22px 24px;margin:0 0 18px;box-shadow:0 1px 0 var(--line)}
.panel h3{font-size:17px;margin:0 0 4px}
.panel .sub,.sub{font-size:13px;color:var(--mute);margin:0 0 12px}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.cols3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}
.ex4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.stat b{display:block;font-size:30px;line-height:1.15;font-weight:800}
.stat span{font-size:13px;color:var(--mute)}
svg.chart{display:block;width:100%;height:auto;overflow:visible}
svg text{font-family:var(--sans);fill:var(--mute);font-size:12px}
svg .lab{fill:var(--ink)}
.tip{position:fixed;pointer-events:none;background:var(--ink);color:#fff;font-size:12.5px;padding:6px 9px;border-radius:6px;opacity:0;transition:opacity .12s;z-index:50;max-width:280px}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--grid);vertical-align:top}
th{font-weight:600;color:var(--mute);font-size:13px}
td.n,th.n{text-align:right}
.pill{display:inline-block;font-size:12px;padding:1px 9px;border-radius:999px;background:var(--grid);color:var(--ink);white-space:nowrap}
.pill.ok{background:#DCEFE1;color:#1F5E39}.pill.mid{background:#FBEFD2;color:#7A5408}
details{background:var(--paper);border-radius:12px;margin:0 0 18px;box-shadow:0 1px 0 var(--line)}
details summary{cursor:pointer;padding:16px 24px;font-weight:600;list-style:none}
details summary::-webkit-details-marker{display:none}
details summary::after{content:"展开";float:right;font-weight:400;font-size:13px;color:var(--mute)}
details[open] summary::after{content:"收起"}
details .in{padding:0 24px 20px;overflow-x:auto}
.callout{background:#FFF7E3;border-radius:10px;padding:14px 18px;margin:0 0 18px;font-size:15px}
.callout b{color:#7A5408}
.method{display:grid;grid-template-columns:120px minmax(0,1fr);gap:6px 20px;font-size:15px;margin:0}
.method dt{font-weight:700}
.method dd{margin:0 0 14px;color:#2B3846}
.formula{font-family:"Times New Roman",serif;font-style:italic;font-size:17px;background:#F3F6F9;padding:6px 12px;border-radius:8px;display:inline-block;margin:6px 0}
ul.lim{margin:0;padding-left:20px} ul.lim li{margin:6px 0}
footer{padding:56px 0 64px;color:var(--mute);font-size:14px}
input[type=search]{font:inherit;font-size:14px;padding:7px 12px;border:1px solid var(--line);border-radius:8px;width:240px;background:#fff}
@media (max-width:980px){
  .hero{grid-template-columns:1fr;gap:28px;padding-top:32px}.hero h1{font-size:44px}
  .verdict,.cols,.cols3{grid-template-columns:1fr}.ex4{grid-template-columns:repeat(2,1fr)}
  .verdict article{border-right:0;border-bottom:1px solid rgba(255,255,255,.14)}
  .ch-head{grid-template-columns:1fr;gap:8px}.body{margin-left:0}.wrap{padding:0 18px}
  .brand span{display:none}.rinfo{grid-template-columns:repeat(2,1fr)}.method{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
</style></head>
<body>
<header class="bar"><div class="wrap">
  <div class="brand"><i></i><span>CS2 防守方与 minimax</span></div>
  <nav aria-label="章节">
    <a href="#top">结论</a><a href="#data">数据</a><a href="#measure">测量</a><a href="#method">方法</a>
    <a href="#calib">校准</a><a href="#rq0">队伍风格</a><a href="#rq1">等收益</a><a href="#rq2">独立性</a><a href="#rq3">可预测性</a>
    <a href="#explore">更多发现</a><a href="#limits">局限</a>
  </nav>
</div></header>

<main class="wrap">
<section id="top" class="hero">
  <div>
    <h1>CT 站 <span class="a">A</span><br>还是站 <span class="b">B</span>？</h1>
    <p class="lead">每个回合开局，Dust2 的防守方都要决定 B 区放几个人。就像点球扑左还是扑右，被对手猜中就要吃亏。博弈论的回答是：两种选择胜率应当相同，而且前后不可预测。</p>
    <p class="ans" id="ans"></p>
    <div class="facts" id="facts"></div>
  </div>
  <div class="board">
    <canvas id="map" width="1040" height="820" aria-label="冻结结束后 10 秒的 CT 站位"></canvas>
    <div class="boardbar">
      <select id="team" aria-label="选择队伍"></select>
      <button id="prev" aria-label="上一回合">‹ 上一回合</button><button id="next" aria-label="下一回合">下一回合 ›</button>
      <button id="rand" class="go">随机一回合</button>
      <span class="sp"></span>
      <span class="legend"><span><i style="background:var(--A)"></i>A 侧重</span><span><i style="background:var(--B)"></i>B 侧重</span></span>
    </div>
    <div class="rinfo" id="rinfo"></div>
  </div>
</section>

<div class="verdict" id="verdict"></div>
<p class="note-s">三个主假设一起做 Holm 校正。分析计划在看结果之前冻结（SHA-256 cb602deb…）。</p>

<section id="data" class="ch">
  <div class="ch-head"><div class="k">数据</div><div><h2 id="dataH"></h2>
  <p>主数据来自 weyoung-open-lab 公开的 cs2-s-tier-demos 清洗表（与 TAGNet 论文同一团队），覆盖 2024–2026 年 S 级赛事。TAGNet 公开的 697 个回合作为对照。</p></div></div>
  <div class="body">
    <div class="panel"><div class="cols3" id="stats"></div></div>
    <div class="cols">
      <div class="panel"><h3>样本流</h3><p class="sub">每一步都按预注册规则剔除</p><svg class="chart" id="flow"></svg></div>
      <div class="panel"><h3>各年份</h3><p class="sub">B 侧重比例与 CT 胜率都很稳定</p><svg class="chart" id="years"></svg></div>
    </div>
    <div class="callout"><b>我们修好了一个数据错误。</b>两份公开数据的 <code>bomb_site</code> 字段几乎把所有下包都记成 B 点（Dust2 共 8,547 次，只有 7 次是 A）。下包事件表里的点位才是对的：A 5,081 次，B 3,859 次。本项目只用后者。</div>
  </div>
</section>

<section id="measure" class="ch">
  <div class="ch-head"><div class="k">测量</div><div><h2>站位标签可靠：两条独立管线 99% 一致</h2>
  <p>冻结结束后 10 秒，B 区存活 CT ≥ 2 人记为 <b style="color:var(--B)">B 侧重</b>，否则为 <b style="color:var(--A)">A 侧重</b>。这正是 Dust2 默认站位的核心分歧：B 区放 1 人还是 2 人。</p></div></div>
  <div class="body">
    <div class="panel"><h3>真实回合示例</h3><p class="sub">每张小图是一个回合，点位是 10 秒时存活的 CT</p><div class="ex4" id="examples"></div></div>
    <div class="panel"><h3>标签与其他时刻、其他管线的一致性</h3><p class="sub">Cohen's κ ≥ 0.6 为达标（绿色虚线）；与 TAGNet 管线的比较只有一致率</p><svg class="chart" id="kappa"></svg>
    <p class="sub" style="margin-top:12px">5 秒时队员还在从出生点移动，不适合作为站位；20 秒时部分 CT 已经开始轮转，一致性自然下降。改用 10/15/20 秒多数投票，所有结论都不变。</p></div>
  </div>
</section>

<section id="method" class="ch">
  <div class="ch-head"><div class="k">方法</div><div><h2>每个问题都对应一个专门设计的检验</h2>
  <p>CS2 和网球、点球最大的不同在于：队伍各有风格，经济会延续到下一回合。三个检验都针对这两点做了处理。</p></div></div>
  <div class="body"><div class="panel"><dl class="method">
    <dt>等收益</dt><dd>在同一场对局内比较两种站位的胜率，控制双方装备、比分和加时。
      <br><span class="formula">Y = β₁·S + 经济 + 比分 + 加时 + α<sub>对局</sub></span>
      <br>对局固定效应 α 吸收队伍实力和对手差异；标准误按地图和队伍双向聚类；用 ±5 个百分点的等价检验区分“证明相等”和“没证明不等”。</dd>
    <dt>序列独立</dt><dd>统计每条连续回合序列里站位换了几次，与“顺序随机”时的期望比较。打乱顺序时只在同一经济档位内打乱，这样经济周期带来的规律不会被误判为不随机。</dd>
    <dt>可预测性</dt><dd>按地图分组做 10 折交叉验证，逐层加入信息：全局比例 → 队伍习惯 → 当前经济与本场倾向 → 近期历史。前三层都是理论允许的，只有最后一层带来的提升才算“可被对手利用”。</dd>
    <dt>多重比较</dt><dd>三个主假设一起做 Holm 校正；其余分析标注为探索性。</dd>
  </dl></div></div>
</section>

<section id="calib" class="ch">
  <div class="ch-head"><div class="k">校准</div><div><h2>先证明方法可信，再看结果</h2>
  <p>用与真实数据结构完全相同的模拟数据，让零假设成立，看每个检验的误报率是不是约 5%。不合格的方法不用。</p></div></div>
  <div class="body">
    <div class="panel"><h3>第一类错误率</h3><p class="sub">绿色带为合格范围 0.035–0.065（对数刻度）。红点是按预期失败的“反面对照”，以及一个被我们淘汰的方法</p><svg class="chart" id="type1"></svg></div>
    <div class="callout"><b>两个教训。</b>第一版模拟器把零假设写错了，“误报率”变成 0.965，正是校准检查暴露了它。预注册的“输后换站位”检验误报率达 21.5%，我们按事先写好的规则换成了置换检验，并撤回原来的 p 值。</div>
  </div>
</section>

<section id="rq0" class="ch">
  <div class="ch-head"><div class="k">队伍风格</div><div><h2 id="rq0H"></h2><p id="rq0P"></p></div></div>
  <div class="body"><div class="panel">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><h3 style="margin:0">各队伍 B 侧重比例</h3><input type="search" id="tq" placeholder="搜索队伍，例如 vitality" aria-label="搜索队伍"></div>
    <p class="sub" style="margin-top:6px">CT 回合 ≥ 50 的队伍；线为 Wilson 95% 区间；虚线为全体平均 41.4%。点击队伍，可在顶部战术板查看它的回合</p>
    <svg class="chart" id="forest"></svg></div></div>
</section>

<section id="rq1" class="ch">
  <div class="ch-head"><div class="k">RQ1 等收益</div><div><h2 id="rq1H"></h2><p id="rq1P"></p></div></div>
  <div class="body">
    <div class="panel"><h3>主模型与 15 种替代设定</h3><p class="sub">点为估计值，线为 95% 区间，绿色为 ±5pp 等价带。每一行都包含 0，也都落在等价带内</p><svg class="chart" id="rq1rob"></svg></div>
  </div>
</section>

<section id="rq2" class="ch">
  <div class="ch-head"><div class="k">RQ2 独立性</div><div><h2 id="rq2H"></h2><p id="rq2P"></p></div></div>
  <div class="body">
    <div class="cols">
      <div class="panel"><h3>置换零分布</h3><p class="sub">把每条序列在同一经济档位内打乱 10,000 次得到的统计量分布</p><svg class="chart" id="nullh"></svg></div>
      <div class="panel"><h3>信号很脆弱</h3><p class="sub">超额切换率及 95% 区间（百分点）；红色为 p &lt; 0.05。换成 15 秒、多数投票或只看全起局，信号就消失</p><svg class="chart" id="rq2rob"></svg></div>
    </div>
  </div>
</section>

<section id="rq3" class="ch">
  <div class="ch-head"><div class="k">RQ3 可预测性</div><div><h2 id="rq3H"></h2><p id="rq3P"></p></div></div>
  <div class="body">
    <div class="panel"><h3>每加一层信息，预测提升多少</h3><p class="sub">log-loss 技能分（%）与地图 bootstrap 95% 区间</p><svg class="chart" id="ladder"></svg></div>
    <details><summary>各模型的完整指标</summary><div class="in"><table id="rq3T"></table></div></details>
  </div>
</section>

<section id="explore" class="ch">
  <div class="ch-head"><div class="k">更多发现</div><div><h2>TAGNet 报告的历史关联，来自经济</h2>
  <p>TAGNet 论文发现“上一回合胜负与防守模式相关”。用我们独立定义的站位重新检验：不加控制时关联确实存在，控制经济后就消失了。</p></div></div>
  <div class="body">
    <div class="cols">
      <div class="panel"><h3>上一回合输赢后的 B 侧重比例</h3><p class="sub" id="e_sub"></p><svg class="chart" id="rq2e"></svg></div>
      <div class="panel"><h3>T 方会不会专打 CT 预计薄弱的一侧？</h3><p class="sub">按 CT 站 B 的预测概率分五组，看 T 在 A 点下包的比例</p><svg class="chart" id="rq4"></svg></div>
    </div>
    <div class="panel"><table id="exT"></table></div>
  </div>
</section>

<section id="limits" class="ch">
  <div class="ch-head"><div class="k">局限</div><div><h2>这些结论的边界</h2></div></div>
  <div class="body">
    <div class="panel"><ul class="lim">
      <li>收益只用回合胜负近似，没有计入保枪和存活人数对下一回合经济的影响。</li>
      <li>10 秒站位是实际部署，不等同于赛前计划。</li>
      <li>只有 Dust2、S 级赛事、2024–2026 年。</li>
      <li>观察性数据，所有结论都是关联，不能证明意图。</li>
      <li>“不可预测”只针对我们构造的信息，对手可能掌握更多。</li>
      <li>T 方进攻点只在下包回合可以观察到。</li>
    </ul></div>
    <details><summary id="devS"></summary><div class="in"><table id="devT"></table></div></details>
  </div>
</section>
</main>
<footer><div class="wrap">ARIN 7101 Statistics in Artificial Intelligence · Final Project。复现：<code>python3 analysis/run_all.py --check</code>。完整报告见 <code>项目报告/</code>。</div></footer>
<div class="tip" id="tip"></div>

<script>
/*__DATA__*/
const $=s=>document.querySelector(s), f=(x,d=2)=>Number(x).toFixed(d), pp=x=>(x>0?"+":"")+f(x)+"pp";
const C={A:"#C93A55",B:"#2D68B0",T:"#D99A1C",ink:"#16202B",mute:"#5A6877",grid:"#E4E9EE",band:"#DCEFE1",ok:"#2E7D4F"};
const H1=K.H1,H2=K.H2,H3=K.H3,M=K.main, NS="http://www.w3.org/2000/svg";
function svg(el,w,h){el.setAttribute("viewBox",`0 0 ${w} ${h}`);el.innerHTML="";return el}
function add(p,tag,a={},txt){const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;p.appendChild(e);return e}
const tip=$("#tip");
function hover(e,html){e.addEventListener("mousemove",ev=>{tip.innerHTML=html;tip.style.opacity=1;tip.style.left=Math.min(ev.clientX+14,innerWidth-290)+"px";tip.style.top=(ev.clientY+14)+"px"});e.addEventListener("mouseleave",()=>tip.style.opacity=0)}
const scale=(d0,d1,r0,r1)=>v=>r0+(v-d0)/(d1-d0)*(r1-r0);

// hero
$("#ans").textContent=`在 ${M.maps} 张职业 Dust2 地图上，答案是：做到了。两种站位胜率相同，前后基本独立，历史也预测不了它们。`;
$("#facts").innerHTML=[[M.rounds.toLocaleString(),"个回合"],[M.maps,"张地图"],[M.teams,"支队伍"]].map(x=>`<div><b>${x[0]}</b>${x[1]}</div>`).join("");

// map board
// 官方 Dust2 小地图（assets/radar，Awpy 1.2.3 / Valve）；游戏坐标 → 1024 像素：px=(X+2476)/4.4，py=(3239−Y)/4.4
const cv=$("#map"),RIMG=new Image(),REDRAW=[];RIMG.src=RADAR_SRC;
const CX0=30,CX1=1000,CY0=15,CY1=760;
function proj(w,h){const s=Math.min(w/(CX1-CX0),h/(CY1-CY0)),ox=(w-(CX1-CX0)*s)/2,oy=(h-(CY1-CY0)*s)/2;
  return [x=>ox+((x+2476)/4.4-CX0)*s,y=>oy+((3239-y)/4.4-CY0)*s,s,ox,oy]}
const FONT=getComputedStyle(document.body).fontFamily;
function drawMap(c,key,S,opt={}){
  if(!opt.again)REDRAW.push(()=>drawMap(c,key,S,{...opt,again:true}));
  const g=c.getContext("2d"),w=c.width,h=c.height,[sx,sy,k,ox,oy]=proj(w,h),r=opt.r||Math.max(6,w/80);
  g.fillStyle="#1B1F24"; g.fillRect(0,0,w,h);
  if(RIMG.complete&&RIMG.naturalWidth) g.drawImage(RIMG,CX0,CY0,CX1-CX0,CY1-CY0,ox,oy,(CX1-CX0)*k,(CY1-CY0)*k);
  const col=S?C.B:C.A,halo=S?"rgba(80,150,255,.35)":"rgba(255,90,120,.35)";
  (W.points[key]||[]).forEach(p=>{g.beginPath();g.arc(sx(p[0]),sy(p[1]),r*2,0,7);g.fillStyle=halo;g.fill();
    g.beginPath();g.arc(sx(p[0]),sy(p[1]),r,0,7);g.fillStyle=col;g.fill();g.lineWidth=Math.max(2,r/3);g.strokeStyle="#fff";g.stroke()});
}
RIMG.onload=()=>REDRAW.splice(0).forEach(f=>f());
const byTeam={};W.rounds.forEach(r=>(byTeam[r.ct_slug]=byTeam[r.ct_slug]||[]).push(r));
const teams=Object.keys(byTeam).sort();let cur={team:byTeam.vitality?"vitality":teams[0],i:0};
$("#team").innerHTML=teams.map(t=>`<option>${t}</option>`).join("");$("#team").value=cur.team;
function show(){const r=byTeam[cur.team][cur.i];drawMap(cv,r.key,r.S_10,{again:!RIMG.complete});
  const lab=r.S_10?'<span style="color:var(--B)">B 侧重</span>':'<span style="color:var(--A)">A 侧重</span>';
  $("#rinfo").innerHTML=`<div>对局<b>${r.ct_slug} 对 ${r.t_slug}</b></div><div>回合<b>${r.year|0} 年，第 ${r.real_round} 回合</b></div>
  <div>站位<b>${lab}，B 区 ${r.B_10} 人</b></div><div>结果<b>${r.Y?"CT 胜":"T 胜"}${r.plant_site?"，T 下包 "+r.plant_site:""}</b></div>`;}
$("#team").onchange=e=>{cur={team:e.target.value,i:0};show()};
$("#prev").onclick=()=>{const n=byTeam[cur.team].length;cur.i=(cur.i-1+n)%n;show()};
$("#next").onclick=()=>{cur.i=(cur.i+1)%byTeam[cur.team].length;show()};
$("#rand").onclick=()=>{cur.team=teams[Math.random()*teams.length|0];cur.i=Math.random()*byTeam[cur.team].length|0;$("#team").value=cur.team;show()};
show();

// verdict strip
function numline(el,o){const w=320,h=58,s=svg(el,w,h),x=scale(o.lo,o.hi,12,w-12);
  if(o.band) add(s,"rect",{x:x(o.band[0]),y:10,width:x(o.band[1])-x(o.band[0]),height:26,fill:"rgba(124,201,150,.28)",rx:4});
  add(s,"line",{x1:12,x2:w-12,y1:23,y2:23,stroke:"rgba(255,255,255,.25)"});
  add(s,"line",{x1:x(0),x2:x(0),y1:6,y2:40,stroke:"rgba(255,255,255,.55)","stroke-dasharray":"3 3"});
  add(s,"line",{x1:x(o.ci[0]),x2:x(o.ci[1]),y1:23,y2:23,stroke:"#fff","stroke-width":3,"stroke-linecap":"round"});
  add(s,"circle",{cx:x(o.est),cy:23,r:6,fill:o.col,stroke:"#fff","stroke-width":2});
  o.ticks.forEach(t=>{const e=add(s,"text",{x:x(t),y:54,"text-anchor":"middle"},t+o.unit);e.style.fill="#AEB9C6";e.style.fontSize="11px"});
  if(o.bandLab){const e=add(s,"text",{x:x(o.band[1])-4,y:8,"text-anchor":"end"},o.bandLab);e.style.fill="#9FD3B0";e.style.fontSize="10.5px"}}
$("#verdict").innerHTML=[
 ["两种站位胜率相等吗？","相等",`胜率差 ${pp(H1.beta_pp)}，95% 区间落在 ±5pp 等价带内（Holm p = ${f(H1.p_holm)}）`],
 ["站位前后独立吗？","基本独立",`切换率比随机少 ${f(-H2.effect_pp)}pp，校正后不显著（Holm p = ${f(H2.p_holm)}）`],
 ["历史能预测站位吗？","不能",`近期历史只把预测提升 ${f(H3.LLS_pct,3)}%（Holm p = ${f(H3.p_holm)}）`]
].map((v,i)=>`<article><div class="q">${v[0]}</div><div class="v">${v[1]}</div><div class="d">${v[2]}</div><svg id="nl${i}" aria-hidden="true"></svg></article>`).join("");
numline($("#nl0"),{lo:-7,hi:7,band:[-5,5],bandLab:"等价带 ±5pp",ci:H1.ci95,est:H1.beta_pp,col:C.B,ticks:[-5,0,5],unit:"pp"});
numline($("#nl1"),{lo:-3,hi:3,band:[-1.6,1.6],bandLab:"可检测下限",ci:H2.effect_ci,est:H2.effect_pp,col:C.A,ticks:[-2,0,2],unit:"pp"});
numline($("#nl2"),{lo:-0.5,hi:1.2,ci:H3.ci_pct,est:H3.LLS_pct,col:C.T,ticks:[0,0.5,1],unit:"%"});

// data
$("#dataH").textContent=`${M.rounds.toLocaleString()} 个回合，来自 ${M.events} 个 S 级赛事`;
$("#stats").innerHTML=[[M.maps,"张 Dust2 地图"],[M.teams,"支 CT 队伍"],[M.halves.toLocaleString(),"个对局单元（地图 × CT 队伍）"],
 [M.A_weighted.toLocaleString(),"个 A 侧重回合"],[M.B_weighted.toLocaleString(),"个 B 侧重回合"],[M.seq.toLocaleString(),`条连续序列，${M.transitions.toLocaleString()} 次转移`]]
 .map(s=>`<div class="stat"><b>${s[0]}</b><span>${s[1]}</span></div>`).join("");
(function(){const lab=["Dust2 全部回合","比分合法","10 秒有位置","存活 CT ≥ 4","剔除手枪局"],v=Object.values(K.sample_flow);
 const w=520,rh=36,h=v.length*rh+6,s=svg($("#flow"),w,h),x=scale(0,v[0],130,w-70);
 v.forEach((n,i)=>{const y=i*rh+4,last=i===v.length-1;add(s,"text",{x:120,y:y+18,"text-anchor":"end",class:"lab"},lab[i]);
  add(s,"rect",{x:130,y,width:x(n)-130,height:24,rx:4,fill:last?C.ink:"#B9C4D0"});
  add(s,"text",{x:x(n)+8,y:y+17,class:"lab"},n.toLocaleString()).style.fontWeight=last?700:400;});})();
(function(){const d=W.by_year,w=520,h=196,s=svg($("#years"),w,h),bw=96,gap=(w-50-bw*d.length)/(d.length+1),y=scale(0,0.6,h-30,24);
 [0,0.2,0.4,0.6].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},Math.round(t*100)+"%")});
 d.forEach((r,i)=>{const x0=50+gap+i*(bw+gap);
  const b1=add(s,"rect",{x:x0,y:y(r.B_share),width:bw/2-3,height:y(0)-y(r.B_share),fill:C.B,rx:3});
  const b2=add(s,"rect",{x:x0+bw/2+3,y:y(r.ct_win),width:bw/2-3,height:y(0)-y(r.ct_win),fill:"#9AA8B7",rx:3});
  hover(b1,`${r.year|0} 年 B 侧重比例 ${f(100*r.B_share,1)}%`);hover(b2,`${r.year|0} 年 CT 胜率 ${f(100*r.ct_win,1)}%`);
  add(s,"text",{x:x0+bw/2,y:h-8,"text-anchor":"middle",class:"lab"},`${r.year|0}（${r.maps} 图）`)});
 add(s,"rect",{x:w-196,y:2,width:10,height:10,fill:C.B,rx:2});add(s,"text",{x:w-181,y:11},"B 侧重比例");
 add(s,"rect",{x:w-96,y:2,width:10,height:10,fill:"#9AA8B7",rx:2});add(s,"text",{x:w-81,y:11},"CT 胜率");})();

// measurement
(function(){const box=$("#examples"),pick=[],ok=r=>(W.points[r.key]||[]).length===5;
 [[0,1],[0,0],[1,2],[1,3]].forEach(([s,b])=>{const r=W.rounds.find(r=>r.S_10===s&&r.B_10===b&&ok(r)&&!pick.includes(r))||W.rounds.find(r=>r.S_10===s&&!pick.includes(r));pick.push(r)});
 pick.forEach(r=>{const d=document.createElement("div"),c=document.createElement("canvas");c.width=520;c.height=410;c.style.width="100%";c.style.borderRadius="8px";d.appendChild(c);
  const cap=document.createElement("div");cap.className="sub";cap.style.margin="6px 0 0";
  cap.innerHTML=`<b style="color:${r.S_10?C.B:C.A}">${r.S_10?"B 侧重":"A 侧重"}</b>，B 区 ${r.B_10} 人<br>${r.ct_slug}，第 ${r.real_round} 回合`;d.appendChild(cap);box.appendChild(d);
  drawMap(c,r.key,r.S_10,{labels:false,r:10})});})();
(function(){const rows=K.E1_kappa,w=900,rh=36,h=rows.length*rh+28,L=210,s=svg($("#kappa"),w,h),x=scale(0,1,L,w-250);
 [0,0.2,0.4,0.6,0.8,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-24,stroke:t===0.6?C.ok:C.grid,"stroke-dasharray":t===0.6?"4 3":""});add(s,"text",{x:x(t),y:h-6,"text-anchor":"middle"},t.toFixed(1))});
 rows.forEach((r,i)=>{const y=i*rh+6,k=r.kappa,isK=k!=null,v=isK?k:r.agreement;
  const name=r.comparison.replace(/\s*\(cited.*\)/,"").replace("S_10 vs TAGNet pipeline","10 秒 vs TAGNet 管线").replace(/S_(\d+)/g,"$1 秒").replace("S_maj","多数投票").replace("10 秒 vs","10 秒 vs");
  add(s,"text",{x:L-10,y:y+17,"text-anchor":"end",class:"lab"},name);
  const col=!isK?C.ok:r["pass_kappa_ge_0.6"]===true?C.ok:r["pass_kappa_ge_0.6"]===false?C.A:"#9AA8B7";
  add(s,"rect",{x:x(0),y,width:Math.max(3,x(v)-x(0)),height:22,rx:4,fill:col,opacity:isK?1:.55});
  add(s,"text",{x:Math.max(x(v),x(0)+3)+8,y:y+16,class:"lab"},(isK?"κ = "+f(k,2)+"，":"")+"一致率 "+f(100*r.agreement,1)+"%")});})();

// calibration
(function(){const rows=W.type1.filter(r=>!/normal ref/.test(r.test)),w=980,rh=22,L=430,h=rows.length*rh+34,s=svg($("#type1"),w,h);
 const x=v=>L+14+Math.log10(Math.max(v,0.004)/0.004)/Math.log10(1/0.004)*(w-L-20);
 add(s,"rect",{x:x(0.035),y:0,width:x(0.065)-x(0.035),height:h-26,fill:C.band});
 [0.01,0.05,0.1,0.3,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-26,stroke:t===0.05?C.ok:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t)});
 const nice=t=>t.replace(/ \[.*\]$/,"").replace(/^RQ1 null_sigma(.*)$/,"RQ1 零假设，对局效应 σ=$1").replace(/^RQ1 confound_rho(.*)_pooled$/,"RQ1 混杂 ρ=$1，不加固定效应").replace(/^RQ1 confound_rho(.*)_FE$/,"RQ1 混杂 ρ=$1，固定效应")
  .replace("RQ1 WCB team (Webb)","RQ1 按队伍 wild bootstrap").replace(/^RQ2 null_iid_seq_x_econ2_/,"RQ2 零假设，").replace(/^RQ2 econcycle_logOR(.*?)_/,"RQ2 经济周期 $1，")
  .replace("unstratperm","不分层置换").replace("stratperm_absZ","分层置换（|Z|）").replace("_stratperm","分层置换").replace(/(^|，)stratperm/,"$1分层置换").replace("normalapprox_unstratZ","正态近似")
  .replace(/^RQ2b lose_shift_perm_beta(.*)_rho(.*)$/,"输后换站位 置换版 β=$1 ρ=$2").replace(/^RQ2b lose_shift_beta(.*)_rho(.*)$/,"输后换站位 预注册版 β=$1 ρ=$2").replace(/^RQ3 LLS.*$/,"RQ3 LLS>0 单侧（偏保守）");
 rows.forEach((r,i)=>{const y=i*rh+12;add(s,"text",{x:L-10,y:y+4,"text-anchor":"end",class:"lab"},nice(r.test)).style.fontSize="12px";
  add(s,"line",{x1:x(r.lo),x2:x(r.hi),y1:y,y2:y,stroke:"#9AA8B7"});
  hover(add(s,"circle",{cx:x(r.type1),cy:y,r:5.5,fill:r.in_band?C.B:C.A}),`${nice(r.test)}<br>误报率 ${f(r.type1,3)}（${r.reps} 次重复）`)});})();

// RQ0 forest
const T0=W.teams.filter(t=>t.ge50).sort((a,b)=>b.share_B-a.share_B);
$("#rq0H").textContent=`队伍风格鲜明：B 侧重比例从 ${f(100*T0.at(-1).share_B,0)}% 到 ${f(100*T0[0].share_B,0)}%`;
$("#rq0P").textContent="队伍间差异高度显著（似然比检验 p < 10⁻³⁰）。但这并不矛盾：minimax 只要求每种选择对自己无差异，不要求每队都五五开。知道对手爱站 B，并不能让你赢得更多。";
function forest(q=""){const w=1000,cols=2,per=Math.ceil(T0.length/cols),rh=20,h=per*rh+40,s=svg($("#forest"),w,h),cw=w/cols,g0=M.B_weighted/M.rounds;
 for(let c=0;c<cols;c++){const L=c*cw+130,R=c*cw+cw-30,x=scale(0.1,0.7,L,R);
  [0.2,0.4,0.6].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:4,y2:h-26,stroke:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t*100+"%")});
  add(s,"line",{x1:x(g0),x2:x(g0),y1:4,y2:h-26,stroke:C.ink,"stroke-dasharray":"3 3"});
  T0.slice(c*per,(c+1)*per).forEach((t,i)=>{const y=i*rh+14,hit=q&&t.ct_slug.includes(q),col=hit?C.T:C.B,grp=add(s,"g",{style:"cursor:pointer"});
   add(grp,"rect",{x:c*cw,y:y-10,width:cw-10,height:rh,fill:hit?"#FBEFD2":"transparent",rx:4});
   add(grp,"text",{x:L-10,y:y+4,"text-anchor":"end",class:"lab"},t.ct_slug);
   add(grp,"line",{x1:x(Math.max(t.wilson_lo,0.1)),x2:x(Math.min(t.wilson_hi,0.7)),y1:y,y2:y,stroke:col,"stroke-width":2,opacity:.5});
   add(grp,"circle",{cx:x(t.share_B),cy:y,r:4.5,fill:col});
   hover(grp,`<b>${t.ct_slug}</b><br>B 侧重 ${f(100*t.share_B,1)}%（${t.n_ct_rounds} 个 CT 回合，${t.n_maps} 张地图）<br>点击查看它的回合`);
   grp.onclick=()=>{if(byTeam[t.ct_slug]){cur={team:t.ct_slug,i:0};$("#team").value=t.ct_slug;show();location.hash="#top"}}})}
 }
forest();$("#tq").oninput=e=>forest(e.target.value.trim().toLowerCase());

// CI forest helper
function ciForest(el,rows,o){const w=o.w||960,rh=26,L=o.L||300,h=rows.length*rh+36,s=svg(el,w,h),x=scale(o.lo,o.hi,L,w-20);
 if(o.band)add(s,"rect",{x:x(o.band[0]),y:0,width:x(o.band[1])-x(o.band[0]),height:h-28,fill:C.band});
 o.ticks.forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-28,stroke:t===0?C.ink:C.grid,"stroke-dasharray":t===0?"3 3":""});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t+(o.unit||""))});
 rows.forEach((r,i)=>{const y=i*rh+14,t=add(s,"text",{x:L-12,y:y+4,"text-anchor":"end",class:"lab"},r.name);if(r.main)t.style.fontWeight=700;
  add(s,"line",{x1:x(Math.max(r.lo,o.lo)),x2:x(Math.min(r.hi,o.hi)),y1:y,y2:y,stroke:r.col||C.B,"stroke-width":r.main?3:2,"stroke-linecap":"round"});
  hover(add(s,"circle",{cx:x(r.est),cy:y,r:r.main?6:4.5,fill:r.col||C.B,stroke:"#fff","stroke-width":1.5}),r.tip)})}

// RQ1
$("#rq1H").textContent=`两种站位的胜率差只有 ${pp(H1.beta_pp)}`;
$("#rq1P").innerHTML=`同一场对局内、控制经济和比分后，B 侧重相对 A 侧重的 CT 胜率差为 ${pp(H1.beta_pp)}，95% 区间 [${f(H1.ci95[0])}, ${f(H1.ci95[1])}]。等价检验 p = ${H1.tost5_p.toExponential(1)}：可以确认差距小于 ±5 个百分点。这与 minimax 的等收益预测一致。`;
const nm=s=>s.replace("主模型（双向聚类）","主模型").replace("推断：","").replace("RQ1c：S_15","标签改用 15 秒").replace("RQ1c：S_maj","标签改用多数投票").replace("RQ1d：","只看 ").replace("RQ1b：条件 logistic（按 half_id 分层）","条件 logistic").replace("E5：","")
 .replace(/WCR wild bootstrap.*/,"按队伍 wild bootstrap").replace("仅地图聚类","只按地图聚类").replace(/（alive_10==5）|（both_full==1）|（ot==0）/,"").replace("econ3 哑变量替代连续装备","经济分三档").replace("不加对局 FE（展示混杂）","不加对局固定效应").replace("队伍身份 = slug×年份（聚类）","队伍按“队名 × 年份”区分").replace("剔除 restart 地图","剔除有重开的地图").replace(/^仅/,"只看");
ciForest($("#rq1rob"),K.RQ1_robustness.filter(r=>r.ci95_lo!=null&&!/留一/.test(r.spec)).map((r,i)=>({name:nm(r.spec),est:r.beta_pp,lo:r.ci95_lo,hi:r.ci95_hi,main:i===0,col:i===0?C.ink:C.B,
 tip:`${nm(r.spec)}<br>β = ${pp(r.beta_pp)} [${f(r.ci95_lo)}, ${f(r.ci95_hi)}]<br>p = ${r.p==null?"—":f(r.p,3)}，n = ${Number(r.n).toLocaleString()}`})),{lo:-8,hi:8,band:[-5,5],ticks:[-5,0,5],unit:"pp",L:260});

// RQ2
$("#rq2H").textContent="控制经济后，站位基本前后独立";
$("#rq2P").innerHTML=`实际切换率 ${f(100*H2.switch_obs,1)}%，随机顺序下期望 ${f(100*H2.switch_null,1)}%，只少了 ${f(-H2.effect_pp)} 个百分点。原始 p = ${f(H2.p,3)}，三个主假设一起校正后 p = ${f(H2.p_holm,3)}，不显著。这个微弱信号换一种标签或样本就消失，不能算发现。`;
(function(){const hst=W.null_hist,w=520,h=250,s=svg($("#nullh"),w,h),e=hst.edges,mx=Math.max(...hst.counts),x=scale(-4,4,20,w-10),y=scale(0,mx,h-30,30);
 hst.counts.forEach((c,i)=>{const tail=Math.abs((e[i]+e[i+1])/2)>=Math.abs(H2.Z);
  add(s,"rect",{x:x(e[i]),y:y(c),width:Math.max(1,x(e[i+1])-x(e[i])-1),height:y(0)-y(c),fill:tail?"#EDA9B7":"#B9C4D0"})});
 [-4,-2,0,2,4].forEach(t=>add(s,"text",{x:x(t),y:h-10,"text-anchor":"middle"},t));
 add(s,"line",{x1:x(H2.Z),x2:x(H2.Z),y1:24,y2:h-28,stroke:C.A,"stroke-width":2.5});
 add(s,"text",{x:x(H2.Z)-6,y:18,"text-anchor":"end",class:"lab"},`观测 Z = ${f(H2.Z)}`).style.fontWeight=700;
 add(s,"text",{x:w-10,y:18,"text-anchor":"end"},`粉色 = 同样极端或更极端（p = ${f(H2.p,3)}）`)})();
const rn={primary:"主分析（10 秒）",S_15:"标签改用 15 秒",S_maj:"标签改用多数投票","alive_10==5":"只看 5 人存活","ot==0 (regulation)":"只看常规时间","econ3 strata":"经济分三档","exclude restart maps":"剔除有重开的地图",RQ2c_both_full:"只看双方全起"};
ciForest($("#rq2rob"),K.RQ2_robustness.map((r,i)=>({name:rn[r.label]||r.label,est:r.effect_pp,lo:r.effect_pp_lo,hi:r.effect_pp_hi,main:i===0,col:i===0?C.ink:(r.p_perm_strat<0.05?C.A:"#8A97A6"),
 tip:`${rn[r.label]||r.label}<br>超额切换 ${pp(r.effect_pp)}，Z = ${f(r.Z)}，p = ${f(r.p_perm_strat,3)}`})),{w:520,L:150,lo:-2,hi:1,ticks:[-2,-1,0,1]});

// RQ3
$("#rq3H").textContent="历史几乎提供不了额外的预测";
const cm=Object.fromEntries(K.RQ3_comparisons.filter(r=>r.cv==="map_10fold").map(r=>[r.comparison,r]));
$("#rq3P").innerHTML=`队伍习惯和当前经济确实能帮助预测站位，但这些都是理论允许的。再加入前两回合的站位和上一回合胜负，log-loss 只改善 ${f(H3.LLS_pct,3)}%，95% 区间 [${f(H3.ci_pct[0],2)}, ${f(H3.ci_pct[1],2)}]%。即便存在可利用的规律，上限也只有约 0.1%。`;
(function(){const rows=[["队伍习惯","相比全局比例","M1 vs M0",C.B],["+ 经济、比分、本场倾向","相比队伍习惯","M2 vs M1",C.B],["+ 近期历史（检验对象）","相比上一层","M3 vs M2",C.T]];
 const w=960,rh=58,L=250,h=rows.length*rh+30,s=svg($("#ladder"),w,h),x=scale(-0.2,1.4,L,w-160);
 [0,0.5,1].forEach(t=>{add(s,"line",{x1:x(t),x2:x(t),y1:0,y2:h-26,stroke:t===0?C.ink:C.grid});add(s,"text",{x:x(t),y:h-8,"text-anchor":"middle"},t+"%")});
 rows.forEach((r,i)=>{const c=cm[r[2]],y=i*rh+26,v=100*c.LLS;
  add(s,"text",{x:L-16,y:y-1,"text-anchor":"end",class:"lab"},r[0]).style.fontWeight=600;add(s,"text",{x:L-16,y:y+16,"text-anchor":"end"},r[1]);
  const b=add(s,"rect",{x:x(0),y:y-13,width:Math.max(3,x(v)-x(0)),height:26,rx:5,fill:r[3]});
  add(s,"line",{x1:x(100*c.LLS_lo95),x2:x(100*c.LLS_hi95),y1:y,y2:y,stroke:C.ink,"stroke-width":1.6});
  [100*c.LLS_lo95,100*c.LLS_hi95].forEach(t=>add(s,"line",{x1:x(t),x2:x(t),y1:y-6,y2:y+6,stroke:C.ink,"stroke-width":1.6}));
  add(s,"text",{x:Math.max(x(v),x(100*c.LLS_hi95))+12,y:y+5,class:"lab"},`${f(v,v<0.1?3:2)}%　p ${c.p_one_sided_boot<0.001?"< 0.001":"= "+f(c.p_one_sided_boot,3)}`);
  hover(b,`${r[0]}：LLS ${f(v,3)}%，95% 区间 [${f(100*c.LLS_lo95,3)}, ${f(100*c.LLS_hi95,3)}]`)})})();
$("#rq3T").innerHTML="<thead><tr><th>模型</th><th>信息</th><th class=n>log-loss</th><th class=n>Brier</th><th class=n>AUC</th><th class=n>ECE</th></tr></thead><tbody>"+
 K.RQ3_models.filter(r=>r.cv==="map_10fold").map(r=>`<tr><td>${r.model}</td><td>${{M0:"全局比例",M1:"+ 队伍习惯",M2:"+ 经济、比分、本场倾向",M3:"+ 近期历史"}[r.model]}</td><td class=n>${f(r.logloss,4)}</td><td class=n>${f(r.brier,4)}</td><td class=n>${f(r.auc,3)}</td><td class=n>${f(r.ece10,3)}</td></tr>`).join("")+"</tbody>";

// explore
const E=K.RQ2e;$("#e_sub").textContent=`不加控制相差 ${f(100*(E.P_B_after_win-E.P_B_after_loss),1)} 个百分点；控制经济后 OR = ${f(E.OR_adj)}，p = ${f(E.p_adj)}`;
(function(){const w=520,h=236,s=svg($("#rq2e"),w,h),y=scale(0,0.55,h-36,30);
 [0,0.25,0.5].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},t*100+"%")});
 [["上一回合 CT 输",E.P_B_after_loss,"#9AA8B7"],["上一回合 CT 赢",E.P_B_after_win,C.B]].forEach((r,i)=>{const x0=100+i*200;
  add(s,"rect",{x:x0,y:y(r[1]),width:120,height:y(0)-y(r[1]),fill:r[2],rx:4});add(s,"text",{x:x0+60,y:y(r[1])-8,"text-anchor":"middle",class:"lab"},f(100*r[1],1)+"%").style.fontWeight=700;
  add(s,"text",{x:x0+60,y:h-12,"text-anchor":"middle",class:"lab"},r[0])});
 add(s,"text",{x:w-4,y:12,"text-anchor":"end"},"输了之后没钱，站位跟着经济变")})();
(function(){const q=W.rq4_quintiles,w=520,h=236,s=svg($("#rq4"),w,h),y=scale(0.4,0.65,h-36,30),bw=64;
 [0.4,0.5,0.6].forEach(t=>{add(s,"line",{x1:44,x2:w,y1:y(t),y2:y(t),stroke:C.grid});add(s,"text",{x:38,y:y(t)+4,"text-anchor":"end"},t*100+"%")});
 q.forEach((r,i)=>{const x0=70+i*90,b=add(s,"rect",{x:x0,y:y(r.share_A),width:bw,height:y(0.4)-y(r.share_A),fill:C.T,rx:4});
  add(s,"text",{x:x0+bw/2,y:y(r.share_A)-7,"text-anchor":"middle",class:"lab"},f(100*r.share_A,0)+"%");
  add(s,"text",{x:x0+bw/2,y:h-12,"text-anchor":"middle"},"预测 "+f(100*r.pB,0)+"%");hover(b,`CT 站 B 的预测概率约 ${f(100*r.pB,0)}% 的 ${r.n} 个回合中，T 在 A 点下包 ${f(100*r.share_A,1)}%`)});
 add(s,"text",{x:w-4,y:12,"text-anchor":"end"},"没有趋势（p = 0.40）")})();
$("#exT").innerHTML="<thead><tr><th>分析</th><th>结果</th><th>解读</th></tr></thead><tbody>"+[
 ["输后换站位",`扣除零分布后 ${pp(K.RQ2b.delta_minus_perm_mean_pp)}，p = ${f(K.RQ2b.p_two_sided,2)}`,'<span class="pill">没有“输了就换”</span>'],
 ["TAGNet 的历史关联",`χ² = ${f(E.chi2,1)}；控制经济后 OR = ${f(E.OR_adj)} [${f(E.OR_ci[0])}, ${f(E.OR_ci[1])}]`,'<span class="pill mid">来自经济混杂</span>'],
 ["T 方是否预判","与 CT 的预测站位无关；与 CT 实际站位相关（B 侧重时 59.4% 打 A，A 侧重时 54.4%）",'<span class="pill">临场读站位，不是预判</span>'],
 ["分年份","2024：−0.50pp；2025：+1.04pp；2026：−0.47pp，均不显著",'<span class="pill ok">跨版本稳定</span>']].map(r=>`<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")+"</tbody>";

// deviations
$("#devS").textContent=`偏离记录：冻结后的 ${W.dev_rows.length} 处改动，没有一条改变主结论`;
const md=s=>s.replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/`(.+?)`/g,"<code>$1</code>").replace(/\\\|/g,"|");
$("#devT").innerHTML="<thead><tr><th>部分</th><th>改了什么</th><th>为什么</th><th>影响主结论？</th></tr></thead><tbody>"+
 W.dev_rows.map(r=>`<tr><td>${r[1]}</td><td>${md(r[2])}</td><td>${md(r[3])}</td><td>${md(r[4])}</td></tr>`).join("")+"</tbody>";

// nav highlight
const links=[...document.querySelectorAll("header nav a")];
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting)links.forEach(a=>a.classList.toggle("on",a.getAttribute("href")==="#"+e.target.id))}),{rootMargin:"-30% 0px -60% 0px"});
document.querySelectorAll("section[id]").forEach(s=>io.observe(s));
</script></body></html>
"""

if __name__ == "__main__":
    main()
