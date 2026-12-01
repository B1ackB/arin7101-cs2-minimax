// build_slides.js — English slide deck for the ARIN 7101 final presentation
// Structure: 22 main presentation slides (~17.5 min across 4 speakers) + 3 Q&A backup slides (23–25)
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
const SUP_MAP = { "-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹" };
const toSup = s => String(s).split("").map(ch => SUP_MAP[ch] || ch).join("");
function sci10(x, d = 1) {
  const [m, e] = Number(x).toExponential(d).split("e");
  return `${m} × 10${toSup(parseInt(e, 10))}`;
}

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

const RQ2_OT = K.RQ2_robustness.find(r => r.label === "ot_reset_split");

const SKM_AGR = Object.fromEntries(csv("supplementary/skm/skm_agreement.csv").filter(r => r.vs === "S_10").map(r => [r.label, r]));
const SKM_RQ1 = Object.fromEntries(csv("supplementary/skm/skm_rq1.csv").map(r => [r.S, r]));
const SKM_RQ2 = Object.fromEntries(csv("supplementary/skm/skm_rq2.csv").map(r => [r.label, r]));

const BAY = csv("supplementary/bayes/rq1_bayes.csv");
const bN = BAY.find(r => r.prior === "weak" && r.method === "NUTS");
const bL = BAY.find(r => r.prior === "weak" && String(r.method).startsWith("Laplace"));
const bV = BAY.find(r => String(r.method).startsWith("Mean-field"));
const BAY_MK = json("supplementary/bayes/rq2_markov.json");

const P2X2 = json("supplementary/payoff2x2/minimax_2x2.json");
const P2X2_MATCH = P2X2.allround_t15.plant_share_matched_split;
const WH_TESTS = Object.fromEntries(csv("supplementary/payoff2x2/within_half_tests.csv").map(r => [r.spec, r]));
const WH_E_MATCH = WH_TESTS["(e-plant_share_matched) All-round 15s: interaction S_10 x A_T (CT win)"];
const BELL_ROWS = csv("supplementary/payoff2x2/bellman_rq1.csv");
const BELL_9 = BELL_ROWS.find(r => r.metric === "U_fh_g0.9");
const BELL_MDP = json("supplementary/payoff2x2/bellman_mdp.json");

const MC = Object.fromEntries(K.RQ3_comparisons.map(r => [r.cv + "|" + r.comparison, r]));
const KAP = Object.fromEntries(K.E1_kappa.map(r => [r.comparison, r]));
const kRow = (lab, key) => {
  const r = Object.values(KAP).find(x => x.comparison.startsWith(key));
  return [lab, r ? f(100 * r.agreement, 1) + "%" : "—", r && r.kappa != null ? f(r.kappa, 2) : "—"];
};

// Check rating_sheet.csv completion status & optional human_kappa.csv (never fabricate κ)
const ratingRows = fs.readFileSync(R("e1/rating_sheet.csv"), "utf8").trim().split(/\r?\n/).slice(1);
const ratedCount = ratingRows.filter(l => {
  const cols = splitCsv(l);
  return (cols[1] || "").trim() !== "" && (cols[2] || "").trim() !== "";
}).length;
let humanCheckText = `Blinded human κ check: in progress (${ratedCount}/${ratingRows.length} maps rated)`;
if (fs.existsSync(R("e1/human_kappa.csv"))) {
  const hk = csv("e1/human_kappa.csv");
  const ex1 = hk.find(r => r.mode === "exclude_U" && String(r.comparison).includes("1 vs S_10"));
  const ex2 = hk.find(r => r.mode === "exclude_U" && String(r.comparison).includes("2 vs S_10"));
  const u1 = hk.find(r => r.mode === "U_as_disagreement" && String(r.comparison).includes("1 vs S_10"));
  const u2 = hk.find(r => r.mode === "U_as_disagreement" && String(r.comparison).includes("2 vs S_10"));
  if (ex1 && ex2 && u1 && u2) {
    humanCheckText = `Blinded human κ (${ratedCount}/${ratingRows.length}): excl. U = ${f(ex1.kappa, 2)} / ${f(ex2.kappa, 2)}; U=disagree = ${f(u1.kappa, 2)} / ${f(u2.kappa, 2)}`;
  } else if (ratedCount === ratingRows.length && ratedCount > 0) {
    humanCheckText = `Blinded human κ check completed (${ratedCount}/${ratingRows.length} maps rated)`;
  }
} else if (ratedCount === ratingRows.length && ratedCount > 0) {
  humanCheckText = `Blinded human κ check completed (${ratedCount}/${ratingRows.length} maps rated; run e1_human_kappa.py)`;
}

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
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 3.95, w: 7.45, h: 2.8, fontSize: 17, color: "C9D2DC", valign: "top", align: "left" }, text: "" } },
    { text: { text: "ARIN 7101 · CS2 minimax", options: { x: 0.7, y: 7.08, w: 5.5, h: 0.28, fontSize: 10, color: "9AA5B1", margin: 0 } } },
  ],
  slideNumber: { x: 12.35, y: 7.05, w: 0.45, h: 0.3, fontSize: 10, color: "9AA5B1", align: "right" },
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
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: o.paraSpaceAfter ?? 7 } })),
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
function backup(title, sec = "Backup Q&A") {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
  tb(s, title, { x: 0.55, y: 0.30, w: 9.95, h: 0.82, fontSize: 24, bold: true, color: HEX.ink, valign: "middle", align: "left", fontFace: "Arial" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 10.65, y: 0.38, w: 2.15, h: 0.42, fill: { color: HEX.T }, line: { color: HEX.T }, rectRadius: 0.18 });
  tb(s, "BACKUP · Q&A", { x: 10.65, y: 0.38, w: 2.15, h: 0.42, fontSize: 13, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: "Arial" });
  tb(s, "Q&A Backup (not presented in main talk)", { x: 7.6, y: 7.00, w: 4.6, h: 0.34, fontSize: 13, bold: true, color: HEX.mute, align: "right", valign: "middle" });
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

// 2 Hook (enlarged setup radar ~63% width + 18 pt right callout)
s = content("Every round, CTs must guess: stack A or stack B?", "Introduction", S1);
img(s, "summary/fig_setup_examples.png", 0.55, 1.25, 8.35, 5.55, "left");
card(s, 9.10, 1.40, 3.70, 5.25);
tb(s, "Like a penalty kick", { x: 9.34, y: 1.68, w: 3.25, h: 0.45, fontSize: 21, bold: true, fontFace: "Arial" });
bullets(s, [
  "Keepers dive before seeing the shot",
  "CTs place 5 defenders before T attack",
  "Wrong read → outnumbered on site",
  "B-heavy = ≥ 2 CTs near B at 10 s"
], { x: 9.34, y: 2.30, w: 3.25, h: 4.10, fontSize: 18, paraSpaceAfter: 10 });
notes(s, S1,
  "Think of a soccer penalty kick: the goalkeeper must commit left or right before the ball is struck. On Dust2, the defending Counter-Terrorists face the exact same simultaneous game, splitting five players between site A and site B before seeing where the Terrorists commit. These official Dust2 radar snapshots are taken 10 seconds after freeze time ends. On the left, at most one CT guards the B zone, which we label A-heavy; on the right, two or more CTs hold the B zone, which we label B-heavy. Guessing wrong leaves defenders outnumbered on a retake. Let us see what minimax theory predicts for this choice."
);

// 3 Theory + 2x2 Payoff Matrix & asymmetric team mixes (18 pt)
s = content("Minimax predicts equal payoffs and independence", "Introduction", S1);
card(s, 0.55, 1.32, 6.20, 3.20);
tb(s, "2×2 Stage Game Payoff Matrix (CT win rate)", { x: 0.78, y: 1.46, w: 5.75, h: 0.36, fontSize: 18, bold: true, fontFace: "Arial" });
const pMat = [
  ["CT \\ T mix", "Attack A (q)", "Attack B (1−q)"],
  ["A-heavy (p_c)", "w_AA (strong)", "w_AB (retake)"],
  ["B-heavy (1−p_c)", "w_BA (retake)", "w_BB (strong)"]
];
s.addTable(pMat.map((r, i) => r.map((c, j) => ({
  text: c,
  options: { bold: i === 0 || j === 0, fill: { color: i === 0 ? "DCE5F0" : (j === 0 ? "F6F8FA" : "FFFFFF") }, align: j === 0 ? "left" : "center", valign: "middle" }
}))), {
  x: 0.78, y: 1.90, w: 5.75, colW: [1.95, 1.90, 1.90], rowH: 0.42,
  fontSize: 14, fontFace: "Calibri", color: HEX.ink, border: { type: "solid", pt: 0.75, color: HEX.line }
});
tb(s, "Indifference under (q, 1−q):  E[Win | A-heavy] = E[Win | B-heavy]", { x: 0.78, y: 3.30, w: 5.75, h: 0.42, fontSize: 15.5, bold: true, color: HEX.B });
tb(s, "Sports: Wimbledon (2001), Penalties (2003), NFL/MLB (2009)", { x: 0.78, y: 3.82, w: 5.75, h: 0.55, fontSize: 15, color: HEX.mute });

const th = [
  ["1", "Equal payoffs", "Used setups win equally under T mix (q, 1−q).", HEX.B],
  ["2", "Serial independence", "Given state, choices ignore past rounds.", HEX.A]
];
th.forEach(([n, h, t, col], i) => {
  const y = 1.32 + i * 1.70; card(s, 6.95, y, 5.85, 1.50);
  s.addShape(pres.shapes.OVAL, { x: 7.20, y: y + 0.22, w: 0.54, h: 0.54, fill: { color: col }, line: { color: col } });
  tb(s, n, { x: 7.20, y: y + 0.22, w: 0.54, h: 0.54, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: "Arial" });
  tb(s, h, { x: 7.88, y: y + 0.24, w: 4.70, h: 0.42, fontSize: 19, bold: true, fontFace: "Arial" });
  tb(s, t, { x: 7.88, y: y + 0.72, w: 4.70, h: 0.65, fontSize: 18 });
});

card(s, 0.55, 4.70, 12.25, 2.12, HEX.warm);
tb(s, "Why CS2 requires within-half & economy controls", { x: 0.80, y: 4.84, w: 11.75, h: 0.38, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  "Different team mixes p_c reflect asymmetric site strengths (a_c, b_c), NOT a minimax violation → test within match half",
  "Economy carryover (lose → eco → buy) induces persistence → condition serial tests on equipment"
], { x: 0.80, y: 5.30, w: 11.75, h: 1.40, fontSize: 18, paraSpaceAfter: 8 });
notes(s, S1,
  "Mixed-strategy equilibrium yields two clean, testable predictions in this 2×2 stage game. Under Terrorists' equilibrium mix q and 1−q, CTs must be indifferent: expected win rates for A-heavy and B-heavy are equal, otherwise defenders should shift toward the stronger setup. Second, conditional on current round state, choices must be serially independent. Classic studies by Walker and Wooders on Wimbledon serves, Palacios-Huerta on soccer penalties, and Kovash and Levitt on NFL and MLB tested these exact two predictions. Crucially, seeing different baseline mixing shares p_c across teams does not violate minimax: asymmetric site strengths a_c and b_c shift each team's equilibrium mix, while payoffs still equalize within a match half. Likewise, economy carryover creates natural persistence, so serial tests must condition on equipment. Next, our research questions."
);

// 4 RQs & pre-registration (18 pt card bodies)
s = content("Three research questions, pre-registered before outcomes", "Introduction", S1);
const rq = [
  ["RQ1", "Equal payoffs", "Within match half, do A- and B-heavy win equally?", HEX.B],
  ["RQ2", "Independence", "Given economy, are setups independent?", HEX.A],
  ["RQ3", "Exploitability", "Beyond team mix & state, does history predict?", HEX.T]
];
rq.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.45, 3.9, 3.40);
  tb(s, k, { x: x + 0.3, y: 1.68, w: 3.3, h: 0.62, fontSize: 34, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.3, y: 2.38, w: 3.3, h: 0.45, fontSize: 20, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 2.95, w: 3.35, h: 1.75, fontSize: 18 });
});
card(s, 0.55, 5.10, 12.25, 1.65);
bullets(s, [
  "Also: RQ0 (team style diversity) · RQ4 (do Terrorists exploit predictable CTs?)",
  "Pre-registered: plan frozen with SHA-256 before inspecting setup × outcome"
], { x: 0.80, y: 5.32, w: 11.75, h: 1.25, fontSize: 18, paraSpaceAfter: 8 });
notes(s, S1,
  "We map those theoretical predictions directly onto three primary research questions. RQ1 tests whether A-heavy and B-heavy setups win equally often within a match half. RQ2 tests whether consecutive setups switch at the random rate once we control for the round economy. RQ3 asks a predictive question: beyond a team's equilibrium mix and current game state, does recent history improve out-of-sample setup prediction? We also examine RQ0 on team style diversity and exploratory RQ4 on whether Terrorists exploit predictable tendencies. Crucially, to guard against p-hacking, we froze our analysis plan with a SHA-256 checksum before inspecting any outcome. Now let us review the dataset."
);

// 5 Data & attribution (updated fig_sample_flow.png with -1, -6, -19, -1,524)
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
], { x: 8.70, y: 3.72, w: 3.9, h: 2.8, fontSize: 16 });
tb(s, "Filter: legal score (−1) · 10 s pos (−6) · ≥ 4 CTs (−19) · non-pistol (−1,524)", { x: 0.55, y: 6.18, w: 7.6, h: 0.5, fontSize: 14, color: HEX.mute });
notes(s, S1,
  `Our primary dataset comes from the public cs2-s-tier-demos clean-v1 release covering 54 top-tier tournaments from 2024 through 2026. Starting from ${K.sample_flow.S1_all.toLocaleString()} Dust2 rounds, dropping one round from an illegal-score map, six rounds missing 10-second positions, nineteen rounds with fewer than four CTs alive, and 1,524 pistol rounds leaves ${M.rounds.toLocaleString()} rounds across ${M.maps} maps, ${M.teams} teams, and ${M.seq.toLocaleString()} consecutive sequences. For full transparency between external and original work: we adopt the cleaned Parquet tables, TAGNet's place-to-area mapping, and Awpy radar assets; our original contributions cover the setup label, data bug fixes, all statistical tests, simulation calibration, predictive evaluation, and ML and Bayesian extensions. RUI Haojun will now cover data quality and methods.`
);

// ================================================================
// SPEAKER 2: RUI Haojun (Slides 6–9)
// ================================================================
const S2 = "RUI Haojun";

// 6 Data quality (18 pt card bodies)
s = content("Two data bugs fixed and label verified before testing", "Data & measurement", S2);
const dq = [
  ["8,540 / 8,547", "Public bomb_site marked Dust2 plants as B", "Awpy bug. Fixed via round_bomb (all plants: A 5,081 / B 3,859).", HEX.A],
  ["72 → 69", "Team names merged across aliases", "Prevents same roster leaking across CV folds.", HEX.T],
  ["99.0%", "Setup label agreement across pipelines", "582 shared TAGNet rounds (98.5% exact B count).", HEX.ok]
];
dq.forEach(([b, l, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.45, 3.9, 5.10);
  tb(s, b, { x: x + 0.28, y: 1.75, w: 3.34, h: 0.75, fontSize: 32, bold: true, color: col, fontFace: "Arial" });
  tb(s, l, { x: x + 0.28, y: 2.60, w: 3.34, h: 1.25, fontSize: 18, bold: true });
  tb(s, t, { x: x + 0.28, y: 3.95, w: 3.34, h: 2.35, fontSize: 18, color: HEX.mute });
});
notes(s, S2,
  "Thanks, Hengchao. Auditing the raw tables uncovered two major pitfalls before we ran a single hypothesis test. First, the public rounds.bomb_site field has an upstream Awpy parser bug that marks 8,540 of 8,547 non-null Dust2 plants as site B. We discard that column completely and recover true plant sites from the bomb-event table round_bomb, which accurately records 5,081 A plants and 3,859 B plants across all Dust2 rounds prior to pistol filtering, aligning cleanly with physical coordinates. Second, raw team slugs split identical rosters under aliases such as virtus-pro and virtuspro, so we merged 72 slugs down to 69 distinct teams to prevent leakage across cross-validation folds. Third, on 582 overlapping rounds shared with the independently cleaned TAGNet dataset, our setup label achieves 99.0% agreement. Next, let us examine how we define that label."
);

// 7 Measurement (reads rating_sheet.csv & human_kappa.csv if present)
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

// 8 Methods (18 pt card bodies)
pres.addSection({ title: "Methods" });
s = content("Each question gets a test built for CS2", "Methods", S2);
const me = [
  ["RQ1", "Within-half FE-LPM", "Half fixed effects + equip, score, OT. Two-way clustered SEs (map × team). TOST ±5 pp.", HEX.B],
  ["RQ2", "Economy permutation", "Switches per sequence vs. 10,000 shuffles within identical economy state.", HEX.A],
  ["RQ3", "Grouped 10-fold CV", "M0 base · M1 team mix · M2 M1+state+in-map (minimax baseline) · M3 M2+history.", HEX.T]
];
me.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.40, 3.9, 4.25);
  tb(s, k, { x: x + 0.28, y: 1.62, w: 1.2, h: 0.45, fontSize: 22, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.28, y: 2.14, w: 3.34, h: 0.45, fontSize: 19, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.28, y: 2.70, w: 3.34, h: 2.80, fontSize: 18 });
});
card(s, 0.55, 5.82, 12.25, 0.92);
tb(s, "H1–H3 share one Holm-corrected family (seed 7101); all other checks are exploratory.", { x: 0.80, y: 6.06, w: 11.75, h: 0.48, fontSize: 18, color: HEX.ink });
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
  "Before touching real outcome data, we validated every statistical test on synthetic data preserving our exact match, sequence, and economy structure. Every blue dot—the tests we report—sits cleanly inside the green 3.5% to 6.5% acceptable band around the 5% nominal level. By contrast, the grey negative controls show why fixed effects and economy stratification are indispensable: omitting match-half fixed effects inflates false positives to 99%, and ignoring economy cycles pushes false positives to 32%. Calibration also caught a serious flaw in our pre-registered lose-shift bootstrap test, shown in red at 21.5% false rejections, so we replaced it with a stratified permutation test as planned. Even more importantly, calibration caught an early simulator bug where false positives hit 96.5% before fixing the null generator. Our calibrated RQ1 test achieves 80% power to detect a 2.5 percentage-point gap. Now HUANG Junzhe will present our empirical results."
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

// 11 RQ1 result (unified TOST p = 1.0 × 10⁻¹⁰ + explicit SESOI rationale)
s = content(`RQ1: Both setups win equally often (gap ${pp(H1.beta_pp)})`, "Results", S3);
img(s, "rq1/fig_rq1_primary.png", 0.55, 1.22, 12.2, 3.15);
[
  [pp(H1.beta_pp), "win-rate gap (B − A)"],
  [`[${f(H1.ci95[0], 2)}, ${f(H1.ci95[1], 2)}]`, "95% CI (pp)"],
  [`p = ${f(H1.p_holm, 2)}`, "Holm-adjusted"],
  ["Equivalent", `TOST ±5 pp (p = ${sci10(H1.tost5_p, 1)})`]
].forEach(([b, l], i) => stat(s, 0.55 + i * 3.1, 4.50, 2.9, b, l, i === 3 ? HEX.ok : HEX.ink));
card(s, 0.55, 5.92, 12.25, 0.88, HEX.tint);
tb(s, `SESOI rationale: ±5 pp ≈ 0.6 rounds per 12-round half; observed 95% CI [${f(H1.ci95[0], 1)}, +${f(H1.ci95[1], 1)}] pp rules out > 1.5 pp; Bayes P(|Δ| < 2 pp) = ${pct(bN.P_abs_lt_2pp, 1)}.`,
  { x: 0.80, y: 6.14, w: 11.75, h: 0.48, fontSize: 16, color: HEX.ink });
notes(s, S3,
  `Here is our headline RQ1 result across ${H1.n.toLocaleString()} rounds in ${M.halves.toLocaleString()} match halves. Comparing setups within the same half and controlling for equipment, score, and overtime, B-heavy setups win ${pp(H1.beta_pp)} relative to A-heavy setups, with a 95% confidence interval from ${f(H1.ci95[0], 2)} to ${f(H1.ci95[1], 2)} percentage points and Holm-adjusted p equals ${f(H1.p_holm, 2)}. Why ±5 percentage points as our equivalence margin? Five percentage points equals roughly 0.6 rounds per 12-round half—the smallest strategically meaningful edge. Our observed interval rules out gaps above 1.5 pp, TOST confirms equivalence at p equals 1.0 times 10 to the minus 10, and Bayesian P(|Δ| < 2 pp) is ${pct(bN.P_abs_lt_2pp, 1)}. Next, robustness.`
);

// 12 RQ1 robustness ("all 16 robustness checks")
s = content(`RQ1 holds across all ${K.RQ1_robustness.length - 1} robustness checks`, "Results", S3);
img(s, "rq1/fig_rq1_robustness.png", 0.55, 1.28, 12.2, 5.60);
notes(s, S3,
  `Across all ${K.RQ1_robustness.length - 1} robustness checks—varying clustering and wild bootstrap inference on the primary model, 15-second and majority-vote setup labels, separate calendar years from 2024 to 2026, conditional logit, restricting to five alive CTs, both teams on full buys, regulation rounds only, dropping restart maps, or leaving out each team one by one—every single 95% confidence interval spans zero and sits comfortably inside the ±5 percentage-point equivalence band. Next, let us examine RQ2 on round-to-round serial independence.`
);

// 13 RQ2 (includes OT reset split check in fig_d_robustness.png + OT reset & centered p in notes)
s = content("RQ2: Conditional on economy, setups are nearly independent", "Results", S3);
img(s, "rq2/fig_d_robustness.png", 0.55, 1.30, 8.6, 5.55, "left");
card(s, 9.4, 1.45, 3.4, 5.20);
stat(s, 9.65, 1.72, 3.0, pp(H2.effect_pp), "excess switch rate vs. null");
stat(s, 9.65, 3.30, 3.0, `p = ${f(H2.p_holm, 2)}`, `Holm-adj. (raw p = ${f(H2.p, 3)})`);
tb(s, "Fragile: vanishes at 15 s, majority vote, or full-buy rounds. Splitting OT resets leaves Z unchanged.",
  { x: 9.65, y: 4.88, w: 2.95, h: 1.65, fontSize: 15, color: HEX.ink });
notes(s, S3,
  `Turning to RQ2, teams switch setups ${f(Math.abs(H2.effect_pp), 2)} percentage points less often than an economy-matched random order, with raw permutation p equals ${f(H2.p, 3)} and centered p equals ${f(H2.p_centered, 3)}. After Holm adjustment across the three primary tests, p becomes ${f(H2.p_holm, 2)}, which is not statistically significant. Splitting sequences at overtime economy resets gives virtually identical results (p = ${f(RQ2_OT.p_perm_strat, 3)}). More importantly, this tiny tendency vanishes completely under the 15-second label (p = 1.00), majority vote (p = 0.79), and full-buy rounds (p = 0.10), while our calibrated lose-shift test gives p = ${f(K.RQ2b.p_two_sided, 2)}. Next, RQ3.`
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

// 15 TAGNet confounding (de-causalized title)
s = content("TAGNet's 'history effect' disappears after economy controls", "Results", S3);
img(s, "summary/fig_rq2e_confounding.png", 0.55, 1.25, 12.2, 5.65);
notes(s, S3,
  `TAGNet reported that CT setups depend on who won the previous round. Using our independent label on 23 times more rounds, panel A reproduces that raw association: B-heavy rate is ${pct(K.RQ2e.P_B_after_loss)} after a loss versus ${pct(K.RQ2e.P_B_after_win)} after a win, chi-squared ${f(K.RQ2e.chi2, 1)}. In panel B, conditioning on CT and T equipment eliminates the association—the odds ratio drops to ${f(K.RQ2e.OR_adj)} with p equals ${f(K.RQ2e.p_adj)}. Next, do Terrorists exploit predictable setups?`
);

// 16 RQ4 (unified non-contradictory narrative)
s = content("Terrorists do not exploit predictable CT setups", "Results", S3);
img(s, "summary/fig_rq4_response.png", 0.55, 1.22, 12.2, 4.72);
card(s, 0.55, 6.02, 12.25, 0.85, HEX.warm);
tb(s, `1) No response to predicted CT mix (M3 slope p = 0.41).  2) Planted-only shift (54.4%→59.4%, n=${P2X2.n_planted.toLocaleString()}) vanishes in all-round 15 s T-intent (${pct(P2X2_MATCH.obs_t_B_lean_given_A)} vs ${pct(P2X2_MATCH.obs_t_B_lean_given_B)}, p = ${f(WH_E_MATCH.p, 2)}, n=${P2X2.allround_t15.n_allround.toLocaleString()}) → plant collider bias or post-15 s rotations.`,
  { x: 0.78, y: 6.13, w: 11.80, h: 0.68, fontSize: 15, color: HEX.ink });
notes(s, S3,
  `Exploratory RQ4 confirms that Terrorists do not respond to predictable CT setup probabilities: the M3 predicted-probability slope is non-significant with p equals 0.41. While planted rounds show a raw 54.4% to 59.4% A-plant shift when CTs hold B-heavy, we show in a moment that this shift vanishes completely in all-round 15-second Terrorist intent (${pct(P2X2_MATCH.obs_t_B_lean_given_A)} vs ${pct(P2X2_MATCH.obs_t_B_lean_given_B)}, p = ${f(WH_E_MATCH.p, 2)}, n = ${P2X2.allround_t15.n_allround.toLocaleString()}), reflecting bomb-plant selection bias or post-15-second rotations rather than pre-round prediction. WU Zhentao will now present our Stat-ML and cross-map extensions.`
);

// ================================================================
// SPEAKER 4: WU Zhentao (Slides 17–22) + Q&A Backup (Slides 23–25)
// ================================================================
const S4 = "WU Zhentao";

// 17 Stat-ML Part 1: Latent GMM/HMM + Bayesian Posteriors (crisp 2-panel fig_statml_latent_bayes.png)
pres.addSection({ title: "Stat-ML & generality" });
s = content("Latent GMM/HMM and Bayesian posteriors confirm equivalence", "Stat-ML & generality", S4);
img(s, "summary/fig_statml_latent_bayes.png", 0.55, 1.22, 12.2, 4.38);
const statMlCards1 = [
  ["Latent GMM & HMM", `2D GMM (${pp(SKM_RQ1.S_spatial.beta_pp)}) & HMM (${pp(SKM_RQ1.S_hmm.beta_pp)}) pass TOST; RQ2 p = ${f(SKM_RQ2.S_spatial.p_perm_strat, 2)} / ${f(SKM_RQ2.S_hmm.p_perm_strat, 2)}`, HEX.B],
  ["Bayes ROPE (NUTS)", `Δ = ${pp(bN.delta_mean_pp)}, P(|Δ|<2 pp) = ${pct(bN.P_abs_lt_2pp, 1)}, P(<5 pp) > 0.999`, HEX.ok],
  ["Approx. vs MCMC", `ADVI understates SD by ${f(100 * (1 - bV.delta_sd_pp / bN.delta_sd_pp), 0)}% (${f(bV.delta_sd_pp, 2)} vs ${f(bN.delta_sd_pp, 2)} pp); Markov β ≈ 0`, HEX.T]
];
statMlCards1.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.68, 3.9, 1.20);
  tb(s, h, { x: x + 0.22, y: 5.76, w: 3.46, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.13, w: 3.46, h: 0.68, fontSize: 15, color: HEX.ink });
});
notes(s, S4,
  `Thanks, Junzhe. To ensure our findings do not hinge on the ≥ 2 CT threshold or frequentist approximations, we conduct two Stat-ML checks post-freeze. In panel a, a 2D spatial Gaussian Mixture Model and a 4-timepoint Gaussian HMM fit via Baum-Welch EM both keep RQ1 inside the ±5 percentage-point equivalence band, while the weak RQ2 serial signal disappears completely (p = ${f(SKM_RQ2.S_spatial.p_perm_strat, 2)} and ${f(SKM_RQ2.S_hmm.p_perm_strat, 2)}). In panel b, our hierarchical Bayesian logistic model under NUTS gives Δ = ${pp(bN.delta_mean_pp)}, placing ${pct(bN.P_abs_lt_2pp, 1)} probability inside ±2 pp, whereas mean-field ADVI understates posterior standard deviation by ${f(100 * (1 - bV.delta_sd_pp / bN.delta_sd_pp), 0)}%. Next, dynamic 2×2 game and Bellman MDP.`
);

// 18 Stat-ML Part 2: All-round 15 s 2x2 game + Bellman MDP (crisp 2-panel fig_statml_game_mdp.png)
s = content("All-round 15 s 2×2 game and Bellman MDP rule out dynamic gaps", "Stat-ML & generality", S4);
img(s, "summary/fig_statml_game_mdp.png", 0.55, 1.22, 12.2, 4.38);
const statMlCards2 = [
  ["Collider bias removed", `15 s T-intent (n=${P2X2.allround_t15.n_allround.toLocaleString()}, AUC=${f(P2X2.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site, 3)}) avoids 54% plant filter`, HEX.B],
  ["Matched 2×2 game", `T B-lean ${pct(P2X2_MATCH.obs_t_B_lean_given_A)} vs ${pct(P2X2_MATCH.obs_t_B_lean_given_B)}; S×A_T p = ${f(WH_E_MATCH.p, 2)}`, HEX.A],
  ["MR12 Bellman MDP", `U_t (γ=0.9): ${pp(BELL_9.beta_pp)}, TOST p = ${sci10(BELL_9.tost5_p, 1)}; equip +$${Math.round(1000 * BELL_MDP.survivor_retention.net_surv_eq_k.coef)}`, HEX.ok]
];
statMlCards2.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.68, 3.9, 1.20);
  tb(s, h, { x: x + 0.22, y: 5.76, w: 3.46, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.13, w: 3.46, h: 0.68, fontSize: 15, color: HEX.ink });
});
notes(s, S4,
  `Here we resolve two subtle economic threats. In panel a, conditioning a 2×2 matrix on planted rounds—only 54% of data—causes collider bias. Measuring Terrorist intent at 15 seconds across ${P2X2.allround_t15.n_allround.toLocaleString()} rounds (ROC AUC ${f(P2X2.allround_t15.validation_on_planted.auc_wB_T15_vs_plant_site, 3)} against plant site) removes that selection filter: using the plant-share-matched cutoff, Terrorists lean B at ${pct(P2X2_MATCH.obs_t_B_lean_given_A)} versus ${pct(P2X2_MATCH.obs_t_B_lean_given_B)}, with interaction p equals ${f(WH_E_MATCH.p, 2)}. In panel b, solving a 9-state MR12 finite-horizon Bellman MDP yields continuation-adjusted payoff U_t at γ = 0.9 with gap ${pp(BELL_9.beta_pp)}, TOST p equals ${sci10(BELL_9.tost5_p, 1)}, and just a +$4 net surviving-equipment gap. Next, five-map generality.`
);

// 19 5-map generality (explicitly addressing Mirage CI)
s = content(`Across 5 horizontal maps (${MM_ROUNDS.toLocaleString()} rounds), payoffs stay equal`, "Stat-ML & generality", S4);
img(s, "multimap/fig_multimap.png", 0.55, 1.22, 12.2, 4.38);
const mmCards = [
  ["Equal payoffs: 5 / 5", `All 5 pass TOST ±5 pp; Mirage [${pp(MM.Mirage.H1_ci_lo).replace(" pp","")}, ${pp(MM.Mirage.H1_ci_hi).replace(" pp","")}] pp is n.s. after Holm (p_H = ${f(MM.Mirage.H1_p_holm, 3)})`, HEX.ok],
  ["Mild map inertia", `Inferno (+${f(MM.Inferno.LLS_M3vM2_pct, 2)}%), Ancient (+${f(MM.Ancient.LLS_M3vM2_pct, 2)}%), Anubis (+${f(MM.Anubis.LLS_M3vM2_pct, 2)}%)`, HEX.T],
  ["Zero win exploitability", `RQ3b p = ${f(MM.Inferno.RQ3b_p, 2)}, ${f(MM.Ancient.RQ3b_p, 2)}, ${f(MM.Anubis.RQ3b_p, 2)} (post-freeze expl.)`, HEX.B]
];
mmCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.70, 3.9, 1.18);
  tb(s, h, { x: x + 0.22, y: 5.78, w: 3.46, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.14, w: 3.46, h: 0.68, fontSize: 14.5, color: HEX.ink });
});
notes(s, S4,
  `Does our Dust2 finding generalize? Applying an objective inclusion rule—at least 400 maps, horizontal two-site geometry, and 10-vs-15-second kappa ≥ 0.60—adds Mirage, Inferno, Ancient, and Anubis, covering ${MM_ROUNDS.toLocaleString()} rounds across ${MM_MAPS.toLocaleString()} maps post-freeze. Equal payoffs pass TOST ±5 pp on all five maps. Note Mirage's 95% CI [+0.13, +3.52] pp excludes zero at raw p = 0.035, but does not survive Holm correction (p_H = 0.104) and lies entirely inside the ±5 pp equivalence band (TOST p < 0.001). While Inferno, Ancient, and Anubis show mild serial inertia (+0.20% to +0.28% LLS), gated RQ3b finds zero win-rate exploitability (p = ${f(MM.Inferno.RQ3b_p, 2)}–${f(MM.Anubis.RQ3b_p, 2)}). Let us conclude.`
);

// 20 Conclusions & Game AI / RL Implication (DARK master now has page number 20!)
pres.addSection({ title: "Conclusion" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Conclusion" });
s.addText("No detectable departure from tested minimax predictions", { placeholder: "title" });
s.addText([
  { text: `Across ${M.maps} Dust2 maps (${M.rounds.toLocaleString()} rounds), pro CTs show strong styles yet no exploitable pattern.`, options: { breakLine: true, fontSize: 16.5, color: "FFFFFF", paraSpaceAfter: 10 } },
  { text: "Game AI & RL implication: ", options: { bold: true, fontSize: 15.5, color: "D99A1C" } },
  { text: `M3 vs M2 log-loss skill (≤ ${f(H3.ci_pct[1], 2)}%) bounds statistical exploitability above the minimax baseline; MR12 Bellman U_t shows no multi-round value gap.`, options: { breakLine: true, fontSize: 15, color: "C9D2DC", paraSpaceAfter: 10 } },
  { text: "Method finds: ", options: { bold: true, fontSize: 15.5, color: "7FE7F5" } },
  { text: `fixed bomb_site parser bug; TAGNet lag effect disappears with economy controls (OR ${f(K.RQ2e.OR_adj)}).`, options: { fontSize: 15, color: "C9D2DC" } }
], { placeholder: "body" });
const ans = [
  ["RQ1: Equal payoffs?", "Yes (within ±5 pp)", `95% CI [${f(H1.ci95[0], 1)}, ${f(H1.ci95[1], 1)}] pp rules out gaps > ~1.5 pp`],
  ["RQ2: Independent?", "Nearly", `raw p = ${f(H2.p, 3)}, Holm p = ${f(H2.p_holm, 2)}; fragile across labels`],
  ["RQ3: Exploitable?", "No", `history adds ≤ ${f(H3.ci_pct[1], 2)}% skill (Holm p = ${f(H3.p_holm, 2)})`]
];
ans.forEach(([q, a, d], i) => {
  const y = 1.42 + i * 1.78;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.55, y, w: 4.25, h: 1.56, fill: { color: "243142" }, line: { color: "243142" }, rectRadius: 0.12 });
  tb(s, q, { x: 8.80, y: y + 0.13, w: 3.8, h: 0.34, fontSize: 15, color: "AEB9C6" });
  tb(s, a, { x: 8.80, y: y + 0.44, w: 3.8, h: 0.48, fontSize: 24, bold: true, color: "FFFFFF", fontFace: "Arial" });
  tb(s, d, { x: 8.80, y: y + 0.94, w: 3.8, h: 0.52, fontSize: 14, color: "C9D2DC" });
});
speakerTag(s, S4, true);
notes(s, S4,
  `To summarize, professional Dust2 defenders show no detectable departure from tested minimax predictions. For RQ1, the 95% confidence interval of [${f(H1.ci95[0], 1)}, ${f(H1.ci95[1], 1)}] percentage points rules out payoff gaps above roughly 1.5 pp, well within our ±5 pp margin. For RQ2, Holm p is ${f(H2.p_holm, 2)} and the signal vanishes across alternative labels. For RQ3, recent history adds at most ${f(H3.ci_pct[1], 2)}% predictive skill. For game AI and reinforcement learning, M3's out-of-sample log-loss improvement over our minimax-permitted baseline M2 acts as a direct statistical upper bound on best-response exploitability—quantifying how much extra value an adaptive attacker could possibly extract from sequential patterns. Together with our MR12 Bellman MDP value function showing no multi-round carryover edge, top defenders leave negligible low-order exploitability once team mix and economy are modeled. Finally, TAGNet's lag association disappears after economy controls (OR = ${f(K.RQ2e.OR_adj)}). Next, limitations.`
);

// 21 Limitations & next steps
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
  tb(s, h, { x: x + 0.68, y: y + 0.22, w: 5.05, h: 0.42, fontSize: 17.5, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.68, y: y + 0.72, w: 5.05, h: 0.72, fontSize: 16, color: HEX.mute });
});
card(s, 0.55, 5.15, 12.25, 1.60);
tb(s, "Next steps", { x: 0.80, y: 5.32, w: 3.5, h: 0.40, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  humanCheckText,
  "Explain Inferno/Ancient/Anubis inertia & validate non-Dust2 labels"
], { x: 0.80, y: 5.78, w: 11.75, h: 0.90, fontSize: 16 });
notes(s, S4,
  `Four limitations qualify our conclusions. First, the 10-second snapshot measures realized deployment rather than pure pre-round intent, and may absorb early Terrorist utility or mid-round reactions. Second, keeping S_10 despite S_10 versus S_20 kappa ${f(KAP["S_10 vs S_20"].kappa, 2)} was a post-hoc choice, though S_15 and majority labels agree. Third, cross-map and statistical ML analyses sit post-freeze as exploratory checks outside the Holm family. Fourth, observational data cannot prove causality, and RQ4 planted rounds suffer selection bias, which our 15-second T-intent 2×2 matrix resolves. Next, our blinded human kappa check on 60 maps is in progress, and we plan to study non-Dust2 inertia. Finally, our references.`
);

// 22 References (with core statistical methodology citations, >= 14 pt)
s = content("References", "Conclusion", S4);
const refsLeft = [
  "Walker, M., & Wooders, J. (2001). Minimax play at Wimbledon. American Economic Review, 91(5), 1521–1538.",
  "Chiappori, P.-A., Levitt, S., & Groseclose, T. (2002). Testing mixed-strategy equilibria: Penalty kicks. AER, 92(4), 1138–1151.",
  "Palacios-Huerta, I. (2003). Professionals play minimax. Review of Economic Studies, 70(2), 395–415.",
  "Kovash, K., & Levitt, S. D. (2009). Professionals do not play minimax: MLB & NFL. NBER WP 15347.",
  "Zhang, X., et al. (2026). TAGNet: Defensive tactical patterns in CS2. IEEE Trans. Games. DOI 10.1109/TG.2026.3745970.",
  "zhangx1ang (2026) CS2 S-Tier Demos (Kaggle); Awpy v1.2.3 radar assets; Python, statsmodels, NumPyro/JAX, PptxGenJS."
];
const refsRight = [
  "Cameron, A. C., Gelbach, J. B., & Miller, D. L. (2008). Bootstrap improvements for clustered errors. REStat, 90(3), 414–427.",
  "Schuirmann, D. J. (1987). Two one-sided tests (TOST) equivalence procedure. J. Pharmacokinet. Biopharm., 15(6), 657–680.",
  "Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scand. J. Stat., 6(2), 65–70.",
  "Wald, A., & Wolfowitz, J. (1940). Test whether two samples are from the same population. Ann. Math. Stat., 11(2), 147–162.",
  "Mantel, N., & Haenszel, W. (1959). Stratified analysis of retrospective studies. JNCI, 22(4), 719–748.",
  "Gauriot, R., Page, L., & Wooders, J. (2023), Quant. Econ. 14(3); Parshakov, P. (2026), arXiv:2610.05251."
];
card(s, 0.55, 1.32, 6.0, 5.52);
tb(s, "Game Theory, Esports & Data", { x: 0.78, y: 1.46, w: 5.55, h: 0.34, fontSize: 15, bold: true, color: HEX.B, fontFace: "Arial" });
bullets(s, refsLeft, { x: 0.78, y: 1.86, w: 5.55, h: 4.85, fontSize: 14, paraSpaceAfter: 6 });
card(s, 6.78, 1.32, 6.0, 5.52);
tb(s, "Statistical Methodology", { x: 7.01, y: 1.46, w: 5.55, h: 0.34, fontSize: 15, bold: true, color: HEX.ok, fontFace: "Arial" });
bullets(s, refsRight, { x: 7.01, y: 1.86, w: 5.55, h: 4.85, fontSize: 14, paraSpaceAfter: 6 });
notes(s, S4,
  "Here are the game-theory, esports, data, and statistical methodology references supporting this project. Thank you for watching, and we welcome your questions."
);

// ================================================================
// BACKUP SLIDES FOR Q&A ONLY (Slides 23–25, 0 spoken words in main talk)
// ================================================================
pres.addSection({ title: "Backup Q&A" });

// 23 Backup A: Full 4-panel SKM diagnostics
s = backup("Backup A: Spatial GMM & Trajectory HMM Diagnostics");
img(s, "supplementary/skm/fig_skm.png", 0.55, 1.26, 8.85, 5.55, "left");
card(s, 9.60, 1.38, 3.20, 5.32);
tb(s, "Threshold-free checks", { x: 9.85, y: 1.60, w: 2.75, h: 0.42, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, [
  `5D count GMM degenerates on simplex (κ = ${f(SKM_AGR.S_gmm.kappa, 2)})`,
  `2D spatial B-proximity GMM: κ = ${f(SKM_AGR.S_spatial.kappa, 2)}, RQ1 ${pp(SKM_RQ1.S_spatial.beta_pp)}`,
  `4-step Gaussian HMM (5–20 s): κ = ${f(SKM_AGR.S_hmm.kappa, 2)}, RQ1 ${pp(SKM_RQ1.S_hmm.beta_pp)}`,
  `RQ2 sticking vanishes under soft & hard latent states (p = ${f(SKM_RQ2.S_spatial.p_perm_strat, 2)}, ${f(SKM_RQ2.S_hmm.p_perm_strat, 2)})`
], { x: 9.85, y: 2.14, w: 2.75, h: 4.35, fontSize: 14.5, paraSpaceAfter: 8 });
s.addNotes("[Backup Q&A only — not presented in 15–20 min main talk]");

// 24 Backup B: Full 3-panel Hierarchical Bayes diagnostics
s = backup("Backup B: Hierarchical Bayes, Markov & RQ2b Shrinkage");
img(s, "supplementary/bayes/fig_bayes.png", 0.55, 1.22, 12.2, 4.32);
const bayBackupCards = [
  ["Prior & Sampler Parity", `NUTS Δ = ${pp(bN.delta_mean_pp)}, Laplace ${pp(bL.delta_mean_pp)}, ADVI ${pp(bV.delta_mean_pp)}; all priors P(|Δ|<5 pp) > 0.999`, HEX.ok],
  ["VI Variance Pitfall", `ADVI SD = ${f(bV.delta_sd_pp, 2)} vs NUTS ${f(bN.delta_sd_pp, 2)} pp (−26%); Laplace inflates near-zero τ_half`, HEX.T],
  ["Markov & RQ2b", `Markov β_adj = +${f(BAY_MK.beta_adj_mean, 3)} (95% CrI [${f(BAY_MK.beta_adj_cri95[0], 3)}, ${f(BAY_MK.beta_adj_cri95[1], 3)}]); RQ2b +1.0 pp`, HEX.B]
];
bayBackupCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.64, 3.9, 1.26);
  tb(s, h, { x: x + 0.22, y: 5.72, w: 3.46, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.08, w: 3.46, h: 0.74, fontSize: 14, color: HEX.ink });
});
s.addNotes("[Backup Q&A only — not presented in 15–20 min main talk]");

// 25 Backup C: Full 3-panel 2x2 Payoff Matrix & Bellman Sensitivity
s = backup("Backup C: Full 2×2 Payoff Matrix & MR12 Bellman Sensitivity");
img(s, "supplementary/payoff2x2/fig_payoff2x2.png", 0.55, 1.22, 12.2, 4.32);
const p2BackupCards = [
  ["Collider Selection", `Planted-only (n=${P2X2.n_planted.toLocaleString()}) drops 46% defended rounds; creates illusory B-plant edge`, HEX.T],
  ["All-Round 15 s Cutoffs", `Both median (50.3% vs 49.6%, p=0.83) and matched (${pct(P2X2_MATCH.obs_t_B_lean_given_A)} vs ${pct(P2X2_MATCH.obs_t_B_lean_given_B)}, p=${f(WH_E_MATCH.p, 2)}) show zero exploit`, HEX.B],
  ["Discount Sensitivity", `Bellman U_t passes TOST ±5 pp for γ ∈ {0.8, 0.9, 1.0} and regulation-only rounds`, HEX.ok]
];
p2BackupCards.forEach(([h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 5.64, 3.9, 1.26);
  tb(s, h, { x: x + 0.22, y: 5.72, w: 3.46, h: 0.34, fontSize: 16, bold: true, color: col, fontFace: "Arial" });
  tb(s, t, { x: x + 0.22, y: 6.08, w: 3.46, h: 0.74, fontSize: 14, color: HEX.ink });
});
s.addNotes("[Backup Q&A only — not presented in 15–20 min main talk]");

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
