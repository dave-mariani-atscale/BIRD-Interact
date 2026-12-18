"""ADK tools for a-interact mode when ENVIRONMENT_BACKEND is a semantic-layer
backend (e.g. "atscale") instead of "raw".

These replace the raw Postgres exploration tools (get_schema, get_all_column_
meanings, get_column_meaning, get_all_external_knowledge_names/get_knowledge_
definition(s), execute_sql) with the semantic layer's own real MCP tools,
mapped per docs/semantic-layer-environment-backends.md:

    get_schema()                -> list_models()
    get_all_column_meanings()   -> explore_columns(search_terms)
    get_column_meaning()        -> focus_columns(columns)
    get_all_knowledge_definitions() -> get_sml_skills(skill_name)
    execute_sql()                -> run_query(query)

`ask_user`/`submit_sql` are unchanged and imported from tools.py — they're
backend-agnostic (see design doc's fairness principle).

Per-domain catalog/schema/table comes from config/environment_backends.yaml,
keyed by the task's `db_name` (set in session state at init — see
orchestrator/ainteract.py's `init_agent_session`).
"""

import asyncio
import logging
from typing import List, Optional

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext

from shared.config import settings
from shared.environment_backends import get_domain_config, query_domain_violation
from shared import feedback
from shared.mcp_client import (
    MCPClient,
    MCPClientError,
    MCPEndpoint,
    MCPToolError,
    TaskSessionMCPClient,
    breaker,
)

logger = logging.getLogger(__name__)

_GET_SML_SKILLS_NAME = "query-semantic-layer"


def _get_db_name(tool_context: Optional[ToolContext]) -> str:
    if tool_context:
        return tool_context.state.get("db_name", "")
    return ""


def _mcp_client() -> MCPClient:
    return MCPClient(MCPEndpoint(url=settings.semantic_layer_mcp_url, bearer_token=settings.semantic_layer_mcp_token))


def _task_client() -> TaskSessionMCPClient:
    return TaskSessionMCPClient(
        MCPEndpoint(url=settings.semantic_layer_mcp_url, bearer_token=settings.semantic_layer_mcp_token)
    )


def _backend_name(tool_context: Optional[ToolContext]) -> str:
    """This session's backend: stamped into session state by the runtime, so a
    process can serve a raw session and a semantic-layer session side by side
    (leaderboard mode routes Management tasks to raw)."""
    if tool_context:
        name = tool_context.state.get("backend")
        if name:
            return name
    return settings.environment_backend


def _domain_or_error(tool_context: Optional[ToolContext]):
    """Resolve {catalog, schema, table} for the active task's domain, or None
    plus an error string if this domain has no semantic model configured."""
    db_name = _get_db_name(tool_context)
    backend = _backend_name(tool_context)
    domain = get_domain_config(backend, db_name)
    if not domain:
        return None, (
            f"No semantic model configured for database '{db_name}' under backend "
            f"'{backend}' — see config/environment_backends.yaml."
        )
    return domain, None


async def _call(tool_name: str, arguments: dict, tool_context: Optional[ToolContext] = None) -> str:
    """Invoke one MCP tool.

    Under feedback_memory, calls ride ONE MCP session per task (real MCP clients
    hold one session per conversation; the per-call default silently defeats the
    server's per-conversation memory — repeat-search suppression, list_models
    caching). Flag off keeps the historical per-call behavior so control runs
    stay comparable.
    """
    # The breaker: consecutive infrastructure failures (connection refused, pgwire
    # auth rejected, MCP 401/500) across the process trip it, after which this
    # raises instead of returning text, so a dead semantic layer ends the run as
    # task errors rather than as a normal-looking run scored 17 (see mcp_client).
    breaker.gate(tool_name)
    try:
        task_id = tool_context.state.get("task_id", "") if tool_context else ""
        if (feedback.enabled() or settings.semantic_memory) and task_id:
            result = await _task_client().acall_tool(task_id, tool_name, arguments)
        else:
            result = await _mcp_client().acall_tool(tool_name, arguments)
    except (MCPClientError, MCPToolError) as e:
        breaker.record_failure(e)
        return f"Error calling {tool_name}: {e}"
    except Exception as e:
        breaker.record_failure(e)
        return f"Error calling {tool_name}: {type(e).__name__}: {e}"
    breaker.record_success()
    return result


# ── Semantic-layer discovery/query tools ──
# All `async def` — ADK invokes tool functions from within its own running
# event loop, so these must `await` the MCP client directly rather than using
# a sync wrapper that calls asyncio.run() (which raises "cannot be called
# from a running event loop").

async def list_models(tool_context: ToolContext) -> str:
    """List the semantic model available for this task: its shape, the exact
    catalog/schema/table name your FROM clause needs, and a Column Index naming
    EVERY column in the model (names only, grouped by column_group). Use this
    first; after it, discovery means focus_columns on your shortlist, not
    searching. Cost: 1 bird-coin.

    Returns:
        The model as text. Query it under exactly the schema/table shown here.
    """
    # The domain triple doubles as the server's scope: a scoped list_models
    # returns exactly one model's section with its Column Index and Next Steps
    # (docs/mcp-column-index-spec.md, shipped server-side 2026-08-20). This
    # replaced a client-side section-scoping regex plus a wrapper-composed
    # index; the server response is byte-equivalent to what that stand-in
    # produced, so no measurement broke at the switch.
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    args = dict(domain)
    if (settings.list_models_question or settings.semantic_memory) and tool_context is not None:
        # Question-scoped memory (A/B flag): the server ranks its memory blocks
        # by relevance to the question instead of serving the first EXEMPLARS_K.
        question = tool_context.state.get("user_query", "")
        if question:
            args["question"] = question
    args = dict(args)
    if settings.aggregates_bypassed:
        # A model load pre-samples every text dimension in the model; those engine
        # queries are hinted only if this call asks. Same flag as run_query.
        args["disable_aggregates"] = True
    result = await _call("list_models", args, tool_context)
    if settings.semantic_memory and not result.startswith("Error calling"):
        # The R&D server ended a scoped list_models with its '## Query dialect'
        # section; on this server the same guidance is the query-dialect skill.
        # Attach it here so the first call still carries the dialect for one coin.
        dialect = await _query_dialect(tool_context)
        if dialect:
            result = f"{result}\n\n## Query dialect\n{dialect}"
    return result


_DIALECT_SKILL = "query-dialect"
_dialect_cache: dict = {}


async def _query_dialect(tool_context: Optional[ToolContext]) -> str:
    """The server's query-dialect skill, fetched once per process."""
    if "text" not in _dialect_cache:
        text = await _call("get_sml_skills", {"skill_name": _DIALECT_SKILL}, tool_context)
        if text.startswith("Error calling") or text.lstrip().startswith('{"error"'):
            logger.warning("query-dialect skill unavailable: %s", text[:200])
            return ""
        _dialect_cache["text"] = text
    return _dialect_cache["text"]


async def explore_columns(
    search_terms: Optional[List[str]] = None,
    folder: Optional[List[str]] = None,
    role: Optional[List[str]] = None,
    column_group: Optional[List[str]] = None,
    detail: Optional[str] = None,
    tool_context: Optional[ToolContext] = None,
) -> str:
    """Search the model's column DESCRIPTIONS for a concept, or fetch a small
    named slice (folder/column_group) at full detail. For column NAMES you do
    not need this tool at all: list_models' Column Index already lists every
    column in the model. Cost: 1 bird-coin per call, whatever you pass.

    The two uses that earn the coin: (1) a business concept, KB rule or screen
    you cannot match to any name in the index — search_terms match description
    text, so the definition and the implementing column come back together;
    (2) one folder or the Calculations bucket at full detail instead of
    focusing its columns name by name.

    BATCH EVERYTHING INTO ONE CALL. Every scope takes a LIST whose members are
    OR'd, terms are OR'd, and a scope plus search_terms returns the UNION of
    the two — the whole scope plus everything the terms match anywhere in the
    model, never a narrowed search. A folder name that does not exist, or a
    term that matches nothing, is harmless: it is reported in a warning and
    does not suppress the rest. Paying a coin per guess is the most expensive
    habit available here.

    Matching is an ordered substring test against a column's name and
    description, so keep terms specific and multi-word: ["order id"] returns 3
    columns, ["id"] returns 89. Breadth comes from the NUMBER of terms, never
    from shortening them.

    Args:
        search_terms: Keywords, each matched as one phrase, OR'd together and
            searched model-wide. Pass many, e.g. ["market impact cost",
            "limit price", "order id"]. Can be combined with the three below;
            the results are unioned, not narrowed.
        folder: Folder names from list_models, OR'd, e.g. ["PnL", "Spread"].
            Case-insensitive. Pass every folder the question needs.
        role: Any of "dimension", "measure", "calculation_group", OR'd.
            Case-insensitive; any other value is rejected. Most models have no
            calc groups.
        column_group: column_group names from list_models, OR'd, e.g. ["Order"] —
            either side of its column_groups map works (a dimension group or a
            fact dataset). Case-insensitive.
        detail: "full" (default) for names with descriptions, or "names" for
            names only — same columns, same order, roughly a tenth of the text.

    Returns:
        Matching columns with descriptions, grouped by column_group. An
        unrecognised folder or column_group name is reported in a warning above
        the results it did find, and a scope that exists but holds nothing says
        so in different words — so read the first line before concluding the
        model lacks a concept. Under detail="names" the columns and their order
        are identical and every heading names the kind it holds.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    # Models often emit a bare string here despite the List[str] signature. The
    # MCP server tokenises a bare string on whitespace and ORs the terms, so a
    # multi-word string matches far too much: "premium fund" returns 86,794
    # chars of unranked catalog where ["premium fund"], searched as one phrase,
    # returns 1,335 with the right column first. Coerce to a single phrase.
    if isinstance(search_terms, str):
        search_terms = [search_terms]
    args = {"search_terms": search_terms, "folder": folder, "role": role,
            "column_group": column_group}
    # The three scopes take a list or a bare string on the server since
    # 2026-08-18 (tracker B-54), so a model emitting either is fine and nothing
    # needs coercing here.
    # Omit rather than send nulls, and answer a no-criteria call locally: the
    # server rejects one ("requires at least one filter"), and the coin is
    # already deducted by then, so there is nothing to gain from the round trip.
    # detail is deliberately NOT one of the criteria — it selects a rendering,
    # so a call carrying only detail is still a no-criteria call.
    args = {k: v for k, v in args.items() if v}
    if args and detail:
        # The server takes "full" or "names" and rejects anything else, so only
        # normalise case — never silently substitute a value the agent did not ask for.
        args["detail"] = detail.strip().lower() if isinstance(detail, str) else detail
    if not args:
        return ("No search criteria given, so nothing was searched. Pass "
                "search_terms (many, each specific), or a scope — folder / role "
                "/ column_group, with folder and column_group names taken from "
                "list_models — or both in the same call, which returns the "
                "union of the two.")
    if not settings.semantic_memory:
        return await _call("explore_columns", {**domain, **args}, tool_context)
    # Semantic-memory server contract: the task question rides along so matching query
    # memories are attached, and a scope plus search_terms is TWO calls there ("EITHER
    # search_terms OR a structural scope, not both"). The agent was promised the union
    # for one coin, so issue both here and join them.
    question = tool_context.state.get("user_query", "") if tool_context is not None else ""
    extra = {"question": question} if question else {}
    scope = {k: v for k, v in args.items() if k in ("folder", "role", "column_group")}
    shared = {k: v for k, v in args.items() if k == "detail"}
    if "search_terms" in args and scope:
        searched = await _call(
            "explore_columns", {**domain, "search_terms": args["search_terms"], **shared, **extra},
            tool_context)
        scoped = await _call("explore_columns", {**domain, **scope, **shared}, tool_context)
        return ("# Columns matching search_terms (model-wide)\n" + searched
                + "\n\n# Columns in the requested scope\n" + scoped)
    return await _call("explore_columns", {**domain, **args, **extra}, tool_context)


async def focus_columns(columns: List[str], tool_context: ToolContext) -> str:
    """Get full metadata for known column names, including sample/distinct
    values (sampled_values) — use this instead of running an exploratory query
    to discover valid predicate values. Use exact names found via explore_columns.
    Cost: 0.5 bird-coins.

    Args:
        columns: Exact column names to look up, e.g. ["Marital Status", "Sales Price"].

    Returns:
        Per-column metadata: data type, role, description, sampled_values, etc.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    args = {**domain, "columns": columns}
    if settings.aggregates_bypassed:
        # focus_columns issues one distinct-value preview query per dimension
        # column, which makes it the most numerous engine path in a run. Left
        # unhinted it teaches the engine aggregates even when every graded query
        # carries the hints - measured: a sweep that began with zero aggregates
        # ended with 34, none of them from run_query. Same flag, same meaning.
        args["disable_aggregates"] = True
    return await _call("focus_columns", args, tool_context)


async def get_sml_skills(tool_context: ToolContext) -> str:
    """Get the semantic layer's query-construction guidance (how to resolve
    names, use calcs, confirm filter literals, build a query correctly).
    Cost: 1 bird-coin.

    Returns:
        The query-construction guide as text.
    """
    names = [n.strip() for n in settings.sml_skill_names.split(",") if n.strip()] or [_GET_SML_SKILLS_NAME]
    if len(names) == 1:
        return await _call("get_sml_skills", {"skill_name": names[0]}, tool_context)
    parts = [await _call("get_sml_skills", {"skill_name": n}, tool_context) for n in names]
    return "\n\n".join(parts)


async def run_query(query: str, tool_context: ToolContext) -> str:
    """Run a query against the semantic model and return the results.
    Use this to explore data or verify a query before submitting.
    Reference registered models as "<schema>"."<table>" (or fully qualified
    "atscale_catalogs"."<schema>"."<table>") exactly as returned by list_models.
    Cost: 1 bird-coin.

    Args:
        query: The semantic-layer SQL query to run.

    Returns:
        The query results, or an error message.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    violation = query_domain_violation(query, domain)
    if violation:
        logger.warning("run_query blocked (wrong model): %s", query)
        return violation
    args = {"query": query}
    if settings.aggregates_bypassed:
        # Leaderboard mode: the engine must neither read nor learn an aggregate
        # table for anything the agent runs, so the outbound SQL of every query
        # (and of the graded re-execution, db_environment/server.py) reads only
        # base tables the BIRD evaluator has. Per request, so the same MCP
        # server serves an A/B run unchanged.
        args["disable_aggregates"] = True
    if feedback.enabled() and tool_context is not None:
        # Feedback memory (flag-gated, telemetry only): label the exchange with
        # the task's ambiguous question so the server can store the NL->SQL
        # pairing; capture_exchange then strips the exchangeId line so the
        # agent-visible response is byte-identical to a flag-off run.
        question = tool_context.state.get("user_query", "")
        if question:
            args["question"] = question
    if settings.semantic_memory and tool_context is not None:
        # Rejected attempts (ATSCALE-59515): with the task question, the server
        # appends the queries already rejected for it (record_rejection below).
        question = tool_context.state.get("user_query", "")
        if question:
            args["question"] = question
    result = await _call("run_query", args, tool_context)
    if feedback.enabled() and tool_context is not None:
        result = feedback.capture_exchange(tool_context.state, query, result)
    return result


# ── Semantic memory (settings.semantic_memory) ──
# The server's own query memories and notes. Nothing is stored unless the agent
# saves it, and a memory is private to the token that saved it - every task in a
# run shares the harness token, so one task's saves are served to the next.

_USER_REACTIONS = ("confirmed", "corrected", "none")


def _end_wrapup(tool_context: Optional[ToolContext]) -> None:
    """A save during the post-acceptance wrap-up ends the task (see
    callbacks.before_model_callback)."""
    if tool_context is not None and tool_context.state.get("memory_wrapup_turns") is not None:
        tool_context.state["task_done"] = True


async def memory_search_queries(question: str, tool_context: ToolContext,
                                objects: Optional[List[str]] = None) -> str:
    """Find questions already answered on this semantic model, with the SQL that
    answered each. They are examples to adapt, not answers to copy. list_models
    and explore_columns already attach the memories matching this task's
    question; search when you want to try other wording or name columns.
    Cost: 0.5 bird-coins.

    Args:
        question: The question to match, in the user's terms.
        objects: Optional column names the answer would use, to match on too.

    Returns:
        Matching saved questions with their SQL and approach, or none.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    args = {"schema": domain["schema"], "table": domain["table"], "question": question}
    if objects:
        args["objects"] = objects
    return await _call("memory_search_queries", args, tool_context)


async def memory_search_notes(text: str, tool_context: ToolContext) -> str:
    """Search the notes recorded about this semantic model: facts and preferences
    (what a term means, which column a phrase denotes, how the business counts
    something). list_models, explore_columns and focus_columns already show the
    notes attached to what they return. Cost: 0.5 bird-coins.

    Args:
        text: Words to search the notes for.

    Returns:
        Matching notes, or none.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    return await _call("memory_search_notes",
                       {"text": text, "schema": domain["schema"], "table": domain["table"]},
                       tool_context)


async def memory_save_query(question: str, sql: str, tool_context: ToolContext,
                            approach: str = "", user_reaction: str = "confirmed",
                            user_words: str = "") -> str:
    """Save a question and the SQL that answered it, so a later task on this
    semantic model can reuse the work. Save only an answer that was ACCEPTED by
    submit_sql and that took real work (several queries, or working out which
    columns, filters or formula the question meant). Free: 0 bird-coins.

    Args:
        question: The question the SQL answers, restated briefly so it stands on
            its own, in the user's terms and with the clarifications the user
            gave folded in. No results and no method in it.
        sql: The accepted SQL, exactly as submitted.
        approach: How the SQL answers the question: the reading of each
            ambiguous term, the filters, grouping or formula that mattered.
        user_reaction: "confirmed" (the submission was accepted first time),
            "corrected" (it was rejected or the user changed the ask, and you
            fixed it), or "none".
        user_words: The user's words that settled a reading, quoted; else empty.

    Returns:
        The saved memory's id, or an error.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    reaction = (user_reaction or "").strip().lower()
    if reaction not in _USER_REACTIONS:
        reaction = "none"
    args = {"schema": domain["schema"], "table": domain["table"], "question": question,
            "sql": sql, "user_reaction": reaction}
    if approach:
        args["approach"] = approach
    if user_words:
        args["user_words"] = user_words
    result = await _call("memory_save_query", args, tool_context)
    _end_wrapup(tool_context)
    return result


async def memory_save_note(text: str, tool_context: ToolContext, column: str = "",
                           user_reaction: str = "none", user_words: str = "") -> str:
    """Save a fact or preference learned in this task that would help answer
    later questions on this semantic model: what a business term means here,
    which column a phrase denotes, a convention the user stated. How the model
    or the business works, never what the data holds now. Free: 0 bird-coins.

    Args:
        text: The fact or preference, one or two sentences.
        column: The exact column name when the note is about one column; empty
            for a note about the whole semantic model.
        user_reaction: "confirmed", "corrected" or "none" - what the user did.
        user_words: The user's words it comes from, quoted; else empty.

    Returns:
        The saved note's id, or an error.
    """
    domain, err = _domain_or_error(tool_context)
    if err:
        return err
    reaction = (user_reaction or "").strip().lower()
    if reaction not in _USER_REACTIONS:
        reaction = "none"
    args = {"text": text, "user_reaction": reaction, "schema": domain["schema"],
            "table": domain["table"], "level": "object" if column else "semantic_model"}
    if column:
        args["column"] = column
    if user_words:
        args["user_words"] = user_words
    result = await _call("memory_save_note", args, tool_context)
    _end_wrapup(tool_context)
    return result


_REJECTION_TASKS: set = set()


def record_rejection(tool_context: ToolContext, sql: str, user_words: str) -> None:
    """A submission the simulated user just rejected, saved as a rejected query
    memory (ATSCALE-59515), the way a client application records a thumbs-down.
    The harness saves it, not the agent: the server matches rejected attempts on
    the exact question, so it must be the task question run_query passes, and a
    task that ends on a rejection leaves the agent no turn to save it. Fire and
    forget on the running loop (submit_sql is sync); costs no coins and no turn;
    the per-task MCP session lock orders it before the task's next call."""
    if not settings.semantic_memory or _backend_name(tool_context) == "raw":
        return
    domain, err = _domain_or_error(tool_context)
    question = tool_context.state.get("user_query", "")
    task_id = tool_context.state.get("task_id", "")
    if err or not (question and task_id and sql.strip()):
        return
    args = {"schema": domain["schema"], "table": domain["table"], "question": question,
            "sql": sql, "user_reaction": "rejected", "user_words": (user_words or "")[:300]}

    async def _save() -> None:
        try:
            out = await _task_client().acall_tool(task_id, "memory_save_query", args)
            logger.info("rejected attempt saved for %s: %s", task_id, out[:120])
        except Exception as exc:  # memory must never fail the task
            logger.warning("rejected attempt not saved for %s: %s", task_id, exc)

    try:
        task = asyncio.get_running_loop().create_task(_save())
    except RuntimeError as exc:
        logger.warning("rejected attempt not saved for %s: %s", task_id, exc)
        return
    _REJECTION_TASKS.add(task)
    task.add_done_callback(_REJECTION_TASKS.discard)


MEMORY_SAVE_TOOLS = ("memory_save_query", "memory_save_note")


# ── Build tool list for ADK Agent (semantic-layer backend) ──

def get_ainteract_tools_atscale():
    """Return list of FunctionTool instances for a-interact mode against the
    'atscale' environment backend."""
    from system_agent.tools import ask_user, submit_sql  # backend-agnostic

    tools = [
        FunctionTool(list_models),
        FunctionTool(explore_columns),
        FunctionTool(focus_columns),
        FunctionTool(get_sml_skills),
        FunctionTool(run_query),
        FunctionTool(ask_user),
        FunctionTool(submit_sql),
    ]
    if settings.semantic_memory:
        tools += [
            FunctionTool(memory_search_queries),
            FunctionTool(memory_search_notes),
            FunctionTool(memory_save_query),
            FunctionTool(memory_save_note),
        ]

    return tools
