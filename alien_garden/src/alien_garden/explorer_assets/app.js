"use strict";

const SCHEMAS = Object.freeze({
  archive: "alien-garden-expedition-explorer-v0.1",
  discovery: "alien-garden-microscope-discovery-v0.1",
  tour: "alien-garden-cinematic-tour-v0.1",
  branch: "alien-garden-branch-request-v0.1",
  remix: "alien-garden-remix-request-v0.1",
  renderReceipt: "alien-garden-presentation-receipt-v0.2",
  presentationBundle: "alien-garden-presentation-bundle-v0.1",
});
const PALETTES = Object.freeze({
  aurora: [[1.0, 0.22, 0.42], [0.12, 0.92, 1.0], [0.62, 0.36, 1.0], [0.2, 1.0, 0.58]],
  ember: [[1.0, 0.18, 0.04], [1.0, 0.72, 0.12], [0.72, 0.1, 1.0], [0.16, 0.74, 1.0]],
  abyss: [[0.08, 0.62, 1.0], [0.55, 0.12, 1.0], [0.0, 1.0, 0.72], [1.0, 0.2, 0.62]],
  mono: [[0.92, 0.97, 1.0], [0.58, 0.72, 0.82], [0.78, 0.82, 0.88], [0.44, 0.52, 0.6]],
});
const SCORE_NAMES = ["novelty", "diversity", "stability", "surprise", "visual_interest"];
const RESOURCE_NOTICE = "This discovery has no resource field. Resource overlay controls are disabled.";
const LIVING_RENDERER_NOTICE = "Living mode is unavailable in this browser. The microscope has fallen back to the smooth scientific field.";
const LIVING_CHANNEL_NOTICE = "Living mode supports one to four matter channels. This world is shown as a smooth scientific field.";
const MAX_CAPTURE_PIXELS = 250000000;
const MAX_CAPTURE_WORKING_BYTES = 1500000000;
const $ = (id) => document.getElementById(id);
const state = {
  archive: null,
  records: [],
  visibleRecords: [],
  activeClusters: new Set(),
  thresholds: Object.fromEntries(SCORE_NAMES.map((name) => [name, 0])),
  bookmarks: new Set(),
  discovery: null,
  record: null,
  loadGeneration: 0,
  frameIndex: 0,
  frameCache: new Map(),
  playing: false,
  timer: null,
  camera: { centerX: 0.5, centerY: 0.5, zoom: 1 },
  palette: "aurora",
  renderMode: "living",
  exposure: 1,
  channels: [],
  resourceOpacity: 0.45,
  showResources: false,
  showGrid: false,
  showMotion: true,
  motionStrength: 0.55,
  showProbe: true,
  pointer: null,
  pointers: new Map(),
  pinchDistance: null,
  shots: [],
  tourPlaying: false,
  recorder: null,
  recordingChunks: [],
  integrityUnavailableShown: false,
  livingRenderer: null,
  livingRendererUnavailable: false,
};

function formatNumber(value, digits = 4) {
  if (!Number.isFinite(Number(value))) return "n/a";
  const number = Number(value);
  if (number !== 0 && (Math.abs(number) >= 1e5 || Math.abs(number) < 1e-3)) return number.toExponential(3);
  return number.toFixed(digits).replace(/\.?0+$/, "");
}

function shortId(value, size = 12) {
  const text = String(value || "");
  return text.length > size ? `${text.slice(0, size)}…` : text;
}

function escapeText(value) {
  return String(value ?? "");
}

function setStatus(element, message, error = false) {
  element.textContent = message;
  element.classList.toggle("error", error);
}

function announce(message) {
  $("sr-announcer").textContent = message;
}

function addNotice(message) {
  const notices = $("support-notices");
  const lines = notices.textContent ? notices.textContent.split("\n") : [];
  if (!lines.includes(message)) lines.push(message);
  notices.textContent = lines.join("\n");
  notices.hidden = false;
}
function removeNotice(message) {
  const notices = $("support-notices");
  const lines = notices.textContent ? notices.textContent.split("\n").filter((line) => line !== message) : [];
  notices.textContent = lines.join("\n");
  notices.hidden = lines.length === 0;
}

function downloadBlob(name, blob) {
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(blob);
  anchor.download = name;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
}

function canonicalize(value) {
  if (Array.isArray(value)) return value.map(canonicalize);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonicalize(value[key])]));
  }
  return value;
}

function downloadJson(name, value, canonical = false) {
  const document = canonical ? `${JSON.stringify(canonicalize(value))}\n` : `${JSON.stringify(value, null, 2)}\n`;
  downloadBlob(name, new Blob([document], { type: "application/json" }));
}

function setDefinitionList(element, entries) {
  element.replaceChildren();
  for (const [label, value] of entries) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = escapeText(value);
    row.append(term, description);
    element.append(row);
  }
}

function loadBookmarks() {
  if (!state.archive) return;
  try {
    const values = JSON.parse(localStorage.getItem(`alien-garden:${state.archive.expedition_id}:bookmarks`) || "[]");
    state.bookmarks = new Set(Array.isArray(values) ? values.map(String) : []);
  } catch {
    state.bookmarks = new Set();
    addNotice("Bookmarks are unavailable because browser storage could not be read.");
  }
}

function saveBookmarks() {
  try {
    localStorage.setItem(`alien-garden:${state.archive.expedition_id}:bookmarks`, JSON.stringify([...state.bookmarks].sort()));
  } catch {
    addNotice("Bookmarks are session-only because browser storage is unavailable.");
  }
}

function toggleBookmark(candidateId) {
  if (state.bookmarks.has(candidateId)) state.bookmarks.delete(candidateId);
  else state.bookmarks.add(candidateId);
  saveBookmarks();
  if (state.record && state.record.candidate_id === candidateId) updateBookmarkButton();
  applyFilters();
}

async function fetchJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response.json();
}

async function sha256(buffer) {
  if (!globalThis.crypto?.subtle) {
    if (!state.integrityUnavailableShown) {
      addNotice("Binary hash verification is unavailable in this browser context. Serve the site from localhost for integrity checks.");
      state.integrityUnavailableShown = true;
    }
    return null;
  }
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function fetchFloat32(url, expectedHash, expectedLength) {
  const response = await fetch(url, { cache: "force-cache" });
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  const buffer = await response.arrayBuffer();
  if (buffer.byteLength !== expectedLength * 4) {
    throw new Error(`${url}: expected ${expectedLength * 4} bytes, received ${buffer.byteLength}`);
  }
  const digest = await sha256(buffer);
  if (digest && digest !== expectedHash) throw new Error(`${url}: SHA-256 mismatch`);
  return new Float32Array(buffer);
}

function renderExpeditionMetadata() {
  setDefinitionList($("expedition-meta"), [
    ["expedition", shortId(state.archive.expedition_id)],
    ["evaluated", state.archive.evaluated_count],
    ["retained", state.records.length],
    ["strategy", state.archive.strategy],
  ]);
}

function scoreBar(name, value) {
  const row = document.createElement("div");
  row.className = "card-score";
  const label = document.createElement("span");
  label.className = "name";
  label.textContent = name.replaceAll("_", " ");
  const bar = document.createElement("span");
  bar.className = "bar";
  const fill = document.createElement("i");
  const maximum = Math.max(1, ...state.records.map((record) => Number(record.scores?.[name] || 0)));
  fill.style.width = `${Math.max(0, Math.min(100, Number(value || 0) / maximum * 100))}%`;
  bar.append(fill);
  const output = document.createElement("span");
  output.className = "value";
  output.textContent = formatNumber(value, 3);
  row.append(label, bar, output);
  return row;
}

function buildFilterControls() {
  const clusters = new Map();
  for (const record of state.records) clusters.set(record.cluster, (clusters.get(record.cluster) || 0) + 1);
  const chips = $("cluster-chips");
  chips.replaceChildren();
  for (const [cluster, count] of [...clusters.entries()].sort()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "cluster-chip";
    button.dataset.cluster = cluster;
    button.setAttribute("aria-pressed", "false");
    button.append(document.createTextNode(cluster));
    const countNode = document.createElement("span");
    countNode.className = "count";
    countNode.textContent = String(count);
    button.append(countNode);
    button.addEventListener("click", () => {
      if (state.activeClusters.has(cluster)) state.activeClusters.delete(cluster);
      else state.activeClusters.add(cluster);
      button.setAttribute("aria-pressed", String(state.activeClusters.has(cluster)));
      applyFilters();
    });
    chips.append(button);
  }

  const body = $("score-filters-body");
  body.replaceChildren();
  for (const name of SCORE_NAMES) {
    const maximum = Math.max(0.01, ...state.records.map((record) => Number(record.scores?.[name] || 0)));
    const wrapper = document.createElement("label");
    wrapper.className = "score-filter";
    const head = document.createElement("span");
    head.className = "score-filter-head";
    const title = document.createElement("span");
    title.textContent = name.replaceAll("_", " ");
    const output = document.createElement("output");
    output.textContent = "0";
    head.append(title, output);
    const input = document.createElement("input");
    input.type = "range";
    input.min = "0";
    input.max = String(maximum);
    input.step = String(maximum / 100);
    input.value = "0";
    input.dataset.score = name;
    input.addEventListener("input", () => {
      state.thresholds[name] = Number(input.value);
      output.textContent = formatNumber(input.value, 3);
      applyFilters();
    });
    wrapper.append(head, input);
    body.append(wrapper);
  }
  buildSteeringEditors();
}

function makeNumberEditor(label, first, second, names) {
  const row = document.createElement("label");
  row.className = "steering-editor";
  const title = document.createElement("span");
  title.textContent = label.replaceAll("_", " ");
  row.append(title);
  for (const [value, name] of [[first, names[0]], [second, names[1]]]) {
    const input = document.createElement("input");
    input.type = "number";
    input.step = "any";
    input.value = String(value);
    input.dataset.name = label;
    input.dataset.field = name;
    input.setAttribute("aria-label", `${label} ${name}`);
    row.append(input);
  }
  return row;
}

function buildSteeringEditors() {
  const expedition = state.archive.expedition;
  const ranges = $("range-editors");
  const weights = $("weight-editors");
  ranges.replaceChildren();
  weights.replaceChildren();
  for (const [name, range] of Object.entries(expedition.parameter_ranges || {})) {
    ranges.append(makeNumberEditor(name, range.minimum, range.maximum, ["minimum", "maximum"]));
  }
  for (const [name, value] of Object.entries(expedition.steering || {})) {
    weights.append(makeNumberEditor(name, value, "", ["value", "unused"]));
    weights.lastElementChild.lastElementChild.remove();
  }
}

function exportSteering() {
  const specification = structuredClone(state.archive.expedition);
  for (const input of $("range-editors").querySelectorAll("input")) {
    specification.parameter_ranges[input.dataset.name][input.dataset.field] = Number(input.value);
  }
  for (const input of $("weight-editors").querySelectorAll("input")) {
    specification.steering[input.dataset.name] = Number(input.value);
  }
  for (const [name, range] of Object.entries(specification.parameter_ranges)) {
    if (!Number.isFinite(range.minimum) || !Number.isFinite(range.maximum) || range.minimum > range.maximum) {
      addNotice(`Cannot export steering: invalid ${name} range.`);
      return;
    }
  }
  downloadJson("expedition-steered.json", specification);
}

function searchable(record) {
  return JSON.stringify({
    id: record.candidate_id,
    cluster: record.cluster,
    bin: record.bin_label,
    seed: record.seed,
    parameters: record.parameters,
    provenance: record.provenance,
  }).toLowerCase();
}

function applyFilters() {
  if (!state.archive) return;
  const query = $("search").value.trim().toLowerCase();
  const bookmarkedOnly = $("bookmarked-only").checked;
  let records = state.records.filter((record) => {
    if (query && !searchable(record).includes(query)) return false;
    if (bookmarkedOnly && !state.bookmarks.has(record.candidate_id)) return false;
    if (state.activeClusters.size && !state.activeClusters.has(record.cluster)) return false;
    return SCORE_NAMES.every((name) => Number(record.scores?.[name] || 0) >= state.thresholds[name]);
  });
  const sort = $("sort").value;
  const descendingScore = SCORE_NAMES.includes(sort) ? sort : sort === "composite" ? "composite" : null;
  records = [...records].sort((left, right) => {
    if (descendingScore) return Number(right.scores?.[descendingScore] || 0) - Number(left.scores?.[descendingScore] || 0) || left.candidate_id.localeCompare(right.candidate_id);
    if (sort === "generation-asc") return left.generation - right.generation || left.candidate_id.localeCompare(right.candidate_id);
    if (sort === "generation-desc") return right.generation - left.generation || left.candidate_id.localeCompare(right.candidate_id);
    return left.candidate_id.localeCompare(right.candidate_id);
  });
  state.visibleRecords = records;
  renderCards();
}

function renderCards() {
  const grid = $("card-grid");
  grid.replaceChildren();
  for (const record of state.visibleRecords) {
    const card = document.createElement("li");
    card.className = "card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", `Open candidate ${record.candidate_id}`);
    const top = document.createElement("div");
    top.className = "card-top";
    const id = document.createElement("code");
    id.className = "card-id";
    id.textContent = shortId(record.candidate_id, 18);
    id.title = record.candidate_id;
    const bookmark = document.createElement("span");
    bookmark.className = `card-bookmark${state.bookmarks.has(record.candidate_id) ? " is-bookmarked" : ""}`;
    bookmark.textContent = state.bookmarks.has(record.candidate_id) ? "★" : "☆";
    bookmark.setAttribute("aria-hidden", "true");
    top.append(id, bookmark);
    const image = document.createElement("img");
    image.className = "card-strip";
    image.src = record.thumbnail_url;
    image.alt = `Final state preview for ${shortId(record.candidate_id)}`;
    image.loading = "lazy";
    const facts = document.createElement("div");
    facts.className = "card-facts";
    for (const [label, value] of [["cluster", record.cluster], ["bin", record.bin_label], ["gen", record.generation]]) {
      const item = document.createElement("span");
      const strong = document.createElement("b");
      item.append(document.createTextNode(`${label} `), strong);
      strong.textContent = escapeText(value);
      facts.append(item);
    }
    const scores = document.createElement("div");
    scores.className = "card-scores";
    for (const name of ["novelty", "diversity", "visual_interest"]) scores.append(scoreBar(name, record.scores?.[name]));
    card.append(top, image, facts, scores);
    const open = () => openCandidate(record);
    card.addEventListener("click", open);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      }
      if (event.key.toLowerCase() === "b") {
        event.preventDefault();
        toggleBookmark(record.candidate_id);
      }
    });
    grid.append(card);
  }
  $("result-count").textContent = `${state.visibleRecords.length} of ${state.records.length} retained discoveries`;
  $("empty-state").hidden = state.visibleRecords.length !== 0;
}

function resetFilters() {
  $("search").value = "";
  $("sort").value = "composite";
  $("bookmarked-only").checked = false;
  state.activeClusters.clear();
  for (const button of $("cluster-chips").querySelectorAll("button")) button.setAttribute("aria-pressed", "false");
  for (const input of $("score-filters-body").querySelectorAll("input")) {
    input.value = "0";
    state.thresholds[input.dataset.score] = 0;
    input.previousElementSibling.querySelector("output").textContent = "0";
  }
  applyFilters();
}

async function openCandidate(record) {
  const loadGeneration = ++state.loadGeneration;
  stopPlayback();
  state.record = record;
  state.discovery = null;
  state.frameCache.clear();
  state.frameIndex = 0;
  state.camera = { centerX: 0.5, centerY: 0.5, zoom: 1 };
  state.palette = "aurora";
  state.renderMode = "living";
  state.exposure = 1;
  state.shots = [];
  $("gallery-view").hidden = true;
  $("microscope-view").hidden = false;
  window.scrollTo(0, 0);
  $("back-to-archive").hidden = false;
  $("toggle-chrome").hidden = false;
  setStatus($("stage-overlay"), "Loading verified discovery…");
  $("stage-overlay").hidden = false;
  try {
    const discovery = await fetchJson(record.discovery_url);
    if (loadGeneration !== state.loadGeneration || state.record !== record) return;
    if (discovery.schema_version !== SCHEMAS.discovery) throw new Error(`unsupported discovery schema ${discovery.schema_version}`);
    if (discovery.candidate.candidate_id !== record.candidate_id) throw new Error("discovery candidate identity mismatch");
    if (!Array.isArray(discovery.frames) || discovery.frames.length === 0) throw new Error("discovery has no replay frames");
    state.discovery = discovery;
    state.channels = Array.from({ length: discovery.world.channels }, (_, index) => ({ enabled: true, ramp: 1, index }));
    populateCandidatePanels();
    populateChannelControls();
    populateBranchControls();
    updateTourControls();
    $("scrub").max = String(discovery.frames.length - 1);
    $("frame-count").textContent = `· frame 1 of ${discovery.frames.length}`;
    removeNotice(RESOURCE_NOTICE);
    $("resources-toggle").disabled = !discovery.world.resource_available;
    $("resources-opacity").disabled = !discovery.world.resource_available;
    if (!discovery.world.resource_available) addNotice(RESOURCE_NOTICE);
    await setFrame(0);
    if (loadGeneration !== state.loadGeneration || state.record !== record) return;
    focusMatter();
    $("stage-overlay").hidden = true;
    resizeCanvas();
    $("stage").focus();
    history.replaceState(null, "", `#candidate=${encodeURIComponent(record.candidate_id)}`);
    announce(`Opened candidate ${shortId(record.candidate_id)} with ${discovery.frames.length} frames.`);
  } catch (error) {
    if (loadGeneration !== state.loadGeneration || state.record !== record) return;
    setStatus($("stage-overlay"), `Unable to load discovery.\n${error.message}`, true);
  }
}

function backToArchive() {
  stopPlayback();
  stopTour();
  setChromeHidden(false);
  state.loadGeneration += 1;
  state.record = null;
  state.discovery = null;
  state.frameCache.clear();
  removeNotice(RESOURCE_NOTICE);
  $("microscope-view").hidden = true;
  $("gallery-view").hidden = false;
  window.scrollTo(0, 0);
  $("back-to-archive").hidden = true;
  $("toggle-chrome").hidden = true;
  history.replaceState(null, "", location.pathname + location.search);
  announce("Returned to discovery archive.");
}

function populateCandidatePanels() {
  const record = state.record;
  const discovery = state.discovery;
  $("candidate-id").textContent = record.candidate_id;
  $("candidate-id").title = record.candidate_id;
  updateBookmarkButton();
  setDefinitionList($("candidate-facts"), [
    ["cluster", record.cluster], ["behavior bin", record.bin_label], ["seed", record.seed],
    ["generation", record.generation], ["retained", record.retained], ["run", shortId(discovery.run.run_id)],
  ]);
  const scores = $("candidate-scores");
  scores.replaceChildren();
  for (const [name, value] of Object.entries(record.scores || {})) scores.append(scoreBar(name, value));
  $("candidate-parameters").textContent = JSON.stringify(record.parameters, null, 2);
  const provenance = discovery.run.provenance || {};
  setDefinitionList($("candidate-provenance"), [
    ["source revision", provenance.source_revision], ["source dirty", provenance.source_dirty],
    ["engine", provenance.engine], ["backend", provenance.backend], ["Alien Garden", provenance.alien_garden_version],
    ["NumPy", provenance.numpy_version], ["Python", provenance.python_version], ["artifact SHA-256", record.run_sha256],
  ]);
  $("rule-metadata").textContent = JSON.stringify({
    rule: discovery.case.rule,
    kernels: discovery.case.kernels,
    ecology: discovery.case.ecology,
    generated: discovery.case.generated,
  }, null, 2);
  $("palette-select").value = state.palette;
  $("render-mode").value = state.renderMode;
  $("exposure").value = String(state.exposure);
  $("exposure-value").textContent = `${state.exposure.toFixed(2)}×`;
  $("record-note").textContent = globalThis.MediaRecorder && HTMLCanvasElement.prototype.captureStream
    ? "Real-time WebM recording is available. For deterministic PNG sequences, export the tour and use the capture-tour CLI."
    : "Real-time recording is unavailable. Export the tour JSON and use the capture-tour CLI for deterministic PNG sequences.";
}

function updateBookmarkButton() {
  if (!state.record) return;
  const active = state.bookmarks.has(state.record.candidate_id);
  $("candidate-bookmark").setAttribute("aria-pressed", String(active));
  $("candidate-bookmark").textContent = active ? "★" : "☆";
}

function populateChannelControls() {
  const controls = $("channel-controls");
  controls.replaceChildren();
  state.channels.forEach((channel, index) => {
    const row = document.createElement("label");
    row.className = "channel-control";
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = true;
    toggle.setAttribute("aria-label", `Show channel ${index}`);
    toggle.addEventListener("change", () => { channel.enabled = toggle.checked; draw(); });
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = paletteCss(PALETTES[state.palette][index % PALETTES[state.palette].length]);
    const name = document.createElement("span");
    name.className = "ch-name";
    name.textContent = `channel ${index}`;
    const ramp = document.createElement("input");
    ramp.type = "range";
    ramp.min = "0";
    ramp.max = "3";
    ramp.step = "0.05";
    ramp.value = "1";
    ramp.setAttribute("aria-label", `Channel ${index} display gain`);
    ramp.addEventListener("input", () => { channel.ramp = Number(ramp.value); draw(); });
    row.append(toggle, swatch, name, ramp);
    controls.append(row);
  });
}

function paletteCss(color) {
  return `rgb(${color.map((value) => Math.round(value * 255)).join(" ")})`;
}

function populateBranchControls() {
  const select = $("remix-parent");
  select.replaceChildren();
  for (const record of state.records.filter((item) => item.candidate_id !== state.record.candidate_id)) {
    const option = document.createElement("option");
    option.value = record.candidate_id;
    option.textContent = `${shortId(record.candidate_id)} · ${record.cluster}`;
    select.append(option);
  }
  const parameters = $("branch-parameters");
  parameters.replaceChildren();
  const ranges = state.archive.expedition.parameter_ranges || {};
  for (const [name, value] of Object.entries(state.record.parameters || {})) {
    const label = document.createElement("label");
    label.className = "field-row";
    label.textContent = name.replaceAll("_", " ");
    const input = document.createElement("input");
    input.type = "number";
    input.step = "any";
    input.value = String(value);
    input.dataset.parameter = name;
    if (ranges[name]) { input.min = String(ranges[name].minimum); input.max = String(ranges[name].maximum); }
    label.append(input);
    parameters.append(label);
  }
  $("remix-parent-row").hidden = true;
}

function branchRequest() {
  const mode = document.querySelector('input[name="branch-mode"]:checked').value;
  const seedText = $("branch-seed").value.trim();
  const seed = seedText === "" ? null : Number(seedText);
  if (seed !== null && (!Number.isSafeInteger(seed) || seed < 0)) throw new Error("seed must be a non-negative integer");
  if (mode === "remix") {
    if (!$("remix-parent").value) throw new Error("a second retained parent is required");
    return { schema_version: SCHEMAS.remix, candidate_ids: [state.record.candidate_id, $("remix-parent").value], seed };
  }
  const parameterOverrides = {};
  for (const input of $("branch-parameters").querySelectorAll("input")) {
    const original = Number(state.record.parameters[input.dataset.parameter]);
    const value = Number(input.value);
    if (!Number.isFinite(value)) throw new Error(`${input.dataset.parameter} must be finite`);
    if (value !== original) parameterOverrides[input.dataset.parameter] = value;
  }
  return { schema_version: SCHEMAS.branch, candidate_id: state.record.candidate_id, parameter_overrides: parameterOverrides, seed };
}

async function frameData(index) {
  const discovery = state.discovery;
  const loadGeneration = state.loadGeneration;
  if (!discovery) return null;
  if (state.frameCache.has(index)) {
    const cached = state.frameCache.get(index);
    state.frameCache.delete(index);
    state.frameCache.set(index, cached);
    return cached;
  }
  const world = discovery.world;
  const frame = discovery.frames[index];
  const matter = await fetchFloat32(frame.matter_url, frame.matter_sha256, world.channels * world.height * world.width);
  if (loadGeneration !== state.loadGeneration || state.discovery !== discovery) return null;
  let resource = null;
  if (world.resource_available && frame.resource_url) {
    resource = await fetchFloat32(frame.resource_url, frame.resource_sha256, world.height * world.width);
    if (loadGeneration !== state.loadGeneration || state.discovery !== discovery) return null;
  }
  const value = { matter, resource };
  state.frameCache.set(index, value);
  while (state.frameCache.size > 8) state.frameCache.delete(state.frameCache.keys().next().value);
  return value;
}

async function setFrame(index) {
  const discovery = state.discovery;
  const loadGeneration = state.loadGeneration;
  if (!discovery) return;
  const bounded = Math.max(0, Math.min(discovery.frames.length - 1, Number(index)));
  state.frameIndex = bounded;
  $("scrub").value = String(bounded);
  const frame = discovery.frames[bounded];
  $("step-number").textContent = String(frame.step);
  $("frame-count").textContent = `· frame ${bounded + 1} of ${discovery.frames.length}`;
  setStatus($("stage-overlay"), "Verifying frame…");
  $("stage-overlay").hidden = false;
  try {
    const data = await frameData(bounded);
    if (bounded > 0) await frameData(bounded - 1);
    if (!data || loadGeneration !== state.loadGeneration || state.discovery !== discovery) return;
    updateDiagnostics();
    draw();
    $("stage-overlay").hidden = true;
  } catch (error) {
    if (loadGeneration !== state.loadGeneration || state.discovery !== discovery) return;
    stopPlayback();
    setStatus($("stage-overlay"), `Frame rejected.\n${error.message}`, true);
    $("stage-overlay").hidden = false;
  }
}

function updateDiagnostics() {
  const frame = state.discovery.frames[state.frameIndex];
  const metrics = state.discovery.run.metrics?.results || state.discovery.run.metrics || {};
  const entries = [
    ["step", frame.step], ["state SHA-256", frame.state_sha256],
    ["scientific SHA-256", frame.scientific_state_sha256], ["resource total", formatNumber(frame.resource_total, 5)],
  ];
  (frame.channel_mass || []).forEach((value, index) => entries.push([`channel ${index} mass`, formatNumber(value, 5)]));
  for (const [name, value] of Object.entries(metrics)) {
    const score = typeof value === "object" && value !== null ? value.value ?? value.score ?? JSON.stringify(value) : value;
    entries.push([name, typeof score === "number" ? formatNumber(score, 5) : score]);
  }
  setDefinitionList($("diagnostics-list"), entries);
  updateCameraReadout();
}

function updateCameraReadout() {
  $("camera-center").textContent = `${state.camera.centerX.toFixed(4)}, ${state.camera.centerY.toFixed(4)}`;
  $("camera-zoom").textContent = `${state.camera.zoom.toFixed(2)}×`;
}

function worldImage(data) {
  const { width, height, channels } = state.discovery.world;
  const image = new ImageData(width, height);
  const colors = PALETTES[state.palette];
  const plane = width * height;
  for (let pixel = 0; pixel < plane; pixel += 1) {
    let red = 0, green = 0, blue = 0;
    for (let channel = 0; channel < channels; channel += 1) {
      const settings = state.channels[channel];
      if (!settings?.enabled) continue;
      const density = Math.max(0, data.matter[channel * plane + pixel]) * state.exposure * settings.ramp;
      const color = colors[channel % colors.length];
      red += density * color[0]; green += density * color[1]; blue += density * color[2];
    }
    red = 1 - Math.exp(-red); green = 1 - Math.exp(-green); blue = 1 - Math.exp(-blue);
    if (state.showResources && data.resource) {
      const resource = Math.max(0, data.resource[pixel]) / Math.max(state.discovery.world.maximum_resource, 1e-12);
      const alpha = Math.min(1, resource) * state.resourceOpacity;
      red = red * (1 - alpha) + 0.08 * alpha;
      green = green * (1 - alpha) + 0.34 * alpha;
      blue = blue * (1 - alpha) + 0.42 * alpha;
    }
    const offset = pixel * 4;
    image.data[offset] = Math.round(Math.min(1, red) * 255);
    image.data[offset + 1] = Math.round(Math.min(1, green) * 255);
    image.data[offset + 2] = Math.round(Math.min(1, blue) * 255);
    image.data[offset + 3] = 255;
  }
  return image;
}

function drawFieldCanvas(data, smoothing) {
  const canvas = $("stage");
  const context = canvas.getContext("2d", { alpha: false });
  const { width, height } = state.discovery.world;
  const source = document.createElement("canvas");
  source.width = width; source.height = height;
  source.getContext("2d", { alpha: false }).putImageData(worldImage(data), 0, 0);
  context.fillStyle = "#0b1015";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.imageSmoothingEnabled = smoothing;
  if (smoothing) context.imageSmoothingQuality = "high";
  const scale = Math.min(canvas.width / width, canvas.height / height) * state.camera.zoom;
  const centerX = state.camera.centerX * width;
  const centerY = state.camera.centerY * height;
  for (let tileY = -2; tileY <= 2; tileY += 1) {
    for (let tileX = -2; tileX <= 2; tileX += 1) {
      const x = canvas.width / 2 + (tileX * width - centerX) * scale;
      const y = canvas.height / 2 + (tileY * height - centerY) * scale;
      context.drawImage(source, x, y, width * scale, height * scale);
    }
  }
  if (state.showGrid && scale >= 6) drawGrid(context, scale, centerX, centerY, width, height);
}

function ensureLivingRenderer() {
  if (state.livingRenderer) return state.livingRenderer;
  if (state.livingRendererUnavailable || !globalThis.AlienGardenLivingRenderer) return null;
  try {
    state.livingRenderer = new globalThis.AlienGardenLivingRenderer($("living-stage"));
    removeNotice(LIVING_RENDERER_NOTICE);
  } catch (error) {
    console.warn("Living renderer initialization failed.", error);
    state.livingRendererUnavailable = true;
    addNotice(LIVING_RENDERER_NOTICE);
  }
  return state.livingRenderer;
}

function drawLiving(data) {
  const renderer = ensureLivingRenderer();
  if (!renderer) return false;
  if (!renderer.supportsWorld(state.discovery.world)) {
    addNotice(LIVING_CHANNEL_NOTICE);
    return false;
  }
  removeNotice(LIVING_CHANNEL_NOTICE);
  try {
    const previousData = state.showMotion && state.frameIndex > 0
      ? state.frameCache.get(state.frameIndex - 1) || null
      : null;
    renderer.render({
      world: state.discovery.world,
      data,
      previousData,
      palette: PALETTES[state.palette],
      channels: state.channels,
      exposure: state.exposure,
      camera: state.camera,
      showResources: state.showResources,
      resourceOpacity: state.resourceOpacity,
      showGrid: state.showGrid,
      motionStrength: state.motionStrength,
    });
    return true;
  } catch (error) {
    console.warn("Living renderer draw failed.", error);
    state.livingRendererUnavailable = true;
    state.livingRenderer = null;
    addNotice(LIVING_RENDERER_NOTICE);
    return false;
  }
}

function draw() {
  if (!state.discovery || !state.frameCache.has(state.frameIndex)) return;
  const data = state.frameCache.get(state.frameIndex);
  drawFieldCanvas(data, state.renderMode !== "raw");
  const livingCanvas = $("living-stage");
  const livingActive = state.renderMode === "living" && drawLiving(data);
  livingCanvas.hidden = !livingActive;
  $("stage-wrap").classList.toggle("living-active", livingActive);
  if (state.renderMode === "living" && !livingActive) {
    state.renderMode = "scientific";
    $("render-mode").value = state.renderMode;
  }
  const frame = state.discovery.frames[state.frameIndex];
  const modeLabel = livingActive ? "living" : state.renderMode;
  $("stage-mode-badge").textContent = livingActive
    ? `presentation · ${globalThis.ALIEN_GARDEN_LIVING_RENDERER_VERSION}`
    : `${modeLabel} field`;
  $("stage-hud").textContent = `${shortId(state.record.candidate_id)} · step ${frame.step} · ${state.palette} · ${modeLabel} · ${state.camera.zoom.toFixed(2)}×`;
  updateCameraReadout();
}

function drawGrid(context, scale, centerX, centerY) {
  context.strokeStyle = "rgba(159,182,190,0.18)";
  context.lineWidth = 1;
  context.beginPath();
  const startX = ((context.canvas.width / 2 - centerX * scale) % scale + scale) % scale;
  const startY = ((context.canvas.height / 2 - centerY * scale) % scale + scale) % scale;
  for (let x = startX; x < context.canvas.width; x += scale) { context.moveTo(x, 0); context.lineTo(x, context.canvas.height); }
  for (let y = startY; y < context.canvas.height; y += scale) { context.moveTo(0, y); context.lineTo(context.canvas.width, y); }
  context.stroke();
}

function resizeCanvas() {
  const canvas = $("stage");
  const livingCanvas = $("living-stage");
  const rect = canvas.getBoundingClientRect();
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  const width = Math.max(1, Math.round(rect.width * ratio));
  const height = Math.max(1, Math.round(rect.height * ratio));
  if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
  if (livingCanvas.width !== width || livingCanvas.height !== height) { livingCanvas.width = width; livingCanvas.height = height; }
  draw();
}

function stepFrame(delta) {
  setFrame(state.frameIndex + delta);
}

function startPlayback() {
  if (!state.discovery || state.playing) return;
  state.playing = true;
  $("play").classList.add("is-playing");
  $("play").textContent = "Ⅱ";
  const tick = async () => {
    if (!state.playing) return;
    const next = (state.frameIndex + 1) % state.discovery.frames.length;
    await setFrame(next);
    if (state.playing) state.timer = setTimeout(tick, 1000 / (6 * Number($("speed").value)));
  };
  tick();
}

function stopPlayback() {
  state.playing = false;
  clearTimeout(state.timer);
  state.timer = null;
  $("play").classList.remove("is-playing");
  $("play").textContent = "▶";
}

function togglePlayback() {
  if (state.playing) stopPlayback(); else startPlayback();
}

function setCamera(centerX, centerY, zoom) {
  state.camera.centerX = ((centerX % 1) + 1) % 1;
  state.camera.centerY = ((centerY % 1) + 1) % 1;
  state.camera.zoom = Math.max(1, Math.min(64, zoom));
  draw();
}

function zoom(factor) {
  setCamera(state.camera.centerX, state.camera.centerY, state.camera.zoom * factor);
}

function pan(dx, dy) {
  setCamera(state.camera.centerX + dx / state.camera.zoom, state.camera.centerY + dy / state.camera.zoom, state.camera.zoom);
}

function focusMatter() {
  if (!state.discovery || !state.frameCache.has(state.frameIndex)) return;
  const { width, height, channels } = state.discovery.world;
  const matter = state.frameCache.get(state.frameIndex).matter;
  const plane = width * height;
  let total = 0, xTotal = 0, yTotal = 0;
  for (let pixel = 0; pixel < plane; pixel += 1) {
    let density = 0;
    for (let channel = 0; channel < channels; channel += 1) density += Math.max(0, matter[channel * plane + pixel]);
    total += density; xTotal += (pixel % width + 0.5) * density; yTotal += (Math.floor(pixel / width) + 0.5) * density;
  }
  if (total > 0) setCamera(xTotal / total / width, yTotal / total / height, Math.max(2, state.camera.zoom));
}

function probeAt(clientX, clientY) {
  if (!state.showProbe || !state.discovery || !state.frameCache.has(state.frameIndex)) { $("probe-readout").hidden = true; return; }
  const canvas = $("stage");
  const rect = canvas.getBoundingClientRect();
  const { width, height, channels } = state.discovery.world;
  const scale = Math.min(rect.width / width, rect.height / height) * state.camera.zoom;
  const worldX = ((state.camera.centerX * width + (clientX - rect.left - rect.width / 2) / scale) % width + width) % width;
  const worldY = ((state.camera.centerY * height + (clientY - rect.top - rect.height / 2) / scale) % height + height) % height;
  const x = Math.floor(worldX), y = Math.floor(worldY), pixel = y * width + x;
  const data = state.frameCache.get(state.frameIndex);
  const lines = [`x ${x}  y ${y}`];
  for (let channel = 0; channel < channels; channel += 1) lines.push(`ch${channel} ${formatNumber(data.matter[channel * width * height + pixel], 5)}`);
  if (data.resource) lines.push(`resource ${formatNumber(data.resource[pixel], 5)}`);
  $("probe-readout").textContent = lines.join("\n");
  $("probe-readout").hidden = false;
}

function currentShot() {
  return {
    step: Number(state.discovery.frames[state.frameIndex].step),
    hold_frames: 30,
    center_x: state.camera.centerX,
    center_y: state.camera.centerY,
    zoom: state.camera.zoom,
    exposure: state.exposure,
    palette: state.palette,
  };
}

function tourDocument() {
  return {
    schema_version: SCHEMAS.tour,
    title: $("tour-title").value.trim() || "Untitled tour",
    fps: Number($("tour-fps").value),
    width: Number($("tour-width").value),
    height: Number($("tour-height").value),
    transition_frames: Number($("tour-transition").value),
    shots: state.shots,
  };
}

function validateTour(value) {
  if (!value || value.schema_version !== SCHEMAS.tour || !Array.isArray(value.shots) || value.shots.length === 0) throw new Error("unsupported or empty cinematic tour");
  const tourKeys = ["fps", "height", "schema_version", "shots", "title", "transition_frames", "width"];
  if (JSON.stringify(Object.keys(value).sort()) !== JSON.stringify(tourKeys)) throw new Error("tour keys do not match the offline capture contract");
  if (typeof value.title !== "string" || !value.title) throw new Error("tour title must be non-empty");
  if (!Number.isInteger(value.fps) || value.fps < 1 || value.fps > 120) throw new Error("tour fps must be in [1, 120]");
  if (!Number.isInteger(value.width) || value.width < 64 || value.width > 3840 || !Number.isInteger(value.height) || value.height < 64 || value.height > 2160) throw new Error("tour dimensions exceed browser capture bounds");
  if (!Number.isInteger(value.transition_frames) || value.transition_frames < 0 || value.transition_frames > 600) throw new Error("invalid transition frame count");
  const frameCount = value.shots.reduce((total, shot) => total + Number(shot.hold_frames), 0) + value.transition_frames * (value.shots.length - 1);
  const estimatedBytes = value.width * value.height * (5 * state.discovery.world.channels + 12) * 8;
  if (frameCount > 10000 || frameCount * value.width * value.height > MAX_CAPTURE_PIXELS || estimatedBytes > MAX_CAPTURE_WORKING_BYTES) throw new Error("tour exceeds offline capture resource bounds");
  for (const shot of value.shots) {
    const keys = ["center_x", "center_y", "exposure", "hold_frames", "palette", "step", "zoom"];
    if (JSON.stringify(Object.keys(shot).sort()) !== JSON.stringify(keys)) throw new Error("shot keys do not match the offline capture contract");
    if (!Number.isInteger(shot.step) || !state.discovery.frames.some((frame) => frame.step === shot.step)) throw new Error(`invalid or unavailable shot step ${shot.step}`);
    if (!Number.isInteger(shot.hold_frames) || shot.hold_frames < 1 || shot.hold_frames > 3600) throw new Error("invalid shot hold frame count");
    if (!PALETTES[shot.palette] || !Number.isFinite(shot.zoom) || shot.zoom < 1 || shot.zoom > 64) throw new Error("invalid shot display settings");
    if (![shot.center_x, shot.center_y].every((value) => Number.isFinite(value) && value >= 0 && value <= 1)) throw new Error("shot centers must be normalized");
    if (!Number.isFinite(shot.exposure) || shot.exposure < 0.05 || shot.exposure > 64) throw new Error("invalid shot exposure");
  }
  return value;
}

function updateTourControls() {
  const enough = state.shots.length >= 2;
  $("tour-play").disabled = !enough;
  $("tour-export").disabled = state.shots.length === 0;
  $("record-tour").disabled = !enough || !(globalThis.MediaRecorder && HTMLCanvasElement.prototype.captureStream);
  $("shot-empty").hidden = state.shots.length !== 0;
  const list = $("shot-list");
  list.replaceChildren();
  state.shots.forEach((shot, index) => {
    const item = document.createElement("li");
    const row = document.createElement("span");
    row.className = "shot-item";
    const description = document.createElement("span");
    description.className = "shot-desc";
    description.textContent = `step ${shot.step} · ${shot.palette} · ${formatNumber(shot.zoom, 2)}× · hold ${shot.hold_frames}`;
    const go = document.createElement("button");
    go.type = "button"; go.textContent = "Go";
    go.addEventListener("click", () => applyShot(shot));
    const remove = document.createElement("button");
    remove.type = "button"; remove.textContent = "Remove";
    remove.addEventListener("click", () => { state.shots.splice(index, 1); updateTourControls(); });
    row.append(description, go, remove); item.append(row); list.append(item);
  });
}

async function applyShot(shot) {
  const index = state.discovery.frames.findIndex((frame) => frame.step === shot.step);
  state.palette = shot.palette;
  state.exposure = shot.exposure;
  $("palette-select").value = shot.palette;
  $("exposure").value = String(shot.exposure);
  $("exposure-value").textContent = `${shot.exposure.toFixed(2)}×`;
  setCamera(shot.center_x, shot.center_y, shot.zoom);
  await setFrame(index);
  populateChannelControls();
}

function addShot() {
  state.shots.push(currentShot());
  updateTourControls();
  setStatus($("tour-status"), `Added shot ${state.shots.length}.`);
}

function stopTour() {
  state.tourPlaying = false;
  $("tour-play").textContent = "Play tour";
  if (state.recorder?.state === "recording") state.recorder.stop();
  else setChromeHidden(false);
}

function nearestFrameIndex(step) {
  let best = 0;
  state.discovery.frames.forEach((frame, index) => {
    if (Math.abs(frame.step - step) < Math.abs(state.discovery.frames[best].step - step)) best = index;
  });
  return best;
}

async function playTour() {
  if (state.tourPlaying || state.shots.length < 2) return;
  state.tourPlaying = true;
  $("tour-play").textContent = "Stop tour";
  if ($("tour-hide-chrome").checked) setChromeHidden(true);
  try {
    const transitionFrames = Math.max(0, Number($("tour-transition").value));
    const poses = [];
    state.shots.forEach((shot, index) => {
      if (index > 0) {
        const previous = state.shots[index - 1];
        for (let frame = 1; frame <= transitionFrames; frame += 1) {
          const fraction = frame / (transitionFrames + 1);
          const eased = fraction * fraction * (3 - 2 * fraction);
          poses.push({
            ...shot,
            step: fraction < 0.5 ? previous.step : shot.step,
            center_x: previous.center_x * (1 - eased) + shot.center_x * eased,
            center_y: previous.center_y * (1 - eased) + shot.center_y * eased,
            zoom: previous.zoom * (1 - eased) + shot.zoom * eased,
            exposure: previous.exposure * (1 - eased) + shot.exposure * eased,
            palette: fraction < 0.5 ? previous.palette : shot.palette,
            hold_frames: 1,
          });
        }
      }
      for (let hold = 0; hold < shot.hold_frames; hold += 1) poses.push(shot);
    });
    const frameDuration = 1000 / Math.max(1, Number($("tour-fps").value));
    for (const pose of poses) {
      if (!state.tourPlaying) break;
      state.palette = pose.palette;
      state.exposure = pose.exposure;
      state.camera = { centerX: pose.center_x, centerY: pose.center_y, zoom: pose.zoom };
      const index = nearestFrameIndex(pose.step);
      if (!state.frameCache.has(index)) await frameData(index);
      state.frameIndex = index;
      draw();
      await new Promise((resolve) => setTimeout(resolve, frameDuration));
    }
  } catch (error) {
    setStatus($("tour-status"), `Tour stopped: ${error.message}`, true);
  } finally {
    stopTour();
  }
}

function setChromeHidden(hidden) {
  $("app").classList.toggle("chrome-hidden", hidden);
  $("toggle-chrome").setAttribute("aria-pressed", String(hidden));
  $("toggle-chrome").textContent = hidden ? "Show interface" : "Hide interface";
  $("chrome-restore").hidden = !hidden;
  requestAnimationFrame(resizeCanvas);
}

function activeRenderCanvas() {
  return state.renderMode === "living" && !$("living-stage").hidden
    ? $("living-stage")
    : $("stage");
}

function renderReceiptDocument() {
  const frame = state.discovery.frames[state.frameIndex];
  const previousFrame = state.showMotion && state.frameIndex > 0
    ? state.discovery.frames[state.frameIndex - 1]
    : null;
  const livingActive = activeRenderCanvas() === $("living-stage");
  return {
    schema_version: SCHEMAS.renderReceipt,
    source: {
      candidate_id: state.record.candidate_id,
      run_artifact_sha256: state.record.run_sha256,
      frame_index: state.frameIndex,
      step: frame.step,
      state_sha256: frame.state_sha256,
      scientific_state_sha256: frame.scientific_state_sha256,
      matter_sha256: frame.matter_sha256,
      resource_sha256: frame.resource_sha256 || null,
      temporal_reference: previousFrame ? {
        frame_index: state.frameIndex - 1,
        step: previousFrame.step,
        state_sha256: previousFrame.state_sha256,
        scientific_state_sha256: previousFrame.scientific_state_sha256,
        matter_sha256: previousFrame.matter_sha256,
      } : null,
    },
    presentation: {
      mode: livingActive ? "living" : state.renderMode,
      renderer_version: livingActive
        ? globalThis.ALIEN_GARDEN_LIVING_RENDERER_VERSION
        : "canvas2d-field-v0.1",
      palette: state.palette,
      exposure: state.exposure,
      channels: state.channels.map((channel) => ({ enabled: channel.enabled, gain: channel.ramp })),
      resources: { visible: state.showResources, opacity: state.resourceOpacity },
      grid_visible: state.showGrid,
      motion_traces: {
        visible: livingActive && state.showMotion && Boolean(previousFrame),
        strength: state.motionStrength,
        derivation: "adjacent saved checkpoint difference",
      },
      camera: {
        center_x: state.camera.centerX,
        center_y: state.camera.centerY,
        zoom: state.camera.zoom,
      },
      canvas: { width: activeRenderCanvas().width, height: activeRenderCanvas().height },
    },
    proof_boundary: "Presentation settings do not alter or qualify the saved scientific state.",
  };
}

function exportRenderReceipt() {
  const frame = state.discovery.frames[state.frameIndex];
  downloadJson(
    `${shortId(state.record.candidate_id)}-step-${frame.step}-render-receipt.json`,
    renderReceiptDocument(),
    true,
  );
}

function canvasToBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("The browser could not encode the presentation canvas."));
    }, "image/png");
  });
}

function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit += 1) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function zipHeader(size) {
  return new Uint8Array(size);
}

function setZip16(bytes, offset, value) {
  new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).setUint16(offset, value, true);
}

function setZip32(bytes, offset, value) {
  new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).setUint32(offset, value >>> 0, true);
}

function joinBytes(parts) {
  const total = parts.reduce((sum, part) => sum + part.byteLength, 0);
  const result = new Uint8Array(total);
  let offset = 0;
  for (const part of parts) {
    result.set(part, offset);
    offset += part.byteLength;
  }
  return result;
}

function buildStoredZip(files) {
  const encoder = new TextEncoder();
  const localParts = [];
  const centralParts = [];
  let localOffset = 0;
  for (const file of files) {
    const name = encoder.encode(file.name);
    const data = file.data instanceof Uint8Array ? file.data : new Uint8Array(file.data);
    const checksum = crc32(data);
    const local = zipHeader(30);
    setZip32(local, 0, 0x04034b50);
    setZip16(local, 4, 20);
    setZip16(local, 12, 0x0021);
    setZip32(local, 14, checksum);
    setZip32(local, 18, data.byteLength);
    setZip32(local, 22, data.byteLength);
    setZip16(local, 26, name.byteLength);
    localParts.push(local, name, data);

    const central = zipHeader(46);
    setZip32(central, 0, 0x02014b50);
    setZip16(central, 4, 20);
    setZip16(central, 6, 20);
    setZip16(central, 14, 0x0021);
    setZip32(central, 16, checksum);
    setZip32(central, 20, data.byteLength);
    setZip32(central, 24, data.byteLength);
    setZip16(central, 28, name.byteLength);
    setZip32(central, 42, localOffset);
    centralParts.push(central, name);
    localOffset += local.byteLength + name.byteLength + data.byteLength;
  }
  const centralDirectory = joinBytes(centralParts);
  const end = zipHeader(22);
  setZip32(end, 0, 0x06054b50);
  setZip16(end, 8, files.length);
  setZip16(end, 10, files.length);
  setZip32(end, 12, centralDirectory.byteLength);
  setZip32(end, 16, localOffset);
  return joinBytes([...localParts, centralDirectory, end]);
}

async function exportPresentationBundle() {
  const button = $("presentation-bundle");
  const frame = state.discovery.frames[state.frameIndex];
  const stem = String(state.record.candidate_id).slice(0, 12);
  const mode = activeRenderCanvas() === $("living-stage") ? "living" : state.renderMode;
  const pngName = `${stem}-step-${frame.step}-${mode}.png`;
  const receiptName = `${stem}-step-${frame.step}-render-receipt.json`;
  button.disabled = true;
  setStatus($("bundle-status"), "Encoding presentation bundle…");
  try {
    const pngBlob = await canvasToBlob(activeRenderCanvas());
    const pngBytes = new Uint8Array(await pngBlob.arrayBuffer());
    const receiptBytes = new TextEncoder().encode(`${JSON.stringify(canonicalize(renderReceiptDocument()))}\n`);
    const bundle = {
      schema_version: SCHEMAS.presentationBundle,
      candidate_id: state.record.candidate_id,
      step: frame.step,
      files: {
        png: { name: pngName, sha256: await sha256(pngBytes) },
        receipt: { name: receiptName, sha256: await sha256(receiptBytes) },
      },
      proof_boundary: "The PNG is a presentation rendering. The receipt binds its settings to saved simulation hashes.",
    };
    const bundleBytes = new TextEncoder().encode(`${JSON.stringify(canonicalize(bundle))}\n`);
    const archive = buildStoredZip([
      { name: pngName, data: pngBytes },
      { name: receiptName, data: receiptBytes },
      { name: "bundle.json", data: bundleBytes },
    ]);
    downloadBlob(`${stem}-step-${frame.step}-presentation.zip`, new Blob([archive], { type: "application/zip" }));
    setStatus($("bundle-status"), "PNG, render receipt, and hash manifest exported together.");
    announce("Presentation bundle exported.");
  } catch (error) {
    setStatus($("bundle-status"), `Bundle export failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
  }
}

function exportStill() {
  const mode = activeRenderCanvas() === $("living-stage") ? "living" : state.renderMode;
  activeRenderCanvas().toBlob((blob) => {
    if (blob) downloadBlob(`${shortId(state.record.candidate_id)}-step-${state.discovery.frames[state.frameIndex].step}-${mode}.png`, blob);
  }, "image/png");
}

function recordTour() {
  if (state.recorder || state.shots.length < 2) return;
  try {
    validateTour(tourDocument());
    const fps = Math.max(1, Number($("tour-fps").value));
    const stream = activeRenderCanvas().captureStream(fps);
    const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9") ? "video/webm;codecs=vp9" : "video/webm";
    state.recordingChunks = [];
    state.recorder = new MediaRecorder(stream, { mimeType });
    state.recorder.ondataavailable = (event) => { if (event.data.size) state.recordingChunks.push(event.data); };
    state.recorder.onstop = () => {
      downloadBlob("alien-garden-tour.webm", new Blob(state.recordingChunks, { type: mimeType }));
      state.recorder = null;
      setChromeHidden(false);
      setStatus($("tour-status"), "Real-time WebM recording complete. Use capture-tour for deterministic offline frames.");
    };
    state.recorder.start();
    playTour();
  } catch (error) {
    state.recorder = null;
    setStatus($("tour-status"), `Recording unavailable: ${error.message}`, true);
  }
}

function bindEvents() {
  $("search").addEventListener("input", applyFilters);
  $("sort").addEventListener("change", applyFilters);
  $("bookmarked-only").addEventListener("change", applyFilters);
  $("reset-filters").addEventListener("click", resetFilters);
  $("empty-reset").addEventListener("click", resetFilters);
  $("steering-export").addEventListener("click", exportSteering);
  $("back-to-archive").addEventListener("click", backToArchive);
  $("toggle-chrome").addEventListener("click", () => setChromeHidden(!$("app").classList.contains("chrome-hidden")));
  $("chrome-restore").addEventListener("click", () => setChromeHidden(false));
  $("candidate-bookmark").addEventListener("click", () => toggleBookmark(state.record.candidate_id));
  $("previous").addEventListener("click", () => stepFrame(-1));
  $("next").addEventListener("click", () => stepFrame(1));
  $("play").addEventListener("click", togglePlayback);
  $("scrub").addEventListener("input", () => setFrame(Number($("scrub").value)));
  $("render-mode").addEventListener("change", () => { state.renderMode = $("render-mode").value; draw(); });
  $("palette-select").addEventListener("change", () => { state.palette = $("palette-select").value; populateChannelControls(); draw(); });
  $("exposure").addEventListener("input", () => { state.exposure = Number($("exposure").value); $("exposure-value").textContent = `${state.exposure.toFixed(2)}×`; draw(); });
  $("resources-toggle").addEventListener("change", () => { state.showResources = $("resources-toggle").checked; draw(); });
  $("resources-opacity").addEventListener("input", () => { state.resourceOpacity = Number($("resources-opacity").value); draw(); });
  $("grid-toggle").addEventListener("change", () => { state.showGrid = $("grid-toggle").checked; draw(); });
  $("motion-toggle").addEventListener("change", () => { state.showMotion = $("motion-toggle").checked; draw(); });
  $("motion-strength").addEventListener("input", () => {
    state.motionStrength = Number($("motion-strength").value);
    $("motion-strength-value").textContent = `${Math.round(state.motionStrength * 100)}%`;
    draw();
  });
  $("probe-toggle").addEventListener("change", () => { state.showProbe = $("probe-toggle").checked; if (!state.showProbe) $("probe-readout").hidden = true; });
  $("render-receipt").addEventListener("click", exportRenderReceipt);
  $("presentation-bundle").addEventListener("click", exportPresentationBundle);
  $("zoom-in").addEventListener("click", () => zoom(1.35));
  $("zoom-out").addEventListener("click", () => zoom(1 / 1.35));
  $("camera-focus").addEventListener("click", focusMatter);
  $("camera-reset").addEventListener("click", () => setCamera(0.5, 0.5, 1));
  $("shot-add").addEventListener("click", addShot);
  $("tour-play").addEventListener("click", () => { if (state.tourPlaying) stopTour(); else playTour(); });
  $("tour-export").addEventListener("click", () => {
    try { downloadJson("alien-garden-tour.json", validateTour(tourDocument()), true); }
    catch (error) { setStatus($("tour-status"), `Export rejected: ${error.message}`, true); }
  });
  $("tour-import").addEventListener("change", async () => {
    try {
      const tour = validateTour(JSON.parse(await $("tour-import").files[0].text()));
      state.shots = tour.shots;
      $("tour-title").value = tour.title; $("tour-fps").value = tour.fps; $("tour-width").value = tour.width;
      $("tour-height").value = tour.height; $("tour-transition").value = tour.transition_frames;
      updateTourControls(); setStatus($("tour-status"), `Imported ${tour.shots.length} shots.`);
    } catch (error) { setStatus($("tour-status"), `Import rejected: ${error.message}`, true); }
    $("tour-import").value = "";
  });
  $("export-png").addEventListener("click", exportStill);
  $("record-tour").addEventListener("click", recordTour);
  for (const radio of document.querySelectorAll('input[name="branch-mode"]')) radio.addEventListener("change", () => { $("remix-parent-row").hidden = radio.value !== "remix" || !radio.checked; });
  $("branch-download").addEventListener("click", () => {
    try {
      const request = branchRequest();
      downloadJson(request.schema_version === SCHEMAS.branch ? "branch-request.json" : "remix-request.json", request);
      setStatus($("branch-status"), "Request JSON exported. Run it with the matching expedition and source archive.");
    } catch (error) { setStatus($("branch-status"), error.message, true); }
  });
  bindCanvasEvents();
  $("living-stage").addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    state.livingRenderer = null;
    state.livingRendererUnavailable = true;
    $("living-stage").hidden = true;
    $("stage-wrap").classList.remove("living-active");
    $("stage-mode-badge").textContent = "scientific field · restoring presentation renderer";
    addNotice(LIVING_RENDERER_NOTICE);
  });
  $("living-stage").addEventListener("webglcontextrestored", () => {
    state.livingRendererUnavailable = false;
    removeNotice(LIVING_RENDERER_NOTICE);
    requestAnimationFrame(draw);
  });
  window.addEventListener("resize", resizeCanvas);
  document.addEventListener("keydown", handleKeyboard);
}

function bindCanvasEvents() {
  const canvas = $("stage");
  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    state.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    state.pointer = { x: event.clientX, y: event.clientY };
    canvas.classList.add("panning");
  });
  canvas.addEventListener("pointermove", (event) => {
    probeAt(event.clientX, event.clientY);
    if (!state.pointers.has(event.pointerId)) return;
    const previous = state.pointers.get(event.pointerId);
    state.pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (state.pointers.size === 2) {
      const points = [...state.pointers.values()];
      const distance = Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
      if (state.pinchDistance) zoom(distance / state.pinchDistance);
      state.pinchDistance = distance;
    } else {
      const rect = canvas.getBoundingClientRect();
      const { width, height } = state.discovery.world;
      const scale = Math.min(rect.width / width, rect.height / height) * state.camera.zoom;
      setCamera(state.camera.centerX - (event.clientX - previous.x) / scale / width, state.camera.centerY - (event.clientY - previous.y) / scale / height, state.camera.zoom);
    }
  });
  const release = (event) => {
    state.pointers.delete(event.pointerId);
    state.pinchDistance = null;
    if (!state.pointers.size) canvas.classList.remove("panning");
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", () => { if (!state.pointers.size) $("probe-readout").hidden = true; });
  canvas.addEventListener("wheel", (event) => { event.preventDefault(); zoom(event.deltaY < 0 ? 1.15 : 1 / 1.15); }, { passive: false });
}

function handleKeyboard(event) {
  const target = event.target;
  if (target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement) return;
  if (!state.discovery) return;
  const key = event.key.toLowerCase();
  const actions = {
    " ": togglePlayback, arrowleft: () => stepFrame(event.shiftKey ? -10 : -1), arrowright: () => stepFrame(event.shiftKey ? 10 : 1),
    a: () => pan(-0.08, 0), d: () => pan(0.08, 0), w: () => pan(0, -0.08), s: () => pan(0, 0.08),
    "+": () => zoom(1.35), "=": () => zoom(1.35), "-": () => zoom(1 / 1.35), "0": () => setCamera(0.5, 0.5, 1),
    f: focusMatter, g: () => { $("grid-toggle").click(); }, r: () => { if (!$("resources-toggle").disabled) $("resources-toggle").click(); },
    b: () => toggleBookmark(state.record.candidate_id), h: () => setChromeHidden(!$("app").classList.contains("chrome-hidden")), e: exportStill,
    escape: () => { if ($("app").classList.contains("chrome-hidden")) setChromeHidden(false); else backToArchive(); },
  };
  if (actions[key]) { event.preventDefault(); actions[key](); }
}

async function initialize() {
  bindEvents();
  try {
    const archive = await fetchJson("data/archive.json");
    if (archive.schema_version !== SCHEMAS.archive) throw new Error(`unsupported archive schema ${archive.schema_version}`);
    state.archive = archive;
    state.records = Array.isArray(archive.records) ? archive.records : [];
    loadBookmarks();
    renderExpeditionMetadata();
    buildFilterControls();
    $("archive-status").hidden = true;
    $("filters").hidden = state.records.length === 0;
    if (state.records.length === 0) {
      $("archive-status").hidden = false;
      const message = document.createElement("p");
      message.textContent = "This completed expedition retained no discoveries. Adjust the archive capacity or steering specification and resume in a new workspace.";
      $("archive-status").replaceChildren(message);
      return;
    }
    applyFilters();
    const requested = new URLSearchParams(location.hash.slice(1)).get("candidate");
    const record = state.records.find((item) => item.candidate_id === requested);
    if (record) openCandidate(record);
  } catch (error) {
    $("archive-status").classList.add("error");
    $("archive-status").replaceChildren();
    const title = document.createElement("p");
    title.textContent = "Unable to load expedition archive.";
    const detail = document.createElement("pre");
    detail.textContent = error.message;
    const help = document.createElement("p");
    help.textContent = "Serve this directory over HTTP, for example: python3 -m http.server 8765 --bind 127.0.0.1";
    $("archive-status").append(title, detail, help);
  }
}

initialize();
