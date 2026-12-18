"""Abuse Rings: find groups of accounts that are secretly linked.

One fraudster usually runs MANY fake accounts. Each account looks harmless on its
own, but they reuse the same few devices, cards and email inboxes. If we draw a
graph where payments are connected to the device / card / email they used, those
accounts fall into one connected cluster - a ring.

    payment ── device_A ── payment ── card_X ── payment ── email_Q ...

Steps:
  1. give every payment its identity details (device, card, email)
  2. build the graph with NetworkX: payment nodes + identity nodes
  3. connected components = clusters of linked payments
  4. keep clusters with several DIFFERENT customers (one person's own payments are not a ring)
  5. judge each cluster: cards/emails shared across people or many high-risk payments
     -> likely ring; only a shared device with low risk -> probably a family laptop
"""
from __future__ import annotations

import hashlib
from functools import lru_cache

import networkx as nx
import numpy as np
import pandas as pd

from payshield.risk.pulse import score_frame
from payshield.risk.scorer import RiskScorer
from payshield.risk.synthetic import FEATURES, generate_payments, split_by_time

IDENTITY_TYPES = ("device", "card", "email")


def attach_identities(df: pd.DataFrame, seed: int = 17, ring_share: float = 0.7) -> pd.DataFrame:
    """Add device_id, card_id and email to synthetic payments.

    * normal customers: their own device/card/email; a few share a device with
      someone else (family laptop) - innocent links that must NOT be called rings
    * ~70% of fraud payments belong to rings (about 13 payments per ring): many fake
      customer accounts drawing from a small pool of devices, cards and emails
    """
    rng = np.random.default_rng(seed)
    df = df.copy().reset_index(drop=True)
    customers = df.customer_id.unique()
    shared_with = {c: customers[rng.integers(len(customers))] for c in customers if rng.random() < 0.03}
    df["device_id"] = ["dev_" + shared_with.get(c, c)[5:] for c in df.customer_id]
    df["card_id"] = ["card_" + c[5:] + ("b" if rng.random() < 0.2 else "") for c in df.customer_id]
    df["email"] = [c + "@mail.in" for c in df.customer_id]

    fraud_rows = np.flatnonzero(df.is_fraud.values == 1)
    in_ring = fraud_rows[rng.random(len(fraud_rows)) < ring_share]
    n_rings = max(2, len(in_ring) // 13)
    ring_of = rng.integers(0, n_rings, len(in_ring))
    for row, r in zip(in_ring, ring_of):
        df.at[row, "customer_id"] = f"cust_r{r:02d}_{rng.integers(0, 12):02d}"   # one of the ring's fake accounts
        df.at[row, "device_id"] = f"dev_r{r:02d}_{rng.integers(0, 2)}"          # 2 devices per ring
        df.at[row, "card_id"] = f"card_r{r:02d}_{rng.integers(0, 3)}"           # 3 cards per ring
        df.at[row, "email"] = f"r{r:02d}_{rng.integers(0, 2)}@tempmail.xyz"     # 2 inboxes per ring
    return df


def build_graph(df: pd.DataFrame) -> nx.Graph:
    """Bipartite graph: payment nodes connected to the identity nodes they used."""
    g = nx.Graph()
    for row in df.itertuples(index=False):
        p = f"pay:{row.payment_id}"
        g.add_node(p, kind="payment", customer=row.customer_id, amount=float(row.amount),
                   risk=float(row.risk_score), fraud=int(getattr(row, "is_fraud", -1)))
        for kind in IDENTITY_TYPES:
            value = getattr(row, "email" if kind == "email" else f"{kind}_id")
            g.add_edge(p, f"{kind}:{value}")
            g.nodes[f"{kind}:{value}"]["kind"] = kind
    return g


def _cluster_id(payment_nodes: list[str]) -> str:
    return "ring_" + hashlib.sha1(",".join(sorted(payment_nodes)).encode()).hexdigest()[:8]


def summarize(g: nx.Graph, review_threshold: float, min_customers: int = 3) -> list[dict]:
    clusters = []
    for nodes in nx.connected_components(g):
        payments = [n for n in nodes if g.nodes[n]["kind"] == "payment"]
        customers = {g.nodes[p]["customer"] for p in payments}
        if len(customers) < min_customers:
            continue
        risks = np.array([g.nodes[p]["risk"] for p in payments])
        fraud = [g.nodes[p]["fraud"] for p in payments]
        # identity values used by 2+ different customers = the "glue" holding the ring together
        shared = {kind: 0 for kind in IDENTITY_TYPES}
        for n in nodes:
            kind = g.nodes[n]["kind"]
            if kind != "payment" and len({g.nodes[p]["customer"] for p in g.neighbors(n)}) > 1:
                shared[kind] += 1
        high_risk_share = float((risks >= review_threshold).mean())
        # Families share a laptop, but rarely share CARDS or EMAIL inboxes across different people.
        # Strong glue (shared card/email) or many high-risk payments -> likely a ring.
        strong_glue = shared["card"] + shared["email"] > 0
        likely_ring = strong_glue or high_risk_share >= 0.4
        missed = [p for p in payments if g.nodes[p]["fraud"] == 1 and g.nodes[p]["risk"] < review_threshold]
        clusters.append({
            "cluster_id": _cluster_id(payments),
            "customers": len(customers),
            "payments": len(payments),
            "amount": round(sum(g.nodes[p]["amount"] for p in payments), 2),
            "avg_risk": round(float(risks.mean()), 4),
            "high_risk_share": round(high_risk_share, 4),
            "shared_devices": shared["device"], "shared_cards": shared["card"], "shared_emails": shared["email"],
            "verdict": "likely fraud ring" if likely_ring else "probably benign (e.g. shared family device)",
            "known_fraud": sum(1 for f in fraud if f == 1) if fraud and fraud[0] != -1 else None,
            "fraud_missed_by_model": len(missed),
        })
    return sorted(clusters, key=lambda c: (c["verdict"] != "likely fraud ring", -c["avg_risk"] * c["customers"]))


@lru_cache(maxsize=2)
def _test_period(n_total: int) -> pd.DataFrame:
    _, _, test = split_by_time(generate_payments(n=n_total, seed=7))
    return attach_identities(test[["payment_id", "created_at", "customer_id", "is_fraud", *FEATURES]])


def scored_test_period(scorer: RiskScorer) -> pd.DataFrame:
    df = _test_period(sum(scorer.metadata["rows"].values()))
    return df.assign(risk_score=score_frame(scorer, df))


def analyze(scorer: RiskScorer, min_customers: int = 3) -> dict:
    df = scored_test_period(scorer)
    g = build_graph(df)
    clusters = summarize(g, scorer.review_threshold, min_customers)
    rings = [c for c in clusters if c["verdict"] == "likely fraud ring"]
    return {
        "source": "test split replay with device / card / email links",
        "payments": len(df),
        "clusters": clusters,
        "summary": {
            "clusters_found": len(clusters),
            "likely_rings": len(rings),
            "payments_in_rings": sum(c["payments"] for c in rings),
            "amount_in_rings": round(sum(c["amount"] for c in rings), 2),
            "fraud_missed_by_model_but_in_rings": sum(c["fraud_missed_by_model"] for c in rings),
        },
    }


def cluster_graph(scorer: RiskScorer, cluster_id: str, max_nodes: int = 160) -> dict | None:
    """Nodes with x/y positions + edges, ready to draw."""
    df = scored_test_period(scorer)
    g = build_graph(df)
    for nodes in nx.connected_components(g):
        payments = [n for n in nodes if g.nodes[n]["kind"] == "payment"]
        if _cluster_id(payments) != cluster_id:
            continue
        sub = g.subgraph(sorted(nodes)[:max_nodes])
        pos = nx.spring_layout(sub, seed=4, k=0.35)
        out_nodes = []
        for n in sub.nodes:
            data = sub.nodes[n]
            out_nodes.append({
                "id": n, "kind": data["kind"], "label": n.split(":", 1)[1],
                "x": round(float(pos[n][0]), 4), "y": round(float(pos[n][1]), 4),
                **({"risk": round(data["risk"], 4), "customer": data["customer"], "amount": data["amount"]}
                   if data["kind"] == "payment" else {}),
            })
        return {"cluster_id": cluster_id, "nodes": out_nodes,
                "edges": [{"source": a, "target": b} for a, b in sub.edges],
                "truncated": len(nodes) > max_nodes}
    return None


# ---------------------------------------------------------------------------
# Neighbourhood of ONE payment: everything linked to it within a few hops
# ---------------------------------------------------------------------------
def _payment_cluster(g: nx.Graph, node: str, review_threshold: float) -> dict | None:
    nodes = nx.node_connected_component(g, node)
    sub = g.subgraph(nodes)
    for c in summarize(sub, review_threshold, min_customers=1):
        return c
    return None


def neighbourhood(scorer: RiskScorer, payment_id: str, hops: int = 2, max_nodes: int = 120) -> dict | None:
    """The payment, its device/card/email, and the other payments that share them.

    hops = how many 'payment -> identity -> payment' steps to follow (1 = direct links only).
    """
    df = scored_test_period(scorer)
    g = build_graph(df)
    start = f"pay:{payment_id}"
    if start not in g:
        return None
    dist = nx.single_source_shortest_path_length(g, start, cutoff=2 * hops)
    keep = sorted(dist, key=lambda n: (dist[n], n))[:max_nodes]          # nearest first
    sub = g.subgraph(keep)
    pos = nx.spring_layout(sub, seed=4, k=0.45)
    me = g.nodes[start]
    nodes, linked_payments, identities = [], [], []
    for n in sub.nodes:
        data = sub.nodes[n]
        node = {"id": n, "kind": data["kind"], "label": n.split(":", 1)[1], "hops": dist[n] // 2,
                "x": round(float(pos[n][0]), 4), "y": round(float(pos[n][1]), 4), "is_start": n == start}
        if data["kind"] == "payment":
            node.update(risk=round(data["risk"], 4), customer=data["customer"], amount=data["amount"])
            if n != start:
                linked_payments.append(node)
        else:
            users = {g.nodes[p]["customer"] for p in g.neighbors(n)}
            node.update(customers=len(users), payments=g.degree(n))
            identities.append(node)
        nodes.append(node)
    other_customers = {p["customer"] for p in linked_payments} - {me["customer"]}
    cluster = _payment_cluster(g, start, scorer.review_threshold)
    risks = [p["risk"] for p in linked_payments]
    return {
        "payment": {"id": payment_id, "customer": me["customer"], "amount": me["amount"],
                    "risk": round(me["risk"], 4), "is_fraud": me["fraud"]},
        "hops": hops,
        "summary": {
            "linked_payments": len(linked_payments),
            "other_customers": len(other_customers),
            "shared_identities": sum(1 for i in identities if i["customers"] > 1),
            "linked_high_risk": sum(1 for r in risks if r >= scorer.review_threshold),
            "linked_amount": round(sum(p["amount"] for p in linked_payments), 2),
            "max_linked_risk": round(max(risks), 4) if risks else None,
        },
        "cluster": {"cluster_id": cluster["cluster_id"], "verdict": cluster["verdict"], "customers": cluster["customers"]}
                   if cluster and cluster["customers"] >= 3 else None,
        "identities": sorted([{k: i[k] for k in ("kind", "label", "customers", "payments", "hops")} for i in identities],
                             key=lambda i: (i["hops"], -i["customers"])),
        "nodes": nodes,
        "edges": [{"source": a, "target": b} for a, b in sub.edges],
        "truncated": len(dist) > max_nodes,
    }


def neighbourhood_examples(scorer: RiskScorer) -> list[dict]:
    """A few payment IDs worth looking up: inside a ring, in a benign cluster, and a normal one."""
    df = scored_test_period(scorer)
    g = build_graph(df)
    clusters = summarize(g, scorer.review_threshold)
    ring = next((c for c in clusters if c["verdict"].startswith("likely") and c["fraud_missed_by_model"] > 0), None)
    benign = next((c for c in clusters if not c["verdict"].startswith("likely")), None)
    found = {}
    for nodes in nx.connected_components(g):
        payments = sorted(n for n in nodes if g.nodes[n]["kind"] == "payment")
        cid = _cluster_id(payments)
        if ring and cid == ring["cluster_id"]:
            missed = [p for p in payments if g.nodes[p]["fraud"] == 1 and g.nodes[p]["risk"] < scorer.review_threshold]
            found["ring"] = {"label": "Fraud the model missed, inside a ring", "payment_id": (missed or payments)[0][4:]}
        elif benign and cid == benign["cluster_id"]:
            found["benign"] = {"label": "Shared family device (benign)", "payment_id": payments[0][4:]}
    normal = df[(df.is_fraud == 0) & (df.risk_score < scorer.review_threshold)].iloc[0]
    found["normal"] = {"label": "Ordinary customer", "payment_id": normal.payment_id}
    return [found[k] for k in ("ring", "benign", "normal") if k in found]
