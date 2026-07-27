"use strict";

/*
 * Alien Tank client. Polls the tank server, feeds frames to the renderer,
 * and keeps the HUD (identity, telemetry, field journal) honest. Plain ES,
 * no build step.
 */
(function bootAlienTank() {
  const STATE_POLL_MS = 2000;
  const FRAME_MIN_GAP_MS = 10;
  const FRAME_409_RETRIES = 3;
  const SETTINGS_KEY = "alien-tank-v0";
  const JOURNAL_LIMIT = 40;

  const $ = (id) => document.getElementById(id);

  const elements = {
    canvas: $("tank"),
    worldName: $("world-name"),
    worldAge: $("world-age"),
    worldMeta: $("world-meta"),
    teleStep: $("tele-step"),
    teleRate: $("tele-rate"),
    teleActivity: $("tele-activity"),
    teleMass: $("tele-mass"),
    journalList: $("journal-list"),
    journalEmpty: $("journal-empty"),
    linkStatus: $("link-status"),
    controlsPanel: $("controls-panel"),
    toggleControls: $("toggle-controls"),
    toggleAmbient: $("toggle-ambient"),
    ambientRestore: $("ambient-restore"),
    paletteRow: $("palette-row"),
    exposure: $("exposure"),
    bloom: $("bloom"),
    trails: $("trails"),
    lineage: $("lineage"),
    lineageValue: $("lineage-value"),
    exposureValue: $("exposure-value"),
    bloomValue: $("bloom-value"),
    trailsValue: $("trails-value"),
    bootError: $("boot-error"),
  };

  const state = {
    renderer: null,
    bornAtMs: 0,
    worldId: "",
    stepsPerSecond: 0,
    frameSeq: 0,
    frameIntervalMs: 125,
    lastStateFrameSeq: 0,
    lastStateAtMs: 0,
    journalSeqs: new Set(),
    journalPrimed: false,
    linkDown: false,
    linkFailures: 0,
    settings: {
      palette: "aurora",
      exposure: 1.0,
      bloom: 0.9,
      trails: 0.9,
      lineage: 0.85,
    },
  };

  function loadSettings() {
    try {
      const raw = localStorage.getItem(SETTINGS_KEY);
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved && typeof saved === "object") {
        Object.assign(state.settings, saved);
      }
    } catch (error) {
      // Private mode or disabled storage: run with defaults.
    }
  }

  function saveSettings() {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
    } catch (error) {
      // Storage unavailable: settings simply do not persist.
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function backoffMs() {
    return Math.min(5000, 250 * 2 ** Math.min(state.linkFailures, 5));
  }

  function setLinkDown(down) {
    if (down === state.linkDown) return;
    state.linkDown = down;
    if (down) {
      elements.linkStatus.textContent = "SIGNAL LOST - RECONNECTING";
      elements.linkStatus.dataset.state = "down";
      elements.linkStatus.hidden = false;
    } else {
      elements.linkStatus.textContent = "LINK RESTORED";
      elements.linkStatus.dataset.state = "restored";
      setTimeout(() => {
        if (!state.linkDown) elements.linkStatus.hidden = true;
      }, 2200);
    }
  }

  function noteFetchFailure() {
    state.linkFailures += 1;
    setLinkDown(true);
  }

  function noteFetchSuccess() {
    state.linkFailures = 0;
    setLinkDown(false);
  }

  // ————— Frame decoding —————

  function parseFrame(buffer) {
    const view = new DataView(buffer);
    if (view.byteLength < 24) throw new Error("frame shorter than header");
    if (
      view.getUint8(0) !== 0x41 || // A
      view.getUint8(1) !== 0x47 || // G
      view.getUint8(2) !== 0x54 || // T
      view.getUint8(3) !== 0x46    // F
    ) {
      throw new Error("frame magic mismatch");
    }
    const version = view.getUint16(4, true);
    if (version > 1) throw new Error(`frame version ${version} unsupported`);
    const channels = view.getUint16(6, true);
    const height = view.getUint16(8, true);
    const width = view.getUint16(10, true);
    const step = view.getUint32(12, true);
    const seq = view.getUint32(16, true);
    const maxDensity = view.getFloat32(20, true);

    // Version 1 appends a trait plane and the bounds it was normalised
    // against. The bounds are the declared ones, not the live population
    // range, so a colour means the same value for the life of the world.
    const headerBytes = version === 0 ? 24 : 36;
    const traitPlanes = version === 0 ? 0 : view.getUint16(24, true);
    const traitMinimum = version === 0 ? 0 : view.getFloat32(28, true);
    const traitMaximum = version === 0 ? 0 : view.getFloat32(32, true);

    const cells = height * width;
    const expected = headerBytes + (channels + traitPlanes) * cells;
    if (view.byteLength < expected) {
      throw new Error(`frame truncated: ${view.byteLength} of ${expected} bytes`);
    }
    return {
      bytes: new Uint8Array(buffer, headerBytes, channels * cells),
      trait: traitPlanes
        ? new Uint8Array(buffer, headerBytes + channels * cells, cells)
        : null,
      traitMinimum,
      traitMaximum,
      channels,
      height,
      width,
      step,
      seq,
      maxDensity,
    };
  }

  async function fetchFrame(seq) {
    // A numbered frame never changes, so it goes through the immutable route
    // where a cache in front of the tank can serve it. Every viewer watching
    // live asks for the same sequence number within a second of every other
    // viewer, which makes origin traffic independent of how many people are
    // watching. Only the "give me whatever is newest" case has to reach the
    // tank itself, and a viewer needs that once, when they arrive.
    const url = seq == null ? "/api/frame" : `/frames/${seq}.bin`;
    const response = await fetch(url, seq == null ? { cache: "no-store" } : {});
    if (response.status === 409) return { missing: true };
    if (!response.ok) throw new Error(`frame request failed: ${response.status}`);
    return { frame: parseFrame(await response.arrayBuffer()) };
  }

  async function frameLoop() {
    let lastSeq = -1;
    let misses = 0;
    for (;;) {
      try {
        const wanted = lastSeq >= 0 ? lastSeq + 1 : null;
        const result = await fetchFrame(wanted);
        if (result.missing) {
          misses += 1;
          if (misses >= FRAME_409_RETRIES) {
            // The buffer moved on without us: jump back to the newest frame.
            lastSeq = -1;
            misses = 0;
          }
          await sleep(Math.max(FRAME_MIN_GAP_MS, state.frameIntervalMs * 0.45));
          continue;
        }
        misses = 0;
        const { frame } = result;
        state.renderer.pushFrame(frame);
        lastSeq = frame.seq;
        noteFetchSuccess();
        await sleep(Math.max(FRAME_MIN_GAP_MS, state.frameIntervalMs * 0.6));
      } catch (error) {
        noteFetchFailure();
        await sleep(backoffMs());
      }
    }
  }

  // ————— State polling and HUD —————

  function formatAge(bornMs, nowMs) {
    const totalSeconds = Math.max(0, Math.floor((nowMs - bornMs) / 1000));
    const days = Math.floor(totalSeconds / 86400);
    const rest = totalSeconds % 86400;
    const hours = String(Math.floor(rest / 3600)).padStart(2, "0");
    const minutes = String(Math.floor((rest % 3600) / 60)).padStart(2, "0");
    const seconds = String(rest % 60).padStart(2, "0");
    return `DAY ${days} · ${hours}:${minutes}:${seconds}`;
  }

  function formatStamp(iso, bornMs) {
    const at = new Date(iso);
    if (Number.isNaN(at.getTime())) return "--:--";
    const day = bornMs ? Math.max(0, Math.floor((at.getTime() - bornMs) / 86400000)) : 0;
    const hours = String(at.getHours()).padStart(2, "0");
    const minutes = String(at.getMinutes()).padStart(2, "0");
    return `D${day} · ${hours}:${minutes}`;
  }

  function tickAge() {
    if (!state.bornAtMs) return;
    elements.worldAge.textContent = formatAge(state.bornAtMs, Date.now());
  }

  function appendJournalEntry(event, animate) {
    const item = document.createElement("li");
    item.className = "journal-entry";
    item.dataset.kind = event.kind || "calm";
    if (animate) item.classList.add("is-new");

    const time = document.createElement("span");
    time.className = "entry-time";
    time.textContent = formatStamp(event.at, state.bornAtMs);

    const marker = document.createElement("span");
    marker.className = "entry-marker";
    marker.setAttribute("aria-hidden", "true");

    const text = document.createElement("p");
    text.className = "entry-text";
    text.textContent = event.text || "";

    item.append(time, marker, text);
    elements.journalList.prepend(item);
    if (animate) {
      item.addEventListener("animationend", () => item.classList.remove("is-new"), { once: true });
    }
    while (elements.journalList.children.length > JOURNAL_LIMIT) {
      elements.journalList.lastElementChild.remove();
    }
    elements.journalEmpty.hidden = elements.journalList.children.length > 0;
  }

  function reconcileEvents(events) {
    if (!Array.isArray(events)) return;
    const fresh = [];
    for (const event of events) {
      const seq = Number(event && event.seq);
      if (!Number.isFinite(seq) || state.journalSeqs.has(seq)) continue;
      state.journalSeqs.add(seq);
      fresh.push(event);
    }
    // First contact replays only the tail, so the journal does not flash
    // forty entries at once. Later arrivals animate in one by one.
    const animate = state.journalPrimed;
    const batch = state.journalPrimed ? fresh : fresh.slice(-8);
    for (const event of batch) appendJournalEntry(event, animate);
    state.journalPrimed = true;
  }

  function applyState(payload) {
    if (payload.schema !== "alien-tank-state-v0") {
      console.warn(`Alien tank: unexpected state schema "${payload.schema}"`);
    }
    state.worldId = String(payload.world_id || "");
    elements.worldName.textContent = state.worldId
      ? `world ${state.worldId.slice(0, 8)}`
      : "unnamed world";

    const bornMs = Date.parse(payload.born_at || "");
    if (Number.isFinite(bornMs)) state.bornAtMs = bornMs;
    tickAge();

    const grid = payload.grid || {};
    if (Number.isFinite(grid.height) && Number.isFinite(grid.width)) {
      const born = Number.isFinite(bornMs)
        ? new Date(bornMs).toISOString().slice(0, 10)
        : "unknown date";
      elements.worldMeta.textContent =
        `BORN ${born} · GRID ${grid.width}×${grid.height} · ${grid.channels || "?"} CH · TORUS`;
    }

    state.stepsPerSecond = Number(payload.steps_per_second) || 0;
    const seq = Number(payload.frame_seq);
    if (Number.isFinite(seq)) {
      const nowMs = performance.now();
      if (state.lastStateAtMs && seq > state.lastStateFrameSeq) {
        const perFrame = (nowMs - state.lastStateAtMs) / (seq - state.lastStateFrameSeq);
        if (perFrame > 5 && perFrame < 5000) {
          state.frameIntervalMs = state.frameIntervalMs * 0.5 + perFrame * 0.5;
        }
      }
      state.lastStateFrameSeq = seq;
      state.lastStateAtMs = nowMs;
      state.frameSeq = seq;
    }

    elements.teleStep.textContent = Number(payload.step || 0).toLocaleString("en-US");
    elements.teleRate.textContent = state.stepsPerSecond.toFixed(1);
    elements.teleActivity.textContent = Number(payload.activity || 0).toFixed(3);
    if (Array.isArray(payload.channel_mass) && payload.channel_mass.length) {
      const total = payload.channel_mass.reduce((sum, value) => sum + Number(value || 0), 0);
      elements.teleMass.textContent = total.toFixed(3);
    }

    reconcileEvents(payload.events);
  }

  async function stateLoop() {
    for (;;) {
      try {
        // Deliberately not no-store. The document is identical for every
        // viewer, so a one-second shared cache collapses a crowd into one
        // origin request per second, and a second-old age counter is not
        // something anyone can perceive.
        const response = await fetch("/api/state");
        if (!response.ok) throw new Error(`state request failed: ${response.status}`);
        applyState(await response.json());
        noteFetchSuccess();
      } catch (error) {
        noteFetchFailure();
      }
      await sleep(state.linkDown ? backoffMs() : STATE_POLL_MS);
    }
  }

  // ————— Controls —————

  function applySettings() {
    const { renderer, settings } = state;
    if (!renderer) return;
    renderer.setPalette(settings.palette);
    renderer.setExposure(settings.exposure);
    renderer.setBloom(settings.bloom);
    renderer.setTrails(settings.trails);
    renderer.setLineage(settings.lineage);
    elements.exposure.value = String(settings.exposure);
    elements.bloom.value = String(settings.bloom);
    elements.trails.value = String(settings.trails);
    elements.lineage.value = String(settings.lineage);
    elements.exposureValue.value = Number(settings.exposure).toFixed(2);
    elements.bloomValue.value = Number(settings.bloom).toFixed(2);
    elements.trailsValue.value = Number(settings.trails).toFixed(2);
    elements.lineageValue.value = Number(settings.lineage).toFixed(2);
    for (const chip of elements.paletteRow.querySelectorAll(".palette-chip")) {
      chip.setAttribute("aria-pressed", String(chip.dataset.palette === settings.palette));
    }
  }

  function buildPaletteChips() {
    for (const name of state.renderer.paletteNames) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "palette-chip";
      chip.dataset.palette = name;
      chip.setAttribute("aria-pressed", "false");
      const swatch = document.createElement("span");
      swatch.className = "chip-swatch";
      swatch.style.background = state.renderer.paletteGradient(name);
      swatch.setAttribute("aria-hidden", "true");
      const label = document.createElement("span");
      label.className = "chip-name";
      label.textContent = state.renderer.paletteLabel(name);
      chip.append(swatch, label);
      chip.addEventListener("click", () => {
        state.settings.palette = name;
        applySettings();
        saveSettings();
      });
      elements.paletteRow.append(chip);
    }
  }

  function bindSlider(input, output, key) {
    input.addEventListener("input", () => {
      const value = Number(input.value);
      state.settings[key] = value;
      output.value = value.toFixed(2);
      state.renderer[`set${key[0].toUpperCase()}${key.slice(1)}`](value);
      saveSettings();
    });
  }

  function setControlsOpen(open) {
    elements.controlsPanel.hidden = !open;
    elements.toggleControls.setAttribute("aria-pressed", String(open));
    elements.toggleControls.setAttribute("aria-expanded", String(open));
    elements.toggleControls.textContent = open ? "Hide interface" : "Show interface";
  }

  function setAmbient(ambient) {
    document.body.classList.toggle("ambient", ambient);
    elements.toggleAmbient.setAttribute("aria-pressed", String(ambient));
    elements.ambientRestore.hidden = !ambient;
    if (ambient) {
      if (document.documentElement.requestFullscreen) {
        document.documentElement.requestFullscreen().catch(() => {
          // Fullscreen refusal still leaves chrome-free ambient mode.
        });
      }
    } else if (document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  }

  /*
   * The whole world, once, centred. The renderer owns the fit zoom because it
   * is the only place that knows the live world size.
   */
  function fitCamera() {
    return { x: 0.5, y: 0.5, zoom: state.renderer.fitZoom };
  }

  function bindCameraControls() {
    const canvas = elements.canvas;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;

    canvas.addEventListener("pointerdown", (event) => {
      dragging = true;
      lastX = event.clientX;
      lastY = event.clientY;
      canvas.setPointerCapture(event.pointerId);
      canvas.classList.add("panning");
    });
    canvas.addEventListener("pointermove", (event) => {
      if (!dragging) return;
      // Read the camera back from the renderer on every move. It clamps to one
      // world period, so a drag into a wall stops there instead of banking
      // offset that has to be dragged back before the view responds again.
      const camera = state.renderer.camera;
      const perPixel = state.renderer.uvPerPixel(camera.zoom);
      camera.x -= (event.clientX - lastX) * perPixel.x;
      camera.y -= (event.clientY - lastY) * perPixel.y;
      lastX = event.clientX;
      lastY = event.clientY;
      state.renderer.setCamera(camera);
    });
    const endDrag = (event) => {
      dragging = false;
      canvas.classList.remove("panning");
      if (canvas.hasPointerCapture && canvas.hasPointerCapture(event.pointerId)) {
        canvas.releasePointerCapture(event.pointerId);
      }
    };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    canvas.addEventListener("wheel", (event) => {
      event.preventDefault();
      const renderer = state.renderer;
      const camera = renderer.camera;
      const rect = canvas.getBoundingClientRect();
      const offsetX = event.clientX - rect.left - rect.width * 0.5;
      const offsetY = event.clientY - rect.top - rect.height * 0.5;
      const before = renderer.uvPerPixel(camera.zoom);
      // The world point under the cursor, held fixed across the zoom step.
      const anchorX = camera.x + offsetX * before.x;
      const anchorY = camera.y + offsetY * before.y;
      // Clamp the zoom before re-anchoring, so the cursor stays honest at the
      // limits; the renderer then clamps the pan back inside one period.
      const zoom = Math.min(renderer.maxZoom, Math.max(
        renderer.fitZoom,
        camera.zoom * Math.exp(-event.deltaY * 0.0011)
      ));
      const after = renderer.uvPerPixel(zoom);
      renderer.setCamera({
        x: anchorX - offsetX * after.x,
        y: anchorY - offsetY * after.y,
        zoom,
      });
    }, { passive: false });

    canvas.addEventListener("dblclick", () => {
      state.renderer.setCamera(fitCamera());
    });
  }

  function bindKeyboard() {
    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
      const tag = document.activeElement && document.activeElement.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (event.key === "h") {
        setControlsOpen(elements.controlsPanel.hidden);
      } else if (event.key === "f") {
        setAmbient(!document.body.classList.contains("ambient"));
      } else if (event.key === "Escape" && document.body.classList.contains("ambient")) {
        setAmbient(false);
      }
    });
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement && document.body.classList.contains("ambient")) {
        setAmbient(false);
      }
    });
  }

  // ————— Boot —————

  function start() {
    loadSettings();
    try {
      state.renderer = new AlienTankRenderer(elements.canvas);
    } catch (error) {
      elements.bootError.textContent = error instanceof Error ? error.message : String(error);
      elements.bootError.hidden = false;
      console.error("Alien tank failed to start:", error);
      return;
    }

    buildPaletteChips();
    applySettings();
    state.renderer.setCamera(fitCamera());
    bindSlider(elements.exposure, elements.exposureValue, "exposure");
    bindSlider(elements.bloom, elements.bloomValue, "bloom");
    bindSlider(elements.trails, elements.trailsValue, "trails");
    bindSlider(elements.lineage, elements.lineageValue, "lineage");

    elements.toggleControls.addEventListener("click", () => {
      setControlsOpen(elements.controlsPanel.hidden);
    });
    elements.toggleAmbient.addEventListener("click", () => {
      setAmbient(!document.body.classList.contains("ambient"));
    });
    elements.ambientRestore.addEventListener("click", () => setAmbient(false));
    bindCameraControls();
    bindKeyboard();
    setControlsOpen(false);

    setInterval(tickAge, 1000);

    const animate = (nowMs) => {
      state.renderer.render(nowMs);
      requestAnimationFrame(animate);
    };
    requestAnimationFrame(animate);

    stateLoop();
    frameLoop();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
