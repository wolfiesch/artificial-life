# Functional lineage explorer sprint v0.1

## Result

Alien Garden now turns a validated `.agfunctional` artifact into a static,
replay-only family-tree explorer. The page uses the recomputed artifact evidence
rather than a hand-authored story.

| Surface | Real data shown |
|---|---|
| Family tree | 1 root and 6 split children across 3 generations |
| Selected identity | Persistent identity, parent, birth step, and relation |
| Behavioral packet | Mobility and resource affinity before and after mutation |
| Mutation | Requested/realized change and before/after state hashes |
| Matter checkpoints | 5 images with their exact matter hashes |
| Qualification | All 9 gate results and details |
| Claim boundary | Controlled mechanism, not natural reproduction |

The checkpoint images and layout are explicitly presentation data. They do not
feed back into the artifact, identity graph, packets, mutations, or gates.

## Build and inspect

```bash
uv run alien-garden build-lineage-explorer \
  artifacts/functional-heritage-v0.1/controlled-three-generation.agfunctional \
  --output output/lineage-explorer-v0.1
python3 -m http.server 8765 --bind 127.0.0.1 --directory output
```

Then open `http://127.0.0.1:8765/lineage-explorer-v0.1/`.

The builder validates the source artifact first, writes checkpoint images and
canonical JSON into a temporary directory, and renames the complete directory
into place. It refuses to overwrite an existing explorer.

## Visual verification

The representative Chrome render is retained locally at
`output/playwright/review-lineage-explorer-v0.1.png` and was sent to Telegram.
The browser loaded all seven nodes, selected a generation-three descendant,
showed its packet change, highlighted step 3, and displayed nine passing gates.

The high-fidelity ImageGen design target is retained locally at
`output/design-targets/lineage-explorer-v0.1.png`. It influenced the hierarchy,
color language, and always-visible proof boundary; the implementation uses the
smaller real lineage rather than the mockup's illustrative node count.

## Proof boundary and next step

This is a better way to inspect already-derived evidence. It is not new heredity
evidence and cannot upgrade the controlled pedigree into natural reproduction.
The remaining required scientific phase is to freeze the code, rules, attacks,
and cohort derivation policy before producing and evaluating unseen,
garden-generated candidates.
