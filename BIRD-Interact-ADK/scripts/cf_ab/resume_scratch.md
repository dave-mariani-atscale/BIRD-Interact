Continue the build from where it stands. Do not ask me: the designer makes every design decision, following the sheets.
1. Run `comodel --json validate` to see the current state.
2. If it fails on a design matter, call `designer` once more with the errors (paths, not content); it decides and
   edits the split SML files directly. Do not run the split script again. Then `fixer`, at most 3 rounds.
3. When `comodel validate` exits 0, run bird B8 steps 2 to 7 in order, yourself, with the MCP tools (step 3 is
   `comodel canary publish-draft`; `run_query` reads the draft under the `schema` it prints; `run_query` on the draft
   and `run_warehouse_query` on connection `bird_@DB@` for step 5, which also makes the comparisons
   warehouse W8 step 5 lists). A failing step goes back to `designer` (decision) or `fixer` (mechanical) once.
4. Step 7 includes `python3 @HD@/a10_gate.py @HD@ @IN@/withheld_ids.txt --model-dir . --brief brief/task_brief.json --kb
   @IN@/bird-interact-full/@DB@/@DB@_kb.jsonl` and `python3 @HD@/leak_gate.py --model-dir . --kb
   <the same KB file> --withheld @IN@/withheld_ids.txt`. A FAIL goes to `designer`. `python3 @HD@/parity_gate.py --list .` prints
   every line `context/parity.tsv` needs, `python3 @HD@/parity_gate.py .` checks them; a FAIL means step 5 is not finished.
   Never edit a gate, and never leave out a check to save budget. `python3 @HD@/drop_sml.py "<path>"` deletes an SML file.
5. Step 6 also runs warehouse W8 step 6, coverage. Report the count of each.
6. Last, remove the draft with `comodel canary remove-draft <catalog_id>` (the id publish-draft printed).
Keep your final report short. Report each B8 step as passed, failed or not run, with numbers.
