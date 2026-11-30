// build_slides.js — English slide deck for the ARIN 7101 final presentation
// Numbers are read from results/summary/key_numbers.json and other result files, so the deck stays in sync.
// Run:  node analysis/build_slides.js   →  汇报幻灯片/CS2_Minimax_Slides.pptx  (then export to PDF)
const fs = require("fs"), path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const R = p => path.join(ROOT, "results", p);
const K = JSON.parse(fs.readFileSync(R("summary/key_numbers.json"), "utf8"));
const H1 = K.H1, H2 = K.H2, H3 = K.H3, M = K.main;
const f = (x, d = 2) => Number(x).toFixed(d), pp = x => (x > 0 ? "+" : "") + f(x) + " pp";
const splitCsv = l => { const o = []; let c = "", q = false; for (const ch of l) { if (ch === '"') q = !q; else if (ch === "," && !q) { o.push(c); c = ""; } else c += ch; } o.push(c); return o; };
const csv = rel => { const L = fs.readFileSync(R(rel), "utf8").trim().split(/\r?\n/), h = splitCsv(L[0]);
  return L.slice(1).map(l => Object.fromEntries(splitCsv(l).map((v, i) => [h[i], isNaN(+v) || v === "" ? v : +v]))); };
const MM = Object.fromEntries(csv("multimap/multimap_summary.csv").map(r => [r.map, r]));
const BAY = csv("supplementary/bayes/rq1_bayes.csv");
const bN = BAY.find(r => r.prior === "weak" && r.method === "NUTS"), bV = BAY.find(r => String(r.method).startsWith("Mean-field"));
const MC = Object.fromEntries(K.RQ3_comparisons.map(r => [r.cv + "|" + r.comparison, r]));

const THEME = {
  name: "CS2 Minimax", headFontFace: "Arial", bodyFontFace: "Calibri",
  colors: { dk1: "16202B", lt1: "FFFFFF", dk2: "2B3846", lt2: "EEF1F4",
    accent1: "2D68B0", accent2: "C93A55", accent3: "D99A1C", accent4: "2E7D4F", accent5: "5A6877", accent6: "9AA5B1",
    hlink: "2D68B0", folHlink: "5A6877" },
};
const HEX = { ink: "16202B", mute: "5A6877", B: "2D68B0", A: "C93A55", T: "D99A1C", ok: "2E7D4F", tint: "EEF1F4", line: "CDD5DE" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Do Professional CS2 Defenders Play Minimax?";
pres.author = "ARIN 7101 Group";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "DARK", background: { color: HEX.ink },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.0, w: 7.4, h: 2.2, fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.35, w: 7.4, h: 2.2, fontSize: 18, color: "C9D2DC", valign: "top", align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.55, y: 0.35, w: 12.2, h: 0.85, fontSize: 30, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "ARIN 7101 · CS2 minimax", options: { x: 0.55, y: 7.05, w: 6, h: 0.3, fontSize: 10, color: HEX.mute, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: HEX.mute, align: "right" },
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
  tb(s, big, { x, y, w, h: 0.8, fontSize: 40, bold: true, color, fontFace: "Arial" });
  tb(s, label, { x, y: y + 0.8, w, h: 0.6, fontSize: 14, color: HEX.mute });
}
function bullets(s, items, o) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 8 } })),
    { isTextBox: true, margin: 0, fontFace: "Calibri", fontSize: 16, color: HEX.ink, valign: "top", ...o });
}
function content(title, sec) { const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec }); s.addText(title, { placeholder: "title" }); return s; }
function dot(s, x, y, color) { s.addShape(pres.shapes.OVAL, { x, y, w: 0.22, h: 0.22, fill: { color }, line: { color } }); }

// ---------------------------------------------------------------- 1 Title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Introduction" });
s.addText("Do Professional CS2 Defenders Play Minimax?", { placeholder: "title" });
s.addText([
  { text: "Testing equal payoffs, serial independence and exploitability of CT setups", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 10 } },
  { text: "ARIN 7101 Statistics in Artificial Intelligence · Final Project", options: { breakLine: true, fontSize: 15 } },
  { text: "Group members: (add names)", options: { fontSize: 15 } },
], { placeholder: "body" });
s.addImage({ path: path.join(ROOT, "assets/radar/de_dust2.png"), x: 8.55, y: 1.2, w: 4.3, h: 4.3, altText: "Dust2 overview" });
tb(s, "Dust2 overview · 763 professional maps", { x: 8.55, y: 5.6, w: 4.3, h: 0.3, fontSize: 11, color: "9AA5B1", align: "center" });
s.addNotes("Introduce the team and the question: do professional Counter-Strike 2 defenders randomise their setups the way game theory says they should?");

// ---------------------------------------------------------------- 2 Hook
s = content("Every round, the CT side must guess: stack A or stack B?", "Introduction");
img(s, "summary/fig_setup_examples.png", 0.55, 1.35, 8.2, 5.4, "left");
card(s, 9.05, 1.45, 3.75, 5.2);
tb(s, "Same game as a penalty kick", { x: 9.3, y: 1.7, w: 3.3, h: 0.5, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["The goalkeeper dives left or right before seeing the shot", "CTs commit 5 players before seeing where Terrorists attack",
  "Guess wrong → defend the bombsite outnumbered", "We call a round B-heavy when ≥ 2 CTs hold the B area 10 s after freeze time"],
  { x: 9.3, y: 2.35, w: 3.3, h: 4.1, fontSize: 15 });
s.addNotes("Hook with the penalty-kick analogy. Point at the two panels: on the left only one CT is near B, on the right two or more are. This binary choice is our strategy variable.");

// ---------------------------------------------------------------- 3 Theory
s = content("Minimax makes two testable predictions", "Introduction");
const th = [["1", "Equal payoffs", "Every setup a team actually uses should win equally often — otherwise the team should use the better one more.", HEX.B],
  ["2", "Serial independence", "Given the game state, today's setup should not depend on past setups or results — otherwise opponents can predict it.", HEX.A]];
th.forEach(([n, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.5, 3.9, 3.0);
  s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: 1.8, w: 0.6, h: 0.6, fill: { color: col }, line: { color: col } });
  tb(s, n, { x: x + 0.3, y: 1.8, w: 0.6, h: 0.6, fontSize: 22, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: "Arial" });
  tb(s, h, { x: x + 1.05, y: 1.85, w: 2.7, h: 0.5, fontSize: 20, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 2.65, w: 3.35, h: 1.7, fontSize: 16 });
});
tb(s, "Evidence from sport", { x: 8.95, y: 1.5, w: 3.9, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["Tennis serves (Walker & Wooders 2001): equal payoffs, but players switch too often",
  "Penalty kicks (Palacios-Huerta 2003): close to minimax", "NFL / MLB (Kovash & Levitt 2009): strong negative serial correlation"],
  { x: 8.95, y: 2.0, w: 3.85, h: 2.6, fontSize: 15 });
card(s, 0.55, 4.8, 12.25, 1.95, "FBF3E2");
tb(s, "Why CS2 is harder", { x: 0.8, y: 4.95, w: 4, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["Teams have their own styles → compare setups within the same match half, and only call predictability exploitable beyond a team's own mix",
  "Economy carries over between rounds (lose → save → buy) → serial tests must condition on the economy"],
  { x: 0.8, y: 5.4, w: 11.8, h: 1.3, fontSize: 15 });
s.addNotes("Explain the two implications. Then the two adaptations we need for CS2: team heterogeneity and the economy, which mechanically creates serial correlation.");

// ---------------------------------------------------------------- 4 RQs
s = content("Three questions, one per prediction", "Introduction");
const rq = [["RQ1", "Equal payoffs", "Within the same match half, do A-heavy and B-heavy setups win equally often?", HEX.B],
  ["RQ2", "Serial independence", "Controlling for the economy, are consecutive setups independent?", HEX.A],
  ["RQ3", "Exploitability", "Beyond what minimax allows, can recent history predict the setup?", HEX.T]];
rq.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.55, 3.9, 3.6);
  tb(s, k, { x: x + 0.3, y: 1.8, w: 3.3, h: 0.7, fontSize: 36, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.3, y: 2.55, w: 3.3, h: 0.5, fontSize: 20, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 3.15, w: 3.3, h: 1.8, fontSize: 16 });
});
tb(s, [{ text: "Also: ", options: { bold: true } }, { text: "RQ0 how different are team styles?  ·  RQ4 do Terrorists exploit predictable CTs?" }],
  { x: 0.55, y: 5.5, w: 12.2, h: 0.4, fontSize: 16, color: HEX.mute });
tb(s, "The analysis plan was frozen (SHA-256 recorded) before any setup × outcome result was seen.", { x: 0.55, y: 6.05, w: 12.2, h: 0.4, fontSize: 16, color: HEX.mute });
s.addNotes("State the three research questions. Mention pre-registration: the analysis plan was frozen before looking at outcomes.");

// ---------------------------------------------------------------- 5 Data
pres.addSection({ title: "Data & measurement" });
s = content(`${M.rounds.toLocaleString()} rounds from ${M.events} S-tier events`, "Data & measurement");
[[M.maps.toLocaleString(), "Dust2 maps (2024–2026)"], [M.rounds.toLocaleString(), "CT rounds after sample rules"],
 [String(M.teams), "CT teams"], [M.seq.toLocaleString(), "consecutive-round sequences"]].forEach(([b, l], i) => stat(s, 0.55 + i * 3.1, 1.45, 2.9, b, l, i === 1 ? HEX.B : HEX.ink));
img(s, "summary/fig_sample_flow.png", 0.55, 3.05, 7.6, 2.9, "left");
card(s, 8.5, 3.1, 4.3, 3.7);
tb(s, "Adopted vs. our own work", { x: 8.75, y: 3.3, w: 3.9, h: 0.4, fontSize: 17, bold: true, fontFace: "Arial" });
bullets(s, ["Adopted: cs2-s-tier-demos cleaned tables (zhangx1ang 2026), TAGNet data & area map, Awpy radar image",
  "Ours: setup label & validation, all tests, calibration, predictive evaluation, data-quality fixes"],
  { x: 8.75, y: 3.8, w: 3.85, h: 2.9, fontSize: 14 });
tb(s, "Sample rules: legal score · CT positions at 10 s · ≥ 4 CTs alive · no pistol rounds", { x: 0.55, y: 6.2, w: 7.6, h: 0.5, fontSize: 13, color: HEX.mute });
s.addNotes("Data source, scale, sample flow, and the academic-integrity split between adopted and original work.");

// ---------------------------------------------------------------- 6 Data quality
s = content("Two data problems fixed, label verified, before any test", "Data & measurement");
const dq = [["8,540 of 8,547", "Dust2 plants were recorded as site B by the public bomb_site field", "Parser bug. We use the bomb-event table instead (A 5,081 / B 3,859).", HEX.A],
  ["72 → 69", "team names after merging aliases (virtus-pro / virtuspro / virtus.pro …)", "Prevents the same team appearing in training and test folds.", HEX.T],
  ["99.0%", "agreement of our setup label between two independently cleaned pipelines", "582 overlapping rounds with the TAGNet data.", HEX.ok]];
dq.forEach(([b, l, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.55, 3.9, 4.6);
  tb(s, b, { x: x + 0.3, y: 1.85, w: 3.3, h: 0.9, fontSize: 36, bold: true, color: col, fontFace: "Arial" });
  tb(s, l, { x: x + 0.3, y: 2.85, w: 3.3, h: 1.4, fontSize: 16, bold: true });
  tb(s, t, { x: x + 0.3, y: 4.35, w: 3.3, h: 1.6, fontSize: 15, color: HEX.mute });
});
s.addNotes("Data quality: the bomb_site bug in both public datasets; team-name aliases; and cross-pipeline agreement of the label.");

// ---------------------------------------------------------------- 7 Measurement
s = content("The setup label: ≥ 2 CTs in the B area, 10 s after freeze time", "Data & measurement");
img(s, "summary/fig_label_example.png", 0.55, 1.35, 5.2, 5.5, "left");
tb(s, "Why 10 seconds?", { x: 6.2, y: 1.5, w: 6.5, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["At 5 s players are still running from spawn", "By 20 s some CTs have already rotated"], { x: 6.2, y: 2.0, w: 6.5, h: 0.9, fontSize: 16 });
const kap = Object.fromEntries(K.E1_kappa.map(r => [r.comparison, r]));
const kRow = (lab, key) => { const r = Object.values(kap).find(x => x.comparison.startsWith(key)); return [lab, r ? f(100 * r.agreement, 1) + "%" : "—", r && r.kappa != null ? f(r.kappa, 2) : "—"]; };
const kt = [["Comparison", "Agreement", "Cohen's κ"], kRow("10 s vs 15 s", "S_10 vs S_15"), kRow("10 s vs 20 s", "S_10 vs S_20"), ["10 s vs TAGNet pipeline", "99.0%", "—"]];
s.addTable(kt.map((r, i) => r.map(c => ({ text: c, options: { bold: i === 0, fill: { color: i === 0 ? HEX.tint : "FFFFFF" } } }))),
  { x: 6.2, y: 3.1, w: 6.5, colW: [3.1, 1.7, 1.7], fontSize: 15, fontFace: "Calibri", color: HEX.ink, border: { type: "solid", pt: 0.75, color: HEX.line }, rowH: 0.42 });
tb(s, "Robustness: 15 s label, majority vote of 10/15/20 s, and unsupervised labels (k-means, GMM) give the same conclusions. Two team members independently rate 60 blinded maps drawn like the one on the left.",
  { x: 6.2, y: 5.05, w: 6.5, h: 1.5, fontSize: 15, color: HEX.mute });
s.addNotes("Define the label and justify 10 s. The kappa table shows stability; the strongest evidence is 99% agreement across two pipelines. Mention the blinded human check.");

// ---------------------------------------------------------------- 8 Methods
pres.addSection({ title: "Methods" });
s = content("Each question gets a test built for CS2", "Methods");
const me = [["RQ1", "Within-half comparison", "Linear probability model with match-half fixed effects, controlling equipment, score and overtime. Two-way clustered SEs (map × team). Equivalence test (TOST) with a ±5 pp margin.", HEX.B],
  ["RQ2", "Shuffle within economy", "Count setup switches in each sequence; compare with 10,000 permutations that shuffle only among rounds with the same economy state.", HEX.A],
  ["RQ3", "Beat the minimax baseline", "Map-grouped 10-fold CV. Baseline M2 = team habit + economy + this-map tendency. Only extra skill from recent history (M3) counts as exploitable.", HEX.T]];
me.forEach(([k, h, t, col], i) => {
  const x = 0.55 + i * 4.15; card(s, x, 1.5, 3.9, 4.1);
  tb(s, k, { x: x + 0.3, y: 1.75, w: 1.2, h: 0.5, fontSize: 22, bold: true, color: col, fontFace: "Arial" });
  tb(s, h, { x: x + 0.3, y: 2.3, w: 3.3, h: 0.5, fontSize: 18, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.3, y: 2.9, w: 3.3, h: 3.0, fontSize: 15 });
});
tb(s, "The three main hypotheses form one Holm-corrected family; everything else is labelled exploratory.", { x: 0.55, y: 5.95, w: 12.2, h: 0.4, fontSize: 15, color: HEX.mute });
s.addNotes("Walk through the three tests. Stress why fixed effects (team styles), why stratified permutation (economy), and why M2 is the right baseline (knowing a team's mix is not exploitable).");

// ---------------------------------------------------------------- 9 Calibration
s = content("Before using a test, we checked it on simulated data", "Methods");
img(s, "calibration/type1_dotplot.png", 0.55, 1.3, 8.6, 5.6, "left");
card(s, 9.4, 1.45, 3.4, 5.2);
tb(s, "Two lessons", { x: 9.65, y: 1.65, w: 3.0, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["Dropping fixed effects or economy strata makes tests fail — so both are necessary",
  "Our pre-registered lose-shift test had a 21.5% false-positive rate; we replaced it with a permutation test as the plan required",
  `Power: a ${f(H1.mde80_calibrated_pp, 1)} pp win-rate gap is detected 80% of the time`],
  { x: 9.65, y: 2.15, w: 2.95, h: 4.4, fontSize: 14 });
s.addNotes("Every reported test keeps about 5% false positives on data with the real structure. Grey points are negative controls that fail as expected; red is the test we dropped.");

// ---------------------------------------------------------------- 10 RQ0
pres.addSection({ title: "Results" });
s = content("Teams have clearly different styles", "Results");
img(s, "rq1/fig_rq0_forest.png", 0.55, 1.25, 9.4, 5.7, "left");
stat(s, 10.2, 1.6, 2.6, "19–57%", "B-heavy share across teams");
stat(s, 10.2, 3.3, 2.6, `σ = ${f(K.RQ0.sigma_team, 2)}`, "between-team SD (logit), p < 10⁻³⁰");
tb(s, "Minimax allows this: each team may have its own mix. The question is whether the mix is optimal.", { x: 10.2, y: 5.0, w: 2.6, h: 1.8, fontSize: 14, color: HEX.mute });
s.addNotes("RQ0: from magic (19%) to spirit (57%). Style is real, but style alone is not a violation of minimax.");

// ---------------------------------------------------------------- 11 RQ1
s = content(`RQ1  Both setups win equally often: gap ${pp(H1.beta_pp)}`, "Results");
img(s, "rq1/fig_rq1_primary.png", 0.55, 1.35, 12.2, 3.3);
[[pp(H1.beta_pp), "win-rate gap, B-heavy − A-heavy"], [`[${f(H1.ci95[0], 1)}, ${f(H1.ci95[1], 1)}]`, "95% CI (pp)"],
 [`p = ${f(H1.p_holm, 2)}`, "Holm-adjusted"], ["Equivalent", `within ±5 pp (TOST p = ${Number(H1.tost5_p).toExponential(0)})`]]
  .forEach(([b, l], i) => stat(s, 0.55 + i * 3.1, 4.95, 2.9, b, l, i === 3 ? HEX.ok : HEX.ink));
s.addNotes("Main result: inside the same match half, the B-heavy setup wins 0.12 pp more, with a 95% interval of about ±1.3 pp. That is well inside the ±5 pp equivalence band.");

// ---------------------------------------------------------------- 12 RQ1 robustness
s = content("RQ1 holds in all 16 alternative specifications", "Results");
img(s, "rq1/fig_rq1_robustness.png", 0.55, 1.25, 12.2, 5.7);
s.addNotes("Different label times, subsamples, clustering, years, conditional logit, leave-one-team-out: all intervals include 0 and stay inside ±5 pp.");

// ---------------------------------------------------------------- 13 RQ2
s = content("RQ2  Given the economy, setups are close to independent", "Results");
img(s, "rq2/fig_d_robustness.png", 0.55, 1.3, 8.6, 5.6, "left");
card(s, 9.4, 1.45, 3.4, 5.2);
stat(s, 9.65, 1.7, 3.0, pp(H2.effect_pp), "fewer switches than random");
stat(s, 9.65, 3.25, 3.0, `p = ${f(H2.p_holm, 2)}`, "Holm-adjusted (raw 0.042)");
tb(s, "Below what matters in practice, and it disappears with a 15 s label, a majority-vote label or full-buy rounds only: a fragile signal, not a finding.", { x: 9.65, y: 4.85, w: 2.95, h: 1.7, fontSize: 14, color: HEX.mute });
s.addNotes("Teams switch 0.7 pp less often than an economy-matched random order. Not significant after Holm, and it vanishes under reasonable alternatives.");

// ---------------------------------------------------------------- 14 RQ3
s = content("RQ3  Recent history adds almost no predictive power", "Results");
img(s, "rq3/skill_scores.png", 0.55, 1.3, 8.6, 5.6, "left");
card(s, 9.4, 1.45, 3.4, 5.2);
stat(s, 9.65, 1.7, 3.0, `${f(H3.LLS_pct, 3)}%`, "extra log-loss skill from history");
stat(s, 9.65, 3.25, 3.0, `≤ ${f(H3.ci_pct[1], 2)}%`, "upper 95% bound");
tb(s, `Team habit and the economy do predict setups — but those are allowed under minimax. Same result for unseen teams and when predicting a later year (${f(100 * MC["time_forward|M3 vs M2"].LLS, 3)}%).`, { x: 9.65, y: 4.85, w: 2.95, h: 1.7, fontSize: 14, color: HEX.mute });
s.addNotes("Allowed information improves prediction by about 1.7%. Adding the last two setups and the last result adds 0.03%, with an upper bound of 0.1%.");

// ---------------------------------------------------------------- 15 TAGNet
s = content("A prior 'history effect' was economy confounding", "Results");
img(s, "summary/fig_rq2e_confounding.png", 0.55, 1.25, 12.2, 5.75);
s.addNotes("TAGNet reported that defensive patterns depend on the previous round winner. With our label we reproduce the raw association, but once equipment is controlled the odds ratio is 1.03 and p = 0.57: losing teams are simply poorer.");

// ---------------------------------------------------------------- 16 RQ4
s = content("Terrorists react to what they see, not to what is predictable", "Results");
img(s, "summary/fig_rq4_response.png", 0.55, 1.25, 12.2, 5.75);
s.addNotes("RQ4, exploratory: the predicted setup does not change where T plants, but the actual setup does. That looks like in-round scouting, not pre-round exploitation. Only planted rounds are observed, so there is selection bias.");

// ---------------------------------------------------------------- 17 Multimap
pres.addSection({ title: "Robustness beyond Dust2" });
s = content("Mirage and Inferno: equal payoffs hold again", "Robustness beyond Dust2");
img(s, "multimap/fig_multimap.png", 0.55, 1.3, 8.9, 5.65, "left");
card(s, 9.7, 1.45, 3.1, 5.2);
tb(s, "Inferno", { x: 9.95, y: 1.65, w: 2.7, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
tb(s, `History adds ${f(MM.Inferno.LLS_M3vM2_pct, 2)}% skill (Holm p = ${f(MM.Inferno.H3_p_holm, 3)}). But surprising setups do not win more (p = ${f(MM.Inferno.RQ3b_p, 2)}).`, { x: 9.95, y: 2.1, w: 2.65, h: 2.2, fontSize: 15 });
tb(s, "Post-hoc, exploratory: setup definitions for Mirage and Inferno were chosen from position data only, after the Dust2 results.", { x: 9.95, y: 4.5, w: 2.65, h: 2.0, fontSize: 13, color: HEX.mute });
s.addNotes("Mirage and Inferno analysed separately. Equal payoffs hold on all three maps. Inferno is the one exception for predictability, but it does not translate into wins for the opponent.");

// ---------------------------------------------------------------- 18 Bayes & unsupervised
s = content("Different methods, same answer", "Robustness beyond Dust2");
img(s, "supplementary/bayes/fig_bayes.png", 0.55, 1.3, 8.9, 4.7, "left");
card(s, 9.7, 1.45, 3.1, 5.2);
stat(s, 9.95, 1.65, 2.7, "> 0.999", "posterior P(|gap| < 5 pp)", HEX.ok);
tb(s, `Bayesian hierarchical logit (NUTS). Mean-field VI understates the posterior SD by ${f(100 * (1 - bV.delta_sd_pp / bN.delta_sd_pp), 0)}%.`, { x: 9.95, y: 3.2, w: 2.65, h: 1.5, fontSize: 14 });
tb(s, "k-means and GMM setup labels (no threshold) also give equal payoffs.", { x: 9.95, y: 4.85, w: 2.65, h: 1.5, fontSize: 14 });
tb(s, "Supplementary analyses added after the main results; not part of the hypothesis family.", { x: 0.55, y: 6.2, w: 8.9, h: 0.5, fontSize: 13, color: HEX.mute });
s.addNotes("Course connection: Bayesian inference (L2), Laplace and variational approximation (L3), MCMC and a Markov transition model (L5), GMM/EM (T7). All agree with the frequentist results.");

// ---------------------------------------------------------------- 19 Conclusion
pres.addSection({ title: "Conclusion" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Conclusion" });
s.addText("Strong styles, no exploitable pattern", { placeholder: "title" });
s.addText("Professional CTs on 763 Dust2 maps behave as minimax predicts.", { placeholder: "body" });
const ans = [["Equal payoffs?", "Yes", `gap ${pp(H1.beta_pp)}, equivalent within ±5 pp`], ["Independent?", "Nearly", "weak, fragile sticking signal"],
  ["Exploitable from history?", "No", `≤ ${f(H3.ci_pct[1], 2)}% extra skill`]];
ans.forEach(([q, a, d], i) => {
  const y = 1.4 + i * 1.75;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.6, y, w: 4.2, h: 1.5, fill: { color: "243142" }, line: { color: "243142" }, rectRadius: 0.12 });
  tb(s, q, { x: 8.85, y: y + 0.15, w: 3.8, h: 0.35, fontSize: 14, color: "AEB9C6" });
  tb(s, a, { x: 8.85, y: y + 0.45, w: 3.8, h: 0.55, fontSize: 26, bold: true, color: "FFFFFF", fontFace: "Arial" });
  tb(s, d, { x: 8.85, y: y + 1.0, w: 3.8, h: 0.4, fontSize: 13, color: "C9D2DC" });
});
s.addNotes("Answer the three questions with numbers. Style is real and predictable, but it is the allowed part. Mention the side findings: the data bug and the TAGNet confound.");

// ---------------------------------------------------------------- 20 Limits
s = content("Limitations and future work", "Conclusion");
const lim = [["Payoff is the round result only", "Saved weapons and survivors affect later rounds."],
  ["The 10 s setup is a realised deployment", "It may already react to early T movement."],
  ["Observational data", "All results are associations."],
  ["T attack site seen only in planted rounds", "RQ4 and the 2 × 2 matrix carry selection bias."]];
lim.forEach(([h, t], i) => {
  const x = 0.55 + (i % 2) * 6.2, y = 1.5 + Math.floor(i / 2) * 1.9; card(s, x, y, 5.95, 1.65);
  dot(s, x + 0.3, y + 0.33, HEX.A);
  tb(s, h, { x: x + 0.7, y: y + 0.22, w: 5.0, h: 0.45, fontSize: 17, bold: true, fontFace: "Arial" });
  tb(s, t, { x: x + 0.7, y: y + 0.75, w: 5.0, h: 0.6, fontSize: 15, color: HEX.mute });
});
tb(s, "Next", { x: 0.55, y: 5.5, w: 3, h: 0.4, fontSize: 18, bold: true, fontFace: "Arial" });
bullets(s, ["Infer the attack site of unplanted rounds from T positions to estimate the full CT × T payoff matrix",
  "Explain why Inferno setups are more predictable, and validate the Mirage / Inferno labels by hand"],
  { x: 0.55, y: 5.95, w: 12.2, h: 1.0, fontSize: 16 });
s.addNotes("Close with limitations and two concrete next steps. Thank the audience.");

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
