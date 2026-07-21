# Legacy 2212 reference environment

This isolated environment exists only to execute the authors' published
Flow-Lenia Colab implementation (arXiv:2212.07906 legacy profile) and export
golden trajectories for convention comparison.

It deliberately does not vendor upstream code. The generator loads the
downloaded notebook at runtime, executes its implementation cells in this
environment, and records the notebook's SHA-256 plus library versions. No
upstream file is copied into this repository; the notebook itself lives under
the ignored `upstream/` directory.

This profile is not parity evidence for arXiv:2506.08569 and not a verdict on
Alien Garden's declared engine conventions. See
`alien_garden/configs/parity_legacy_2212_profile_v0.1.json`.

To regenerate the golden trajectories:

```bash
# one time: download the upstream notebook (see colab_document_id in the profile config)
curl -L "https://drive.google.com/uc?export=download&id=1l-Og8xRlc5ew0489swuud0Me7Sc5bCss" \
  -o alien_garden/environments/legacy-2212-reference/upstream/flow_lenia_colab.ipynb

uv run --project alien_garden/environments/legacy-2212-reference \
  python alien_garden/scripts/generate_legacy_2212_golden.py \
  --notebook alien_garden/environments/legacy-2212-reference/upstream/flow_lenia_colab.ipynb \
  --output alien_garden/artifacts/legacy-2212-golden-v0.1
```

The output directory is no-clobber: choose a new destination rather than
replacing an existing golden artifact.
