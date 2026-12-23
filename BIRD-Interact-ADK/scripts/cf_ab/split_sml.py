"""Run from the project root. Split design/*.txt bundles into SML files. A `### FILE: <path>` line starts each file."""
import pathlib, re, sys
import yaml
root = pathlib.Path.cwd().resolve()
seen = {}
for b in sorted((root / "design").glob("*.txt")):
    parts = re.split(r"(?m)^### FILE: *(.+?) *$\n?", b.read_text())
    for path, body in zip(parts[1::2], parts[2::2]):
        out = (root / path).resolve()
        if root not in out.parents or out.suffix not in (".yml", ".yaml"):
            sys.exit(f"{b.name}: refused path {path}")
        if path in seen:
            print(f"duplicate: {path} in {seen[path]} and {b.name}")
        seen[path] = b.name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body.strip() + "\n")
def names(o):
    if isinstance(o, dict):
        yield from [str(v) for k, v in o.items() if k == "unique_name"]
        o = list(o.values())
    for v in o if isinstance(o, list) else []:
        yield from names(v)
def load(p):
    try:
        return yaml.safe_load((root / p).read_text())
    except yaml.YAMLError as e:
        print(f"NOT YAML: {p}: {str(e).splitlines()[0]}")
long = sorted({n for p in seen for n in names(load(p)) if len(n) > 63})
for n in long:
    print(f"NAME TOO LONG ({len(n)} of 63 characters): {n}")
print(f"wrote {len(seen)} files" + (f"; {len(long)} name(s) too long: `designer` shortens them before validation" if long else ""))
