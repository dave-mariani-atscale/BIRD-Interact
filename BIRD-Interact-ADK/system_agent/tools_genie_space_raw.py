"""ADK tools for the no-ontology Databricks baseline (`dbx_genie_space_raw`, 2026-12-14).

Scenario 1 (Genie One on raw data) with the Genie Ontology taken away: the agent hands
every question to Genie in a classic Genie SPACE that holds only the task database's
BASE TABLES (their column comments, primary and foreign keys), with no instructions,
example SQL or sample questions (scripts/provision_genie_spaces.py --raw), and submits
the SQL Genie produced. It runs and is graded as the benchmark principal of scenario 1
(bird-benchmark-ontology: the 244 base tables, none of the metric views).

The Genie turn itself is tools_genie_space.ask_genie; only the tool's description
differs, because that one names metric views.
"""
from __future__ import annotations

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext

from system_agent import tools_genie_space


async def ask_genie(question: str, tool_context: ToolContext) -> str:
    """Ask Genie (Databricks' natural-language data agent, working in a Genie space over
    this database's tables) a data question. Genie finds the tables and columns, writes
    and runs the SQL, and this returns its answer, the SQL it ran and the result rows.
    Every call continues the same Genie conversation for this task, so a clarification or
    a correction is a follow-up ("the user says X; redo it with ..."). Pass the user's
    question verbatim and the user's clarifications verbatim. You never write SQL
    yourself. Cost: 1 bird-coin when Genie runs a query, 0.5 when it does not (it asks
    you something back, explains or declines).

    Args:
        question: The question for Genie, in the user's words.

    Returns:
        Genie's answer text, the SQL it ran (to submit verbatim with submit_sql) and the
        rows that SQL returned (first 200), or an error message.
    """
    return await tools_genie_space.ask_genie(question, tool_context)


def get_ainteract_tools_genie_space_raw():
    """Return the FunctionTool list for a-interact mode on the 'dbx_genie_space_raw' backend."""
    from system_agent.tools import ask_user, submit_sql  # backend-agnostic

    return [FunctionTool(ask_genie), FunctionTool(ask_user), FunctionTool(submit_sql)]
