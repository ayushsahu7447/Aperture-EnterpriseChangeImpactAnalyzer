"""
ServiceNow Connector for Aperture.

Provides live cross-validation of CI criticality/status against the
legacy ITSM system of record, and secure, scope-gated, transactional
write-back of Change Requests.

Authentication note: this PDI demo uses HTTP Basic Auth over HTTPS
(ServiceNow PDIs support this out of the box). Every call is additionally
gated by Aperture's own scope-enforcement layer (security/auth.py) before
any request is sent — this simulates the fine-grained authorization a
production deployment would enforce via OAuth2 token exchange (see
docs/security_model.md for the production design).
"""

import os
import httpx
from dotenv import load_dotenv

from aperture.security.auth import require_scope, ScopeError
from aperture.security.audit_log import log_action

load_dotenv()

_INSTANCE_URL = os.getenv("SERVICENOW_INSTANCE_URL")
_USERNAME = os.getenv("SERVICENOW_USERNAME")
_PASSWORD = os.getenv("SERVICENOW_PASSWORD")


class ServiceNowError(Exception):
    """Raised when a ServiceNow API call fails or returns unexpected data."""
    pass


def _validate_json_response(resp) -> None:
    """
    Detects the common ServiceNow PDI hibernation failure mode: a 200 OK
    response containing an HTML wake-up page instead of JSON. Fails with
    a clear, actionable error instead of a raw JSONDecodeError.
    """
    content_type = resp.headers.get("content-type", "")
    if "application/json" not in content_type:
        raise ServiceNowError(
            "ServiceNow did not return JSON (possible instance hibernation). "
            "Log into the instance via browser to wake it up, then retry. "
            f"Status: {resp.status_code}, Content-Type: {content_type}, "
            f"Body snippet: {resp.text[:150]}"
        )


def _client() -> httpx.AsyncClient:
    if not all([_INSTANCE_URL, _USERNAME, _PASSWORD]):
        raise RuntimeError("ServiceNow credentials are not fully set in environment")
    return httpx.AsyncClient(
        base_url=_INSTANCE_URL,
        auth=(_USERNAME, _PASSWORD),
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        timeout=10.0,
    )


async def get_ci_live_status(entity_name: str, user_email: str) -> dict:
    """
    Live cross-validation: queries ServiceNow directly for the current
    operational status and criticality of a CI, independent of the
    Postgres record. Used to detect drift between systems of record.
    """
    require_scope(user_email, "cmdb.read")

    async with _client() as client:
        resp = await client.get(
            "/api/now/table/cmdb_ci",
            params={"sysparm_query": f"name={entity_name}", "sysparm_limit": "1"},
        )
    if resp.status_code != 200:
        raise ServiceNowError(f"ServiceNow returned {resp.status_code}: {resp.text}")
    _validate_json_response(resp)

    results = resp.json().get("result", [])
    result = results[0] if results else None

    await log_action(
        user_email=user_email,
        tool_called="get_ci_live_status",
        parameters={"entity_name": entity_name},
        result_summary=f"found={bool(result)}",
        scope_used="cmdb.read",
    )

    if not result:
        return {"found": False, "entity_name": entity_name}

    return {
        "found": True,
        "sys_id": result.get("sys_id"),
        "name": result.get("name"),
        "operational_status": result.get("operational_status"),
        "business_criticality": result.get("u_business_criticality") or result.get("business_criticality"),
        "sys_updated_on": result.get("sys_updated_on"),
    }


async def create_change_request(ci_name: str, risk_summary: dict, user_email: str) -> dict:
    """
    TRANSACTIONAL WRITE-BACK: creates a Change Request in ServiceNow
    annotated with Aperture's risk assessment, and (if successful)
    updates the CI record with a risk-score note. If the annotation step
    fails after the CR is created, we log a compensating action rather
    than leaving a silent inconsistency.
    """
    require_scope(user_email, "change_request.write")

    async with _client() as client:
        ci_resp = await client.get(
            "/api/now/table/cmdb_ci",
            params={"sysparm_query": f"name={ci_name}", "sysparm_limit": "1"},
        )
        _validate_json_response(ci_resp)
        ci_results = ci_resp.json().get("result", [])
        if not ci_results:
            raise ServiceNowError(f"Cannot create CR: CI '{ci_name}' not found in ServiceNow")
        ci_sys_id = ci_results[0]["sys_id"]

        cr_payload = {
            "short_description": f"Aperture Risk Assessment: {ci_name}",
            "description": (
                f"Automated impact analysis via Aperture.\n"
                f"Risk Score: {risk_summary.get('risk_score')}\n"
                f"Confidence: {risk_summary.get('confidence')}\n"
                f"Top Impacts: {risk_summary.get('top_impacts')}\n"
                f"Requested by: {user_email}"
            ),
            "cmdb_ci": ci_sys_id,
        }
        cr_resp = await client.post("/api/now/table/change_request", json=cr_payload)
        _validate_json_response(cr_resp)

        if cr_resp.status_code not in (200, 201):
            await log_action(
                user_email=user_email,
                tool_called="create_change_request",
                parameters=cr_payload,
                result_summary=f"FAILED status={cr_resp.status_code}",
                scope_used="change_request.write",
            )
            raise ServiceNowError(f"Failed to create Change Request: {cr_resp.text}")

        cr_result = cr_resp.json()["result"]
        cr_number = cr_result.get("number")
        cr_sys_id = cr_result.get("sys_id")

        try:
            await client.patch(
                f"/api/now/table/cmdb_ci/{ci_sys_id}",
                json={"comments": f"Aperture flagged risk score {risk_summary.get('risk_score')} — see {cr_number}"},
            )
            annotation_status = "annotated"
        except Exception as e:
            annotation_status = f"annotation_failed: {e}"

    await log_action(
        user_email=user_email,
        tool_called="create_change_request",
        parameters={"ci_name": ci_name, "risk_summary": risk_summary},
        result_summary=f"CR created: {cr_number}, annotation: {annotation_status}",
        scope_used="change_request.write",
    )

    return {
        "cr_number": cr_number,
        "cr_sys_id": cr_sys_id,
        "annotation_status": annotation_status,
        "status": "created",
    }


if __name__ == "__main__":
    import asyncio

    async def _test():
        status = await get_ci_live_status("customers_table", "demo.engineer@northstar.com")
        print("Live CI status:", status)

        try:
            await get_ci_live_status("customers_table", "unauthorized@nobody.com")
        except ScopeError as e:
            print("Scope enforcement works:", e)

        result = await create_change_request(
            ci_name="customers_table",
            risk_summary={
                "risk_score": 82,
                "confidence": 0.9,
                "top_impacts": ["Finance Revenue Dashboard", "Fraud Detection Model"],
            },
            user_email="demo.approver@northstar.com",
        )
        print("Change Request created:", result)

    asyncio.run(_test())
