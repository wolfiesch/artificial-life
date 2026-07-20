const state = {
  data: null,
  index: 0,
  playing: false,
  timer: null,
};

const byId = (id) => document.getElementById(id);
const formatMass = (value) => Number(value).toFixed(6);
const formatDelta = (value) => `${value >= 0 ? "+" : ""}${Number(value).toExponential(2)}`;

function selectedImage(frame) {
  const zero = byId("toggle-zero").checked;
  const one = byId("toggle-one").checked;
  if (zero && one) return frame.images.combined;
  if (zero) return frame.images.channel_0;
  if (one) return frame.images.channel_1;
  return null;
}

function render() {
  const frame = state.data.frames[state.index];
  const image = selectedImage(frame);
  const creature = byId("creature-frame");
  if (image) creature.src = image;
  else creature.removeAttribute("src");
  creature.hidden = !image;
  byId("step-number").textContent = frame.step;
  byId("mass-zero").textContent = formatMass(frame.channel_mass[0]);
  byId("mass-one").textContent = formatMass(frame.channel_mass[1]);
  byId("delta-zero").textContent = formatDelta(frame.mass_delta[0]);
  byId("delta-one").textContent = formatDelta(frame.mass_delta[1]);
  byId("state-hash").textContent = frame.state_sha256;
  document.querySelectorAll(".timeline button").forEach((button, index) => {
    button.classList.toggle("active", index === state.index);
    button.setAttribute("aria-current", index === state.index ? "step" : "false");
  });
}

function move(delta) {
  const count = state.data.frames.length;
  state.index = (state.index + delta + count) % count;
  render();
}

function stop() {
  state.playing = false;
  clearInterval(state.timer);
  state.timer = null;
  byId("play").textContent = "▶";
  byId("play").setAttribute("aria-label", "Play replay");
}

function play() {
  if (state.playing) {
    stop();
    return;
  }
  state.playing = true;
  byId("play").textContent = "Ⅱ";
  byId("play").setAttribute("aria-label", "Pause replay");
  const interval = 900 / Number(byId("speed").value);
  state.timer = setInterval(() => move(1), interval);
}

function buildTimeline() {
  const timeline = byId("timeline");
  state.data.frames.forEach((frame, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = frame.step;
    button.setAttribute("aria-label", `Show checkpoint ${frame.step}`);
    button.addEventListener("click", () => {
      state.index = index;
      stop();
      render();
    });
    timeline.append(button);
  });
}

async function initialize() {
  const response = await fetch("data/run.json");
  if (!response.ok) throw new Error(`Unable to load trajectory data: ${response.status}`);
  state.data = await response.json();
  byId("case-id").textContent = state.data.case_id;
  byId("backend-name").textContent = state.data.backend.name.replaceAll("_", " ");
  byId("artifact-schema").textContent = state.data.artifact_schema;
  byId("artifact-hash").textContent = state.data.artifact_sha256;
  byId("density-scale").textContent = state.data.maximum_density;
  byId("observed").textContent = state.data.observed;
  byId("not-established").textContent = state.data.not_established;
  buildTimeline();
  render();

  byId("previous").addEventListener("click", () => { stop(); move(-1); });
  byId("next").addEventListener("click", () => { stop(); move(1); });
  byId("play").addEventListener("click", play);
  byId("speed").addEventListener("change", () => { if (state.playing) { stop(); play(); } });
  byId("toggle-zero").addEventListener("change", render);
  byId("toggle-one").addEventListener("change", render);
  document.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") { stop(); move(-1); }
    if (event.key === "ArrowRight") { stop(); move(1); }
    if (event.key === " " && event.target === document.body) { event.preventDefault(); play(); }
  });
}

initialize().catch((error) => {
  byId("case-id").textContent = "Replay unavailable";
  byId("case-id").title = error.message;
  console.error(error);
});
