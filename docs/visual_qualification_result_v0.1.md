# Visual qualification v0.1 result

Date: July 19, 2026 (Pacific) / July 20, 2026 (UTC)

## Outcome

The public-beacon-derived visual qualification completed successfully from the
clean frozen source commit `9595b96ea7d52008d57ae9e6da98b787abeb6a62`.
All 498 experiment-integrity gates passed. The frozen robustness policy passed
2 of 22 metric/transform comparisons and failed 20.

This is a tuning-withheld qualification result, not collaborator-hidden or
sealed confirmation. It shows that the experiment ran as specified and that
the current visual novelty metrics usually do not meet the frozen rendering
stability policy.

## Control boundary

| Item | Frozen or observed value |
|---|---|
| Freeze commit | `9595b96ea7d52008d57ae9e6da98b787abeb6a62` |
| Freeze-to-beacon lead | 570 seconds |
| drand chain | `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` |
| drand round | `30571836` |
| Beacon randomness | `694eb4a2eda0e40d2e2eefcab6604269336df4f2549ed31f84b0cc698f51a064` |
| Beacon record hash | `2d5d2bf1980dcec79dbb7f128d553c0d53a865ba9fd860e1292e273e3ef389dc` |
| Cohort manifest hash | `cc0ebbc5646fe9297361992acf7ec53bc410dc9f38292db3e2d54446229bb749` |
| Freeze manifest hash | `b5a6456209f5bf297f4efd888bb8806355e92b4a78777663ce18778343e15ac7` |
| Successful summary hash | `438f65bf07fa715ba59b316e437e66407e251640041ac5ebffe7e2b4b8710b7c` |

Three frozen HTTPS relays returned the same round, signature, and randomness.
A separate local check also confirmed that the randomness equals the SHA-256
hash of the signature. The runner does not independently perform drand's BLS
signature-pairing verification; that limitation was frozen and disclosed
before the round was published.

## Sample and execution counts

| Quantity | Count |
|---|---:|
| Independent world configurations | 24 |
| Seeds per configuration | 2 |
| Unique seeds | 48 |
| Source trajectories | 48 |
| Renderings per source | 12 |
| Visual trajectories | 576 |
| Metric results | 1,152 |
| Metric errors | 0 |
| Experiment gates passed | 498 / 498 |

The two seeds were averaged inside each world configuration before the rank and
effect calculations. The 24 worlds, rather than the 48 seeded repetitions or
the 576 rendered trajectories, are the independent units. No configuration was
removed or replaced based on its outcome.

## Frozen policy results

| Metric | Passed transforms | Failed transforms |
|---|---|---|
| CLIP historical novelty | None | All 11 tested transforms |
| DINOv2 historical novelty | `gamma_115`, `contrast_85` | The other 9 tested transforms |

The strongest failures were not subtle. Under grayscale, CLIP's rank
correlation was `-0.210` with a maximum rank shift of `20`, while DINOv2's was
`-0.218` with a maximum shift of `21`. DINOv2 under the alternate GBR palette
had rank correlation `-0.294` and a maximum shift of `22`. Even a small spatial
translation caused maximum shifts of `16` for CLIP and `11` for DINOv2.

These results support a narrow conclusion: the current image-embedding novelty
scores are not reliable as renderer-independent measures of artificial-life
behavior. They can remain useful as descriptive signals if the renderer is
fixed, but they should not be treated as robust evidence that one world is more
novel than another across visual encodings.

## Preserved failed attempt

The first post-beacon invocation used the clean worktree's base dependency set
instead of the already-declared `vision` optional dependency group. All 1,152
metric calls therefore returned the environment error `install the 'vision'
optional dependency group`; no metric score was produced. Its downstream report
formatter then failed while trying to format an empty rank-shift value.

That artifact was preserved unchanged. The recovery installed the declared
`vision` group and reran the same frozen code, beacon, derived cohort, seeds,
models, transforms, and thresholds into a new `attempt2` directory. Because the
first attempt exposed no scientific outcomes and the recovery changed only the
runtime environment, the successful attempt retains the original qualification
boundary.

## Local evidence

- Beacon receipt: `artifacts/visual-qualification-beacon-v0.1-30571836/`
- Preserved environment-error attempt: `artifacts/visual-qualification-v0.1-9595b96-r30571836/`
- Successful qualification: `artifacts/visual-qualification-v0.1-9595b96-r30571836-attempt2/`
- Machine-readable summary: `artifacts/visual-qualification-v0.1-9595b96-r30571836-attempt2/summary.json`
- Full per-transform analysis: `artifacts/visual-qualification-v0.1-9595b96-r30571836-attempt2/transform_analysis.json`
- Human-readable generated report: `artifacts/visual-qualification-v0.1-9595b96-r30571836-attempt2/report.md`

## Decision for the next sprint

Do not relax the frozen thresholds in response to this result. The next metric
work should focus on methods that separate behavior from rendering: score the
underlying state directly, train or test representations with explicit
rendering invariance, and use the existing frozen cohort as a regression set.
After a replacement metric is designed, evaluate it on a newly frozen future
beacon cohort rather than claiming success on this now-visible cohort.
