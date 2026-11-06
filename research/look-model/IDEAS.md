# Ideas from outside (the research agents' log)

A research agent takes the next open angle every 30 minutes, reads widely, and adds what it found under "Findings". The
orchestrator decides what becomes an experiment (`LOOP.md`). Summaries in our own words with links, no long quotes: this
repo is public.

## Angles

- [ ] 1. Reddit, photographers: r/fujifilm, r/fujix, r/FujiXWeekly, r/AskPhotography. How people work out a recipe from a photo by eye, which settings they say can or can't be told apart, what tricks work.
- [ ] 2. Papers: estimating photo-finishing or ISP parameters from the output image alone, 2022–2026 (arXiv, CVPR, ICCV, SIGGRAPH), especially across different scenes.
- [ ] 3. GitHub: differentiable ISPs, camera proxies, LUT extraction, Fujifilm simulation and recipe tools. Code or tricks worth borrowing.
- [ ] 4. Simulation-based and amortised inference: posteriors from a simulator, normalizing flows, mixture density networks, MCMC through a differentiable simulator. Beating shrinkage to the middle on ambiguous settings.
- [ ] 5. Colour constancy and white balance: separating the light's colour from a look's cast, without the RAW.
- [ ] 6. Stack Overflow, Cross Validated, Data Science SE, r/MachineLearning, Hacker News: regression to the mean, ordinal targets, mixed discrete and continuous outputs, losses that keep extremes.
- [ ] 7. Learning from a set of images: DeepSets, attention over photos, few-shot style encoders, style encoders from photo retouching (Exposure, Neural Preset, Deep Preset and what cites them).
- [ ] 8. Metrics and perception: when two looks count as the same, just-noticeable differences, MS-SWD, cross-scene colour distances, metric learning for a look embedding.
- [ ] 9. Fujifilm internals: measured tone curves and film simulation LUTs, how Highlight, Shadow, DR, Clarity and Color Chrome work, measuring them with test charts rendered on the camera.
- [ ] 10. Data: more scene variety without more shooting. Public X-Trans RAF samples, domain randomisation, active learning (which renders teach the most), hard-example mining.
- [ ] 11. Analysis by synthesis: search over candidates with a learned critic, ranking recipes, neural LUTs fitted to examples and then matched to the camera's settings.
- [ ] 12. Apps that do this today (Color Pal, ToneChef, recipe-detector, Fuji Pic and others): what they claim, what users say about the results, what they get wrong.

New angles go at the end. An agent adds one or two if its reading points somewhere unexplored.

## Findings
