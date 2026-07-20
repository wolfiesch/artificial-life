# Exact-set MODES protocol

AMST implements a small Python subset of the Measurements of Open-ended Dynamics
in Evolving Systems (MODES) toolbox. It follows the metric definitions in the
[2019 paper](https://doi.org/10.1162/artl_a_00280) and was checked against the
authors' archived
[C++ implementation](https://github.com/emilydolson/Empirical/tree/OEE_metrics_paper_submission)
at commit `5171c8713e2fcba9dd58b5b77abefe7529050f1d`.

This is an independent Python implementation of the published algorithms. No C++
source is copied into AMST.

## The idea from first principles

A mutation that vanishes immediately is weak evidence of meaningful evolutionary
change. MODES therefore waits before counting it:

```text
organisms at time A
        |
        | trace every parent-child link forward 8 generations
        v
keep only roots with descendants at time A + 8
        |
        v
group those roots by exact genome value
        |
        +--> compare with the previous surviving set: change
        +--> compare with every surviving set ever seen: novelty
        +--> measure balance among genomes: ecological diversity
        +--> apply a declared function: complexity
```

The survival test is performed on individual organism lineages. Genome values are
grouped only after that test, so two surviving roots with the same genome add two
members to that genome's diversity count.

## Frozen v0.1 choices

| Choice | Value | Why |
|---|---:|---|
| Survival filter | 8 generations | Long enough to remove one-step transients while retaining 120 observations in a 128-step development run |
| Observation spacing | 1 generation | Preserves the full short-run time series |
| Component | Exact genome value | EvoGrid exposes explicit inherited genomes |
| Novelty archive | Exact Python set | Analytic results have no approximate membership errors |
| Scalar score | Mean across observations | Gives the existing one-number adapter interface a declared summary while retaining the full time series separately |
| EvoGrid complexity | 1 informative categorical locus | Honest description of the fixed-length toy genome |

The paper notes that a neutral, well-mixed population has a median coalescence
time near twice its population size. EvoGrid has 576 organisms, so 8 generations
cannot remove all neutral drift. That is intentional and disclosed: this is a
short public development filter, not proof that admitted changes were adaptive.

## Exact calculations

At each root time, let `F` be the set of genome values on lineage roots that still
have descendants after the filter. Let `F_previous` be the preceding filtered
set, and `S` the permanent exact history.

| Measure | Calculation | What it supports |
|---|---|---|
| Change | Count values in `F` but not `F_previous` | Persistent population turnover |
| Novelty | Count values in `F` but not `S`, then add `F` to `S` | First admission of persistent genome values |
| Ecology | Shannon entropy of genome counts among persistent roots | Persistent diversity and evenness |
| Complexity | Maximum named complexity value among values in `F` | Only the supplied complexity definition |

Disappearance alone does not add change. If an old genome disappears and later
returns, its return adds change but not novelty. An analytic regression test
covers that exact reference behavior.

## Differences from the historical implementation

| Area | Historical C++ reference | AMST v0.1 |
|---|---|---|
| Permanent novelty history | Bloom filter, false-positive probability 0.0001 | Exact hash set |
| Host genealogy | Empirical `Systematics` manager | Recorded non-overlapping parent-child generations |
| Component cleanup | Optional meaningful-site skeleton | Exact EvoGrid genome value |
| Output | Per-time data nodes | Per-time JSON plus mean/final/maximum/total adapter summaries |

The exact set uses more memory as the number of distinct genomes grows. That is
the right tradeoff for small validation fixtures. A large or effectively
unbounded genome space will eventually need a database, partitioned archive, or
an explicitly approximate structure.

## Current development result

The 12-world, three-seed EvoGrid run produced 252 trajectories and 2,016 metric
results. All 296 qualification gates passed, with no metric errors. MODES was
unsupported for the 36 frozen trajectories because they deliberately contain no
genealogy; this is the intended behavior.

The result shows why the four numbers must stay separate:

| Comparison | Change median delta | Novelty median delta | Ecology median delta | Complexity |
|---|---:|---:|---:|---:|
| Evolving minus broken heredity | -0.4764 | -0.0083 | -0.7079 | 0 |
| Evolving minus neutral selection | +0.0722 | +0.0083 | -1.3426 | 0 |
| High churn minus evolving | -0.2417 | +0.0083 | +2.1853 | 0 |

Broken heredity creates many persistent genome values even though children do
not inherit their selected parents' genomes. High neutral churn strongly raises
ecological diversity and slightly raises novelty, but the 8-generation filter
reduces its change score below evolving. None of those outcomes contradicts the
individual MODES definitions. They demonstrate that change, novelty, diversity,
and complexity are candidate hallmarks—not substitutes for direct tests of
heredity, selection, or adaptation.

These numbers come from visible development fixtures and are not confirmatory
scientific evidence.
