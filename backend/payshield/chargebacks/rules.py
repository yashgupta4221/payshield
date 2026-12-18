"""What evidence each kind of dispute needs, and how to judge a case.

Banks group disputes by reason. Each reason needs different proof: for "not
received" you need tracking and delivery confirmation; for "fraud" you need to
show the real cardholder made the payment (OTP passed, device seen before...).
"""
from __future__ import annotations

EVIDENCE_ITEMS = {
    "three_ds": {"label": "3-D Secure / OTP check passed", "type": "bool"},
    "avs_cvv_match": {"label": "Billing address and CVV matched", "type": "bool"},
    "device_seen_before": {"label": "Device used before by this customer without disputes", "type": "bool"},
    "customer_history": {"label": "Customer's previous undisputed orders", "type": "text"},
    "delivery_confirmation": {"label": "Delivery confirmation (date, signature or OTP)", "type": "text"},
    "tracking_number": {"label": "Courier tracking number", "type": "text"},
    "customer_communication": {"label": "Emails or chats with the customer", "type": "text"},
    "product_description": {"label": "Product description shown at the time of sale", "type": "text"},
    "refund_policy": {"label": "Refund policy shown at checkout", "type": "text"},
    "cancellation_policy_accepted": {"label": "Customer accepted the cancellation terms", "type": "bool"},
    "transaction_records": {"label": "Proof the charges were for different orders", "type": "text"},
}

REASONS = {
    "fraud": {"label": "Fraud / unauthorised payment",
              "needs": ["three_ds", "avs_cvv_match", "device_seen_before", "customer_history", "delivery_confirmation"]},
    "not_received": {"label": "Product not received",
                     "needs": ["tracking_number", "delivery_confirmation", "customer_communication"]},
    "not_as_described": {"label": "Not as described",
                         "needs": ["product_description", "customer_communication", "refund_policy"]},
    "duplicate": {"label": "Duplicate charge", "needs": ["transaction_records", "customer_communication"]},
    "cancelled": {"label": "Subscription cancelled",
                  "needs": ["refund_policy", "cancellation_policy_accepted", "customer_communication"]},
}

HANDLING_COST = 300.0   # analyst time to prepare and send a response (INR)


def checklist(reason: str, evidence: dict, file_items: set[str]) -> list[dict]:
    """Each required item, and whether we have it (a typed value OR an uploaded file)."""
    rows = []
    for key in REASONS[reason]["needs"]:
        value = evidence.get(key)
        provided = bool(value) or key in file_items
        rows.append({"item": key, **EVIDENCE_ITEMS[key], "value": value, "provided": provided,
                     "has_file": key in file_items})
    return rows


def completeness(items: list[dict]) -> float:
    return sum(i["provided"] for i in items) / len(items) if items else 0.0


def win_chance(reason: str, complete: float, risk_score: float) -> float:
    """Rule-of-thumb estimate (not a trained model): better evidence -> better odds.

    For fraud disputes, a payment our own model found risky is probably real fraud,
    so the chance of winning drops.
    """
    chance = 0.15 + 0.70 * complete
    if reason == "fraud":
        chance -= 1.5 * risk_score
    return round(min(max(chance, 0.02), 0.90), 3)


def recommendation(amount: float, chance: float) -> dict:
    """Fight only if the expected money back is worth the effort of responding."""
    expected = chance * amount - HANDLING_COST
    fight = expected > 0
    return {
        "action": "fight" if fight else "accept",
        "expected_value": round(expected, 2),
        "why": (f"{chance:.0%} estimated chance x ₹{amount:,.0f} - ₹{HANDLING_COST:,.0f} handling "
                f"= ₹{expected:,.0f} expected {'gain' if fight else 'loss'}"),
    }


def prefill(reason: str, features: dict) -> dict:
    """Fill in what PayShield already knows from the original payment."""
    known = {}
    if reason == "fraud":
        known["device_seen_before"] = not bool(features.get("is_new_device"))
        if features.get("account_age_days", 0) >= 90 and features.get("prior_chargebacks", 0) == 0:
            known["customer_history"] = (f"Account {features['account_age_days']} days old with no previous "
                                         "chargebacks")
        known["avs_cvv_match"] = not bool(features.get("billing_shipping_mismatch"))
    return known
