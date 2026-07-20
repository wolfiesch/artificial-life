# EvoGrid causal-fixture protocol

EvoGrid v0.2 is a deliberately small control world. It exists to make causal truth
inspectable; it is not intended to be biologically realistic or itself novel.

## World

- A 24 x 24 toroidal grid contains one organism per cell.
- Each organism has an integer genome from 0 through 15.
- The local resource target is initially centered near genome 3.
- At step 48, the target shifts to genome 12.
- In reproducing conditions, every new cell chooses a parent from its 3 x 3
  neighborhood.
- Every birth records the parent, child, both genomes, mutation status, and the
  parent's task reward.

The normal condition chooses parents in proportion to the fourth power of their
resource reward. This strong selection is intentional: the control should produce
a clear positive anchor within 128 steps, not simulate a difficult natural
ecosystem.

## One-cause-removed conditions

| Condition | Removed or changed cause |
|---|---|
| `evolving` | Nothing; local reward selection, copying, and step mutation are active |
| `no_mutation` | Offspring copy exactly |
| `broken_heredity` | Child genomes are independent of selected parents |
| `neutral_selection` | Parents are sampled uniformly from the neighborhood |
| `genotype_decoupled` | Reproduction varies by position, independently of genome reward |
| `high_churn` | Uniform reproduction with an 80% random-genome mutation rate |
| `frozen` | No births, inheritance, mutation, or selection |

All conditions share the exact initial population for a given seed.

## Label audits

| Label | Evidence required |
|---|---|
| Reproduction (`R`) | Birth and parent-child records exist |
| Heredity (`H`) | Copying is active and parent-child genome similarity exceeds a within-generation shuffled-parent baseline by more than 0.03 |
| Heritable mutation (`M`) | `H` passes, mutations occur, and mutated children later appear as parents |
| Selection (`S`) | Genome reward drives reproduction and its mean correlation with descendant count exceeds 0.05 |
| Adaptation (`A`) | `R/H/M/S` all pass and the final population's reward in the fixed post-shift field exceeds the ancestor's by more than 0.05 |

The shuffled heredity baseline is calculated separately inside each generation.
That prevents environmental change or population-wide convergence from being
mistaken for parent-child transmission.

Persistent novelty (`N`) remains `unknown`. Ecological interaction (`E`) is
`not_applicable` because v0.2 contains only one resource-competition mechanism and
does not yet include lineage-removal interaction assays.

The MODES novelty number does not change `N` to `present`. MODES asks whether an
exact genome value is new among lineages that survive its filter. EvoGrid's
causal `N` label is stricter: it requires a new phenotype or behavior class with
prespecified persistence evidence. Those are related questions, not identical
claims.

## Frozen development cohort

The baseline world is repeated under 11 bounded parameter changes. Grid size,
run length, renderer, causal-label definitions, and control interventions stay
fixed. The random-churn control also stays at its defining 80% random-replacement
rate; the lower/higher mutation worlds change only ordinary one-step mutation.

| Configuration | Main change from baseline |
|---|---|
| `baseline` | Shift 3 to 12 at step 48; reward width 1.4; selection power 4.0; step mutation 0.18 |
| `early_shift` | Shift at step 40 |
| `late_shift` | Shift at step 56 |
| `narrow_reward` | Reward width 1.2 |
| `broad_reward` | Reward width 1.6 |
| `weaker_selection` | Selection power 3.5 |
| `stronger_selection` | Selection power 4.5 |
| `lower_mutation` | Step-mutation rate multiplied by 0.85 |
| `higher_mutation` | Step-mutation rate multiplied by 1.15 |
| `lower_targets` | Targets 2 to 11; initial population centered at 2 |
| `higher_targets` | Targets 4 to 13; initial population centered at 4 |
| `combined_boundary` | Earlier and wider target shift plus bounded reward, selection, and mutation changes |

Three matched seeds are run inside each configuration. A configuration is the
independent experimental unit; seeds are repeated measurements within it. This
development cohort was selected while the fixture was visible, so its results
are useful for debugging and choosing future tests, not for a final scientific
claim.
