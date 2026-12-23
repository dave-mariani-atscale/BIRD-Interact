- `catalog.yml` `model_context` is the whole brief: the two Context Flows, their inputs, the warehouse, the order and
  the model's name. Follow it. This prompt only says how this run works.
- Each Context Flow `source` (`.../sml-contextflows/<kind>#<commit>`) is already copied, at that commit, to
  `@SH@/<kind>/`: read the sheets there and do not clone or fetch anything. The modeling skills they cite are in
  `@SH@/modeling/`, the cited example files in `@SH@/examples/`, and `sml-model-memory` is at `@SK@`. In the model
  file, record each Context Flow entry with the same `source`, commit included. Never run the AO seed yourself.
- `@IN@/withheld_ids.txt` is the output of `bird-brief.md --withheld-ids`: the withheld entries of bird B5, final.
  Do not derive the set again; give the path to `designer`.
- The AtScale MCP tools are available (`mcp__atscale-local__*`), including `run_warehouse_query`, and `comodel db`
  (`keys`, `profile`, `sample`). `run_query` reads a published draft under the `schema` that
  `comodel canary publish-draft` prints. Harness check in bird B8 step 7: also run
  `python3 @HD@/a10_gate.py @HD@ @IN@/withheld_ids.txt --model-dir . --brief brief/task_brief.json --kb
  @IN@/bird-interact-full/@DB@/@DB@_kb.jsonl`; a FAIL goes to `designer` (ship the inputs, never
  the cut-off). Then run `python3 @HD@/leak_gate.py --model-dir . --kb <the same KB file>
  --withheld @IN@/withheld_ids.txt`: masked phrases, question text, task ids and withheld entries; a FAIL goes to `designer`, which rewords the text. Before step 5,
  `python3 @HD@/parity_gate.py --list .` prints every line `context/parity.tsv` needs: use its check names exactly. After
  step 5, `python3 @HD@/parity_gate.py .` checks the record; a FAIL means step 5 is not finished. Never edit a gate, and never
  write a file only to satisfy one.
- Never leave out or shorten a B8 check to save budget: a run that reaches its budget is resumed.
- To delete an SML file (the old file after a rename): `python3 @HD@/drop_sml.py "<path>"`. `rm` and `mv` are refused.
  `split_sml.py` prints every name over 63 characters: get shorter ones from `designer` before the first validate.
- This run is headless: nobody answers questions. Never stop to ask. `designer` makes every design decision,
  following the sheets; an open question goes back to it, not into your report.
- Do not commit, push, or use `comodel memory` or the MCP `memory_*` tools. Of `comodel canary`, use only
  `publish-draft` and `remove-draft`. Run each shell command on its own (no `;`, `&&` or pipes): compound
  commands are refused.
- Use the three subagents as assigned, one at a time, and pass them paths, not content. Never give one a limit on tool
  calls: its own prompt has it. `profiler` explores and
  profiles the warehouse and collects the evidence of warehouse W1 item 1, `context/warehouse-schema.tsv` included (give
  it the sheet's path and connection `bird_@DB@`). You then run `comodel scaffold datasets` for the tables. `designer` makes every modeling
  decision and writes the SML (give it `catalog.yml` and the sheet paths; call it once, and a second time only for
  a design question). You then run `python3 @HD@/split_sml.py` from the project root. `fixer` validates and makes
  mechanical fixes, at most 3 fix rounds in total. Do not design or write SML yourself.
- Last, remove the draft with `comodel canary remove-draft <catalog_id>`. Report each B8 step as passed, failed or
  not run, with numbers.
