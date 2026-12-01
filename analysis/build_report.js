// build_report.js — 生成 项目报告/项目报告.docx（数字从 results/summary/key_numbers.json 读取）
// 运行：NODE_PATH=<含 docx 的 node_modules> node analysis/build_report.js
const fs = require("fs"), path = require("path");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType,
  ShadingType, ImageRun, PageBreak, LevelFormat, Footer, PageNumber, TableOfContents, BorderStyle } = D;

const ROOT = path.resolve(__dirname, "..");
const R = p => path.join(ROOT, "results", p);
const K = JSON.parse(fs.readFileSync(R("summary/key_numbers.json"), "utf8"));
const f = (x, d = 2) => Number(x).toFixed(d), pp = x => (x > 0 ? "+" : "") + f(x) + "pp";
const H1 = K.H1, H2 = K.H2, H3 = K.H3, M = K.main;
// 简单 CSV 解析（支持双引号内的逗号）
const splitCsv = l => { const out = []; let cur = "", q = false;
  for (const ch of l) { if (ch === '"') q = !q; else if (ch === "," && !q) { out.push(cur); cur = ""; } else cur += ch; }
  out.push(cur); return out; };
const csv = rel => { const L = fs.readFileSync(R(rel), "utf8").trim().split(/\r?\n/); const h = splitCsv(L[0]);
  return L.slice(1).map(l => Object.fromEntries(splitCsv(l).map((v, i) => [h[i], isNaN(+v) || v === "" ? v : +v]))); };
const R1P = csv("rq1/rq1_primary.csv")[0];
const MM = csv("multimap/multimap_summary.csv");
const BAY = csv("supplementary/bayes/rq1_bayes.csv");
const MK = JSON.parse(fs.readFileSync(R("supplementary/bayes/rq2_markov.json"), "utf8"));
const RQ3A = csv("calibration/rq3_calibration_aligned.csv");
const NDEV = fs.readFileSync(R("deviations.md"), "utf8").split("\n").filter(l => l.startsWith("| 2026")).length;
const MC3 = Object.fromEntries(K.RQ3_comparisons.map(r => [r.cv + "|" + r.comparison, r]));

const FONT = { ascii: "Arial", hAnsi: "Arial", eastAsia: "PingFang SC" };
const W = 9026; // A4 内容宽（1 英寸边距）

// 行内 **粗体**
function runs(text, o = {}) {
  return text.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map(s =>
    s.startsWith("**") ? new TextRun({ text: s.slice(2, -2), bold: true, font: FONT, ...o }) : new TextRun({ text: s, font: FONT, ...o }));
}
const P = (t, o = {}) => new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 360 }, ...o.para });
const Hd = (t, lvl) => new Paragraph({ heading: lvl, children: [new TextRun({ text: t, font: FONT })] });
const B = t => new Paragraph({ numbering: { reference: "bul", level: 0 }, children: runs(t), spacing: { after: 60, line: 340 } });
const Cap = t => new Paragraph({ alignment: AlignmentType.CENTER, children: runs(t, { size: 18, color: "5D6B7E" }), spacing: { after: 200 } });
const Note = t => new Paragraph({ children: runs(t, { size: 20, color: "8A5A00" }), shading: { type: ShadingType.CLEAR, fill: "FFF6E0" },
  border: { left: { style: BorderStyle.SINGLE, size: 18, color: "B07A12", space: 6 } }, spacing: { before: 80, after: 160, line: 320 }, indent: { left: 120 } });

function pngSize(file) { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }
function Img(rel, widthIn = 6.2, cap) {
  const file = R(rel); const [w, h] = pngSize(file);
  const wpx = widthIn * 96, hpx = wpx * h / w;
  const out = [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 }, keepNext: true, keepLines: true,
    children: [new ImageRun({ type: "png", data: fs.readFileSync(file), transformation: { width: wpx, height: hpx } })] })];
  if (cap) out.push(Cap(cap));
  return out;
}
function Tbl(head, rows, widths) {
  const tot = widths.reduce((a, b) => a + b, 0), cw = widths.map(x => Math.round(x / tot * W));
  cw[cw.length - 1] += W - cw.reduce((a, b) => a + b, 0);
  const cell = (t, i, hd) => new TableCell({ width: { size: cw[i], type: WidthType.DXA },
    shading: hd ? { type: ShadingType.CLEAR, fill: "E3EAF2" } : undefined, margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: [new Paragraph({ children: runs(String(t), { size: 19, bold: hd }) })] });
  return new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: cw,
    rows: [new TableRow({ tableHeader: true, children: head.map((t, i) => cell(t, i, true)) }),
      ...rows.map(r => new TableRow({ children: r.map((t, i) => cell(t, i, false)) }))] });
}
const gap = () => new Paragraph({ children: [], spacing: { after: 120 } });
const brk = () => new Paragraph({ children: [new PageBreak()] });

// ---------------------------------------------------------------- 内容
const c = [];
// 封面
c.push(new Paragraph({ spacing: { before: 2400, after: 200 }, alignment: AlignmentType.LEFT,
  children: [new TextRun({ text: "职业 CS2 防守方是否在“最优随机化”？", font: FONT, size: 48, bold: true })] }));
c.push(new Paragraph({ spacing: { after: 400 }, children: [new TextRun({ text: "CT 站位选择的等收益、序列独立性与可被利用性检验", font: FONT, size: 30, color: "1F4E79" })] }));
c.push(new Paragraph({ spacing: { after: 600 }, children: [new TextRun({ text: "Do Professional CS2 Defenders Play Minimax? Testing Equal Payoffs, Serial Independence and Exploitability of CT Setups", font: FONT, size: 24, italics: true, color: "5D6B7E" })] }));
c.push(P("ARIN 7101 Statistics in Artificial Intelligence · Final Project 项目报告"));
c.push(P("版本：2026-11-30（分析计划于 2026-11-29 冻结，SHA-256 cb602deb…）"));
c.push(P("用途：本报告是幻灯片与讲解视频的核心素材；附录 C 给出逐页的素材对照。"));
c.push(brk());

// 摘要
c.push(Hd("摘要", HeadingLevel.HEADING_1));
c.push(P(`在职业 CS2 的 Dust2 地图上，防守方（CT）每回合开局都要决定 B 区放 1 个人还是 2 个人，这与点球中守门员扑左还是扑右属于同一类“互相猜”的对抗。博弈论的 minimax（最优混合策略）理论给出两个可检验的预测：不同站位的胜率应当相等；站位选择应当前后独立。本项目首次（在我们的检索范围内）把网球、点球和美式橄榄球研究中使用的 minimax 实证检验框架迁移到 CS2 团队站位，并增加一个“超出理论允许范围的可预测性”检验，作为可被利用程度的统计代理。`));
c.push(P(`数据来自 2024–2026 年 S 级赛事的 ${M.maps} 张 Dust2 地图（${M.rounds.toLocaleString()} 个非手枪局 CT 回合，${M.teams} 支队伍）。分析计划在查看任何结果前冻结；每个统计检验都先在与真实数据结构相同的模拟数据上校准误报率。`));
c.push(P(`**主要结果。** (1) 同一对局内，B 侧重与 A 侧重站位的 CT 胜率差为 ${pp(H1.beta_pp)}（95% 区间 [${f(H1.ci95[0])}, ${f(H1.ci95[1])}]），等价检验确认差距小于 ±5 个百分点。(2) 控制经济状态后，站位切换率比独立情形低 ${f(Math.abs(H2.effect_pp))} 个百分点，Holm 校正后不显著（p = ${f(H2.p_holm, 3)}），且只在一种标签定义下出现。(3) 在“队伍习惯 + 当前经济 + 本场倾向”之外，近期历史只把预测的 log-loss 改善 ${f(H3.LLS_pct, 3)}%（p = ${f(H3.p_holm, 2)}）。三个主假设均未被拒绝：职业 CT 的站位选择与 minimax 预测一致。各队伍确实有显著不同的站位风格，但这种风格本身是理论允许、无法被利用的。`));
c.push(P(`**附带发现。** TAGNet 论文报告的“上一回合胜负与防守模式相关”在控制经济后消失（OR = ${f(K.RQ2e.OR_adj)}，p = ${f(K.RQ2e.p_adj)}），很可能来自经济混杂；两份公开数据中的下包点字段存在解析错误，我们定位并修复了它。`));

// 1 引言
c.push(Hd("1  引言", HeadingLevel.HEADING_1));
c.push(Hd("1.1  背景：CS2 回合中的“猜拳”", HeadingLevel.HEADING_2));
c.push(P("CS2 中进攻方（T）选择从 A 点或 B 点进攻，防守方（CT）必须在看不到 T 的情况下先分配五名队员。如果 CT 把更多人放在 B 区而 T 去了 A，CT 就要以少打多；反之亦然。这和足球点球、网球发球方向完全同构：双方都希望猜中对方，同时不被对方猜中。"));
c.push(Hd("1.2  研究问题", HeadingLevel.HEADING_2));
c.push(Tbl(["编号", "问题", "对应的理论预测"], [
  ["RQ1 等收益", "同一对局内，A 侧重与 B 侧重站位的 CT 胜率是否相等？", "minimax 下，所有被使用的纯策略收益相同"],
  ["RQ2 序列独立", "控制经济状态后，CT 的站位是否前后独立？", "minimax 下，选择不依赖历史"],
  ["RQ3 可预测性", "在理论允许的信息之外，近期历史能否预测站位？", "不应存在可被对手利用的规律"],
  ["RQ0 描述", "各队伍的站位混合比例有多大差异？", "minimax 允许队伍各有比例"],
  ["RQ4 探索", "T 方是否更常进攻 CT 预计薄弱的一侧？", "检验可预测性是否真的被利用"]], [1.3, 4, 3]));
c.push(gap());
c.push(Hd("1.3  贡献", HeadingLevel.HEADING_2));
[
  "**问题迁移：**在我们的检索范围内，首次把 minimax 的等收益与序列独立检验应用于 CS2 团队站位，并针对经济状态、比赛聚类和短序列做了适配。",
  "**可利用性代理指标：**用“超出 minimax 允许基线的留出可预测性”衡量站位能否被利用，区分“有风格”与“可被利用”。",
  "**对 TAGNet 结论的复核：**用不含历史变量的站位标签和经济控制，重新检验上一回合胜负与防守的关系。",
  "**数据质量：**发现并修复两份公开数据中 bomb_site 字段的解析错误；两条独立数据管线的站位标签一致率达 99.0%。",
  "**严谨性流程：**预注册冻结、仿真校准每个检验、等价检验、Holm 校正、完整偏离记录、一键复现。",
].forEach(t => c.push(B(t)));

// 2 理论
c.push(Hd("2  理论框架", HeadingLevel.HEADING_1));
c.push(P("把每个回合看作零和阶段博弈：CT 选择兵力分配 S ∈ {A 侧重, B 侧重}，T 选择进攻方案，收益为回合胜负。若在同一对局、给定状态（经济、比分）下双方都采用 minimax 混合策略，则："));
c.push(B("**含义 1（等收益）：**CT 使用的每种纯策略胜率相同。否则 CT 应多用胜率高的那种，原混合就不是最优。"));
c.push(B("**含义 2（序列独立）：**给定状态，CT 的选择与过去的选择和胜负无关。否则 T 可以据此预判。"));
c.push(P("这两条正是 Walker & Wooders (2001) 检验温网发球、Palacios-Huerta (2003) 检验点球、Kovash & Levitt (2009) 检验 NFL 和 MLB 时使用的含义。网球与点球研究大体支持等收益，但发现选手切换过于频繁；NFL/MLB 研究发现显著的负序列相关。"));
c.push(Hd("2.1  与经典场景的差异", HeadingLevel.HEADING_2));
[
  "**收益只是近似：**CS2 是动态随机博弈，保枪和存活人数会影响下一回合经济。我们只用回合胜负作收益，因此检验的是“以回合胜负为收益的 minimax”。",
  "**状态制造序列相关：**最优混合随经济变化，而经济本身是持续的（输→经济局→强起）。所以序列检验必须以经济为条件，否则会冤枉选手。",
  "**10 秒站位是实际部署：**不等同于赛前计划，可能已包含对 T 方早期动向的反应。",
  "**队伍各有风格：**minimax 允许不同队伍、不同对手下有不同混合比例。所以等收益必须在同一对局内比较，可预测性必须超过“队伍习惯”这一基线才算可利用。",
].forEach(t => c.push(B(t)));

// 3 数据
c.push(Hd("3  数据", HeadingLevel.HEADING_1));
c.push(Hd("3.1  来源", HeadingLevel.HEADING_2));
c.push(Tbl(["角色", "数据", "规模", "用途"], [
  ["主数据", "cs2-s-tier-demos 清洗表 clean-v1（weyoung-open-lab，与 TAGNet 同一团队；Awpy 2.0.2 解析）", "Dust2：764 张地图，16,401 回合，54 个赛事，2024–2026", "全部主分析"],
  ["对照数据", "TAGNet-CS2 公开处理后数据（commit e3a6513）", "33 场比赛，697 回合", "测量交叉验证；复核 TAGNet 结论"]], [1, 3.6, 2.6, 1.8]));
c.push(gap());
c.push(P("所有 29 个文件均通过官方 SHA-256 校验。使用条款允许非商业研究和教学使用；报告与汇报只呈现队伍名，不呈现选手个人标识。"));
c.push(Hd("3.2  样本规则", HeadingLevel.HEADING_2));
const fl = K.sample_flow;
c.push(Tbl(["步骤", "规则", "剩余回合"], [
  ["S1", "Dust2 全部回合", fl.S1_all.toLocaleString()], ["S1b", "剔除比分不合法的地图（1 张）", fl.S1b_legal.toLocaleString()],
  ["S1c", "10 秒时有 CT 位置记录", fl.S1c_pos10.toLocaleString()], ["S2", "10 秒时存活 CT ≥ 4", fl.S2_alive_ge4.toLocaleString()],
  ["S3", "剔除手枪局（真实回合 1、13）", "**" + fl.S3_non_pistol.toLocaleString() + "**"],
  ["S4", "序列：同一地图、同一 CT 队伍、回合号连续", `${M.seq.toLocaleString()} 条序列，${M.transitions.toLocaleString()} 次转移`]], [0.8, 5, 2]));
c.push(...Img("summary/fig_sample_flow.png", 5.6, "图 1  样本流"));
c.push(P(`主样本覆盖 ${M.maps} 张地图、${M.teams} 支 CT 队伍、${M.halves.toLocaleString()} 个对局单元（地图 × CT 队伍）；CT 总胜率 ${f(100 * M.ct_win_rate, 1)}%。`));
c.push(Hd("3.3  数据质量发现", HeadingLevel.HEADING_2));
c.push(P("**bomb_site 解析错误。**两份数据的 rounds.bomb_site 都把几乎所有下包记成 B 点：主数据 Dust2 共 8,547 次下包中 8,540 次为 B，其他地图同样如此，说明问题在解析工具层。下包事件表中的点位是正确的（A 5,081 / B 3,859，坐标聚集在两个包点）。本项目一律不使用 rounds.bomb_site，T 方进攻点改用下包事件表。这也意味着 TAGNet 的“上一回合进攻点”变量不可解释。"));
c.push(P("**其他：**主数据按真实回合号对齐，没有缺失回合，手枪局标注正确（TAGNet 数据中有 2 回合误标）；装备值为冻结结束时刻的人均值，已逐行核对。"));
c.push(Hd("3.4  沿用与原创（学术诚信声明）", HeadingLevel.HEADING_2));
c.push(Tbl(["沿用（已注明来源）", "本组原创"], [
  ["cs2-s-tier-demos 清洗表；TAGNet 数据与 place→area 映射", "站位标签定义与有效性验证（含跨管线比对）"],
  ["Awpy 解析与数据清洗（数据作者完成）", "研究问题、检验设计、仿真校准、预测评估、全部统计结果"],
  ["minimax 检验思想（Walker & Wooders；Palacios-Huerta；Kovash & Levitt）", "把检验适配到经济状态、比赛聚类、短序列的 CS2 场景；可利用性代理指标"],
  ["", "bomb_site 异常的定位与修复；TAGNet 历史关联的复核"]], [1, 1]));

// 4 测量
c.push(Hd("4  站位测量与有效性", HeadingLevel.HEADING_1));
c.push(P("**定义：**冻结结束后 10 秒，B 区（BombsiteB、BDoors、LowerTunnel、UpperTunnel、OutsideTunnel、TunnelStairs）存活 CT ≥ 2 人记为 B 侧重（S = 1），否则为 A 侧重（S = 0）。这对应 Dust2 默认站位的核心分歧：B 区放 1 人还是 2 人。"));
c.push(P(`主样本中 A 侧重 ${M.A_weighted.toLocaleString()} 回合、B 侧重 ${M.B_weighted.toLocaleString()} 回合。选 10 秒是因为 5 秒时队员仍在从出生点移动（S_5 与 S_10 的 κ = 0）。`));
c.push(...Img("summary/fig_setup_examples.png", 6.3, "图 2  A 侧重与 B 侧重各三个真实回合（10 秒 CT 位置，灰色为全部回合位置密度）"));
const kap = K.E1_kappa;
c.push(Tbl(["比较", "一致率", "Cohen's κ", "判定"], kap.map(r => [r.comparison, f(100 * r.agreement, 1) + "%",
  (r.kappa == null || isNaN(r.kappa)) ? "—" : f(r.kappa, 3), r["pass_kappa_ge_0.6"] === true ? "达标" : r["pass_kappa_ge_0.6"] === false ? "未达标" : "—"]), [3.5, 1.2, 1.2, 1]));
c.push(gap());
c.push(P("**最强的证据是跨管线一致性：**TAGNet 与主数据由不同代码独立清洗，在重叠的 582 个回合上，B 区人数完全一致 98.5%，标签一致 99.0%。计入死亡队员只改变 8 个标签。S_20 的 κ 未达 0.6 是预期内的漂移（20 秒时部分 CT 已开始轮转）；改用 10/15/20 秒多数投票定义，所有主结论不变（见 7.3、7.4 的稳健性表）。"));
c.push(P("**人工核验：**60 个回合的俯视图与空白评分表已生成（results/e1/），答案表单独存放、不随仓库分发；两名组员独立评分后运行 analysis/e1_human_kappa.py 计算人工与标签的 κ（标准 ≥ 0.7）。"));

// 5 方法
c.push(Hd("5  统计方法", HeadingLevel.HEADING_1));
c.push(Hd("5.1  预注册与冻结", HeadingLevel.HEADING_2));
c.push(P("分析计划（变量、样本、检验、结果解读规则）在查看任何“站位 × 胜负”结果之前冻结，并记录文件哈希。冻结后的每处改动都写入偏离记录（附录 A）。三个主假设构成一个检验族，用 Holm 方法校正；次要分析标为探索性。"));
c.push(Hd("5.2  RQ1：对局固定效应线性概率模型", HeadingLevel.HEADING_2));
c.push(P("Y = β₁·S + β₂·CT 装备 + β₃·T 装备 + β₄·比分差 + β₅·加时 + α_对局 + ε"));
c.push(P("对局固定效应 α（地图 × CT 队伍）吸收队伍实力、对手和本场混合比例，使 β₁ 只来自同一对局内部的比较，避免“强队偏好某种站位”造成的混杂。推断采用地图与 CT 队伍双向聚类的稳健标准误（t 分布，df = ${R1P.df_t}；队伍按同队异名归一化后共 ${M.teams} 支），并用按队伍聚类的 wild cluster bootstrap 交叉检查。等价检验（TOST）的最小有意义差设为 ±5 个百分点，约等于每 12 回合半场相差 0.6 回合。"));
c.push(Hd("5.3  RQ2：经济分层的置换 runs 检验", HeadingLevel.HEADING_2));
c.push(P("对每条序列计算游程数 R，合并统计量 Z = Σ(R − E[R]) / √ΣVar(R)，E 与 Var 为给定两类数量时的精确条件矩。Z < 0 表示切换过少（固守），Z > 0 表示切换过多。p 值来自分层置换：每条序列内，只在同一经济档位（CT 人均装备 ≥ 4,000 为全起）的回合之间打乱站位，共 10,000 次。这样经济周期造成的序列相关不会被误判为违背 minimax。"));
c.push(Hd("5.4  RQ3：超出 minimax 允许基线的可预测性", HeadingLevel.HEADING_2));
c.push(P("按地图分组的 10 折交叉验证，内层再按地图分组选正则化强度。四个嵌套的 logistic 模型："));
c.push(Tbl(["模型", "特征", "含义"], [["M0", "全局 B 侧重比例", "最弱基线"], ["M1", "队伍在训练折中的 B 侧重比例（经验贝叶斯收缩）", "队伍习惯"],
  ["M2", "M1 + 双方装备、比分差、加时 + 本场此前的 B 侧重比例", "minimax 允许基线"], ["M3", "M2 + 前两回合站位、上一回合胜负及交互", "近期历史"]], [0.7, 4.5, 1.8]));
c.push(gap());
c.push(P("主比较为 M3 相对 M2 的 log-loss 技能分 LLS = 1 − LL(M3)/LL(M2)，按地图做 bootstrap（10,000 次）求区间，单侧检验 LLS > 0。只有超出 M2 的部分才算“可被利用的可预测性”，因为知道一支队伍的混合比例在均衡中无法带来优势。"));

// 6 校准
c.push(Hd("6  检验校准：先证明方法可信", HeadingLevel.HEADING_1));
c.push(P("我们用与真实数据结构完全相同的模拟数据（同样的地图、队伍、序列、站位比例与协变量，只把胜负或站位按零假设随机生成）检验每个方法：零假设成立时误报率是否约为 5%（合格带 [0.035, 0.065]，至少 1,000 次重复）。"));
c.push(Tbl(["检验", "情形", "第一类错误", "判定"], [
  ["RQ1 对局 FE + 双向聚类", "零假设（三种对局效应强度）", "0.058–0.063", "通过"],
  ["RQ1 不加固定效应", "强队偏好某站位（混杂 ρ = 0.3 / 0.6）", "0.60 / 0.99", "按预期失败：固定效应必要"],
  ["RQ1 按队伍 wild bootstrap", "零假设", "0.051", "通过"],
  ["RQ2 经济分层置换", "零假设；经济周期", "0.043–0.052", "通过"],
  ["RQ2 不分层 / 正态近似", "强经济周期", "0.32 / 0.33", "按预期失败：分层必要"],
  ["RQ2b Δ_MH + bootstrap（预注册）", "无真实效应", "0.215", "失败 → 改用置换版"],
  ["RQ2b 置换版", "含站位影响胜负的情形", "0.043–0.054", "通过"],
  ["RQ3 LLS > 0（与正式管线一致）", "无历史依赖（300 次）", f(RQ3A[0].reject, 3), `有效（偏保守）；E[LLS] 覆盖率 ${f(RQ3A[0].coverage_of_true_ELLS, 3)}`]], [2.6, 2.6, 1.3, 2]));
c.push(gap());
c.push(...Img("calibration/power_curves.png", 6.3, `图 3  功效曲线。RQ1 以 80% 功效可检出约 ${f(H1.mde80_calibrated_pp, 1)} 个百分点的胜率差；RQ2 可检出约 ±1.6 个百分点的切换率偏离（中心化口径；报告的 |Z| 口径对“过度轮换”方向功效较低）。`));
c.push(P("**两个值得在汇报中讲的教训：**其一，可行性阶段的第一版模拟器把零假设写错，导致“误报率”变成 0.965，正是校准检查暴露了它——模拟器本身也必须先验证。其二，预注册的 RQ2b 方法在校准中失败（误报 21.5%），原因是跨序列合并时队伍混合比例的差异与胜负相关的状态混在一起。我们按事先写好的规则换成置换检验，并撤回了原 p 值。"));

// 7 结果
c.push(Hd("7  结果", HeadingLevel.HEADING_1));
c.push(Hd("7.1  主假设汇总", HeadingLevel.HEADING_2));
c.push(Tbl(["假设", "效应量", "95% 区间", "原始 p", "Holm p", "结论"], [
  ["H1 等收益", `β₁ = ${pp(H1.beta_pp)}`, `[${f(H1.ci95[0])}, ${f(H1.ci95[1])}]`, f(H1.p, 3), f(H1.p_holm, 3), "不拒绝；TOST ±5pp 成立"],
  ["H2 序列独立", `超额切换 ${pp(H2.effect_pp)}`, `[${f(H2.effect_ci[0])}, ${f(H2.effect_ci[1])}]`, f(H2.p, 3), f(H2.p_holm, 3), "校正后不拒绝"],
  ["H3 超额可预测性", `LLS = ${f(H3.LLS_pct, 3)}%`, `[${f(H3.ci_pct[0], 3)}, ${f(H3.ci_pct[1], 3)}]%`, f(H3.p, 3) + "（单侧）", f(H3.p_holm, 3), "不拒绝"]], [1.5, 1.8, 1.6, 1.1, 0.9, 2]));
c.push(...Img("summary/fig_overview.png", 6.4, "图 4  三个主假设一图总览"));
c.push(Hd("7.2  RQ0：各队伍有显著不同的站位风格", HeadingLevel.HEADING_2));
const tsh = JSON.parse(fs.readFileSync(R("summary/web_data.json"), "utf8")).teams.filter(t => t.ge50).sort((a, b) => b.share_B - a.share_B);
c.push(P(`CT 回合 ≥ 50 的 ${tsh.length} 支队伍中，B 侧重比例从 ${f(100 * tsh[tsh.length - 1].share_B, 0)}%（${tsh[tsh.length - 1].ct_slug}）到 ${f(100 * tsh[0].share_B, 0)}%（${tsh[0].ct_slug}）不等。随机截距 logistic 模型估计队伍间标准差 σ = ${f(K.RQ0.sigma_team)}（95% 区间 [${f(K.RQ0.sigma_ci[0])}, ${f(K.RQ0.sigma_ci[1])}]），似然比检验 p < 10⁻³⁰。队伍风格是真实存在的；但如 2.1 所述，风格本身是 minimax 允许的。`));
c.push(...Img("rq1/fig_rq0_forest.png", 6.3, "图 5  各队伍 B 侧重比例与 Wilson 95% 区间"));
c.push(Hd("7.3  RQ1：两种站位的胜率在实际意义上相等", HeadingLevel.HEADING_2));
c.push(...Img("rq1/fig_rq1_primary.png", 6.2, "图 6  RQ1 主结果：β₁ 点估计、90%（TOST）与 95% 区间，绿色为 ±5pp 等价带"));
c.push(P(`同一对局内控制装备、比分和加时后，B 侧重相对 A 侧重的 CT 胜率差 β₁ = **${pp(H1.beta_pp)}**，95% 区间 [${f(H1.ci95[0])}, ${f(H1.ci95[1])}]，p = ${f(H1.p, 3)}；按队伍做的 wild cluster bootstrap 给出 p = ${f(H1.wcb_p, 3)}。90% 区间 [${f(H1.ci90[0])}, ${f(H1.ci90[1])}] 完全落在 ±5pp 内，TOST p = ${H1.tost5_p.toExponential(1)}。按冻结的解读规则，这对应“H1 不拒绝且等价成立：与以回合胜负为收益的等收益一致”。`));
c.push(P("稳健性：15 种替代设定（不同站位时刻、只看 5 人存活、只看全起、只看常规时间、剔除 restart 地图、离散经济控制、不同聚类、按年份、条件 logistic）的 95% 区间全部包含 0 且落在 ±5pp 内；逐一剔除每支队伍，β₁ 在 [−0.11, 0.39]pp 之间。去掉对局固定效应后 β₁ = 0.33pp，说明本数据中的混杂很小。"));
c.push(Tbl(["设定", "β（pp）", "95% 区间", "p", "n"], K.RQ1_robustness.filter(r => r.ci95_lo != null && !String(r.spec).includes("留一")).map(r =>
  [r.spec, f(r.beta_pp), `[${f(r.ci95_lo)}, ${f(r.ci95_hi)}]`, r.p == null ? "—" : f(r.p, 3), Number(r.n).toLocaleString()]), [3.6, 0.9, 1.6, 0.8, 0.9]));
c.push(Hd("7.4  RQ2：控制经济后，站位基本前后独立", HeadingLevel.HEADING_2));
c.push(P(`观测切换率 ${f(100 * H2.switch_obs, 2)}%，在“同一经济档位内顺序可交换”的零假设下期望为 ${f(100 * H2.switch_null, 2)}%，差值 ${pp(H2.effect_pp)}（95% 区间 [${f(H2.effect_ci[0])}, ${f(H2.effect_ci[1])}]）。合并 runs 统计量 Z = ${f(H2.Z)}，分层置换 p = ${f(H2.p, 3)}（等尾版本 p = ${f(H2.p_eqtail, 3)}），**Holm 校正后 p = ${f(H2.p_holm, 3)}，不拒绝**。`));
c.push(P("这个微弱的“固守”信号不应被当作发现：它低于可检测阈值（约 ±1.6pp），且只在 10 秒标签下出现——改用 15 秒（Z = 0.00）、多数投票（Z = −0.27）或只看双方全起回合（p = 0.10）都会消失。经济分层几乎不改变结果，说明本数据中经济周期对序列相关的贡献很小。"));
c.push(...Img("rq2/fig_a_strat_null.png", 4.6, "图 7  分层置换零分布与观测 Z"));
c.push(Tbl(["设定", "Z", "分层置换 p", "超额切换（pp）", "95% 区间"], K.RQ2_robustness.map(r => [r.label, f(r.Z), f(r.p_perm_strat, 3), pp(r.effect_pp), `[${f(r.effect_pp_lo)}, ${f(r.effect_pp_hi)}]`]), [2.6, 0.9, 1.2, 1.4, 1.6]));
c.push(Hd("7.5  RQ3：没有可被利用的额外规律", HeadingLevel.HEADING_2));
const mm = K.RQ3_models.filter(r => r.cv === "map_10fold");
c.push(Tbl(["模型", "log-loss", "Brier", "AUC", "ECE"], mm.map(r => [r.model, f(r.logloss, 4), f(r.brier, 4), f(r.auc, 3), f(r.ece10, 3)]), [1, 1, 1, 1, 1]));
c.push(gap());
const cm = Object.fromEntries(K.RQ3_comparisons.filter(r => r.cv === "map_10fold").map(r => [r.comparison, r]));
c.push(P(`队伍习惯（M1 相对 M0，LLS = ${f(100 * cm["M1 vs M0"].LLS)}%）和当前状态与本场倾向（M2 相对 M1，${f(100 * cm["M2 vs M1"].LLS)}%）都显著提升预测，但这些都是 minimax 允许的信息。在 M2 之上再加入近期历史，LLS 只有 **${f(H3.LLS_pct, 3)}%**（95% 区间 [${f(H3.ci_pct[0], 3)}, ${f(H3.ci_pct[1], 3)}]%），单侧 p = ${f(H3.p, 3)}。区间很窄，说明即便存在超额可预测性，上限也只有约 0.1%。按“未见过的队伍”分组交叉验证，结论相同（p = ${f(MC3["team_10fold|M3 vs M2"].p_one_sided_boot, 2)}）；按年份做前瞻验证（用更早年份训练、预测下一年），LLS = ${f(100 * MC3["time_forward|M3 vs M2"].LLS, 3)}%，p = ${f(MC3["time_forward|M3 vs M2"].p_one_sided_boot, 2)}。按门槛规则，“意外度–胜负”分析（RQ3b）不可估计。`));
c.push(P("合理性检查：M0 的交叉验证 log-loss（0.67831）与全局比例的二项熵（0.67825）一致；所有折中训练集与测试集没有共享地图；“本场此前比例”只用更早的回合。"));
c.push(...Img("rq3/skill_scores.png", 6.2, "图 8  各模型的 log-loss 技能分与地图 bootstrap 区间"));

// 8 探索
c.push(Hd("8  探索性发现", HeadingLevel.HEADING_1));
c.push(Tbl(["分析", "结果", "解读"], [
  ["输后换站位（RQ2b，置换版）", `扣除零分布后 ${pp(K.RQ2b.delta_minus_perm_mean_pp)}，p = ${f(K.RQ2b.p_two_sided, 2)}`, "没有“输了就换”的证据"],
  ["复核 TAGNet 历史关联（RQ2e）", `不加控制 χ² = ${f(K.RQ2e.chi2, 1)}，V = ${f(K.RQ2e.V, 3)}；输后 B 侧重 ${f(100 * K.RQ2e.P_B_after_loss, 1)}% vs 赢后 ${f(100 * K.RQ2e.P_B_after_win, 1)}%。控制经济后 OR = ${f(K.RQ2e.OR_adj)} [${f(K.RQ2e.OR_ci[0])}, ${f(K.RQ2e.OR_ci[1])}]，p = ${f(K.RQ2e.p_adj)}`, "关联来自经济：输了之后没钱，站位随经济变化"],
  ["T 方是否利用可预测性（RQ4）", "T 选 A 点与 CT 的预测 B 概率无关（p = 0.41）；仅在下包回合中与 CT 实际站位相关：B 侧重时 59.4% 下包 A，A 侧重时 54.4%（p < 0.001）", "全回合 15 秒 T 意向中该差异消失（43.5% vs 43.7%，p = 0.66），反映下包选择（碰撞）偏差或 15 秒后临场轮转，而非事前预测"],
  ["分年份（RQ1d）", "2024：−0.50pp；2025：+1.04pp；2026：−0.47pp，均不显著", "结论跨游戏版本稳定"]], [2, 3.6, 2.6]));
c.push(gap());
c.push(...Img("summary/fig_rq2e_confounding.png", 6.3, "图 9  TAGNet 报告的历史关联：不加控制时显著，控制装备后消失"));
c.push(...Img("summary/fig_rq4_response.png", 6.3, "图 10  T 方的下包点与 CT 的预测站位无关，与实际站位相关"));
c.push(P("RQ2e 的意义在于方法：TAGNet 的防守聚类本身包含上一回合胜负等上下文变量，且没有控制经济，因此其“历史与防守相关”的结论不能解释为队伍对历史做出反应。用独立定义的站位和经济控制后，这个关联消失。"));

// 8.x 冻结后补充
c.push(Hd("8.1  冻结后补充分析（看过主结果之后追加，不改变主结论）", HeadingLevel.HEADING_2));
c.push(P("以下分析根据组内 review（GitHub issue #1–#4）在冻结后追加，全部记入偏离记录，不进入主假设族。详细数字见 results/supplementary/notes.md 与 results/multimap/notes.md。"));
const mmRow = n => MM.find(r => r.map === n);
c.push(Tbl(["地图", "RQ1 胜率差（pp）", "TOST ±5pp", "RQ2 Z（中心化 Holm p）", "RQ3 LLS（Holm p）"], ["Dust2", "Mirage", "Inferno", "Ancient", "Anubis"].map(n => { const r = mmRow(n);
  return [`${n}（${Number(r.rounds).toLocaleString()} 回合）`, `${pp(r.H1_beta_pp)} [${f(r.H1_ci_lo)}, ${f(r.H1_ci_hi)}]`, r.H1_tost5_equiv === "True" || r.H1_tost5_equiv === true ? "等价" : "否",
    `${f(r.H2_Z)}（${f(r.H2_holm_centered, 3)}）`, `${f(r.LLS_M3vM2_pct, 2)}%（${f(r.H3_p_holm, 3)}）`]; }), [2, 2.2, 1, 1.8, 1.8]));
c.push(gap());
c.push(B(`**跨地图复现（5 张主流水平图，共 71,169 回合）：**客观地图纳入规则（合法地图 ≥ 400、水平双包点、10s vs 15s κ ≥ 0.60）选出 Dust2、Mirage、Inferno、Ancient、Anubis（排除垂直双层的 Nuke）。5 张图的等收益全部成立（TOST ±5pp 全通过）。Inferno、Ancient、Anubis 的 H3 被拒绝（LLS 0.20–0.28%），Ancient 与 Anubis 的 RQ2 亦显著，但 3 张触发 RQ3b 门槛的地图上“出乎意料”的站位均不带来胜率（p = ${f(mmRow("Inferno").RQ3b_p, 2)} / ${f(mmRow("Ancient").RQ3b_p, 2)} / ${f(mmRow("Anubis").RQ3b_p, 2)}）——有轻微惯性，但零胜率可利用性。`));
const bw = BAY.find(r => r.prior === "weak" && r.method === "NUTS"), bv = BAY.find(r => String(r.method).startsWith("Mean-field"));
c.push(B(`**贝叶斯补充：**对局与战队随机截距 + 全 Mundlak 项的层级 logistic，Δ = ${pp(bw.delta_mean_pp)}（95% 可信区间 [${f(bw.cri95_lo_pp)}, ${f(bw.cri95_hi_pp)}]），P(|Δ| < 5pp) > 0.999，P(|Δ| < 2pp) = ${f(bw.P_abs_lt_2pp, 3)}，对先验不敏感。NUTS、Laplace 与平均场 VI 的对比显示 VI 把后验标准差低估约 ${f(100 * (1 - bv.delta_sd_pp / bw.delta_sd_pp), 0)}%。一阶 Markov 模型的状态依赖 β（置换校正 + SE 传播后）为 ${f(MK.beta_adj_mean, 3)} [${f(MK.beta_adj_cri95[0], 3)}, ${f(MK.beta_adj_cri95[1], 3)}]，与频率 RQ2 一致。`));
c.push(B("**空间 GMM 与 4 时点 HMM：**在五区域整数计数上 5D GMM 发生单形退化坍缩（κ = −0.02）；改用连续空间 2D B-邻近度 GMM（κ = 0.612）与 4 时点高斯 HMM（5–20s，κ = 0.589）后，在边界回合恢复出平滑后验概率，同时确认等收益 TOST 全部成立，且 RQ2 固守信号在时空表征下消失（p = 0.19 / 0.35）。"));
c.push(B("**全回合 15s T 意向 2×2 博弈与 MR12 Bellman MDP：**下包条件矩阵（n = 8,069）存在碰撞选择偏倚；全回合 15s T 进攻意向（n = 14,842，对下包点 AUC = 0.728）消除了偏倚，交互不显著（p = 0.66），T 方向不随 CT 站位变化（43.5% vs 43.7%）。9 状态 MR12 有限时域 Bellman 动态收益（γ = 0.8/0.9/1.0）全部通过 TOST ±5pp，净存活保枪装备差 +$4（p = 0.985）。"));
c.push(...Img("multimap/fig_multimap.png", 6.3, "图 11  五张主流地图分别分析的结果（95% 区间）"));
c.push(...Img("supplementary/bayes/fig_bayes.png", 6.3, "图 12  贝叶斯补充：Δ 的后验与 ROPE、推断方法对比、Markov 状态依赖、RQ2b 层级收缩"));
c.push(...Img("summary/fig_triangulation.png", 6.3, "图 13  旗舰综合图：因果 DAG、信息时间线与多方法 / 五图等收益三角验证"));

// 9 讨论
c.push(Hd("9  讨论", HeadingLevel.HEADING_1));
c.push(P("**与体育文献对比。**网球与点球研究普遍支持等收益，但发现序列上切换过多；NFL 与 MLB 则显示显著的负序列相关。职业 CS2 防守方在等收益上与这些研究一致，在序列上甚至更接近独立——没有发现过度轮换，只有一个统计上脆弱、实际意义可以忽略的轻微固守信号。一个可能的解释是 CS2 战队由教练和分析师赛前准备站位轮换，降低了个人决策中常见的“刻意交替”偏差。"));
c.push(P("**“有风格”与“可被利用”不同。**RQ0 显示队伍间差异显著，RQ3 也显示队伍习惯能提升预测。但均衡理论只要求各选项无差异，并不要求每队都 50:50。因此赛前研究某队的站位比例可以帮助理解对手，却不能直接转化为胜率优势；我们的 RQ1 与 RQ4 结果都与这一点相符。"));
c.push(P("**方法上的启示。**大样本下，仅看 p 值容易把很小的效应当成发现（RQ2e 的不加控制卡方 p < 10⁻¹²）。本项目坚持同时报告效应量、等价带和稳健性，并用仿真确认每个检验的误报率，这些做法改变了两个结论的解读（RQ2b、RQ2e）。"));

// 10 局限
c.push(Hd("10  局限", HeadingLevel.HEADING_1));
[
  "收益只用回合胜负近似；保枪与存活人数对后续经济的影响未计入。",
  "10 秒站位是实际部署，不等于赛前计划；可能包含对 T 方早期动向的反应。",
  "主分析只用 Dust2、S 级赛事、2024–2026 年；Mirage、Inferno、Ancient 与 Anubis 的复现是冻结后补充，其站位定义是客观规则下确定的。",
  "观察性数据，所有结论都是关联，不能证明意图。",
  "“不可预测”只针对我们构造的信息；对手可能掌握更多（赛前研究、语音信息）。",
  "T 方进攻点只在下包回合可观测（54.3%），RQ4 存在选择偏差（补充全回合 15s T 意向已消除该偏倚）。",
  "一处评估决定（站位标签 κ 规则的适用）是在看到结果后做出的，已披露；两种处理下结论相同。人工核验尚待完成。",
].forEach(t => c.push(B(t)));

// 11 结论
c.push(Hd("11  结论", HeadingLevel.HEADING_1));
c.push(P(`在 ${M.maps} 张 S 级 Dust2 地图、${M.rounds.toLocaleString()} 个回合上，职业 CT 的站位选择与 minimax 的两个核心预测一致：两种站位的胜率差在 ±1.5 个百分点以内，控制经济后站位基本前后独立，近期历史不提供可被利用的额外信息。各队伍有显著不同的风格，但这种风格是均衡允许的。附带地，我们发现 TAGNet 报告的历史关联源于经济混杂，并修复了公开数据中的下包点错误。整个分析经过预注册、仿真校准和一键复现，否定结果与肯定结果同等呈现。`));
c.push(P("**未来工作：**利用 T 方位置推断未下包回合的进攻方向，估计完整的 CT × T 收益矩阵；为 Mirage、Inferno 的站位标签做人工核验，并解释 Inferno 上的超额可预测性从何而来。"));

// 参考文献
c.push(Hd("参考文献", HeadingLevel.HEADING_1));
[
  "Walker, M., & Wooders, J. (2001). Minimax play at Wimbledon. American Economic Review, 91(5), 1521–1538.",
  "Palacios-Huerta, I. (2003). Professionals play minimax. Review of Economic Studies, 70(2), 395–415.",
  "Chiappori, P.-A., Levitt, S., & Groseclose, T. (2002). Testing mixed-strategy equilibria when players are heterogeneous: The case of penalty kicks in soccer. American Economic Review, 92(4), 1138–1151.",
  "Hsu, S.-H., Huang, C.-Y., & Tang, C.-T. (2007). Minimax play at Wimbledon: Comment. American Economic Review, 97(1), 517–523.",
  "Kovash, K., & Levitt, S. D. (2009). Professionals do not play minimax: Evidence from Major League Baseball and the National Football League. NBER Working Paper 15347.",
  "Zhang, X., et al. (2026). TAGNet: Temporal attention graph network for defensive tactical pattern recognition in professional Counter-Strike 2. IEEE Transactions on Games. DOI 10.1109/TG.2026.3745970.",
  "zhangx1ang (2026). CS2 S-Tier Demos (Parquet). Kaggle datasets; mirror: github.com/weyoung-open-lab/cs2-s-tier-demos.",
  "Parshakov, P. (2026). What a shorter contest really costs: Serial dependence, effective trials, and evidence from a rule change in professional esports. arXiv:2610.05251.",
  "Cameron, A. C., Gelbach, J. B., & Miller, D. L. (2008). Bootstrap-based improvements for inference with clustered errors. Review of Economics and Statistics, 90(3), 414–427.",
  "Schuirmann, D. J. (1987). A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. Journal of Pharmacokinetics and Biopharmaceutics, 15(6), 657–680.",
  "Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics, 6(2), 65–70.",
  "Wald, A., & Wolfowitz, J. (1940). On a test whether two samples are from the same population. Annals of Mathematical Statistics, 11(2), 147–162.",
  "Mantel, N., & Haenszel, W. (1959). Statistical aspects of the analysis of data from retrospective studies of disease. Journal of the National Cancer Institute, 22(4), 719–748.",
].forEach(t => c.push(new Paragraph({ children: runs(t, { size: 19 }), spacing: { after: 80 }, indent: { left: 360, hanging: 360 } })));

// 附录
c.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, children: [new TextRun({ text: "附录 A  偏离记录摘要", font: FONT })] }));
c.push(P(`冻结后共记录 ${NDEV} 条偏离（全文见 results/deviations.md），没有一条改变主结论。最重要的几条：`));
c.push(Tbl(["偏离", "原因", "影响"], [
  ["RQ2b 改用置换检验，撤回预注册 bootstrap 的 p 值", "预注册方法在校准中误报 21.5%", "探索性，不影响主假设族"],
  ["H2 双侧 p 采用 |Z| 版本（0.042），等尾版本为 0.054", "计划只写“双侧”未规定形式", "两种版本 Holm 校正后都不显著"],
  ["站位主定义保留 S_10（S_20 的 κ = 0.495 未达标）", "规则有歧义；决定在看到结果后做出，已披露", "改用多数投票定义，结论不变"],
  ["RQ1 剔除 17 个只有一个回合的对局单元；t 分布 df = min(G) − 1", "组内变换后无信息；保守推断", "无"],
  ["战队同队异名归一化（72 → 69 队，df 71 → 68）", "上游 slug 不一致导致队伍数虚高、跨折泄漏", "β 不变，区间与 p 只在小数位变化"],
  ["冻结后补充：跨地图、贝叶斯、无监督站位、2×2 矩阵", "组内 review（GitHub issue #1–#4）", "不进入主假设族；主结论不变"]], [3, 3, 2]));
c.push(Hd("附录 B  复现方式与文件", HeadingLevel.HEADING_1));
c.push(P("python3 analysis/run_all.py --check  （约 2 分钟，重跑全部主分析、汇总与网页，并与参考数字比对；加 --supp 另外运行冻结后补充分析，加 --full 另外重跑约 1 小时的校准仿真）"));
c.push(Tbl(["位置", "内容"], [
  ["analysis/data.py", "共享数据模块：样本规则、站位标签、序列、协变量"],
  ["analysis/rq1_equal_payoff.py · rq2_serial.py · rq2b_permutation.py · rq3_predict.py", "各研究问题的分析"],
  ["analysis/sup_multimap.py · sup_bayes.py · sup_skm.py · sup_payoff2x2.py", "冻结后补充分析"],
  ["analysis/sim_harness.py · e1_label_validity.py", "检验校准与标签有效性"],
  ["analysis/make_summary.py · build_web.py · build_report.js", "汇总数字、补充图、网页、本报告"],
  ["results/", "全部结果表、图、各部分 notes.md、deviations.md"],
  ["web/index.html", "交互网页（macOS 双击 web/启动网页.command，Windows 双击 web/启动网页.bat）"],
  ["项目文档/", "研究设计文档 00–07 与冻结记录"]], [3.5, 4]));

c.push(Hd("附录 C  幻灯片与视频素材对照", HeadingLevel.HEADING_1));
c.push(P("22 页主汇报幻灯片（外加 3 页 Q&A 备份页）、4 人分段讲解（每人约 4.2–4.5 分钟，合计约 17.3 分钟，讲解时出镜）。“讲稿要点”可直接改写成台词。"));
c.push(Tbl(["页", "标题（结论句）", "素材", "讲稿要点", "时长"], [
  ["1", "Do Professional CS2 Defenders Play Minimax?", "封面 + Dust2 雷达", "题目、组员（team.json）、课程与问题引入（MA Hengchao）", "0:46"],
  ["2", "Every round, CTs must guess: stack A or stack B?", "图 2（放大左图）", "点球类比 → 10 秒 CT 站 A 还是站 B（MA Hengchao）", "0:48"],
  ["3", "Minimax predicts equal payoffs and independence", "2×2 收益矩阵 + 第 2 节", "2×2 阶段博弈无差异条件、体育文献；p_c 反映点位实力非违背、经济控制（MA Hengchao）", "0:58"],
  ["4", "Three research questions, pre-registered before outcomes", "1.2 表", "RQ1–RQ3 与 RQ0/RQ4；SHA-256 冻结预注册（MA Hengchao）", "0:48"],
  ["5", `${M.rounds.toLocaleString()} rounds across ${M.maps} maps and ${M.events} S-tier events`, "3.1–3.4、图 1", "数据来源、每步剔除计数（−1/−6/−19/−1,524）、沿用与原创划分（MA Hengchao）", "0:51"],
  ["6", "Two data bugs fixed and label verified before testing", "3.3 节", "bomb_site 异常（8,540/8,547）用 round_bomb 修复；72→69 队名合并；99.0% 一致率（RUI Haojun）", "1:02"],
  ["7", "Setup label: ≥ 2 CTs in the B zone at 10 s", "图 2、第 4 节表", "10 秒定义与 10/15/20 s κ；盲评 60 图进展/人工 κ 状态（RUI Haojun）", "1:05"],
  ["8", "Each question gets a test built for CS2", "第 5 节", "RQ1 FE-LPM + 双向聚类 + TOST；RQ2 经济分层置换；RQ3 分组 CV（M0–M3）（RUI Haojun）", "1:06"],
  ["9", "Every reported test keeps ~5% false positives in simulation", "第 6 节表、图 3", "真实结构仿真第一类错误；反面失效对照；RQ2b 更换；80% 功效 2.5 pp（RUI Haojun）", "1:06"],
  ["10", "Teams have distinct styles, which minimax allows", "图 5；网页森林图", "41 支 ≥50 回合队伍 B 侧重 19–57%（σ=0.28），minimax 允许风格差异（HUANG Junzhe）", "0:41"],
  ["11", `RQ1: Both setups win equally often (gap ${pp(H1.beta_pp)})`, "图 6、7.3 表", "95% CI [−1.18, +1.43] pp，TOST p=1.0×10⁻¹⁰；SESOI ±5 pp≈0.6 回合（HUANG Junzhe）", "0:48"],
  ["12", `RQ1 holds across all ${K.RQ1_robustness.length - 1} robustness checks`, "图 7.3 稳健性森林图", "全部 16 项稳健性（含 3 项推断设定）与留一队伍均落在 ±5 pp 内（HUANG Junzhe）", "0:35"],
  ["13", "RQ2: Conditional on economy, setups are nearly independent", "图 7、7.4 表", "−0.72 pp、Holm p=0.12（OT 切分与中心化 p 一致），15 s/多数投票/全起消失（HUANG Junzhe）", "0:42"],
  ["14", `RQ3: Recent history adds ≤ ${f(H3.ci_pct[1], 2)}% predictive skill`, "图 8、7.5 表", "队伍与状态基线有效（~1.7%），近期历史仅增 0.031%（p_H=0.43）（HUANG Junzhe）", "0:30"],
  ["15", "TAGNet's 'history effect' disappears after economy controls", "图 9", "原始 χ²=53.6，控制装备后 OR=1.03 (p=0.57) 消失（非因果）（HUANG Junzhe）", "0:31"],
  ["16", "Terrorists do not exploit predictable CT setups", "图 10", "M3 斜率 p=0.41；下包 54.4%→59.4% 在全回合 15 s T 意向（43.5% vs 43.7%, p=0.66）消失（HUANG Junzhe）", "0:38"],
  ["17", "Latent GMM/HMM and Bayesian posteriors confirm equivalence", "Stat-ML 汇总图 1", "2D GMM/4 时点 HMM 保持等价且 RQ2 消失；Bayes NUTS P(|Δ|<2pp)=98.8%、ADVI 低估 26%（WU Zhentao）", "0:47"],
  ["18", "All-round 15 s 2×2 game and Bellman MDP rule out dynamic gaps", "Stat-ML 汇总图 2", "全回合 15 s 消除碰撞偏倚（43.5% vs 43.7%, p=0.66）；Bellman U_t −0.29 pp, TOST（WU Zhentao）", "0:44"],
  ["19", "Across 5 horizontal maps (71,169 rounds), payoffs stay equal", "图 11", "5/5 图通过 TOST；明确说明 Mirage CI [+0.13, +3.52] 经 Holm 校正不显著且在 ±5 pp 内（WU Zhentao）", "0:48"],
  ["20", "No detectable departure from tested minimax predictions", "图 4（深色结论页）", "RQ1–RQ3 汇总；M3−M2 对博弈 AI 可利用性上界与 Bellman MDP 含义；TAGNet 控制（WU Zhentao）", "1:04"],
  ["21", "Limitations and future work", "第 10–11 节", "10 s 实现部署、S_10 事后保留、冻结后探索边界、人工 κ 进度（WU Zhentao）", "0:47"],
  ["22", "References", "参考文献", "博弈论、CS2/TAGNet 与核心统计学方法文献（Cameron/Schuirmann/Holm/Wald/MH）（WU Zhentao）", "0:10"],
  ["23–25", "Backup A–C: GMM/HMM · Bayes NUTS/Markov · 2×2 & Bellman", "补充诊断图", "Q&A 备份页（不计入 17.3 分钟主讲）", "0:00"]], [0.5, 2.7, 1.7, 3.3, 0.6]));
c.push(gap());
c.push(P("**可能被问到的问题：**为什么 10 秒的站位能代表选择？（跨管线 99%、κ、承认是实际部署）· 样本这么大，显著就有意义吗？（等价带与效应量）· 为什么不用回合级置换？（破坏比赛与时间结构，校准显示会误报）· 为什么 M2 是正确基线？（均衡中知道混合比例无法获利）· 和 TAGNet 有什么不同？（假设检验 vs 模式发现；独立结果变量；经济控制）"));

// ---------------------------------------------------------------- 文档
const doc = new Document({
  creator: "ARIN7101 Group", title: "职业 CS2 防守方是否在最优随机化？",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 32, bold: true, color: "1B2533" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1F4E79" }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 420, hanging: 280 } } } }] }] },
  sections: [{
    properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18, color: "5D6B7E" })] })] }) },
    children: c,
  }],
});
const out = path.join(ROOT, "项目报告");
fs.mkdirSync(out, { recursive: true });
Packer.toBuffer(doc).then(b => { fs.writeFileSync(path.join(out, "项目报告.docx"), b); console.log("written", b.length); });
