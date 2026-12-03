# Opus 5.5 vs Sonnet 5, modified harness (2026-11-13 sweep)

Analysis of why the Opus 5.5 agent (Sonnet 5 simulator) beat the 10-06 Sonnet 5 agent on the
modified harness, on phase 1 and especially phase 2. Run every script from the
`BIRD-Interact-ADK` root; they read run files from `results/` (gitignored, local only):

| Arm | Files |
|---|---|
| Opus 5.5, AtScale | `results/mh_opus55_sonnet5_20261113_rep{1,2,3}_merged.json` |
| Sonnet 5, AtScale | `results/mh_sonnet5_rule_rep{1,2,3}_merged.json` |
| Opus 5.5, raw | `results/mh_opus55_raw_20261113_rep{1,2,3}_merged.json` |
| Sonnet 5, raw | `results/full0908_raw_run0{1,2,3}*.json` |

The census scripts and `p1_gap.py` also read census revision 5 from
`~/workspace/atscale/bird-atscale-models-no-gold-930/census/census_rev5_final.json`.

| Script | Question |
|---|---|
| `p1_gap.py` | Phase-1 gap by arm, on all 410 Query tasks, the achievable ones and census T1/T2; paired per run |
| `p2_gap.py` | Phase 2 as P1 x conversion; classifies every P1-pass task's phase 2 |
| `p2_paired.py` | Phase 2 on tasks both models passed in phase 1 in the same run (no selection bias) |
| `p2_behavior.py` | Phase-2 behaviour on that paired set (asks, submits, budget) |
| `p2_cases.py OUT` | Dumps the tasks only Opus converted in phase 2, for reading |
| `census_recheck.py` | Which census-"unsolvable" tasks each arm passed, and how often |
| `census_rebase.py` | Adjusted rates if census rev5 retires the tasks these runs passed |

`opus_only_p2_categories.tsv` is the hand classification of the `p2_cases.py` dump
(run, task, category, whether each model asked, whether Sonnet saw the right answer, evidence).
