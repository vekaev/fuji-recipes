# Ideas from outside (the research agents' log)

A research agent takes the next open angle every 30 minutes, reads widely, and adds what it found under "Findings". The
orchestrator decides what becomes an experiment (`LOOP.md`). Summaries in our own words with links, no long quotes: this
repo is public.

## Angles

- [x] 1. Reddit, photographers: r/fujifilm, r/fujix, r/FujiXWeekly, r/AskPhotography. How people work out a recipe from a photo by eye, which settings they say can or can't be told apart, what tricks work.
- [x] 2. Papers: estimating photo-finishing or ISP parameters from the output image alone, 2022–2026 (arXiv, CVPR, ICCV, SIGGRAPH), especially across different scenes.
- [x] 3. GitHub: differentiable ISPs, camera proxies, LUT extraction, Fujifilm simulation and recipe tools. Code or tricks worth borrowing.
- [x] 4. Simulation-based and amortised inference: posteriors from a simulator, normalizing flows, mixture density networks, MCMC through a differentiable simulator. Beating shrinkage to the middle on ambiguous settings.
- [x] 5. Colour constancy and white balance: separating the light's colour from a look's cast, without the RAW.
- [x] 6. Stack Overflow, Cross Validated, Data Science SE, r/MachineLearning, Hacker News: regression to the mean, ordinal targets, mixed discrete and continuous outputs, losses that keep extremes.
- [x] 7. Learning from a set of images: DeepSets, attention over photos, few-shot style encoders, style encoders from photo retouching (Exposure, Neural Preset, Deep Preset and what cites them).
- [ ] 8. Metrics and perception: when two looks count as the same, just-noticeable differences, MS-SWD, cross-scene colour distances, metric learning for a look embedding.
- [ ] 9. Fujifilm internals: measured tone curves and film simulation LUTs, how Highlight, Shadow, DR, Clarity and Color Chrome work, measuring them with test charts rendered on the camera.
- [ ] 10. Data: more scene variety without more shooting. Public X-Trans RAF samples, domain randomisation, active learning (which renders teach the most), hard-example mining.
- [ ] 11. Analysis by synthesis: search over candidates with a learned critic, ranking recipes, neural LUTs fitted to examples and then matched to the camera's settings.
- [ ] 12. Apps that do this today (Color Pal, ToneChef, recipe-detector, Fuji Pic and others): what they claim, what users say about the results, what they get wrong.
- [ ] 13. Real recipe statistics: which film, WB and shift combinations published recipes actually use (Fuji X Weekly app filters, recipe sites), as a joint prior or mixture weights, and their sample photos as extra validation scenes.
- [ ] 14. Candidate selection that never regresses: RetouchLLM-style propose, score against the example set, keep the incumbent unless beaten; and content-matched retrieval of library renders (RefRetouch) as the scene/look split.

- [ ] 15. Proxy generalisation diagnostics: does the proxy memorise scene identity through `scene_vec`? Leave-session-out early stopping, noise or dropout on scene features, mixup of scenes, ΔE00 training loss.
- [ ] 16. Structured colour stages for a recipe-conditioned proxy: tone curve + chroma LUT + luma-guided local coefficients, with hypernetwork conditioning (read the Modular Neural ISP paper itself, arXiv 2512.08564).
- [ ] 17. Decision-theoretic training: loss as expected render ΔE (proxy) under the model's own samples instead of per-setting loss; ordinal/cumulative-link heads for shadow, highlight, shift; measure which recipe pairs the camera renders as equal and use those as label equivalence classes.
- [ ] 18. Conformal or SBC-based calibration of the recipe posterior, to pick per setting between answering and abstaining (copying the neutral value).

- [ ] 19. Set-level statistics across the 2–3 photos: spread (not only mean) of per-photo cast and tone, to tell a fixed WB mode (cast follows the scene light) from Auto (cast neutralised), and an auxiliary head for the scene's own light (RAW temperature/tint, known on train scenes).

- [ ] 20. Critic selection under noise: pessimism (ensemble worst case or lower confidence bound), a candidate-typicality error model, and score interpolation with the encoder's own likelihood, tested as "never beat the incumbent unless by a margin".
- [ ] 21. Input-noise attenuation: the shrinkage may come from noisy inputs (scene content in the histograms), not from the loss; latent-variable or errors-in-variables training.

- [ ] 22. Which backbone layer carries colour and tone: layer-wise linear probes of each setting on frozen DINOv2 (and CLIP / SigLIP), per-channel statistics of mid-level tokens, and whether adapting the last blocks (LoRA) helps with only ~6 sessions.
- [ ] 23. Model selection with few domains: leave-one-session-out folds as the selection and early-stopping rule, since val is mostly one session.

New angles go at the end. An agent adds one or two if its reading points somewhere unexplored.

## Findings

### Angle 1: Reddit photographers (2026-11-05)

Read about 25 threads (r/fujifilm, r/fujix) via the archive, plus Fuji X Weekly. Thin: nobody on Reddit reads a recipe from pixels; "guess the recipe" threads end in jokes or film-stock names. What did surface:

- Opinion: "80% of a recipe's look is the film simulation, the rest is fine tuning", and Classic Neg can't be imitated with another sim. [thread](https://www.reddit.com/r/fujifilm/comments/1vuaahv/)
- Giveaways named: Classic Neg pushes foliage toward teal and desaturates it, with hard contrast ([thread](https://www.reddit.com/r/fujifilm/comments/1t4ok6q/)); Classic Chrome shows in the hue of reds (one guess, [thread](https://www.reddit.com/r/fujifilm/comments/136zh8e/)); Color Chrome keeps highlights pale and shadows rich (a Capture One user's description, [thread](https://www.reddit.com/r/fujifilm/comments/17kxdzy/)); Provia is the mild reference.
- WB: a shift only means something relative to the WB type. Older bodies keep one shift per type, so Auto plus shift is the norm; fixed Kelvin plus a big opposite shift is called odd ([thread](https://www.reddit.com/r/fujifilm/comments/1ikzgtn/)). Fuji X Weekly: Auto White Priority is cooler, Ambience Priority warmer than Auto ([site](https://fujixweekly.com/tag/auto-ambience-priority/)). Lighting changes how a given shift looks.
- DR400 is, in effect, underexposure plus a shadow lift (explained in [this thread](https://www.reddit.com/r/fujifilm/comments/1vujpgv/)); clarity is midtone contrast.

Ideas:
1. **Film first, from class-wise hue.** Take foliage, sky and skin regions (DINO patch features are already there) and give the film head per-class colour statistics: mean Lab a/b and chroma per class, plus highlight-vs-shadow chroma difference (Color Chrome). Then feed the film posterior into the WB and tone heads. Could lower film error because green/red hue moves are the film's signature and are tied to object class, so they carry across scenes where global statistics do not.
2. **WB in colour-cast space.** Several (mode, Kelvin, shift) triples render alike, and a shift is relative to the mode. Train the WB head to predict the render's cast (a/b offset of a neutral patch via the proxy) and map back to the nearest settings, or add a loss on the cast difference instead of the parameter difference. Treat Auto White Priority and Ambience Priority as ordered temperature offsets. Could cut the shrink toward the middle, because equivalent answers no longer pull against each other.

Not tried and opinion only: the crowd thinks grain, clarity and sharpness are untellable; we agree, so keep copying them from the examples.


### Public data and papers (2026-11-05)

Read-only web pass; nothing downloaded. "Read" means I opened the page; claims marked (abstract) or (not verified) were not checked further.

**What the evidence says about the camera**

- RAFs from other bodies: no direct test found anywhere. The only statement is one blog post (SLQ notes, 2026-03-22, about X RAW STUDIO) saying the connected camera must be the same *model* as the one that shot the RAF, any unit of that model works; it attributes this to Fujifilm and I could not see Fujifilm's own text. A Fuji-X-Forum thread says the RAFs must come from the same camera. So: assume an X-E5 converts only X-E5 RAFs (another unit of the model is probably fine). RAFs from X-T5, X-T50, X-H2, X100VI are useful only as proxy *inputs* (Mac decode), not for the camera's own render. Cheap test, if the owner wants it: put one X-T50 RAF from raw.pixls.us on the card and see whether RAW CONV. accepts it.
- X-E5 RAFs exist publicly but few: raw.pixls.us `FUJIFILM/X-E5/` holds 3 files (DSCF0202-0204, 83 / 39 / 28 MB = uncompressed / lossless / compressed of one scene, 2025-08-20). X-T50 has the same three-file pattern. Older X-Trans bodies: X-T5 4 files, X100VI 3, X-H2 3 (same trio). Site says contributors release under CC0 (upload form); I did not find a per-file licence list. No per-model download: the whole archive is a git-lfs / git-annex clone. Single files can be fetched by URL from `https://raw.pixls.us/data/...`.
- PhotographyBlog has 25 downloadable X-T5 RAFs (`fujifilm_x_t5_01.raf` to `_25`, no terms stated). I found no X-E5 or X100VI page there. Cameralabs' X-E5 samples are JPEGs on Flickr. DPReview X-T50 / X100VI galleries reportedly offer RAFs (second-hand, not opened).

**Datasets**

| Name | What | Size | Licence | Usable how |
|---|---|---|---|---|
| [MIT-Adobe FiveK](https://data.csail.mit.edu/graphics/fivek/) | 5,000 RAW DNGs (Canon, Nikon, a few Fuji S2Pro), 5 expert Lightroom retouches each, slider catalogue, scene tags | ~50 GB whole, also in parts (part list not read); per-image DNG links on the page; a [Hugging Face loader](https://huggingface.co/datasets/yuukicammy/MIT-Adobe-FiveK) exists | Adobe research licences (two files, per-file lists); research use | Best variety per byte. Decode to linear, feed the proxy, render with random recipes for synthetic looks. Scene tags (indoor, light, subject) let you balance. Pull a tagged subset, not all |
| [RAISE](https://loki.disi.unitn.it/RAISE/download.html) | 8,156 Nikon NEF (D90, D7000, D40), forensics set, mostly daylight | ~350 GB full; RAISE-1k / 2k / 4k / 6k subsets (1k size not read) | Non-commercial, research | Extra variety; 1k subset only |
| [PPR10K](https://github.com/csjliang/PPR10K) | 11,161 RAW portraits, 3 retouchers as XMP | 406 GB (313 GB RAW; 360p TIFF set 91 GB) | Non-commercial research; code Apache-2.0 | The only large skin / portrait source, and the owner's card lacks people. Google Drive / Baidu; too big, ask for part files |
| [HDR+](https://hdrplusdata.org/dataset.html) | Phone DNG bursts, 3,640 bursts / 28,461 frames (Nexus / Pixel) | 765 GiB full; curated 153-burst subset 37 GiB | CC BY-SA 4.0 | Subset via `gsutil` anonymous. Phone sensor, not X-Trans: stress test for decode robustness, lower priority |
| [LSMI](https://github.com/DY112/LSMI-dataset) | 7,486 RAW + sRGB, 2,762 mixed-light scenes (Galaxy Note20, Sony a9, Nikon D810) | not found | CC BY-NC 4.0 | Mixed lighting and colour casts: exactly what separates "scene cast" from "recipe cast". Use the Nikon / Sony folders |
| [Cube++ / SimpleCube++](https://github.com/Visillect/CubePlusPlus) | 4,890 Canon 550D / 600D PNGs with measured illuminant; SimpleCube++ 2,234 | ~200 GB / ~2 GB | CC BY 4.0 | SimpleCube++ (2 GB) is cheap for a cast-diverse input set; PNG, already demosaiced |
| [NUS 8-camera](https://yorkucvil.github.io/projects/public_html/illuminant/illuminant.html) | 1,736 RAW with ColorChecker, 8 cameras incl. Fujifilm X-M1 (X-Trans I) | not stated | not stated | Fuji-decoded scenes with known illuminant, small; check licence before use |
| raw.pixls.us X-E5 | 3 X-E5 RAFs (above) | 150 MB | CC0 (stated by site) | Only public RAFs the camera should accept; 1 scene, so tiny |
| [Wikimedia Commons X-E5](https://commons.wikimedia.org/wiki/Category:Taken_with_Fujifilm_X-E5) | 998 JPEGs taken with X-E5 (X-T5 category 977) | JPEG, tens of GB | per file CC BY / BY-SA / PD | Real scene variety with maker-note recipe tags, see C |

**C. Fujifilm JPEGs with the recipe in EXIF**

- Tags that carry a recipe (ExifTool's [Fujifilm table](https://exiftool.org/TagNames/FujiFilm.html)): FilmMode, DynamicRange / DynamicRangeSetting, HighlightTone, ShadowTone, Saturation (Color), Sharpness, NoiseReduction, Clarity, GrainEffectRoughness / Size, ColorChromeEffect, ColorChromeFXBlue, WhiteBalance, WhiteBalanceFineTune, ColorTemperature, BWAdjustment, BWMagentaGreen. No Monochrome filter / toning tag on that page (those may sit in the same tags as values; not verified). FilmMode alone is not enough for some looks: forum posts say Saturation must be read too. The npm package [fuji-recipes](https://app.unpkg.com/fuji-recipes@1.0.2/files/README.md) parses these with exifr.
- No public dataset of Fuji JPEGs with recipe labels exists as far as I found. FilmSet ([arXiv 2301.08880](https://arxiv.org/abs/2301.08880)) is 5,285 photos rendered in three Fuji-style looks with Capture One: looks, not camera settings, and not the camera's pipeline.
- Routes for building one: Commons (API gives file info and licence; resized or edited uploads may have stripped or stale maker notes), Flickr (`photos.getExif` returns raw tags per photo with an API key; owners can withhold EXIF; [API terms](https://www.flickr.com/services/api/tos/) bar commercial use without a commercial key and say nothing on ML training; photo-level licences still apply; I did not verify that `photos.search` can filter by camera model or licence), Sampleshots (2,099 X-E5 frames from Flickr / Unsplash, no licence stated, no download). Fuji X Weekly photos are copyrighted and have no bulk route.
- Label trust: only camera-straight JPEGs are labels. A JPEG that was edited, resized or re-exported can keep the old maker note. Cheap filter: keep files whose maker-note image size matches the pixels and whose Software tag is the camera firmware. Even then, in-camera RAW conversion writes the recipe used, so these are valid; but the scene's own white balance and DR shot setting move the render (see WORLD_MODEL), so label noise on WB and DR is high.
- Best use for us: not to train the encoder end to end, but as unlabeled-looking real scenes with correct film, grain, Color Chrome, WB labels to check the proxy and encoder on scenes unlike the owner's.

**D. Official and community film-simulation LUTs**

- Fujifilm's [LUT page](http://www.fujifilm-x.com/support/download/lut/?lang=en-gb) lists per-body .cube packs, including **X-E5 v1.00 (2025-08-28)**, X-T50, X-T5, X100VI, X-H2. These are F-Log / F-Log2 to display LUTs; PetaPixel (2025-11-18) says newer F-Log2 / F-Log2C packs add ten film-simulation LUTs (Provia, Velvia, Astia, Classic Chrome, Reala Ace, Pro Neg Std, Classic Neg, Eterna Bleach Bypass, Acros, Eterna). The page shows no sizes or terms; check the pack licence before reuse. They are video LUTs from log, so they are a prior on the *colour response* of each film, not the camera's stills tone stage (highlight, shadow, DR, clarity are not in them).
- [abpy/FujifilmCameraProfiles](https://github.com/abpy/FujifilmCameraProfiles) (CC BY-NC-SA 4.0, updated 2025-11-22): DCP, .cube and HaldCLUT for Provia, Velvia, Astia, Classic Chrome, Pro Neg Std / Hi, Eterna, Reala Ace, and LUT-only Classic Neg, Nostalgic Neg, Bleach Bypass; built from Adobe's camera matching profiles, so they approximate the camera, not measure it.
- RawTherapee / pixls community HaldCLUTs for Provia, Astia, Velvia, Classic Chrome, Pro Neg built from Fujifilm's own converter output ([thread](https://discuss.pixls.us/t/fuji-film-simulations-for-rawtherapee/3247)); licences not stated.
- Nobody has published measured highlight / shadow / DR / clarity curves; our camera-rendered sweep is already better data than anything public.
- Use: sanity-check the proxy's per-film colour maps (a LUT is a free held-out answer for neutral scenes), and seed film-specific colour stages. Not training labels.

**E. Papers (read means full text or HTML body read)**

1. **RLPixTuner**, Goal Conditioned RL for Photo Finishing Tuning, NeurIPS 2024, [arXiv 2503.07300](https://arxiv.org/abs/2503.07300) (read). Policy sees current render and goal image, outputs pipeline parameters, TD3, about 10 camera queries instead of 200 for CMA-ES. Trained on FiveK with random-parameter targets, 9-parameter pipeline; FiveK-target PSNR 35.9, cross-set HDR+ 31.5, proxy baselines 18-22 dB. [Code and weights](https://github.com/OpenImagingLab/RLPixTuner), CC BY-NC 4.0. Borrow: it treats the pipeline as a black box queried few times, which is our camera; its state (histograms, luminance, saturation, past actions) generalised across datasets; the loop "render, compare to goal, adjust" as the Camera-check stage instead of gradient through the proxy.
2. **CanonCGT**, reference-based colour grading via a canonical pivot, CVPR 2026, [arXiv 2606.01638](https://arxiv.org/abs/2606.01638) (read HTML). First removes the input's own grade with a predicted LUT (a style-neutral canonical image), then grades to the reference; supervised contrastive loss on 56 preset styles over FiveK plus self-supervised refinement on 108k unlabelled images. Table: PSNR 28.99 and dE_ab 5.46 vs 18.62 / 15.21 for Deep Preset. [Code](https://github.com/Jinwon-Ko/CanonCGT). Borrow: the canonicalise-first idea is the scene/look split we lack (our proxy could normalise the examples to a neutral render before the encoder reads them); SupCon over "same recipe, different scene" is a ready loss; its dE gap to Deep Preset suggests our baseline reference point.
3. **RawGen**, sRGB to RAW generation, [arXiv 2604.00093](https://arxiv.org/abs/2604.00093) (Mar 2026, read HTML; [project](https://dy112.github.io/rawgen-page/); no code link seen). Fine-tunes FLUX Kontext to turn an sRGB photo into camera-space linear data, trained on FiveK + RAISE with randomised WB, tone, contrast. Reported use as training data for illuminant estimation and neural ISP matches real raws closely (angular error 3.14 vs 3.02 real). Borrow: a route to scene variety with no RAW at all: any CC photo becomes proxy input. Risk: the proxy sees generated, not sensor, noise and colour.
4. **Deep Analog**, open-set film emulation with reference-conditioned 3D LUTs, [arXiv 2608.14702](https://arxiv.org/abs/2608.14702) (Aug 2026, read HTML; [code](https://github.com/EtonMu/deep-analog)). ResNet-18 from a reference predicts a residual 17^3 LUT, trained on procedurally generated colour transforms (self-supervised); a second net regresses 11 grain / halation parameters. 22.05 dB / 0.925 SSIM on 350 synthetic pairs; cross-scene evidence only qualitative; authors say it is not parameter-recovery. Borrow: random colour transforms as unlimited pre-training before the scarce camera renders; the entropy fix for mixture-of-expert collapse (relevant to our shrink-to-the-middle). Single author, not peer reviewed; weak evidence.
5. **INRetouch**, [arXiv 2412.03848](https://arxiv.org/abs/2412.03848) (abstract only read; [project](https://omaralezaby.github.io/inretouch)). Learns an edit from one before / after pair and applies it to new scenes; releases 100,000 images edited with 170+ Lightroom presets (CC BY-NC-SA 4.0). Borrow: the pair-conditioned "which transform does this pair show" training; a source of scene-diverse preset-labelled renders (Lightroom, not Fuji).
6. **ParamISP**, forward and inverse ISP conditioned on camera parameters, CVPR 2024, [arXiv 2312.13313](https://arxiv.org/abs/2312.13313) (abstract). Conditions RAW-to-sRGB and the inverse on EXIF through a small network. Borrow: how to feed shot metadata to the proxy (our "scene facts") and an inverse ISP to make raw-like inputs from JPEGs.
7. **WISE**, whitebox image stylisation by example-based learning, [arXiv 2207.14606](https://arxiv.org/abs/2207.14606) and Yakura et al. parametric transcription, [arXiv 2105.09207](https://arxiv.org/abs/2105.09207), IJCAI 2021 (both abstract). Predict or optimise the parameters of differentiable or black-box effects to match a reference. Older precedents for fit-through-a-pipeline; no accuracy figures read.
- Older: Nam et al. ICCV 2017 ([arXiv 1707.08350](https://arxiv.org/abs/1707.08350)) modelled scene-dependent camera RAW-to-JPEG rendering with a CNN on Canon / Nikon / Samsung pairs (abstract). Yu et al. 2017 ([arXiv 1704.04997](https://arxiv.org/abs/1704.04997)) predicted 11 Lightroom sliders for 345k images (abstract). Both bear on the camera proxy and slider regression.
- Citing Neural Photo-Finishing: the NeurIPS RLPixTuner paper says the neural-proxy route breaks down for black-box or reconfigurable pipelines and at high resolution; nothing else found that predicts settings across scenes.

**F. Fujifilm specifically**

- Nothing published with numbers. Hobbyist tools exist: [recipe-detector](https://github.com/thuupx/recipe-detector) (code for a web app, no weights, no data, no metrics; ranked probabilities per setting), Fujicipe, Fuji Frame, Receptree (reads EXIF, not pixels), ChatGPT trials on Fuji X Weekly (wrong film sim often). A dev.to post claims 85% recipe accuracy and 97% film-look accuracy with an EfficientNetV2B3, trained on Fuji X Weekly images; no benchmark, no split, no weights: treat it as marketing. We hold the only cross-scene numbers I know of.

**Ranked by likely gain per effort**

1. FiveK subset through the proxy (DNG, tagged scenes, Adobe research licence): variety without shooting, but needs the proxy to cope with non-Fuji RAW decodes; test that first on 50 images.
2. Real Fuji JPEGs from Commons with EXIF recipes: only source of true scene variety with true labels; value is a validation set for proxy and encoder more than training.
3. Fujifilm X-E5 LUT pack and abpy profiles as a free prior to check film colour maps; hours of work, small gain.
Not worth it now: PPR10K (406 GB), RAISE full (350 GB), HDR+ full (765 GiB).

### Angle 2: Parameter estimation papers (2026-11-05)

Thin field: no paper recovers camera or preset settings from other-scene examples with reported cross-scene numbers. Read in full or HTML body unless noted.

- **RetouchLLM**, [arXiv 2510.08054](https://arxiv.org/abs/2510.08054) (partly read, no code link seen): training-free loop; a VLM describes the difference, an LLM writes edits (7 filters), and a CLIP score against the average of 5 references picks the best of 3 candidates. The incumbent stays a candidate, so a step never gets worse. FiveK/PPR10K, 8 styles: PSNR 20.75, dE 12.76, against fine-tuned RSFNet 18.69 / 16.82.
- **RefRetouch**, [arXiv 2602.17044](https://arxiv.org/abs/2602.17044) (HTML, first 100k chars; [project](https://tememuruts.github.io/RefRetouch-Project-Page)): style latents from before/after pairs, separated from content; at test time it retrieves the top 3 reference pairs by content similarity (adapted SigLIPv2, beating DINOv2 and Lab histograms) and blends their latents. Using all references scored worse than a few close ones. FiveK/PPR10K/VCIRB PSNR, top on all; PSNR only, no dE.
- **TSFlow**, [arXiv 2207.05430](https://arxiv.org/abs/2207.05430) (abstract; [code](https://github.com/SSRHeart/TSFlow)): a normalizing flow over style vectors; sampling gives several plausible retouches rather than one averaged answer. No numbers read.
- Ambiguity: [parameter compensation](https://arxiv.org/abs/2404.12819) (abstract) shows coupled parameters offset each other; its fix is priors. [FIDE](https://arxiv.org/abs/2607.17411) (abstract; no code) uses ViT features of candidate renders to steer a diffusion proposal plus CMA-ES; it does not treat ambiguity. [Instance-specific black-box parameters](https://arxiv.org/abs/2407.17530) (BM3D, PSNR 36.5, [code](https://github.com/arnisha-k/instance-specific-param)) ignores it as well.
- Not useful: language-driven CCM tuning ([2509.10765](https://arxiv.org/abs/2509.10765)), JarvisArt (agent, self-reported).

Ideas:
1. **Keep-the-incumbent critic loop.** Candidates from the encoder's top-k, scored by the critic on distance to the average of the examples' look statistics; take a challenger only if it beats the incumbent (the current mean answer) by a margin. Model change: inference only. Could lower the score because the shrunk middle answer is the floor and a challenger needs evidence to leave it.
2. **Content-matched residuals.** For each example, retrieve the closest-content training scenes (DINO or SigLIP) and compare against their neutral renders (camera-made), so the encoder reads a look-minus-scene difference. Data: neutral renders already exist per scene. Could lower it because the scene part is cancelled with real renders, not a guess.
3. **Sampled recipes through the proxy.** Flow or mixture head over recipes; draw 20, pick the medoid through the proxy (same as the medoid idea in WORLD_MODEL, but with samples trained for spread). Why: regression to the middle is a mean-loss artefact.

### Angle 3: GitHub (2026-11-05)

Searched repos by topic, read code through `gh api`; nothing cloned or run. GitHub holds almost no Fuji-specific science: [FujiSim](https://github.com/hulk-2019/FujiSim) (no licence stated) hard-codes hand-tuned film "tilts" and says they are not measured; Fujifier, fujifilm-converter and abpy profiles only re-label RAWs or reuse Adobe profiles. The useful finds are neural ISP designs.

- **[Modular Neural ISP](https://github.com/mahmoudnafifi/modular_neural_isp)** (SIGGRAPH Asia 2026, 46 stars, CC BY-NC-SA 4.0, weights in repo). Its photofinishing stage is not a free per-pixel net. Small nets predict few numbers: 3 global-tone coefficients; a luma-guided bilateral grid of 5 local-tone coefficients (guide from three blur scales); a CbCr chroma LUT from a soft histogram of the image; optional 3D LUT. Losses add ΔE, TV on the local map and LUT smoothness.
- **[ParamISP](https://github.com/woo525/ParamISP)** (CVPR 2024, 76 stars, MIT, weights). Camera parameters feed a hypernetwork that generates the weights of the tone heads (a 10-term quadratic colour polynomial plus a response curve), instead of scaling activations.
- **[NILUT](https://github.com/mv-lab/nilut)** (AAAI 2024, MIT): a residual MLP on colour only, fitted to LUTs with L1; shows how little capacity a colour map needs.
- [Awesome-Neural-ISP](https://github.com/RoryLi98/Awesome-Neural-ISP) (CC0) indexes 419 papers; its ISP-tuning section lists proxy-based tuners, mostly without code. Nobody publishes a recipe for keeping a proxy accurate on new scenes.

Ideas:
1. **Remove the scene fingerprint.** `scene_vec` carries six luma percentiles plus the mean: a unique signature per scene. With a few hundred scenes the net can learn "this scene needs this offset", which fits error rising while training goes on. ParamISP and Modular condition on camera metadata only. Test: keep only temperature, tint, baseline exposure, ISO, DR; or add noise or dropout to the rest; compare val ΔE against the 2.3–2.8 baseline. Cheap, proxy only.
2. **Bottleneck the proxy.** Replace the free MLP by recipe-hypernet to (1D luma curve, chroma a/b LUT, local-tone grid guided by the existing blurred luma), applied to pixels. Capacity then sits in recipe space, which is what generalises across scenes. Add ΔE00 loss in Lab and smoothness penalties on curve and LUT (Modular's losses) in place of sRGB L1.
3. **Smoothness probe on a colour grid.** Run the proxy on a synthetic grid of linear colours (as NILUT does with Hald grids) and penalise non-smooth or non-monotone responses. It regularises regions of colour space that train scenes never hit.

### Angle 4: Simulation-based inference (2026-11-05)

Read in full: none (fetch tool gave abstracts and one HTML body summary). RNPE page body read; MNLE, FMPE, TSNPE and MBR from abstracts and search snippets only, so treat their numbers as unchecked. No SBI paper found that handles a learned simulator at 2-3 ΔE, mixed settings and equivalent answers together.

- **Robust NPE** ([Ward et al., 2210.06564](https://arxiv.org/abs/2210.06564)): plain NPE gives erratic posteriors when the simulator is off from reality. Fix: a per-statistic error model (tight spike or heavy-tailed slab), "denoise" the observation by MCMC under a prior-predictive flow, push the denoised draws through NPE and pool. 50k simulations per task; error model is a guess; the paper tests only artificial misspecification. Follow-ups: [RoPE](https://arxiv.org/abs/2405.08719) (small calibration set with true parameters, optimal transport), [PRNPE](https://arxiv.org/abs/2602.18004v1).
- **Mixed discrete/continuous**: [MNLE](https://elifesciences.org/articles/77220v2) (categorical head plus conditional flow for the continuous part). [FMPE](https://arxiv.org/abs/2305.17161) uses flow matching, which allows ordinary architectures. [TSNPE](https://arxiv.org/abs/2210.04815): simulate only inside the previous round's high-density region of the posterior.
- **Choosing one answer**: minimum Bayes risk ([overview](https://arxiv.org/pdf/2310.01387)): of the samples, return the one with lowest average loss against the others, not the mode or mean.

Ideas:
1. **Mixed posterior head plus MBR in render space.** Replace regression heads by autoregressive categorical heads (film, WB mode, DR) and a flow-matching or mixture head for the continuous settings. Draw about 32 recipes, render each on 4 scenes through the proxy, pick the sample with least mean lit ΔE00 against the others. Differs from the earlier medoid note: samples come from a trained spread, and equivalent pairs (WB mode and shift, DR vs highlight) cost nothing against each other because the loss is in renders, so they stop splitting the vote. Extremes survive as a sample.
2. **Proxy-gap augmentation, RNPE-style.** Measure camera minus proxy residuals on held pairs, and add resampled residual fields to proxy renders in training, plus a share of real camera renders. The encoder then learns that 2-3 ΔE is nuisance, and proxy looks stop being a cleaner domain than the test photos.
3. **Calibration check before building.** Run simulation-based calibration on val: rank of the truth among posterior samples per setting. Shrinkage shows as a hump in the rank histogram; it tells which settings (highlight, Kelvin) need a spread head and which are truly unidentifiable.

### Angle 5: Colour constancy (2026-11-05)

Read in HTML body: [C5, cross-camera colour constancy](https://arxiv.org/abs/2011.11890) (ICCV 2021) and [Deep White-Balance Editing](https://arxiv.org/abs/2004.01354) (CVPR 2020). Search snippets only: [Gray Pixels](https://arxiv.org/abs/1803.08326), the Berkeley [ratio method](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2011/EECS-2011-23.html) for several images of different scenes under one light.

- Colour constancy works on log-chroma 2D histograms because a white-balance gain becomes a plain translation there; C5 reads that with convolutions and a soft-argmax. Our encoder keeps only separate 1D L/a/b histograms, which lose the joint a-b shape.
- C5 feeds 8 extra unlabelled images from the same camera, one branch each, max-pooled across branches after each block (order-free). Without extras 2.60 mean angular error, with six 1.87 (Cube+). Extras from another camera hurt (2.97). It is the closest published match to "2–3 photos, one shared look", but in C5 the extras fix the camera, not the scene light.
- Rendered-sRGB WB correction needs nonlinear colour mapping (polynomial fits, nets trained on 65k wrongly-rendered pairs); strong casts stay hard. Gray-pixel methods assume linear data, so sRGB must be linearised first.
- Nobody solves cast-vs-light from rendered images alone. Our setting differs: the camera's cast depends on the mode. Auto neutralises the light, fixed modes follow it.

Ideas:
1. **Cross-photo spread as a feature.** `embed` takes a mean over photos, which erases how much the cast varies between photos. Compute per-photo cast (a/b of near-neutral pixels, per luminance band), then pass mean and std (or attention) across photos into the WB head. Low spread suggests Auto (or a shift on Auto); high spread tracking scene light suggests a fixed mode. Could lower the WB error, which was worth 0.33.
2. **Log-chroma map input.** Add a 2D log-chroma (log g/r, log g/b) histogram per luminance band, translation-equivariant conv, soft-argmax readout for the shift heads; combine photos by summing per-photo log-heatmaps (a shared cast multiplies likelihoods) instead of averaging embeddings. Data unchanged; the shift becomes a coordinate, so Kelvin 8300 reading 6600 may shrink less.
3. **Auxiliary scene-light head.** Train scenes have RAW temperature and tint. Predict them from each rendered photo as an extra loss, so the net separates "scene light" from "setting cast"; the WB head reads the difference. Cheap, labels exist; check on the oracle-WB gap.

### Angle 6: Forums on shrinkage and mixed outputs (2026-11-06)

Reading: Stack Exchange search was poor (few relevant threads; one popular Cross Validated answer on a network that predicts the mean says only "too little capacity", no numbers). Hacker News gave nothing. Most useful material came from papers that practitioners cite. Forum claims here are opinions; the papers below show numbers.

- **Shrinkage from noisy inputs** ([Ting 2024](https://arxiv.org/pdf/2412.05806), [part II](https://arxiv.org/pdf/2512.23138)): when the inputs carry measurement noise, regressors compress the range of predictions (high comes out low), and more data or L2 changes nothing. The fix is to treat true inputs as latent variables. Here the "noise" is scene content in the histograms. Not a published fit for our case; an analogy.
- **Critic worse than its base is the optimizer's curse**: picking the best of many noisy scores selects the errors ([toy model](https://titotal.substack.com/p/six-experiments-with-a-simple-optimizers)). In best-of-n with learned rewards the cure is pessimism: worst-case or uncertainty-weighted scores over an ensemble ([Coste et al.](https://arxiv.org/pdf/2310.02743), up to 70% better best-of-n), and an error model that lowers scores of atypical candidates ([Yu et al., ICLR 2026](https://www.iclr.cc/virtual/2026/poster/10010666)). Offline model-based optimization says the same: surrogates overrate inputs away from the data ([COMs](https://ar5iv.labs.arxiv.org/html/2107.06882)); ranking losses are reported more robust than pointwise regression ([review](https://arxiv.org/pdf/2503.17286)).
- Rerankers are commonly blended with the first stage by a weight alpha (see [HYRR](https://deepai.org/publication/hyrr-hybrid-infused-reranking-for-passage-retrieval)). Found nothing on regret-aware "keep the incumbent".

Ideas:
1. **Pessimistic, anchored selection.** Train 3-5 critics (seeds, or held-out-session folds); score = mean minus k times std, plus a weight on the encoder's own log-likelihood or distance to its first guess; choose k and the weight on the critic's held-out sessions, with a fallback to the encoder unless the margin exceeds the critic's held-out regret. Changes only the selection step. It targets 6.44 vs 3.83 directly: the pool's 1.55 is probably reached through a few false winners.
2. **Critic calibration on camera pairs.** Measure critic error on real camera renders versus proxy pairs as a function of how far a candidate sits from the encoder's guess; if error grows with distance, restrict the pool to a trust region (a radius that widens with measured accuracy). Data: camera renders already exist.
3. **Stretch check on val-free data.** Fit slope of truth on prediction per setting from held train sessions (calibration slope). If below 1 on highlight, shadow and Kelvin, stretch only those, then check lit ΔE; the loss is in render space, so stretching can help where the true posterior is bimodal. No forum evidence it reduces error; test it cheaply.

### Angle 7: Learning from image sets (2026-11-06)

Read in full or near full: [Deep Preset](https://ar5iv.arxiv.org/html/2007.10701) (ar5iv), [Neural Preset](https://arxiv.org/html/2303.13511v2), [CSD](https://arxiv.org/html/2404.01292v1), [RefRetouch](https://arxiv.org/abs/2602.17044) (first 100k characters). Abstract only: [Rank-N-Contrast](https://arxiv.org/abs/2210.01189), [DomainBed](https://arxiv.org/abs/2007.01434), [Splicing ViT Features](https://arxiv.org/abs/2201.00424), [Exposure](https://arxiv.org/abs/1709.09602).

- Everyone who learns a look from references gets scene invariance from how pairs are built, not from the architecture: Deep Preset pulls embeddings of two photos given the same preset together, Neural Preset forces two recolourings of one image to a shared normalised form, CSD treats images sharing a style tag as positives and refuses colour augmentation. Evidence is thin: Deep Preset's pull-together loss helped the renders but made preset prediction worse in its own ablation, and Neural Preset reports no numbers for its consistency loss.
- RefRetouch: a strong encoder plus a per-pixel colour decoder that cannot see space; a frozen encoder scored far below an adapted one (23.4 vs 32.4 PSNR); averaging all references was worse than the 3 closest in content (22.0 vs 22.9). Different task (pixel output, thousands of presets), so only a hint.
- DomainBed: with fair tuning, plain ERM matched every domain-generalisation method. Expect little from adversarial or invariance penalties across our 6 sessions.
- `dino.py` reads only the last layer's tokens. Style and tone are classically low-level statistics, so mid-layers are unexplored here.

Ideas:
1. **Mid-layer statistics.** Take hidden states of DINOv2 from a few middle layers (not just the last), add per-channel mean and std over patches per photo (AdaIN-style) next to the current tokens. Frozen backbone, no new data. Could help because the last layer is trained to ignore colour and tone.
2. **Contrast over recipes, scene as the hard negative.** Auxiliary loss on the set embedding: positives are sets with the same recipe from different sessions; negatives are sets of the same scenes under different recipes; weight by how far apart the renders are (camera or proxy ΔE), so near-equal recipes are not pushed apart (Rank-N-Contrast idea). The scene is then the shortcut to avoid. Risk: Deep Preset's mixed ablation.
3. **Select by session-held-out folds.** Train 6 folds, hold one session out each, choose epochs, loss weights and the pooling variant on their mean. Val is 10 of 12 from one session, so a val gain may be one session's.
