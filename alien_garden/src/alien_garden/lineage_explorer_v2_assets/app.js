"use strict";

const state = { data: null, selectedId: null };
const $ = (id) => document.getElementById(id);
const shortHash = (value) => value ? `${value.slice(0, 8)}…${value.slice(-6)}` : "—";
const number = (value, digits = 4) => Number(value).toFixed(digits);
const checkNames = {
  three_split_levels: "Three split levels",
  exact_split_copy: "Exact parent copy",
  one_mutation_per_child: "One mutation each",
  child_persistence: "Child persistence",
  no_accepted_merge_or_complex_edge: "No hidden merge",
  no_ambiguous_parent_decision: "No ambiguity",
  strict_independent_replay: "Strict replay",
  visible_corruption_attacks: "Five attacks",
  unseen_frozen_qualification: "Unseen qualification",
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
  $("evidence-label").textContent = data.evidence_label;
  $("depth").textContent = `${data.summary.maximum_generation_depth} split levels`;
  $("copy-count").textContent = `${data.summary.split_event_count} events / ${data.summary.split_child_count} children`;
  const qualified = Boolean(data.qualification?.repeat_exact);
  $("status-pill").textContent = qualified ? "Unseen qualification passed · exact repeat" : "Development only · unseen test pending";
  $("status-pill").className = `status-pill ${qualified ? "qualified" : "development"}`;
  $("proof-boundary").textContent = `Proof boundary: ${data.proof_boundary}`;
  $("artifact-hash").textContent = `Artifact ${shortHash(data.source_artifact.sha256)}`;
  renderGraph(); renderInspector(); renderDecisions(); renderChecks();
}

function renderGraph() {
  const svg = $("lineage-graph");
  const nodes = state.data.nodes;
  const generations = [...new Set(nodes.map((node) => node.generation))];
  const width = Math.max(800, svg.clientWidth || 800), height = 560, nodeWidth = 158, nodeHeight = 76, left = 42;
  const usable = width - left * 2 - nodeWidth;
  const positions = new Map();
  generations.forEach((generation) => {
    const group = nodes.filter((node) => node.generation === generation);
    const x = left + generation * (usable / Math.max(generations.length - 1, 1));
    group.forEach((node, index) => positions.set(node.persistent_id, { x, y: (height / (group.length + 1)) * (index + 1) - nodeHeight / 2 }));
  });
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`); svg.innerHTML = "";
  generations.forEach((generation) => {
    const x = left + generation * (usable / Math.max(generations.length - 1, 1));
    svg.append(svgElement("text", { x, y: 22, class: "generation-label" }, `SPLIT LEVEL ${generation}`));
  });
  nodes.filter((node) => node.parent_persistent_id).forEach((node) => {
    const parent = positions.get(node.parent_persistent_id), child = positions.get(node.persistent_id), mid = (parent.x + nodeWidth + child.x) / 2;
    svg.append(svgElement("path", { d: `M ${parent.x + nodeWidth} ${parent.y + nodeHeight / 2} H ${mid} V ${child.y + nodeHeight / 2} H ${child.x}`, class: `edge${node.persistent_id === state.selectedId ? " selected" : ""}` }));
  });
  nodes.forEach((node) => {
    const position = positions.get(node.persistent_id);
    const group = svgElement("g", { class: `node${node.generation === 0 ? " root" : ""}${node.persistent_id === state.selectedId ? " selected" : ""}`, transform: `translate(${position.x} ${position.y})`, tabindex: "0", role: "treeitem" });
    group.append(svgElement("rect", { width: nodeWidth, height: nodeHeight }));
    group.append(svgElement("text", { x: 12, y: 20, class: "node-title" }, node.label));
    group.append(svgElement("text", { x: 12, y: 38, class: "node-meta" }, `step ${node.step} · ${shortHash(node.persistent_id)}`));
    const packet = node.packet_after_mutation;
    group.append(svgElement("text", { x: 12, y: 58, class: "packet-value" }, packet ? `mob ${number(packet[0], 3)}` : "initial packet"));
    if (node.realized_delta) group.append(svgElement("text", { x: 106, y: 58, class: "mutation-value" }, `${node.realized_delta[0] >= 0 ? "+" : ""}${number(node.realized_delta[0], 3)}`));
    group.append(svgElement("text", { x: 12, y: 70, class: "copy-value" }, node.generation ? "COPY ✓  MUTATION ✓" : "ROOT IDENTITY"));
    group.addEventListener("click", () => selectNode(node.persistent_id));
    group.addEventListener("keydown", (event) => { if (["Enter", " "].includes(event.key)) selectNode(node.persistent_id); });
    svg.append(group);
  });
}

function renderInspector() {
  const node = state.data.nodes.find((item) => item.persistent_id === state.selectedId);
  $("inspector-title").textContent = node.label; $("generation-badge").textContent = `LEVEL ${node.generation}`;
  $("identity-facts").innerHTML = facts([["Identity", shortHash(node.persistent_id)], ["Parent", shortHash(node.parent_persistent_id)], ["Birth step", node.step], ["Relation", node.relation.replaceAll("_", " ")], ["Persists", node.persists ? "Yes" : "No"]]);
  $("packet-before").innerHTML = packetRows(node.packet_before_copy, null);
  $("packet-copied").innerHTML = packetRows(node.packet_after_copy, null);
  $("packet-after").innerHTML = packetRows(node.packet_after_mutation, node.realized_delta);
  $("hash-facts").innerHTML = facts([["Component", shortHash(node.component_id)], ["Copy record", shortHash(node.copy_record_sha256)], ["Mutation before", shortHash(node.mutation_before_sha256)], ["Mutation after", shortHash(node.mutation_after_sha256)]]);
}

function renderDecisions() {
  $("decision-strip").innerHTML = state.data.decision_timeline.map((item) => `<article class="decision"><span class="eyebrow">STEP ${item.parent_step} → ${item.child_step}</span><strong>${item.rejected_edge_count} weaker edge${item.rejected_edge_count === 1 ? "" : "s"} rejected</strong><dl><dt>Candidates</dt><dd>${item.candidate_edge_count}</dd><dt>Accepted</dt><dd>${item.accepted_edge_count}</dd><dt>Ambiguous</dt><dd>${item.ambiguous_decision_count}</dd><dt>Min margin</dt><dd>${item.minimum_observed_dominant_margin == null ? "—" : number(item.minimum_observed_dominant_margin, 3)}</dd></dl></article>`).join("");
}

function renderChecks() {
  $("gate-grid").innerHTML = state.data.checks.map((check, index) => {
    const pending = check.check_id === "unseen_frozen_qualification" && !check.passed;
    return `<article class="gate${check.passed ? "" : pending ? " pending" : " failed"}"><span class="number">${String(index + 1).padStart(2, "0")}</span><h3>${checkNames[check.check_id] || check.check_id}</h3><p class="result">${check.passed ? "Pass" : pending ? "Pending" : "Fail"}</p></article>`;
  }).join("");
}

function packetRows(values, deltas) {
  if (!values) return '<p class="panel-note">Root packet is bound in the first saved step.</p>';
  return state.data.parameter_names.map((name, index) => `<div class="packet-row"><span>${escapeHtml(name.replaceAll("_", " "))}</span><span class="value">${number(values[index])}</span><span class="delta">${deltas ? `${deltas[index] >= 0 ? "+" : ""}${number(deltas[index])}` : ""}</span></div>`).join("");
}
function facts(rows) { return rows.map(([key, value]) => `<div><dt>${escapeHtml(String(key))}</dt><dd title="${escapeHtml(String(value))}">${escapeHtml(String(value))}</dd></div>`).join(""); }
function selectNode(id) { state.selectedId = id; renderGraph(); renderInspector(); }
function escapeHtml(value) { return value.replace(/[&<>'"]/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char])); }
function svgElement(name, attributes, text) { const element = document.createElementNS("http://www.w3.org/2000/svg", name); Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value)); if (text) element.textContent = text; return element; }
window.addEventListener("resize", () => { if (state.data) renderGraph(); }); load();
