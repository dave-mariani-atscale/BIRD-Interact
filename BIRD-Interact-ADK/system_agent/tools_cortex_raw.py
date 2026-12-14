"""ADK tools for the no-ontology Snowflake baseline (`sf_cortex_no_ontology`, 2026-12-14).

Scenario 1 (Cortex Sense on raw data) with the ontology taken away: the same inline Cortex
Agent, run as the same role (BIRD_S1: the 244 base tables of BIRD_BENCH), but bound to a
Cortex Sense context that indexes nothing (the domain's `empty_context: true`,
tools_cortex_sense.request_body). The empty context is attached only because the platform
gives an agent system_execute_sql when it has a cortex_sense tool and not otherwise.

The turn itself is tools_cortex_sense.ask_cortex; only the tool's description differs,
because that one says Cortex is grounded in the database's Cortex Sense context.
"""
from __future__ import annotations

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext

from system_agent import tools_cortex_sense


async def ask_cortex(question: str, tool_context: ToolContext) -> str:
    """Ask Cortex (Snowflake's natural-language data agent, a Cortex Agent with SQL access
    to this database and no Cortex Sense context for it) a data question. Cortex finds the
    data, writes and runs the SQL, and this returns its answer, the SQL it ran and the
    result rows. Every call continues the same Cortex conversation for this task, so a
    clarification or a correction is a follow-up ("the user says X; redo it with ...").
    Pass the user's question verbatim, prefixed with the database name, and pass the
    user's clarifications verbatim. You never write SQL yourself. Cost: 1 bird-coin when
    Cortex runs a query, 0.5 when it does not.

    Args:
        question: The question for Cortex, in the user's words, naming the database
            (e.g. "In the BIRD_BENCH.SOLAR_PANEL database: <the user's question>").

    Returns:
        Cortex's answer text, the SQL it ran (to submit verbatim with submit_sql) and
        the rows that SQL returned (first 200), or an error message.
    """
    return await tools_cortex_sense.ask_cortex(question, tool_context)


def get_ainteract_tools_cortex_raw():
    """Return the FunctionTool list for a-interact mode on the 'sf_cortex_no_ontology' backend."""
    from system_agent.tools import ask_user, submit_sql  # backend-agnostic

    return [FunctionTool(ask_cortex), FunctionTool(ask_user), FunctionTool(submit_sql)]
