"""HTTP endpoints for Abuse Rings."""
from fastapi import APIRouter, Depends, HTTPException, Query

from payshield.risk import rings
from payshield.risk.api import scorer_dependency
from payshield.risk.scorer import RiskScorer

router = APIRouter(prefix="/api/rings", tags=["abuse rings"])


@router.get("")
def list_rings(min_customers: int = Query(3, ge=2, le=50), scorer: RiskScorer = Depends(scorer_dependency)):
    """Clusters of payments linked by shared devices, cards or emails."""
    return rings.analyze(scorer, min_customers)


@router.get("/{cluster_id}")
def ring_graph(cluster_id: str, scorer: RiskScorer = Depends(scorer_dependency)):
    """One cluster as a graph (nodes with positions + edges) for drawing."""
    graph = rings.cluster_graph(scorer, cluster_id)
    if graph is None:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")
    return graph


@router.get("/payment/examples")
def neighbourhood_examples(scorer: RiskScorer = Depends(scorer_dependency)):
    """A few payment IDs worth looking up."""
    return rings.neighbourhood_examples(scorer)


@router.get("/payment/{payment_id}")
def payment_neighbourhood(payment_id: str, hops: int = Query(2, ge=1, le=3),
                          scorer: RiskScorer = Depends(scorer_dependency)):
    """Everything linked to ONE payment: its device, card, email and the payments sharing them."""
    result = rings.neighbourhood(scorer, payment_id, hops)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Payment {payment_id} is not in the ring-analysis period")
    return result
