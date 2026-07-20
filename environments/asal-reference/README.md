# ASAL formula reference environment

This isolated environment exists only to execute the upstream
`asal_metrics.calc_open_endedness_score` function at audited commit
`677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7`.

It deliberately does not install ASAL's full notebook, optimization, or
substrate dependency set. It does include the small set required for the
upstream Flax CLIP image encoder so encoder parity can be checked independently
from the main PyTorch environment.

To regenerate the golden fixture:

```bash
git clone https://github.com/SakanaAI/asal.git /tmp/asal-reference
git -C /tmp/asal-reference checkout 677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7
uv run --project environments/asal-reference \
  python scripts/generate_asal_golden.py \
  --upstream /tmp/asal-reference \
  --output tests/fixtures/asal_open_endedness_golden.json
```

The main benchmark does not import JAX. It reads the committed golden outputs and
uses the lightweight NumPy implementation during ordinary tests.

The audited ASAL code names `openai/clip-vit-base-patch32` but does not pin a
Hugging Face revision. AMST freezes revision
`3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268` so a later model-repository change
cannot silently alter the benchmark.

To regenerate the encoder golden fixture:

```bash
uv run --project environments/asal-reference \
  python scripts/generate_asal_clip_golden.py \
  --upstream /tmp/asal-reference \
  --output tests/fixtures/asal_clip_reference_golden.json
```
