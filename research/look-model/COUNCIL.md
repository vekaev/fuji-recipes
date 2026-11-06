# Council ledger

Independent reviews after `t3dotgg/tstack`'s `council`: one strong reviewer per provider, read-only, a score out of 10,
fixes, then a fresh round. Two providers here (Claude, OpenAI `gpt-5.6-terra`): no Gemini is reachable, and the Codex login
refuses the top model. Findings are checked by the orchestrator before anything changes. Keep scope tight.

`council.sh <round>` runs the OpenAI side. Round scores: how much the setup can be trusted to lead to a high-accuracy model.

| Round | Claude | OpenAI |
|---|---|---|
| 1 (2026-11-05) | 4/10 | 3/10 |

## Findings

| Id | From | Severity | Claim | Verified | Outcome |
|---|---|---|---|---|---|
| R1-1 | both | blocker | Eval scenes nearly one picture: 10 of 12 owners from one 28-minute session; little greenery, skin or warm light | yes: sessions counted | built: val2 and test2 from the owner's export (`scenes2.py`), not yet scored |
| R1-2 | Claude | blocker | Mean ΔE deflated by black pixels (44% near black; random pairs 6.55 all, 9.92 lit), ≤ 3 uncalibrated | yes: measured | fixed for the mean: `score2.py`; threshold open: owner's blind A/B |
| R1-3 | Claude | blocker | Nothing tests real example photos; other photos were squashed | squash yes (code) | loader fixed: `common.load_photo`; open: wild set from Wikimedia and `samples/` |
| R1-4 | both | should | Predictors ignore the owner's RAWs; build analysis by synthesis | yes: `dino.py` reads refs only | tried: `critic.py`. Ranking by the critic loses (lit 6.39, with camera check 5.86, vs dino1 5.16), though the pool holds far better answers (1.55 vs 3.83 on held sessions). Choosing is the open problem |
| R1-5 | Claude | should | Scene diversity is the real shortage (about 5 effective sessions) | sessions yes | open: export's new sessions; FiveK only as a test because of its licence |
| R1-6 | Claude | should | Proxy misses its bar; val error rises with training; fine-setting labels on synthetic looks may be noise | rise yes: 2.61 → 2.81 | check on held sessions done: lit 3.71, Lab loss 3.49. The real gap is about 3.5 on lit pixels, not 2.3; the fingerprint theory had no effect |
| R1-7 | OpenAI | should | Synthetic recipes skip the ban (Claude: 1.7% near val) | yes: code | fixed: `synth-recipes.json`, frozen by `jobs.py pool` |
| R1-8 | OpenAI | should | Score copies grain, sharpness, NR from the truth; model never predicts them | yes: code | open: state it in PLAN; predict and judge texture apart before shipping |
| R1-9 | OpenAI | should | Promotion rule not followed: DINO within noise yet followed up | partly: round 3 is its two-seed check | fixed: decisions recorded in `results.tsv` |
| R1-10 | Claude | should | `compare.py` treats cases as independent though they share 12 scenes | yes: code | fixed: two-way bootstrap (cases and scenes) in `compare.py` |
| R1-11 | Claude | nit | Bad train scenes (misaligned decodes, near black) | yes: 11 found | fixed: `train-bad-scenes.json` |
