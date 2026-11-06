You are one independent reviewer on a council. Be a hostile, exacting critic. Review only: don't edit anything.

## The goal
A model running locally on a Mac: from 2–3 example photos of OTHER scenes, shot with an unknown Fujifilm X-E5 recipe (film simulation, white balance mode + shift, Kelvin, dynamic range, highlight, shadow, color, clarity, Color Chrome, FX Blue, B&W toning), find settings so that the owner's photos, rendered by the real camera with those settings, look the same. It tunes settings freely instead of picking from a library. The owner wants it as accurate as it can get. Work is organised as an autoresearch-style loop (fixed scorer, held-out test, keep or discard, sub-agents).

## What to question
1. Does the test measure what the owner actually wants? Would a good score mean he gets the look? Is anything flattering or punishing the number for the wrong reason?
2. Are there mistakes in the code or data flow: leaks, train/score mismatches, preprocessing differences, wrong targets, labels that don't match what the camera did, silently dropped data?
3. Is the research process sound: use of val, noise handling, what gets kept, what could fool us?
4. Is the overall approach right, or is there a fundamentally better one? Say what you'd stop doing. The loop has mostly tuned one family of models so far.
5. What single change would most raise accuracy, and why do you believe it?

## Rules
Verify claims against the code and data: quote file:line or a computed number. Mark what you checked and what is speculation. Don't pad: a short list of real problems beats a long list of maybes. Rank by how much each hurts. Severity: blocker = the result can't be trusted or the goal is missed; should = real loss of accuracy or trust; nit = the rest. Don't start other reviewers. Don't train models or use the GPU heavily: training is running. Don't use the camera (no `fuji` commands). Never read, list or hash ~/Library/Caches/FujiRecipes/look-holdout/.

End with:
SCORE: x/10 for how much this setup can be trusted to lead to a high-accuracy model
FINDINGS: ranked, each `[blocker|should|nit] file:line claim. Evidence. Fix.`
BIGGEST IDEA: one paragraph.
Under 700 words.
