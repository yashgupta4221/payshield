"""Merchant rules engine.

Rules live in a YAML file so the business can change them without touching code.
The model gives a probability; rules encode hard business knowledge ("never
accept a customer with 2+ chargebacks"). A rule can only ESCALATE a decision.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DECISION_ORDER = {"APPROVE": 0, "REVIEW": 1, "BLOCK": 2}

OPERATORS = {
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
    "eq": lambda a, b: a == b,
    "in": lambda a, b: a in b,
}


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    action: str
    reason: str
    conditions: tuple[dict, ...]

    def matches(self, payment: dict[str, Any]) -> bool:
        return all(OPERATORS[c["op"]](payment[c["field"]], c["value"]) for c in self.conditions)


def load_rules(path: str | Path) -> list[Rule]:
    data = yaml.safe_load(Path(path).read_text()) or {}
    rules = []
    for raw in data.get("rules", []):
        if raw["action"] not in ("REVIEW", "BLOCK"):
            raise ValueError(f"Rule {raw['id']}: action must be REVIEW or BLOCK")
        for c in raw["conditions"]:
            if c["op"] not in OPERATORS:
                raise ValueError(f"Rule {raw['id']}: unknown operator {c['op']!r}")
        rules.append(Rule(raw["id"], raw["name"], raw["action"], raw["reason"], tuple(raw["conditions"])))
    return rules


def fired_rules(payment: dict[str, Any], rules: list[Rule]) -> list[Rule]:
    return [rule for rule in rules if rule.matches(payment)]


def strictest(*decisions: str) -> str:
    """APPROVE < REVIEW < BLOCK: return the strictest decision."""
    return max(decisions, key=DECISION_ORDER.__getitem__)
