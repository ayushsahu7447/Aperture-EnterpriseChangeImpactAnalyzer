"""
PostgreSQL Connector for Aperture.

Provides federated, server-side-joined access to the CMDB, lineage,
RACI, and historical incident data stored in PostgreSQL. This is the
core "Data Accessibility & Integration" component — it performs joins
and aggregation in SQL itself, so callers (the risk engine / Gemini)
receive one compact, pre-computed payload instead of raw table dumps.
"""

import os
import asyncpg
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

_pool: Optional[asyncpg.Pool] = None


class EntityNotFoundError(Exception):
    """Raised when a named entity cannot be resolved to a configuration item."""
    pass


async def get_pool() -> asyncpg.Pool:
    """Lazily create and reuse a single connection pool for the app lifetime."""
    global _pool
    if _pool is None:
        conn_string = os.getenv("POSTGRES_CONNECTION_STRING")
        if not conn_string:
            raise RuntimeError("POSTGRES_CONNECTION_STRING is not set in environment")
        _pool = await asyncpg.create_pool(
            dsn=conn_string,
            min_size=1,
            max_size=5,
            command_timeout=10,
        )
    return _pool


async def resolve_ci_id(entity_name: str) -> str:
    """Resolve a human-readable entity name (e.g. 'customers_table') to its ci_id."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """
        SELECT ci_id FROM cmdb.configuration_items
        WHERE name ILIKE $1
        LIMIT 1
        """,
        entity_name,
    )
    if row is None:
        raise EntityNotFoundError(f"No configuration item found matching '{entity_name}'")
    return str(row["ci_id"])


async def get_impact_context(entity_name: str, max_depth: int = 4) -> dict:
    """
    THE FEDERATED QUERY — this is the core efficiency win.

    Instead of exposing separate get_relationships(), get_owners(), and
    get_incident_history() tools that Gemini would have to call individually
    and stitch together itself, this single function performs the join and
    aggregation server-side in one SQL round trip, and returns a compact,
    ranked, ready-to-use payload.
    """
    pool = await get_pool()

    root_ci_id = await resolve_ci_id(entity_name)

    root_row = await pool.fetchrow(
        """
        SELECT ci.ci_id, ci.name, ci.ci_type, ci.criticality_tier,
               ci.business_service, t.team_name AS owner_team
        FROM cmdb.configuration_items ci
        LEFT JOIN org.teams t ON t.team_id = ci.owner_team_id
        WHERE ci.ci_id = $1
        """,
        root_ci_id,
    )

    rows = await pool.fetch(
        """
        WITH blast AS (
            SELECT * FROM cmdb.get_blast_radius($1::uuid, $2::int)
        ),
        incident_counts AS (
            SELECT ci_id,
                   COUNT(*) AS incident_count,
                   MAX(severity) AS worst_severity
            FROM ops.incidents
            GROUP BY ci_id
        )
        SELECT
            ci.ci_id,
            ci.name,
            ci.ci_type,
            ci.criticality_tier,
            b.depth,
            t.team_name AS owner_team,
            COALESCE(ic.incident_count, 0) AS historical_incident_count,
            ic.worst_severity
        FROM blast b
        JOIN cmdb.configuration_items ci ON ci.ci_id = b.ci_id
        LEFT JOIN org.teams t ON t.team_id = ci.owner_team_id
        LEFT JOIN incident_counts ic ON ic.ci_id = ci.ci_id
        ORDER BY b.depth ASC, ci.criticality_tier ASC
        """,
        root_ci_id,
        max_depth,
    )

    affected_nodes = [dict(r) for r in rows]
    for node in affected_nodes:
        node["ci_id"] = str(node["ci_id"])

    return {
        "root": dict(root_row) if root_row else None,
        "affected_nodes": affected_nodes,
        "total_nodes_found": len(affected_nodes),
    }


async def get_accountable_owner(ci_id: str) -> Optional[dict]:
    """Fetch the accountable team + a contact employee for a given CI (used for write-back notifications)."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """
        SELECT t.team_name, e.name AS contact_name, e.email AS contact_email
        FROM org.raci_matrix r
        JOIN org.teams t ON t.team_id = r.team_id
        LEFT JOIN org.employees e ON e.team_id = t.team_id
        WHERE r.ci_id = $1 AND r.raci_role = 'Accountable'
        LIMIT 1
        """,
        ci_id,
    )
    return dict(row) if row else None


async def close_pool():
    """Gracefully close the connection pool (call on app shutdown)."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def get_edges_for_visualization(ci_ids: list) -> list:
    """Fetch all dependency edges between a given set of CI IDs for graph rendering."""
    pool = await get_pool()
    rows = await pool.fetch(
        """
        SELECT parent_ci_id, child_ci_id, relationship_type
        FROM cmdb.ci_relationships
        WHERE parent_ci_id = ANY($1::uuid[])
          AND child_ci_id = ANY($1::uuid[])
        """,
        ci_ids,
    )
    return [
        {
            "parent_ci_id": str(r["parent_ci_id"]),
            "child_ci_id": str(r["child_ci_id"]),
            "relationship_type": r["relationship_type"],
        }
        for r in rows
    ]


if __name__ == "__main__":
    import asyncio
    import json

    async def _test():
        result = await get_impact_context("customers_table", max_depth=4)
        print(json.dumps(result, indent=2, default=str))
        owner = await get_accountable_owner(result["root"]["ci_id"])
        print("Accountable owner:", owner)
        await close_pool()

    asyncio.run(_test())
