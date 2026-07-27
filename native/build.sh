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
# Run from the crate directory. Cargo discovers `.cargo/config.toml` by walking
# up from the working directory, not from `--manifest-path`, so invoking this
# script from the repository root silently dropped the macOS `dynamic_lookup`
# link flags and failed with undefined CPython symbols.
cd "${here}"
PYO3_PYTHON="${venv_python}" cargo build --release
target="$(cargo metadata --format-version 1 --no-deps \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["target_directory"])')"
dest="${here}/../alien_garden/src/alien_garden_native.so"
# Remove before copying. Overwriting a dylib in place invalidates its code
# signature while another process still has it mapped, and macOS then SIGKILLs
# any process that loads it, with no diagnostic beyond exit 137.
rm -f "${dest}"
# cdylib extensions are named per platform: .dylib on macOS, .so on Linux.
# Python wants .so on both, so the source name has to be resolved rather than
# assumed. Hardcoding .dylib made this script macOS-only and blocked deploying
# to any Linux host.
case "$(uname)" in
  Darwin) built="${target}/release/libalien_garden_native.dylib" ;;
  *) built="${target}/release/libalien_garden_native.so" ;;
esac
if [[ ! -f "${built}" ]]; then
  echo "cargo did not produce ${built}" >&2
  exit 1
fi
cp "${built}" "${dest}"
if [[ "$(uname)" == "Darwin" ]]; then
  codesign -f -s - "${dest}"
fi
echo "installed alien_garden_native.so"
