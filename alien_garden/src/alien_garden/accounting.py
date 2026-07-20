"""Ordered resource events and reconciled scientific accounting."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .experiments import InterventionKind, InterventionSpec

EVENT_SCHEMA = "alien-garden-event-v0.1"
ACCOUNTING_SCHEMA = "alien-garden-resource-accounting-v0.2"


@dataclass(frozen=True, slots=True)
class ScientificEvent:
    """One ordered, deterministic resource event emitted during a run."""

    event_id: str
    sequence: int
    step: int
    kind: InterventionKind
    resource: str
    amount: float
    balance_before: float
    balance_after: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EVENT_SCHEMA,
            "event_id": self.event_id,
            "sequence": self.sequence,
            "step": self.step,
            "kind": self.kind.value,
            "resource": self.resource,
            "amount": self.amount,
            "balance_before": self.balance_before,
            "balance_after": self.balance_after,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ScientificEvent:
        expected = {
            "schema_version",
            "event_id",
            "sequence",
            "step",
            "kind",
            "resource",
            "amount",
            "balance_before",
            "balance_after",
        }
        if set(values) != expected or values["schema_version"] != EVENT_SCHEMA:
            raise ValueError("invalid scientific event document")
        return cls(
            event_id=str(values["event_id"]),
            sequence=int(values["sequence"]),
            step=int(values["step"]),
            kind=InterventionKind(values["kind"]),
            resource=str(values["resource"]),
            amount=float(values["amount"]),
            balance_before=float(values["balance_before"]),
            balance_after=float(values["balance_after"]),
        )


@dataclass(frozen=True, slots=True)
class ResourceAccount:
    """Conserved ledger for one named environmental resource."""

    resource: str
    initial: float
    inputs: float
    regeneration: float
    consumed: float
    lost: float
    final: float

    def __post_init__(self) -> None:
        values = (
            self.initial,
            self.inputs,
            self.regeneration,
            self.consumed,
            self.lost,
            self.final,
        )
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError(
                "resource accounting values must be finite and non-negative"
            )
        expected = (
            self.initial + self.inputs + self.regeneration - self.consumed - self.lost
        )
        if not math.isclose(expected, self.final, rel_tol=0.0, abs_tol=1e-8):
            raise ValueError("resource accounting does not reconcile")

    def to_dict(self) -> dict[str, Any]:
        return {
            "resource": self.resource,
            "initial": self.initial,
            "inputs": self.inputs,
            "regeneration": self.regeneration,
            "consumed": self.consumed,
            "lost": self.lost,
            "final": self.final,
        }


@dataclass(frozen=True, slots=True)
class ResourceAccounting:
    """Reconciled accounts for every resource touched by a run."""

    accounts: Mapping[str, ResourceAccount]

    def __post_init__(self) -> None:
        copied = dict(self.accounts)
        if any(name != account.resource for name, account in copied.items()):
            raise ValueError("resource account keys must match resource names")
        object.__setattr__(self, "accounts", MappingProxyType(copied))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": ACCOUNTING_SCHEMA,
            "accounts": [
                self.accounts[name].to_dict() for name in sorted(self.accounts)
            ],
        }

    @classmethod
    def from_events(cls, events: tuple[ScientificEvent, ...]) -> ResourceAccounting:
        totals: dict[str, dict[str, float]] = {}
        balances: dict[str, float] = {}
        additions = (
            InterventionKind.RESOURCE_INPUT,
            InterventionKind.RESOURCE_REGENERATION,
        )
        removals = (InterventionKind.RESOURCE_CONSUME, InterventionKind.RESOURCE_LOSS)
        for expected_sequence, event in enumerate(events):
            if event.sequence != expected_sequence:
                raise ValueError("event sequences must be contiguous and ordered")
            account = totals.setdefault(
                event.resource,
                {
                    "initial": 0.0,
                    "inputs": 0.0,
                    "regeneration": 0.0,
                    "consumed": 0.0,
                    "lost": 0.0,
                },
            )
            before = balances.get(event.resource, 0.0)
            if not math.isclose(
                before, event.balance_before, rel_tol=0.0, abs_tol=1e-8
            ):
                raise ValueError(
                    "event balance_before does not match the resource ledger"
                )
            if event.kind is InterventionKind.RESOURCE_INPUT:
                account["inputs"] += event.amount
            elif event.kind is InterventionKind.RESOURCE_REGENERATION:
                account["regeneration"] += event.amount
            elif event.kind is InterventionKind.RESOURCE_CONSUME:
                account["consumed"] += event.amount
            elif event.kind is InterventionKind.RESOURCE_LOSS:
                account["lost"] += event.amount
            after = (
                before + event.amount
                if event.kind in additions
                else before - event.amount
                if event.kind in removals
                else before
            )
            if after < -1e-8:
                raise ValueError("resource intervention exceeds the available balance")
            if not math.isclose(after, event.balance_after, rel_tol=0.0, abs_tol=1e-8):
                raise ValueError("event balance_after does not match its intervention")
            balances[event.resource] = after
        return cls(
            accounts={
                resource: ResourceAccount(
                    resource=resource,
                    initial=values["initial"],
                    inputs=values["inputs"],
                    regeneration=values["regeneration"],
                    consumed=values["consumed"],
                    lost=values["lost"],
                    final=balances[resource],
                )
                for resource, values in totals.items()
            }
        )

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ResourceAccounting:
        if set(values) != {"schema_version", "accounts"}:
            raise ValueError("resource accounting has unexpected or missing keys")
        if values["schema_version"] != ACCOUNTING_SCHEMA:
            raise ValueError("unsupported accounting schema_version")
        accounts = {}
        expected = {
            "resource",
            "initial",
            "inputs",
            "regeneration",
            "consumed",
            "lost",
            "final",
        }
        for item in values["accounts"]:
            if set(item) != expected:
                raise ValueError("resource account has unexpected or missing keys")
            account = ResourceAccount(
                resource=str(item["resource"]),
                initial=float(item["initial"]),
                inputs=float(item["inputs"]),
                regeneration=float(item["regeneration"]),
                consumed=float(item["consumed"]),
                lost=float(item["lost"]),
                final=float(item["final"]),
            )
            if account.resource in accounts:
                raise ValueError("resource accounts must be unique")
            accounts[account.resource] = account
        return cls(accounts=accounts)


class ResourceTracker:
    """Mutable execution-only ledger that emits immutable events."""

    def __init__(self, run_id: str) -> None:
        self._run_id = run_id
        self._balances: dict[str, float] = {}
        self._events: list[ScientificEvent] = []

    def apply(self, intervention: InterventionSpec) -> ScientificEvent:
        before = self._balances.get(intervention.resource, 0.0)
        additions = (
            InterventionKind.RESOURCE_INPUT,
            InterventionKind.RESOURCE_REGENERATION,
        )
        removals = (InterventionKind.RESOURCE_CONSUME, InterventionKind.RESOURCE_LOSS)
        after = (
            before + intervention.amount
            if intervention.kind in additions
            else before - intervention.amount
            if intervention.kind in removals
            else before
        )
        if after < -1e-8:
            raise ValueError("resource intervention exceeds the available balance")
        sequence = len(self._events)
        payload = {
            "run_id": self._run_id,
            "sequence": sequence,
            "step": intervention.step,
            "kind": intervention.kind.value,
            "resource": intervention.resource,
            "amount": intervention.amount,
            "balance_before": before,
            "balance_after": after,
        }
        event = ScientificEvent(
            event_id=hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
                    "utf-8"
                )
            ).hexdigest(),
            sequence=sequence,
            step=intervention.step,
            kind=intervention.kind,
            resource=intervention.resource,
            amount=intervention.amount,
            balance_before=before,
            balance_after=after,
        )
        self._balances[intervention.resource] = after
        self._events.append(event)
        return event

    @property
    def events(self) -> tuple[ScientificEvent, ...]:
        return tuple(self._events)

    @property
    def accounting(self) -> ResourceAccounting:
        return ResourceAccounting.from_events(self.events)
