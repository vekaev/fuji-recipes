# Ideas from outside (the research agents' log)

A research agent takes the next open angle every 30 minutes, reads widely, and adds what it found under "Findings". The
orchestrator decides what becomes an experiment (`LOOP.md`). Summaries in our own words with links, no long quotes: this
repo is public.

## Angles

- [x] 1. Reddit, photographers: r/fujifilm, r/fujix, r/FujiXWeekly, r/AskPhotography. How people work out a recipe from a photo by eye, which settings they say can or can't be told apart, what tricks work.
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
- [ ] 13. Real recipe statistics: which film, WB and shift combinations published recipes actually use (Fuji X Weekly app filters, recipe sites), as a joint prior or mixture weights, and their sample photos as extra validation scenes.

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
