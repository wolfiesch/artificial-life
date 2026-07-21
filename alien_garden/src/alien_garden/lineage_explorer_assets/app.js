"use strict";

const state = { data: null, selectedId: null };
const $ = (id) => document.getElementById(id);
const shortHash = (value) => value ? `${value.slice(0, 8)}…${value.slice(-6)}` : "—";
const number = (value, digits = 4) => Number(value).toFixed(digits);
const gateNames = {
  declared_packet_changes_actual_flow_lenia_state: "Behavior changes",
  at_least_one_qualified_split: "Qualified split",
  all_child_packets_copy_parent_before_mutation: "Copy fidelity",
  all_mutation_records_form_complete_hash_chains: "Mutation chain",
  every_split_child_receives_one_bounded_local_mutation: "Every child recorded",
  all_mutations_are_bounded_and_mask_bound: "Bounded local change",
  every_split_child_persists_independently: "Independent persistence",
  identity_graph_has_no_merge_or_complex_edges: "No hidden merge",
  minimum_multigeneration_depth_reached: "Three split levels",
};

async function load() {
  try {
    const response = await fetch("data/lineage.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.data = await response.json();
    state.selectedId = state.data.nodes.at(-1).persistent_id;
    render();
  } catch (error) {
    $("status-pill").textContent = `Evidence unavailable: ${error.message}`;
    $("status-pill").style.color = "var(--signal)";
  }
}

function render() {
  const { data } = state;
  $("evidence-label").textContent = data.presentation_context.evidence_label;
  const depth = data.summary.maximum_generation_depth;
  $("depth").textContent = `${depth} split level${depth === 1 ? "" : "s"}`;
  $("lineage-title").textContent = data.presentation_context.lineage_title;
  $("gate-score").textContent = `${data.summary.passed_gate_count} / ${data.gates.length}`;
  $("status-pill").textContent = data.summary.failed_gate_count === 0 ? "All declared gates pass" : "Failed gates present";
  $("proof-boundary").textContent = `Proof boundary: ${data.proof_boundary}`;
  $("artifact-hash").textContent = `Artifact ${shortHash(data.source_artifact.sha256)}`;
  renderGraph();
  renderInspector();
  renderCheckpoints();
  renderGates();
}

function renderGraph() {
  const svg = $("lineage-graph");
  const nodes = state.data.nodes;
  const generations = [...new Set(nodes.map((node) => node.generation))];
  const width = Math.max(780, svg.clientWidth || 780);
  const height = 530;
  const nodeWidth = 150;
  const nodeHeight = 66;
  const left = 42;
  const usable = width - left * 2 - nodeWidth;
  const positions = new Map();
  generations.forEach((generation) => {
    const group = nodes.filter((node) => node.generation === generation);
    const x = left + generation * (usable / Math.max(generations.length - 1, 1));
    group.forEach((node, index) => {
      const gap = height / (group.length + 1);
      positions.set(node.persistent_id, { x, y: gap * (index + 1) - nodeHeight / 2 });
    });
  });
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.innerHTML = "";
  generations.forEach((generation) => {
    const x = left + generation * (usable / Math.max(generations.length - 1, 1));
    svg.append(svgElement("text", { x, y: 22, class: "generation-label" }, `GEN ${generation}`));
  });
  nodes.filter((node) => node.parent_persistent_id).forEach((node) => {
    const parent = positions.get(node.parent_persistent_id);
    const child = positions.get(node.persistent_id);
    const mid = (parent.x + nodeWidth + child.x) / 2;
    const selected = node.persistent_id === state.selectedId;
    svg.append(svgElement("path", {
      d: `M ${parent.x + nodeWidth} ${parent.y + nodeHeight / 2} H ${mid} V ${child.y + nodeHeight / 2} H ${child.x}`,
      class: `edge${selected ? " selected" : ""}`,
    }));
  });
  nodes.forEach((node) => {
    const position = positions.get(node.persistent_id);
    const group = svgElement("g", {
      class: `node${node.persistent_id === state.selectedId ? " selected" : ""}`,
      transform: `translate(${position.x} ${position.y})`, tabindex: "0", role: "treeitem",
      "aria-label": `${node.label}, generation ${node.generation}, mobility ${number(node.packet_after_mutation[0], 3)}`,
    });
    group.append(svgElement("rect", { width: nodeWidth, height: nodeHeight }));
    group.append(svgElement("text", { x: 12, y: 20, class: "node-title" }, node.label));
    group.append(svgElement("text", { x: 12, y: 37, class: "node-meta" }, `step ${node.step} · ${shortHash(node.persistent_id)}`));
    group.append(svgElement("text", { x: 12, y: 55, class: "packet-value" }, `mob ${number(node.packet_after_mutation[0], 3)}`));
    const delta = node.realized_delta[0];
    group.append(svgElement("text", { x: 100, y: 55, class: "mutation-value" }, `${delta >= 0 ? "+" : ""}${number(delta, 3)}`));
    group.addEventListener("click", () => selectNode(node.persistent_id));
    group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") selectNode(node.persistent_id); });
    svg.append(group);
  });
}

function renderInspector() {
  const node = state.data.nodes.find((item) => item.persistent_id === state.selectedId);
  $("inspector-title").textContent = node.label;
  $("generation-badge").textContent = `GEN ${node.generation}`;
  $("identity-facts").innerHTML = facts([
    ["Identity", shortHash(node.persistent_id)], ["Parent", shortHash(node.parent_persistent_id)],
    ["Birth checkpoint", `step ${node.step}`], ["Relation", node.relation.replaceAll("_", " ")],
    ["Persists", node.persists ? "Yes" : "No"], ["Copy error", Number(node.copy_error).toExponential(2)],
  ]);
  $("packet-before").innerHTML = packetRows(node.packet_before_mutation, node.realized_delta, false);
  $("packet-after").innerHTML = packetRows(node.packet_after_mutation, node.realized_delta, true);
  $("hash-facts").innerHTML = facts([
    ["Component", shortHash(node.component_id)],
    ["Before hash", shortHash(node.mutation_before_sha256)],
    ["After hash", shortHash(node.mutation_after_sha256)],
  ]);
}

function renderCheckpoints() {
  const selected = state.data.nodes.find((item) => item.persistent_id === state.selectedId);
  $("checkpoint-strip").innerHTML = state.data.checkpoints.map((checkpoint) => `
    <button class="checkpoint${checkpoint.step === selected.step ? " active" : ""}" type="button" aria-label="Matter checkpoint step ${checkpoint.step}">
      <img src="${checkpoint.image_url}" alt="Two-channel matter at step ${checkpoint.step}">
      <span>STEP ${checkpoint.step}<small>${shortHash(checkpoint.matter_sha256)}</small></span>
    </button>`).join("");
}

function renderGates() {
  $("gate-grid").innerHTML = state.data.gates.map((gate, index) => `
    <article class="gate${gate.passed ? "" : " failed"}" title="${escapeHtml(gate.detail)}">
      <span class="number">${String(index + 1).padStart(2, "0")}</span>
      <h3>${gateNames[gate.gate_id] || gate.gate_id.replaceAll("_", " ")}</h3>
      <p class="result">${gate.passed ? "Pass" : "Fail"}</p>
    </article>`).join("");
}

function packetRows(values, deltas, showDelta) {
  return state.data.parameter_names.map((name, index) => `<div class="packet-row"><span>${escapeHtml(name.replaceAll("_", " "))}</span><span class="value">${number(values[index])}</span><span class="delta">${showDelta ? `${deltas[index] >= 0 ? "+" : ""}${number(deltas[index])}` : ""}</span></div>`).join("");
}
function facts(rows) { return rows.map(([key, value]) => `<div><dt>${escapeHtml(key)}</dt><dd title="${escapeHtml(String(value))}">${escapeHtml(String(value))}</dd></div>`).join(""); }
function selectNode(id) { state.selectedId = id; renderGraph(); renderInspector(); renderCheckpoints(); }
function escapeHtml(value) { return value.replace(/[&<>'"]/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char])); }
function svgElement(name, attributes, text) { const element = document.createElementNS("http://www.w3.org/2000/svg", name); Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value)); if (text) element.textContent = text; return element; }
window.addEventListener("resize", () => { if (state.data) renderGraph(); });
load();
