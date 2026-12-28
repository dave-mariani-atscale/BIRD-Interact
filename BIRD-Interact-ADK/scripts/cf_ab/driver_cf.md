- This project's `catalog.yml` `model_context` names the bird Context Flow. Its sheet is the local copy at
  `@SH@/bird/README.md`, with `bird-brief.md` beside it and the modeling skills it cites in `@SH@/modeling/`. Read the
  sheet in full and follow it as the rule set; do not clone anything. The `sml-model-memory` skill it cites is at
  `@SK@`. In the model file's Context Flow entry, use `source: @SH@/bird` (a local copy, no commit).
- Inputs: the BIRD-Interact files in `inputs/bird-interact-full/sports_events/` (read-only); the brief,
  `brief/task_brief.json` (it printed FIREWALL PASS); the deleted ids (B1 item 2), the one line in
  `inputs/deleted_ids.txt`. `bird_interact_data.jsonl` is not here: do not run `bird-brief.md`. The AO bundle is
  `inputs/ao-bundle/`.
- The AtScale MCP tools are available (`mcp__atscale-local__*`), including `run_warehouse_query` on connection
  `bird_sports_events`, and `comodel db` (`keys`, `profile`, `sample`). Run all of B8, steps 1 to 7, and report each.
  Step 3 is `comodel canary publish-draft`; `run_query` reads the draft under the `schema` it prints. Step 7 also runs
  `python3 tools/masked_threshold_gate.py --model-dir . --brief brief/task_brief.json --kb
  inputs/bird-interact-full/sports_events/sports_events_kb.jsonl`: a FAIL goes to `designer` (ship the inputs, never
  the cut-off).
- This run is headless: nobody answers questions. Never stop to ask. `designer` makes every design decision,
  following the sheet; an open question goes back to it, not into your report.
- Use the exact `model_unique_name` from `build.yaml`. Do not commit, push, or use `comodel memory` or the MCP `memory_*` tools. Of
  `comodel canary`, use only `publish-draft` (B8 step 3) and `remove-draft`. Run each shell command on its own (no `;`, `&&` or pipes): compound commands are refused.
- Use the three subagents as assigned, one at a time, and pass them paths, not content. `profiler` explores and profiles
  the warehouse. You then run `comodel scaffold datasets` for the tables. `designer` makes every modeling decision and
  writes the SML (give it the sheet path and the input paths; call it once, and a second time only for a design
  question). You then run `python3 split_sml.py`. `fixer` validates and makes mechanical fixes, at most 3 fix rounds in
  total. Do not design or write SML yourself.
