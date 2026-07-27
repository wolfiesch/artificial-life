"""Save and restore a running world, so a tank survives being restarted.

A tank that forgets itself whenever its process stops is not something anyone
can check in on. Before this, `state_dir` held only the event journal: matter,
the heritable packet, the step counter, the world's identity and its age all
lived in memory. A deploy, a crash, or a reboot silently replaced 81,000 steps
of evolution with a fresh world reporting DAY 0.

What is written is the state that cannot be recomputed:

- the matter fields and the step they are at;
- the heritable packet, without which the world resumes genetically pristine
  and the measured drift is lost;
- the world's identity and birth time, which the day counter reads;
- the inhabitant names and their lineage counters, so creatures keep the names
  a viewer last saw them under.

Everything else is derived on the next step: rates, activity, the frame ring,
the current season's rule, the density peak.

A snapshot is only loaded back into a world whose shape matches it. Restoring
512x512 matter into a 288x288 tank is not a resumable world, and neither is
restoring a packet built against different parameter bounds. On any mismatch
the tank says so and starts fresh rather than guessing.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.heredity import HeritableParameterSpec

SNAPSHOT_NAME = "world.npz"
SCHEMA = "alien-garden-tank-snapshot-v1"


def specification_fingerprint(spec: HeritableParameterSpec) -> str:
    """Identify the parameter declaration a saved packet was built against."""

    payload = {
        "parameters": [asdict(bound) for bound in spec.parameters],
        "maximum_mutation_delta": list(spec.maximum_mutation_delta),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()


def write(
    directory: str | Path,
    *,
    state: WorldState,
    meta: dict[str, Any],
    trait_numerators: np.ndarray | None,
    inhabitants: dict[str, Any] | None,
) -> Path:
    """Write a snapshot, atomically, so a torn file can never be read back.

    A tank writes this from its simulation thread while a reader may be serving
    the directory. Writing in place would expose a half-written world; the
    temporary file and rename make the swap atomic on POSIX.
    """

    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    destination = target / SNAPSHOT_NAME
    temporary = target / f"{SNAPSHOT_NAME}.writing"

    arrays: dict[str, np.ndarray] = {
        "fields": np.ascontiguousarray(state.fields, dtype=np.float32)
    }
    if trait_numerators is not None:
        arrays["trait_numerators"] = np.ascontiguousarray(
            trait_numerators, dtype=np.float64
        )

    document = dict(meta)
    document["schema"] = SCHEMA
    document["step"] = int(state.step)
    document["has_traits"] = trait_numerators is not None
    document["inhabitants"] = inhabitants

    # The metadata rides in the array dict rather than as a keyword argument:
    # `savez` reserves `allow_pickle`, and a stray keyword silently binds to it.
    arrays["meta"] = np.array(json.dumps(document))
    with temporary.open("wb") as handle:
        np.savez(handle, **arrays)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, destination)
    return destination


class IncompatibleSnapshot(Exception):
    """A snapshot exists but does not describe this tank's world."""


def read(directory: str | Path, *, expected: dict[str, Any]) -> dict[str, Any] | None:
    """Load a snapshot, or return None when there is nothing to resume.

    Raises `IncompatibleSnapshot` when a snapshot is present but describes a
    different world, which is a different situation from an empty directory and
    deserves to be reported rather than silently ignored.
    """

    source = Path(directory) / SNAPSHOT_NAME
    if not source.exists():
        return None

    with np.load(source, allow_pickle=False) as archive:
        document = json.loads(archive["meta"].item())
        fields = np.ascontiguousarray(archive["fields"], dtype=np.float32)
        numerators = (
            np.ascontiguousarray(archive["trait_numerators"], dtype=np.float64)
            if "trait_numerators" in archive
            else None
        )

    if document.get("schema") != SCHEMA:
        raise IncompatibleSnapshot(
            f"snapshot schema {document.get('schema')!r} is not {SCHEMA!r}"
        )
    for key, value in expected.items():
        if document.get(key) != value:
            raise IncompatibleSnapshot(
                f"snapshot {key} is {document.get(key)!r}, this tank is {value!r}"
            )
    if fields.shape != tuple(expected["shape"]):
        raise IncompatibleSnapshot(
            f"snapshot matter is {fields.shape}, this tank is {tuple(expected['shape'])}"
        )

    return {
        "state": WorldState(step=int(document["step"]), fields=fields),
        "trait_numerators": numerators,
        "world_id": document.get("world_id"),
        "born_at": document.get("born_at"),
        "inhabitants": document.get("inhabitants"),
    }


__all__ = [
    "IncompatibleSnapshot",
    "SCHEMA",
    "SNAPSHOT_NAME",
    "read",
    "specification_fingerprint",
    "write",
]
