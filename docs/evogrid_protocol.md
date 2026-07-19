# EvoGrid causal-fixture protocol

EvoGrid is a deliberately small control world. It exists to make causal truth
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
`not_applicable` because v0.1 contains only one resource-competition mechanism and
does not yet include lineage-removal interaction assays.

