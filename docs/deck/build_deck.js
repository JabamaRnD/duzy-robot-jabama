// Builds docs/deck/C03-inspect-before-you-kit.pptx
// Run: NODE_PATH=<dir with pptxgenjs, react-icons, react, react-dom, sharp> node build_deck.js
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const OUT = path.join(__dirname, "C03-inspect-before-you-kit.pptx");

const THEME = {
  name: "C03 Kitting",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2026", lt1: "FFFFFF", dk2: "4A5562", lt2: "F1F3F5",
    accent1: "E8692A", // Forgis orange
    accent2: "76B900", // NVIDIA green
    accent3: "2E6BD6", // terminal block blue
    accent4: "9AA3AD", // terminal block grey
    accent5: "D64541", // reject red
    accent6: "2B3038", // terminal block black
    hlink: "2E6BD6", folHlink: "6B4FBB",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "C03 Inspect before you kit";
pres.author = "Team C03";
const C = pres.SchemeColor;
const W = 13.333, M = 0.6;

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.2, w: 11.7, h: 1.5, fontSize: 48, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.85, w: 11.7, h: 1.0, fontSize: 20, color: C.accent4, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "SECTION",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 2.3, w: 4, h: 0.6, fontSize: 18, color: C.accent1, bold: true, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.9, w: 11.7, h: 1.2, fontSize: 40, bold: true, color: C.background1, fontFace: THEME.headFontFace, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.3, y: 6.95, w: 0.6, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M, h: 0.8, fontSize: 32, bold: true, color: C.text1, fontFace: THEME.headFontFace, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "C03 · Inspect before you kit", options: { x: M, y: 6.98, w: 6, h: 0.3, fontSize: 10, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 6.98, w: 0.45, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
});

// ---------- helpers ----------
async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
let objN = 0;
const nm = (s) => `${s}-${++objN}`;

function card(slide, x, y, w, h, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: 0.08, objectName: nm("card") });
}
// terminal-block chip: the deck's motif
function chip(slide, x, y, colorKey, h = 0.42, w = 0.17) {
  const map = { grey: C.accent4, black: C.accent6, blue: C.accent3, orange: C.accent1, green: C.accent2, red: C.accent5 };
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: map[colorKey] }, line: { color: map[colorKey], width: 0 }, rectRadius: 0.03, objectName: nm("chip") });
}
function txt(slide, text, opts) {
  slide.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top", objectName: nm("text") }, opts));
}
function pill(slide, text, x, y, w, fill = C.accent2, color = C.background1) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.3, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: 0.15, objectName: nm("pill") });
  txt(slide, text, { x, y, w, h: 0.3, fontSize: 11, bold: true, color, align: "center", valign: "middle" });
}
function bullets(items, size = 14, color = C.text1) {
  return items.map((t, i) => {
    const runs = Array.isArray(t) ? t : [{ text: t }];
    return runs.map((r, j) => ({ text: r.text, options: Object.assign({ fontSize: size, color, bullet: j === 0 ? { indent: 14 } : undefined, paraSpaceAfter: 6, breakLine: j === runs.length - 1 && i < items.length - 1 }, r.options || {}) }));
  }).flat();
}
function iconCircle(slide, data, x, y, d = 0.6, fill = C.text1) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: nm("iconbg") });
  slide.addImage({ data, x: x + d * 0.22, y: y + d * 0.22, w: d * 0.56, h: d * 0.56, objectName: nm("icon") });
}
function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}
function section(num, title, sectionName) {
  pres.addSection({ title: sectionName });
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: sectionName });
  s.addText(num, { placeholder: "body" });
  s.addText(title, { placeholder: "title" });
  ["grey", "grey", "black", "black", "blue"].forEach((c, i) => chip(s, 0.8 + i * 0.3, 1.5, c, 0.55, 0.2));
  return s;
}

(async () => {
  const I = {
    eye: await icon(fa.FaEye, "FFFFFF"),
    search: await icon(fa.FaMagnifyingGlass, "FFFFFF"),
    robot: await icon(fa.FaRobot, "FFFFFF"),
    brain: await icon(fa.FaBrain, "FFFFFF"),
    ruler: await icon(fa.FaRulerHorizontal, "FFFFFF"),
    cam: await icon(fa.FaCamera, "FFFFFF"),
    gauge: await icon(fa.FaGaugeHigh, "FFFFFF"),
    film: await icon(fa.FaFilm, "FFFFFF"),
    gamepad: await icon(fa.FaGamepad, "FFFFFF"),
    stop: await icon(fa.FaHand, "FFFFFF"),
    cube: await icon(fa.FaCube, "FFFFFF"),
    gavel: await icon(fa.FaGavel, "FFFFFF"),
    bolt: await icon(fa.FaBolt, "FFFFFF"),
    chat: await icon(fa.FaComments, "FFFFFF"),
    print: await icon(fa.FaPrint, "FFFFFF"),
    chart: await icon(fa.FaChartLine, "FFFFFF"),
    users: await icon(fa.FaUsers, "FFFFFF"),
  };

  // ======================= 1. Title =======================
  pres.addSection({ title: "Brief" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Brief" });
  s.addText("Inspect before you kit", { placeholder: "title" });
  s.addText("C03 Switchgear kitting with defect rejection · team concept, options and plan\nForgis × NVIDIA robot hackathon · 12–13 December 2026", { placeholder: "body" });
  ["grey", "grey", "black", "black", "blue"].forEach((c, i) => chip(s, 0.8 + i * 0.36, 1.05, c, 0.75, 0.24));
  chip(s, 0.8 + 5 * 0.36 + 0.3, 1.05, "red", 0.75, 0.24);
  txt(s, "5 in the kit, defects out", { x: 3.6, y: 1.25, w: 5, h: 0.4, fontSize: 14, color: C.accent4, valign: "middle" });
  s.addNotes("Goal of this session: agree on one concept, the MVP, which options we pursue, and who owns what before the clock runs.");

  // ======================= 2. Challenge =======================
  s = content("The challenge on one page", "Brief");
  card(s, M, 1.45, 7.6, 5.25);
  txt(s, "The task", { x: M + 0.3, y: 1.65, w: 7, h: 0.4, fontSize: 20, bold: true });
  chip(s, M + 0.3, 2.25, "grey"); chip(s, M + 0.52, 2.25, "black"); chip(s, M + 0.74, 2.25, "blue");
  txt(s, [{ text: "Kit: ", options: { bold: true } }, { text: "exactly five blocks in the kit bin, colours as instructed (e.g. 2 grey, 2 black, 1 blue)" }], { x: M + 1.15, y: 2.2, w: 6.2, h: 0.6, fontSize: 15 });
  chip(s, M + 0.3, 3.05, "red");
  txt(s, [{ text: "Defects: ", options: { bold: true } }, { text: "every defective block we pick goes into the reject bin" }], { x: M + 1.15, y: 3.0, w: 6.2, h: 0.6, fontSize: 15 });
  txt(s, "Three bins: source (cluttered) → kit bin, reject bin", { x: M + 0.3, y: 3.85, w: 7, h: 0.35, fontSize: 14, color: C.text2 });
  txt(s, "Demo rules", { x: M + 0.3, y: 4.45, w: 7, h: 0.4, fontSize: 20, bold: true });
  s.addText(bullets([
    "10 minutes per team, live, fully autonomous, unlimited tries",
    "We choose the content: we design the scenario",
    "Final: best team per challenge demos again",
  ], 15), { x: M + 0.3, y: 4.95, w: 7, h: 1.6, isTextBox: true, margin: 0, valign: "top", objectName: nm("t") });

  card(s, 8.55, 1.45, 4.18, 2.45, C.text1);
  txt(s, "REASONABLE GOAL", { x: 8.85, y: 1.65, w: 3.6, h: 0.3, fontSize: 12, bold: true, color: C.accent2 });
  txt(s, "A correct kit of five, with no defective item in it", { x: 8.85, y: 2.05, w: 3.6, h: 1.6, fontSize: 20, bold: true, color: C.background1 });
  card(s, 8.55, 4.1, 4.18, 2.6, C.accent1);
  txt(s, "STRETCH GOAL", { x: 8.85, y: 4.3, w: 3.6, h: 0.3, fontSize: 12, bold: true, color: C.text1 });
  txt(s, "New kit instructions, and/or rejecting a defect it has never seen", { x: 8.85, y: 4.7, w: 3.6, h: 1.8, fontSize: 20, bold: true, color: C.background1 });

  // ======================= 3. Scoring =======================
  s = content("How we are scored, and what it means for us", "Brief");
  const crit = [
    ["Demonstration", "Best result, tries and successes", "Hit the reasonable goal reliably, then show both stretch goals live"],
    ["Run quality", "Smooth, fast, consistent, recovers", "Measure success rate; build retry and recovery into every skill"],
    ["Pipeline", "NVIDIA tools that feed the final policy", "GR00T policy trained on Flora-cleaned, Cosmos-augmented demos"],
    ["UI", "Easy to start, stop and monitor", "One web page: instruction box, start/stop, live kit and inspection cards"],
    ["Creativity", "Anything beyond the brief", "Explained verdicts, defect heatmaps, judge-chosen kits and defects"],
  ];
  const rows = [[
    { text: "Criterion", options: { bold: true, color: C.background1, fill: { color: C.text1 } } },
    { text: "Judges look for", options: { bold: true, color: C.background1, fill: { color: C.text1 } } },
    { text: "Our answer", options: { bold: true, color: C.background1, fill: { color: C.text1 } } },
  ]].concat(crit.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: j === 0, fill: { color: i % 2 ? C.background1 : C.background2 } } }))));
  s.addTable(rows, { x: M, y: 1.45, w: 12.13, colW: [2.2, 4.0, 5.93], fontSize: 14, color: C.text1, rowH: 0.52, border: { type: "none" }, margin: [4, 8, 4, 8], valign: "middle", objectName: nm("table") });
  card(s, M, 5.0, 12.13, 1.6, C.text1);
  iconCircle(s, I.bolt, M + 0.3, 5.45, 0.7, C.accent1);
  txt(s, [
    { text: "The pipeline criterion only counts NVIDIA tools that feed the final policy. ", options: { bold: true, color: C.background1 } },
    { text: "A purely scripted robot can win the demo and still lose a whole criterion. A learned policy alone is risky. So we build a hybrid: learned where it scores, engineered where it must not fail.", options: { color: C.background1 } },
  ], { x: M + 1.3, y: 5.2, w: 10.6, h: 1.25, fontSize: 15, valign: "middle" });

  // ======================= 4. Cell facts =======================
  s = content("What the cell really gives us (cell-api source)", "Brief");
  const facts = [
    [I.cam, "RGB only, no depth", "JPEG frames pulled one at a time. Recordings 640×480 at ~15 fps", C.accent5],
    [I.ruler, "Gripper width, no gripper force", "gripper_move(width, force) returns width and holding: a free gauge", C.accent2],
    [I.gauge, "Servo capped at 0.5 rad/s", "Joint targets only, ≤0.1 rad from current, ~0.1 s lag", C.accent1],
    [I.film, "Recordings are MCAP, not LeRobot", "We write the MCAP → LeRobot v2 converter for GR00T", C.accent1],
    [I.gamepad, "Teleop: SpaceMouse or DualShock", "Plugged into the cell PC, 3 or 10 cm/s, labels success/failure", C.accent3],
    [I.stop, "No software e-stop", "Physical e-stop by staff; stop() works from any thread", C.accent5],
  ];
  facts.forEach((f, i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = M + col * 4.1, y = 1.45 + row * 1.75;
    card(s, x, y, 3.9, 1.55);
    iconCircle(s, f[0], x + 0.2, y + 0.25, 0.6, f[3]);
    txt(s, f[1], { x: x + 0.95, y: y + 0.2, w: 2.8, h: 0.5, fontSize: 15, bold: true, valign: "middle" });
    txt(s, f[2], { x: x + 0.95, y: y + 0.72, w: 2.8, h: 0.75, fontSize: 13, color: C.text2 });
  });
  txt(s, [
    { text: "Ask the organisers in hour 0: ", options: { bold: true } },
    { text: "camera names and mounts · is our WSG 50 a width/force gripper in the API · is servo in capabilities() on the 850 · may we mount our own camera and light · what do the real blocks and defects look like" },
  ], { x: M, y: 5.05, w: 12.13, h: 1.0, fontSize: 14, color: C.text1 });
  txt(s, "Tested by the author only on UR12e cells: the UFactory 850 and WSG 50 are not mentioned anywhere. Check capabilities() first.", { x: M, y: 6.1, w: 12.13, h: 0.6, fontSize: 12, color: C.text2, italic: true });

  // ======================= Section: Concept =======================
  section("01", "Main concept", "Concept");

  // 6. Big idea
  s = content("Big idea: inspect every block before the kit", "Concept");
  txt(s, "Agents orchestrate, controllers execute. The same split NVIDIA showed for agentic robotics.", { x: M, y: 1.3, w: 12.13, h: 0.45, fontSize: 16, color: C.text2, italic: true });
  const pillars = [
    [I.eye, "LOOK", "Overhead camera segments the bin, reads colours, and picks the most isolated block of a colour the kit still needs", C.accent3],
    [I.search, "INSPECT", "Block is shown to a 3D-printed inspection station: width gauge, close-up multi-view vision, one-class anomaly model", C.accent1],
    [I.brain, "DECIDE", "Agent keeps the kit state, applies 'when in doubt, reject', and Cosmos Reason explains every verdict in words", C.accent2],
    [I.robot, "ACT", "GR00T N1.7 skills for pick and place, fine-tuned on our demos. A scripted skill with the same interface as fallback", C.text1],
  ];
  pillars.forEach((p, i) => {
    const x = M + i * 3.07;
    card(s, x, 2.0, 2.87, 4.55);
    iconCircle(s, p[0], x + 0.3, 2.3, 0.8, p[4]);
    txt(s, p[1], { x: x + 0.3, y: 3.3, w: 2.3, h: 0.45, fontSize: 20, bold: true });
    txt(s, p[2], { x: x + 0.3, y: 3.85, w: 2.35, h: 2.5, fontSize: 14, color: C.text2 });
  });

  // 7. Architecture
  s = content("System architecture", "Concept");
  function box(slide, x, y, w, h, title, sub, fill, tcolor = C.background1) {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: 0.08, objectName: nm("box") });
    txt(slide, title, { x: x + 0.15, y: y + 0.1, w: w - 0.3, h: 0.35, fontSize: 14, bold: true, color: tcolor });
    if (sub) txt(slide, sub, { x: x + 0.15, y: y + 0.45, w: w - 0.3, h: h - 0.5, fontSize: 12, color: tcolor });
  }
  function arrow(slide, x1, y1, x2, y2) {
    slide.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001, flipH: x2 < x1, flipV: y2 < y1, line: { color: HEX.dk2, width: 1.5, endArrowType: "triangle" }, objectName: nm("arrow") });
  }
  box(s, M, 1.45, 3.2, 1.25, "Web UI", "Kit instruction, start / stop, live kit, inspection cards", C.accent1);
  box(s, 4.35, 1.45, 4.6, 1.25, "Orchestrator agent", "Kit state machine + Cosmos Reason 2: parse instruction, explain verdicts", C.text1);
  box(s, 9.55, 1.45, 3.18, 1.25, "Safety layer", "Workspace limits, timeouts, stop() thread", C.accent5);
  arrow(s, 3.8, 2.07, 4.35, 2.07);
  arrow(s, 8.95, 2.07, 9.55, 2.07);
  // tools row
  box(s, M, 3.25, 3.85, 1.6, "Perception (overhead)", "Segmentation (SAM 2 / YOLO-seg) + Lab colour → candidate blocks, isolation score", C.accent3);
  box(s, 4.7, 3.25, 3.85, 1.6, "Inspection station", "Width gauge + 4-view close-up → AnomalyDINO / PatchCore score + heatmap", C.accent1);
  box(s, 8.8, 3.25, 3.93, 1.6, "Skills", "pick(block), present(), place(bin): GR00T N1.7 policy, scripted twin as fallback", C.accent2, C.text1);
  arrow(s, 6.65, 2.7, 2.5, 3.25); arrow(s, 6.65, 2.7, 6.65, 3.25); arrow(s, 6.65, 2.7, 10.75, 3.25);
  box(s, M, 5.4, 12.13, 1.25, "cell-api → Jetson gateway → UFactory 850 + Schunk WSG 50 + cameras", "move_j / move_l / servo, gripper_move, image(cam), record_start / jog_start for data collection", C.background2, C.text1);
  arrow(s, 2.5, 4.85, 2.5, 5.4); arrow(s, 6.65, 4.85, 6.65, 5.4); arrow(s, 10.75, 4.85, 10.75, 5.4);

  // 8. Per-block loop
  s = content("The per-block loop", "Concept");
  const steps = [
    ["1", "Scan", "Overhead image → masks, colours, isolation"],
    ["2", "Choose", "Colour still needed? Most isolated block. Else nudge to singulate"],
    ["3", "Pick", "GR00T or scripted grasp; check grip_detected and width"],
    ["4", "Inspect", "Drop in nest, 4 views, anomaly score, colour re-check"],
    ["5", "Decide", "OK → kit · defect or unsure → reject · wrong colour → back"],
    ["6", "Place + verify", "Place, re-count kit from overhead, update UI"],
  ];
  steps.forEach((st, i) => {
    const x = M + i * 2.04;
    card(s, x, 1.6, 1.86, 2.9, i === 4 ? C.text1 : C.background2);
    const dark = i === 4;
    txt(s, st[0], { x: x + 0.2, y: 1.75, w: 1.4, h: 0.6, fontSize: 30, bold: true, color: dark ? C.accent2 : C.accent1 });
    txt(s, st[1], { x: x + 0.2, y: 2.4, w: 1.55, h: 0.45, fontSize: 16, bold: true, color: dark ? C.background1 : C.text1 });
    txt(s, st[2], { x: x + 0.2, y: 2.9, w: 1.55, h: 1.5, fontSize: 14, color: dark ? C.background1 : C.text2 });
  });
  txt(s, "Loop until the kit matches the instruction, then a final overhead check of both bins.", { x: M, y: 4.9, w: 12.13, h: 0.45, fontSize: 18, bold: true });
  txt(s, "Every step logs an event (image, scores, decision, time). The UI and the judge's pipeline report are built from this log.", { x: M, y: 5.45, w: 12.13, h: 0.7, fontSize: 15, color: C.text2 });

  // 9. Core features
  s = content("Core features: the MVP for Saturday evening", "Concept");
  const core = [
    ["Cell bring-up", "cell-api connected, cameras named, hand-eye calibration < 1 mm"],
    ["Colour perception", "Segment blocks, classify grey / black / blue in Lab space, white-balance card in view"],
    ["Scripted pick and place", "Top-down grasp on the mask's short axis, verified by grip and width"],
    ["Inspection station v1", "Printed nest + light + camera; 1 view; width gate"],
    ["Defect gate", "One-class anomaly model trained on good blocks only"],
    ["Kit logic", "Instruction → target counts; kit / reject / return; final verify"],
    ["UI v1", "Start, stop, instruction box, live camera, kit progress"],
    ["Data recording", "Teleop demos via jog + record, MCAP → LeRobot converter"],
  ];
  core.forEach((c, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = M + col * 6.15, y = 1.45 + row * 1.32;
    card(s, x, y, 5.95, 1.15);
    chip(s, x + 0.25, y + 0.35, ["grey", "black", "blue", "grey", "red", "black", "orange", "blue"][i]);
    txt(s, c[0], { x: x + 0.65, y: y + 0.15, w: 5.1, h: 0.38, fontSize: 15, bold: true });
    txt(s, c[1], { x: x + 0.65, y: y + 0.55, w: 5.1, h: 0.55, fontSize: 13, color: C.text2 });
  });

  // ======================= Section: NVIDIA pipeline =======================
  section("02", "The NVIDIA pipeline", "NVIDIA pipeline");

  // 11. Pipeline mapped
  s = content("The example pipeline, mapped to our task", "NVIDIA pipeline");
  const pipe = [
    ["01", "Collect demos", "cell-api jog + record", "60–100 teleop episodes, ~30% defects to reject", true],
    ["02", "Prepare data", "Flora + converter", "Split into sub-tasks, caption, score 1–5, drop bad demos", true],
    ["03", "Augment", "Cosmos 3 / Transfer 2.5", "Re-render lighting, table, distractors", true],
    ["04", "Simulate", "Isaac Sim 6.2 / Lab 3.0", "Digital twin; AutoData for synthetic demos", false],
    ["05", "Train policy", "GR00T N1.7", "Fine-tune as a new embodiment, 1× H100, 1–3 h", true],
    ["06", "Refine with RL", "Isaac Lab 3.0", "Optional, only if the sim scene works", false],
    ["07", "Deploy", "policy_loop.py + agent", "GR00T server → cell-api servo, no human input", true],
  ];
  pipe.forEach((p, i) => {
    const x = M + i * 1.75, w = 1.6;
    const fill = i === 6 ? C.text1 : C.background2, dark = i === 6;
    card(s, x, 1.5, w, 4.2, fill);
    txt(s, p[0], { x: x + 0.15, y: 1.65, w: 1.3, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
    txt(s, p[1], { x: x + 0.15, y: 2.0, w: 1.35, h: 0.7, fontSize: 15, bold: true, color: dark ? C.background1 : C.text1 });
    txt(s, p[2], { x: x + 0.15, y: 2.75, w: 1.35, h: 0.75, fontSize: 12, bold: true, color: dark ? C.accent2 : C.accent2 });
    txt(s, p[3], { x: x + 0.15, y: 3.5, w: 1.35, h: 1.6, fontSize: 12, color: dark ? C.background1 : C.text2 });
    pill(s, p[4] ? "CORE" : "OPTIONAL", x + 0.15, 5.25, 1.3, p[4] ? C.accent2 : C.accent4, p[4] ? C.text1 : C.background1);
  });
  txt(s, "Story for the judges: one data flywheel. Every demo we record goes through Flora and Cosmos before GR00T sees it, and we show the before/after numbers.", { x: M, y: 5.95, w: 12.13, h: 0.7, fontSize: 14, color: C.text2 });

  // 12. Tool verdicts
  s = content("Which NVIDIA tools we use, maybe use, or only mention", "NVIDIA pipeline");
  const cols = [
    ["USE", C.accent2, C.text1, [
      ["GR00T N1.7", "Core policy. A public UF850 fine-tune exists as a template"],
      ["Flora", "Labels, sub-task splits and rewards for our demos"],
      ["Cosmos Reason 2", "Free API: parse kit instructions, explain defects"],
      ["Cosmos Transfer", "Appearance augmentation of demo videos"],
    ]],
    ["MAYBE", C.accent1, C.background1, [
      ["Isaac Sim / Lab 3.0", "No UF850 asset: URDF import, 6–10 h"],
      ["AutoData", "Hundreds of sim demos from ~10, if sim exists"],
      ["AnomalyGen / Replicator", "Synthetic defects for a detector"],
      ["NuRec", "Phone scan of our cell as a digital twin"],
    ]],
    ["MENTION ONLY", C.accent4, C.background1, [
      ["Cosmos Policy", "8× H100 × 48 h to train: out of reach"],
      ["GR00T 2", "Announced, no weights found yet"],
      ["Isaac ROS 5", "A day of ROS 2 integration"],
      ["Cosmos Curator", "Built for millions of clips, we have ~100"],
    ]],
  ];
  cols.forEach((c, i) => {
    const x = M + i * 4.1;
    pill(s, c[0], x, 1.45, 1.8, c[1], c[2]);
    c[3].forEach((t, j) => {
      const y = 1.95 + j * 1.15;
      card(s, x, y, 3.9, 1.0);
      txt(s, t[0], { x: x + 0.2, y: y + 0.1, w: 3.5, h: 0.35, fontSize: 15, bold: true });
      txt(s, t[1], { x: x + 0.2, y: y + 0.47, w: 3.5, h: 0.5, fontSize: 12, color: C.text2 });
    });
  });
  txt(s, "Versions as of 12 Dec 2026: Cosmos 3 (Jun), Isaac Sim 6.2 (Oct), Isaac Lab 3.0 (Oct), Flora (Oct). Check the NVIDIA support table on Saturday morning.", { x: M, y: 6.6, w: 12.13, h: 0.3, fontSize: 11, color: C.text2, italic: true });

  // 13. Budget
  s = content("€1000 of GPU: time is our constraint, not money", "NVIDIA pipeline");
  s.addChart(pres.charts.BAR, [{
    name: "EUR", labels: ["GR00T fine-tunes (H100)", "Inference server (L40S)", "Isaac Sim (L40S)", "Cosmos augmentation (H100)", "Flora labelling (H100)", "Reserve"],
    values: [100, 50, 45, 30, 20, 755],
  }], {
    x: M, y: 1.45, w: 7.6, h: 5.2, barDir: "bar", chartColors: [HEX.accent2, HEX.accent2, HEX.accent2, HEX.accent2, HEX.accent2, HEX.accent4],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "€#,##0", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: HEX.dk1,
    catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: HEX.dk1, valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, catAxisOrientation: "maxMin", objectName: "budget-chart",
  });
  card(s, 8.6, 1.45, 4.13, 2.4, C.text1);
  txt(s, "~€245", { x: 8.9, y: 1.6, w: 3.6, h: 1.0, fontSize: 54, bold: true, color: C.accent2 });
  txt(s, "planned spend at Brev prices (H100 ≈ $2/h, L40S ≈ $1.5/h)", { x: 8.9, y: 2.65, w: 3.6, h: 0.9, fontSize: 14, color: C.background1 });
  s.addText(bullets([
    "Spin up the H100 on Saturday morning, not at night",
    "Run two GR00T fine-tunes in parallel: with and without augmentation",
    "Cosmos Reason runs free on build.nvidia.com",
  ], 14), { x: 8.6, y: 4.1, w: 4.13, h: 2.5, isTextBox: true, margin: 0, valign: "top", objectName: nm("t") });

  // ======================= Section: Options =======================
  section("03", "Options and stretch goals", "Options");

  // 15. Control options
  s = content("Option 1: how the robot moves", "Options");
  const opts = [
    ["A · Scripted", "Perception + fixed grasp poses + move_l", ["Most reliable, ready first", "Near-zero pipeline score", "Brittle to clutter"], C.accent4, false],
    ["B · End-to-end GR00T", "One VLA policy for the whole task", ["Maximum pipeline story", "100+ demos, slow under 0.5 rad/s cap", "Hard to debug live"], C.accent3, false],
    ["C · Hybrid (recommended)", "Agent + GR00T skills + scripted twin", ["GR00T does pick and place", "Engineered inspection and logic", "Switch per skill if the policy fails"], C.accent2, true],
  ];
  opts.forEach((o, i) => {
    const x = M + i * 4.1;
    card(s, x, 1.45, 3.9, 4.2, o[4] ? C.text1 : C.background2);
    chip(s, x + 0.3, 1.75, ["grey", "blue", "green"][i], 0.5, 0.2);
    txt(s, o[0], { x: x + 0.65, y: 1.7, w: 3.1, h: 0.6, fontSize: 17, bold: true, color: o[4] ? C.background1 : C.text1, valign: "middle" });
    txt(s, o[1], { x: x + 0.3, y: 2.45, w: 3.35, h: 0.7, fontSize: 14, italic: true, color: o[4] ? C.accent4 : C.text2 });
    s.addText(bullets(o[2], 16, o[4] ? C.background1 : C.text1), { x: x + 0.3, y: 3.25, w: 3.35, h: 2.6, isTextBox: true, margin: 0, valign: "top", objectName: nm("t") });
  });
  txt(s, "Rule: every skill has the same function signature in both versions, so the agent never knows which one ran. We demo GR00T wherever its measured success rate beats the script.", { x: M, y: 5.9, w: 12.13, h: 0.7, fontSize: 15, color: C.text2 });

  // 16. Defect detection
  s = content("Option 2: how we catch defects, as layered gates", "Options");
  const gates = [
    ["Gate 1", "Colour", "Lab colour stats on the masked block, grey card for white balance", C.accent3, "cheap"],
    ["Gate 2", "Width gauge", "Close at 5–10 N, read width: flash, warp, double pick, miss", C.accent1, "free, physical"],
    ["Gate 3", "One-class anomaly", "AnomalyDINO / PatchCore trained on good blocks only, per colour and view", C.accent2, "unseen defects"],
    ["Gate 4", "Explain", "Cosmos Reason 2 describes the defect for the UI, never the gate", C.text1, "creativity"],
  ];
  gates.forEach((g, i) => {
    const y = 1.45 + i * 1.2, w = 8.0 - i * 0.6;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M + i * 0.3, y, w, h: 1.0, fill: { color: g[3] }, line: { color: g[3], width: 0 }, rectRadius: 0.08, objectName: nm("gate") });
    const tc = i === 1 || i === 2 ? C.text1 : C.background1;
    txt(s, g[0] + " · " + g[1], { x: M + i * 0.3 + 0.25, y: y + 0.1, w: w - 0.5, h: 0.38, fontSize: 16, bold: true, color: tc });
    txt(s, g[2], { x: M + i * 0.3 + 0.25, y: y + 0.5, w: w - 0.5, h: 0.45, fontSize: 13, color: tc });
  });
  card(s, 9.0, 1.45, 3.73, 4.6, C.background2);
  txt(s, "When in doubt, reject", { x: 9.25, y: 1.65, w: 3.3, h: 0.8, fontSize: 20, bold: true, color: C.accent5 });
  txt(s, "A false reject costs a few seconds: there are spare blocks. A false accept fails the whole run. So the threshold is set for zero false accepts on our printed defect set, not for accuracy.", { x: 9.25, y: 2.5, w: 3.3, h: 3.4, fontSize: 14 });
  txt(s, "Benchmarks: PatchCore 99.6% image AUROC on MVTec AD; AnomalyDINO 96.6% from one good image. VLMs reach only ~75% on defect benchmarks (MMAD), so they explain rather than decide.", { x: M, y: 6.25, w: 12.13, h: 0.6, fontSize: 12, color: C.text2, italic: true });

  // 17. Inspection station
  s = content("Option 3: a station that sees small defects", "Options");
  card(s, M, 1.45, 3.9, 2.4, C.background2);
  txt(s, "3 px/mm", { x: M + 0.3, y: 1.6, w: 3.4, h: 0.95, fontSize: 48, bold: true, color: C.accent5 });
  txt(s, "Overhead camera, 600 mm field on 1920 px. A 2 mm defect is ~6 px: marginal. At 640×480 it is ~2 px: invisible.", { x: M + 0.3, y: 2.55, w: 3.4, h: 1.2, fontSize: 13, color: C.text2 });
  card(s, M, 4.05, 3.9, 2.6, C.text1);
  txt(s, "40 px/mm", { x: M + 0.3, y: 4.2, w: 3.4, h: 0.95, fontSize: 48, bold: true, color: C.accent2 });
  txt(s, "Station camera, 60 mm field on 2448 px. A 2 mm defect is ~80 px; a 0.2 mm crack ~8 px.", { x: M + 0.3, y: 5.15, w: 3.4, h: 1.3, fontSize: 13, color: C.background1 });
  const station = [
    [I.print, "Printed nest", "Chamfered lead-ins, 0.3 mm clearance: the block always sits in the same pose, so one model per view"],
    [I.bolt, "Controlled light", "Diffuse dome for colour and missing features, low-angle ring for cracks, backlight for silhouette; shroud blocks room light"],
    [I.cam, "Own camera, our laptop", "USB macro camera read directly, not through the gateway; needs organiser OK"],
    [I.cube, "Four views", "Rotate J6 or a cheap turntable, regrasp to see faces the fingers hid; crop tight, models resize to 224–448 px"],
  ];
  station.forEach((st, i) => {
    const y = 1.45 + i * 1.3;
    iconCircle(s, st[0], 4.85, y + 0.1, 0.65, C.accent1);
    txt(s, st[1], { x: 5.7, y, w: 7.0, h: 0.38, fontSize: 16, bold: true });
    txt(s, st[2], { x: 5.7, y: y + 0.4, w: 7.0, h: 0.8, fontSize: 14, color: C.text2 });
  });

  // 18. Data plan
  s = content("Option 4: where the training data comes from", "Options");
  const data = [
    ["60–100", "real teleop demos", "SpaceMouse jog + record. One instruction per episode: 'pick the blue block', 'place in reject'. ~30% defect cases"],
    ["×3", "with Cosmos augmentation", "Re-render ~30% of clips with new lighting and table. Appearance only, so the actions stay valid"],
    ["+500", "synthetic, if sim works", "Isaac Lab scene + AutoData from ~10 sim demos. Co-train real + sim"],
  ];
  data.forEach((d, i) => {
    const x = M + i * 4.1;
    card(s, x, 1.45, 3.9, 3.3, i === 0 ? C.text1 : C.background2);
    txt(s, d[0], { x: x + 0.3, y: 1.6, w: 3.4, h: 0.95, fontSize: 48, bold: true, color: i === 0 ? C.accent2 : C.accent1 });
    txt(s, d[1], { x: x + 0.3, y: 2.55, w: 3.4, h: 0.4, fontSize: 16, bold: true, color: i === 0 ? C.background1 : C.text1 });
    txt(s, d[2], { x: x + 0.3, y: 3.0, w: 3.35, h: 1.65, fontSize: 13, color: i === 0 ? C.background1 : C.text2 });
  });
  s.addText(bullets([
    [{ text: "Narrow the skill: ", options: { bold: true } }, { text: "GR00T learns pick and place on single blocks, not the whole kitting logic. Fewer demos, higher success." }],
    [{ text: "Copy a template: ", options: { bold: true } }, { text: "a public GR00T N1.7 UF850 pick-place fine-tune (101 demos, base + wrist cam) gives us modality.json and hyper-parameters." }],
    [{ text: "Measure it: ", options: { bold: true } }, { text: "20 trials per variant, success rate on a whiteboard. Numbers beat adjectives for the run-quality criterion." }],
  ], 14), { x: M, y: 5.0, w: 12.13, h: 1.8, isTextBox: true, margin: 0, valign: "top", objectName: nm("t") });

  // 19. Stretch
  s = content("Stretch goals and creativity", "Options");
  const stretch = [
    [I.chat, "New kit instructions", "Judge types or says 'three blue, one grey, one black'. Cosmos Reason turns it into counts; the agent replans live", "STRETCH", C.accent1],
    [I.search, "Never-seen defects", "One-class model flags anything unlike a good block. Judge picks a mystery defect from a printed box", "STRETCH", C.accent1],
    [I.gavel, "Explained verdicts", "Each rejected block gets a heatmap and a one-line reason in the UI and in a downloadable QA log", "CREATIVITY", C.accent2],
    [I.robot, "Recovery", "Drop, double pick, wrong colour in kit: detect from width and overhead check, then fix it", "RUN QUALITY", C.accent3],
    [I.cube, "Digital twin", "NuRec phone scan of our cell in Isaac Sim, replaying the live run", "PIPELINE", C.accent2],
    [I.chart, "Live metrics", "Cycle time per block, success rate and reject reasons on the dashboard", "UI", C.accent3],
  ];
  stretch.forEach((st, i) => {
    const col = i % 3, row = Math.floor(i / 3);
    const x = M + col * 4.1, y = 1.45 + row * 2.65;
    card(s, x, y, 3.9, 2.45);
    iconCircle(s, st[0], x + 0.25, y + 0.25, 0.6, st[4]);
    pill(s, st[3], x + 2.35, y + 0.4, 1.35, st[4], st[4] === C.accent2 ? C.text1 : C.background1);
    txt(s, st[1], { x: x + 0.25, y: y + 1.0, w: 3.45, h: 0.4, fontSize: 16, bold: true });
    txt(s, st[2], { x: x + 0.25, y: y + 1.4, w: 3.45, h: 1.0, fontSize: 13, color: C.text2 });
  });

  // 20. Demo scenario
  s = content("Our 10-minute demo, designed by us", "Options");
  const demo = [
    ["0–1", "Setup", "UI tour: instruction box, start, stop, live cameras. Pipeline summary on screen"],
    ["1–4", "Run 1: reasonable goal", "2 grey · 2 black · 1 blue from a cluttered bin with 3 seeded defects"],
    ["4–6", "Run 2: judge's kit", "A judge types a new instruction; the agent replans without restart"],
    ["6–8", "Run 3: mystery defect", "A judge picks a defect we never trained on; it lands in reject with a heatmap"],
    ["8–10", "Disturbance + numbers", "A judge moves a block or adds one to the kit; the system notices and fixes it. Close on success rates"],
  ];
  demo.forEach((d, i) => {
    const y = 1.45 + i * 1.03;
    card(s, M, y, 12.13, 0.88, i % 2 ? C.background1 : C.background2);
    txt(s, d[0] + " min", { x: M + 0.25, y, w: 1.4, h: 0.88, fontSize: 16, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d[1], { x: M + 1.7, y, w: 3.3, h: 0.88, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d[2], { x: M + 5.1, y, w: 6.85, h: 0.88, fontSize: 14, color: C.text2, valign: "middle" });
  });
  txt(s, "Unlimited tries: if run 1 fails, we restart from the UI with one click. Rehearse the full 10 minutes three times on Sunday.", { x: M, y: 6.6, w: 12.13, h: 0.35, fontSize: 13, color: C.text2, italic: true });

  // ======================= Section: Plan =======================
  section("04", "Plan and team", "Plan");

  // 22. Timeline
  s = content("32 hours: Saturday 09:00 to Sunday 17:00", "Plan");
  const hours = ["Sat 09", "12", "15", "18", "21", "00", "…", "Sun 09", "12", "15", "17"];
  const tx0 = M + 2.6, tW = 12.73 - tx0;
  const slots = hours.length - 1;
  hours.forEach((h, i) => txt(s, h, { x: tx0 + (i * tW) / slots - 0.4, y: 1.4, w: 0.8, h: 0.3, fontSize: 11, color: C.text2, align: "center" }));
  const X = (slot) => tx0 + (slot * tW) / slots;
  const lanes = [
    ["Cell + calibration", 0, 1, C.accent4],
    ["Scripted MVP (L0)", 0.5, 2.2, C.accent3],
    ["Teleop demos", 1, 3.2, C.accent1],
    ["Flora + Cosmos + GR00T", 2.2, 6.6, C.accent2],
    ["Inspection + anomaly", 0.5, 4, C.accent1],
    ["Agent + UI", 1.5, 5, C.accent3],
    ["Integrate + measure", 7, 8.6, C.text1],
    ["Freeze + rehearse", 8.6, 10, C.accent5],
  ];
  lanes.forEach((l, i) => {
    const y = 1.85 + i * 0.6;
    txt(s, l[0], { x: M, y, w: 2.5, h: 0.45, fontSize: 13, bold: true, valign: "middle" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X(l[1]), y: y + 0.05, w: X(l[2]) - X(l[1]), h: 0.35, fill: { color: l[3] }, line: { color: l[3], width: 0 }, rectRadius: 0.06, objectName: nm("bar") });
  });
  [[2, "Sat 15:00 · L0 works end to end"], [8.6, "Sun 14:00 · code freeze"]].forEach((m) => {
    s.addShape(pres.shapes.LINE, { x: X(m[0]), y: 1.8, w: 0.001, h: 4.85, line: { color: HEX.accent5, width: 1.5, dashType: "dash" }, objectName: nm("ms") });
  });
  txt(s, "Red lines: Sat 15:00 scripted MVP kits five blocks · Sun 14:00 code freeze. GR00T trains overnight. Judging 17:30.", { x: M, y: 6.6, w: 12.13, h: 0.3, fontSize: 12, color: C.text2 });

  // 23. Roles
  s = content("Five people, five owners", "Plan");
  const roles = [
    ["Cell + data", "Bring-up, calibration, teleop demos, MCAP → LeRobot converter", "grey"],
    ["Policy", "GR00T fine-tune, Flora, Cosmos augmentation, cloud GPUs", "green"],
    ["Perception + defects", "Segmentation, colour, inspection station, anomaly model, printing", "blue"],
    ["Agent + skills", "Kit state machine, scripted skills, Cosmos Reason, recovery", "black"],
    ["UI + demo lead", "Dashboard, logging, metrics, demo script, pipeline write-up", "orange"],
  ];
  roles.forEach((r, i) => {
    const x = M + i * 2.45;
    card(s, x, 1.45, 2.3, 3.55);
    chip(s, x + 0.25, 1.7, r[2], 0.6, 0.22);
    txt(s, "Owner " + (i + 1), { x: x + 0.65, y: 1.75, w: 1.5, h: 0.4, fontSize: 12, color: C.text2, valign: "middle" });
    txt(s, r[0], { x: x + 0.25, y: 2.5, w: 1.9, h: 0.8, fontSize: 16, bold: true });
    txt(s, r[1], { x: x + 0.25, y: 3.3, w: 1.9, h: 1.6, fontSize: 14, color: C.text2 });
  });
  card(s, M, 5.3, 12.13, 1.2, C.text1);
  txt(s, "Interfaces first: by Saturday 11:00 agree on the skill signatures, the event log format and the camera names. Then everyone builds in parallel against stubs.", { x: M + 0.3, y: 5.3, w: 11.5, h: 1.2, fontSize: 16, color: C.background1, valign: "middle" });

  // 24. Fallback ladder
  s = content("Fallback ladder: always have a demo that works", "Plan");
  const ladder = [
    ["L0", "Scripted pick and place + colour", "Reasonable goal without defects", "Sat 15:00"],
    ["L1", "+ width gate + one-class anomaly", "Reasonable goal, full", "Sat 22:00"],
    ["L2", "+ GR00T pick / place skills", "Pipeline criterion", "Sun 11:00"],
    ["L3", "+ Flora + Cosmos, before/after numbers", "Pipeline depth", "Sun 13:00"],
    ["L4", "+ live instructions, mystery defects, recovery", "Stretch + creativity", "Sun 14:00"],
  ];
  ladder.forEach((l, i) => {
    const y = 6.0 - i * 1.0, x = M + i * 0.5;
    const fill = [C.accent4, C.accent3, C.accent2, C.accent1, C.text1][i];
    const tc = i === 2 ? C.text1 : C.background1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 8.4, h: 0.85, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: 0.08, objectName: nm("rung") });
    txt(s, l[0], { x: x + 0.2, y, w: 0.6, h: 0.85, fontSize: 20, bold: true, color: tc, valign: "middle" });
    txt(s, l[1], { x: x + 0.9, y, w: 4.5, h: 0.85, fontSize: 15, bold: true, color: tc, valign: "middle" });
    txt(s, l[2], { x: x + 5.5, y, w: 1.8, h: 0.85, fontSize: 12, color: tc, valign: "middle" });
    txt(s, l[3], { x: x + 7.35, y, w: 1.0, h: 0.85, fontSize: 12, bold: true, color: tc, valign: "middle" });
  });
  txt(s, "Each rung is committed and tagged in git before the next starts. If a rung is not ready by its time, we demo the rung below.", { x: 11.3, y: 1.6, w: 1.45, h: 4.2, fontSize: 14, color: C.text2 });

  // ======================= Section: Judge =======================
  section("05", "The judge's questions", "Judge");

  // 26. Defect edge cases
  s = content("Judge: what about the defects you did not plan for?", "Judge");
  const jq1 = [
    ["A 2 mm defect", "Invisible from overhead. Only the station at ~40 px/mm sees it, so every block is inspected, not only suspicious ones. Print a 1, 2 and 3 mm defect ladder and find our real limit."],
    ["A defect on the face the fingers hide", "Regrasp from the other side or use the turntable, so all four sides are seen. State the blind spot honestly if one remains."],
    ["Black blocks", "Low contrast hides cracks. Low-angle and backlight work for black; colour light does not. Train the anomaly model per colour."],
    ["3D-print layer lines", "The model may learn layer lines as 'normal' or as defects. Print good and defective parts with the same settings."],
    ["Grey vs black in bad light", "White-balance card in every station image; colour is checked twice, overhead and in the station."],
    ["A defect that is only weight", "Missing metal clip: width and vision miss it. A €20 scale in the nest would catch it, or we name it as a known limit."],
  ];
  jq1.forEach((q, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = M + col * 6.15, y = 1.45 + row * 1.75;
    card(s, x, y, 5.95, 1.6);
    chip(s, x + 0.25, y + 0.25, "red", 0.4, 0.16);
    txt(s, q[0], { x: x + 0.6, y: y + 0.18, w: 5.2, h: 0.4, fontSize: 15, bold: true });
    txt(s, q[1], { x: x + 0.6, y: y + 0.6, w: 5.2, h: 0.95, fontSize: 14, color: C.text2 });
  });

  // 27. Operations edge cases
  s = content("Judge: what about the run going wrong?", "Judge");
  const jq2 = [
    ["Two blocks in one grasp", "Width ≈ 2× nominal → put both back, nudge apart, retry"],
    ["Not enough good blocks of a colour", "Agent counts before starting; tells the operator instead of looping forever"],
    ["Block on its edge or stacked", "Pick the most isolated block; nudge with closed fingers to singulate"],
    ["Block dropped mid-move", "grip_detected false → stop, re-scan, continue from the kit state"],
    ["Judge drops a block into the kit", "Overhead kit count after every place; remove the extra one"],
    ["Impossible instruction ('3 red')", "Agent refuses with a clear message before moving"],
    ["Network or gateway drops", "Every call has a timeout; resume from the logged kit state"],
    ["Policy hesitates or drifts", "Per-skill timeout and workspace check, then switch to the scripted twin"],
  ];
  jq2.forEach((q, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = M + col * 6.15, y = 1.45 + row * 1.3;
    card(s, x, y, 5.95, 1.15);
    txt(s, q[0], { x: x + 0.25, y: y + 0.12, w: 5.5, h: 0.4, fontSize: 15, bold: true });
    txt(s, q[1], { x: x + 0.25, y: y + 0.55, w: 5.5, h: 0.55, fontSize: 14, color: C.text2 });
  });

  // 28. Questions to our own pipeline claim
  s = content("Judge: is your pipeline real?", "Judge");
  s.addText(bullets([
    [{ text: "\"Did the NVIDIA tools actually change the result?\" ", options: { bold: true } }, { text: "Show GR00T success rate with and without Cosmos augmentation, and with and without Flora filtering. Same 20 trials." }],
    [{ text: "\"Is the policy doing anything, or the script?\" ", options: { bold: true } }, { text: "UI shows which version ran each skill, live. Demo at least one full kit on GR00T skills only." }],
    [{ text: "\"Why not end to end?\" ", options: { bold: true } }, { text: "Our answer: 32 hours, a 0.5 rad/s servo cap and a zero-false-accept requirement. Learned where it scores, engineered where it must not fail." }],
    [{ text: "\"What happens in a real panel shop?\" ", options: { bold: true } }, { text: "New cabinet variant = new instruction, no retraining. New defect = flagged by the one-class model, reviewed, added to the good set or the defect library." }],
    [{ text: "\"What breaks first?\" ", options: { bold: true } }, { text: "Answer honestly with our measured limits: smallest defect seen, success rate, cycle time per block." }],
  ], 15), { x: M, y: 1.45, w: 8.0, h: 5.3, isTextBox: true, margin: 0, valign: "top", objectName: nm("t") });
  card(s, 9.0, 1.45, 3.73, 5.2, C.text1);
  iconCircle(s, I.gavel, 9.3, 1.75, 0.8, C.accent1);
  txt(s, "Prepare the one-page pipeline self-assessment as we go, not on Sunday afternoon.", { x: 9.3, y: 2.8, w: 3.2, h: 3.6, fontSize: 18, bold: true, color: C.background1 });

  // 29. Decisions
  s = content("Decisions for tonight", "Judge");
  const dec = [
    ["1", "Approach", "Hybrid (C): agent + GR00T skills + scripted twin. Agree?"],
    ["2", "Owners", "Five owners as proposed, names on the board"],
    ["3", "Station", "Build the inspection station with our own camera, if the organisers allow it"],
    ["4", "Defect set", "Print good blocks plus a defect ladder (1, 2, 3 mm) tonight"],
    ["5", "Cloud", "Open the Brev account, test a GR00T N1.7 fine-tune on the public UF850 data"],
    ["6", "Questions", "Ask the organisers the 5 hour-0 questions first thing Saturday"],
  ];
  dec.forEach((d, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = M + col * 6.15, y = 1.45 + row * 1.7;
    card(s, x, y, 5.95, 1.5, i === 0 ? C.text1 : C.background2);
    txt(s, d[0], { x: x + 0.25, y: y + 0.15, w: 0.6, h: 1.2, fontSize: 40, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d[1], { x: x + 1.0, y: y + 0.2, w: 4.7, h: 0.4, fontSize: 16, bold: true, color: i === 0 ? C.background1 : C.text1 });
    txt(s, d[2], { x: x + 1.0, y: y + 0.62, w: 4.7, h: 0.8, fontSize: 14, color: i === 0 ? C.background1 : C.text2 });
  });
  txt(s, "Research notes behind this deck: docs/research/ in our repo.", { x: M, y: 6.6, w: 12.13, h: 0.3, fontSize: 12, color: C.text2, italic: true });

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
