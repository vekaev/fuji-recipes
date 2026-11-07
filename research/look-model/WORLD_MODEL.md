# What we know (update after every milestone)

## The camera (X-E5, RAW CONV. over USB)

- Renders a 640 × 480 preview: the 3:2 photo letterboxed (black rows 0–26 and 453–479). ~1.2 s per render with the
  RAW already uploaded; 3,500–7,300 renders/hour depending on how many RAWs a batch uploads.
- A recipe above the shot's own DR renders at the shot's DR. D-Range Priority isn't rendered. So DR200/400 only on
  DR400 shots (half the card).
- Sweep (mean ΔE00 vs Provia neutral, 3 scenes, 4× shrunk): Sepia ignores toning and FX Blue (all 17.4); FX Blue does
  nothing on B&W films; WB shift ±9 is 9–17; Kelvin / Incandescent ~10; B&W films ~7; shadow +4 6.4, −2 4.2;
  Velvia 3.8, Classic Neg. 3.6, Classic Chrome 2.8, Astia 2.0, Reala Ace 1.5; Color ±4 1.6–1.7 (local: saturated
  areas); clarity ±5 1.4–1.6; highlight +4 1.3, −2 0.8; DR200/400 0.8–0.9; Color Chrome Strong 0.5; FX Blue Strong
  1.7; AWP / AAP 0.25. Texture: grain 0.75, NR ±4 0.55, sharpness ±4 0.43 (the score copies them from the truth).
- The Mac's decode (CIRAWFilter, linear, no boost) lines up with the camera's preview pixel for pixel (gradient
  correlation 0.93–0.96 at zero offset).

## The task

- Cross-scene: the examples are other scenes; hand-made statistics confuse scene with recipe (ADR 0006).
- Some settings barely show (DR vs highlight, Color Chrome, Acros filters at 640 px): the score judges the look.

## Results

Split v3, val (80 fixed cases; `results.tsv` has every run): neutral 7.29 / 0 matches, library's most common 6.87 / 1.

Clean runs (paired noise about ±0.15): camera renders only 3.99, + proxy looks 3.72 and 3.70 (two seeds, so seed noise is
small), + look loss 3.93 (under-trained: fewer steps), vote of those three 3.59, vote of the two seeds 3.79 (voting only
helps when the models differ). Proxy 2.32 on val scenes (from 3.3) after scene-balanced sampling and clean recipes.
Attribution from the 3.72 model, truth swapped in: WB saves 0.33, film 0.47, tone 0.39, the rest 0.49. No single setting
dominates. Answers shrink to the middle: highlight 3.5 reads 0, shadow 3.5 reads 0.5, Kelvin 8300 reads 6600.

On lit pixels (`score2.py`): r2 encoder 5.73, dino1 5.16, critic ranking 6.39, critic with the top 8 checked on the camera
5.86. The candidate pool holds much better answers than anyone picks (1.55 vs the first guess's 3.83 on held sessions), and
the right film in 90%: choosing is what fails. The critic hurts real recipes (6.25 vs 4.70) and barely helps random ones
(5.42 vs 5.69): the encoder's prior is doing real work. Proxy on lit pixels: 3.5–3.7 on held sessions, so it can't judge
close recipes.

Real photos (wild, 7 cases, library samples, some reel frames): no better than neutral Provia (8.35-8.38 vs 8.12, ±1.9). On
val2 (camera's own previews as examples) the same models reach 4.82 against 9.46. The gap between those is now the biggest
open question. Unprocessing public JPEGs for the simulator failed its gate. As-shot WB matters a lot to the simulator:
borrowed scene facts cost 6.4 on fixed WB modes, 3.1 on Auto.

Round 6 and 7, same data and steps, two seeds, clean colour on wild2 / val2: no middle layers 7.92 / 4.64, middle layers 7.85 / 4.37,
colourful scenes 7.68 / 4.50, real-recipe pool 7.89 / 4.22, **public photos as half the simulator's scenes 6.91 / about 4.3**. Plain Provia
9.94 / 9.46, best fixed recipe 9.19 / 9.24. So scene variety is what moves real photos, as the reviewers argued; encoder features don't.

**A fairer bar:** one fixed central recipe (Kodachrome 25, the library's medoid) gets clean colour 7.26 on wild2 and 9.16 on val2. So on
wild2's colour cases the best model (6.91) isn't proven better than always answering that recipe (-0.35 ± 0.70), while on val2 it clearly is (-4.90 ± 0.62).
wild2's recipes are alike and val2's are varied, so wild2 rewards a good average. Report against this bar from now on. Retrieval lost: top-1 7.98-8.27;
even a perfect pick of three is only 6.32-7.04, and three fixed central recipes with a perfect pick get 6.85 (COUNCIL R4-8 aside).

### Final check (Nov 6), one look at each held-back set

Chosen on wild2 before looking: `r9-xlong0` (public scenes, real-recipe pool, middle layers, spread, 40,000 steps; wild2 clean
colour 6.40, all wild2 5.96). Before that, 16,000 steps gave 6.40 and 7.01 in two seeds, so run-to-run noise is about 0.6.

| Set | Fixed central recipe | Model |
|---|---|---|
| test2, 80 cases (the camera's own previews as examples) | 8.03, m5 9, film 15% | **4.09**, m3 17, m5 47, film 51% (colour 4.46, mono 2.71) |
| wild3, 20 real colour photos, stricter labels | 6.82, m5 1, film 10% | **5.52**, m3 2, m5 6, film 60% |

Limits: summaries only (no per-case data, so no error bars); wild3 is 20 cases from one photographer; test2's Aug 5 day
touches train's Aug 6; DR100 recipes only; grain, sharpness and NR copied from the truth; match thresholds still
uncalibrated (the owner's blind test next); one trained model.

### The owner's blind test (Nov 7): what "same look" means

`blind.py`: 74 pairs (12 identical catch pairs) and 40 triplets from existing camera renders of 8 of his scenes, local
page, 7.7 minutes. Catch pairs 12 of 12 "same"; answers rise steadily with ΔE; in triplets ΔE's order agreed with his in 36 of 40.

- **Same look:** 50% at lit ΔE 3.2 (90% interval 2.7-3.7), 75% at 2.3 (1.7-2.9).
- **Same or only slightly different:** 50% at 5.9 (5.2-6.9), 75% at 4.7 (4.1-5.5).

So match3 is close to "same look" at even odds; match5 is a little stricter than "at most slightly different". Better
than either: P(same) from his fit, averaged over each case's photos (`blind.py share`, interval over his answers and cases):

| Set | Fixed recipe: same / at most slightly | Model r9-xlong0 |
|---|---|---|
| test2, 80 | 7% / 32% | **39% / 78%** |
| wild3, 20 real colour | 6% / 42% | **22% / 59%** (same 11-35%) |
| wild2 (dev) | 11% / 40% | 24% / 56% |
| val2 (dev) | 6% / 28% | 41% / 76% |

One person, eight scenes, same-scene pairs; the real task compares across scenes, which may be more forgiving.

### Limits of this benchmark

- Val's owner scenes: 10 of 12 from one session, 9 of them daylight; 30 of 45 refs from that session. A val gain may be
  a gain for that session only. Test (other sessions) is the check; the owner's new photos would widen both.
- Training: session 19 holds 100 of the 106 DR400 train scenes, so DR200/400 is confounded with its scenes.
- Runs differ by chance: encoder vs encoder + proxy looks on the old split was 0.24 ± 0.28.

### A leak, found and fixed before any score on split v3

Recipes 0–1999 were drawn before split v3, from a pool that then held today's val and test recipes: 3 val and 5 test
library recipes were in training exactly, and 20 val / 20 test cases had a training recipe within 2 steps. 507 of 4,999
recipes are now banned (`train-banned.json`, within 4 steps of any val / test recipe). The first split's numbers below
may carry the same flaw.

### First split (train: 7 sessions, two of them 84% of its scenes; archived in scores-split2.jsonl)

val dE (lower is better) / match: neutral 8.20 / 0, library's most common 7.35 / 2, encoder (camera renders) 5.18 / 14,
encoder + proxy-made looks 4.94 / 12, either + refinement through the proxy 6.5 / 3–7 (refinement hurts: don't use it
until its objective is rethought; the encoder's embedding of the proxy's renders is no reliable distance).
Film right: 83% on train scenes, 36% on val: the encoder memorises scenes. So: more sessions in train (split v3: 22),
scene augmentation, whole sessions held out for its quick check. Proxy: dE 3.3 on val scenes, target ≤ 2; the error is
large-scale tone and colour, not a global offset and not fine detail.

## Ideas not tried yet

- Posterior medoid instead of refinement through the encoder's embedding: candidates from top films × modes, pick the
  one nearest the others through the proxy, probability-weighted.
- Ensembles of encoders. Frozen DINOv2 features (knowing skin, sky or foliage separates cast from scene).
- Attribution: score with the truth swapped in for WB, film or tone (`score.py --predictions`) to see what costs most.
- A stronger proxy (wider, Lab / ΔE loss, per-scene tone stage). A pretrained image backbone for the encoder.
- The owner's new photos: new sessions, especially DR400 ones.
