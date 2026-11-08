# Council ledger

Independent reviews after `t3dotgg/tstack`'s `council`: one strong reviewer per provider, read-only, a score out of 10,
fixes, then a fresh round. Two providers here (Claude, OpenAI `gpt-5.6-terra`): no Gemini is reachable, and the Codex login
refuses the top model. Findings are checked by the orchestrator before anything changes. Keep scope tight.

`council.sh <round>` runs the OpenAI side. Round scores: how much the setup can be trusted to lead to a high-accuracy model.

| Round | Claude | OpenAI |
|---|---|---|
| 1 (2026-11-05) | 4/10 | 3/10 |
| 2 (2026-11-06) | 5/10 | 3/10 |
| 3 (2026-11-06) | 5/10 | 4/10 |
| 4 (2026-11-06) | 5/10 | not run: the owner's Codex allowance ran out, until Dec 5 |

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
| R2-1 | Claude | blocker | val2's refs were mostly the old session; ref source confounded with recipe DR; 60 of 80 recipes asked for a DR the owners can't show | yes: `make()`, tags | fixed before any score: new ref days, two new and one old per case, recipes at DR100 |
| R2-2 | OpenAI | blocker | No score on val2; wild can't run | yes | fixed: wild built from library samples, val2 scored from now on, old val kept as the DR stratum |
| R2-3 | Claude | should | DR head is dead: 80 of 80 val answers say DR100 | noted, unmeasured | open: DR400 from Sep 26 in training, then rescore; swap DR to truth to measure it |
| R2-4 | Claude | should | Portrait rotation wrong for EXIF Orientation 6 | yes: tag 6 on DSCF2317, 3 of 371 old scenes | fixed: `common.exif_orientation`; re-screen all scenes after rendering |
| R2-5 | both | should | Argmin over a wide pool is winner's curse; predicted gain correlates -0.26 with real gain; gating loses at every threshold | from Claude's join, not re-run | parked: critic branch closed for now; no more ranking work without a new chooser |
| R2-6 | Claude | should | Bootstrap should resample days on val2 | yes: 5 days | fixed in `compare.py` |
| R2-7 | Claude | should | Thresholds uncalibrated | known | done Nov 7: the owner's blind test, "same look" 50% at ΔE 3.2, P(same) reported (`blind.py`) |
| R2-8 | Claude | idea | Unprocess many public photos into simulator inputs for scene variety | untested | gate failed: unprocessed inputs are 4.6-5.4 from the true decode through the simulator, against its own 3.5 (`public.py gate`; decode with borrowed facts alone is 4.6). Nothing downloaded. Parked |
| R2-9 | OpenAI | should | Train a chooser directly on camera-rendered candidates | plausible | declined for now: the reasons in R2-5 and the simulator gap come first |
| R3-1 | Claude | blocker | `--degrade` crashes on MPS and a missing model would log 99s | yes: code path; reviewer ran it 40 of 40 | fixed: resize without area mode; scoring refuses a missing model |
| R3-2 | Claude | blocker | The 4.14 "real gain" is confounded: `synth.py` reads scenes.json live, so r5 saw more simulator scenes than r4; mid is confounded with seed | yes: timeline; val shows no gain | corrected in results.tsv; round 6 runs same data, same steps, two seeds |
| R3-3 | both | should | `compare.py`: days only reweight cases, so errors are understated | yes: code | fixed: per-scene results stored, recipes and days drawn together; older runs say so |
| R3-4 | Claude | should | Round 6 lacked a no-mid arm and second seeds; time budgets give unequal steps | yes | fixed: fixed step counts, arms in pairs of seeds |
| R3-5 | Claude | should | Simulator scenes gated on DR: 81% of looks from two sessions | yes: `synth.py` | fixed behind `--wide`: half of DR200/400 recipes go on any scene, labelled DR100 |
| R3-6 | Claude | should | Wild fails on scene chroma and labels: real refs 18.5 vs 9.4 chroma; wild-002's label doesn't match its samples | partly: reviewer's measurements; contact sheet agrees | testing: chroma augmentation behind `--wide`; don't decide on the 7 library cases; Commons set being built |
| R3-7 | Claude | should | Prior arm pre-biased by random cases | yes: 37 of 80 random | the `real` subset decides that arm |
| R3-8 | OpenAI | should | `load_photo` ignores EXIF orientation | yes: code; no ref has a tag today | fixed |
| R3-9 | OpenAI | should | Wild labels aren't traceable | yes | Commons set with EXIF labels, split by photographer |
| R3-10 | OpenAI | should | Texture and detail unjudged | known (R1-8) | open before shipping |
| R3-11 | Claude | nit | Aug 15 is 156 of 240 val2 refs; test2's Aug 5 touches train Aug 6 | yes for refs; the second is a suspicion | recorded as limits: val2 has been looked at too often to rebuild; check Aug 5 against Aug 6 before test2 |
| R4-1 | Claude | blocker | 11 of 40 wild2 cases defective: mixed looks, a print scan, title cards, invented H/S, guessed Acros filters | yes for the ones viewed (035, 016, 026, 019) | clean list frozen before round 6's scores; `compare.py` reports both |
| R4-2 | Claude | blocker | No proven colour gain on wild2; five mono cases supply 61% of the gain, mostly B&W detection | yes: compare output | lead with clean colour |
| R4-3 | Claude | should | Prior built but never trained | yes: `round6.sh` | round 7 |
| R4-4 | Claude | should | `--wide` bundles chroma and DR relabelling | yes | round 7 splits it if `--wide` helps |
| R4-5 | Claude | should | wild2's photos are one photographer's; refs barely track truth renders (b .38 vs .88) | photographer yes, correlations from reviewer | a limit to report |
| R4-6 | Claude | should | No pre-registered winner rule; wild2 will become a tuning set; old val costs an hour | yes | winner: clean colour on wild2, val2 as a guard; val for the winner only; wild3 held back |
| R4-7 | Claude | nit | Scores had no camera-wait retry; results log cut short | yes: lib.sh | fixed |
| R4-8 | Claude | idea | Reopen unprocessed public photos, judged on clean wild2 colour instead of the proxy gate | plausible: the gate was a proxy for what matters | tried: **the first real gain on real colour photos**, 7.85 to 6.91 in both seeds, against the same-data control. The earlier gate was the wrong question |
| R4-9 | retrieval agent | should | 9.19 is a weak bar: one central recipe gets 7.26 on clean colour | yes: scored through `score2.py` | central recipe is now the baseline; the best model isn't proven better on wild2 colour |

Round 5 (Nov 6): the Claude reviewer never reported; Codex is out of allowance until Dec 5. The final check above has not been reviewed.

Round 6 (Nov 7, `/council`, after the blind test): where should the next effort go?

| Voice | Position |
|---|---|
| Architect (Claude, written first) | Score r10, then render the 437 new scenes on the camera and retrain the simulator: its error (3.5-3.7) is above "same look" (3.2), so it caps what the model can learn |
| Skeptic | Stop treating it as model accuracy: show 3 deliberately different candidates on his own photo, he picks; picks are the cross-scene labels nothing has |
| Pragmatist | Same; first check best-of-diverse-3 from renders, since the pool's best (1.55) is far better than the first guess (3.83) |
| Critic | Measure the ceiling first: many Instagram examples were edited after the camera, so no recipe may match; a cross-scene set he judges, with repeats for his consistency. wild2 is worn out: under ~1 ΔE is noise |

Verdict: the simulator retrain is deferred (three of three against; a better simulator still can't choose between
close recipes). Next: score r10 (already paid for, read loosely), then a cross-scene ceiling test: ~20 real
examples, a diverse top 3 (different films / WB) plus the pool's best, rendered on his photos, judged blind with
repeats. If the diverse 3 holds a match far more often than the first guess, build the picker into the app.
