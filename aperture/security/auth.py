"""
Lightweight scope-based authorization layer for Aperture connectors.

Simulates enterprise fine-grained access control: each tool call must be
performed on behalf of a requester who has been granted a specific scope.
In production this would be backed by a real OAuth2 token-exchange flow
(see docs/security_model.md) — here we use a simple in-memory scope
registry so the enforcement logic itself is real and testable.
"""

from typing import Dict, List

_USER_SCOPES: Dict[str, List[str]] = {
    "demo.engineer@northstar.com": ["cmdb.read", "lineage.read"],
    "demo.approver@northstar.com": ["cmdb.read", "lineage.read", "change_request.write"],
}


class ScopeError(PermissionError):
    """Raised when a requester lacks the required scope for an operation."""
    pass


def require_scope(user_email: str, required_scope: str) -> None:
    """Raises ScopeError if the given user does not hold the required scope."""
    granted = _USER_SCOPES.get(user_email, [])
    if required_scope not in granted:
        raise ScopeError(
            f"User '{user_email}' lacks required scope '{required_scope}'. "
            f"Granted scopes: {granted or 'none'}"
        )
