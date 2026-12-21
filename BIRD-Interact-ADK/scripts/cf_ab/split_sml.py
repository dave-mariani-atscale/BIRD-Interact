"""Run from the project root. Split design/*.txt bundles into SML files. A `### FILE: <path>` line starts each file."""
import pathlib, re, sys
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
print(f"wrote {len(seen)} files")
