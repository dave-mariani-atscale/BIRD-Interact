#!/usr/bin/env python3
"""Give every BIRD warehouse connection a golden_query_role subgroup, so MCP run_warehouse_query works.

For each engine connection on the BIRD warehouse (postgres on :5433): grant the read-only role
bird_reader on its database, test the login, and add a subgroup "<name> Golden" that signs in as
bird_reader with golden_query_role only. Skips connections that already have one. Idempotent.

Needs: TOKEN (Keycloak JWT, from bird-atscale-models utilities/_engine_api.sh engine_token) in the
environment, ~/.cache/bc3/bird_reader.pw, and the bird_interact_postgresql_full container.
Usage: scripts/add_golden_subgroups.sh [--dry-run]
"""
import json, os, subprocess, sys, urllib.request

BASE = os.environ.get("ATSCALE_BASE_URL", "http://localhost") + "/engine/"
TOKEN = os.environ["TOKEN"]
PW = open(os.path.expanduser("~/.cache/bc3/bird_reader.pw")).read().strip()
PG = "bird_interact_postgresql_full"
DRY = "--dry-run" in sys.argv


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def psql(db, sql):
    return subprocess.run(["docker", "exec", "-i", PG, "psql", "-U", "root", "-d", db, "-v", "ON_ERROR_STOP=1", "-q"],
                          input=sql, text=True, capture_output=True)


def ensure_role():
    sql = ("DO $$BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='bird_reader') THEN "
           f"CREATE ROLE bird_reader LOGIN PASSWORD '{PW}'; END IF; END$$;\n"
           "ALTER ROLE bird_reader SET default_transaction_read_only = on;\n")
    r = psql("postgres", sql)
    if r.returncode:
        sys.exit(f"role: {r.stderr}")


def grant(db):
    r = psql("postgres", f'GRANT CONNECT ON DATABASE "{db}" TO bird_reader;\n')
    if r.returncode:
        return r.stderr.strip()
    r = subprocess.run(["docker", "exec", PG, "psql", "-U", "root", "-d", db, "-tAc",
                        "SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg\\_%' "
                        "AND nspname <> 'information_schema'"], text=True, capture_output=True)
    sql = ""
    for s in r.stdout.split():
        sql += (f'GRANT USAGE ON SCHEMA "{s}" TO bird_reader;\n'
                f'GRANT SELECT ON ALL TABLES IN SCHEMA "{s}" TO bird_reader;\n'
                f'ALTER DEFAULT PRIVILEGES IN SCHEMA "{s}" GRANT SELECT ON TABLES TO bird_reader;\n')
    r = psql(db, sql)
    return r.stderr.strip() if r.returncode else ""


def main():
    code, groups = call("GET", "connection-groups")
    if code != 200:
        sys.exit(f"GET connection-groups -> {code}: {groups}")
    if not DRY:
        ensure_role()
    done = skipped = failed = 0
    for g in groups["response"]["results"]:
        code, full = call("GET", f"connection-groups/connection-group/{g['id']}")
        if code != 200:
            print(f"FAIL {g['name']}: GET {code}"); failed += 1; continue
        full = full["response"]["results"]
        subs = full.get("subgroups", [])
        main_sub = next((s for s in subs if s.get("port") == 5433 and s.get("connectorType") == "postgresql"), None)
        if not main_sub:
            continue  # not the BIRD warehouse
        if any("golden_query_role" in s.get("queryRoles", []) for s in subs):
            print(f"skip {g['name']}: has a golden subgroup"); skipped += 1; continue
        db = main_sub["database"]
        if DRY:
            print(f"would add {g['name']} ({db})"); continue
        err = grant(db)
        if err:
            print(f"FAIL {g['name']} ({db}): grant: {err}"); failed += 1; continue
        body = {"name": f"{g['name']} Golden", "connectorType": "postgresql", "hosts": main_sub["hosts"],
                "port": 5433, "database": db, "username": "bird_reader", "isKerberosClientEnabled": False,
                "extraJdbcFlags": main_sub.get("extraJdbcFlags", ""),
                "extraProperties": main_sub.get("extraProperties", {}),
                "secretProperties": {"password": PW}, "queryRoles": ["golden_query_role"]}
        code, res = call("POST", "connection-groups/subgroup-test", body)
        ok = code == 200 and res["response"]["results"][0]["type"] == "test_connection_subgroup_success"
        if not ok:
            print(f"FAIL {g['name']} ({db}): login test {code} {res}"); failed += 1; continue
        code, res = call("POST", f"connection-groups/connection-group/{g['id']}", body)
        if code != 201:
            print(f"FAIL {g['name']} ({db}): add {code} {res}"); failed += 1; continue
        print(f"added {g['name']} ({db})"); done += 1
    print(f"added {done}, skipped {skipped}, failed {failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
