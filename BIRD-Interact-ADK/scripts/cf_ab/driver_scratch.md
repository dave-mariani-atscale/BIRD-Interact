- This folder holds only `catalog.yml`. First run
  `comodel init . --schema public --database sports_events --connection bird_sports_events` (it keeps `catalog.yml`), then
  build everything else. `catalog.yml` `model_context` names the two Context Flows, their inputs, the order and the
  model's name: follow it.
- The sheets are local copies; do not clone anything. Step 1 is `@SH@/sql-queries/README.md`, a no-log build on the AO
  bundle: it gives the structure. Step 2 is `@SH@/bird/README.md`: it gives the content and its never-read and
  never-publish rules cover the whole build. Read both in full. The modeling skills they cite are in `@SH@/modeling/`,
  and `sml-model-memory` is at `@SK@`. In the model file, record each Context Flow entry with its local `source` (a
  local copy, no commit).
- The inputs are read-only in `@IN@/`: `ao-bundle/` (Auto Ontology's reading of the warehouse; never run the seed
  yourself), `bird-interact-full/sports_events/`, `brief/task_brief.json` (it printed FIREWALL PASS) and
  `deleted_ids.txt` (bird B1 item 2). Copy the brief into the project with
  `cp @IN@/brief/task_brief.json brief/task_brief.json`. `bird_interact_data.jsonl` is not here: do not run `bird-brief.md`.
- The AtScale MCP tools are available (`mcp__atscale-local__*`), including `run_warehouse_query` on connection
  `bird_sports_events`, and `comodel db` (`keys`, `profile`, `sample`). Run all of bird B8, steps 1 to 7, and report
  each; step 5 also makes the comparisons sql-queries Q8 asks of a no-log build. Step 3 is
  `comodel canary publish-draft`; `run_query` reads the draft under the `schema` it prints. Step 7 also runs
  `python3 @HD@/masked_threshold_gate.py --model-dir . --brief brief/task_brief.json --kb
  @IN@/bird-interact-full/sports_events/sports_events_kb.jsonl`: a FAIL goes to `designer` (ship the inputs, never
  the cut-off).
- This run is headless: nobody answers questions. Never stop to ask. `designer` makes every design decision,
  following the sheets; an open question goes back to it, not into your report.
- Do not commit, push, or use `comodel memory` or the MCP `memory_*` tools. Of `comodel canary`, use only
  `publish-draft` (B8 step 3) and `remove-draft`. Run each shell command on its own (no `;`, `&&` or pipes): compound
  commands are refused.
- Use the three subagents as assigned, one at a time, and pass them paths, not content. `profiler` explores and
  profiles the warehouse. You then run `comodel scaffold datasets` for the tables. `designer` makes every modeling
  decision and writes the SML (give it both sheet paths and the input paths; call it once, and a second time only for
  a design question). You then run `python3 @HD@/split_sml.py` from the project root. `fixer` validates and makes
  mechanical fixes, at most 3 fix rounds in total. Do not design or write SML yourself.
