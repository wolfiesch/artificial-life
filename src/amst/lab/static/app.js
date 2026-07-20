const elements = {
  artifactName: document.querySelector("#artifact-name"),
  artifactCommit: document.querySelector("#artifact-commit"),
  modeReplay: document.querySelector("#mode-replay"),
  modeLive: document.querySelector("#mode-live"),
  systemStatus: document.querySelector("#system-status"),
  experimentSummary: document.querySelector("#experiment-summary"),
  runList: document.querySelector("#run-list"),
  runMeta: document.querySelector("#run-meta-list"),
  experimentFilter: document.querySelector("#experiment-filter"),
  configurationFilter: document.querySelector("#configuration-filter"),
  conditionFilter: document.querySelector("#condition-filter"),
  seedFilter: document.querySelector("#seed-filter"),
  startLive: document.querySelector("#start-live"),
  saveLive: document.querySelector("#save-live"),
  viewportKindLabel: document.querySelector("#viewport-kind-label"),
  worldTitle: document.querySelector("#world-title"),
  worldDimensions: document.querySelector("#world-dimensions"),
  worldStateLabel: document.querySelector("#world-state-label"),
  canvasWrap: document.querySelector("#canvas-wrap"),
  viewportGrid: document.querySelector("#viewport-grid"),
  canvas: document.querySelector("#world-canvas"),
  toggleCompare: document.querySelector("#toggle-compare"),
  comparisonPanel: document.querySelector("#comparison-panel"),
  comparisonSelect: document.querySelector("#comparison-select"),
  comparisonCanvas: document.querySelector("#comparison-canvas"),
  comparisonSummary: document.querySelector("#comparison-summary"),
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
  mode: "replay",
  catalog: null,
  liveOptions: null,
  runs: [],
  filteredRuns: [],
  currentRef: null,
  view: null,
  step: 0,
  playing: false,
  timer: null,
  selectedCell: null,
  liveSessionId: null,
  liveView: null,
  livePoll: null,
  liveFollowing: true,
  livePollPending: false,
  comparisonEnabled: false,
  comparisonRef: null,
  comparisonView: null,
  comparisonRequest: 0,
  stepRequest: 0,
  exportedArtifact: null,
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

function typedFrames(dtype, buffer) {
  if (dtype === "uint8") return new Uint8Array(buffer);
  if (dtype === "uint16") return new Uint16Array(buffer);
  if (dtype === "int16") return new Int16Array(buffer);
  if (dtype === "float32") return new Float32Array(buffer);
  throw new Error(`unsupported saved frame dtype: ${dtype}`);
}

async function ensureFrame(view, requestedStep, prefetch = true) {
  if (!view || view.viewport.transport !== "raw-little-endian-v0.1") return;
  const step = viewStep(view, requestedStep);
  const frameIndex = step - view.timeline.start;
  if (view.viewport.frames[frameIndex]) return;
  view._chunkPromises ||= new Map();
  const chunkSize = view.viewport.chunk_size;
  const chunkStart =
    view.timeline.start + Math.floor(frameIndex / chunkSize) * chunkSize;
  if (!view._chunkPromises.has(chunkStart)) {
    const query = new URLSearchParams({
      ref: view.identity.ref,
      start: String(chunkStart),
      count: String(chunkSize),
    });
    const promise = fetch(`${view.viewport.chunk_endpoint}?${query}`).then(
      async (response) => {
        if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
        const count = Number(response.headers.get("X-ALife-Frame-Count"));
        const rows = Number(response.headers.get("X-ALife-Frame-Rows"));
        const columns = Number(response.headers.get("X-ALife-Frame-Columns"));
        const values = typedFrames(view.viewport.dtype, await response.arrayBuffer());
        const cellsPerFrame = rows * columns;
        if (values.length !== count * cellsPerFrame) {
          throw new Error("saved frame chunk has an invalid byte length");
        }
        for (let offset = 0; offset < count; offset += 1) {
          const destination = chunkStart + offset - view.timeline.start;
          view.viewport.frames[destination] = values.subarray(
            offset * cellsPerFrame,
            (offset + 1) * cellsPerFrame,
          );
        }
      },
    );
    view._chunkPromises.set(chunkStart, promise);
  }
  await view._chunkPromises.get(chunkStart);
  const nextStart = chunkStart + chunkSize;
  if (prefetch && nextStart <= view.timeline.end) {
    void ensureFrame(view, nextStart, false).catch(() => {});
  }
}

async function postJson(url, value) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `${response.status} ${response.statusText}`);
  return payload;
}

async function initialize() {
  try {
    [app.catalog, app.liveOptions] = await Promise.all([
      fetchJson("/api/catalog"),
      fetchJson("/api/live/options"),
    ]);
    app.runs = app.catalog.runs;
    renderCatalogHeader();
    initializeFilters();
    initializeComparison();
    const parameters = new URLSearchParams(window.location.search);
    if (parameters.get("mode") === "live") {
      setMode("live");
      if (parameters.get("autostart") === "1") {
        await startLiveRun();
        if (parameters.get("autoplay") === "1") startPlayback();
      }
    } else {
      applyFilters(false);
    }
    if (parameters.get("compare") === "1") setComparison(true);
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
  configureReplayFilters(false);

  elements.experimentFilter.addEventListener("change", () => {
    if (app.mode !== "replay") return;
    configureReplayFilters(false);
    applyFilters(false);
  });
  [
    elements.configurationFilter,
    elements.conditionFilter,
    elements.seedFilter,
  ].forEach((select) =>
    select.addEventListener("change", () => {
      if (app.mode === "replay") applyFilters(true);
    }),
  );
}

function configureReplayFilters(preserve) {
  elements.experimentFilter.disabled = false;
  const scoped = app.runs.filter(
    (run) => run.experiment_id === elements.experimentFilter.value,
  );
  setOptions(
    elements.configurationFilter,
    unique(scoped.map((run) => run.configuration_id)),
    preserve ? elements.configurationFilter.value : "baseline",
    true,
  );
  setOptions(
    elements.conditionFilter,
    unique(scoped.map((run) => run.condition_id)),
    preserve ? elements.conditionFilter.value : "evolving",
    true,
  );
  setOptions(
    elements.seedFilter,
    unique(scoped.map((run) => run.seed)),
    preserve ? elements.seedFilter.value : 101,
    true,
  );
}

function configureLiveFilters() {
  setOptions(elements.experimentFilter, ["evogrid"], "evogrid");
  elements.experimentFilter.disabled = true;
  setOptions(
    elements.configurationFilter,
    app.liveOptions.world_configurations.map((item) => item.configuration_id),
    "baseline",
  );
  setOptions(
    elements.conditionFilter,
    app.liveOptions.conditions.map((item) => item.condition_id),
    "evolving",
  );
  setOptions(elements.seedFilter, app.liveOptions.seed_suggestions, 101);
}

function comparisonLabel(run) {
  return `${run.artifact_id} · ${run.configuration_id} / ${run.condition_id} / seed ${run.seed}`;
}

function initializeComparison() {
  elements.comparisonSelect.replaceChildren();
  app.runs.forEach((run) => {
    elements.comparisonSelect.append(option(run.ref, comparisonLabel(run)));
  });
  const initial = app.runs.find((run) => run.ref !== app.currentRef) || app.runs[0];
  if (initial) {
    app.comparisonRef = initial.ref;
    elements.comparisonSelect.value = initial.ref;
  }
}

function alternateComparisonReference(primaryReference) {
  return app.runs.find((run) => run.ref !== primaryReference)?.ref || app.runs[0]?.ref;
}

async function loadComparison(reference) {
  if (!reference) return;
  const request = ++app.comparisonRequest;
  app.comparisonRef = reference;
  elements.comparisonSelect.value = reference;
  elements.comparisonSelect.disabled = true;
  elements.comparisonSummary.textContent = "READING SAVED REFERENCE";
  try {
    const view = await fetchJson(`/api/run?ref=${encodeURIComponent(reference)}`);
    await ensureFrame(view, app.step);
    if (request !== app.comparisonRequest) return;
    app.comparisonView = view;
    drawWorld();
  } catch (error) {
    if (request === app.comparisonRequest) {
      app.comparisonView = null;
      elements.comparisonSummary.textContent = `REFERENCE UNAVAILABLE — ${error.message}`;
    }
  } finally {
    if (request === app.comparisonRequest) elements.comparisonSelect.disabled = false;
  }
}

function setComparison(enabled) {
  app.comparisonEnabled = enabled;
  elements.toggleCompare.classList.toggle("active", enabled);
  elements.toggleCompare.textContent = enabled ? "COMPARE ON" : "COMPARE";
  elements.viewportGrid.classList.toggle("comparing", enabled);
  elements.comparisonPanel.classList.toggle("hidden", !enabled);
  if (enabled && app.comparisonRef === app.currentRef) {
    app.comparisonRef = alternateComparisonReference(app.currentRef);
    app.comparisonView = null;
  }
  if (enabled && !app.comparisonView) void loadComparison(app.comparisonRef);
  drawWorld();
}

function setMode(mode) {
  if (mode === app.mode) return;
  if (app.mode === "live" && app.liveSessionId) {
    void sendLiveControl("pause");
  }
  stopPlayback(false);
  stopLivePolling();
  app.mode = mode;
  elements.modeReplay.classList.toggle("active", mode === "replay");
  elements.modeLive.classList.toggle("active", mode === "live");
  elements.startLive.classList.toggle("hidden", mode !== "live");
  elements.saveLive.classList.toggle("hidden", mode !== "live");
  elements.systemStatus.textContent = mode === "live" ? "LIVE READY" : "LOCAL";

  if (mode === "replay") {
    setOptions(
      elements.experimentFilter,
      unique(app.runs.map((run) => run.experiment_id)),
      "evogrid",
    );
    configureReplayFilters(false);
    renderCatalogHeader();
    applyFilters(false);
    return;
  }

  configureLiveFilters();
  syncExportButton();

  elements.artifactName.textContent = "IN-MEMORY SESSION";
  elements.artifactCommit.textContent = "not yet an immutable artifact";
  renderRunList();
  if (app.liveView) {
    app.view = app.liveView;
    app.step = Math.min(app.step, app.view.timeline.available_end);
    renderView();
    startLivePolling();
  } else {
    showLiveEmptyState();
  }
}

function showLiveEmptyState() {
  app.view = null;
  app.currentRef = null;
  elements.worldTitle.textContent = "Configure a real EvoGrid run above";
  elements.worldDimensions.textContent = `${app.liveOptions.grid_size} × ${app.liveOptions.grid_size}`;
  elements.worldStateLabel.textContent = "WAITING TO START";
  elements.loading.textContent = "START A LIVE RUN";
  elements.loading.classList.remove("hidden");
  elements.runMeta.replaceChildren();
  elements.auditGrid.replaceChildren();
  elements.charts.replaceChildren();
  elements.metricGrid.replaceChildren();
  elements.ancestryMessage.textContent = "Live evidence will appear as generations are produced.";
  elements.lineageCount.textContent = "0";
  const context = elements.canvas.getContext("2d");
  context.clearRect(0, 0, elements.canvas.width, elements.canvas.height);
  drawComparison();
  syncExportButton();
}

async function startLiveRun() {
  elements.startLive.disabled = true;
  elements.startLive.textContent = "STARTING…";
  try {
    if (app.liveSessionId) {
      await sendLiveControl("stop");
    }
    const view = await postJson("/api/live/session", {
      configuration_id: elements.configurationFilter.value,
      condition_id: elements.conditionFilter.value,
      seed: Number(elements.seedFilter.value),
    });
    app.liveSessionId = view.session.session_id;
    app.liveView = view;
    app.view = view;
    app.currentRef = view.identity.ref;
    app.step = 0;
    app.liveFollowing = true;
    app.exportedArtifact = null;
    renderRunList();
    renderView();
    startLivePolling();
  } catch (error) {
    elements.loading.textContent = `LIVE RUN FAILED — ${error.message}`;
    elements.loading.classList.remove("hidden");
  } finally {
    elements.startLive.disabled = false;
    elements.startLive.textContent = "START LIVE RUN";
  }
}

function startLivePolling() {
  stopLivePolling();
  if (!app.liveSessionId || app.mode !== "live") return;
  app.livePoll = window.setInterval(pollLiveSession, 140);
}

function stopLivePolling() {
  if (app.livePoll) window.clearInterval(app.livePoll);
  app.livePoll = null;
  app.livePollPending = false;
}

async function pollLiveSession() {
  if (!app.liveSessionId || app.livePollPending || app.mode !== "live") return;
  app.livePollPending = true;
  try {
    const view = await fetchJson(
      `/api/live/session?id=${encodeURIComponent(app.liveSessionId)}`,
    );
    app.liveView = view;
    app.view = view;
    const latest = view.timeline.available_end;
    if (app.liveFollowing || app.step > latest) app.step = latest;
    app.playing = view.session.status === "running";
    syncPlayButton();
    renderView();
    if (["completed", "stopped", "error"].includes(view.session.status)) {
      stopLivePolling();
    }
  } catch (error) {
    elements.systemStatus.textContent = "LIVE ERROR";
    elements.loading.textContent = error.message;
    elements.loading.classList.remove("hidden");
    stopLivePolling();
  } finally {
    app.livePollPending = false;
  }
}

async function sendLiveControl(action) {
  if (!app.liveSessionId) return null;
  const view = await postJson("/api/live/control", {
    session_id: app.liveSessionId,
    action,
    speed: Number(elements.speed.value),
  });
  app.liveView = view;
  if (app.mode === "live") {
    app.view = view;
    app.playing = view.session.status === "running";
    syncPlayButton();
    renderView();
  }
  return view;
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
  if (app.mode === "live") {
    if (!app.liveView) {
      const empty = document.createElement("div");
      empty.className = "availability-message";
      empty.textContent = "No live session. Choose a configuration and start one.";
      elements.runList.append(empty);
      return;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "run-button active";
    const dot = document.createElement("span");
    dot.className = "run-dot";
    dot.style.setProperty(
      "--run-color",
      app.liveView.session.status === "completed" ? "#36d6d1" : "#b6f13f",
    );
    const name = document.createElement("span");
    name.className = "run-name";
    name.textContent = `${app.liveView.identity.configuration_id} / ${app.liveView.identity.condition_id}`;
    const status = document.createElement("span");
    status.className = "run-seed";
    status.textContent = app.liveView.session.status.toUpperCase();
    button.append(dot, name, status);
    elements.runList.append(button);
    return;
  }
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
    await ensureFrame(app.view, app.step);
    renderView();
    if (app.comparisonEnabled && app.comparisonRef === reference) {
      const alternate = alternateComparisonReference(reference);
      if (alternate && alternate !== reference) void loadComparison(alternate);
    }
    elements.loading.classList.add("hidden");
  } catch (error) {
    elements.loading.textContent = `UNAVAILABLE — ${error.message}`;
  }
}

function renderView() {
  const { identity, timeline, viewport, inspection, provenance } = app.view;
  if (viewport.frames.some(Boolean)) elements.loading.classList.add("hidden");
  if (app.mode === "live") renderRunList();
  elements.worldTitle.textContent = `${identity.configuration_id} / ${identity.condition_id} / seed ${identity.seed}`;
  elements.viewportKindLabel.textContent =
    viewport.kind === "continuous-field" ? "CONTINUOUS FIELD" : "CATEGORICAL GRID";
  elements.worldDimensions.textContent = `${viewport.dimensions[1]} × ${viewport.dimensions[0]}`;
  elements.timeline.min = timeline.start;
  elements.timeline.max = timeline.available_end ?? timeline.end;
  elements.timelineRange.textContent = `${timeline.start} — ${timeline.end}`;
  elements.generationTotal.textContent = `/ ${String(timeline.end).padStart(3, "0")}`;
  elements.ancestryMessage.textContent = inspection.per_cell_ancestry_reason;
  elements.lineageCount.textContent = inspection.lineage_event_count.toLocaleString();
  elements.worldStateLabel.textContent =
    app.mode === "live" ? `LIVE · ${app.view.session.status.toUpperCase()}` : "SAVED STATE";
  elements.systemStatus.textContent =
    app.mode === "live" ? app.view.session.status.toUpperCase() : "LOCAL";
  if (app.mode === "live") {
    elements.artifactName.textContent = `LIVE · ${app.view.session.session_id}`;
    elements.artifactCommit.textContent = `${app.view.session.steps_per_second} generations / second`;
  }
  syncExportButton();
  renderMeta(identity, provenance, app.view.session);
  renderPalette(viewport.palette);
  renderAudit(app.view.audit);
  renderCharts();
  renderMetrics(app.view.metrics);
  renderTimelineMarkers(timeline);
  void updateStep(app.step);
}

function syncExportButton() {
  if (app.mode !== "live") return;
  const completed = app.liveView?.session.status === "completed";
  elements.saveLive.disabled = !completed || Boolean(app.exportedArtifact);
  if (app.exportedArtifact) {
    elements.saveLive.textContent = app.exportedArtifact.created
      ? "SAVED IMMUTABLY"
      : "IMMUTABLE COPY EXISTS";
  } else {
    elements.saveLive.textContent = completed
      ? "SAVE IMMUTABLE ARTIFACT"
      : "SAVE AFTER COMPLETION";
  }
}

async function exportLiveRun() {
  if (!app.liveSessionId || app.liveView?.session.status !== "completed") return;
  elements.saveLive.disabled = true;
  elements.saveLive.textContent = "SAVING…";
  try {
    app.exportedArtifact = await postJson("/api/live/export", {
      session_id: app.liveSessionId,
    });
    app.catalog = await fetchJson("/api/catalog");
    app.runs = app.catalog.runs;
    initializeComparison();
  } catch (error) {
    elements.saveLive.textContent = `SAVE FAILED — ${error.message}`;
    elements.saveLive.disabled = false;
    return;
  }
  syncExportButton();
}

function renderMeta(identity, provenance, session = null) {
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
  if (session) entries.splice(2, 0, ["status", session.status]);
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
  if (!selected.length) {
    const empty = document.createElement("div");
    empty.className = "metric-empty";
    empty.textContent =
      app.mode === "live"
        ? "Final metrics become available when the live trajectory completes."
        : "No supported metric results in this artifact.";
    elements.metricGrid.append(empty);
    return;
  }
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

async function updateStep(step) {
  if (!app.view) return;
  const request = ++app.stepRequest;
  const availableEnd = app.view.timeline.available_end ?? app.view.timeline.end;
  app.step = Math.max(app.view.timeline.start, Math.min(step, availableEnd));
  elements.timeline.value = app.step;
  elements.generation.textContent = String(app.step).padStart(3, "0");
  try {
    const pending = [ensureFrame(app.view, app.step)];
    if (app.comparisonEnabled && app.comparisonView) {
      pending.push(ensureFrame(app.comparisonView, app.step));
    }
    await Promise.all(pending);
  } catch (error) {
    if (request === app.stepRequest) {
      stopPlayback();
      elements.loading.classList.remove("hidden");
      elements.loading.textContent = `FRAME UNAVAILABLE — ${error.message}`;
    }
    return;
  }
  if (request !== app.stepRequest) return;
  elements.loading.classList.add("hidden");
  drawWorld();
  renderCharts();
  updateCellInspection();
}

function drawWorld() {
  if (!app.view) return;
  drawFrame(elements.canvas, app.view, app.step, app.selectedCell);
  drawComparison();
}

function viewStep(view, requestedStep) {
  const end = view.timeline.available_end ?? view.timeline.end;
  return Math.max(view.timeline.start, Math.min(requestedStep, end));
}

function frameAtStep(view, step) {
  return view.viewport.frames[step - view.timeline.start];
}

function frameValue(view, frame, x, y) {
  if (ArrayBuffer.isView(frame)) {
    return frame[y * view.viewport.dimensions[1] + x];
  }
  return frame[y][x];
}

function drawFrame(canvas, view, requestedStep, selectedCell = null) {
  const step = viewStep(view, requestedStep);
  const frame = frameAtStep(view, step);
  if (!frame?.length) return;
  const [rows, columns] = view.viewport.dimensions;
  const bounds = canvas.getBoundingClientRect();
  const size = Math.max(1, Math.floor(Math.min(bounds.width, bounds.height)));
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.floor(size * ratio);
  canvas.height = Math.floor(size * ratio);
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.fillStyle = "#020303";
  context.fillRect(0, 0, size, size);
  const cellWidth = size / columns;
  const cellHeight = size / rows;
  const gap =
    view.viewport.kind === "continuous-field"
      ? 0
      : Math.max(0.55, Math.min(cellWidth, cellHeight) * 0.08);
  for (let y = 0; y < rows; y += 1) {
    for (let x = 0; x < columns; x += 1) {
      const value = frameValue(view, frame, x, y);
      context.fillStyle = viewportColor(view.viewport, value);
      context.fillRect(
        x * cellWidth + gap,
        y * cellHeight + gap,
        Math.max(1, cellWidth - gap * 2),
        Math.max(1, cellHeight - gap * 2),
      );
    }
  }
  if (selectedCell) {
    context.strokeStyle = "#f2f4ef";
    context.lineWidth = Math.max(1, ratio);
    context.strokeRect(
      selectedCell.x * cellWidth + 0.5,
      selectedCell.y * cellHeight + 0.5,
      cellWidth - 1,
      cellHeight - 1,
    );
  }
}

const parsedPaletteCache = new Map();

function parsedPalette(palette) {
  const key = palette.join("|");
  if (!parsedPaletteCache.has(key)) {
    parsedPaletteCache.set(
      key,
      palette.map((color) => [
        Number.parseInt(color.slice(1, 3), 16),
        Number.parseInt(color.slice(3, 5), 16),
        Number.parseInt(color.slice(5, 7), 16),
      ]),
    );
  }
  return parsedPaletteCache.get(key);
}

function viewportColor(viewport, value) {
  if (viewport.kind !== "continuous-field") {
    return viewport.palette[value % viewport.palette.length];
  }
  const [minimum, maximum] = viewport.value_range || [0, 1];
  const normalized = Math.max(0, Math.min(1, (value - minimum) / (maximum - minimum || 1)));
  const palette = parsedPalette(viewport.palette);
  const position = normalized * (palette.length - 1);
  const lower = Math.floor(position);
  const upper = Math.min(lower + 1, palette.length - 1);
  const mix = position - lower;
  const rgb = palette[lower].map((channel, index) =>
    Math.round(channel * (1 - mix) + palette[upper][index] * mix),
  );
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
}

function displayedCellValue(viewport, value) {
  if (viewport.kind !== "continuous-field") return String(value);
  const [minimum, maximum] = viewport.value_range || [0, 1];
  const [displayMinimum, displayMaximum] = viewport.display_range || [0, 1];
  const normalized = (value - minimum) / (maximum - minimum || 1);
  return (displayMinimum + normalized * (displayMaximum - displayMinimum)).toFixed(4);
}

function drawComparison() {
  if (!app.comparisonEnabled || !app.comparisonView) return;
  const referenceStep = viewStep(app.comparisonView, app.step);
  drawFrame(elements.comparisonCanvas, app.comparisonView, referenceStep);
  renderComparisonSummary(referenceStep);
}

function renderComparisonSummary(referenceStep) {
  const primaryFrame = frameAtStep(app.view, app.step);
  const referenceFrame = frameAtStep(app.comparisonView, referenceStep);
  if (!primaryFrame || !referenceFrame) {
    elements.comparisonSummary.textContent = "READING SAVED REFERENCE";
    return;
  }
  const primaryDimensions = app.view.viewport.dimensions;
  const referenceDimensions = app.comparisonView.viewport.dimensions;
  const viewsMatch =
    app.view.identity.experiment_id === app.comparisonView.identity.experiment_id &&
    app.view.viewport.kind === app.comparisonView.viewport.kind;
  if (!viewsMatch) {
    elements.comparisonSummary.textContent = "DIRECT CELL DIFFERENCE UNAVAILABLE";
    return;
  }
  const dimensionsMatch =
    primaryDimensions[0] === referenceDimensions[0] &&
    primaryDimensions[1] === referenceDimensions[1];
  if (!dimensionsMatch) {
    elements.comparisonSummary.textContent =
      `PRIMARY ${app.step} · REFERENCE ${referenceStep} · DIFFERENT GRID SIZES`;
    return;
  }
  let differences = 0;
  let cells = 0;
  for (let y = 0; y < primaryDimensions[0]; y += 1) {
    for (let x = 0; x < primaryDimensions[1]; x += 1) {
      cells += 1;
      if (
        frameValue(app.view, primaryFrame, x, y) !==
        frameValue(app.comparisonView, referenceFrame, x, y)
      ) differences += 1;
    }
  }
  const percent = cells ? ((differences / cells) * 100).toFixed(1) : "0.0";
  const clamped = referenceStep !== app.step ? ` · REFERENCE ENDS AT ${referenceStep}` : "";
  elements.comparisonSummary.textContent =
    `${differences} / ${cells} CELLS DIFFER · ${percent}%${clamped}`;
}

function updateCellInspection() {
  if (!app.view || !app.selectedCell) {
    elements.cellPosition.textContent = "NO CELL SELECTED";
    elements.cellSwatch.style.background = "#111516";
    return;
  }
  const { x, y } = app.selectedCell;
  const frame = frameAtStep(app.view, app.step);
  if (!frame) return;
  const value = frameValue(app.view, frame, x, y);
  const label = app.view.viewport.value_label.toUpperCase();
  elements.cellPosition.textContent =
    `X ${String(x).padStart(2, "0")} · Y ${String(y).padStart(2, "0")} · ` +
    `${label} ${displayedCellValue(app.view.viewport, value)}`;
  elements.cellSwatch.style.background = viewportColor(app.view.viewport, value);
}

function syncPlayButton() {
  elements.play.textContent = app.playing ? "Ⅱ" : "▶";
  elements.play.classList.toggle("playing", app.playing);
}

function stopPlayback(notifyLive = true) {
  app.playing = false;
  if (app.timer) window.clearInterval(app.timer);
  app.timer = null;
  syncPlayButton();
  if (notifyLive && app.mode === "live" && app.liveSessionId) {
    void sendLiveControl("pause");
  }
}

function startPlayback() {
  if (!app.view) return;
  if (app.mode === "live") {
    if (["completed", "stopped", "error"].includes(app.view.session.status)) return;
    app.liveFollowing = true;
    app.playing = true;
    syncPlayButton();
    void sendLiveControl("play").then(() => startLivePolling());
    return;
  }
  if (app.step >= app.view.timeline.end) updateStep(app.view.timeline.start);
  app.playing = true;
  syncPlayButton();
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
  stopPlayback(app.mode !== "live");
  if (app.mode === "live") app.liveFollowing = false;
  updateStep(Number(event.target.value));
});
elements.play.addEventListener("click", () =>
  app.playing ? stopPlayback() : startPlayback(),
);
elements.stepBack.addEventListener("click", () => {
  stopPlayback(app.mode !== "live");
  if (app.mode === "live") app.liveFollowing = false;
  updateStep(app.step - 1);
});
elements.stepForward.addEventListener("click", () => {
  if (app.mode === "live") {
    stopPlayback(false);
    app.liveFollowing = true;
    void sendLiveControl("step").then(() => startLivePolling());
  } else {
    stopPlayback();
    updateStep(app.step + 1);
  }
});
elements.jumpStart.addEventListener("click", () => {
  stopPlayback(app.mode !== "live");
  if (app.mode === "live") app.liveFollowing = false;
  if (app.view) updateStep(app.view.timeline.start);
});
elements.jumpEnd.addEventListener("click", () => {
  stopPlayback(app.mode !== "live");
  if (app.mode === "live") app.liveFollowing = true;
  if (app.view) {
    updateStep(app.view.timeline.available_end ?? app.view.timeline.end);
  }
});
elements.speed.addEventListener("change", () => {
  if (app.mode === "live" && app.liveSessionId) {
    void sendLiveControl(app.playing ? "play" : "pause");
  } else if (app.playing) {
    stopPlayback();
    startPlayback();
  }
});

elements.modeReplay.addEventListener("click", () => setMode("replay"));
elements.modeLive.addEventListener("click", () => setMode("live"));
elements.startLive.addEventListener("click", startLiveRun);
elements.saveLive.addEventListener("click", exportLiveRun);
elements.toggleCompare.addEventListener("click", () => {
  setComparison(!app.comparisonEnabled);
});
elements.comparisonSelect.addEventListener("change", (event) => {
  void loadComparison(event.target.value);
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
    elements.stepBack.click();
  } else if (event.code === "ArrowRight") {
    elements.stepForward.click();
  }
});

new ResizeObserver(drawWorld).observe(elements.canvasWrap);
initialize();
