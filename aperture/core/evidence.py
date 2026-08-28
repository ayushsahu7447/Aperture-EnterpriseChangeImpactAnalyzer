"""
Evidence assembly for Aperture's risk reports.

Builds a human-readable, source-cited evidence trail so that every claim
in a risk report can be traced back to the specific system and record it
came from — this is what makes the output auditable rather than an
opaque LLM guess.
"""

from typing import List


def build_evidence_trail(root: dict, live_status: dict, scored_nodes: List[dict]) -> List[str]:
    trail = []

    trail.append(
        f"[Postgres CMDB] '{root['name']}' is a Tier {root['criticality_tier']} "
        f"{root['ci_type']} owned by {root.get('owner_team', 'Unknown Team')}, "
        f"part of business service '{root.get('business_service', 'N/A')}'."
    )

    if live_status.get("found"):
        trail.append(
            f"[ServiceNow live check] Confirmed record exists (sys_id={live_status['sys_id']}), "
            f"business_criticality='{live_status.get('business_criticality')}', "
            f"last updated {live_status.get('sys_updated_on')}."
        )
    else:
        trail.append(
            "[ServiceNow live check] WARNING: No matching record found in ServiceNow — "
            "possible data drift between systems of record."
        )

    for node in scored_nodes[:5]:
        incident_note = (
            f", {node['historical_incident_count']} historical incident(s) "
            f"(worst: {node['worst_severity']})"
            if node["historical_incident_count"] > 0 else ""
        )
        trail.append(
            f"[Postgres lineage/CMDB] '{node['name']}' (Tier {node['criticality_tier']}, "
            f"{node['depth']} hop(s) away, owned by {node.get('owner_team', 'Unknown Team')}) "
            f"— risk score {node['node_risk_score']}{incident_note}."
        )

    return trail
