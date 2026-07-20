# Paired development-analysis protocol

This analysis asks a narrow question: across several matched EvoGrid worlds, how
does each score change when heredity or reward-linked selection is removed?

It is a development diagnostic, not a confirmatory result. The 12 worlds were
chosen while the fixture was visible. A future qualification cohort must use new
configurations fixed outside this tuning loop.

## Comparisons

| Positive condition | Matched control | Removed cause |
|---|---|---|
| `evolving` | `broken_heredity` | Parent choice still responds to reward, but child genomes are independent of parents |
| `evolving` | `neutral_selection` | Copying and mutation remain, but parents are sampled without genome-reward selection |

The common-garden reward improvement is included as a causal reference. Entropy,
compression, the visual placeholder, and lineage-event count are candidate
proxies; they are not relabeled as evolution measures.

## Calculation

```text
score for each condition and seed
              |
              v
matched seed difference, direction normalized
              |
              v
mean the seed differences inside each world
              |
              v
12 world-level paired differences
       |                     |
       v                     v
exact sign-flip test    median and effect size
                             |
                             v
          bootstrap worlds, then seeds inside worlds
```

1. All conditions in one world use the same seed and initial population.
2. Lower-is-better metrics, if added later, have their difference reversed so a
   positive canonical difference always means the evolving condition scored
   higher in the metric's declared direction.
3. Seed differences are averaged inside a world. Three seeds improve the
   estimate for that world but do not increase the main sample from 12 to 36.
4. The two-sided exact sign-flip test enumerates all 4,096 sign assignments of
   the 12 world-level differences and uses the absolute mean difference as its
   test statistic.
5. The 95% interval uses 10,000 deterministic hierarchical-bootstrap draws:
   resample worlds, then resample matched seeds inside each selected world.
6. Holm correction is applied separately inside each comparison across every
   included measure: five measures in the cheap-only run and seven when DINO and
   CLIP are enabled.

## Interpretation

The direction and size of a difference matter more than whether a p-value is
small. For example, if entropy is consistently higher in broken heredity than in
real adaptation, the result is strong evidence about entropy's limitation even
though the statistical difference is very clear.

No capability tag is awarded from this development cohort. Tags require the
later hidden qualification and sealed confirmation lanes.
