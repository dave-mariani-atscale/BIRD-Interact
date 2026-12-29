#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["ruamel.yaml==0.18.6", "pyyaml==6.0.3"]
# ///
"""Put a finished cf8 build into the single repo diannewood/bird-models-cf8, as <db>/.

  cf8_import.py --block <repo>       rewrite the tracked SML files of <repo> in block style, in place, no commit
  cf8_import.py --validate <project>  comodel validate as JSON, repeated while the engine is not ready
  cf8_import.py --cut <db> <arm>     print the catalog of one scratch build (scratch_setup.sh)
  cf8_import.py --check <dir>        exit 1 if an SML file under <dir> holds an inline map or list
  cf8_import.py <arm> [--dry-run] [--rename-clashes]
      copy bird-models-cf<arm> to <db>/: block style, repo-wide unique names (below), the model's intake entry moved from
      catalog.yml into its model file; then the checks, then one local commit. --dry-run does it in a temporary copy.

Names: connection bird_<db>; dataset <code>_<old>; dimension <Code> <old>. Metrics, calculations and models keep their
names; a clash stops the import, and --rename-clashes gives the new one "<old> (<model>)". Labels and prose never change.
"""
import json, pathlib, re, shutil, subprocess, sys, tempfile, time
import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

G = pathlib.Path.home() / "go/src/github.com"
ONE = G / "diannewood/bird-models-cf8"
COMODEL = pathlib.Path.home() / ".cache/bc3/cmdx-venv/bin/comodel"
SML = ("connections", "datasets", "dimensions", "metrics", "calculations", "models")
Y = YAML(); Y.preserve_quotes = True; Y.width = 10**9; Y.indent(mapping=2, sequence=4, offset=2)


def die(*m): sys.exit("FAIL: " + " ".join(map(str, m)))
def git(r, *a): return subprocess.run(["git", "-C", str(r), *a], check=True, capture_output=True, text=True).stdout.strip()
def plain(p): return yaml.safe_load(pathlib.Path(p).read_text())
def rt(p): return Y.load(pathlib.Path(p).read_text())
def write(p, d):
    with open(p, "w") as f: Y.dump(d, f)


def block(n):
    if isinstance(n, (CommentedMap, CommentedSeq)):
        if len(n): n.fa.set_block_style()
        for v in n.values() if isinstance(n, CommentedMap) else n: block(v)


def inline(p):
    """Lines of `p` that open a non-empty inline map or list."""
    out, todo = [], [yaml.compose(pathlib.Path(p).read_text())]
    while todo:
        n = todo.pop()
        if isinstance(n, yaml.MappingNode): kids = [x for kv in n.value for x in kv]
        elif isinstance(n, yaml.SequenceNode): kids = n.value
        else: continue
        if n.flow_style and kids: out.append(n.start_mark.line + 1)
        todo += kids
    return sorted(out)


def sml_files(repo):
    fs = [f for f in git(repo, "ls-files", "-z").split("\0") if f]
    return [f for f in fs if f == "catalog.yml" or (f.split("/")[0] in SML and f.endswith((".yml", ".yaml")))]


def to_block(repo):
    if git(repo, "status", "--porcelain"): die(repo, "is not clean")
    n = 0
    for f in sml_files(repo):
        p = pathlib.Path(repo) / f
        if not inline(p): continue
        old = plain(p); d = rt(p); block(d); write(p, d); n += 1
        if json.dumps(plain(p), default=str) != json.dumps(old, default=str): die(f, "data changed")
        if inline(p): die(f, "still has inline YAML")
    print(f"{pathlib.Path(repo).name}: {n} of {len(sml_files(repo))} SML files rewritten, data identical, no inline YAML left")


def rename(d, m, where=""):
    """Apply the name maps `m` to every reference in one SML object. Works on plain and round-trip data alike."""
    if isinstance(d, list):
        for x in d: rename(x, m, where)
    if not isinstance(d, dict): return
    for k, v in list(d.items()):
        if k in ("dataset", "dimension", "connection_id") and isinstance(v, str):
            t = "connection" if k == "connection_id" else k
            if v not in m[t]: die(where, f"{k}: {v} names no {t} of this model")
            d[k] = m[t][v]
        elif k == "max_orphans":
            for i, key in enumerate(list(v)):
                ds, col = key.split(".", 1)
                if ds not in m["dataset"]: die(where, "max_orphans key", key)
                val = v.pop(key); new = f"{m['dataset'][ds]}.{col}"
                v.insert(i, new, val) if isinstance(v, CommentedMap) else v.__setitem__(new, val)
        elif k == "expression":
            new = re.sub(r"(?<![.\w])\[([^\]]+)\]\.", lambda x: f"[{m['dimension'].get(x[1], x[1])}].", v)
            new = re.sub(r"(?<!\w)\[Measures\]\.\[([^\]]+)\]", lambda x: f"[Measures].[{m['metric'].get(x[1], x[1])}]", new)
            for x in re.findall(r"(?<![.\w])\[([^\]]+)\]", new):
                if x != "Measures" and x not in m["dimension"].values(): die(where, f"cannot place [{x}] in the expression")
            if new != v: d[k] = new
        else: rename(v, m, where)


def rename_object(d, m, where):
    t = d["object_type"]; key = "metric" if t == "metric_calc" else t
    rename(d, m, where)
    if key in m: d["unique_name"] = m[key][d["unique_name"]]
    if t == "model":
        for i, x in enumerate(d.get("dimensions") or []): d["dimensions"][i] = m["dimension"][x]
        for x in d.get("metrics") or []: x["unique_name"] = m["metric"][x["unique_name"]]


def names(root):
    """(kind, name in lower case) -> file. sml-cli compares without case; four types share one set of names, metrics and calculations another."""
    seen = {}
    for p in sorted(pathlib.Path(root).glob("*/*/*.y*ml")):
        if p.parent.name not in SML: continue
        d = plain(p); k = "measure" if d["object_type"] in ("metric", "metric_calc") else "object"
        x = (k, d["unique_name"].lower())
        if x in seen: die("two objects named", d["unique_name"], ":", seen[x], "and", p)
        seen[x] = p
    return seen


SUITES = "models metrics relationships datasets dimensions hierarchies naming model-context calcs".split()


def validate(root, local=False):
    """comodel validate as JSON. The engine sometimes answers "Server not ready" for a while: then nothing was checked, so run it again."""
    for wait in (15, 30, 60, None):
        r = subprocess.run([str(COMODEL), "--json", "validate", "base", *(x for s in SUITES for x in (s, "--local"))] if local else [str(COMODEL), "--json", "validate"], cwd=root, capture_output=True, text=True)
        if wait is None or not re.search(r"Server not ready|ENGINE_UNREACHABLE", r.stdout): break
        print(f"engine not ready, again in {wait} s", file=sys.stderr); time.sleep(wait)
    return json.loads(r.stdout)


def section(cat, key): return next(e[key] for e in cat["model_context"] if key in e)


def cut(db, arm):
    """The catalog of one scratch build: the groups and this model's entry."""
    cat = plain(ONE / "catalog.yml"); full = rt(ONE / "catalog.yml")
    name = next((n for n, e in section(cat, "models").items() if any(x.get("source", "").startswith(f"bird_{db}/") for x in e)), None)
    if not name: die(f"catalog.yml has no models: entry for {db} (built already?)")
    if f"/inputs-cf{arm} " not in json.dumps(section(cat, "models")[name]): die(f"the entry of {name} names the inputs of another arm")
    models = section(full, "models")
    for n in list(models):
        if n != name: del models[n]
    full["unique_name"], full["label"] = f"{db}_catalog", db
    full["model_context"] = [e for e in full["model_context"] if "groups" in e or "models" in e]
    Y.dump(full, sys.stdout)


def run(arm, dry, clashes):
    src = G / f"diannewood/bird-models-cf{arm}"
    for r in (src, ONE):
        if git(r, "status", "--porcelain"): die(r, "is not clean")
    tmp = pathlib.Path(tempfile.mkdtemp()); one = tmp / ONE.name   # ONE itself changes only by the pull at the end
    subprocess.run(["git", "clone", "-q", str(ONE), str(one)], check=True)
    files = [f for f in sml_files(src) if f != "catalog.yml"]
    objs = {f: plain(src / f) for f in files}
    conn = [d for d in objs.values() if d["object_type"] == "connection"]
    model = [d for d in objs.values() if d["object_type"] == "model"]
    if len(conn) != 1 or len(model) != 1: die("expected one connection and one model in", src)
    db, name = conn[0]["database"], model[0]["unique_name"]
    code = arm.lstrip("0123456789"); Code = "ETF" if code == "etf" else code.capitalize()
    out = one / db
    if out.exists(): die(out, "exists")
    m = {t: {} for t in ("connection", "dataset", "dimension", "metric")}
    taken = {n for k, n in names(one) if k == "measure"}
    for f, d in objs.items():
        t, n = d["object_type"], d["unique_name"]
        if t == "connection": m[t][n] = f"bird_{db}"
        elif t == "dataset": m[t][n] = f"{code}_{n}"
        elif t == "dimension": m[t][n] = f"{Code} {n}"
        elif t in ("metric", "metric_calc"):
            m["metric"][n] = n
            if n.lower() in taken:
                if not clashes: die(f"{t} '{n}' is already in the repo; run again with --rename-clashes")
                m["metric"][n] = f"{n} ({name})"; print("renamed on a clash:", m["metric"][n])
    for t, x in m.items():
        for n in x.values():
            if len(n) > 63: die(f"{t} name over 63 characters: {n}")

    cat = rt(one / "catalog.yml"); intake = section(cat, "models")
    if name not in intake: die(f"catalog.yml has no models: entry '{name}'")
    entry = intake.pop(name); block(entry)
    write(one / "catalog.yml", cat)
    for f in files:
        d = rt(src / f); block(d); rename_object(d, m, f)
        want = objs[f]; rename_object(want, m, f)
        if d["object_type"] == "model":
            mc = d.setdefault("model_context", CommentedSeq())
            have = [json.dumps(e, default=str, sort_keys=True) for e in want.get("model_context") or []]
            new = [e for e in entry if json.dumps(e, default=str, sort_keys=True) not in have and not (
                e.get("source_type") == "warehouse" and any(x.get("source_type") == "warehouse" for x in mc))]
            for i, e in enumerate(new): mc.insert(i, e)
            want["model_context"] = json.loads(json.dumps(new)) + (want.get("model_context") or [])
        stem = pathlib.Path(f).stem
        if stem == plain(src / f)["unique_name"]: stem = d["unique_name"]
        to = out / pathlib.Path(f).parent / f"{stem}.yml"; to.parent.mkdir(parents=True, exist_ok=True)
        write(to, d)
        if json.dumps(plain(to), default=str, sort_keys=True) != json.dumps(want, default=str, sort_keys=True): die(to, "data differs from the build")
        if inline(to): die(to, "has inline YAML")
    for f in git(src, "ls-files", "brief", "context").splitlines():
        (out / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy(src / f, out / f)
    names(one)
    # The whole repo without the engine; the engine checks on the new database alone: a whole-repo run got the engine
    # killed for memory at 3 models (12-28).
    alone = tmp / "alone"; alone.mkdir(); shutil.copytree(out, alone / db)
    for f in ("catalog.yml", "build.yaml"): shutil.copy(one / f, alone / f)
    bad = 0
    for what, j in (("whole repo, no engine", validate(one, local=True)), (f"{db}, with the engine", validate(alone))):
        s = j["summary"]; print(f"{name}: {what}: {s['errors']} errors, {s['warnings']} warnings, {s['info']} info")
        for e in j["findings"]:
            if e["severity"] == "error": bad += 1; print("  ", e["code"], e["file"], e["message"][:200])
        bad += j["status"] == "error"
        (tmp / f"validate.{'engine' if what.startswith(db) else 'local'}.json").write_text(json.dumps(j))
    if bad: die("comodel validate; nothing is committed. The copy:", one)
    if dry: print("dry run:", one); return
    git(one, "add", "-A")
    git(one, "commit", "-qm", f"Add {name} from bird-models-cf{arm} at {git(src, 'rev-parse', '--short', 'HEAD')}\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
    git(ONE, "pull", "-q", "--ff-only", str(one), "main")
    print(f"{len(files)} SML files in {db}/, commit", git(ONE, "rev-parse", "--short", "HEAD")); shutil.rmtree(tmp)


a = sys.argv[1:]
if a[:1] == ["--block"]: to_block(a[1])
elif a[:1] == ["--validate"]: print(json.dumps(validate(a[1])))
elif a[:1] == ["--cut"]: cut(a[1], a[2])
elif a[:1] == ["--check"]:
    bad = [f"{p}:{n}" for p in sorted(pathlib.Path(a[1]).rglob("*.yml")) if ".git" not in p.parts for n in inline(p)[:1]]
    print("\n".join(bad)); print("BLOCK STYLE", "FAIL" if bad else "PASS"); sys.exit(bool(bad))
elif a and not a[0].startswith("-"): run(a[0], "--dry-run" in a, "--rename-clashes" in a)
else: sys.exit(__doc__)
