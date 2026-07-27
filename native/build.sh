#!/usr/bin/env bash
# Build the native backend against the project venv and install it beside the
# package. PyO3 must target the venv interpreter, not whatever python3 the
# system resolves, and macOS extension modules need dynamic_lookup.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv_python="${here}/../alien_garden/.venv/bin/python3"
if [[ ! -x "${venv_python}" ]]; then
  echo "expected a project venv at ${venv_python}; run 'uv sync' in alien_garden first" >&2
  exit 1
fi
PYO3_PYTHON="${venv_python}" cargo build --release --manifest-path "${here}/Cargo.toml"
target="$(cargo metadata --format-version 1 --no-deps --manifest-path "${here}/Cargo.toml" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["target_directory"])')"
dest="${here}/../alien_garden/src/alien_garden_native.so"
# Remove before copying. Overwriting a dylib in place invalidates its code
# signature while another process still has it mapped, and macOS then SIGKILLs
# any process that loads it, with no diagnostic beyond exit 137.
rm -f "${dest}"
cp "${target}/release/libalien_garden_native.dylib" "${dest}"
if [[ "$(uname)" == "Darwin" ]]; then
  codesign -f -s - "${dest}"
fi
echo "installed alien_garden_native.so"
