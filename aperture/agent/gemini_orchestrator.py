"""
Gemini Orchestrator for Aperture — google-genai SDK (v2).

Wraps the federated analyze_change_impact() risk engine as a Gemini
function-calling tool. Enforces a strict system instruction: Gemini must
call the tool before making any impact claim, must never fabricate data,
and must always surface the evidence trail and confidence level to the
user. Write-back actions are intentionally NOT exposed as a tool here —
those require explicit human approval via the UI, not autonomous LLM action.
"""

import os
import asyncio
from google import genai
from google.genai import types
from dotenv import load_dotenv

from aperture.core.risk_engine import analyze_change_impact

load_dotenv()

_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
_MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

SYSTEM_INSTRUCTION = """
You are Aperture, an enterprise change-impact analysis assistant used by
engineers before making risky changes to shared systems.

STRICT RULES:
1. You must ALWAYS call the analyze_change_impact tool before making any
   claim about downstream impact. Never guess or rely on prior knowledge.
2. Never fabricate systems, teams, owners, or risk scores that were not
   present in the tool response.
3. Always present the risk score, confidence level, and top impacted
   systems with their owning teams.
4. Always include the evidence trail from the tool response so the user
   can verify every claim against its source system.
5. If confidence is below 0.6, explicitly warn the user that this
   analysis has reduced confidence and recommend manual verification
   before proceeding.
6. If the tool returns an error (e.g. entity not found), tell the user
   plainly rather than guessing what the entity might be.
"""

_ANALYZE_DECLARATION = types.FunctionDeclaration(
    name="analyze_change_impact",
    description=(
        "Performs a federated, evidence-based analysis of what downstream "
        "systems, dashboards, ML models, and teams would be impacted by "
        "changing a given database table, column, or application. Returns "
        "a risk score (0-100), a confidence level, cross-validation status "
        "against the live CMDB (ServiceNow), and a cited evidence trail."
    ),
    parameters={
        "type": "object",
        "properties": {
            "entity_name": {
                "type": "string",
                "description": "The exact name of the entity being changed, e.g. 'customers_table'.",
            },
            "max_depth": {
                "type": "integer",
                "description": "How many hops of dependency traversal to analyze. Default 4.",
            },
        },
        "required": ["entity_name"],
    },
)

_TOOL = types.Tool(function_declarations=[_ANALYZE_DECLARATION])


async def run_query(
    user_message: str,
    user_email: str = "demo.engineer@northstar.com",
    max_turns: int = 3,
) -> dict:
    """
    Sends a natural-language query to Gemini, dispatches any tool calls it
    makes to the real risk engine, and returns both the final natural
    language answer and the raw structured tool result.
    """
    chat = _client.chats.create(
        model=_MODEL_NAME,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=[_TOOL],
        ),
    )

    response = chat.send_message(user_message)
    last_tool_result = None

    for _ in range(max_turns):
        function_call = None
        for part in response.candidates[0].content.parts:
            if hasattr(part, "function_call") and part.function_call and part.function_call.name:
                function_call = part.function_call
                break

        if function_call is None:
            break

        args = dict(function_call.args)
        entity_name = args.get("entity_name")
        max_depth = int(args.get("max_depth", 4))

        try:
            last_tool_result = await analyze_change_impact(entity_name, user_email, max_depth)
        except Exception as e:
            last_tool_result = {"error": str(e)}

        response = chat.send_message(
            types.Part(
                function_response=types.FunctionResponse(
                    name=function_call.name,
                    response=last_tool_result,
                )
            )
        )

    return {
        "final_answer": response.text,
        "raw_tool_result": last_tool_result,
    }


if __name__ == "__main__":
    async def _test():
        result = await run_query(
            "What will break if I change the schema of customers_table?"
        )
        print("=== FINAL ANSWER ===")
        print(result["final_answer"])
        print("\n=== RISK SCORE ===")
        if result["raw_tool_result"]:
            print(result["raw_tool_result"]["risk_score"])
        else:
            print("No tool was called — check system instruction enforcement")

    asyncio.run(_test())
