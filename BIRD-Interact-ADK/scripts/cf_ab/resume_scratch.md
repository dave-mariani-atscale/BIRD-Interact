Continue the build from where it stands. Do not ask me: the designer makes every design decision, following the sheets.
1. Run `comodel --json validate` to see the current state.
2. If it fails on a design matter, call `designer` once more with the errors (paths, not content); it decides and
   edits the split SML files directly. Do not run the split script again. Then `fixer`, at most 3 rounds.
3. When `comodel validate` exits 0, run bird B8 steps 2 to 7 in order, yourself, with the MCP tools (step 3 is
   `comodel canary publish-draft`; `run_query` reads the draft under the `schema` it prints; `run_query` on the draft
   and `run_warehouse_query` on connection `bird_sports_events` for step 5, which also makes the comparisons
   sql-queries Q8 asks of a no-log build). A failing step goes back to `designer` (decision) or `fixer` (mechanical) once.
4. Step 7 includes `python3 @HD@/a10_gate.py @HD@ @IN@/withheld_ids.txt --model-dir . --brief brief/task_brief.json --kb
   @IN@/bird-interact-full/sports_events/sports_events_kb.jsonl` and `python3 @HD@/leak_gate.py --model-dir . --kb
   <the same KB file> --withheld @IN@/withheld_ids.txt`. A FAIL goes to `designer`. `python3 @HD@/parity_gate.py .` checks that step 5 is
   complete; a FAIL means it is not finished. Never edit a gate.
5. Step 6 also runs sql-queries Q8 step 6, no-log coverage: every `data_layer` table, `foreign_keys` pair, AO term
   of a modelled table and column of a modelled table has an object with its `source`, is a dataset column Q4 leaves
   without an object, or is in a Q6 note. Report the count of each.
6. Last, remove the draft with `comodel canary remove-draft <catalog_id>` (the id publish-draft printed).
Keep your final report short. Report each B8 step as passed, failed or not run, with numbers.
