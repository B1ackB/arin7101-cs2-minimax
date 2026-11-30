// build_slides.js — English slide deck for the ARIN 7101 final presentation
// Numbers are read dynamically from results/ and 汇报幻灯片/team.json so the deck stays in sync.
// Run:  node analysis/build_slides.js   →  汇报幻灯片/CS2_Minimax_Slides.pptx
const fs = require("fs"), path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const R = p => path.join(ROOT, "results", p);
const K = JSON.parse(fs.readFileSync(R("summary/key_numbers.json"), "utf8"));
const H1 = K.H1, H2 = K.H2, H3 = K.H3, M = K.main;
const TEAM = JSON.parse(fs.readFileSync(path.join(ROOT, "汇报幻灯片/team.json"), "utf8"));

const f = (x, d = 2) => Number(x).toFixed(d);
const pp = x => (x > 0 ? "+" : "") + f(x) + " pp";
const pct = (x, d = 1) => f(100 * x, d) + "%";
const splitCsv = l => {
  const o = []; let c = "", q = false;
  for (const ch of l) {
    if (ch === '"') q = !q;
    else if (ch === "," && !q) { o.push(c); c = ""; }
    else c += ch;
  }
  o.push(c);
  return o;
};
const csv = rel => {
  const L = fs.readFileSync(R(rel), "utf8").trim().split(/\r?\n/), h = splitCsv(L[0]);
  return L.slice(1).map(l => Object.fromEntries(splitCsv(l).map((v, i) => [h[i], isNaN(+v) || v === "" ? v : +v])));
};
const json = rel => JSON.parse(fs.readFileSync(R(rel), "utf8"));

// Dynamic supplementary & reference results
const MM_LIST = csv("multimap/multimap_summary.csv");
const MM = Object.fromEntries(MM_LIST.map(r => [r.map, r]));
const MM_ROUNDS = MM_LIST.reduce((acc, r) => acc + Number(r.rounds), 0);
const MM_MAPS = MM_LIST.reduce((acc, r) => acc + Number(r.maps), 0);

const RQ0_SHARES = csv("rq1/rq0_team_shares.csv").filter(r => String(r.ge50).toLowerCase() === "true");
const RQ0_MIN = Math.min(...RQ0_SHARES.map(r => Number(r.share_B)));
const RQ0_MAX = Math.max(...RQ0_SHARES.map(r => Number(r.share_B)));

const SKM_AGR = Object.fromEntries(csv("supplementary/skm/skm_agreement.csv").filter(r => r.vs === "S_10").map(r => [r.label, r]));
const SKM_RQ1 = Object.fromEntries(csv("supplementary/skm/skm_rq1.csv").map(r => [r.S, r]));
const SKM_RQ2 = Object.fromEntries(csv("supplementary/skm/skm_rq2.csv").map(r => [r.label, r]));

const BAY = csv("supplementary/bayes/rq1_bayes.csv");
const bN = BAY.find(r => r.prior === "weak" && r.method === "NUTS");
const bL = BAY.find(r => r.prior === "weak" && String(r.method).startsWith("Laplace"));
const bV = BAY.find(r => String(r.method).startsWith("Mean-field"));
const BAY_MK = json("supplementary/bayes/rq2_markov.json");

const P2X2 = json("supplementary/payoff2x2/minimax_2x2.json");
const WH_TESTS = Object.fromEntries(csv("supplementary/payoff2x2/within_half_tests.csv").map(r => [r.spec, r]));
const BELL_ROWS = csv("supplementary/payoff2x2/bellman_rq1.csv");
const BELL_9 = BELL_ROWS.find(r => r.metric === "U_fh_g0.9");
const BELL_MDP = json("supplementary/payoff2x2/bellman_mdp.json");

const MC = Object.fromEntries(K.RQ3_comparisons.map(r => [r.cv + "|" + r.comparison, r]));
const KAP = Object.fromEntries(K.E1_kappa.map(r => [r.comparison, r]));
const kRow = (lab, key) => {
  const r = Object.values(KAP).find(x => x.comparison.startsWith(key));
  return [lab, r ? f(100 * r.agreement, 1) + "%" : "—", r && r.kappa != null ? f(r.kappa, 2) : "—"];
};

// Check rating_sheet.csv completion status (never fabricate κ)
const ratingRows = fs.readFileSync(R("e1/rating_sheet.csv"), "utf8").trim().split(/\r?\n/).slice(1);
const ratedCount = ratingRows.filter(l => {
  const cols = splitCsv(l);
  return (cols[1] || "").trim() !== "" && (cols[2] || "").trim() !== "";
}).length;
const humanCheckText = ratedCount === ratingRows.length && ratedCount > 0
  ? `Blinded human κ check completed (${ratedCount}/${ratingRows.length} maps rated)`
  : `Blinded human κ check: in progress (${ratedCount}/${ratingRows.length} maps rated)`;

const THEME = {
  name: "CS2 Minimax", headFontFace: "Arial", bodyFontFace: "Calibri",
  colors: {
    dk1: "16202B", lt1: "FFFFFF", dk2: "2B3846", lt2: "EEF1F4",
    accent1: "2D68B0", accent2: "C93A55", accent3: "D99A1C", accent4: "2E7D4F", accent5: "5A6877", accent6: "9AA5B1",
    hlink: "2D68B0", folHlink: "5A6877"
  },
};
const HEX = { ink: "16202B", mute: "5A6877", B: "2D68B0", A: "C93A55", T: "D99A1C", ok: "2E7D4F", tint: "EEF1F4", line: "CDD5DE", warm: "FBF3E2" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Do Professional CS2 Defenders Play Minimax?";
pres.author = TEAM.members.join(", ");
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "DARK", background: { color: HEX.ink },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 1.55, w: 7.45, h: 2.3, fontSize: 40, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.05, w: 7.45, h: 2.6, fontSize: 17, color: "C9D2DC", valign: "top", align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.55, y: 0.30, w: 12.2, h: 0.82, fontSize: 28, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "ARIN 7101 · CS2 minimax", options: { x: 0.55, y: 7.08, w: 5.5, h: 0.28, fontSize: 10, color: HEX.mute, margin: 0 } } },
  ],
  slideNumber: { x: 12.35, y: 7.05, w: 0.45, h: 0.3, fontSize: 10, color: HEX.mute, align: "right" },
});

// ---------------------------------------------------------------- helpers
function pngSize(file) { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }
function img(s, rel, x, y, w, h, align = "center") {
  const file = R(rel), [iw, ih] = pngSize(file);
  const k = Math.min(w / iw, h / ih), W = iw * k, H = ih * k;
  const X = align === "left" ? x : x + (w - W) / 2;
  s.addImage({ path: file, x: X, y: y + (h - H) / 2, w: W, h: H, altText: rel });
}
const tb = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, fontFace: "Calibri", color: HEX.ink, valign: "top", ...o });
function card(s, x, y, w, h, fill = HEX.tint) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12 });
}
function stat(s, x, y, w, big, label, color = HEX.ink) {
  tb(s, big, { x, y, w, h: 0.72, fontSize: 36, bold: true, color, fontFace: "Arial" });
  tb(s, label, { x, y: y + 0.72, w, h: 0.62, fontSize: 15, color: HEX.mute });
}
function bullets(s, items, o) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 7 } })),
    { isTextBox: true, margin: 0, fontFace: "Calibri", fontSize: 16, color: HEX.ink, valign: "top", ...o });
}
function speakerTag(s, speaker, dark = false) {
  tb(s, `Speaker: ${speaker}`, {
    x: 8.6, y: 7.00, w: 3.6, h: 0.34, fontSize: 14, bold: true,
    color: dark ? "9AA5B1" : HEX.mute, align: "right", valign: "middle"
  });
}
function content(title, sec, speaker) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
  s.addText(title, { placeholder: "title" });
  if (speaker) speakerTag(s, speaker, false);
  return s;
}
function dot(s, x, y, color) { s.addShape(pres.shapes.OVAL, { x, y, w: 0.22, h: 0.22, fill: { color }, line: { color } }); }
function notes(s, speaker, text) {
  s.addNotes(`[Speaker: ${speaker}] ${text}`);
}

// ================================================================
// SPEAKER 1: MA Hengchao (Slides 1–5)
// ================================================================
const S1 = "MA Hengchao";

// 1 Title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Introduction" });
s.addText("Do Professional CS2 Defenders Play Minimax?", { placeholder: "title" });
const teamLines = [
  { text: "Testing equal payoffs, serial independence and exploitability of CT setups", options: { breakLine: true, fontSize: 18, paraSpaceAfter: 16 } },
  { text: "ARIN 7101 Statistics in Artificial Intelligence · HKU · Dec 2026", options: { breakLine: true, fontSize: 15, color: "AEB9C6", paraSpaceAfter: 6 } },
];
if (TEAM.group_id && String(TEAM.group_id).trim() !== "") {
  teamLines.push({ text: `Group ${TEAM.group_id} · ${TEAM.members.join(" · ")}`, options: { fontSize: 15, color: "FFFFFF" } });
} else {
  teamLines.push({ text: TEAM.members.join(" · "), options: { fontSize: 15, color: "FFFFFF" } });
}
s.addText(teamLines, { placeholder: "body" });
s.addImage({ path: path.join(ROOT, "assets/radar/de_dust2.png"), x: 8.55, y: 1.15, w: 4.3, h: 4.3, altText: "Dust2 overview" });
tb(s, `Dust2 overview · ${M.maps} professional maps`, { x: 8.55, y: 5.58, w: 4.3, h: 0.35, fontSize: 14, color: "9AA5B1", align: "center" });
speakerTag(s, S1, true);
notes(s, S1,
  "Hello everyone, we are MA Hengchao, RUI Haojun, HUANG Junzhe, and WU Zhentao, presenting our ARIN 7101 project: Do Professional CS2 Defenders Play Minimax? In high-stakes tactical esports, defenders must divide five players across two bomb sites before knowing where the attackers will strike. Whenever a defense falls into predictable habits, sharp opponents can read and exploit those tendencies. In this presentation, we test whether top professional Counter-Strike 2 teams randomize their defensive setups in line with game-theoretic equilibrium, across 763 Dust2 maps and four additional maps. Next, let us ground the strategic dilemma with a familiar sports analogy."
);

// 2 Hook
s = content("Every round, CTs must guess: stack A or stack B?", "Introduction", S1);
img(s, "summary/fig_setup_examples.png", 0.55, 1.30, 8.2, 5.45, "left");
card(s, 9.05, 1.45, 3.75, 5.15);
tb(s, "Like a penalty kick", { x: 9.3, y: 1.72, w: 3.3, h: 0.45, fontSize: 20, bold: true, fontFace: "Arial" });
bullets(s, [
  "Keepers dive before seeing the shot",
  "CTs place 5 defenders before T attack",
  "Wrong read → outnumbered on site",
  "B-heavy = ≥ 2 CTs near B at 10 s"
], { x: 9.3, y: 2.35, w: 3.3, h: 3.9, fontSize: 16 });
notes(s, S1,
  "Think of a soccer penalty kick: the goalkeeper must commit left or right before the ball is struck. On Dust2, the defending Counter-Terrorists face the exact same simultaneous game, splitting five players between site A and site B before seeing where the Terrorists commit. These official Dust2 radar snapshots are taken 10 seconds after freeze time ends. On the left, at most one CT guards the B zone, which we label A-heavy; on the right, two or more CTs hold the B zone, which we label B-heavy. Guessing wrong leaves defenders outnumbered on a retake. Let us see what minimax theory predicts for this choice."
);

// 3 Theory
s = content("Minimax makes two testable predictions", "Introduction", S1);
const th = [
  ["1", "Equal payoffs", "Used setups must win equally often.", HEX.B],
  ["2", "Serial independence", "Given state, choices ignore past rounds.", HEX.A]
];
th.forEach(([n, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.45, 3.9, 2.85);
  s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: 1.75, w: 0.58, h: 0.58, fill: { color: col }, line: { color: col } });
  tb(s, n, { x: x + 0.3, y: 1.75, w: 0.58, h: 0.58, fontSize: 22, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: "Arial" });
  tb(s, h, { x: x + 1.02, y: 1.80, w: 2.7, h: 0.48, fontSize: 20, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 2.55, w: 3.3, h: 1.5, fontSize: 16 });
});
tb(s, "Sport benchmarks", { x: 8.95, y: 1.45, w: 3.85, h: 0.4, fontSize: 19, bold: true, fontFace: "Arial" });
bullets(s, [
  "Tennis (2001): equal payoffs, over-switching",
  "Penalties (2003): near minimax",
  "NFL/MLB (2009): negative serial corr."
], { x: 8.95, y: 1.98, w: 3.85, h: 2.4, fontSize: 16 });
card(s, 0.55, 4.65, 12.25, 2.05, HEX.warm);
tb(s, "CS2 adaptations", { x: 0.8, y: 4.82, w: 6.5, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  "Team styles → compare within match half; baseline allows team mix",
  "Economy carryover (lose → eco → buy) → condition serial tests on equipment"
], { x: 0.8, y: 5.30, w: 11.75, h: 1.3, fontSize: 16 });
notes(s, S1,
  "Mixed-strategy equilibrium, or minimax play, yields two clean, testable predictions. First, equal payoffs: any setup a team uses regularly must win at the exact same rate, otherwise the team should shift toward the stronger setup. Second, serial independence: conditional on the current round state, today's setup cannot depend on recent rounds, or opponents can predict and counter it. Classic empirical studies—Walker and Wooders on Wimbledon serves, Palacios-Huerta on soccer penalties, and Kovash and Levitt on NFL and MLB play-calling—tested these exact two predictions. Adapting this framework to CS2 requires two statistical adjustments: because teams have distinct strategic styles, we compare payoffs within the same match half; and because round money carries over across rounds, serial tests must condition on equipment. Next, we formalize our research questions."
);

// 4 RQs & pre-registration
s = content("Three research questions, pre-registered before outcomes", "Introduction", S1);
const rq = [
  ["RQ1", "Equal payoffs", "Within match half, do A- and B-heavy win equally?", HEX.B],
  ["RQ2", "Independence", "Given economy, are setups independent?", HEX.A],
  ["RQ3", "Exploitability", "Beyond team mix & state, does history predict?", HEX.T]
];
rq.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.50, 3.9, 3.35);
  tb(s, k, { x: x + 0.3, y: 1.75, w: 3.3, h: 0.65, fontSize: 34, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.3, y: 2.48, w: 3.3, h: 0.48, fontSize: 20, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 3.08, w: 3.3, h: 1.6, fontSize: 16 });
});
card(s, 0.55, 5.15, 12.25, 1.55);
bullets(s, [
  "Also: RQ0 (team style diversity) · RQ4 (do Terrorists exploit predictable CTs?)",
  "Pre-registered: plan frozen with SHA-256 before inspecting setup × outcome"
], { x: 0.8, y: 5.38, w: 11.75, h: 1.15, fontSize: 16 });
notes(s, S1,
  "We map those theoretical predictions directly onto three primary research questions. RQ1 tests whether A-heavy and B-heavy setups win equally often within a match half. RQ2 tests whether consecutive setups switch at the random rate once we control for the round economy. RQ3 asks a predictive question: beyond a team's equilibrium mix and current game state, does recent history improve out-of-sample setup prediction? We also analyze RQ0 on between-team style diversity and exploratory RQ4 on whether Terrorists actually exploit predictable tendencies. Crucially, to guard against p-hacking or cherry-picking, we froze our entire analysis plan with a cryptographic SHA-256 checksum before inspecting any setup-by-outcome result. Now let us review the dataset and academic attribution."
);

// 5 Data & attribution
pres.addSection({ title: "Data & measurement" });
s = content(`${M.rounds.toLocaleString()} rounds across ${M.maps} maps and ${M.events} S-tier events`, "Data & measurement", S1);
[
  [M.maps.toLocaleString(), "Dust2 maps (2024–2026)"],
  [M.rounds.toLocaleString(), "CT rounds (main sample)"],
  [String(M.teams), "CT teams (alias-merged)"],
  [M.seq.toLocaleString(), "consecutive sequences"]
].forEach(([b, l], i) => stat(s, 0.55 + i * 3.1, 1.38, 2.9, b, l, i === 1 ? HEX.B : HEX.ink));
img(s, "summary/fig_sample_flow.png", 0.55, 2.95, 7.6, 3.05, "left");
card(s, 8.45, 2.95, 4.35, 3.75);
tb(s, "External vs. Original", { x: 8.70, y: 3.18, w: 3.9, h: 0.42, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  "External: cs2-s-tier-demos (zhangx1ang 2026), TAGNet area map, Awpy radar",
  "Original: setup label, bug fixes, tests, calibration, ML & Bayes extensions"
], { x: 8.70, y: 3.72, w: 3.9, h: 2.8, fontSize: 15 });
tb(s, "Filter: legal score · 10 s positions · ≥ 4 CTs · drop pistols", { x: 0.55, y: 6.18, w: 7.6, h: 0.5, fontSize: 14, color: HEX.mute });
notes(s, S1,
  `Our primary dataset comes from the public cs2-s-tier-demos clean-v1 release covering 54 top-tier tournaments from 2024 through 2026. Starting from ${K.sample_flow.S1_all.toLocaleString()} Dust2 rounds, dropping one map with an illegal score, six rounds missing 10-second positions, nineteen rounds with fewer than four CTs alive, and pistol rounds leaves ${M.rounds.toLocaleString()} rounds across ${M.maps} maps, ${M.teams} teams, and ${M.seq.toLocaleString()} consecutive sequences. For full transparency between external and original work: we adopt the cleaned Parquet tables, TAGNet's place-to-area mapping, and Awpy radar assets; our original contributions are the setup label, data bug fixes, all statistical tests, simulation calibration, predictive evaluation, and statistical ML and Bayesian extensions. RUI Haojun will now cover data quality and methods.`
);

// ================================================================
// SPEAKER 2: RUI Haojun (Slides 6–9)
// ================================================================
const S2 = "RUI Haojun";

// 6 Data quality
s = content("Two data bugs fixed and label verified before testing", "Data & measurement", S2);
const dq = [
  ["8,540 / 8,547", "Public bomb_site marked Dust2 plants as B", "Awpy bug. Fixed via round_bomb (all plants: A 5,081 / B 3,859).", HEX.A],
  ["72 → 69", "Team names merged across aliases", "Prevents same roster leaking across CV folds.", HEX.T],
  ["99.0%", "Setup label agreement across pipelines", "582 shared TAGNet rounds (98.5% exact B count).", HEX.ok]
];
dq.forEach(([b, l, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.50, 3.9, 4.75);
  tb(s, b, { x: x + 0.3, y: 1.80, w: 3.3, h: 0.85, fontSize: 32, bold: true, color: col, fontFace: "Arial" });
  tb(s, l, { x: x + 0.3, y: 2.75, w: 3.3, h: 1.45, fontSize: 16, bold: true });
  tb(s, t, { x: x + 0.3, y: 4.35, w: 3.3, h: 1.65, fontSize: 15, color: HEX.mute });
});
notes(s, S2,
  "Thanks, Hengchao. Auditing the raw tables uncovered two major pitfalls before we ran a single hypothesis test. First, the public rounds.bomb_site field has an upstream Awpy parser bug that marks 8,540 of 8,547 non-null Dust2 plants as site B. We discard that column completely and recover true plant sites from the bomb-event table round_bomb, which accurately records 5,081 A plants and 3,859 B plants across all Dust2 rounds prior to pistol filtering, aligning cleanly with physical coordinates. Second, raw team slugs split identical rosters under aliases such as virtus-pro and virtuspro, so we merged 72 slugs down to 69 distinct teams to prevent leakage across cross-validation folds. Third, on 582 overlapping rounds shared with the independently cleaned TAGNet dataset, our setup label achieves 99.0% agreement. Next, let us examine how we define that label."
);

// 7 Measurement
s = content("Setup label: ≥ 2 CTs in the B zone at 10 s", "Data & measurement", S2);
img(s, "summary/fig_label_example.png", 0.55, 1.30, 5.2, 5.5, "left");
tb(s, "Why 10 s after freeze time?", { x: 6.15, y: 1.45, w: 6.6, h: 0.42, fontSize: 19, bold: true, fontFace: "Arial" });
bullets(s, [
  "At 5 s: players still leaving spawn",
  "By 20 s: rotations already underway"
], { x: 6.15, y: 1.98, w: 6.6, h: 0.95, fontSize: 16 });
const kt = [
  ["Comparison", "Agreement", "Cohen's κ"],
  kRow("10 s vs 15 s", "S_10 vs S_15"),
  kRow("10 s vs 20 s", "S_10 vs S_20"),
  kRow("10 s vs majority", "S_10 vs S_maj"),
  ["10 s vs TAGNet", "99.0%", "—"]
];
s.addTable(kt.map((r, i) => r.map(c => ({ text: c, options: { bold: i === 0, fill: { color: i === 0 ? HEX.tint : "FFFFFF" } } }))),
  { x: 6.15, y: 3.12, w: 6.6, colW: [3.2, 1.7, 1.7], fontSize: 15, fontFace: "Calibri", color: HEX.ink, border: { type: "solid", pt: 0.75, color: HEX.line }, rowH: 0.42 });
card(s, 6.15, 5.45, 6.6, 1.35);
tb(s, `15 s, majority, and unsupervised labels agree. ${humanCheckText}.`,
  { x: 6.38, y: 5.65, w: 6.15, h: 1.0, fontSize: 15, color: HEX.ink });
notes(s, S2,
  "We classify a round as B-heavy when at least two alive CTs occupy the B zone 10 seconds after freeze time ends, as illustrated in blue on the left. Why 10 seconds? At 5 seconds, defenders are still sprinting out of CT spawn; by 20 seconds, mid-round rotations are already shifting players across the map. As the table shows, our 10-second label agrees 81.2% with the 15-second snapshot, giving Cohen's kappa 0.62, and 84.9% with a majority vote across 10, 15, and 20 seconds, kappa 0.69. Between 10 and 20 seconds, kappa is 0.49 due to rotations, and our later checks confirm that switching to 15-second or majority labels leaves every conclusion intact. Two team members are also independently rating 60 blinded radar plots like the left panel; that human kappa check is currently in progress. Next, our tailored statistical methods."
);

// 8 Methods
pres.addSection({ title: "Methods" });
s = content("Each question gets a test built for CS2", "Methods", S2);
const me = [
  ["RQ1", "Within-half FE-LPM", "Half fixed effects + equip, score, OT. Two-way clustered SEs (map × team). TOST ±5 pp.", HEX.B],
  ["RQ2", "Economy permutation", "Switches per sequence vs. 10,000 shuffles within identical economy state.", HEX.A],
  ["RQ3", "Grouped 10-fold CV", "M0 base · M1 team mix · M2 M1+state+in-map (minimax baseline) · M3 M2+history.", HEX.T]
];
me.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.45, 3.9, 4.15);
  tb(s, k, { x: x + 0.3, y: 1.70, w: 1.2, h: 0.48, fontSize: 22, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.3, y: 2.25, w: 3.3, h: 0.48, fontSize: 19, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 2.85, w: 3.3, h: 2.6, fontSize: 16 });
});
card(s, 0.55, 5.82, 12.25, 0.90);
tb(s, "H1–H3 share one Holm-corrected family (seed 7101); all other checks are exploratory.", { x: 0.80, y: 6.07, w: 11.75, h: 0.45, fontSize: 16, color: HEX.ink });
notes(s, S2,
  "Each research question uses a test designed specifically for CS2's data structure. For RQ1, we fit a linear probability model with match-half fixed effects, controlling for CT and T equipment, score difference, and overtime, using two-way clustered standard errors by map and team, alongside a TOST equivalence test against a ±5 percentage-point margin. For RQ2, we count setup switches within consecutive sequences and compare them against 10,000 permutations that shuffle rounds only within the same sequence and binary economy state. For RQ3, map-grouped 10-fold cross-validation evaluates four nested logistic models: M0 is the global base rate; M1 adds empirical-Bayes team mix; M2 adds equipment, score, overtime, and within-map running tendency—our minimax-permitted baseline; and M3 adds the previous two setups and prior round outcome. Only M3's extra gain over M2 counts as exploitable skill. H1 through H3 form one Holm-corrected family. Next, simulation calibration."
);

// 9 Calibration
s = content("Every reported test keeps ~5% false positives in simulation", "Methods", S2);
img(s, "calibration/type1_dotplot.png", 0.55, 1.30, 8.6, 5.55, "left");
card(s, 9.4, 1.45, 3.4, 5.20);
tb(s, "Calibration lessons", { x: 9.65, y: 1.68, w: 3.0, h: 0.45, fontSize: 19, bold: true, fontFace: "Arial" });
bullets(s, [
  "Omitting FE or economy strata fails (grey)",
  "Pre-registered lose-shift rejected 21.5% → replaced by permutation",
  `80% power at ${f(H1.mde80_calibrated_pp, 1)} pp gap`
], { x: 9.65, y: 2.25, w: 2.95, h: 4.2, fontSize: 15 });
notes(s, S2,
  "Before touching real outcome data, we validated every statistical test on synthetic data preserving our exact match, sequence, and economy structure. Every blue dot—the tests we report—sits cleanly inside the green 3.5% to 6.5% acceptable band around the 5% nominal level. By contrast, the grey negative controls show why fixed effects and economy stratification are indispensable: omitting match-half fixed effects inflates false positives to 99%, and ignoring economy cycles pushes false positives to 32%. Calibration also caught a serious flaw in our pre-registered lose-shift bootstrap test, shown in red at 21.5% false rejections, so we replaced it with a stratified permutation test as planned. Our calibrated RQ1 test achieves 80% power to detect a 2.5 percentage-point gap. Now HUANG Junzhe will present our empirical results."
);

// ================================================================
// SPEAKER 3: HUANG Junzhe (Slides 10–16)
// ================================================================
const S3 = "HUANG Junzhe";

// 10 RQ0
pres.addSection({ title: "Results" });
s = content("Teams have distinct styles, which minimax allows", "Results", S3);
img(s, "rq1/fig_rq0_forest.png", 0.55, 1.28, 9.35, 5.60, "left");
stat(s, 10.15, 1.55, 2.65, `${f(100 * RQ0_MIN, 0)}–${f(100 * RQ0_MAX, 0)}%`, "B-heavy share (41 teams ≥ 50 rds)");
stat(s, 10.15, 3.25, 2.65, `σ = ${f(K.RQ0.sigma_team, 2)}`, "team logit SD, LRT p < 10⁻³⁰");
card(s, 10.15, 4.95, 2.65, 1.75);
tb(s, "Minimax permits team-specific mixes; optimality is what we test.", { x: 10.35, y: 5.18, w: 2.25, h: 1.35, fontSize: 15, color: HEX.ink });
notes(s, S3,
  `Thank you, Haojun. Starting with RQ0, this forest plot ranks the 41 teams with at least 50 CT rounds and shows strong stylistic diversity: B-heavy share spans from ${f(100 * RQ0_MIN, 0)}% for Magic up to ${f(100 * RQ0_MAX, 0)}% for Spirit, with a random-intercept logit standard deviation of ${f(K.RQ0.sigma_team, 2)} and a likelihood-ratio p-value below 10 to the minus 30. Crucially, minimax theory allows different teams to play different baseline frequencies, just as penalty kickers vary preferred corners. What equilibrium requires is equal payoffs and unpredictability around those mixes. Let us turn to RQ1.`
);

// 11 RQ1 result
s = content(`RQ1: Both setups win equally often (gap ${pp(H1.beta_pp)})`, "Results", S3);
img(s, "rq1/fig_rq1_primary.png", 0.55, 1.32, 12.2, 3.30);
[
  [pp(H1.beta_pp), "win-rate gap (B − A)"],
  [`[${f(H1.ci95[0], 2)}, ${f(H1.ci95[1], 2)}]`, "95% CI (pp)"],
  [`p = ${f(H1.p_holm, 2)}`, "Holm-adjusted"],
  ["Equivalent", `TOST ±5 pp (p = ${Number(H1.tost5_p).toExponential(0)})`]
].forEach(([b, l], i) => stat(s, 0.55 + i * 3.1, 4.92, 2.9, b, l, i === 3 ? HEX.ok : HEX.ink));
notes(s, S3,
  `Here is our headline RQ1 result across ${H1.n.toLocaleString()} rounds in ${M.halves.toLocaleString()} match halves. Comparing setups within the same half and controlling for equipment, score, and overtime, B-heavy setups win ${pp(H1.beta_pp)} relative to A-heavy setups, with a 95% confidence interval from ${f(H1.ci95[0], 2)} to ${f(H1.ci95[1], 2)} percentage points and Holm-adjusted p equals ${f(H1.p_holm, 2)}. That narrow interval rules out any win-rate gap larger than about 1.5 percentage points—much tighter than our pre-registered ±5 percentage-point equivalence margin—so TOST decisively confirms equivalence with p equals ${Number(H1.tost5_p).toExponential(0)}. Next, let us check specification robustness.`
);

// 12 RQ1 robustness
s = content(`RQ1 holds across all ${K.RQ1_robustness.length - 1} alternative specifications`, "Results", S3);
img(s, "rq1/fig_rq1_robustness.png", 0.55, 1.28, 12.2, 5.60);
notes(s, S3,
  `Across all ${K.RQ1_robustness.length - 1} alternative specifications—map-only clustering, team wild cluster bootstrap, 15-second and majority-vote setup labels, separate calendar years from 2024 to 2026, conditional logit, restricting to five alive CTs, both teams on full buys, regulation rounds only, dropping restart maps, or leaving out each team one by one—every single 95% confidence interval spans zero and sits comfortably inside the ±5 percentage-point equivalence band. Next, let us examine RQ2 on round-to-round serial independence.`
);

// 13 RQ2
s = content("RQ2: Conditional on economy, setups are nearly independent", "Results", S3);
img(s, "rq2/fig_d_robustness.png", 0.55, 1.30, 8.6, 5.55, "left");
card(s, 9.4, 1.45, 3.4, 5.20);
stat(s, 9.65, 1.72, 3.0, pp(H2.effect_pp), "excess switch rate vs. null");
stat(s, 9.65, 3.30, 3.0, `p = ${f(H2.p_holm, 2)}`, `Holm-adj. (raw p = ${f(H2.p, 3)})`);
tb(s, "Fragile: vanishes at 15 s, majority vote, or full-buy rounds.",
  { x: 9.65, y: 4.88, w: 2.95, h: 1.6, fontSize: 15, color: HEX.ink });
notes(s, S3,
  `Turning to RQ2, teams switch setups ${f(Math.abs(H2.effect_pp), 2)} percentage points less often than an economy-matched random order, with raw permutation p equals ${f(H2.p, 3)}. After Holm adjustment across the three primary tests, p becomes ${f(H2.p_holm, 2)}, which is not statistically significant. More importantly, the robustness plot shows that even this tiny negative tendency vanishes completely under the 15-second label with p = 1.00, under the majority-vote label with p = 0.79, and when both teams are on full buys with p = 0.11. Likewise, our calibrated lose-shift permutation test gives p = ${f(K.RQ2b.p_two_sided, 2)}. Next, let us test predictability in RQ3.`
);

// 14 RQ3
s = content(`RQ3: Recent history adds ≤ ${f(H3.ci_pct[1], 2)}% predictive skill`, "Results", S3);
img(s, "rq3/skill_scores.png", 0.55, 1.30, 8.6, 5.55, "left");
card(s, 9.4, 1.45, 3.4, 5.20);
stat(s, 9.65, 1.72, 3.0, `${f(H3.LLS_pct, 3)}%`, "extra log-loss skill (M3 vs M2)");
stat(s, 9.65, 3.30, 3.0, `≤ ${f(H3.ci_pct[1], 2)}%`, `upper 95% bound (p_H = ${f(H3.p_holm, 2)})`);
tb(s, `Team habit (M1) & state (M2) add ~1.7% (minimax-allowed). Unseen-team & time-forward (${f(100 * MC["time_forward|M3 vs M2"].LLS, 3)}%) match.`,
  { x: 9.65, y: 4.85, w: 2.95, h: 1.75, fontSize: 14.5, color: HEX.ink });
notes(s, S3,
  `In RQ3, we measure out-of-sample predictability using log-loss skill. Minimax-allowed features—team habit in M1 (${f(100 * MC["map_10fold|M1 vs M0"].LLS, 2)}%) plus economy and within-half tendency in M2 (${f(100 * MC["map_10fold|M2 vs M1"].LLS, 2)}%)—genuinely predict setups. The critical test is M3 versus M2: adding the last two setups and prior outcome adds just ${f(H3.LLS_pct, 3)}% skill, upper 95% bound ${f(H3.ci_pct[1], 2)}%, Holm p equals ${f(H3.p_holm, 2)}. Unseen-team and forward-in-time validation agree. Next, why did prior work report a history effect?`
);

// 15 TAGNet confounding
s = content("A prior 'history effect' was economy confounding", "Results", S3);
img(s, "summary/fig_rq2e_confounding.png", 0.55, 1.25, 12.2, 5.65);
notes(s, S3,
  `TAGNet reported that CT setups depend on who won the previous round. Using our independent label on 23 times more rounds, panel A reproduces that raw link: B-heavy rate is ${pct(K.RQ2e.P_B_after_loss)} after a loss versus ${pct(K.RQ2e.P_B_after_win)} after a win, chi-squared ${f(K.RQ2e.chi2, 1)}. In panel B, controlling for CT and T equipment collapses the odds ratio to ${f(K.RQ2e.OR_adj)} with p equals ${f(K.RQ2e.p_adj)}. Losing simply leaves teams poorer next round. Next, how do Terrorists respond?`
);

// 16 RQ4
s = content("Terrorists react to what they see, not what is predictable", "Results", S3);
img(s, "summary/fig_rq4_response.png", 0.55, 1.25, 12.2, 5.20);
tb(s, "Planted rounds only (n = 8,069, 54.3%): observational association with plant-selection bias.",
  { x: 0.55, y: 6.50, w: 12.2, h: 0.35, fontSize: 14, color: HEX.mute, align: "center" });
notes(s, S3,
  "In exploratory RQ4 on planted rounds, panel A shows no trend between pre-round predicted B-heavy probability and Terrorist A-plants, p equals 0.41. In panel B, when CTs actually hold B-heavy at 10 seconds, Terrorist A-plants jump from 54.4% to 59.4%, p below 10 to the minus 4—reflecting in-round scouting rather than pre-round prediction, subject to plant-selection bias. WU Zhentao will now present our ML and cross-map extensions."
);

// ================================================================
// SPEAKER 4: WU Zhentao (Slides 17–23)
// ================================================================
const S4 = "WU Zhentao";

// 17 Stat-ML triangulation (GMM & HMM)
pres.addSection({ title: "Stat-ML & generality" });
s = content("Latent GMM and HMM confirm equal payoffs and fragile seriality", "Stat-ML & generality", S4);
img(s, "supplementary/skm/fig_skm.png", 0.55, 1.28, 8.85, 5.55, "left");
card(s, 9.60, 1.40, 3.20, 5.30);
tb(s, "Unsupervised checks", { x: 9.85, y: 1.62, w: 2.75, h: 0.42, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  `2D spatial GMM: κ = ${f(SKM_AGR.S_spatial.kappa, 2)}; RQ1 ${pp(SKM_RQ1.S_spatial.beta_pp)}, TOST holds`,
  `4-pt HMM (5–20 s): κ = ${f(SKM_AGR.S_hmm.kappa, 2)}; RQ1 ${pp(SKM_RQ1.S_hmm.beta_pp)}, TOST holds`,
  `RQ2 vanishes: p = ${f(SKM_RQ2.S_spatial.p_perm_strat, 2)} (GMM), ${f(SKM_RQ2.S_hmm.p_perm_strat, 2)} (HMM)`
], { x: 9.85, y: 2.15, w: 2.75, h: 3.4, fontSize: 14.5 });
tb(s, "Post-freeze exploratory; threshold-free.", { x: 9.85, y: 5.80, w: 2.75, h: 0.7, fontSize: 14, color: HEX.mute });
notes(s, S4,
  `Thanks, Junzhe. To ensure our findings do not hinge on the hard ≥ 2 CT threshold, we fit two latent models post-freeze: a 2D spatial Gaussian Mixture Model on B-proximity (kappa ${f(SKM_AGR.S_spatial.kappa, 2)}) and a 4-timepoint Gaussian HMM via Baum-Welch EM (kappa ${f(SKM_AGR.S_hmm.kappa, 2)}). Under both hard and soft responsibilities, RQ1 equal payoffs hold inside ±5 pp, while the weak RQ2 signal disappears completely (p = ${f(SKM_RQ2.S_spatial.p_perm_strat, 2)} and ${f(SKM_RQ2.S_hmm.p_perm_strat, 2)}). Next, Bayesian inference.`
);

// 18 Bayesian NUTS/Laplace/ADVI
s = content("Bayesian NUTS, Laplace, and VI agree on equivalence", "Stat-ML & generality", S4);
img(s, "supplementary/bayes/fig_bayes.png", 0.55, 1.22, 12.2, 4.35);
const bayCards = [
  ["ROPE (NUTS)", `Δ = ${pp(bN.delta_mean_pp)}, P(|Δ|<2pp) = ${pct(bN.P_abs_lt_2pp, 1)}, P(<5pp) > 0.999`, HEX.ok],
  ["Approx. vs MCMC", `ADVI understates SD by ${f(100 * (1 - bV.delta_sd_pp / bN.delta_sd_pp), 0)}% (${f(bV.delta_sd_pp, 2)} vs ${f(bN.delta_sd_pp, 2)} pp)`, HEX.T],
  ["Markov & RQ2b", `β_adj = +${f(BAY_MK.beta_adj_mean, 3)} (95% CrI includes 0); RQ2b +1.0 pp`, HEX.B]
];
bayCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.68, 3.9, 1.18);
  tb(s, h, { x: x + 0.22, y: 5.76, w: 3.45, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.12, w: 3.45, h: 0.65, fontSize: 14, color: HEX.ink });
});
notes(s, S4,
  `We also built a Bayesian hierarchical logistic model with Mundlak within-half terms to compare NUTS MCMC, Laplace approximation, and mean-field ADVI. Under NUTS, the posterior win-rate gap is ${pp(bN.delta_mean_pp)}, putting ${pct(bN.P_abs_lt_2pp, 1)} probability inside ±2 percentage points and over 99.9% inside the ±5 pp region of practical equivalence, across weak, wide, and skeptical priors. Notice the methodological takeaway: mean-field ADVI understates posterior standard deviation by ${f(100 * (1 - bV.delta_sd_pp / bN.delta_sd_pp), 0)}%—${f(bV.delta_sd_pp, 2)} versus ${f(bN.delta_sd_pp, 2)} pp—while Laplace distorts near-zero variance components. In panels B and C, our bias-corrected Markov model and hierarchical RQ2b posteriors both cover zero. Next, dynamic payoffs.`
);

// 19 Dynamic payoffs (2x2 + Bellman MDP)
s = content("All-round 15 s T-intent and Bellman MDP confirm equal payoffs", "Stat-ML & generality", S4);
img(s, "supplementary/payoff2x2/fig_payoff2x2.png", 0.55, 1.22, 12.2, 4.35);
const dynCards = [
  ["Collider bias removed", `Planted (54%) vs 15 s T-intent (n=${P2X2.allround_t15.n_allround.toLocaleString()}, AUC=${f(P2X2.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site, 3)})`, HEX.B],
  ["No pre-round exploit", `T B-lean ${pct(P2X2.allround_t15.median_split.obs_t_B_lean_given_A)} vs ${pct(P2X2.allround_t15.median_split.obs_t_B_lean_given_B)}; S×A_T p=${f(WH_TESTS["(e-median) All-round 15s: interaction S_10 x A_T (CT win)"].p, 2)}`, HEX.A],
  ["MR12 Bellman MDP", `U_t (γ=0.9): ${pp(BELL_9.beta_pp)}, TOST p=${Number(BELL_9.tost5_p).toExponential(1)}; equip. +$${Math.round(1000 * BELL_MDP.survivor_retention.net_surv_eq_k.coef)}`, HEX.ok]
];
dynCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.68, 3.9, 1.18);
  tb(s, h, { x: x + 0.22, y: 5.76, w: 3.45, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.12, w: 3.45, h: 0.65, fontSize: 14, color: HEX.ink });
});
notes(s, S4,
  `Here we resolve two subtle economic threats. First, building a 2×2 game matrix only on planted rounds—54% of data—causes collider bias, creating an illusory B-plant advantage. Using Terrorist positions at 15 seconds across ${P2X2.allround_t15.n_allround.toLocaleString()} rounds, which predicts eventual plant site with ROC AUC ${f(P2X2.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site, 3)}, eliminates that bias: Terrorists lean B at ${pct(P2X2.allround_t15.median_split.obs_t_B_lean_given_A)} versus ${pct(P2X2.allround_t15.median_split.obs_t_B_lean_given_B)}, with interaction p equals ${f(WH_TESTS["(e-median) All-round 15s: interaction S_10 x A_T (CT win)"].p, 2)}. Second, static round wins ignore weapon carryover. Solving a 9-state MR12 finite-horizon Bellman MDP yields continuation-adjusted payoff U_t with gap ${pp(BELL_9.beta_pp)} at γ = 0.9, TOST p = ${Number(BELL_9.tost5_p).toExponential(1)}, and just a $4 net equipment difference. Next, five-map generality.`
);

// 20 5-map generality
s = content(`Across 5 horizontal maps (${MM_ROUNDS.toLocaleString()} rounds), payoffs stay equal`, "Stat-ML & generality", S4);
img(s, "multimap/fig_multimap.png", 0.55, 1.22, 12.2, 4.38);
const mmCards = [
  ["Equal payoffs: 5 / 5", `All 5 maps (${MM_MAPS.toLocaleString()} maps) pass TOST ±5 pp; H1 p_H ∈ [0.10, 0.85]`, HEX.ok],
  ["Mild map inertia", `Inferno (+${f(MM.Inferno.LLS_M3vM2_pct, 2)}%), Ancient (+${f(MM.Ancient.LLS_M3vM2_pct, 2)}%), Anubis (+${f(MM.Anubis.LLS_M3vM2_pct, 2)}%)`, HEX.T],
  ["Zero win exploitability", `RQ3b p = ${f(MM.Inferno.RQ3b_p, 2)}, ${f(MM.Ancient.RQ3b_p, 2)}, ${f(MM.Anubis.RQ3b_p, 2)} (post-freeze expl.)`, HEX.B]
];
mmCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.70, 3.9, 1.16);
  tb(s, h, { x: x + 0.22, y: 5.78, w: 3.45, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.14, w: 3.45, h: 0.65, fontSize: 14, color: HEX.ink });
});
notes(s, S4,
  `Does our Dust2 finding generalize? Applying an objective inclusion rule—at least 400 maps, horizontal two-site geometry, and 10-vs-15-second kappa ≥ 0.60—adds Mirage, Inferno, Ancient, and Anubis, covering ${MM_ROUNDS.toLocaleString()} rounds across ${MM_MAPS.toLocaleString()} maps in a post-freeze exploratory analysis. Across all five maps, equal payoffs hold five out of five times within ±5 percentage points. On Inferno, Ancient, and Anubis, defenders exhibit mild serial or historical inertia, adding +${f(MM.Inferno.LLS_M3vM2_pct, 2)}% to +${f(MM.Ancient.LLS_M3vM2_pct, 2)}% log-loss skill. Crucially, however, our gated RQ3b test finds zero win-rate exploitability on all three maps, with p equals ${f(MM.Inferno.RQ3b_p, 2)}, ${f(MM.Ancient.RQ3b_p, 2)}, and ${f(MM.Anubis.RQ3b_p, 2)}. Let us bring everything together in our conclusions.`
);

// 21 Conclusions
pres.addSection({ title: "Conclusion" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Conclusion" });
s.addText("No detectable departure from tested minimax predictions", { placeholder: "title" });
s.addText([
  { text: `Across ${M.maps} Dust2 maps (${M.rounds.toLocaleString()} rounds), pro CTs show strong styles yet no exploitable pattern.`, options: { breakLine: true, fontSize: 17, color: "FFFFFF", paraSpaceAfter: 12 } },
  { text: "Game AI implication: ", options: { bold: true, fontSize: 16, color: "D99A1C" } },
  { text: "minimal low-order exploitability beyond team mix & economy.", options: { breakLine: true, fontSize: 15, color: "C9D2DC", paraSpaceAfter: 10 } },
  { text: "Method finds: ", options: { bold: true, fontSize: 16, color: "7FE7F5" } },
  { text: "fixed bomb_site parser bug & resolved TAGNet confound (OR 1.03).", options: { fontSize: 15, color: "C9D2DC" } }
], { placeholder: "body" });
const ans = [
  ["RQ1: Equal payoffs?", "Yes (within ±5 pp)", `95% CI [${f(H1.ci95[0], 1)}, ${f(H1.ci95[1], 1)}] pp rules out gaps > ~1.5 pp`],
  ["RQ2: Independent?", "Nearly", `raw p = ${f(H2.p, 3)}, Holm p = ${f(H2.p_holm, 2)}; fragile across labels`],
  ["RQ3: Exploitable?", "No", `history adds ≤ ${f(H3.ci_pct[1], 2)}% skill (Holm p = ${f(H3.p_holm, 2)})`]
];
ans.forEach(([q, a, d], i) => {
  const y = 1.45 + i * 1.75;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.55, y, w: 4.25, h: 1.50, fill: { color: "243142" }, line: { color: "243142" }, rectRadius: 0.12 });
  tb(s, q, { x: 8.80, y: y + 0.14, w: 3.8, h: 0.35, fontSize: 15, color: "AEB9C6" });
  tb(s, a, { x: 8.80, y: y + 0.46, w: 3.8, h: 0.50, fontSize: 24, bold: true, color: "FFFFFF", fontFace: "Arial" });
  tb(s, d, { x: 8.80, y: y + 0.98, w: 3.8, h: 0.42, fontSize: 14, color: "C9D2DC" });
});
speakerTag(s, S4, true);
notes(s, S4,
  `To summarize, we find no detectable departure from the minimax implications we can test on professional Dust2 defense. For RQ1, the 95% confidence interval of [${f(H1.ci95[0], 1)}, ${f(H1.ci95[1], 1)}] percentage points rules out payoff gaps above roughly 1.5 percentage points, well within our ±5 pp margin. For RQ2, raw p is ${f(H2.p, 3)}, Holm p is ${f(H2.p_holm, 2)}, and the signal vanishes across alternative setup labels. For RQ3, recent history adds at most ${f(H3.ci_pct[1], 2)}% log-loss skill. For game AI, top human defenders leave minimal low-order exploitability once team mix and economy are modeled. Next, let us review our limitations and future work.`
);

// 22 Limitations & future work
s = content("Limitations and future work", "Conclusion", S4);
const lim = [
  ["10 s label = realized deployment", "May reflect early T cues or utility."],
  ["S_10 retained post hoc", `S_10 vs S_20 κ = ${f(KAP["S_10 vs S_20"].kappa, 2)}; S_15 & S_maj agree.`],
  ["Post-freeze exploratory extensions", "Cross-map & Stat-ML sit outside Holm family."],
  ["Observational & planted-only RQ4", "Associations only; 2×2 uses 15 s T-intent."]
];
lim.forEach(([h, t], i) => {
  const x = 0.55 + (i % 2) * 6.2, y = 1.42 + Math.floor(i / 2) * 1.82; card(s, x, y, 5.95, 1.58);
  dot(s, x + 0.28, y + 0.30, HEX.A);
  tb(s, h, { x: x + 0.68, y: y + 0.22, w: 5.05, h: 0.42, fontSize: 17, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.68, y: y + 0.72, w: 5.05, h: 0.65, fontSize: 15, color: HEX.mute });
});
card(s, 0.55, 5.15, 12.25, 1.60);
tb(s, "Next steps", { x: 0.80, y: 5.32, w: 3.5, h: 0.40, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  humanCheckText,
  "Explain Inferno/Ancient/Anubis inertia & validate non-Dust2 labels"
], { x: 0.80, y: 5.78, w: 11.75, h: 0.90, fontSize: 15.5 });
notes(s, S4,
  `Four limitations qualify our conclusions. First, the 10-second snapshot measures realized deployment rather than pure pre-round intent. Second, keeping S_10 despite S_10 versus S_20 kappa ${f(KAP["S_10 vs S_20"].kappa, 2)} was a post-hoc choice, though S_15 and majority labels agree. Third, cross-map and statistical ML analyses sit post-freeze as exploratory checks. Fourth, observational data cannot prove causality, and RQ4 is limited to planted rounds. Next, our blinded human kappa check on 60 maps is in progress, and we plan to study non-Dust2 inertia and validate non-Dust2 labels. Finally, our references.`
);

// 23 References
s = content("References", "Conclusion", S4);
const refsLeft = [
  "Walker, M., & Wooders, J. (2001). Minimax play at Wimbledon. American Economic Review, 91(5), 1521–1538.",
  "Chiappori, P.-A., Levitt, S., & Groseclose, T. (2002). Testing mixed-strategy equilibria when players are heterogeneous: The case of penalty kicks in soccer. American Economic Review, 92(4), 1138–1151.",
  "Palacios-Huerta, I. (2003). Professionals play minimax. Review of Economic Studies, 70(2), 395–415.",
  "Kovash, K., & Levitt, S. D. (2009). Professionals do not play minimax: Evidence from MLB and NFL. NBER Working Paper 15347.",
  "Gauriot, R., Page, L., & Wooders, J. (2023). Expertise, gender, and equilibrium play. Quantitative Economics, 14(3), 981–1020."
];
const refsRight = [
  "Zhang, X., et al. (2026). TAGNet: Temporal attention graph network for defensive tactical pattern recognition in professional CS2. IEEE Transactions on Games. DOI 10.1109/TG.2026.3745970.",
  "zhangx1ang (2026). CS2 S-Tier Demos (Parquet). Kaggle / github.com/weyoung-open-lab/cs2-s-tier-demos.",
  "Awpy (v1.2.3 radar overview assets, MIT license; Valve map overview, non-commercial teaching use).",
  "Software: Python, statsmodels, scikit-learn, NumPyro / JAX, PptxGenJS."
];
card(s, 0.55, 1.38, 6.0, 5.45);
bullets(s, refsLeft, { x: 0.78, y: 1.60, w: 5.55, h: 5.05, fontSize: 14 });
card(s, 6.78, 1.38, 6.0, 5.45);
bullets(s, refsRight, { x: 7.01, y: 1.60, w: 5.55, h: 5.05, fontSize: 14 });
notes(s, S4,
  "Here are the economics, esports, data, and software references supporting this project. Thank you for watching, and we welcome your questions."
);

// ---------------------------------------------------------------- write
const OUT = path.join(ROOT, "汇报幻灯片");
fs.mkdirSync(OUT, { recursive: true });
const file = path.join(OUT, "CS2_Minimax_Slides.pptx");
(async () => {
  await pres.writeFile({ fileName: file });
  try {
    const { applyTheme } = require(process.env.PPTX_APPLY_THEME || "./apply_theme.js");
    await applyTheme(file, THEME);
  } catch (e) { console.log("theme not applied (optional):", e.message); }
  console.log("written", file);
})();
