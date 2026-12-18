"""Turn a fraud *score* into a business *decision*, and measure it in rupees.

A model only says "this payment is 73% likely to be fraud". The merchant must
decide what to DO:

    score <  review_threshold                     -> APPROVE
    review_threshold <= score < block_threshold   -> REVIEW (a human analyst checks)
    score >= block_threshold                      -> BLOCK

Every outcome has a cost. We pick the two thresholds that make the TOTAL cost
smallest - not the ones with the best accuracy.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from payshield.core.config_files import load

APPROVE, REVIEW, BLOCK = "APPROVE", "REVIEW", "BLOCK"


_FRAUD = load("cost_assumptions")["fraud"]
_THRESHOLDS = load("training")["fraud_model"]["thresholds"]

@dataclass(frozen=True)
class CostAssumptions:
    """What each kind of mistake costs the merchant (INR). Defaults: config/cost_assumptions.yaml."""
    margin_rate: float = float(_FRAUD["margin_rate"])                  # profit lost when a GOOD payment is blocked
    chargeback_fee: float = float(_FRAUD["chargeback_fee"])            # bank fee on every approved fraud
    review_cost: float = float(_FRAUD["review_cost"])                  # analyst time per manual review
    review_catch_rate: float = float(_FRAUD["review_catch_rate"])      # share of reviewed fraud analysts stop
    review_dropout_rate: float = float(_FRAUD["review_dropout_rate"])  # good customers who give up while waiting

    def to_dict(self) -> dict:
        return asdict(self)


def decide(scores: np.ndarray, review_threshold: float, block_threshold: float) -> np.ndarray:
    if not 0 <= review_threshold < block_threshold <= 1:
        raise ValueError("need 0 <= review_threshold < block_threshold <= 1")
    decisions = np.full(len(scores), APPROVE, dtype=object)
    decisions[scores >= review_threshold] = REVIEW
    decisions[scores >= block_threshold] = BLOCK
    return decisions


def cost_breakdown(labels: np.ndarray, amounts: np.ndarray, decisions: np.ndarray,
                   a: CostAssumptions = CostAssumptions()) -> dict:
    """Rupee cost of a set of decisions, split by where the money goes."""
    fraud, good = labels == 1, labels == 0
    approved, reviewed, blocked = decisions == APPROVE, decisions == REVIEW, decisions == BLOCK

    fraud_loss_approved = float((amounts[fraud & approved] + a.chargeback_fee).sum())
    fraud_loss_reviewed = float(((1 - a.review_catch_rate) * (amounts[fraud & reviewed] + a.chargeback_fee)).sum())
    false_decline_cost = float((a.margin_rate * amounts[good & blocked]).sum())
    review_dropout_cost = float((a.review_dropout_rate * a.margin_rate * amounts[good & reviewed]).sum())
    review_cost = float(a.review_cost * reviewed.sum())
    total = fraud_loss_approved + fraud_loss_reviewed + false_decline_cost + review_dropout_cost + review_cost

    n, n_fraud = len(labels), int(fraud.sum())
    return {
        "total_cost": round(total, 2),
        "fraud_loss": round(fraud_loss_approved + fraud_loss_reviewed, 2),
        "false_decline_cost": round(false_decline_cost, 2),
        "review_cost": round(review_cost + review_dropout_cost, 2),
        "approve_rate": round(float(approved.mean()), 4),
        "review_rate": round(float(reviewed.mean()), 4),
        "block_rate": round(float(blocked.mean()), 4),
        "fraud_caught_rate": round(float((fraud & ~approved).sum() / max(n_fraud, 1)), 4),
        "fraud_amount_caught_rate": round(float(amounts[fraud & ~approved].sum() / max(amounts[fraud].sum(), 1)), 4),
        "block_precision": round(float((fraud & blocked).sum() / max(blocked.sum(), 1)), 4),
        "good_customers_blocked": int((good & blocked).sum()),
        "payments": n,
    }


def search_thresholds(labels: np.ndarray, amounts: np.ndarray, scores: np.ndarray,
                      a: CostAssumptions = CostAssumptions(),
                      max_review_rate: float | None = _THRESHOLDS["max_review_rate"],
                      step: float = _THRESHOLDS["step"]) -> tuple[dict, list[dict]]:
    """Try every (review, block) pair on a grid and return the cheapest one.

    `max_review_rate` models analyst capacity: e.g. the team can only check 5%
    of payments, so configurations needing more reviews are not allowed.
    """
    grid = np.round(np.arange(step, 1.0, step), 4)
    rows = []
    for r in grid:
        for b in grid[grid > r]:
            result = cost_breakdown(labels, amounts, decide(scores, r, b), a)
            if max_review_rate is not None and result["review_rate"] > max_review_rate:
                continue
            rows.append({"review_threshold": float(r), "block_threshold": float(b), **result})
    if not rows:
        raise ValueError("no threshold pair fits the review capacity")
    best = min(rows, key=lambda row: (row["total_cost"], row["review_rate"]))
    return best, rows


def baseline_policies(labels: np.ndarray, amounts: np.ndarray, scores: np.ndarray,
                      a: CostAssumptions = CostAssumptions()) -> dict:
    """Simple policies to compare against."""
    n = len(scores)
    return {
        "approve_everything": cost_breakdown(labels, amounts, np.full(n, APPROVE, dtype=object), a),
        "block_if_score_over_0.5": cost_breakdown(labels, amounts, decide(scores, 0.5, 0.5 + 1e-9), a),
    }
