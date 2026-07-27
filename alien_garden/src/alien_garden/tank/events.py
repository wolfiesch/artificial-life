"""Thread-safe field journal for the living tank."""

from __future__ import annotations

import json
import random
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

EventKind = Literal["seed", "bloom", "split", "collapse", "surge", "calm", "ebb"]
_EVENT_KINDS = frozenset(
    {"seed", "bloom", "split", "collapse", "surge", "calm", "ebb"}
)


@dataclass(frozen=True, slots=True)
class TankEvent:
    """One human-readable observation in the tank's field journal."""

    seq: int
    step: int
    at: str
    kind: EventKind
    text: str
    x: float | None = None
    y: float | None = None

    def to_dict(self) -> dict[str, int | float | str | None]:
        """Return the exact JSON-compatible API representation."""

        return asdict(self)


class AlienNamer:
    """Generate deterministic, pronounceable names from a seed and index."""

    _prefixes = ("ash", "cor", "dra", "elu", "ith", "mor", "nyx", "ora", "sel", "vor")
    _bridges = ("", "a", "el", "i", "um", "un")
    _suffixes = ("bra", "en", "is", "ora", "une", "vein", "yx", "ara")

    def __init__(self, seed: int) -> None:
        self._seed = seed

    def name(self, index: int) -> str:
        """Return the stable name assigned to an integer index."""

        generator = random.Random(f"alien-tank:{self._seed}:{index}")
        pieces = (
            generator.choice(self._prefixes),
            generator.choice(self._bridges),
            generator.choice(self._suffixes),
        )
        return "".join(pieces).capitalize()


class EventLog:
    """Keep recent events in memory and append all events to a JSONL journal."""

    def __init__(self, state_dir: str | Path, capacity: int = 40) -> None:
        if capacity < 1:
            raise ValueError("event capacity must be positive")
        self._lock = threading.Lock()
        self._events: deque[TankEvent] = deque(maxlen=capacity)
        self._journal_path = Path(state_dir) / "journal.jsonl"
        self._journal_path.parent.mkdir(parents=True, exist_ok=True)
        self._next_seq = 0
        self._restore_recent()

    def _restore_recent(self) -> None:
        try:
            lines = self._journal_path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            return
        for line in lines:
            try:
                data = json.loads(line)
                kind = data["kind"]
                if kind not in _EVENT_KINDS:
                    continue
                event = TankEvent(
                    seq=int(data["seq"]),
                    step=int(data["step"]),
                    at=str(data["at"]),
                    kind=kind,
                    text=str(data["text"]),
                    x=None if data.get("x") is None else float(data["x"]),
                    y=None if data.get("y") is None else float(data["y"]),
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            self._events.append(event)
            self._next_seq = max(self._next_seq, event.seq + 1)

    def record(
        self,
        *,
        step: int,
        kind: EventKind,
        text: str,
        x: float | None = None,
        y: float | None = None,
    ) -> TankEvent:
        """Append an event durably and return it."""

        if kind not in _EVENT_KINDS:
            raise ValueError(f"unsupported event kind: {kind}")
        if x is not None and not 0.0 <= x <= 1.0:
            raise ValueError("event x must be normalized")
        if y is not None and not 0.0 <= y <= 1.0:
            raise ValueError("event y must be normalized")
        with self._lock:
            event = TankEvent(
                seq=self._next_seq,
                step=step,
                at=_utc_now(),
                kind=kind,
                text=text,
                x=x,
                y=y,
            )
            encoded = json.dumps(event.to_dict(), separators=(",", ":"))
            with self._journal_path.open("a", encoding="utf-8") as journal:
                journal.write(encoded)
                journal.write("\n")
            self._events.append(event)
            self._next_seq += 1
            return event

    def snapshot(self) -> list[dict[str, int | float | str | None]]:
        """Return recent events oldest first as detached plain dictionaries."""

        with self._lock:
            return [event.to_dict() for event in self._events]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
