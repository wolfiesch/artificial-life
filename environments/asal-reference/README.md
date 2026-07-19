# ASAL formula reference environment

This isolated environment exists only to execute the upstream
`asal_metrics.calc_open_endedness_score` function at audited commit
`677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7`.

It deliberately does not install ASAL's full notebook, optimization, model, or
substrate dependency set.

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

