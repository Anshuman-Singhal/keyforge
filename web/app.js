"use strict";

const state = {
  corpora: {},
  corpusKind: "prose",
  layouts: [],
  selected: "qwerty",
  forged: null,
};

const $ = (id) => document.getElementById(id);
const pct = (v) => (v * 100).toFixed(1) + "%";

async function postJSON(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

function corpusText() {
  return $("corpus").value;
}

async function analyze() {
  const payload = { corpus: corpusText() };
  if (state.forged) payload.layout = state.forged.rows.join("/");
  const data = await postJSON("/api/analyze", payload);
  state.layouts = data.layouts.map((layout) =>
    layout.name === "custom" ? { ...layout, name: "keyforge" } : layout
  );
  $("corpus-meta").textContent =
    data.total_chars.toLocaleString() + " board characters counted";
  if (!state.layouts.some((l) => l.name === state.selected)) {
    state.selected = state.layouts[0].name;
  }
  renderCompare();
  renderBoard();
}

function renderCompare() {
  const worst = Math.max(...state.layouts.map((l) => l.effort));
  const qwerty = state.layouts.find((l) => l.name === "qwerty");
  $("compare").innerHTML = state.layouts
    .map((layout) => {
      const delta = qwerty
        ? ((layout.effort / qwerty.effort - 1) * 100).toFixed(1)
        : "0.0";
      const deltaText =
        layout.name === "qwerty" ? "baseline" : delta + "% vs qwerty";
      return `<div class="compare-row ${layout.name === state.selected ? "selected" : ""}"
                   data-layout="${layout.name}">
        <span>${layout.name}</span>
        <span class="compare-bar"><span class="compare-fill"
          style="display:block;width:${(layout.effort / worst) * 100}%"></span></span>
        <span class="compare-score"><strong>${layout.effort.toFixed(4)}</strong><br>${deltaText}</span>
      </div>`;
    })
    .join("");
  document.querySelectorAll(".compare-row").forEach((row) => {
    row.addEventListener("click", () => {
      state.selected = row.dataset.layout;
      renderCompare();
      renderBoard();
    });
  });
}

function renderBoard() {
  const layout = state.layouts.find((l) => l.name === state.selected);
  if (!layout) return;
  $("board-title").textContent = "Board: " + layout.name;
  const peak = Math.max(...Object.values(layout.unigrams));
  $("board").innerHTML = layout.rows
    .map(
      (row) =>
        `<div class="board-row">` +
        row
          .split("")
          .map((char) => {
            const freq = layout.unigrams[char] || 0;
            const heat = peak ? freq / peak : 0;
            const bg = heatColor(heat);
            return `<div class="key ${heat > 0.55 ? "hot" : ""}" style="background:${bg}">
              <span class="glyph">${char}</span>
              <span class="freq">${(freq * 100).toFixed(1)}%</span>
            </div>`;
          })
          .join("") +
        `</div>`
    )
    .join("");

  const stats = [
    [layout.effort.toFixed(4), "effort per keystroke"],
    [pct(layout.home_row_share), "home row share"],
    [pct(layout.same_finger_bigram_share), "same-finger bigrams"],
    [pct(layout.hand_alternation_share), "hand alternation"],
    [
      pct(layout.hand_share.left) + " / " + pct(layout.hand_share.right),
      "left / right hand",
    ],
  ];
  $("stats").innerHTML = stats
    .map(
      ([value, label]) =>
        `<div class="stat"><div class="value">${value}</div>
         <div class="label">${label}</div></div>`
    )
    .join("");

  const peakLoad = Math.max(...Object.values(layout.finger_load));
  $("fingers").innerHTML = Object.entries(layout.finger_load)
    .map(
      ([finger, load]) => `<div class="finger-row">
        <span>${finger}</span>
        <span class="finger-bar"><span class="finger-fill"
          style="display:block;width:${(load / peakLoad) * 100}%"></span></span>
        <span>${pct(load)}</span>
      </div>`
    )
    .join("");
}

function heatColor(heat) {
  // Blend the key color toward the accent as frequency rises.
  const from = [38, 42, 51];
  const to = [224, 164, 88];
  const mix = from.map((c, i) => Math.round(c + (to[i] - c) * Math.pow(heat, 0.7)));
  return `rgb(${mix.join(",")})`;
}

async function optimize() {
  const button = $("optimize");
  button.disabled = true;
  button.textContent = "Forging...";
  $("optimize-result").textContent = "";
  try {
    const result = await postJSON("/api/optimize", {
      corpus: corpusText(),
      seed: Number($("seed").value),
      iterations: Number($("iterations").value),
      pin: $("pin").value.toLowerCase().replace(/[^a-z]/g, ""),
      start: "qwerty",
    });
    state.forged = result;
    state.selected = "keyforge";
    const gain = ((result.effort / result.start_score - 1) * 100).toFixed(1);
    $("optimize-result").textContent =
      `forged ${result.rows.join("/")} at effort ${result.effort.toFixed(4)} ` +
      `(${gain}% vs qwerty, ${result.accepted.toLocaleString()} of ` +
      `${result.iterations.toLocaleString()} swaps accepted)`;
    await analyze();
  } catch (error) {
    $("optimize-result").textContent = "error: " + error.message;
  } finally {
    button.disabled = false;
    button.textContent = "Optimize";
  }
}

let analyzeTimer = null;
function scheduleAnalyze() {
  clearTimeout(analyzeTimer);
  analyzeTimer = setTimeout(() => analyze().catch(() => {}), 400);
}

async function init() {
  state.corpora = await (await fetch("/api/corpora")).json();
  $("corpus").value = state.corpora.prose;
  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.corpusKind = chip.dataset.corpus;
      if (state.corpusKind !== "custom") {
        $("corpus").value = state.corpora[state.corpusKind];
        scheduleAnalyze();
      } else {
        $("corpus").focus();
        $("corpus").select();
      }
    });
  });
  $("corpus").addEventListener("input", scheduleAnalyze);
  $("optimize").addEventListener("click", optimize);
  await analyze();
}

init();
