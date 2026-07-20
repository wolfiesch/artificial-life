# ALife Metric Stress Test

This repository is the implementation of the metric red-team research plan in
[`research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md`](research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md).

The benchmark asks what an artificial-life metric's score actually supports. It
does not produce a universal open-endedness score.

## Current checkpoint

The v0.1 smoke gate contains five deterministic trajectories:

- a static state;
- a fixed moving pattern without evolution;
- the same moving raw states rendered with a changing palette;
- the same moving pattern until a fixed rule switch causes extinction;
- seeded independent noise.

It evaluates three cheap metrics—raw-state entropy, compression resistance, and
a deterministic handcrafted visual-novelty placeholder—and confirms that
lineage-only measurements refuse trajectories without genealogy.

## Run it

```bash
uv sync
uv run pytest
uv run amst-smoke --output artifacts/smoke-v0.1
```

The output folder is intentionally immutable: the runner refuses to overwrite a
non-empty directory. Each fixture includes states, sampled frames, and a manifest
with hashes. The top-level folder includes machine-readable scores and a Markdown
report.

## Declarative held-out evaluation

The experiment interface keeps development and held-out split manifests in
separate commands. Development runs may inform metric selection. A held-out plan
cannot be instantiated until that selection is frozen, and it is rejected if
its world parameters or seeds overlap development.

```bash
uv run amst-experiment instantiate --experiment configs/experiments/evogrid_behavioral_v0.1.json --split configs/splits/evogrid_development_v0.1.json --output artifacts/heldout-demo/development-plan.json
uv run amst-experiment run --plan artifacts/heldout-demo/development-plan.json --output artifacts/heldout-demo/development
uv run amst-experiment freeze-selection --development-artifact artifacts/heldout-demo/development --output artifacts/heldout-demo/selection.json
uv run amst-experiment instantiate --experiment configs/experiments/evogrid_behavioral_v0.1.json --split configs/splits/evogrid_held_out_v0.1.json --selection artifacts/heldout-demo/selection.json --output artifacts/heldout-demo/held-out-plan.json
uv run amst-experiment run --plan artifacts/heldout-demo/held-out-plan.json --output artifacts/heldout-demo/held-out
```

Each immutable run contains the normalized experiment, split, plan, optional
selection freeze, per-run scores, condition aggregates, paired effects, checks,
and a deterministic scientific-payload hash. Runtime diagnostics are labeled
and excluded from that hash. The committed held-out example is
**tuning-withheld and public after selection freeze**, not independently blind
or sealed confirmation.

## Cross-system causal development

The neutral `.alifetraj` bridge also supports predeclared matched comparisons
inside EvoGrid and Alien Garden. The causal descriptor compares each treatment
only with its own control, requires an exact pre-intervention state prefix, and
checks source-specific event/environment coherence before measuring divergence.

```bash
uv run amst-cross-system-causal \
  --suite configs/cross_system/development_v0.1.json \
  --output artifacts/cross-system-causal-development-v0.1
```

The committed suite points to ignored generated inputs. See
[`docs/cross_system_causal_development_result_v0.1.md`](docs/cross_system_causal_development_result_v0.1.md)
for the clean five-pair result and
[`docs/CROSS_SYSTEM_CAUSAL_QUALIFICATION_PLAN.md`](docs/CROSS_SYSTEM_CAUSAL_QUALIFICATION_PLAN.md)
for the remaining red-team, freeze, and qualification work. The descriptor
records caused state divergence; it is not a shared adaptation or evolution
score.

The visible mutation red team applies eight representation and evidence attacks
to every pair:

```bash
uv run amst-cross-system-redteam \
  --suite configs/cross_system/development_v0.1.json \
  --output artifacts/cross-system-causal-redteam-v0.1
```

See
[`docs/cross_system_causal_redteam_result_v0.1.md`](docs/cross_system_causal_redteam_result_v0.1.md)
for the clean 40/40 development result and its numerical-tolerance boundary.

After a frozen cross-system qualification and its exact repeat exist, generate
an independent evidence receipt without changing or recomputing the metric:

```bash
uv run python -m amst.cross_system_evidence_cli \
  --qualification artifacts/cross-system-causal-qualification-v0.1-r30584416 \
  --evogrid-directory artifacts/cross-system-qualification-evogrid-v0.1-r30584416 \
  --alien-directory artifacts/cross-system-qualification-alien-v0.1-r30584416 \
  --repeat artifacts/cross-system-causal-qualification-v0.1-r30584416-repeat \
  --freeze-source configs/qualification/cross_system_causal_v0.1_freeze.json \
  --repository . \
  --output artifacts/cross-system-causal-evidence-audit-v0.1-r30584416
```

The auditor verifies the saved hashes, exact gate records, generator artifacts,
clean frozen provenance, and repeated scientific payload. It renders separate
within-system summaries and cannot turn a failed qualification into a pass. See
[`docs/cross_system_causal_evidence_audit_v0.1.md`](docs/cross_system_causal_evidence_audit_v0.1.md).
The completed 16-pair result, evidence hashes, exact commands, and limitations
are in
[`docs/cross_system_causal_qualification_result_v0.1.md`](docs/cross_system_causal_qualification_result_v0.1.md).

## Scientific boundary

The handcrafted visual metric is an interface and adversarial-test placeholder.
It is not a substitute for CLIP, DINO, or ASAL and must never be described as a
foundation-model result.

## EvoGrid causal fixture

The second local gate adds a 24 x 24 evolutionary population and six matched
ablations. It records every birth and parent-child genome relationship, tests
heredity against within-generation shuffled parents, measures reward-linked
descendant counts, and compares ancestral and evolved populations in the same
post-shift environment.

```bash
uv run amst-evogrid --output artifacts/evogrid-pilot --seeds 101 202 303
```

See [`docs/evogrid_protocol.md`](docs/evogrid_protocol.md) for the deliberately
narrow label definitions and non-claims.

After installing the optional vision dependencies, add pinned DINOv2 and ASAL
CLIP scores to the same causal panel with `--include-dino --include-clip`.
The lineage-aware MODES subset is dependency-free and can be added separately
with `--include-modes`.

The v0.2 development cohort varies 12 world settings and averages three matched
seeds inside each setting before comparing the evolving condition with broken
heredity and neutral selection:

```bash
uv run amst-evogrid \
  --output artifacts/evogrid-development-v0.2 \
  --configuration-set development \
  --seeds 101 202 303 \
  --include-modes \
  --include-dino \
  --include-clip
```

That run also writes `paired_analysis.json`; a MODES run additionally writes the
full filtered time series and component counts to `modes_profiles.json`. The
exact paired test treats the 12
world settings as the sample; it does not count 36 seeds as 36 independent
experiments. Confidence intervals resample world settings first and seeds inside
them second. See [`docs/paired_analysis_protocol.md`](docs/paired_analysis_protocol.md).

The MODES adapter uses exact genome sets and an 8-generation survival filter.
It measures four candidate hallmarks—change, novelty, ecological diversity, and
user-defined complexity—without claiming that any one is adaptation. See
[`docs/modes_protocol.md`](docs/modes_protocol.md).

## Optional frozen visual metrics

The vision dependency group is optional because PyTorch and the pinned model are
much larger than the causal-fixture core.

```bash
uv sync --extra vision
uv run amst-dino-smoke --output artifacts/dino-smoke
uv run amst-visual-robustness --output artifacts/visual-robustness
```

The first run downloads `facebook/dinov2-base` at the exact revision declared in
`configs/metrics/dinov2_asal.json` and `openai/clip-vit-base-patch32` at the exact
revision declared in `configs/metrics/asal_clip.json`. Later runs reuse frame
embeddings from the ignored artifact cache.

The visual-robustness command applies 12 renderings to five smoke trajectories
and all seven matched EvoGrid conditions: 144 state-identical visual
trajectories and 288 DINO/CLIP results. It requires raw-state, event, lineage,
sampling, and causal-label evidence to remain identical while brightness,
gamma, contrast, position, raster softness, or palette changes. See
[`docs/visual_robustness_protocol.md`](docs/visual_robustness_protocol.md).

DINO and CLIP score rendered visual novelty only; the project does not interpret
them as evolutionary labels.

See [`docs/metric_implementation_notes.md`](docs/metric_implementation_notes.md)
for the exact ASAL formula behavior, including its frame-count-dependent baseline.

## Evaluator mutation self-test

The evaluator also attacks its own bookkeeping. It lies about an appearance
variant's source hash, breaks one parent chain, reverses one result's score
direction, and reverses every result's score direction. The run succeeds only
when the clean data pass and each lie is rejected by exactly the intended gate.

```bash
uv run amst-evaluator-redteam \
  --output artifacts/evaluator-redteam-v0.1
```

This is a small CPU-only run suitable for a MacBook. See
[`docs/evaluator_mutation_protocol.md`](docs/evaluator_mutation_protocol.md).

## Beacon-derived visual qualification

The next lane freezes the renderer bounds, DINO/CLIP revisions, policy
thresholds, sample plan, and a future drand randomness round before deriving 24
new EvoGrid world configurations. Two seeds are averaged inside each world, so
the worlds—not frames or repeated runs—remain the independent units.

See
[`docs/visual_qualification_protocol.md`](docs/visual_qualification_protocol.md)
for the exact control boundary and two-step commands. This lane is
tuning-withheld and externally timed; it is not hidden or sealed confirmation.

## ALife Lab browser

The local laboratory can replay saved EvoGrid and continuous reaction-diffusion
evidence while also running EvoGrid live. Saved states, events, lineage
summaries, and metric results share one browser view with live state updates.
The adapters drive categorical and continuous renderers without hard-wiring the
application to one experiment or grid size.

```bash
uv run amst-reaction-diffusion \
  --output artifacts/reaction-diffusion-v0.1 \
  --seeds 101 202 303

uv run amst-lab \
  --artifact artifacts/evogrid-modes-v0.2-a98c396 \
  --artifact artifacts/reaction-diffusion-v0.1 \
  --port 8765
```

The server binds to `127.0.0.1`, reads artifacts without modifying them, and
opens `http://127.0.0.1:8765`. Replay mode provides real-state playback,
configuration, condition, and seed filters, event charts, causal labels, MODES
metrics, provenance, and grid-cell genome inspection. Live mode starts a real
EvoGrid run paused at generation zero, then supports play, pause, single-step,
and speed controls. Either kind of primary run can be compared side by side
against a saved run at the same generation, with an exact cell-difference
count when their renderer and grid shape match. Final causal checks and metrics
appear only after the run completes. A completed live run remains in memory
until the user explicitly saves it; immutable export uses atomic publication
and refuses to overwrite a different artifact. Per-cell ancestry is explicitly
unavailable where the experiment does not save organism identity.

See [`docs/alife_lab_architecture.md`](docs/alife_lab_architecture.md) for the
adapter and export contracts,
[`docs/reaction_diffusion_performance.md`](docs/reaction_diffusion_performance.md)
for the M4 Pro CPU-versus-Metal measurements, and
[`research/ALIFE_VISUAL_LAB_RESEARCH_2026.md`](research/ALIFE_VISUAL_LAB_RESEARCH_2026.md)
for the multi-experiment and hardware research note.
