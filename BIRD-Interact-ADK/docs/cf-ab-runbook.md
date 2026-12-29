# Context Flow A/B builds: runbook

How to build two CoModel models of one BIRD database from two versions of a Context Flow
sheet, deploy them, and score them. Scripts: `scripts/cf_ab/`. First used for the CF-tips
test (tracker row `ARM-CF-TIPS`, 2026-12-18/19, sports_events). Every fix that test needed
is in the scripts or below; nothing depends on anyone remembering it.

## Once per machine

| What | Check | Fix |
|---|---|---|
| comodel CLI | `~/.cache/bc3/cmdx-venv/bin/comodel doctor` passes | `comodel login` |
| Canary agent LLM (B8 step 3 publishes a draft through Canary) | `comodel canary doctor`: `agent_llm` pass. `build.sh` stops if the doctor reports an error | Set `ATSCALE_MCP_CANARY_LLM_MODEL` and its key on the MCP service, then recreate it (below) |
| `run_warehouse_query` (designer measures; B8 step 5 parity) | it returns rows on connection `bird_<db>` | `scripts/add_golden_subgroups.sh` (needs `~/.cache/bc3/bird_reader.pw`) |
| MCP server entry | `~/.claude.json` has `mcpServers["atscale-local"]` | `build.sh` copies only that entry into a 600 file for the build |

**Canary LLM.** In the compose override that defines the `mcp` service, add:

```yaml
      ATSCALE_MCP_CANARY_LLM_MODEL: anthropic/claude-sonnet-5.5
      ATSCALE_MCP_CANARY_ANTHROPIC_API_KEY: "${CANARY_ANTHROPIC_API_KEY:-}"
```

Put `CANARY_ANTHROPIC_API_KEY=<key>` in the compose `.env`, then
`docker compose -p development-compose -f docker-compose.yml -f <override> up -d --no-deps mcp`.
The key is billed only when a Canary suite runs; publishing a draft calls no LLM. Without the
LLM, `publish-draft` fails with 503 `CANARY_UNREACHABLE`. Workaround:
`publish-draft --publisher atscale-kc-admin`. Reference: `AtScaleInc/mcp`
`docs/guides/enabling-comodel-and-canary.md`.

## Steps

1. **Sheets and inputs.** Put the two sheet versions in `$CF_WORK/sheets/{A,B}` and the brief
   (`inputs/brief/task_brief.json`, passed the firewall) and `inputs/deleted_ids.txt` beside them.
   For the AO bundle, run `scripts/cf_ab/ao_seed.py --export-only --keep-samples` into
   `$CF_WORK/ao_bundle_samples/`. `CF_WORK` defaults to `results/cf_tips_ab`.
2. **Repos.** Run `scripts/cf_ab/setup_repo.sh a`, then `... b`. This creates
   `diannewood/bird-models-cf{a,b}` with the inputs and the project permissions: MCP tools,
   canary publish/remove-draft only, `shasum`, the designer's `run_warehouse_query`, and the
   A10 gate in `tools/`.
3. **Build.** Run `scripts/cf_ab/build.sh a 14 b1`, then `... b 14 b1`, one at a time. Each is
   fenced and headless (Sonnet driver, Fable designer). Each prints its status, its cost and a
   `session_id`.
4. **If a build stops early.** `error_max_budget_usd` means it ran out of money; any other stop
   comes before B8 is done. Resume with
   `RESUME=<session_id> RESUME_PROMPT=scripts/cf_ab/resume.md scripts/cf_ab/build.sh a 4 r1`.
5. **Audit and compare.** Run `scripts/cf_ab/audit_session.py cfa $CF_WORK/cfa.b1.json` (exit 1
   on a fenced path, another model, or a forbidden comodel command), then
   `scripts/cf_ab/inventory.py <repo>/sports_events` for each arm.
6. **Deploy, one arm at a time.**
   `SML_SUBDIR=sports_events scripts/deploy_models_arm.sh cfa "Sports Events CFA"`. It runs
   the A8 and A10 gates and restarts the engine for about a minute.
7. **Backend.** Add `atscale_cf<v>` to `config/environment_backends.yaml` if it is missing, then
   run **`scripts/start_services.sh`**. The services read that file only at startup.
8. **Score (Sonnet only).**
   `.venv-adk/bin/python -m orchestrator.runner --mode a-interact --databases sports_events --backend atscale_cfa --tasks <list> --repeat 2 --concurrency 4 --output $CF_WORK/eval_cfa.json`.
   Score only the tasks where the two models differ (`M_` tasks never run on atscale).
9. **Undeploy.** Run
   `~/go/src/github.com/AtScaleInc/bird-atscale-models/utilities/undeploy_catalog.sh bird_models_cfa`,
   then deploy and score the other arm.

## Catalog-only build (any database)

The SML repo starts as `catalog.yml` alone. The catalog names two Context Flows and their inputs: `warehouse`
(structure, with an Auto Ontology bundle seeded with no query log), then `bird` (content). The build creates everything else.
One arm is one database: lower-case letters and digits, e.g. `3solar`. Every script reads the database and the model
name from the arm's `catalog.yml`. `retail_ops` and `saxo_bank` have no BIRD tasks, so step 3 stops on them.

1. `scripts/cf_ab/scratch_setup.sh <arm> <database>`: creates `diannewood/bird-models-cf<arm>` with `catalog.yml` only, and copies
   the sheets. The catalog is cut from `diannewood/bird-models-cf8/catalog.yml` (see "The single repo"): the Context Flow group and
   the entry of this model. The group pins the commit of the sheets, which must be on GitHub.
2. `scripts/cf_ab/ao_up.sh <arm>`: starts Auto Ontology. Last line `AO READY`. Each database has its own store. The models are
   the ones in Auto Ontology's `.env`. It also checks the reranker, which is optional: `rerank (optional): down` still ends `AO READY`.
3. `scripts/cf_ab/scratch_inputs.sh <arm>`: writes `~/.cache/bc3/inputs-cf<arm>`: the BIRD files, a fresh brief, the
   deleted ids and the withheld ids, and a fresh no-log AO bundle. A reranker that is down is skipped, and `bundle.yaml` records `rerank: up` or
   `skipped`. `bundle_check.py` fails a bundle that holds anything from a query log. `AO_BUNDLE=<dir>` copies an existing bundle of the
   same database instead.
4. `PROBE=1 scripts/cf_ab/scratch_build.sh <arm>`: isolation check on Haiku, under $0.01. Expected: no instructions,
   no memory, no memory tools, and the subagents `designer`, `fixer`, `profiler`.
5. `scripts/cf_ab/scratch_build.sh <arm> 30 b1`: the build (cap $30). It ends with `GATES PASS` or `GATES FAIL`: the script runs
   all three gates itself, whatever the build reported. `RESUME=<session_id> scripts/cf_ab/scratch_build.sh <arm> 4 r1`
   resumes it.
6. `scripts/cf_ab/audit_session.py cf<arm> results/cf<arm>/cf<arm>.b1.json` and `scripts/cf_ab/inventory.py <repo>`. The audit lists
   memory commands the permissions refused, and does not count them as hits. Its tests: `scripts/cf_ab/tests/test_audit.py`.
7. `scripts/cf_ab/close.py <arm> <database> <ok|failed> <resumes> "<note>"`: commits the build, writes the ledger row of the batch and runs
   `cf8_import.py`, which adds the model to the single repo.

`scripts/cf_ab/next.sh <arm> <database>` runs steps 1 to 4. `scripts/cf_ab/post.sh <arm> <tag>` runs step 6 with a level print, a text
search on the withheld entries and the block-style check.

### The single repo

`diannewood/bird-models-cf8` (local only, no remote) holds every model of the batch, one folder per database, under one `catalog.yml`:

| `model_context` section | Holds |
|---|---|
| `groups:` `bird_cf8` | The two Context Flows, shared by every model |
| `models:` | One entry per model not yet built: the group, its warehouse connection, its inputs folder and its name. The build moves it into the model file |

`cf8_import.py <arm>` copies a committed build into `<database>/`. Unique names must hold for the whole repo, so it renames connections
(`bird_<database>`), datasets (`<code>_<name>`) and dimensions (`<Code> <name>`) and rewrites every reference. Labels, attributes and
metrics keep their names, so a query does not change; the new dimension and dataset names show as group headings in
`explore_columns`. It checks that the data is otherwise identical, that no inline YAML is left and that no name repeats, runs the engine-free
checks on the whole repo and the engine checks on the new database, then commits. `--dry-run` leaves the repo alone.

`comodel validate` on the whole repo, or several at once, can get the engine killed for memory (exit 137; seen at 3 models with a 13.6 GB
Docker VM). The engine restarts by itself; until then it answers 502, 503 or "Server not ready".

To deploy and score, the single repo needs a GitHub remote and a backend entry first.

| Item | Where |
|---|---|
| Permissions, subagents, split script, A10 gate | `~/.cache/bc3/harness-cf<arm>`, copied from `scripts/cf_ab` at each build; never in the repo. The leakage and parity gates go there too, from the sheets. Their tests: `scripts/cf_ab/tests` |
| File fence | Denies `~/.claude/projects`, `~/.claude/CLAUDE.md`, the source trees (ADK, AtScaleInc, diannewood, sml-contextflows, Auto Ontology), the comodel source `src-cmdx` (its tests hold BIRD solutions) but for its plugin folder, and every other arm's sheets, inputs and harness |
| Readable-files check | `readable.py`, before every build and probe, no LLM call. Copies `sml-model-memory` with its ETF example turned into a retail one and without `inputs-bird.md`, copies the A10 gate without comments, scans those, the sheets and every harness script, then fails on any path the audit would report or any BIRD database name |
| Leakage gate | `leak_gate.py`, extracted at each build from the sheets' `bird/bird-leakage.md`: masked phrases, question text, task ids, withheld KB entries, pairs of neighbouring words that only a withheld entry holds, and each withheld entry's inputs compared with its numbers. An open entry may state its own cutoff. A withheld entry with no B6 note fails; `UNCHECKED` entries (also counted beside `GATES PASS`) need a look by hand. Run by the build (B8 step 7) and again by the script |
| A10 wrapper | `a10_gate.py`: runs the A10 gate unchanged, but leaves out verbatim quotes of KB entries that are not withheld. The deploy script uses it when the arm has `withheld_ids.txt` |
| Parity gate | `parity_gate.py`, extracted at each build from the sheets' `warehouse/parity-check.md`: `--list` prints the lines `context/parity.tsv` needs, from the model's relationships and its KB flags and bands (`values`); without it, the script fails on a missing line, a `fail`, checksums that are missing or differ, or a gap reason W8 does not list. The records of `cf5hulu` and earlier have no checksums and fail. It checks the record, not the numbers |
| Deleting an SML file | `drop_sml.py "<path>"`: the build may not run `rm`. `split_sml.py` prints names over 63 characters |
| Context and cache | `scratch_build.sh` turns automatic summaries off and gives sub-agents a 1-hour prompt cache |
| MCP memory | The four `memory_*` tools are denied in the settings and on the command line |

The A/B scripts above (`setup_repo.sh`, `build.sh`, arms `a` and `b`) build `sports_events` only. `build.sh` has the same
deny list and `PROBE=1`, but not the `src-cmdx` fence, the readable-files check or the new gates.

## Known failures

| Symptom | Cause | Fix |
|---|---|---|
| Build ends after a few dollars with questions for the user | headless driver stopped to ask | the driver now forbids asking. Resume with `resume.md` |
| `error_max_budget_usd` | cap too low: 12-19 builds cost $9 to $13.50 | default cap is now 30: `cf4fake` cost $25.24 with its resume |
| `publish-draft` 503 `CANARY_UNREACHABLE` | Canary has no agent LLM | "Canary LLM" above |
| Fixer refused `shasum` | not allowed in the project | `setup_repo.sh` allows it |
| A10 FAIL at deploy | a masked KB cut-off is published | the build now runs the gate in B8 step 7. Fix the model, never the gate. `SKIP_A10=1` deploys anyway, only if the run drops every task the gate names |
| `NOT CLEAN <file>:<line>` before the build starts | a sheet or the skill names a fenced path or another BIRD model | fix the sheet, or add the wording to `SWAP` in `readable.py`. Never loosen the audit pattern |
| `LEAK FAIL` | a masked phrase, question text or a task id is published | resume: `designer` rewords it. Never the gate |
| A10 NAMED fires on a masked term that has no number | gate false positive, fixed 12-20 in `bird-models-v12` `eb37f9e` | update that checkout |
| Every task 500 at `init_session`, "Unknown environment backend" | backend added while services ran | `scripts/start_services.sh`. Move the empty result files aside |
| `sml-cli validate` cannot find `catalog.yml` | catalog sits in a subfolder | `SML_SUBDIR=<db>` |

## Versions set up on 2026-12-28 (batch `cf8`)

MCP `model-memory-bird-combined-8c7a4afc`; comodel CLI and plugin built from the same commit into `~/.cache/bc3/src-cmdx` (`git archive`),
`dist` (`uv build --wheel packages/comodel`) and `cmdx-venv`; engine `engine:develop` revision `3042afb`. The earlier copies are kept
beside them with the suffix `-bfb7e342`. `scripts/cf_ab/watch_build.py <arm>` reads a running build's transcripts and prints `STOP`
when a failed tool call names the stack.

## Versions used on 2026-12-19

| Component | Version |
|---|---|
| MCP | `ghcr.io/atscaleinc/mcp:model-memory-bird-combined-bfb7e342` (reports `dev`) |
| comodel CLI | 0.3.0 |
| Engine | `engine:develop` 43.0.0-3252 (`72fe548`) |
