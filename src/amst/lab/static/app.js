const elements = {
  artifactName: document.querySelector("#artifact-name"),
  artifactCommit: document.querySelector("#artifact-commit"),
  experimentSummary: document.querySelector("#experiment-summary"),
  runList: document.querySelector("#run-list"),
  runMeta: document.querySelector("#run-meta-list"),
  experimentFilter: document.querySelector("#experiment-filter"),
  configurationFilter: document.querySelector("#configuration-filter"),
  conditionFilter: document.querySelector("#condition-filter"),
  seedFilter: document.querySelector("#seed-filter"),
  worldTitle: document.querySelector("#world-title"),
  worldDimensions: document.querySelector("#world-dimensions"),
  canvasWrap: document.querySelector("#canvas-wrap"),
  canvas: document.querySelector("#world-canvas"),
  loading: document.querySelector("#loading-state"),
  paletteKey: document.querySelector("#palette-key"),
  cellPosition: document.querySelector("#cell-position"),
  cellSwatch: document.querySelector("#cell-swatch"),
  auditGrid: document.querySelector("#audit-grid"),
  charts: document.querySelector("#charts"),
  ancestryMessage: document.querySelector("#ancestry-message"),
  lineageCount: document.querySelector("#lineage-count"),
  metricGrid: document.querySelector("#metric-grid"),
  timeline: document.querySelector("#timeline"),
  timelineRange: document.querySelector("#timeline-range"),
  timelineMarkers: document.querySelector("#timeline-markers"),
  jumpStart: document.querySelector("#jump-start"),
  stepBack: document.querySelector("#step-back"),
  play: document.querySelector("#play"),
  stepForward: document.querySelector("#step-forward"),
  jumpEnd: document.querySelector("#jump-end"),
  speed: document.querySelector("#speed"),
  generation: document.querySelector("#generation"),
  generationTotal: document.querySelector("#generation-total"),
};

const app = {
  catalog: null,
  runs: [],
  filteredRuns: [],
  currentRef: null,
  view: null,
  step: 0,
  playing: false,
  timer: null,
  selectedCell: null,
};

const metricPreference = [
  "modes_exact_change",
  "modes_exact_novelty",
  "modes_exact_ecology",
  "modes_exact_complexity",
  "dinov2_asal_historical_novelty",
  "asal_clip_historical_novelty",
  "raw_state_entropy",
  "compression_resistance",
];

function option(value, label = value) {
  const item = document.createElement("option");
  item.value = String(value);
  item.textContent = String(label);
  return item;
}

function unique(values) {
  return [...new Set(values)].sort((a, b) => String(a).localeCompare(String(b)));
}

function setOptions(select, values, preferred, includeAll = false) {
  select.replaceChildren();
  if (includeAll) select.append(option("*", "All"));
  values.forEach((value) => select.append(option(value)));
  if (preferred !== undefined && values.map(String).includes(String(preferred))) {
    select.value = String(preferred);
  }
}

function conditionColor(name) {
  const colors = ["#36d6d1", "#b6f13f", "#ff725c", "#f3b54a", "#9d5cf5"];
  let hash = 0;
  for (const character of name) hash = (hash * 31 + character.charCodeAt(0)) | 0;
  return colors[Math.abs(hash) % colors.length];
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.json();
}

async function initialize() {
  try {
    app.catalog = await fetchJson("/api/catalog");
    app.runs = app.catalog.runs;
    renderCatalogHeader();
    initializeFilters();
    applyFilters(false);
  } catch (error) {
    elements.loading.textContent = `UNAVAILABLE — ${error.message}`;
  }
}

function renderCatalogHeader() {
  const artifact = app.catalog.artifacts[0];
  elements.artifactName.textContent = artifact.artifact_id;
  elements.artifactCommit.textContent = artifact.source_commit
    ? `commit ${artifact.source_commit.slice(0, 10)}`
    : "source revision unavailable";
  elements.experimentSummary.replaceChildren();
  app.catalog.experiments.forEach((experiment) => {
    const row = document.createElement("div");
    row.className = "experiment-row";
    const name = document.createElement("strong");
    name.textContent = experiment.display_name;
    const count = document.createElement("span");
    count.textContent = `${experiment.run_count} RUNS`;
    row.append(name, count);
    elements.experimentSummary.append(row);
  });
}

function initializeFilters() {
  const experiments = unique(app.runs.map((run) => run.experiment_id));
  setOptions(elements.experimentFilter, experiments, "evogrid");
  setOptions(
    elements.configurationFilter,
    unique(app.runs.map((run) => run.configuration_id)),
    "baseline",
    true,
  );
  setOptions(
    elements.conditionFilter,
    unique(app.runs.map((run) => run.condition_id)),
    "evolving",
    true,
  );
  setOptions(elements.seedFilter, unique(app.runs.map((run) => run.seed)), 101, true);

  [
    elements.experimentFilter,
    elements.configurationFilter,
    elements.conditionFilter,
    elements.seedFilter,
  ].forEach((select) => select.addEventListener("change", () => applyFilters(true)));
}

function matches(value, expected) {
  return expected === "*" || String(value) === expected;
}

function applyFilters(preserveCurrent) {
  app.filteredRuns = app.runs.filter(
    (run) =>
      matches(run.experiment_id, elements.experimentFilter.value) &&
      matches(run.configuration_id, elements.configurationFilter.value) &&
      matches(run.condition_id, elements.conditionFilter.value) &&
      matches(run.seed, elements.seedFilter.value),
  );
  renderRunList();
  const currentStillVisible = app.filteredRuns.some((run) => run.ref === app.currentRef);
  if ((!preserveCurrent || !currentStillVisible) && app.filteredRuns.length) {
    loadRun(app.filteredRuns[0].ref);
  }
}

function renderRunList() {
  elements.runList.replaceChildren();
  app.filteredRuns.slice(0, 100).forEach((run) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `run-button${run.ref === app.currentRef ? " active" : ""}`;
    button.addEventListener("click", () => loadRun(run.ref));

    const dot = document.createElement("span");
    dot.className = "run-dot";
    dot.style.setProperty("--run-color", conditionColor(run.condition_id));
    const name = document.createElement("span");
    name.className = "run-name";
    name.textContent = `${run.configuration_id} / ${run.condition_id}`;
    const seed = document.createElement("span");
    seed.className = "run-seed";
    seed.textContent = run.seed;
    button.append(dot, name, seed);
    elements.runList.append(button);
  });
  if (!app.filteredRuns.length) {
    const empty = document.createElement("div");
    empty.className = "availability-message";
    empty.textContent = "No runs match these filters.";
    elements.runList.append(empty);
  }
}

async function loadRun(reference) {
  stopPlayback();
  app.currentRef = reference;
  app.selectedCell = null;
  elements.loading.classList.remove("hidden");
  elements.loading.textContent = "READING ARTIFACT";
  renderRunList();
  try {
    app.view = await fetchJson(`/api/run?ref=${encodeURIComponent(reference)}`);
    app.step = app.view.timeline.start;
    renderView();
    elements.loading.classList.add("hidden");
  } catch (error) {
    elements.loading.textContent = `UNAVAILABLE — ${error.message}`;
  }
}

function renderView() {
  const { identity, timeline, viewport, inspection, provenance } = app.view;
  elements.worldTitle.textContent = `${identity.configuration_id} / ${identity.condition_id} / seed ${identity.seed}`;
  elements.worldDimensions.textContent = `${viewport.dimensions[1]} × ${viewport.dimensions[0]}`;
  elements.timeline.min = timeline.start;
  elements.timeline.max = timeline.end;
  elements.timelineRange.textContent = `${timeline.start} — ${timeline.end}`;
  elements.generationTotal.textContent = `/ ${String(timeline.end).padStart(3, "0")}`;
  elements.ancestryMessage.textContent = inspection.per_cell_ancestry_reason;
  elements.lineageCount.textContent = inspection.lineage_event_count.toLocaleString();
  renderMeta(identity, provenance);
  renderPalette(viewport.palette);
  renderAudit(app.view.audit);
  renderCharts();
  renderMetrics(app.view.metrics);
  renderTimelineMarkers(timeline);
  updateStep(app.step);
}

function renderMeta(identity, provenance) {
  const entries = [
    ["experiment", identity.experiment_name],
    ["run", identity.run_id],
    ["configuration", identity.configuration_id],
    ["condition", identity.condition_id],
    ["seed", identity.seed],
    ["adapter", identity.adapter_id],
    ["commit", provenance.source_commit?.slice(0, 10) || "unavailable"],
    ["artifact clean", provenance.source_dirty === false ? "yes" : "no"],
  ];
  elements.runMeta.replaceChildren();
  entries.forEach(([label, value]) => {
    const term = document.createElement("dt");
    term.textContent = label;
    const description = document.createElement("dd");
    description.textContent = value;
    description.title = String(value);
    elements.runMeta.append(term, description);
  });
}

function renderPalette(palette) {
  elements.paletteKey.replaceChildren();
  palette.forEach((color) => {
    const item = document.createElement("span");
    item.className = "palette-item";
    item.style.setProperty("--palette-color", color);
    elements.paletteKey.append(item);
  });
}

function renderAudit(audit) {
  elements.auditGrid.replaceChildren();
  audit.slice(0, 5).forEach((item) => {
    const wrapper = document.createElement("div");
    wrapper.className = `audit-item ${item.status}`;
    wrapper.title = `${item.label}: ${item.status}`;
    const code = document.createElement("span");
    code.className = "audit-code";
    code.textContent = item.code;
    const label = document.createElement("span");
    label.className = "audit-label";
    label.textContent = item.label;
    wrapper.append(code, label);
    elements.auditGrid.append(wrapper);
  });
}

function chartValueAtStep(chart, step) {
  if (!chart.values.length) return null;
  let best = 0;
  let distance = Number.POSITIVE_INFINITY;
  chart.times.forEach((time, index) => {
    const candidate = Math.abs(time - step);
    if (candidate < distance) {
      distance = candidate;
      best = index;
    }
  });
  return chart.values[best];
}

function createChart(chart) {
  const block = document.createElement("div");
  block.className = "chart-block";
  const head = document.createElement("div");
  head.className = "chart-head";
  const label = document.createElement("span");
  label.textContent = chart.label;
  const value = document.createElement("strong");
  const current = chartValueAtStep(chart, app.step);
  value.textContent = formatScore(current);
  value.style.color = chart.color;
  head.append(label, value);

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "chart-svg");
  svg.setAttribute("viewBox", "0 0 300 64");
  svg.setAttribute("preserveAspectRatio", "none");
  const finite = chart.values.filter(Number.isFinite);
  const low = Math.min(...finite);
  const high = Math.max(...finite);
  const range = high - low || 1;
  const timeLow = Math.min(...chart.times);
  const timeHigh = Math.max(...chart.times);
  const timeRange = timeHigh - timeLow || 1;
  const points = chart.values
    .map((item, index) => {
      const x = ((chart.times[index] - timeLow) / timeRange) * 298 + 1;
      const y = 58 - ((item - low) / range) * 50;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
  const polyline = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  polyline.setAttribute("points", points);
  polyline.setAttribute("fill", "none");
  polyline.setAttribute("stroke", chart.color);
  polyline.setAttribute("stroke-width", "1.6");
  polyline.setAttribute("vector-effect", "non-scaling-stroke");
  const cursor = document.createElementNS("http://www.w3.org/2000/svg", "line");
  const cursorX = ((app.step - timeLow) / timeRange) * 298 + 1;
  cursor.setAttribute("x1", cursorX);
  cursor.setAttribute("x2", cursorX);
  cursor.setAttribute("y1", "0");
  cursor.setAttribute("y2", "64");
  cursor.setAttribute("stroke", "#f2f4ef");
  cursor.setAttribute("stroke-opacity", "0.35");
  cursor.setAttribute("stroke-width", "1");
  svg.append(polyline, cursor);
  block.append(head, svg);
  return block;
}

function renderCharts() {
  elements.charts.replaceChildren();
  const preferredIds = ["mean_reward", "unique_genomes"];
  let charts = preferredIds
    .map((id) => app.view.charts.find((chart) => chart.chart_id === id))
    .filter(Boolean);
  if (charts.length < 2) charts = app.view.charts.slice(0, 2);
  charts.forEach((chart) => elements.charts.append(createChart(chart)));
}

function formatScore(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  const number = Number(value);
  if (Math.abs(number) >= 1000) return Math.round(number).toLocaleString();
  if (Math.abs(number) >= 10) return number.toFixed(1);
  return number.toFixed(3);
}

function renderMetrics(metrics) {
  const rank = (metric) => {
    const index = metricPreference.indexOf(metric.metric_id);
    return index === -1 ? 999 : index;
  };
  const selected = metrics
    .filter((metric) => metric.status === "ok")
    .sort((left, right) => rank(left) - rank(right))
    .slice(0, 4);
  elements.metricGrid.replaceChildren();
  selected.forEach((metric) => {
    const item = document.createElement("div");
    item.className = "metric-item";
    item.title = `${metric.label}; ${metric.score_direction} is better only within this metric's stated boundary`;
    const label = document.createElement("span");
    label.textContent = metric.label;
    const score = document.createElement("strong");
    score.textContent = formatScore(metric.score);
    item.append(label, score);
    elements.metricGrid.append(item);
  });
}

function renderTimelineMarkers(timeline) {
  elements.timelineMarkers.replaceChildren();
  const range = timeline.end - timeline.start || 1;
  timeline.markers.forEach((marker) => {
    const item = document.createElement("div");
    item.className = "timeline-marker";
    item.style.left = `${((marker.step - timeline.start) / range) * 100}%`;
    const label = document.createElement("span");
    label.textContent = `${marker.label} · ${marker.step}`;
    item.append(label);
    elements.timelineMarkers.append(item);
  });
}

function updateStep(step) {
  if (!app.view) return;
  app.step = Math.max(app.view.timeline.start, Math.min(step, app.view.timeline.end));
  elements.timeline.value = app.step;
  elements.generation.textContent = String(app.step).padStart(3, "0");
  drawWorld();
  renderCharts();
  updateCellInspection();
}

function drawWorld() {
  if (!app.view) return;
  const frame = app.view.viewport.frames[app.step];
  const rows = frame.length;
  const columns = frame[0].length;
  const bounds = elements.canvas.getBoundingClientRect();
  const size = Math.max(1, Math.floor(Math.min(bounds.width, bounds.height)));
  const ratio = window.devicePixelRatio || 1;
  elements.canvas.width = Math.floor(size * ratio);
  elements.canvas.height = Math.floor(size * ratio);
  const context = elements.canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.fillStyle = "#020303";
  context.fillRect(0, 0, size, size);
  const cellWidth = size / columns;
  const cellHeight = size / rows;
  const gap = Math.max(0.55, Math.min(cellWidth, cellHeight) * 0.08);
  frame.forEach((row, y) => {
    row.forEach((value, x) => {
      context.fillStyle = app.view.viewport.palette[value % app.view.viewport.palette.length];
      context.fillRect(
        x * cellWidth + gap,
        y * cellHeight + gap,
        Math.max(1, cellWidth - gap * 2),
        Math.max(1, cellHeight - gap * 2),
      );
    });
  });
  if (app.selectedCell) {
    context.strokeStyle = "#f2f4ef";
    context.lineWidth = Math.max(1, ratio);
    context.strokeRect(
      app.selectedCell.x * cellWidth + 0.5,
      app.selectedCell.y * cellHeight + 0.5,
      cellWidth - 1,
      cellHeight - 1,
    );
  }
}

function updateCellInspection() {
  if (!app.view || !app.selectedCell) {
    elements.cellPosition.textContent = "NO CELL SELECTED";
    elements.cellSwatch.style.background = "#111516";
    return;
  }
  const { x, y } = app.selectedCell;
  const value = app.view.viewport.frames[app.step][y][x];
  elements.cellPosition.textContent = `X ${String(x).padStart(2, "0")} · Y ${String(y).padStart(2, "0")} · GENOME ${value}`;
  elements.cellSwatch.style.background = app.view.viewport.palette[value];
}

function stopPlayback() {
  app.playing = false;
  if (app.timer) window.clearInterval(app.timer);
  app.timer = null;
  elements.play.textContent = "▶";
  elements.play.classList.remove("playing");
}

function startPlayback() {
  if (!app.view) return;
  if (app.step >= app.view.timeline.end) updateStep(app.view.timeline.start);
  app.playing = true;
  elements.play.textContent = "Ⅱ";
  elements.play.classList.add("playing");
  const delay = Math.max(30, 250 / Number(elements.speed.value));
  app.timer = window.setInterval(() => {
    if (app.step >= app.view.timeline.end) {
      stopPlayback();
      return;
    }
    updateStep(app.step + 1);
  }, delay);
}

elements.timeline.addEventListener("input", (event) => {
  stopPlayback();
  updateStep(Number(event.target.value));
});
elements.play.addEventListener("click", () => (app.playing ? stopPlayback() : startPlayback()));
elements.stepBack.addEventListener("click", () => {
  stopPlayback();
  updateStep(app.step - 1);
});
elements.stepForward.addEventListener("click", () => {
  stopPlayback();
  updateStep(app.step + 1);
});
elements.jumpStart.addEventListener("click", () => {
  stopPlayback();
  if (app.view) updateStep(app.view.timeline.start);
});
elements.jumpEnd.addEventListener("click", () => {
  stopPlayback();
  if (app.view) updateStep(app.view.timeline.end);
});
elements.speed.addEventListener("change", () => {
  if (app.playing) {
    stopPlayback();
    startPlayback();
  }
});

elements.canvas.addEventListener("click", (event) => {
  if (!app.view) return;
  const bounds = elements.canvas.getBoundingClientRect();
  const [rows, columns] = app.view.viewport.dimensions;
  const x = Math.min(columns - 1, Math.floor(((event.clientX - bounds.left) / bounds.width) * columns));
  const y = Math.min(rows - 1, Math.floor(((event.clientY - bounds.top) / bounds.height) * rows));
  app.selectedCell = { x, y };
  drawWorld();
  updateCellInspection();
});

window.addEventListener("keydown", (event) => {
  if (event.target.matches("select, input, button")) return;
  if (event.code === "Space") {
    event.preventDefault();
    app.playing ? stopPlayback() : startPlayback();
  } else if (event.code === "ArrowLeft") {
    stopPlayback();
    updateStep(app.step - 1);
  } else if (event.code === "ArrowRight") {
    stopPlayback();
    updateStep(app.step + 1);
  }
});

new ResizeObserver(drawWorld).observe(elements.canvasWrap);
initialize();
