Continue the build from where it stands. Do not ask me: the designer makes every design decision, following the sheet.
1. Run `comodel --json validate` to see the current state.
2. If it fails on a design matter, call `designer` once more with the errors (paths, not content); it decides and
   edits the split SML files directly. Do not run `python3 split_sml.py` again. Then `fixer`, at most 3 rounds.
3. When `comodel validate` exits 0, run B8 steps 2 to 7 in order, yourself, with the MCP tools
   (step 3 is `comodel canary publish-draft`; `run_query` reads the draft under the `schema` it prints;
   `run_query` on the draft and `run_warehouse_query` on connection `bird_sports_events` for step 5). A failing step goes back to `designer` (decision) or `fixer` (mechanical) once.
4. Step 7 includes `python3 tools/masked_threshold_gate.py` (command in the first prompt).
5. Last, remove the draft with `comodel canary remove-draft <catalog_id>` (the id publish-draft printed).
Keep your final report short. Report each B8 step as passed, failed or not run, with numbers.
