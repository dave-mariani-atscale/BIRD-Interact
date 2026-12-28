"""Run NVIDIA Auto Ontology (AO) on one warehouse schema plus its SQL query log; write the AO bundle."""
import argparse
import json
import logging
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

PROBE = re.compile(r"information_schema|pg_catalog|^\s*(show|describe|desc)\b", re.I)
DROP_CALL_LOGGER = "auto_ontology.utils.llm_invoke"
DROP_CALL_MSGS = ("invoke_with_structured_output failed", "Reasoning LLM also failed")
DRAFT_LOGGER = "auto_ontology.semantic.sql_attribute_suggester"  # WARNING "... failed schema validation - skipping"
DRAFT_MSG = "failed schema validation"
PARSE_LOGGER = "auto_ontology.catalog.sql_parse"
UNKNOWN = "unknown (export-only)"
CFG = {"csv": None, "schema": "", "tables": set(), "big": set(), "guard": True, "skipped": 0}


def die(msg):
    sys.exit("ao_seed: " + msg)


SELECT_START = re.compile(r"\s*(?:(?:/\*.*?\*/|--[^\n]*\n)\s*)*\(*\s*(select|with)\b", re.I | re.S)


def other_db(q, db):
    """True when a table in statement `q` is qualified with a database other than `db` (parsed with sqlglot; if the
    statement does not parse, a three-part-name regex with a word-boundary lookbehind)."""
    try:
        import sqlglot
        from sqlglot import exp
        logging.getLogger("sqlglot").setLevel(logging.ERROR)
        return any(t.catalog and t.catalog.lower() != db for s in sqlglot.parse(q) if s for t in s.find_all(exp.Table))
    except Exception:
        return bool(re.search(rf'(?<![\w."])"?(?!{re.escape(db)}\b)\w+"?\."?\w+"?\."?\w', q))


def load_log(path, excludes=(), database=""):
    """Validate the log CSV. Returns (rows kept for AO, stats). Exits on any problem."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in ("end_time", "query_text") if c not in df.columns]
    if missing:
        die(f"{path}: missing column(s) {missing}; need end_time, query_text (found {list(df.columns)})")
    df["end_time"] = df["end_time"].str.strip()
    blank = df.index[df.end_time == ""].tolist()
    if blank:
        die(f"{len(blank)} empty end_time value(s), first CSV lines {[i + 2 for i in blank[:5]]}")
    shape = df.end_time.map(lambda s: re.sub(r"[A-Za-z]", "a", re.sub(r"\d", "9", s)))
    if shape.nunique() > 1:
        ex = "; ".join(f"{n} rows like '{df.end_time[shape == s].iloc[0]}'" for s, n in shape.value_counts().items())
        die(f"end_time has {shape.nunique()} formats ({ex}). AO drops every statement on mixed formats; use one.")
    ts = pd.to_datetime(df.end_time, errors="coerce")
    bad = df.index[ts.isna()].tolist()
    if bad:
        die(f"{len(bad)} end_time value(s) do not parse, first CSV lines {[i + 2 for i in bad[:5]]}")
    if not pd.api.types.is_datetime64_any_dtype(ts):
        die("end_time mixes UTC offsets; use one offset")
    df["end_time"] = ts
    empty = df.query_text.str.strip() == ""
    failed = ~empty & (df.status.str.strip().str.lower() != "success") if "status" in df.columns else empty & False
    probe = df.query_text.map(lambda q: bool(PROBE.search(q))) & ~empty & ~failed
    rx = [re.compile(p, re.I) for p in excludes]
    excl = df.query_text.map(lambda q: any(r.search(q) for r in rx)) & ~empty & ~failed & ~probe
    db = database.strip('"').lower()
    cand = ~empty & ~failed & ~probe & ~excl
    odb = df.query_text.where(cand, "").map(lambda q: bool(q) and other_db(q, db)).astype(bool) if db else empty & False
    nonsel = ~df.query_text.map(lambda q: bool(SELECT_START.match(q))) & ~empty & ~failed & ~probe & ~excl & ~odb
    keep = df[~empty & ~failed & ~probe & ~excl & ~odb & ~nonsel][["end_time", "query_text"]].reset_index(drop=True)
    stats = {"rows_total": len(df), "dropped_empty": int(empty.sum()), "dropped_status": int(failed.sum()),
             "dropped_catalog_probes": int(probe.sum()), "dropped_exclude_regex": int(excl.sum()),
             "dropped_other_database": int(odb.sum()), "dropped_non_select": int(nonsel.sum()), "rows": len(keep)}
    if len(keep):
        stats["min_end_time"], stats["max_end_time"] = str(keep.end_time.min()), str(keep.end_time.max())
    print(f"log: {stats['rows_total']} rows read, dropped {stats['dropped_empty']} empty, {stats['dropped_status']} not success, "
          f"{stats['dropped_catalog_probes']} catalog probes, {stats['dropped_exclude_regex']} exclude-regex, {stats['dropped_other_database']} other database, "
          f"{stats['dropped_non_select']} non-SELECT; {stats['rows']} kept; window {stats.get('min_end_time')} .. "
          f"{stats.get('max_end_time')}")
    if not len(keep):
        die("no statements left after validation")
    return keep, stats


class Counter(logging.Handler):
    """Counts log records whose message satisfies `match` (AO logs these failures and carries on)."""

    def __init__(self, match, level=logging.ERROR):
        super().__init__(level)
        self.n, self.match = 0, match

    def emit(self, record):
        if self.match(record.getMessage()):
            self.n += 1


def make_connector_class(base):
    class Seeded(base):
        def __init__(self, connection_string, schemas=None):
            super().__init__(connection_string)
            self._database_name = self._database_name.strip('"')

        def _only(self, df, cols=(("table_schema", "table_name"),)):
            if df.empty:
                return df
            keep = pd.Series(True, index=df.index)
            for s, t in cols:
                if s in df.columns:
                    keep &= df[s].astype(str).str.casefold() == CFG["schema"].casefold()
                    if CFG["tables"]:
                        keep &= df[t].astype(str).str.casefold().isin(CFG["tables"])
            return df[keep].reset_index(drop=True)

        def get_tables(self): return self._only(super().get_tables())
        def get_columns(self): return self._only(super().get_columns())
        def get_views(self): return self._only(super().get_views())
        def get_pks(self): return self._only(super().get_pks())

        def get_fks(self):
            return self._only(super().get_fks(), (("table_schema", "table_name"),
                                                  ("referenced_schema", "referenced_table")))

        def get_queries(self, hours: int = 24):
            return CFG["csv"]

        def row_counts(self):
            """{table casefold: rows} for the schema. Postgres: planner estimate, exact count(*) if it says 0."""
            s = CFG["schema"].replace("'", "''")
            CFG["guard"] = False
            try:
                if self.dialect == "snowflake":
                    db = '"' + self.database_name.replace('"', '""') + '"'
                    df = super().execute(f"SELECT table_name, row_count FROM {db}.information_schema.tables "
                                         f"WHERE UPPER(table_schema) = UPPER('{s}')")
                    return {str(r[0]).casefold(): int(r[1] or 0) for r in df.itertuples(index=False)}
                df = super().execute("SELECT c.relname, GREATEST(c.reltuples, 0)::bigint FROM pg_class c "
                                     "JOIN pg_namespace n ON n.oid = c.relnamespace "
                                     f"WHERE n.nspname = '{s}' AND c.relkind IN ('r', 'p', 'm')")
                out = {}
                for name, est in df.itertuples(index=False):
                    if est == 0:
                        q = '"' + CFG["schema"].replace('"', '""') + '"."' + str(name).replace('"', '""') + '"'
                        est = super().execute(f"SELECT count(*) FROM {q}").iloc[0, 0]
                    out[str(name).casefold()] = int(est)
                return out
            finally:
                CFG["guard"] = True

        def execute(self, sql, parameters=None, *, timeout_s=None):
            low = sql.lower()
            if CFG["guard"] and CFG["big"] and any(re.search(rf"\b{re.escape(t)}\b", low) for t in CFG["big"]) \
                    and not re.match(r"\s*select \* from .* limit 1000\s*$", low, re.S):
                CFG["skipped"] += 1  # DISTINCT / FK-match probes on big tables cost credits
                return pd.DataFrame()
            return super().execute(sql, parameters, timeout_s=timeout_s)

    return Seeded


def stamp_meanings(path, db):
    """Write a BIRD <db>_column_meaning_base.json (keys db|table|column) onto the AO catalog as column descriptions."""
    from auto_ontology.dal.datasources import apply_metadata_batch

    def text(m):  # a JSON column: its own meaning, then one "field.path: meaning" line per field
        if not isinstance(m, dict):
            return str(m)
        lines = [str(m.get("column_meaning", "")).strip()]

        def walk(fields, prefix):
            for k, v in fields.items():
                if isinstance(v, dict):
                    walk(v, f"{prefix}{k}.")
                else:
                    lines.append(f"{prefix}{k}: {v}")

        walk(m.get("fields_meaning") or {}, "")
        return "\n".join(ln for ln in lines if ln)

    have = {(r["t"].casefold(), r["c"].casefold()): (r["t"], r["c"]) for r in q(
        """SELECT t.name AS t, c.name AS c FROM catalog_column c JOIN catalog_table t ON t.id = c.table_id
           JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id
           WHERE d.name = :n AND LOWER(s.name) = LOWER(:s)""", n=db, s=CFG["schema"])}
    rows, missed = [], []
    for key, meaning in json.loads(Path(path).read_text(encoding="utf-8")).items():
        hit = have.get(tuple(x.casefold() for x in key.split("|")[1:])) if key.count("|") == 2 else None
        desc = text(meaning)
        if hit and desc:
            rows.append({"table_name": hit[0], "column_name": hit[1], "description": desc, "sample_values": None})
        elif not hit:
            missed.append(key)
    apply_metadata_batch(db, [], rows, certify=True)
    print(f"column meanings: {len(rows)} stamped as column descriptions, {len(missed)} name no catalog column"
          + (f" (first: {missed[:5]})" if missed else ""))
    return len(rows)


def run_ao(args, csv_df):
    """Connect, catalog, embed, compile. Returns (database name, {dropped, rejected}) or None for a dry run."""
    from auto_ontology.connectors import registry
    from auto_ontology.connectors.postgres import PostgresDatabase
    from auto_ontology.connectors.snowflake import SnowflakeDatabase

    conn = (os.environ.get("CONNECTION_STRINGS", "").replace("\n", ",").split(",") or [""])[0].strip()
    scheme = conn.split("://", 1)[0].split("+", 1)[0].lower() if "://" in conn else ""
    base, keys = {"snowflake": (SnowflakeDatabase, ["snowflake"]),
                  "postgres": (PostgresDatabase, ["postgres", "postgresql"]),
                  "postgresql": (PostgresDatabase, ["postgres", "postgresql"])}.get(scheme, (None, None))
    if base is None:
        die(f"dialect '{scheme or 'unset'}' from the first CONNECTION_STRINGS entry is not supported; "
            "use snowflake or postgres")
    CFG.update(csv=csv_df, schema=args.schema, tables={t.strip().casefold() for t in args.tables.split(",") if t.strip()})
    cls = make_connector_class(base)
    for k in keys:
        registry.CONNECTOR_REGISTRY[k] = cls  # compile re-creates connectors through the registry
    try:
        connector = cls(conn)
        counts = connector.row_counts()
        tables = connector.get_tables()
    except Exception as e:
        die(f"warehouse connection failed: {type(e).__name__}: {str(e).replace(conn, '<redacted>')[:200]}")
    db = connector.database_name
    names = sorted(tables.table_name) if len(tables) else []
    missing = CFG["tables"] - {n.casefold() for n in names}
    if missing:
        die(f"--tables not found in schema {args.schema}: {sorted(missing)}")
    if not names:
        die(f"no tables in schema '{args.schema}' of database '{db}'")
    CFG["big"] = {t for t in (n.casefold() for n in names) if counts.get(t, 0) > args.big_rows}
    print(f"database {db}, schema {args.schema}: {len(names)} tables")
    for n in names:
        print(f"  {n}  {counts.get(n.casefold(), '?')} rows{'  (probe-guarded)' if n.casefold() in CFG['big'] else ''}")
    try:
        have = q("""SELECT count(DISTINCT t.id) AS tables, count(DISTINCT tt.term_id) AS terms
                    FROM catalog_database d JOIN catalog_schema s ON s.database_id = d.id
                    JOIN catalog_table t ON t.schema_id = s.id LEFT JOIN table__term tt ON tt.table_id = t.id
                    WHERE d.name = :n""", n=db)[0]
    except Exception as e:
        if not args.dry_run:
            die(f"AO store unreachable: {type(e).__name__}")
        have = None
    if args.dry_run:
        print("store: " + ("unreachable" if have is None else f"{have['tables']} tables, {have['terms']} terms already "
              f"in the store for {db}" + ("; a full run needs --reset" if have["terms"] else "")))
        print("dry run: stopping before any AO store write or LLM call")
        return db, None
    if have["terms"]:
        if not args.reset:
            die(f"{db} already has {have['terms']} terms in the AO store. AO compiles only tables without a term, "
                "so a re-run would change nothing. Re-run with --reset to delete this database's AO data first.")
        print(f"--reset: deleting {db} from the AO store: {have['tables']} tables, {have['terms']} terms, their SQL "
              "attributes, any manual edits, and vectors. Other databases are untouched.")
        from auto_ontology.dal.reset import delete_all_data
        delete_all_data(db)  # scoped by name; never call it without one (None deletes everything)

    from auto_ontology.catalog import ingest_catalog
    from auto_ontology.semantic.compile import run_semantic_compilation
    from auto_ontology.utils import get_embed_params
    from auto_ontology.utils.embedding import batch_embed
    from auto_ontology.utils.embedding_rows import CatalogEmbeddingRowsOp
    from auto_ontology.vdb import get_data_vdb
    from auto_ontology.vdb.records import write_embedded_rows

    counter = Counter(lambda m: m.startswith(DROP_CALL_MSGS))
    parse_errors = Counter(lambda m: m.startswith("Invalid query syntax"))
    logging.getLogger(PARSE_LOGGER).addHandler(parse_errors)
    drafts = Counter(lambda m: DRAFT_MSG in m, logging.WARNING)
    logging.getLogger(DROP_CALL_LOGGER).addHandler(counter)
    logging.getLogger(DRAFT_LOGGER).addHandler(drafts)
    tables_df, columns_df = ingest_catalog(connector)
    print(f"catalogued {len(tables_df)} tables, {len(columns_df)} columns")
    stamped = 0
    if args.column_meanings:
        stamped = stamp_meanings(args.column_meanings, db)
        from auto_ontology.dal.datasources import fetch_tables_and_columns_by_node_ids
        tables_df, columns_df, _ = fetch_tables_and_columns_by_node_ids([str(i) for i in tables_df["id"].dropna()])
    params = get_embed_params()
    embedded = 0
    if getattr(params, "api_key", ""):
        rows = CatalogEmbeddingRowsOp(database_name=db)((tables_df, columns_df))
        result = batch_embed(rows, params)
        if result is not None and not result.empty:
            try:
                vdb = get_data_vdb(database_name=db)
            except TypeError:  # AO 1.5.0 dropped the argument
                vdb = get_data_vdb()
            embedded = write_embedded_rows(vdb, result)
            print(f"embedded {embedded} catalog rows")
        else:
            die("embedding failed or returned nothing: 0 catalog rows embedded (check EMBED_MODEL and the embedding endpoint)")
    else:
        print("no EMBED key: embedding skipped")
    done = run_semantic_compilation(db)
    print(f"compiled {done} tables")
    print(f"guarded (skipped) statements on big tables: {CFG['skipped']}")
    if not done:
        die("compile processed 0 tables: nothing was compiled, no bundle written. "
            + ("Tables were skipped or failed: search the log for 'has no columns' and 'Unexpected error processing table'."
               if args.reset else "Stale terms? use --reset."))
    linked = q("""SELECT count(*) AS n FROM sql_query WHERE id IN (
                   SELECT qt.sql_query_id FROM sql_query__table qt JOIN catalog_table t ON t.id = qt.table_id
                   JOIN catalog_schema s ON s.id = t.schema_id JOIN catalog_database d ON d.id = s.database_id
                   WHERE d.name = :n)""", n=db)[0]["n"]
    ingested = len(csv_df) - parse_errors.n
    distinct = int(csv_df.query_text.nunique())
    print(f"statements ingested {ingested} of {len(csv_df)} kept ({parse_errors.n} AO parse errors); {distinct} distinct texts; "
          f"AO statements (equivalent ones merged) linked to at least one table of {db}: {int(linked)}")
    return db, {"dropped": counter.n, "rejected": drafts.n, "embedded": embedded, "ingested": ingested,
                "distinct": distinct, "linked": int(linked), "stamped": stamped}


def q(sql, **p):
    from auto_ontology.dal.session import store
    return store().query(sql, p)


def write_bundle(args, db, log_stats, run):
    from auto_ontology.server.model_interchange.schemas import ExportRequest
    from auto_ontology.server.model_interchange.service import export_model
    from auto_ontology.utils.model_config import resolve

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = q("SELECT id FROM catalog_database WHERE name = :n", n=db)
    if not ids:
        die(f"database '{db}' is not in the AO store; names: {[r['name'] for r in q('SELECT name FROM catalog_database')]}")
    scope = dict(db=ids[0]["id"], schema=args.schema or None)
    # ExportRequest.databases takes catalog_database ids, not names.
    doc = yaml.safe_load(export_model(ExportRequest(databases=[scope["db"]])))

    def scrub(x):
        if isinstance(x, str):  # AO appends warehouse sample values to column descriptions
            return x if args.keep_samples else re.sub(r"\s*\u2014 samples:.*$", "", x, flags=re.S)
        if isinstance(x, dict):
            return {k: ("" if k == "sql" and isinstance(v, str) else scrub(v)) for k, v in x.items()
                    if args.keep_samples or k != "sample_values"}
        return [scrub(i) for i in x] if isinstance(x, list) else x

    def dump(name, data):
        (out / name).write_text(yaml.safe_dump(data, sort_keys=False, default_flow_style=False, allow_unicode=True))

    dump("export.yaml", scrub(doc))
    where = "d.id = :db AND (CAST(:schema AS text) IS NULL OR LOWER(s1.name) = LOWER(:schema))"
    joins = q(f"""SELECT s1.name || '.' || t1.name || '.' || c1.name AS source,
                         s2.name || '.' || t2.name || '.' || c2.name AS target, cardinality(j.refs) AS statements
                  FROM column__join j
                  JOIN catalog_column c1 ON c1.id = j.source_column_id JOIN catalog_table t1 ON t1.id = c1.table_id
                  JOIN catalog_schema s1 ON s1.id = t1.schema_id JOIN catalog_database d ON d.id = s1.database_id
                  JOIN catalog_column c2 ON c2.id = j.target_column_id JOIN catalog_table t2 ON t2.id = c2.table_id
                  JOIN catalog_schema s2 ON s2.id = t2.schema_id
                  WHERE {where} ORDER BY 1, 2""", **scope)
    dump("log-joins.yaml", {"joins": [dict(r) for r in joins]})
    attrs = q(f"""SELECT a.name, tm.name AS term, a.source, a.certified, a.description, a.expression
                  FROM sql_attribute a
                  LEFT JOIN sql_attribute__term at ON at.attribute_id = a.id LEFT JOIN term tm ON tm.id = at.term_id
                  WHERE a.id IN (SELECT x.attribute_id FROM sql_attribute__sql x
                                 JOIN sql_query__table qt ON qt.sql_query_id = x.sql_query_id
                                 JOIN catalog_table t1 ON t1.id = qt.table_id JOIN catalog_schema s1 ON s1.id = t1.schema_id
                                 JOIN catalog_database d ON d.id = s1.database_id WHERE {where})
                  ORDER BY a.name""", **scope)
    dump("sql-attributes.yaml", {"sql_attributes": [dict(r) for r in attrs]})
    n_tables = q("""SELECT count(*) AS n FROM catalog_table t1 JOIN catalog_schema s1 ON s1.id = t1.schema_id
                    JOIN catalog_database d ON d.id = s1.database_id
                    WHERE d.id = :db AND (CAST(:schema AS text) IS NULL OR LOWER(s1.name) = LOWER(:schema))""",
                 **scope)[0]["n"]
    root = Path(sys.modules["auto_ontology"].__file__).resolve().parent.parent
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except Exception:
        commit = None
    try:
        dirty = bool(subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
                                    capture_output=True, text=True, check=True).stdout.strip())
    except Exception:
        dirty = None
    bundle = {"ao_commit": commit, "ao_uncommitted_changes": dirty, "database": db, "schema": args.schema, "table_count": int(n_tables),
              "log_rows": (log_stats or {}).get("rows"),
              "log_rows_read": (log_stats or {}).get("rows_total"),
              "log_dropped": {k: (log_stats or {}).get("dropped_" + k) for k in
                              ("empty", "status", "catalog_probes", "exclude_regex", "other_database", "non_select")},
              "statements_ingested": run["ingested"] if run else UNKNOWN,
              "distinct_statement_texts": run["distinct"] if run else UNKNOWN,
              "statements_linked": run["linked"] if run else UNKNOWN,
              "embedded_rows": run["embedded"] if run else UNKNOWN,
              "column_meanings_stamped": run["stamped"] if run else UNKNOWN,
              "log_window": {"min_end_time": (log_stats or {}).get("min_end_time"),
                             "max_end_time": (log_stats or {}).get("max_end_time")},
              "log_dropped_catalog_probes": (log_stats or {}).get("dropped_catalog_probes"),
              "dropped_structured_calls": run["dropped"] if run else UNKNOWN,
              "rejected_sql_attribute_drafts": run["rejected"] if run else UNKNOWN,
              "llm_model": resolve("REASONING", "MODEL") if run else UNKNOWN,  # env is not the stored compile's
              "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
              "privacy": {"raw_statements": "none; every sql field in export.yaml blanked, sample_values "
                          + ("kept (--keep-samples); " if args.keep_samples else "dropped; ") +
                          "log-joins.yaml has counts only"}}
    dump("bundle.yaml", bundle)
    print(f"bundle written to {out}: {len(joins)} joins, {len(attrs)} sql attributes, {n_tables} tables")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", help="query log CSV: end_time, query_text")
    ap.add_argument("--no-log", action="store_true", help="no query log exists: catalog and compile only")
    ap.add_argument("--column-meanings", help="BIRD <db>_column_meaning_base.json: stamped as column descriptions")
    ap.add_argument("--schema", help="schema to catalogue (required unless --export-only)")
    ap.add_argument("--tables", default="", help="comma list: restrict the catalog to these tables")
    ap.add_argument("--out", default="ao-bundle")
    ap.add_argument("--big-rows", type=int, default=10_000_000, help="tables above this are probe-guarded")
    ap.add_argument("--exclude-regex", action="append", default=[], help="drop log rows whose text matches (repeatable)")
    ap.add_argument("--database", default="", help="drop statements that qualify a table with a different database")
    ap.add_argument("--keep-samples", action="store_true", help="keep warehouse sample values in export.yaml (sql fields are still blanked)")
    ap.add_argument("--allow-drops", action="store_true", help="write the bundle although structured LLM calls were dropped")
    ap.add_argument("--reset", action="store_true", help="delete this database's AO data first (needed to re-seed)")
    ap.add_argument("--dry-run", action="store_true", help="validate, connect, list tables, stop")
    ap.add_argument("--export-only", action="store_true", help="write the bundle from the AO store; needs --db")
    ap.add_argument("--db", help="database name in the AO store (export-only)")
    args = ap.parse_args()
    if args.export_only and not args.db:
        die("--export-only needs --db <name>")
    if args.reset and (args.export_only or args.dry_run):
        die("--reset applies to a full run only")
    if args.export_only and args.dry_run:
        die("--dry-run and --export-only do not combine")
    if args.no_log and (args.csv or args.export_only):
        die("--no-log does not combine with --csv or --export-only")
    if not args.export_only and not ((args.csv or args.no_log) and args.schema):
        die("--csv (or --no-log) and --schema are required")
    csv_df, stats = load_log(args.csv, args.exclude_regex, args.database) if args.csv else (None, None)
    if args.no_log:
        csv_df, stats = pd.DataFrame(columns=["end_time", "query_text"]), {"rows": 0, "rows_total": 0}
    from auto_ontology.env import load_env
    load_env()  # process env wins over .env; set REASONING_* before this script runs
    if args.export_only:
        write_bundle(args, args.db, stats, None)
        return
    db, run = run_ao(args, csv_df)
    if args.dry_run:
        return
    if run["dropped"] and not args.allow_drops:
        die(f"{run['dropped']} structured LLM calls were dropped: the model is incomplete, no bundle written (the AO store "
            "holds the partial compile). Fix the LLM endpoint and re-run with --reset, or pass --allow-drops.")
    write_bundle(args, db, stats, run)
    print(f"dropped structured calls: {run['dropped']}")
    print(f"rejected sql attribute drafts: {run['rejected']}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
