"""
Risk Engine for Aperture.

Fuses the Postgres federated graph query with a live ServiceNow
cross-validation check, computes a weighted, hop-decayed risk score,
and returns one compact, evidence-cited report. This is the single
function that gets exposed to Gemini as a tool — all the "intelligence"
happens here, server-side, before Gemini ever sees the data.
"""

from typing import Optional

from aperture.connectors.postgres_connector import get_impact_context
from aperture.connectors.servicenow_connector import get_ci_live_status
from aperture.core.evidence import build_evidence_trail

_TIER_WEIGHTS = {1: 1.0, 2: 0.6, 3: 0.3}


def _hop_decay(depth: int, factor: float = 0.85) -> float:
    return factor ** max(depth - 1, 0)


def _node_risk_score(tier: int, incident_count: int, depth: int) -> float:
    tier_weight = _TIER_WEIGHTS.get(tier, 0.3)
    incident_bonus = min(incident_count * 0.15, 0.5)
    base = tier_weight + incident_bonus
    decayed = base * _hop_decay(depth)
    normalized = min(decayed, 1.5) / 1.5 * 100
    return round(normalized, 1)


def _parse_criticality_label(label: Optional[str]) -> Optional[int]:
    if not label:
        return None
    try:
        return int(label.strip()[0])
    except (ValueError, IndexError):
        return None


async def analyze_change_impact(entity_name: str, user_email: str, max_depth: int = 4) -> dict:
    pg_context = await get_impact_context(entity_name, max_depth)
    root = pg_context["root"]

    live_status = await get_ci_live_status(entity_name, user_email)

    cross_validated = False
    confidence_adjustment = 0.0

    if live_status.get("found"):
        sn_tier = _parse_criticality_label(live_status.get("business_criticality"))
        if sn_tier == root["criticality_tier"]:
            cross_validated = True
            confidence_adjustment += 0.05
        else:
            confidence_adjustment -= 0.15
    else:
        confidence_adjustment -= 0.20

    scored_nodes = []
    for node in pg_context["affected_nodes"]:
        score = _node_risk_score(node["criticality_tier"], node["historical_incident_count"], node["depth"])
        scored_nodes.append({**node, "node_risk_score": score})

    scored_nodes.sort(key=lambda n: n["node_risk_score"], reverse=True)

    if scored_nodes:
        top_score = scored_nodes[0]["node_risk_score"]
        avg_score = sum(n["node_risk_score"] for n in scored_nodes) / len(scored_nodes)
        aggregate_risk_score = round(top_score * 0.7 + avg_score * 0.3, 1)
    else:
        aggregate_risk_score = 0.0

    base_confidence = 0.85
    confidence = max(0.0, min(1.0, base_confidence + confidence_adjustment))

    evidence = build_evidence_trail(root, live_status, scored_nodes)

    return {
        "entity_analyzed": entity_name,
        "root": {**root, "ci_id": str(root["ci_id"])},
        "risk_score": aggregate_risk_score,
        "confidence": round(confidence, 2),
        "cross_validated_with_servicenow": cross_validated,
        "affected_nodes": scored_nodes,
        "top_impacts": scored_nodes[:5],
        "total_affected_nodes": len(scored_nodes),
        "evidence": evidence,
    }


if __name__ == "__main__":
    import asyncio
    import json

    async def _test():
        report = await analyze_change_impact("customers_table", "demo.engineer@northstar.com", max_depth=4)
        print(json.dumps(report, indent=2, default=str))

    asyncio.run(_test())
