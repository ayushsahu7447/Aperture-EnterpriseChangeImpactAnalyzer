"""
Audit logging for Aperture — every tool call and write-back action is
recorded to the audit.action_log table in Postgres, providing an
immutable governance trail (required for enterprise trust/compliance).
"""

import json
from aperture.connectors.postgres_connector import get_pool


async def log_action(user_email: str, tool_called: str, parameters: dict,
                       result_summary: str, scope_used: str) -> None:
    pool = await get_pool()
    await pool.execute(
        """
        INSERT INTO audit.action_log
            (user_email, tool_called, parameters, result_summary, scope_used)
        VALUES ($1, $2, $3::jsonb, $4, $5)
        """,
        user_email,
        tool_called,
        json.dumps(parameters, default=str),
        result_summary,
        scope_used,
    )
