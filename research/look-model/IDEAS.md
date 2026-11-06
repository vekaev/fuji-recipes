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
- [x] 8. Metrics and perception: when two looks count as the same, just-noticeable differences, MS-SWD, cross-scene colour distances, metric learning for a look embedding.
- [x] 9. Fujifilm internals: measured tone curves and film simulation LUTs, how Highlight, Shadow, DR, Clarity and Color Chrome work, measuring them with test charts rendered on the camera.
- [x] 10. Data: more scene variety without more shooting. Public X-Trans RAF samples, domain randomisation, active learning (which renders teach the most), hard-example mining.
- [x] 11. Analysis by synthesis: search over candidates with a learned critic, ranking recipes, neural LUTs fitted to examples and then matched to the camera's settings.
- [x] 12. Apps that do this today (Color Pal, ToneChef, recipe-detector, Fuji Pic and others): what they claim, what users say about the results, what they get wrong.
- [x] 13. Real recipe statistics: which film, WB and shift combinations published recipes actually use (Fuji X Weekly app filters, recipe sites), as a joint prior or mixture weights, and their sample photos as extra validation scenes.
- [x] 14. (closed by experiment: ranking parked (COUNCIL R2-5)) Candidate selection that never regresses: RetouchLLM-style propose, score against the example set, keep the incumbent unless beaten; and content-matched retrieval of library renders (RefRetouch) as the scene/look split.

- [x] 15. (closed by experiment: the fingerprint made no difference) Proxy generalisation diagnostics: does the proxy memorise scene identity through `scene_vec`? Leave-session-out early stopping, noise or dropout on scene features, mixup of scenes, ΔE00 training loss.
- [x] 16. Structured colour stages for a recipe-conditioned proxy: tone curve + chroma LUT + luma-guided local coefficients, with hypernetwork conditioning (read the Modular Neural ISP paper itself, arXiv 2512.08564).
- [x] 17. Decision-theoretic training: loss as expected render ΔE (proxy) under the model's own samples instead of per-setting loss; ordinal/cumulative-link heads for shadow, highlight, shift; measure which recipe pairs the camera renders as equal and use those as label equivalence classes.
- [x] 18. Conformal or SBC-based calibration of the recipe posterior, to pick per setting between answering and abstaining (copying the neutral value).

- [x] 19. (being tested: `--spread`) Set-level statistics across the 2–3 photos: spread (not only mean) of per-photo cast and tone, to tell a fixed WB mode (cast follows the scene light) from Auto (cast neutralised), and an auxiliary head for the scene's own light (RAW temperature/tint, known on train scenes).

- [x] 20. (parked with ranking) Critic selection under noise: pessimism (ensemble worst case or lower confidence bound), a candidate-typicality error model, and score interpolation with the encoder's own likelihood, tested as "never beat the incumbent unless by a margin".
- [x] 21. Input-noise attenuation: the shrinkage may come from noisy inputs (scene content in the histograms), not from the loss; latent-variable or errors-in-variables training.

- [x] 22. (being tested: `--mid`) Which backbone layer carries colour and tone: layer-wise linear probes of each setting on frozen DINOv2 (and CLIP / SigLIP), per-channel statistics of mid-level tokens, and whether adapting the last blocks (LoRA) helps with only ~6 sessions.
- [x] 23. (closed: handled by held sessions and two seeds; needs no reading) Model selection with few domains: leave-one-session-out folds as the selection and early-stopping rule, since val is mostly one session.
- [x] 24. (closed as reading: it's the owner's blind test, planned) The owner as the chooser's teacher: his "which candidate is closer to the reference" picks on camera renders as labels to validate (and later train) the candidate chooser, since the metric, not the pool, is what fails.
- [x] 25. (closed as reading: needs a camera experiment, awaiting the owner's OK on a modified RAW) Is the camera's render global? Same patch alone vs inside different surrounds (and a chart vs a natural scene) decides whether any LUT/curve model can reach below the proxy's 3.5. Needs one RAF with its CFA data overwritten in place (header offsets: libopenraw's RAF page).
- [x] 26. Hue-gated lightness signatures: within-image slope of L against chroma per hue sector, as film / Color Chrome / FX Blue features that need no cross-scene reference.

- [x] 27. (parked: unprocessing failed its gate) A learned unprocessor matched to the X-E5: an unpaired or cycle-consistent net (web JPEG statistics to the owner's neutral camera renders) instead of a fixed inverse curve, judged by the round trip on held-out owner scenes.
- [x] 28. (closed as reading: an experiment to build, not more reading) De-render, then fit: a net that maps an example to its estimated neutral render with per-pixel uncertainty, then a scene-free global colour transform fitted example against estimate (Filter Style Transfer's defilterize-then-fit, Yim et al. ECCV 2020), used as features or as a nearest-neighbour chooser among camera-render transforms.
- [x] 29. (closed as reading: wild2 now exists; fine-tuning on real photos is an experiment) Wild calibration of the encoder (RoPE-style): a few dozen Commons sessions with EXIF recipes (split by photographer) to fine-tune only an embedding adapter and tune a transport-weighted vote over the camera-render bank; today the wild set is 7 cases and 10 downloaded images, evaluation only.

New angles go at the end. An agent adds one or two if its reading points somewhere unexplored.
- [x] 43. Recipe-library retrieval as the product: match the examples to the nearest published recipes (Fuji X Weekly and similar, with sample photos) and render the top 3 on the owner's own RAWs; measure how often a library recipe is already within the 'close enough' ΔE.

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

### Angle 8: Metrics and perception (2026-11-06)

**Read in full:** [MS-SWD, He et al., ECCV 2024](https://arxiv.org/html/2407.10181v1) (HTML version). Abstract or search snippet only (flagged): [Johnson and Fairchild 2003](https://scilit.com/publications/c6e252b60a5632c204050afdcf4c87ad), [Aldaba et al. 2006](https://www.cambridge.org/core/journals/visual-neuroscience/article/visual-sensitivity-to-color-errors-in-images-of-natural-scenes/D5109E53ECB9C49C90C45B7C5CD92513), [Mantiuk et al. 2012](https://diglib.eg.org/handle/10.1111/v31i8pp2478-2491), [Pérez-Ortiz et al. 2019](https://www.cl.cam.ac.uk/research/rainbow/projects/unified_quality_scale/); the two PDFs were too big to fetch.

**Found**
- No published ΔE00 "same look" threshold for natural images. Patch rules (about 1 = just noticeable, 2–3 = acceptable) don't transfer. The one natural-scene study found about 2.2 ΔE*ab to tell images apart, varying widely by image in CIELAB but little in S-CIELAB (spatial filtering first). So any threshold is image-dependent; our 4× box shrink already acts as a crude spatial filter.
- MS-SWD (training-free, 256 px, 128 projections) has no cross-scene test and no threshold. On aligned pairs plain per-pixel CIEDE2000 beats it (PLCC .83 vs .78); it wins only when pairs are misaligned. Both have STRESS near 30, so neither is precise. Our same-scene pairs are aligned: no reason to switch the score. It could matter only for a cross-scene look distance.
- Skin: one thesis (search snippet, unverified) puts acceptable skin shifts near 1.5–2.3 ΔE, a* much stricter than L*. A lit-pixel mean dilutes that. Memory colours (sky, foliage): found nothing quantitative.
- Pairwise forced choice is the most accurate and cheapest subjective method; one unit of JOD is 75% preference.

**Blind test, one person (about 25 minutes, two sittings)**
1. Pairs (72): same scene, two camera renders at the 640 px size scored. Lit-ΔE levels 0 (12 catch pairs), 1, 2, 3, 4, 6, 8, from three kinds (WB shift, tone/film, local colour) over four scenes (skin, foliage/sky, indoor, grey). Random sides, no scores shown. Answer: same look / slightly different / clearly different. Fit a logistic on ΔE; read "same" at 50% and 75%, with a bootstrap interval.
2. Triplets (40): reference plus two candidates at different ΔE; pick the closer. Shows whether ΔE order matches his order.

**Ideas**
1. Replace match3/match5 by P(same look) from that fit; then fit a small ordinal model on his answers with lit mean, p90, mean Δa/Δb (global cast), ΔL, skin-mask ΔE. Keep any feature that beats lit mean alone.
2. Per-case worst-feature report: log p90 and signed global cast next to the mean, so a good mean with a visibly wrong cast is seen.

### Angle 9: Fujifilm internals (2026-11-06)

Nobody has published measured Highlight, Shadow, DR, Clarity or Color Chrome curves; searches found only descriptions. Our camera is the only instrument. What the descriptions say:

- DR200/400 are real underexposure (1 / 2 stops, minimum ISO 250 / 500 on the X-E5) plus a shadow-weighted lift in the JPEG engine ([Peltier](https://www.jmpeltier.com/fujifilm-dynamic-range-settings)). A reverse-engineering from raw against JPEG on an X-H2S puts Provia DR100 clipping near +3.2 stops over grey, DR400 near +5.2 with a long soft shoulder ([Fuji Rumors](https://www.fujirumors.com/?p=143525)). So DR is a highlight shoulder of the curve, not a global change.
- Highlight and Shadow act on the right and left half of the histogram only, gently in the mids and hard at the ends ([Peltier](https://www.jmpeltier.com/fujifilm-highlight-shadow-tones/)); how strong they look depends on the film's own contrast and on where the scene's pixels sit. Anecdote: DR400 with both at -2 resembles DR-P Weak. This is why DR vs highlight is hard to tell apart.
- Color Chrome: darkens saturated reds, yellows, greens; FX Blue darkens saturated blue, near nothing on B&W ([Fujifilm](https://fujifilm-x.com/en-gb/learning-centre/color-chrome-and-film-grain-effects), [pixls thread](https://discuss.pixls.us/t/what-is-color-chrome-effect-and-how-to-achieve-it/18760): a lightness-vs-chroma drop per hue). Clarity: midtone local contrast ([Fuji X Weekly](https://fujixweekly.com/2026/04/05/what-does-clarity-actually-do/)).
- Caution: pixls users say recent Fuji bodies are not just a LUT (grain depends on luminance, hue/saturation changes in highlights and shadows) ([thread](https://discuss.pixls.us/t/or-why-simulating-different-films-might-not-be-as-easy-as-you-think/19817)). Unmeasured.
- RAF layout is documented: big-endian header with CFA offset and length ([libopenraw](https://wiki.freedesktop.org/libopenraw/Fuji_RAF)), so overwriting pixel data in place is plausible.

**Ideas**
1. **Chart RAF, test globality first.** Overwrite an owner's uncompressed RAF's CFA with a grey ramp and colour patches (same length, header untouched), render it across the settings. Step zero: one patch alone vs. inside different surrounds and vs. a natural scene. If equal, fit per film a 3D LUT and per setting a 1D curve (shadow/highlight splines, DR shoulder, chroma-gated lightness for Color Chrome / FX Blue) in a few hundred renders. That is an exact structured simulator for the global part and could replace or pretrain the 3.5 ΔE proxy. If not equal, we know the bound.
2. **DR via header.** Same chart pixels with the DR tag in the header changed (if the camera honours it) separates the lift curve from the underexposure; otherwise use two real DR100 / DR400 shots of the same scene.
3. **Soft labels from curve distance.** With measured curves, compute the distance between settings (DR400+highlight -2 vs DR-P-like looks) and train shadow / highlight / DR heads on that distance, not on the grid step. Could stop the shrink to the middle where settings are near-equivalent.

### Angle 10: Scene variety (2026-11-06)

Licence pages and Brooks et al. read; nothing downloaded. Disk: keep sources as ~640 px JPEGs and unprocess on the fly (a 16-bit TIFF is ~1.6 MB a scene).

| Source | Size | Licence | Ship a model trained on it? |
|---|---|---|---|
| [Open Images V7](https://storage.googleapis.com/openimages/web/factsfigures_v7.html) | 41,620 val, 125,436 test, ~9M train; per-image licence and author in the [metadata](https://storage.googleapis.com/openimages/web/download_v7.html); GB per split not listed | images CC BY 2.0 (Google doesn't vouch per image), labels CC BY 4.0 | Likely; keep the licence list, filter to what the metadata says |
| COCO | per-image licence id in the JSON (CC BY, BY-SA and BY-NC-SA seen second-hand); terms page unreadable | labels CC BY 4.0, photos Flickr's | Only ids without NC/ND; counts not verified |
| [Unsplash Lite](https://github.com/unsplash/datasets) | 25,000 photos, URLs and metadata (~1 GB) | its TERMS.md: train models "for internal business purposes", no sharing the data, delete on a dispute, indemnity for model claims (Full: non-commercial) | Grey: public weights aren't "internal"; experiments only until asked. Photos are graded, too |
| [PD12M](https://huggingface.co/datasets/Spawning/PD12M) | 12.4M, metadata ~40 GB, images on S3 | CDLA-Permissive-2.0, all CC0 / public domain | Safest; mostly museum scans, filter by `source` |
| Places365 | server refused | - | not reached |
| Flickr CC | per photo | API terms bar commercial use | skip |

Never commit images (public repo); keep ID lists.

**Unprocess.** Brooks et al. ([arXiv 1811.11127](https://arxiv.org/abs/1811.11127)) use smoothstep and gamma 2.2, a random camera matrix, and say local tone mapping isn't modelled. We can do better: 530 owner scenes have the Mac decode and the camera's neutral render, so fit the inverse of the X-E5's own render (monotone per-channel curve plus 3x3) and treat web JPEGs as such renders. Errors: clipped highlights have no headroom ([Nguyen and Brown](https://www.eecs.yorku.ca/~mbrown/pdf/cvpr2016_raw_reconstruction.pdf)), so DR100 only; sRGB clips saturated colours; phone JPEGs have local tone and no noise. Gate, no camera needed: unprocess the owner's neutral renders, send true decode and unprocessed one through the proxy with 100 recipes; the gap is the cost, and it must sit well below 3.5.

**Scene facts.** A web JPEG is already white-balanced, so the input equals a decode at as-shot WB and temperature/tint are only metadata; they matter for fixed-WB looks (Auto neutralises). Draw temperature, tint, baseline exposure and ISO jointly from the 530 owner scenes, conditioned on a scene class (day, indoor, night) and the JPEG's gray-world warmth, so Auto stays honest.

**Ideas**
1. **Pseudo-RAF labels.** Re-mosaic an unprocessed image into the X-Trans pattern and write it into an owner RAF (angle 25's header trick): the camera renders true labels for chosen synthetic scenes (83 MB per upload, transient) and measures unprocessing error directly.
2. **Choose scenes, then mine.** k-center on scene_vec plus DINO embeddings against the owner set picks gaps (night, tungsten, saturated); then keep scenes where proxy ensemble members disagree most.

### Angle 11: Analysis by synthesis (2026-11-06)

Read in full or near full: [CanonCGT, arXiv 2606.01638](https://arxiv.org/html/2606.01638) (first 100k characters), [Filter Style Transfer, ECCV 2020](https://ar5iv.labs.arxiv.org/html/2007.07925), [RoPE, arXiv 2405.08719](https://arxiv.org/html/2405.08719v2) (first 100k). Search snippets only: [Robust NPE](https://ar5iv.labs.arxiv.org/html/2210.06564), color-transfer-by-optimal-transport pages, [unpaired smartphone ISP](https://openaccess.thecvf.com/content/CVPR2025W/MAI/html/Arhire_Learned_Lightweight_Smartphone_ISP_with_Unpaired_Data_CVPRW_2025_paper.html).

- Plain distribution or transport matching between images of different scenes has no content correspondence, so it moves scene colour along with look; the OT colour-transfer literature I found works on same-scene pairs. No paper fits a colour transform between content-free image sets and reports a cross-scene number, so nothing there replaces the critic as it is.
- CanonCGT (a "canonical" neutral pivot, then a LUT to the reference's grade) is scored on same-image regions only; its cross-content quality is a 25-person user study, and it tested no compression or unknown-source references. Its numbers don't tell us how cross-scene looks transfer.
- Filter Style Transfer is the one method that estimates a global transform across content: a net undoes the filter from the reference alone (trained on COCO with 26 filters), with a per-pixel uncertainty from class-mean plus deviation, then a regularised, uncertainty-weighted polynomial colour fit between the estimate and the reference. 18 held-out filters: dE00 6.15; 17 unseen real-app filters: about 5.9. Only 100 images and qualitative real photos.
- RoPE fixes a simulator-to-reality gap with a labelled real calibration set: fine-tune the embedding, then couple real observations to simulated ones by semi-balanced transport and mix their posteriors. The transport step mattered most in its ablation.

Ideas
1. **De-render then fit (angle 28).** Train a net on our camera pairs (render of any recipe to the same scene's neutral, plus uncertainty), fit a per-channel tone curve and 3x3 matrix between each example and its estimate, and use that transform (scene cancelled by construction) as encoder input or to pick among training transforms by nearest neighbour. Could lower the score since the chooser then compares aligned pixels, not scenes; augment with JPEG, resize, overlays inside the net only.
2. **Wild calibration (angle 29).** Fetch dozens more Commons sessions (split by photographer), fine-tune an embedding adapter on half, and replace the argmin by a transport-weighted vote over camera-render embeddings. Could lower it because the 4.8 vs 8.4 gap is a domain gap that only wild labels measure and shrink.
3. **Match the channel (cheap).** Apply each example file's own quantisation, size and chroma subsampling to training references and candidate renders, and convert any ICC profile to sRGB: `common.load_photo` ignores embedded profiles, though none of the 10 downloaded wild files carries one, so check on the full pool first.

### Angle 12: Apps today (2026-11-06)

Read: store and product pages, all 2026. No independent accuracy review of any app turned up; Reddit not reached.

| App | Input and price | Claim / what users say |
|---|---|---|
| [ToneChef](https://apps.apple.com/us/app/tonechef/id6760789552) | 1-4 reference photos plus camera model; free, paid credits | "ready to dial in" settings; 1 rating, no reviews |
| [Color Pal](https://mwm.ai/apps/color-pal-app/6774219494) | one library photo; price not listed; pushes to camera over USB, exports LUT | palette, tone, WB analysis; 5 ratings (June 2026) |
| [Fuji Frame](https://apps.apple.com/no/app/id6780652234) | one image or text; free, Pro about 99 NOK/month | "engineered to emulate"; split-toning "approximates"; no reviews |
| [Fujicipe](https://www.hunted.space/product/fujicipe) | any photo; free first recipes, credit packs | tuned to the body; maker admits copied recipes often missed; 0 upvotes |
| [recipe detector](https://dev.to/henry_pham/from-pixels-to-presets-building-an-ai-that-masters-camera-recipes-30gd) | one image; web | CNN with several heads, trained on Fuji X Weekly images; "85%" never defined, no held-out set stated |
| LUT-from-reference tools (HyperLuts, Imagen, Color.io, Retouch4me) | source plus reference | vendor claims only; output is a LUT, not settings |

- [Fuji X Weekly's test](https://fujixweekly.com/2026/06/29/ai-cant-match-the-aesthetic-correctly/) (2026-06-29): known-recipe photos given to chatbots and recipe apps. Across 20 tries the true film sim was never picked, Classic Chrome nine times, results changed on repeat, one pairing was invalid on the camera. His verdict: no better than random.
- Nobody asks for a chart or RAW. Nobody shows uncertainty or abstains; all return one confident recipe. Likely method: a vision model or CNN guessing from the look and from popular-recipe priors (inference, not documented).
- Apps that read EXIF ([Filos](https://mwm.ai/apps/filos/6761323774), [filmdetect](https://github.com/honza/filmdetect)) are exact but only work on the camera's own JPEGs.

Ideas
1. **Three candidates, rendered on the user's own photo, pick one.** Closeness is judged by eye on a familiar scene, so cross-scene colour error never has to be solved exactly. Needs only a top-3 that spans the plausible set; the owner's pick is also label data (angle 24).
2. **Prior-bias check.** Classic Chrome dominates guesses because it dominates published recipes. Report our model's film-sim confusion matrix against the Fuji X Weekly prior; if we are no better than the prior on real photos, ship the prior mixture plus the chooser (angle 43).
3. **Beat them on their own test.** Their test is repeatable: run our model on the Fuji X Weekly photos with known recipes (X-E5 ones) as extra real validation scenes, and report consistency across rewordings/crops as a metric.

### Angle 13: Real recipe statistics (2026-11-06)

**Route.** Fuji X Weekly has no export: [its recipes hub](https://fujixweekly.com/recipes) only picks a sensor, settings sit on each post, and it claims 400+ recipes, some app-only (paid, so out). Public plain-settings sources I found: a GitHub collection of [81 X-Trans V recipes](https://github.com/adrianzzk/fujifilm-recipes) (X-E5 listed as compatible, each one a settings table citing its Fuji X Weekly post; no licence file, so keep only the numbers); [akirichev's X RAW Studio files](https://github.com/akirichev/fujifilm-recipes) (69 .FP1, X-T3 era); [ebrock's canonical-recipes.json](https://github.com/ebrock/inkframe-recipes) (10, machine-readable). Reading the 81 settings tables took 82 API calls, nothing saved. Realistic total: about 150 distinct X-Trans V/IV recipes as facts, 49 of ours included. Mind that the 81 and our library may overlap (same site).

**Shape (the 81, my count).** Film: Nostalgic Neg 26%, Classic Neg 16%, Classic Chrome 16%, Reala Ace 12%, Eterna 12%, mono 11%, Provia/Velvia/Astia under 8% together. WB: Kelvin ~45%, Auto 21%, Daylight 19%, rest rare (our random: Kelvin 24%, Auto 40%). Color Chrome Strong 63%, FX Blue spread. Color +4 in a third, +2..+4 in 60%. Clarity -2/-3 in 60%, 0 in 7% (random: 50% zero). Highlight median -1 (-2..0 dominates), shadow -2..+2.5, DR400 55% / DR200 26%. Shifts: R sd 4, B sd 3.8, mean B -2.6, correlation -0.32. Our library differs again (Classic Neg/CC 72%, Color Chrome Strong 84%): it is one person's taste, so perturbing it teaches that taste.

**Ideas**
1. **Replace uniform-random with prior-sampled recipes.** Fit independent marginals per setting plus film-conditional colour/clarity and a correlated R/B shift on the ~150, smoothed (Dirichlet add-0.5, tails kept so extremes still appear). Draw half of training from it, keep a 10-15% uniform floor. Why: random recipes (5.37) spend capacity on combinations nobody uses (positive highlight with Color -4), and the real/random gap suggests the prior does real work.
2. **Use the prior as a head target, not just data.** Mix the model's head with the prior (log-linear, learned weight per setting) and report the MAP under it. Why: shrinkage already moves answers to the middle; the prior's mode (Highlight -1, Clarity -2) is a better "middle" than 0.
3. **Prior-weighted validation.** Re-weight val/test cases by prior likelihood (no new renders) and report that next to the plain mean. Why: tells whether improvement on random recipes matters for real use; also stops us tuning toward the owner's library.

Not reached: Fuji X Weekly app popularity, per-recipe sample photos as scenes (copyrighted, no bulk route).

### Angle 16: Structured simulator (2026-11-06)

Read in full: the HTML of [Modular Neural ISP](https://arxiv.org/abs/2512.08564) (first ~100k of 273k characters; the supplement was cut off) and ParamISP's [supplement tables](https://arxiv.org/abs/2312.13313). Not reached: Modular's cross-camera tables and ablation supplement.

- Modular ISP: 0.45M to 3.9M parameters for the whole pipeline; the photofinishing nets are about 0.2M. Trained on 2,619 phone pairs, it reaches ΔE00 3.9 on 400 test pairs (Zurich: 8.2). Different task, but a structured net does not reach "2" either. Scene-dependent parts (gain, global curve x^a/(x^a+(c(1-x))^b), local grid, chroma LUT) are predicted per image by small nets from a downsampled image. White balance is not learned: gains come from the file's metadata. Code is CC BY-NC-SA, so it can't ship in our app; the formulas can be re-implemented.
- ParamISP (MIT): 14k training images over 5 cameras; conditioning on exposure parameters is worth only about +0.4 dB (34.1 to 34.5), +0.2 more with dropout on the parameters. Gains come from the right ISO, not from the structure.
- NILUT, AdaInt, SepLUT, LoR-LUT: small LUT-style colour maps; none tests unseen styles or few-scene generalisation of structured vs free nets.

Verdict: structure buys parameter efficiency and smoothness; no published evidence it lowers cross-scene error.

Designs (extends Angle 3 idea 2, which is not yet tried):
1. **Structured core plus a small FiLM residual.** In `Proxy.forward`, the recipe hypernet (cond MLP, then a linear head) emits a per-channel 1D curve (3 x 33 knots, in log space), a 17 x 17 a/b chroma LUT over (a, b) with a luma gate (two LUTs, for shadows and highlights), and a 4-coefficient grid on the existing blurred luma (b1, b2). The old FiLM stack shrinks to width 32, depth 2 and adds a residual with an L2 penalty. About 0.45M parameters for the head, 30k for the residual. Why it could beat 3.5: capacity sits in recipe space, so scenes can't be memorised through `scene_vec`.
2. **Scene scalars predicted, not given.** Drop the luma percentiles from `SCENE_DIM`. A tiny net on a 32 x 21 downsample predicts the curve's a, b, c offsets (about 30k parameters), keeping only as-shot WB, ISO and DR as metadata, as Modular does. Run it as a 2 x 2 test with design 1. Check that the fixed-WB penalty (6.4) falls.

Risk: the camera's local tone (DR, Clarity) may not fit a 4-coefficient grid; if lit ΔE doesn't move, the 3.5 is irreducible tone adaptation, which would be a result in itself.

### Angle 17: Decision-theoretic training (2026-11-06)

Read in full or near full: [CORN](https://ar5iv.labs.arxiv.org/html/2111.08851) (tables), [SORD soft labels](https://rauldiaz.github.io/pdfs/sord_cvpr_2019.pdf) (text extracted), [Procedural Material Generation with RL](https://cdfg.mit.edu/pdf/journal/2024-li-procedural-material-generation-with-reinforcement-learning.pdf), [HL-Gauss](https://arxiv.org/html/2403.03950) (first 100k chars), [Gao et al., reward overoptimization](https://ar5iv.labs.arxiv.org/html/2210.10760). Skimmed only: [Beckham and Pal unimodal](https://arxiv.org/abs/1705.05278), Shen's [minimum risk training](https://aclanthology.org/P16-1159/) (abstract).

- Ordinal evidence is thin where we live. CORN beats a plain cross-entropy head on age data (MORPH 2.98 vs 3.73 MAE, 20k images), SORD gains about 2 points of accuracy and 0.02-0.05 MAE; both are large-data and neither compares against L1 regression. HL-Gauss (cross-entropy on Gaussian-smoothed bins, mean read-out) helps when targets are noisy, not in clean settings. Nothing found with a few hundred examples.
- L1 already estimates the conditional median, so L1 alone does not explain shrinking; noisy inputs do (Angle 6).
- An image-space reward after supervised pre-training does beat parameter loss: the RL paper cuts LPIPS from 0.503 to 0.242 on synthetic and 0.620 to 0.571 on real photos. It kept the pre-trained model as an anchor with a KL penalty, mixed real and synthetic data, and added a Lab term. Dropping pre-training or the Lab term cost about 0.01 LPIPS on real photos.
- Exploiting a proxy is the rule: Gao et al. see gold reward fall as the proxy is pushed; a KL penalty only acts as early stopping; below about 2,000 labelled comparisons the proxy was near chance; unique data is what helps.

Ideas:
1. **Ordinal distribution heads for step-valued settings.** For highlight, shadow, colour, clarity, WB shifts add a softmax over steps with SORD labels (exp of minus distance), keep L1 as an auxiliary, read out the median (or the sampled-medoid). Changes `Encoder.heads`, `loss_fn`, `decode`, `hard_vec` (soft pick, as `pick` does now). Why: a spread keeps extremes as probability mass instead of an average, and the read-out is a choice, so it can be tuned on train folds. Expect small gains; test head-to-head, same steps.
2. **Look loss as anchored fine-tune, with sampled expected loss.** Start from the 3.72 checkpoint, ramp `--look` from 0, keep CE and L1, draw 4 recipes per case from the heads (Gumbel straight-through) and average `look_loss` over them. Add a second proxy and take the larger ΔE of the two. Pick the checkpoint on camera renders only. Why: last time's 3.93 was under-trained; anchoring plus pessimism is what the papers above used against exploitation.

### Angle 18: Knowing when it doesn't know (2026-11-06)

Read in full: [conformal risk control](https://arxiv.org/html/2208.02814v4) (HTML) and the domain-shift OOD paper [2603.11269](https://arxiv.org/html/2603.11269) (first 100k characters). Search snippets only: [Dheur et al., multi-output conformal](https://arxiv.org/abs/2501.10533), [Learn then Test](https://arxiv.org/pdf/2110.01052v4), [selective classification under shift](https://arxiv.org/pdf/2405.05160), clustered conformal ([2306.09335](https://arxiv.org/pdf/2306.09335)). No paper covers mixed categorical plus continuous outputs, or calibration from a handful of groups; that part is our own extrapolation.

- Conformal risk control bounds the expected value of any bounded loss that falls as a knob (a threshold) grows. The knob is chosen on n calibration losses with a B/(n+1) correction. Our loss, lit ΔE00 of "answer" against "copy the fallback", is bounded and can be clipped, so no coverage sets are needed.
- It needs exchangeable calibration cases. Our cases within a session are not: their scenes share a camera and light. Shift breaks the guarantee by the total-variation distance, and the paper leaves estimating the shift to future work. So an honest guarantee is per new session at best, and today val has about one session.
- Distance scores such as Mahalanobis and kNN lose sensitivity to domain shift when trained on one domain only, which fits "strangers' photos look in-distribution to us"; the paper's fix needs a strong teacher and is untested for few domains.

Ideas:
1. **Per-setting gate with a library fallback, measured offline.** For each head, gate = encoder entropy (or ensemble-seed disagreement) below a threshold; below it, copy the most common real-library value (film, WB mode) or the neutral. Fit each threshold on held sessions, leave-one-session-out, using the lit-ΔE gain of answering over falling back. Measure: risk-coverage curve per head on val2 and the 7 wild cases, then end-to-end lit ΔE of the gated recipe vs the ungated one. Free: no camera, uses saved logits. Also tells whether film at 53% is better replaced by the library's film.
2. **OOD flag from 2–3 own photos.** Score each example by distance of its (frozen DINO plus colour-stats) embedding to the 530 owner-scene embeddings plus seed disagreement; check that the 7 wild cases and the 10 downloaded images score higher than val2 and that the score tracks lit ΔE (rank correlation). If so, below a cutoff the app shows "low confidence, nearest popular recipe". Wild set is tiny, so report only a rank test, not a cutoff.

### Angle 21: Shrinkage from noisy inputs (2026-11-06)

Read in part: [Ting I](https://arxiv.org/html/2412.05806v2) (first 100k of 184k characters) and [Ting II, LatentNN](https://arxiv.org/html/2512.23138v2) (first 100k of 146k); the first PDF would not extract. Search only for the rest: no source found for stretching predictions of a deep net.

- Ting I: with independent input noise the slope shrinks by signal variance over signal plus noise variance, regardless of data size, label noise or loss; correlated features (many pixels carrying the same signal) lessen it. Ting II fixes it by optimising latent true inputs jointly with the weights, but needs the input noise sigma known, was tested on 1,000 samples with 3-100 features, and reports only the attenuation factor, never error, and no comparison with post-hoc rescaling.
- The reviewer is right in the basic case: for a model that is the conditional median, the held-out slope of truth on prediction is 1, and stretching adds spread, so it raises L1 error. Shrunk output is exactly what is optimal when the input is noisy.
- It is wrong when the fit is not the conditional median: extra shrink from weight decay, early stopping, ensembling or too few sessions (held-out slope of truth on prediction above 1), or when the real score (render ΔE) is not L1 on the setting, e.g. a bimodal posterior where the middle renders badly (Angle 17).
- Our noise is not a fixed sigma: it is the scene, and we have replicates (one recipe, many scenes), so its covariance can be measured.

Ideas:
1. **Replicate-based reliability and slope, no training.** Per setting, take pairs of example sets of the same recipe on different scenes; reliability = correlation of the two predictions, plus the held-out slope of truth on prediction (leave-session-out). Slope near 1: do not stretch, shrink is optimal. Slope clearly above 1: stretch by it, then check lit ΔE. Also plot prediction spread against number of photos (1, 2, 3, 5): growth means noise attenuation, flat means loss or capacity.
2. **Regression calibration with the within-recipe covariance.** From the replicates estimate the scene covariance of the frozen features, whiten it away (project out scene directions, as in nuisance-attribute projection), then fit the heads on the cleaned features. Measure by lit ΔE, extreme-value bins of highlight, shadow and Kelvin, and the slope; keep only if it beats a random-direction projection of equal rank.

### Angle 26: Signatures within a photo (2026-11-06)

Read in full: a [film-gamut write-up from dye densities](https://thomaswilshaw.github.io/2024/05/08/film-shape.html) (Ektachrome, not Fuji). I did not read any paper in full. Searches for image-forensics work (camera-model ID uses wavelet, noise and CFA traces, not colour curves) and for measured per-hue lightness/chroma data on Fuji stocks found nothing usable. So this is reasoning from the film physics, not a literature result.

What carries over: a subtractive film's reachable chroma shrinks toward neutral as lightness rises (highlights desaturate), and the most saturated colours sit at high density, hence dark; hues also bend with density (reds and greens drift to yellow in mids). A film or Color Chrome therefore changes the shape of the chroma ceiling over L, per hue. Scene content decides which colours exist, so means and slopes confuse scene with film; the upper envelope (a high quantile) is the part a scene with any saturated object of that hue still reveals. Weakness: a photo with no saturated blue says nothing about blue, so every feature needs a mask.

**Feature (in `dino.py`, on the Lab batch `near_neutral_cast` already takes).** hue h = atan2(b,a) in 12 sectors, C = hypot(a,b); soft weights w_k(h)*sigmoid((C-8)/2) and the three L bands. Per sector k and band j, with the weighted mass m_kj:
1. ceiling c_kj = weighted 90th percentile of C (sort, cumulative weight);
2. highlight roll-off r_k = log(c_k,high+1) - log(c_k,mid+1); darkening d_k = L at C above c_k,mid minus L at C below it (mean L difference within the sector).
Output 12x(3+1+1), plus a mask m_k>threshold; mean over a photo's sectors masked, keep the per-photo features unpooled for the set head, and max over photos for the ceiling (an envelope across photos is still scene-free).

**Cheap test (no GPU, existing renders).** Over camera renders of every (scene, recipe): 1) two-way ANOVA per feature, share of variance explained by film and by Color Chrome/FX Blue versus by scene; keep features with film share clearly above scene share. 2) Paired check: render minus the same scene's neutral render should show the drop in the affected sectors (reds/yellows/greens, blue for FX Blue). 3) Logistic regression of film on the features alone, leave-one-session-out, versus the same on the existing histograms. 4) Run it on the 7 wild cases and the Commons images; if the film share collapses there, the feature is a camera-render artefact.

### Angle 43: Retrieval as the product (2026-11-06)

Fetched and read through a summariser, not line by line: [CSD](https://arxiv.org/html/2404.01292v1) tables. Abstract or snippet only: [CanonCGT](https://arxiv.org/abs/2606.01638), [RetouchLLM](https://arxiv.org/pdf/2510.08054) (compares histogram, Gram and CLIP selection; PDF too big to open), [k-DPP vs MMR](https://arxiv.org/abs/2407.04573). I found no paper that retrieves a finishing recipe from a library by example photos.

- CSD on WikiArt (80k images, zero-shot) R@1: VGG Gram 26%, DINO 44%, CLIP 52%, CSD-B 56%, CSD-L 65%. Gram is weakest, but artist style is brushwork and subject, not a global grade. CSD avoids colour jitter because colour is style.
- [Recognizing Image Style](https://arxiv.org/abs/1311.3715): Lab histograms mAP 0.29 vs CNN features 0.54 on AVA Style (mood and composition, not a fixed grade). No source gives retrieval accuracy for a global colour transform across scenes; wild2 can.
- No source says how many entries or samples suffice. With about 130 recipes at 2-3 samples, expect film accuracy limited by how many recipes share a film.
- Diversity: MMR is greedy and cheap, k-DPP returns exactly k; no published recall comparison. For 3 of ~130, brute-force the best triple.

**Design.**
1. Per sample, scene-light features: Lab mean/std per L band, hue-sector chroma ceilings (Angle 26), mid-layer DINO statistics (Angle 7). Recipe vector = mean over its samples; query = mean over the examples.
2. Score = distance, multiplied by the current encoder's film posterior as a prior.
3. Top 3: choose the triple minimising expected ΔE to recipes drawn from the score softmax, with ΔE between recipes measured on cached renders of fixed scenes. Different by construction.
4. Adjust: start at the nearest recipe, move WB shift, Color, highlight, shadow by the encoder's prediction for the examples minus its prediction for that recipe's own samples (scene bias cancels); clip to 2 steps.

**Cheap wild2 test.** Leave-one-recipe-out: drop the case's recipe from the library. Using cached renders of the 5 owner RAWs (no camera), report film match and lit ΔE of nearest, best-of-3 and nearest plus delta, against 8.3 (encoder) and 9.0 (most common). Best-of-3 under 8.3 is a pass; the delta step is kept only if it beats nearest alone.
