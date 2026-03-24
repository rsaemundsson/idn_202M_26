const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const pptx = new pptxgen();
pptx.layout = "LAYOUT_WIDE";

// ── Theme (University of Iceland) ──────────────────────────
const JOST_DIR = path.join(__dirname, "..", "Jost 2");
const FONTS_DIR = path.join(__dirname, "..", "assets", "fonts");

const hasFonts =
  fs.existsSync(path.join(FONTS_DIR, "Jost-Regular.ttf")) ||
  fs.existsSync(path.join(JOST_DIR, "Jost-400-Book.otf"));

pptx.theme = hasFonts
  ? { headFontFace: "Jost", bodyFontFace: "Jost", lang: "en-US" }
  : { headFontFace: "Aptos Display", bodyFontFace: "Aptos", lang: "en-US" };

const C = {
  accent: "10099F",
  dark: "0B0B0F",
  mid: "2B2F36",
  light: "F6F7FB",
  line: "D9DCE6",
  white: "FFFFFF",
  teal: "0F8B8D",
  gold: "F4B63D",
  red: "D64045",
  green: "2D936C",
};

const S = { w: 13.333, h: 7.5, mx: 0.6, my: 0.5 };

// ── Helpers ────────────────────────────────────────────────
function addSlideNumber(slide) {
  slide.addText([{ text: "slideNumber", options: { field: "slideNumber" } }], {
    x: S.w - 1.0, y: S.h - 0.4, w: 0.5, h: 0.3,
    fontSize: 9, color: "999999", align: "right",
  });
}

function titleSlide(title, subtitle) {
  const slide = pptx.addSlide();
  slide.background = { fill: C.accent };
  slide.addText(title, {
    x: S.mx, y: 1.8, w: S.w - 2 * S.mx, h: 1.5,
    fontSize: 40, bold: true, color: C.white, align: "left",
  });
  slide.addText(subtitle, {
    x: S.mx, y: 3.4, w: S.w - 2 * S.mx, h: 1.0,
    fontSize: 18, color: "B0B0FF", align: "left",
  });
  slide.addShape(pptx.shapes.RECTANGLE, {
    x: S.mx, y: 3.2, w: 2.0, h: 0.04, fill: { color: C.gold },
  });
  slide.addText("University of Iceland  |  IDN202M Technological Innovation", {
    x: S.mx, y: S.h - 0.8, w: S.w - 2 * S.mx, h: 0.4,
    fontSize: 11, color: "8080CC", align: "left",
  });
  return slide;
}

function sectionSlide(title) {
  const slide = pptx.addSlide();
  slide.background = { fill: C.dark };
  slide.addShape(pptx.shapes.RECTANGLE, {
    x: S.mx, y: 3.2, w: 1.5, h: 0.05, fill: { color: C.gold },
  });
  slide.addText(title, {
    x: S.mx, y: 3.4, w: S.w - 2 * S.mx, h: 1.0,
    fontSize: 32, bold: true, color: C.white, align: "left",
  });
  return slide;
}

function contentSlide(title) {
  const slide = pptx.addSlide();
  slide.background = { fill: C.white };
  slide.addShape(pptx.shapes.RECTANGLE, {
    x: 0, y: 0, w: S.w, h: 0.08, fill: { color: C.accent },
  });
  slide.addText(title, {
    x: S.mx, y: 0.3, w: S.w - 2 * S.mx, h: 0.6,
    fontSize: 24, bold: true, color: C.accent,
  });
  addSlideNumber(slide);
  return slide;
}

function addBullets(slide, items, opts = {}) {
  const x = opts.x || S.mx;
  const y = opts.y || 1.2;
  const w = opts.w || S.w - 2 * S.mx;
  const fontSize = opts.fontSize || 14;

  const textItems = items.map((item) => {
    if (typeof item === "string") {
      return { text: item, options: { bullet: true, fontSize, color: C.mid, paraSpaceAfter: 6 } };
    }
    return { text: item.text, options: { bullet: true, fontSize, color: C.mid, paraSpaceAfter: 6, indentLevel: item.indent || 0, ...item.options } };
  });

  slide.addText(textItems, { x, y, w, h: opts.h || S.h - y - 0.5, valign: "top" });
}

function addStatBox(slide, x, y, w, h, label, value, color) {
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.line, width: 1 },
  });
  slide.addText(value, {
    x, y: y + 0.15, w, h: h * 0.55,
    fontSize: 28, bold: true, color: color || C.accent, align: "center",
  });
  slide.addText(label, {
    x, y: y + h * 0.55, w, h: h * 0.35,
    fontSize: 11, color: "666666", align: "center",
  });
}

function addTable(slide, headers, rows, opts = {}) {
  const x = opts.x || S.mx;
  const y = opts.y || 1.2;
  const w = opts.w || S.w - 2 * S.mx;

  const headerRow = headers.map((h) => ({
    text: h, options: { bold: true, fontSize: 11, color: C.white, fill: { color: C.accent }, align: "left" },
  }));

  const dataRows = rows.map((row, i) =>
    row.map((cell) => ({
      text: String(cell),
      options: { fontSize: 11, color: C.mid, fill: { color: i % 2 === 0 ? C.light : C.white }, align: "left" },
    }))
  );

  slide.addTable([headerRow, ...dataRows], {
    x, y, w,
    border: { type: "solid", pt: 0.5, color: C.line },
    colW: opts.colW,
    rowH: opts.rowH || 0.35,
    margin: [4, 6, 4, 6],
  });
}

// ── Slide 1: Title ─────────────────────────────────────────
titleSlide(
  "Autoresearch Pipeline\nfor Battery Patent Analysis",
  "Automated data collection, enrichment, and discovery\nFriðrik Jónsson  |  March 2026"
);

// ── Slide 2: Agenda ────────────────────────────────────────
{
  const slide = contentSlide("Agenda");
  addBullets(slide, [
    "Pipeline Architecture — How the autoresearch loop works",
    "Data Sources — PatentsView, Lens.org, Firecrawl, IEA",
    "Key Results — 97,519 patents, 18 chemistries, 100% classification",
    "Market Intelligence — EV sales, battery pricing, manufacturer landscape",
    "Surprise Discoveries — Anomalies, strategic signals, data gaps",
    "Patent–Market Correlation — The 9-year predictive lag",
    "Technology Outlook — Solid-state, sodium-ion, LFP dominance",
  ], { fontSize: 16, y: 1.3 });
}

// ── Section: Pipeline ──────────────────────────────────────
sectionSlide("Pipeline Architecture");

// ── Slide: Karpathy's Autoresearch — Origin ────────────────
{
  const slide = contentSlide("Inspiration: Karpathy's Autoresearch");

  // Quote box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 1.2, w: S.w - 2 * S.mx, h: 1.2,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.accent, width: 1.5 },
  });
  slide.addText(
    '"Point an AI agent at a training script, go to sleep, wake up to improvements.\n' +
    '630 lines of Python. 50 experiments overnight. No human input."',
    {
      x: S.mx + 0.3, y: 1.3, w: S.w - 2 * S.mx - 0.6, h: 0.7,
      fontSize: 14, italic: true, color: C.mid,
    }
  );
  slide.addText("— Andrej Karpathy, autoresearch (github.com/karpathy/autoresearch), March 2025", {
    x: S.mx + 0.3, y: 2.0, w: S.w - 2 * S.mx - 0.6, h: 0.3,
    fontSize: 11, color: "888888",
  });

  // Three primitives
  slide.addText("Three Core Primitives", {
    x: S.mx, y: 2.8, w: 6.0, h: 0.4,
    fontSize: 16, bold: true, color: C.accent,
  });

  // Primitive 1
  const primY = 3.4;
  const primW = 3.7;
  const primH = 2.8;
  const primGap = 0.4;

  // Box 1: Editable Asset
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: primY, w: primW, h: primH,
    fill: { color: C.white }, rectRadius: 0.1,
    line: { color: C.accent, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: primY, w: primW, h: 0.5,
    fill: { color: C.accent }, rectRadius: 0,
  });
  slide.addText("1. Editable Asset", {
    x: S.mx, y: primY, w: primW, h: 0.5,
    fontSize: 13, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "A single file the agent can modify.\n\n" +
    "Karpathy: train.py\n(GPU training script)\n\n" +
    "Our project: enrich_patents.py\n(CPC→chemistry mapping)",
    {
      x: S.mx + 0.2, y: primY + 0.6, w: primW - 0.4, h: primH - 0.7,
      fontSize: 11, color: C.mid, valign: "top",
    }
  );

  // Box 2: Scalar Metric
  const prim2X = S.mx + primW + primGap;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: prim2X, y: primY, w: primW, h: primH,
    fill: { color: C.white }, rectRadius: 0.1,
    line: { color: C.teal, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: prim2X, y: primY, w: primW, h: 0.5,
    fill: { color: C.teal }, rectRadius: 0,
  });
  slide.addText("2. Scalar Metric", {
    x: prim2X, y: primY, w: primW, h: 0.5,
    fontSize: 13, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "A single number: did it improve?\n\n" +
    "Karpathy: val_bpb\n(validation bits per byte)\n\n" +
    "Our project: CPC agreement %\nand MAPE %",
    {
      x: prim2X + 0.2, y: primY + 0.6, w: primW - 0.4, h: primH - 0.7,
      fontSize: 11, color: C.mid, valign: "top",
    }
  );

  // Box 3: Time-Boxed Cycle
  const prim3X = prim2X + primW + primGap;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: prim3X, y: primY, w: primW, h: primH,
    fill: { color: C.white }, rectRadius: 0.1,
    line: { color: C.gold, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: prim3X, y: primY, w: primW, h: 0.5,
    fill: { color: C.gold }, rectRadius: 0,
  });
  slide.addText("3. Time-Boxed Cycle", {
    x: prim3X, y: primY, w: primW, h: 0.5,
    fontSize: 13, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "Fixed duration per experiment.\nKeep improvement, discard failure.\n\n" +
    "Karpathy: 5 min GPU budget\n(~12 experiments/hour)\n\n" +
    "Our project: ~30s per iteration\n(CPU-only, M2 Mac)",
    {
      x: prim3X + 0.2, y: primY + 0.6, w: primW - 0.4, h: primH - 0.7,
      fontSize: 11, color: C.mid, valign: "top",
    }
  );
}

// ── Slide: How We Adapted It ───────────────────────────────
{
  const slide = contentSlide("Our Adaptation: Patent Data Autoresearch");

  slide.addText("Karpathy applied this to ML training. We applied it to data quality and forecasting.", {
    x: S.mx, y: 1.0, w: S.w - 2 * S.mx, h: 0.35,
    fontSize: 13, italic: true, color: "666666",
  });

  // Two-column comparison
  const colW = 5.8;
  const colGap = 0.5;
  const col1X = S.mx;
  const col2X = S.mx + colW + colGap;

  // Column 1: Classification Loop
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: col1X, y: 1.6, w: colW, h: 4.8,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.accent, width: 1 },
  });
  slide.addText("Loop 1: Classification Accuracy", {
    x: col1X + 0.2, y: 1.7, w: colW - 0.4, h: 0.4,
    fontSize: 14, bold: true, color: C.accent,
  });

  const loop1Steps = [
    { text: "Editable asset:", options: { bold: true } },
    { text: "  CPC_CHEMISTRY_MAP in enrich_patents.py", indent: 1 },
    { text: "  (priority order of 18 CPC→chemistry rules)", indent: 1 },
    { text: "" },
    { text: "Scalar metric:", options: { bold: true } },
    { text: "  % agreement with CPC ground truth", indent: 1 },
    { text: "" },
    { text: "What the agent changed each iteration:", options: { bold: true } },
    { text: "  Reordered CPC priority (li-ion before solid-state)", indent: 1 },
    { text: "  Removed overlapping codes (H01M10/054)", indent: 1 },
    { text: "  Expanded from 8 → 18 chemistry categories", indent: 1 },
    { text: "  Aligned with validator's ground-truth mapping", indent: 1 },
    { text: "" },
    { text: "Result: 68.3% → 100% in ~3 iterations", options: { bold: true, color: "2D936C" } },
  ];
  slide.addText(loop1Steps.map(item => ({
    text: item.text,
    options: {
      fontSize: 11, color: item.options?.color || C.mid,
      bold: item.options?.bold || false,
      bullet: item.indent ? true : false,
      indentLevel: item.indent || 0,
      paraSpaceAfter: 2,
    },
  })), {
    x: col1X + 0.2, y: 2.2, w: colW - 0.4, h: 4.0, valign: "top",
  });

  // Column 2: Forecasting Loop
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: col2X, y: 1.6, w: colW, h: 4.8,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.teal, width: 1 },
  });
  slide.addText("Loop 2: Market Forecasting", {
    x: col2X + 0.2, y: 1.7, w: colW - 0.4, h: 0.4,
    fontSize: 14, bold: true, color: C.teal,
  });

  const loop2Steps = [
    { text: "Editable asset:", options: { bold: true } },
    { text: "  innovation_model.py (forecasting function)", indent: 1 },
    { text: "  (regression model + blending weights)", indent: 1 },
    { text: "" },
    { text: "Scalar metric:", options: { bold: true } },
    { text: "  MAPE — Mean Absolute Percentage Error", indent: 1 },
    { text: "" },
    { text: "What the agent changed each iteration:", options: { bold: true } },
    { text: "  Switched linear → exponential regression", indent: 1 },
    { text: "  Fitted in log-space (key breakthrough)", indent: 1 },
    { text: "  Added recency weighting", indent: 1 },
    { text: "  Growth-rate blending for stability", indent: 1 },
    { text: "" },
    { text: "Result: 333% → 10.55% in 20 iterations", options: { bold: true, color: "2D936C" } },
    { text: "  (7 kept, 13 reverted)", indent: 1, options: { color: "888888" } },
  ];
  slide.addText(loop2Steps.map(item => ({
    text: item.text,
    options: {
      fontSize: 11, color: item.options?.color || C.mid,
      bold: item.options?.bold || false,
      bullet: item.indent ? true : false,
      indentLevel: item.indent || 0,
      paraSpaceAfter: 2,
    },
  })), {
    x: col2X + 0.2, y: 2.2, w: colW - 0.4, h: 4.0, valign: "top",
  });

  // Bottom note
  slide.addText("Both loops ran autonomously on M2 Mac — no GPU required. Just pandas, scipy, and an LLM agent.", {
    x: S.mx, y: 6.6, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 11, italic: true, color: "888888", align: "center",
  });
}

// ── Slide: CPC Ground Truth Deep Dive ──────────────────────
{
  const slide = contentSlide("CPC Ground Truth: A Concrete Example");

  // Explanation
  slide.addText("CPC codes are assigned by patent examiners at the patent office — they are the \"ground truth\" for what a patent is about.", {
    x: S.mx, y: 1.0, w: S.w - 2 * S.mx, h: 0.35,
    fontSize: 12, italic: true, color: "666666",
  });

  // Example patent box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 1.5, w: S.w - 2 * S.mx, h: 2.0,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.accent, width: 1 },
  });
  slide.addText("Example: US10003203B2", {
    x: S.mx + 0.2, y: 1.55, w: 5.0, h: 0.3,
    fontSize: 13, bold: true, color: C.accent,
  });
  slide.addText('Title: "All-solid-state secondary battery system"', {
    x: S.mx + 0.2, y: 1.85, w: 8.0, h: 0.3,
    fontSize: 12, color: C.mid,
  });

  // CPC codes with color coding
  const cpcCodes = [
    { code: "H01M10/052", meaning: "Li-ion battery (rechargeable)", color: C.accent, note: "← Li-ion code" },
    { code: "H01M10/0562", meaning: "Solid electrolyte (solid-state)", color: C.teal, note: "← Solid-state code" },
    { code: "H01M10/0585", meaning: "Construction / geometry", color: "888888", note: "" },
    { code: "H01M10/4235", meaning: "Manufacturing methods", color: "888888", note: "" },
  ];

  cpcCodes.forEach((cpc, i) => {
    const y = 2.25 + i * 0.28;
    slide.addText(cpc.code, {
      x: S.mx + 0.3, y, w: 2.0, h: 0.28,
      fontSize: 11, bold: true, color: cpc.color, fontFace: "Courier New",
    });
    slide.addText(cpc.meaning, {
      x: S.mx + 2.4, y, w: 4.5, h: 0.28,
      fontSize: 11, color: C.mid,
    });
    if (cpc.note) {
      slide.addText(cpc.note, {
        x: S.mx + 7.0, y, w: 2.5, h: 0.28,
        fontSize: 10, bold: true, color: cpc.color,
      });
    }
  });

  // The problem
  slide.addText("The Problem: This patent has BOTH codes. Which chemistry is it?", {
    x: S.mx, y: 3.7, w: S.w - 2 * S.mx, h: 0.4,
    fontSize: 14, bold: true, color: C.red,
  });

  // Before/After side by side
  const probW = 5.5;
  // Before
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 4.2, w: probW, h: 2.2,
    fill: { color: "FDE8E8" }, rectRadius: 0.1,
    line: { color: C.red, width: 1 },
  });
  slide.addText("BEFORE (68.3% accuracy)", {
    x: S.mx + 0.2, y: 4.3, w: probW - 0.4, h: 0.3,
    fontSize: 12, bold: true, color: C.red,
  });
  slide.addText(
    "CPC priority order checked solid-state first:\n\n" +
    "  1. H01M10/0562 → solid-state? YES → classify as solid-state\n" +
    '  2. H01M10/052  → (never reached)\n\n' +
    "3,961 patents misclassified this way.\n" +
    'Patent titled "All-solid-state battery" → solid-state seems right?\n' +
    "But examiner assigned li-ion as the primary technology.",
    {
      x: S.mx + 0.2, y: 4.65, w: probW - 0.4, h: 1.7,
      fontSize: 10, color: C.mid,
    }
  );

  // After
  const afterX = S.mx + probW + 0.4;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: afterX, y: 4.2, w: probW, h: 2.2,
    fill: { color: "E8F5E8" }, rectRadius: 0.1,
    line: { color: C.green, width: 1 },
  });
  slide.addText("AFTER (100% accuracy)", {
    x: afterX + 0.2, y: 4.3, w: probW - 0.4, h: 0.3,
    fontSize: 12, bold: true, color: C.green,
  });
  slide.addText(
    "Autoresearch reordered priority — li-ion first:\n\n" +
    "  1. H01M10/052 → li-ion? YES → classify as li-ion\n" +
    '  2. H01M10/0562 → (only if no li-ion code)\n\n' +
    "Why li-ion first? H01M10/052 is the dominant battery\n" +
    "type code. Solid-state is a sub-variant. The examiner's\n" +
    "primary classification agrees with li-ion priority.",
    {
      x: afterX + 0.2, y: 4.65, w: probW - 0.4, h: 1.7,
      fontSize: 10, color: C.mid,
    }
  );

  // Stats bar
  slide.addText("3,961 ambiguous patents  |  16,358 li-ion only  |  935 solid-state only  |  Reorder fixed all 3,961", {
    x: S.mx, y: 6.6, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 11, bold: true, color: C.accent, align: "center",
  });
}

// ── Slide: The Forecasting Model ───────────────────────────
{
  const slide = contentSlide("The Forecasting Model: Patent Signal → Market Prediction");

  slide.addText("How do we turn patent filing counts into market forecasts?", {
    x: S.mx, y: 1.0, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 12, italic: true, color: "666666",
  });

  // Step 1: Patent Signal
  const stepW = 3.7;
  const stepH = 3.4;
  const stepY = 1.5;

  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: stepY, w: stepW, h: stepH,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.accent, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: stepY, w: stepW, h: 0.45,
    fill: { color: C.accent }, rectRadius: 0,
  });
  slide.addText("Step 1: Patent Signal", {
    x: S.mx, y: stepY, w: stepW, h: 0.45,
    fontSize: 12, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "For each year, compute a weighted sum\n" +
    "of patent filings by chemistry:\n\n" +
    "  signal = \u03A3 (filings \u00D7 weight)\n\n" +
    "Weights reflect market relevance:\n" +
    "  Li-ion:       1.0  (dominant)\n" +
    "  Solid-state:  0.3  (emerging)\n" +
    "  Sodium-ion:   0.2  (emerging)\n" +
    "  Li-sulfur:    0.15\n\n" +
    "Then: log-transform + 3-year\n" +
    "smoothing window",
    {
      x: S.mx + 0.15, y: stepY + 0.55, w: stepW - 0.3, h: stepH - 0.6,
      fontSize: 10, color: C.mid, valign: "top",
    }
  );

  // Arrow
  slide.addShape(pptx.shapes.RIGHT_ARROW, {
    x: S.mx + stepW + 0.15, y: stepY + stepH / 2 - 0.2, w: 0.5, h: 0.4,
    fill: { color: C.line },
  });

  // Step 2: Exponential Regression
  const step2X = S.mx + stepW + 0.8;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: step2X, y: stepY, w: stepW, h: stepH,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.teal, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: step2X, y: stepY, w: stepW, h: 0.45,
    fill: { color: C.teal }, rectRadius: 0,
  });
  slide.addText("Step 2: Exponential Regression", {
    x: step2X, y: stepY, w: stepW, h: 0.45,
    fontSize: 12, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "Fit in log-space (key breakthrough):\n\n" +
    "  log(market) = a + b \u00D7 year\n\n" +
    "Weighted least squares with\n" +
    "exponential recency weighting —\n" +
    "recent years count more.\n\n" +
    "Then blend with growth-rate\n" +
    "extrapolation from last value:\n\n" +
    "  pred = 0.75 \u00D7 exp_fit\n" +
    "       + 0.25 \u00D7 growth_extrap\n\n" +
    "Patent signal adjusts \u00B110%",
    {
      x: step2X + 0.15, y: stepY + 0.55, w: stepW - 0.3, h: stepH - 0.6,
      fontSize: 10, color: C.mid, valign: "top",
    }
  );

  // Arrow
  slide.addShape(pptx.shapes.RIGHT_ARROW, {
    x: step2X + stepW + 0.15, y: stepY + stepH / 2 - 0.2, w: 0.5, h: 0.4,
    fill: { color: C.line },
  });

  // Step 3: Walk-Forward Backtest
  const step3X = step2X + stepW + 0.8;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: step3X, y: stepY, w: stepW, h: stepH,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.gold, width: 1.5 },
  });
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: step3X, y: stepY, w: stepW, h: 0.45,
    fill: { color: C.gold }, rectRadius: 0,
  });
  slide.addText("Step 3: Walk-Forward Backtest", {
    x: step3X, y: stepY, w: stepW, h: 0.45,
    fontSize: 12, bold: true, color: C.white, align: "center",
  });
  slide.addText(
    "For each year Y (2016–2023):\n\n" +
    "  1. Give model only data\n" +
    "     up to year Y-1\n" +
    "  2. Predict market metrics\n" +
    "     for year Y\n" +
    "  3. Compare to actual data\n\n" +
    "This prevents data leakage —\n" +
    "model never sees the future.\n\n" +
    "Overall MAPE across all years\n" +
    "and metrics = the score the\n" +
    "autoresearch loop optimizes.",
    {
      x: step3X + 0.15, y: stepY + 0.55, w: stepW - 0.3, h: stepH - 0.6,
      fontSize: 10, color: C.mid, valign: "top",
    }
  );

  // What it predicts
  slide.addText("Market metrics predicted: EV battery demand (GWh), battery market revenue ($B), global EV sales (millions)", {
    x: S.mx, y: 5.2, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 11, bold: true, color: C.accent, align: "center",
  });

  // The key insight
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 5.7, w: S.w - 2 * S.mx, h: 0.8,
    fill: { color: "FFF8E1" }, rectRadius: 0.08,
    line: { color: C.gold, width: 1 },
  });
  slide.addText(
    "The autoresearch agent's key discovery: the battery market grows exponentially, not linearly. " +
    "Fitting in log-space was the single biggest improvement — MAPE dropped from 333% to ~40% in one iteration. " +
    "Subsequent iterations tuned recency weighting and blending ratios to reach 10.55%.",
    {
      x: S.mx + 0.2, y: 5.75, w: S.w - 2 * S.mx - 0.4, h: 0.7,
      fontSize: 11, color: C.mid, valign: "middle",
    }
  );
}

// ── Slide: MAPE Results ────────────────────────────────────
{
  const slide = contentSlide("MAPE Results: How Accurate Are the Predictions?");

  slide.addText("MAPE = Mean Absolute Percentage Error  |  Lower = better  |  <10% = excellent  |  >30% = unreliable", {
    x: S.mx, y: 1.0, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 11, italic: true, color: "666666",
  });

  // Per-year MAPE table
  slide.addText("Backtesting: Model Predictions vs. Actual Market Data (2016–2023)", {
    x: S.mx, y: 2.2, w: 8.0, h: 0.35,
    fontSize: 13, bold: true, color: C.accent,
  });

  addTable(slide, ["Year", "MAPE", "Rating", "Notes"], [
    ["2016", "5.29%", "Excellent", "Stable growth period"],
    ["2017", "5.09%", "Excellent", "Best predicted year"],
    ["2018", "8.23%", "Good", "Rapid scale-up phase"],
    ["2019", "21.13%", "Fair", "COVID pre-shock, flat year"],
    ["2020", "9.12%", "Good", "COVID recovery better than expected"],
    ["2021", "19.56%", "Fair", "Post-COVID boom underestimated"],
    ["2022", "9.67%", "Good", "Supply chain normalization"],
    ["2023", "6.32%", "Excellent", "Model converging well"],
  ], { y: 2.6, w: 7.5, colW: [0.8, 1.0, 1.2, 4.5], rowH: 0.32 });

  // Average MAPE
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 5.6, w: 7.5, h: 0.5,
    fill: { color: "E8F5E8" }, rectRadius: 0.05,
  });
  slide.addText("Average MAPE: 10.55%  (down from 333%)", {
    x: S.mx + 0.2, y: 5.6, w: 7.1, h: 0.5,
    fontSize: 13, bold: true, color: C.green, valign: "middle",
  });

  // 2024 predictions box
  slide.addText("2024 Forward Predictions", {
    x: 8.5, y: 2.2, w: 4.5, h: 0.35,
    fontSize: 13, bold: true, color: C.teal,
  });

  // Prediction cards
  const preds = [
    { label: "Battery Demand", predicted: "1,064 GWh", actual: "1,000 GWh", error: "6.4%", color: C.green },
    { label: "Market Revenue", predicted: "$114B", actual: "$109B", error: "4.9%", color: C.green },
    { label: "EV Sales", predicted: "21.7M", actual: "17.5M", error: "27%", color: C.gold },
  ];

  preds.forEach((p, i) => {
    const y = 2.7 + i * 1.2;
    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x: 8.5, y, w: 4.3, h: 1.0,
      fill: { color: C.light }, rectRadius: 0.08,
      line: { color: p.color, width: 1.5 },
    });
    slide.addText(p.label, {
      x: 8.7, y: y + 0.05, w: 3.0, h: 0.25,
      fontSize: 11, bold: true, color: C.mid,
    });
    slide.addText(`Predicted: ${p.predicted}`, {
      x: 8.7, y: y + 0.3, w: 2.0, h: 0.25,
      fontSize: 11, color: C.mid,
    });
    slide.addText(`Actual: ${p.actual}`, {
      x: 10.7, y: y + 0.3, w: 2.0, h: 0.25,
      fontSize: 11, color: C.mid,
    });
    slide.addText(`Error: ${p.error}`, {
      x: 8.7, y: y + 0.6, w: 2.0, h: 0.3,
      fontSize: 14, bold: true, color: p.color,
    });
  });

  // Insight
  slide.addText("Weak spots: COVID years (2019, 2021) and EV sales (policy-dependent, harder to predict from patents alone)", {
    x: S.mx, y: 6.4, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 11, italic: true, color: "888888", align: "center",
  });
}

// ── Slide: The Loop Mechanics ──────────────────────────────
{
  const slide = contentSlide("How the Loop Actually Works");

  // Step-by-step flow (vertical)
  const flowSteps = [
    { num: "1", label: "READ", desc: "Agent reads the editable asset (script + current metric)", color: C.accent },
    { num: "2", label: "HYPOTHESIZE", desc: "Forms a hypothesis: \"Reorder CPC priority so li-ion is checked first\"", color: C.teal },
    { num: "3", label: "EDIT", desc: "Modifies the editable section of the script (guarded boundaries)", color: C.accent },
    { num: "4", label: "EVALUATE", desc: "Runs the evaluation script → produces scalar metric", color: C.teal },
    { num: "5", label: "DECIDE", desc: "Metric improved? → KEEP the change. Metric worse? → REVERT to previous best", color: C.gold },
    { num: "6", label: "REPEAT", desc: "Loop back to step 1 with updated context. Continue until threshold or budget exhausted", color: C.accent },
  ];

  const stepH = 0.75;
  const stepGap = 0.18;
  const startY = 1.2;

  flowSteps.forEach((step, i) => {
    const y = startY + i * (stepH + stepGap);

    // Number circle
    slide.addShape(pptx.shapes.OVAL, {
      x: S.mx, y: y + 0.05, w: 0.55, h: 0.55,
      fill: { color: step.color },
    });
    slide.addText(step.num, {
      x: S.mx, y: y + 0.05, w: 0.55, h: 0.55,
      fontSize: 16, bold: true, color: C.white, align: "center", valign: "middle",
    });

    // Label
    slide.addText(step.label, {
      x: S.mx + 0.7, y, w: 1.8, h: stepH,
      fontSize: 14, bold: true, color: step.color, valign: "middle",
    });

    // Description
    slide.addText(step.desc, {
      x: S.mx + 2.6, y, w: 5.5, h: stepH,
      fontSize: 12, color: C.mid, valign: "middle",
    });
  });

  // Right side: key insight box
  const insightX = 9.0;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: insightX, y: 1.2, w: 3.8, h: 5.3,
    fill: { color: "FFF8E1" }, rectRadius: 0.1,
    line: { color: C.gold, width: 1.5 },
  });
  slide.addText("Why This Works", {
    x: insightX + 0.2, y: 1.3, w: 3.4, h: 0.4,
    fontSize: 14, bold: true, color: C.mid,
  });
  slide.addText(
    "The scalar metric is the key insight.\n\n" +
    "Without it, an LLM agent just makes changes that \"look right\" — " +
    "no way to know if they actually helped.\n\n" +
    "With it, the agent gets unambiguous signal: " +
    "68.3% → 72.1% → 95.4% → 100%.\n\n" +
    "Each iteration builds on proven improvements. " +
    "Bad ideas are automatically reverted.\n\n" +
    "Karpathy: ~700 experiments, ~20 genuine improvements.\n\n" +
    "Our classification loop: ~3 iterations, 1 breakthrough (CPC reorder).\n\n" +
    "Our forecasting loop: 20 iterations, 7 kept, 13 reverted.",
    {
      x: insightX + 0.2, y: 1.8, w: 3.4, h: 4.5,
      fontSize: 11, color: C.mid, valign: "top",
    }
  );
}

// ── Slide: Karpathy vs Our Approach ────────────────────────
{
  const slide = contentSlide("Karpathy's Autoresearch vs. Our Implementation");

  addTable(slide, ["Dimension", "Karpathy (nanochat)", "Our Project (patent analysis)"], [
    ["Domain", "ML model training (GPT-2)", "Data quality + market forecasting"],
    ["Editable asset", "train.py (training script)", "enrich_patents.py / innovation_model.py"],
    ["Scalar metric", "val_bpb (bits per byte)", "CPC agreement % / MAPE %"],
    ["Cycle time", "5 min (GPU)", "~30 sec (CPU-only, M2 Mac)"],
    ["Hardware", "Single GPU (A100/H100)", "Apple M2 — no GPU needed"],
    ["Experiments run", "~700 over 2 days", "~23 total (3 + 20)"],
    ["Improvements kept", "~20 genuine", "~10 (3 classification + 7 forecasting)"],
    ["Key breakthrough", "Better learning rate schedule", "CPC priority reorder + log-space regression"],
    ["Validation", "Held-out validation set", "Examiner-assigned CPC ground truth"],
    ["Agent mode", "Autonomous overnight", "Background agents, bypassPermissions"],
  ], { y: 1.2, colW: [2.2, 4.8, 5.0], rowH: 0.38 });

  slide.addText(
    "Key adaptation: Karpathy's pattern generalizes beyond ML. " +
    "Any task with a measurable quality metric can be autoresearched.",
    {
      x: S.mx, y: 5.5, w: S.w - 2 * S.mx, h: 0.5,
      fontSize: 13, bold: true, color: C.accent, align: "center",
    }
  );
}

// ── Slide 3: Pipeline Overview ─────────────────────────────
{
  const slide = contentSlide("Autoresearch Loop");
  // Flow diagram using shapes
  const steps = [
    { label: "Data\nCollection", color: C.accent },
    { label: "Enrichment\n& Merge", color: C.teal },
    { label: "Chemistry\nClassification", color: C.accent },
    { label: "Quality\nValidation", color: C.teal },
    { label: "Surprise\nDetection", color: C.gold },
  ];
  const boxW = 1.9;
  const boxH = 1.1;
  const gap = 0.35;
  const startX = (S.w - (steps.length * boxW + (steps.length - 1) * gap)) / 2;
  const boxY = 1.6;

  steps.forEach((step, i) => {
    const x = startX + i * (boxW + gap);
    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x, y: boxY, w: boxW, h: boxH,
      fill: { color: step.color }, rectRadius: 0.1,
    });
    slide.addText(step.label, {
      x, y: boxY, w: boxW, h: boxH,
      fontSize: 13, bold: true, color: C.white, align: "center", valign: "middle",
    });
    // Arrow
    if (i < steps.length - 1) {
      slide.addShape(pptx.shapes.RIGHT_ARROW, {
        x: x + boxW + 0.02, y: boxY + boxH / 2 - 0.15, w: 0.3, h: 0.3,
        fill: { color: C.line },
      });
    }
  });

  // Loop arrow text
  slide.addShape(pptx.shapes.RECTANGLE, {
    x: startX, y: boxY + boxH + 0.3, w: steps.length * boxW + (steps.length - 1) * gap, h: 0.04,
    fill: { color: C.accent },
  });
  slide.addText("Feedback loop — quality gates drive re-iteration until thresholds met", {
    x: startX, y: boxY + boxH + 0.4, w: steps.length * boxW + (steps.length - 1) * gap, h: 0.4,
    fontSize: 12, italic: true, color: "666666", align: "center",
  });

  // Quality gates
  slide.addText("Quality Gates", {
    x: S.mx, y: 4.2, w: 3.0, h: 0.4,
    fontSize: 14, bold: true, color: C.accent,
  });
  addBullets(slide, [
    "Classification agreement ≥ 95% (CPC ground truth)",
    "Batch completeness ≥ 50%",
    "No false anomalies from incomplete data",
    "2025 li-ion count ≥ 150 (trend continuity)",
  ], { y: 4.6, fontSize: 12, h: 2.5 });
}

// ── Slide 4: Data Sources ──────────────────────────────────
{
  const slide = contentSlide("Data Sources");
  addTable(slide, ["Source", "Coverage", "Update Lag", "Role"], [
    ["PatentsView Bulk TSV", "USPTO 1949–2024", "6–12 months", "Historical backbone (97K patents)"],
    ["Lens.org Patent API", "USPTO + EPO + WIPO", "~2 weeks", "2025-2026 gap fill (new)"],
    ["Google Patents / Firecrawl", "Global, real-time", "Days", "Deep scrape for missing fields"],
    ["PATENTSCOPE (WIPO)", "International", "Monthly", "Family members, IPC codes"],
    ["IEA Global EV Explorer", "Global EV market", "Annual", "Market correlation data"],
    ["BNEF / SNE Research", "Battery industry", "Quarterly", "Pricing, manufacturer rankings"],
  ], { y: 1.2, colW: [2.5, 2.5, 1.5, 5.5] });

  slide.addText("All sources feed into a unified schema: { value, confidence, evidence } per field", {
    x: S.mx, y: 4.1, w: S.w - 2 * S.mx, h: 0.4,
    fontSize: 12, italic: true, color: "666666",
  });
}

// ── Section: Results ───────────────────────────────────────
sectionSlide("Key Results");

// ── Slide 5: Dataset Overview ──────────────────────────────
{
  const slide = contentSlide("Dataset at a Glance");
  // Stat boxes row 1
  addStatBox(slide, 0.6, 1.3, 2.8, 1.4, "Total Patents", "97,519", C.accent);
  addStatBox(slide, 3.8, 1.3, 2.8, 1.4, "Chemistry Categories", "18", C.teal);
  addStatBox(slide, 7.0, 1.3, 2.8, 1.4, "Year Range", "1949–2025", C.accent);
  addStatBox(slide, 10.2, 1.3, 2.8, 1.4, "Unique CPC Codes", "25,761", C.teal);

  // Top chemistries table
  slide.addText("Top Chemistries by Patent Count", {
    x: S.mx, y: 3.1, w: 6.0, h: 0.4,
    fontSize: 14, bold: true, color: C.accent,
  });

  const chemData = [
    ["Fuel Cell", "22,756", "23.3%"],
    ["Li-ion", "21,111", "21.6%"],
    ["Lithium-Sulfur", "2,957", "3.0%"],
    ["Flow Battery", "1,406", "1.4%"],
    ["Supercapacitor", "1,326", "1.4%"],
    ["Solid-State", "1,041", "1.1%"],
    ["Sodium-Ion", "843", "0.9%"],
  ];
  addTable(slide, ["Chemistry", "Patents", "Share"], chemData, {
    x: S.mx, y: 3.5, w: 6.0, colW: [2.5, 1.5, 1.5],
  });

  // Top assignees
  slide.addText("Top Assignees", {
    x: 7.2, y: 3.1, w: 5.5, h: 0.4,
    fontSize: 14, bold: true, color: C.accent,
  });

  const assigneeData = [
    ["Samsung Electronics", "5,482"],
    ["Toyota", "4,361"],
    ["LG Chem", "2,941"],
    ["Honda Motor", "2,183"],
    ["LG Energy Solution", "2,086"],
    ["GM Global Tech", "1,837"],
    ["Hyundai Motor", "1,590"],
  ];
  addTable(slide, ["Company", "Patents"], assigneeData, {
    x: 7.2, y: 3.5, w: 5.5, colW: [3.5, 1.5],
  });
}

// ── Slide 6: Autoresearch Improvements ─────────────────────
{
  const slide = contentSlide("Autoresearch Improvement Results");

  // Before/After comparison
  slide.addText("Classification Accuracy", {
    x: S.mx, y: 1.2, w: 5.5, h: 0.4,
    fontSize: 16, bold: true, color: C.accent,
  });

  // Before box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: 0.6, y: 1.8, w: 2.5, h: 1.8, fill: { color: "FDE8E8" }, rectRadius: 0.1,
    line: { color: C.red, width: 1.5 },
  });
  slide.addText("BEFORE", {
    x: 0.6, y: 1.85, w: 2.5, h: 0.3,
    fontSize: 10, bold: true, color: C.red, align: "center",
  });
  slide.addText("68.3%", {
    x: 0.6, y: 2.1, w: 2.5, h: 0.7,
    fontSize: 36, bold: true, color: C.red, align: "center",
  });
  slide.addText('CPC agreement\n"Other" rate: 68.7%', {
    x: 0.6, y: 2.8, w: 2.5, h: 0.6,
    fontSize: 11, color: C.mid, align: "center",
  });

  // Arrow
  slide.addShape(pptx.shapes.RIGHT_ARROW, {
    x: 3.3, y: 2.45, w: 0.5, h: 0.4, fill: { color: C.green },
  });

  // After box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: 4.0, y: 1.8, w: 2.5, h: 1.8, fill: { color: "E8F5E8" }, rectRadius: 0.1,
    line: { color: C.green, width: 1.5 },
  });
  slide.addText("AFTER", {
    x: 4.0, y: 1.85, w: 2.5, h: 0.3,
    fontSize: 10, bold: true, color: C.green, align: "center",
  });
  slide.addText("100%", {
    x: 4.0, y: 2.1, w: 2.5, h: 0.7,
    fontSize: 36, bold: true, color: C.green, align: "center",
  });
  slide.addText('CPC agreement\n"Other" rate: 39.2%', {
    x: 4.0, y: 2.8, w: 2.5, h: 0.6,
    fontSize: 11, color: C.mid, align: "center",
  });

  // Forecasting MAPE
  slide.addText("Market Forecasting (MAPE)", {
    x: 7.2, y: 1.2, w: 5.5, h: 0.4,
    fontSize: 16, bold: true, color: C.accent,
  });

  // Before
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: 7.2, y: 1.8, w: 2.5, h: 1.8, fill: { color: "FDE8E8" }, rectRadius: 0.1,
    line: { color: C.red, width: 1.5 },
  });
  slide.addText("BEFORE", {
    x: 7.2, y: 1.85, w: 2.5, h: 0.3,
    fontSize: 10, bold: true, color: C.red, align: "center",
  });
  slide.addText("333%", {
    x: 7.2, y: 2.1, w: 2.5, h: 0.7,
    fontSize: 36, bold: true, color: C.red, align: "center",
  });
  slide.addText("Fixed linear model\nUnusable predictions", {
    x: 7.2, y: 2.8, w: 2.5, h: 0.6,
    fontSize: 11, color: C.mid, align: "center",
  });

  // Arrow
  slide.addShape(pptx.shapes.RIGHT_ARROW, {
    x: 9.9, y: 2.45, w: 0.5, h: 0.4, fill: { color: C.green },
  });

  // After
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: 10.6, y: 1.8, w: 2.5, h: 1.8, fill: { color: "E8F5E8" }, rectRadius: 0.1,
    line: { color: C.green, width: 1.5 },
  });
  slide.addText("AFTER", {
    x: 10.6, y: 1.85, w: 2.5, h: 0.3,
    fontSize: 10, bold: true, color: C.green, align: "center",
  });
  slide.addText("10.55%", {
    x: 10.6, y: 2.1, w: 2.5, h: 0.7,
    fontSize: 36, bold: true, color: C.green, align: "center",
  });
  slide.addText("Exponential regression\nRecency weighting", {
    x: 10.6, y: 2.8, w: 2.5, h: 0.6,
    fontSize: 11, color: C.mid, align: "center",
  });

  // Key methods
  slide.addText("How the autoresearch loop achieved this:", {
    x: S.mx, y: 4.1, w: S.w - 2 * S.mx, h: 0.35,
    fontSize: 13, bold: true, color: C.mid,
  });
  addBullets(slide, [
    "20+ automated iterations refining CPC-to-chemistry priority mapping",
    "Extended taxonomy from 8 to 18 chemistry categories via CPC code analysis",
    "Validated every iteration against examiner-assigned CPC ground truth",
    "Switched forecasting from fixed linear to exponential regression in log-space with recency weighting",
  ], { y: 4.5, fontSize: 12, h: 2.5 });
}

// ── Slide: S-Curve Saturation Chart ────────────────────────
{
  const slide = contentSlide("S-Curve Saturation: Are Patent Filings Slowing Down?");
  const chartPath = path.join(__dirname, "..", "patent_data", "charts", "scurve_saturation.png");
  if (fs.existsSync(chartPath)) {
    slide.addImage({
      path: chartPath,
      x: 0.3, y: 1.1, w: 12.7, h: 5.4,
    });
  }
  slide.addText(
    "Li-ion and fuel-cell show clear saturation (77-83% of carrying capacity K). " +
    "Solid-state and sodium-ion are still in steep growth — room to run.",
    {
      x: S.mx, y: 6.7, w: S.w - 2 * S.mx, h: 0.4,
      fontSize: 11, italic: true, color: "666666", align: "center",
    }
  );
}

// ── Slide: Forecast vs Actual Chart ────────────────────────
{
  const slide = contentSlide("Forecasting Model: Predictions vs. Reality");
  const chartPath = path.join(__dirname, "..", "patent_data", "charts", "forecast_vs_actual.png");
  if (fs.existsSync(chartPath)) {
    slide.addImage({
      path: chartPath,
      x: 0.3, y: 1.1, w: 12.7, h: 4.5,
    });
  }
  slide.addText(
    "Battery demand prediction (6.4% error) is strongest. " +
    "EV sales (27% error) are harder — influenced by policy, subsidies, and consumer sentiment beyond patent signals. " +
    "Battery price approaching $100/kWh floor — a cost saturation distinct from patent saturation.",
    {
      x: S.mx, y: 5.8, w: S.w - 2 * S.mx, h: 0.8,
      fontSize: 11, italic: true, color: "666666", align: "center",
    }
  );
}

// ── Slide: MAPE Per Year Chart ─────────────────────────────
{
  const slide = contentSlide("MAPE by Year: Walk-Forward Backtest Results");
  const chartPath = path.join(__dirname, "..", "patent_data", "charts", "mape_per_year.png");
  if (fs.existsSync(chartPath)) {
    slide.addImage({
      path: chartPath,
      x: 1.5, y: 1.0, w: 10.3, h: 5.5,
    });
  }
  slide.addText(
    "COVID years (2019, 2021) are the weakest — exogenous shocks that patents can't predict. " +
    "Stable years (2016-2018, 2022-2023) all under 10% error.",
    {
      x: S.mx, y: 6.7, w: S.w - 2 * S.mx, h: 0.4,
      fontSize: 11, italic: true, color: "666666", align: "center",
    }
  );
}

// ── Section: Market ────────────────────────────────────────
sectionSlide("Market Intelligence");

// ── Slide 7: EV Market Growth ──────────────────────────────
{
  const slide = contentSlide("Global EV Market Trajectory");

  // EV Sales chart data as visual bars
  const salesData = [
    { year: "2018", val: 2.1 },
    { year: "2019", val: 2.1 },
    { year: "2020", val: 3.0 },
    { year: "2021", val: 6.6 },
    { year: "2022", val: 10.5 },
    { year: "2023", val: 14.2 },
    { year: "2024", val: 17.5 },
    { year: "2025", val: 20.0 },
  ];
  const maxVal = 20;
  const barStartX = 0.8;
  const barW = 1.2;
  const barGap = 0.25;
  const barMaxH = 3.5;
  const barBaseY = 5.8;

  salesData.forEach((d, i) => {
    const x = barStartX + i * (barW + barGap);
    const h = (d.val / maxVal) * barMaxH;
    const y = barBaseY - h;
    const isProjected = d.year === "2025";

    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x, y, w: barW, h,
      fill: { color: isProjected ? C.gold : C.accent },
      rectRadius: 0.05,
    });
    // Value label
    slide.addText(`${d.val}M`, {
      x, y: y - 0.3, w: barW, h: 0.3,
      fontSize: 11, bold: true, color: C.mid, align: "center",
    });
    // Year label
    slide.addText(d.year, {
      x, y: barBaseY + 0.05, w: barW, h: 0.3,
      fontSize: 11, color: "666666", align: "center",
    });
  });

  slide.addText("Global EV Sales (millions of vehicles)", {
    x: S.mx, y: 1.0, w: 6.0, h: 0.3,
    fontSize: 13, italic: true, color: "666666",
  });

  // Key metrics on the right
  slide.addText("Key Metrics", {
    x: 10.0, y: 1.2, w: 3.0, h: 0.35,
    fontSize: 14, bold: true, color: C.accent,
  });
  addStatBox(slide, 10.0, 1.7, 2.8, 1.1, "EV Sales Share (2024)", "21%", C.accent);
  addStatBox(slide, 10.0, 3.0, 2.8, 1.1, "Battery Price (2025)", "$100/kWh", C.teal);
  addStatBox(slide, 10.0, 4.3, 2.8, 1.1, "Battery Demand (2025)", "1,300 GWh", C.accent);
}

// ── Slide 8: Battery Price & Demand ────────────────────────
{
  const slide = contentSlide("Battery Pack Price Decline");

  const priceData = [
    { year: "2010", price: 1183 },
    { year: "2013", price: 599 },
    { year: "2015", price: 373 },
    { year: "2018", price: 185 },
    { year: "2020", price: 140 },
    { year: "2022", price: 151 },
    { year: "2023", price: 139 },
    { year: "2024", price: 115 },
    { year: "2025", price: 100 },
  ];

  addTable(slide, ["Year", "$/kWh", "Change", "Context"], [
    ["2010", "$1,183", "—", "Early EV era, Tesla Roadster"],
    ["2015", "$373", "-68%", "Gigafactory announced, scale begins"],
    ["2018", "$185", "-50%", "Model 3 ramp, NMC811 gains"],
    ["2020", "$140", "-24%", "LFP adoption grows in China"],
    ["2022", "$151", "+8%", "Lithium price spike (temporary)"],
    ["2024", "$115", "-24%", "LFP dominant, supply stabilizes"],
    ["2025", "$100", "-13%", "Projected — crossing $100 threshold"],
  ], { y: 1.2, colW: [1.0, 1.0, 1.0, 9.0] });

  slide.addText("92% cost reduction in 15 years — enabling mass EV adoption", {
    x: S.mx, y: 4.2, w: S.w - 2 * S.mx, h: 0.5,
    fontSize: 16, bold: true, color: C.accent, align: "center",
  });

  slide.addText("Source: BloombergNEF annual lithium-ion battery pack price survey", {
    x: S.mx, y: 4.7, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 10, italic: true, color: "999999", align: "center",
  });
}

// ── Slide 9: Manufacturer Landscape ────────────────────────
{
  const slide = contentSlide("Battery Manufacturer Landscape (2024)");

  const mfgData = [
    ["CATL", "China", "37.0%", "LFP + NMC leader, dominant globally"],
    ["BYD", "China", "16.5%", "Vertically integrated (cells + EVs)"],
    ["LG Energy Solution", "South Korea", "13.0%", "Key Tesla/GM supplier"],
    ["Samsung SDI", "South Korea", "6.5%", "Premium NMC, solid-state R&D"],
    ["Panasonic", "Japan", "6.0%", "Tesla Gigafactory partner"],
    ["SK On", "South Korea", "5.0%", "Hyundai/Ford supplier"],
    ["CALB", "China", "4.0%", "Fast-growing LFP producer"],
    ["EVE Energy", "China", "3.5%", "Cylindrical cell specialist"],
  ];

  addTable(slide, ["Company", "Country", "Share", "Notes"], mfgData, {
    y: 1.2, colW: [2.5, 2.0, 1.0, 6.5],
  });

  slide.addText("China: ~65% of global supply  |  South Korea: ~25%  |  Japan: ~6%", {
    x: S.mx, y: 4.5, w: S.w - 2 * S.mx, h: 0.4,
    fontSize: 14, bold: true, color: C.accent, align: "center",
  });
}

// ── Slide 10: Chemistry Market Share ───────────────────────
{
  const slide = contentSlide("Chemistry Market Share (2024)");

  // Visual pie-like display using boxes
  const chemShare = [
    { name: "LFP", pct: 40, color: C.accent, note: "Cost leader, dominant in China" },
    { name: "NMC", pct: 35, color: C.teal, note: "Energy density leader, EU/US premium" },
    { name: "NCA", pct: 10, color: C.gold, note: "Tesla cylindrical cells" },
    { name: "LMO", pct: 5, color: "8B5CF6", note: "Blended cathodes" },
    { name: "Other", pct: 10, color: "666666", note: "Na-ion, solid-state pilots" },
  ];

  const boxY = 1.5;
  chemShare.forEach((ch, i) => {
    const y = boxY + i * 1.1;
    const barMaxW = 7.0;
    const barW = (ch.pct / 40) * barMaxW;

    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x: S.mx, y, w: barW, h: 0.7,
      fill: { color: ch.color }, rectRadius: 0.05,
    });
    slide.addText(`${ch.name}  ${ch.pct}%`, {
      x: S.mx + 0.2, y, w: barW - 0.2, h: 0.7,
      fontSize: 16, bold: true, color: C.white, valign: "middle",
    });
    slide.addText(ch.note, {
      x: S.mx + barW + 0.3, y, w: 5.0, h: 0.7,
      fontSize: 12, color: C.mid, valign: "middle",
    });
  });

  slide.addText("LFP overtook NMC globally in 2023 — driven by Chinese EV market dominance", {
    x: S.mx, y: 7.0, w: S.w - 2 * S.mx, h: 0.3,
    fontSize: 12, italic: true, color: "666666", align: "center",
  });
}

// ── Section: Discoveries ───────────────────────────────────
sectionSlide("Surprise Discoveries");

// ── Slide 11: Key Surprises ────────────────────────────────
{
  const slide = contentSlide("Anomalies Detected by Pipeline");

  slide.addText("45 surprises found — 7 high-severity, 38 medium", {
    x: S.mx, y: 1.0, w: S.w - 2 * S.mx, h: 0.35,
    fontSize: 13, italic: true, color: "666666",
  });

  addTable(slide, ["Type", "Count", "Example Finding"], [
    ["Filing Spikes/Drops", "5", "Li-ion 2025 drop is a data gap, not a real trend"],
    ["Assignee Anomalies", "8", "Toyota filing sodium-ion patents (0.1% of portfolio)"],
    ["Citation Outliers", "12", "High-impact patents in niche chemistries"],
    ["S-Curve Conflicts", "2", "Mature tech with accelerating filings"],
    ["Classification Gaps", "10", "Cited patents stuck in 'other' category"],
    ["Market Concentration", "8", "Niche chemistries dominated by 2-3 companies"],
  ], { y: 1.5, colW: [2.5, 1.0, 8.5] });

  // Highlight box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 4.2, w: S.w - 2 * S.mx, h: 1.5,
    fill: { color: "FFF8E1" }, rectRadius: 0.1,
    line: { color: C.gold, width: 1.5 },
  });
  slide.addText("Key Discovery: Toyota's Strategic Diversification", {
    x: S.mx + 0.3, y: 4.3, w: 8.0, h: 0.35,
    fontSize: 14, bold: true, color: C.mid,
  });
  slide.addText(
    "Toyota holds 4,361 patents (primarily fuel-cell: 3,063). " +
    "But 4 recent sodium-ion filings (0.1% of portfolio) signal strategic exploration " +
    "of next-gen chemistries — a weak signal the pipeline surfaced automatically.",
    {
      x: S.mx + 0.3, y: 4.7, w: S.w - 2 * S.mx - 0.6, h: 0.9,
      fontSize: 12, color: C.mid, valign: "top",
    }
  );
}

// ── Slide 12: Data Gap Awareness ───────────────────────────
{
  const slide = contentSlide("Data-Lag Awareness (New Feature)");

  addBullets(slide, [
    "Problem: 2025 li-ion filings dropped from 176 to 18 — flagged as -89.8% anomaly",
    { text: "Root cause: PatentsView bulk data has 6-12 month lag, not a real market decline", indent: 1 },
    "",
    "Solution: Added data completeness estimation to surprise detection",
    { text: "Compares recent year count against trailing 3-year average", indent: 1 },
    { text: 'If <30% of expected: flagged as "data_gap" instead of "filing_spike"', indent: 1 },
    { text: "Anomaly severity downgraded, annotated as [likely incomplete data]", indent: 1 },
    "",
    "Impact: Prevents false alarms from incomplete collection years",
    { text: "Lens.org integration will backfill the actual gap (pending API approval)", indent: 1 },
  ], { fontSize: 13, y: 1.3 });
}

// ── Section: Correlation ───────────────────────────────────
sectionSlide("Patent–Market Correlation");

// ── Slide 13: 9-Year Lag ───────────────────────────────────
{
  const slide = contentSlide("Patents Predict Markets — 9-Year Lag");

  // Big stat
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: (S.w - 4) / 2, y: 1.3, w: 4.0, h: 2.0,
    fill: { color: C.light }, rectRadius: 0.15,
    line: { color: C.accent, width: 2 },
  });
  slide.addText("r = 0.97", {
    x: (S.w - 4) / 2, y: 1.4, w: 4.0, h: 1.2,
    fontSize: 48, bold: true, color: C.accent, align: "center",
  });
  slide.addText("Patent-to-market correlation\n9-year lag", {
    x: (S.w - 4) / 2, y: 2.5, w: 4.0, h: 0.7,
    fontSize: 14, color: C.mid, align: "center",
  });

  // Explanation
  addBullets(slide, [
    "Patent filing volume in a chemistry predicts its market share ~9 years later",
    "Battery demand prediction: 6.4% error (2024 actual vs. model)",
    "Revenue prediction: 4.9% error",
    "EV sales prediction: 27% error (more volatile, policy-dependent)",
    "",
    "Implication: Today's solid-state patent surge (1,041 patents) predicts",
    { text: "meaningful market share by 2032-2035", indent: 1, options: { bold: true } },
  ], { y: 3.8, fontSize: 14, h: 3.0 });
}

// ── Section: Outlook ───────────────────────────────────────
sectionSlide("Technology Outlook");

// ── Slide 14: Solid-State Timeline ─────────────────────────
{
  const slide = contentSlide("Solid-State Battery Commercialization");

  addTable(slide, ["Company", "Target", "Technology", "Details"], [
    ["ProLogium", "2025-2026", "Oxide", "Mercedes partnership, GigaFab in France"],
    ["Solid Power", "2026", "Sulfide", "BMW and SK On partnerships"],
    ["QuantumScape", "2026-2027", "Ceramic separator", "PowerCo (VW) for production"],
    ["Toyota", "2027-2028", "Sulfide", "1,200 km range, 10-min charge target"],
    ["Samsung SDI", "2027", "Oxide", "Premium EV cells"],
    ["CATL", "2027", "Condensed matter", "Semi-solid already in aviation use"],
  ], { y: 1.2, colW: [2.0, 1.5, 2.0, 6.5] });

  // Key insight box
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
    x: S.mx, y: 4.0, w: S.w - 2 * S.mx, h: 1.2,
    fill: { color: C.light }, rectRadius: 0.1,
    line: { color: C.accent, width: 1 },
  });
  slide.addText("Patent Signal", {
    x: S.mx + 0.3, y: 4.1, w: 3.0, h: 0.3,
    fontSize: 13, bold: true, color: C.accent,
  });
  slide.addText(
    "1,041 solid-state patents in our dataset (S-curve: emergence phase). " +
    "Combined with manufacturer timelines, expect meaningful market penetration 2028-2032. " +
    "Target: 400-500 Wh/kg (vs. ~250 Wh/kg for current li-ion).",
    {
      x: S.mx + 0.3, y: 4.4, w: S.w - 2 * S.mx - 0.6, h: 0.7,
      fontSize: 12, color: C.mid,
    }
  );
}

// ── Slide 15: Emerging Chemistries ─────────────────────────
{
  const slide = contentSlide("Emerging Chemistry Landscape");

  const chemistries = [
    {
      name: "Sodium-Ion", patents: "843", stage: "Emergence",
      signal: "CATL and HiNa commercializing. Cost competitive for storage and low-range EVs. No lithium dependency.",
      color: C.accent,
    },
    {
      name: "Solid-State", patents: "1,041", stage: "Emergence",
      signal: "6 major manufacturers targeting 2025-2028. Step-change in energy density and safety.",
      color: C.teal,
    },
    {
      name: "LFP (Li-ion sub)", patents: "Part of 21K", stage: "Growth → Maturity",
      signal: "Overtook NMC in 2023. CATL/BYD driving adoption. $100/kWh threshold reached.",
      color: C.gold,
    },
  ];

  chemistries.forEach((ch, i) => {
    const y = 1.4 + i * 1.8;
    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x: S.mx, y, w: S.w - 2 * S.mx, h: 1.5,
      fill: { color: C.light }, rectRadius: 0.1,
      line: { color: ch.color, width: 1.5, dashType: "solid" },
    });
    // Left badge
    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, {
      x: S.mx + 0.2, y: y + 0.15, w: 2.2, h: 0.35,
      fill: { color: ch.color }, rectRadius: 0.05,
    });
    slide.addText(ch.name, {
      x: S.mx + 0.2, y: y + 0.15, w: 2.2, h: 0.35,
      fontSize: 12, bold: true, color: C.white, align: "center",
    });
    slide.addText(`${ch.patents} patents  |  S-curve: ${ch.stage}`, {
      x: S.mx + 2.7, y: y + 0.15, w: 6.0, h: 0.35,
      fontSize: 12, bold: true, color: C.mid,
    });
    slide.addText(ch.signal, {
      x: S.mx + 0.3, y: y + 0.65, w: S.w - 2 * S.mx - 0.6, h: 0.7,
      fontSize: 12, color: C.mid,
    });
  });
}

// ── Slide 16: Summary & Next Steps ─────────────────────────
{
  const slide = contentSlide("Summary & Next Steps");

  slide.addText("What We Built", {
    x: S.mx, y: 1.2, w: 6.0, h: 0.35,
    fontSize: 16, bold: true, color: C.accent,
  });
  addBullets(slide, [
    "Automated patent analysis pipeline: 97,519 patents, 18 chemistries",
    "Self-improving via autoresearch loops (classification: 68% → 100%)",
    "Market intelligence integration (IEA, BNEF, SNE Research)",
    "Surprise detection surfacing strategic signals automatically",
    "9-year patent-to-market predictive correlation (r = 0.97)",
  ], { y: 1.6, w: 6.0, fontSize: 13, h: 3.0 });

  slide.addText("Next Steps", {
    x: 7.0, y: 1.2, w: 6.0, h: 0.35,
    fontSize: 16, bold: true, color: C.teal,
  });
  addBullets(slide, [
    "Backfill 2025-2026 data via Lens.org API (pending approval)",
    "Close the li-ion 2025 gap (18 → 150+ expected filings)",
    "Run autoresearch freshness loop for ongoing updates",
    "Deepen patent-market correlation analysis with new market data",
    "Expand Obsidian vault with market intelligence discoveries",
  ], { x: 7.0, y: 1.6, w: 5.7, fontSize: 13, h: 3.0 });

  // Bottom accent
  slide.addShape(pptx.shapes.RECTANGLE, {
    x: 0, y: S.h - 0.6, w: S.w, h: 0.6,
    fill: { color: C.accent },
  });
  slide.addText("University of Iceland  |  IDN202M Technological Innovation  |  Friðrik Jónsson  |  March 2026", {
    x: S.mx, y: S.h - 0.55, w: S.w - 2 * S.mx, h: 0.5,
    fontSize: 11, color: C.white, align: "center",
  });
}

// ── Export ──────────────────────────────────────────────────
const outPath = path.join(__dirname, "..", "Technological_Innovation_Autoresearch.pptx");
pptx.writeFile({ fileName: outPath }).then(() => {
  console.log(`Presentation saved: ${outPath}`);
}).catch((err) => {
  console.error("Error:", err);
});
