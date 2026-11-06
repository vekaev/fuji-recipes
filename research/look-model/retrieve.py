# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "tifffile", "torch", "scikit-image", "timm", "safetensors"]
# ///
"""Retrieval instead of prediction (IDEAS Angle 43): which published recipe sits nearest the example photos? Local only.

uv run research/look-model/retrieve.py library        -> library.json (owner's val + train_pool recipes with samples, the
                                                         public recipes outside wild2) and their photos in look-wild/fxw-library
uv run research/look-model/retrieve.py jobs           -> how many renders are still to do
uv run research/look-model/retrieve.py render N       -> the next N on the camera (hold cam_lock around this)
uv run research/look-model/retrieve.py features       -> per-photo features and the encoders' embeddings
uv run research/look-model/retrieve.py eval           -> ceiling, retrieval arms, paired comparison (results.json)
uv run research/look-model/retrieve.py extra          -> fixed lists (the library's medoids) against retrieval and the encoders
uv run research/look-model/retrieve.py exact N        -> score2's exact protocol (truth's texture) for the primary picks and the medoid

Clean colour wild2 only. Texture doesn't show at this size and score2 copies it from the truth, so library recipes and the
truth are both rendered at sharpness 0, NR 0, no grain ("canonical"); `exact` measures what that costs. Every eval scene is a
DR100 shot, so a recipe's DR doesn't render: all are set to DR100, as the cases are.
"""
import base64, itertools, json, math, os, random, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recipes as R
from recipes import DATA

PUB = os.path.expanduser("~/Library/Caches/FujiRecipes/look-wild/fxw-library")
OUT = f"{DATA}/retrieve"
SAMPLES = os.path.expanduser("~/Documents/FujiRecipes/samples")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FUJI = os.path.join(REPO, ".build/debug/fuji")
CACHE = f"{DATA}/eval-renders"
MONO = set(R.MONO)
IMG = (".jpg", ".jpeg", ".png")
LIT = 10.0
NEAR = 4
ENCODERS = ("r6-wide0.pt", "r6-mid0.pt")
os.makedirs(OUT, exist_ok=True)


def canon(s, texture=None):
    t = dict(s, dynamic_range="DR100", sharpness=0, high_iso_nr=0, grain_roughness="Off", grain_size="Off")
    if texture: t.update({k: texture.get(k, t[k]) for k in ("sharpness", "high_iso_nr", "grain_roughness", "grain_size")})
    return R.finish(t)


def key(raf, s):
    return raf + "|" + json.dumps(s, sort_keys=True)


def cases():
    clean = set(json.load(open(f"{DATA}/wild2-clean.json")))
    return [c for c in json.load(open(f"{DATA}/cases-wild2.json")) if c["id"] in clean and c["recipe"].get("color") is not None]


def library():
    return json.load(open(f"{OUT}/library.json"))


def cmd_library():
    import prior
    os.makedirs(PUB, exist_ok=True)
    out = []
    split = json.load(open(f"{DATA}/library-split.json"))
    allowed = set(split["val"]) | set(split["train_pool"])
    for slug, s in R.library():
        if slug not in allowed: continue
        d = os.path.join(SAMPLES, slug)
        files = sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(IMG)) if os.path.isdir(d) else []
        if files: out.append({"id": "own:" + slug, "settings": canon(s), "files": files})
    n_own = len(out)
    tree = json.loads(prior.gh(f"repos/{prior.REPO}/git/trees/HEAD?recursive=1"))["tree"]
    assets = [t["path"] for t in tree if t["path"].startswith("assets/")]
    paths = sorted(t["path"] for t in tree if t["type"] == "blob" and t["path"].endswith(".md") and "/" in t["path"])
    wild2 = set(json.load(open(f"{DATA}/wild2-paths.json")))
    dropped, bytes_ = [], 0
    for p in paths:
        if p in wild2: continue
        stem = os.path.splitext(os.path.basename(p))[0]
        pics = sorted(a for a in assets if re.fullmatch(re.escape(stem) + r"-\d+\.(jpe?g|png)", os.path.basename(a), re.I))
        d = json.loads(prior.gh(f"repos/{prior.REPO}/contents/{urllib.parse.quote(p)}"))
        s = prior.parse(base64.b64decode(d["content"]).decode("utf-8", "ignore"))
        if not s or not pics:
            dropped.append(p); continue
        files = []
        for a in pics:
            dest = f"{PUB}/{os.path.basename(a)}"
            if not os.path.exists(dest):
                req = urllib.request.Request(f"https://raw.githubusercontent.com/{prior.REPO}/HEAD/{urllib.parse.quote(a)}", headers={"User-Agent": "FujiRecipesLookModel/0.1"})
                data = urllib.request.urlopen(req, timeout=60).read(); open(dest, "wb").write(data); bytes_ += len(data)
            files.append(dest)
        out.append({"id": "pub:" + stem, "settings": canon(s), "files": files})
    json.dump(out, open(f"{OUT}/library.json", "w"), indent=1, ensure_ascii=False)
    colour = [e for e in out if e["settings"]["film"] not in MONO]
    print(f"library {len(out)}: {n_own} owner's, {len(out) - n_own} public; {len(colour)} colour; {bytes_ / 1e6:.0f} MB downloaded; dropped {dropped}")
    refs = {os.path.basename(f) for c in json.load(open(f"{DATA}/cases-wild2.json")) for f in c["ref_files"]}
    print("library photos that are also wild2 examples:", sorted(refs & {os.path.basename(f) for e in out for f in e["files"]}))


def scene_order(cs):
    """Scenes by greedy cover: the first few give every case one eval scene, so a stopped run still means something."""
    left, order = {c["id"] for c in cs}, []
    scenes = sorted({r for c in cs for r in c["evals"]})
    while scenes:
        best = max(scenes, key=lambda r: (sum(c["id"] in left and r in c["evals"] for c in cs), sum(r in c["evals"] for c in cs), r))
        order.append(best); scenes.remove(best)
        left -= {c["id"] for c in cs if best in c["evals"]}
    return order


def all_jobs():
    cs, lib = cases(), library()
    jobs, seen = [], set()
    def add(raf, s):
        k = key(raf, s)
        if k not in seen: seen.add(k); jobs.append((raf, s))
    for raf in scene_order(cs):
        for c in cs:
            if raf in c["evals"]: add(raf, canon(c["recipe"]))
        for e in lib:
            if e["settings"]["film"] not in MONO: add(raf, e["settings"])
    return jobs


def done_map():
    p = f"{OUT}/done.json"
    return json.load(open(p)) if os.path.exists(p) else {}


def render(jobs):
    """Render through the camera, recording key -> jpeg. Caller holds the lock."""
    done = done_map(); t0 = time.time()
    with tempfile.TemporaryDirectory() as t:
        jp, mp = os.path.join(t, "jobs.jsonl"), os.path.join(t, "manifest.jsonl")
        with open(jp, "w") as f:
            for raf, s in jobs: f.write(json.dumps({"raf": raf, "settings": s}) + "\n")
        r = subprocess.run([FUJI, "render-batch", jp, "--cache", CACHE, "--manifest", mp], capture_output=True, text=True)
        if r.returncode != 0: sys.exit("render-batch failed: " + (r.stdout + r.stderr).strip()[-400:])
        out = {json.loads(l)["line"]: json.loads(l).get("jpeg") for l in open(mp)}
    fails = 0
    for i, (raf, s) in enumerate(jobs):
        if out.get(i): done[key(raf, s)] = out[i]
        else: fails += 1
    json.dump(done, open(f"{OUT}/done.json", "w"))
    took = time.time() - t0
    with open(f"{OUT}/camera.log", "a") as f: f.write(f"{time.strftime('%H:%M:%S')} {len(jobs)} jobs {took:.0f} s {fails} failed {r.stdout.strip()[-60:]}\n")
    print(f"{len(jobs)} jobs in {took:.0f} s, {fails} failed")


def cmd_jobs():
    done = done_map()
    print(sum(key(r, s) not in done for r, s in all_jobs()))


def cmd_render():
    done = done_map()
    todo = [(r, s) for r, s in all_jobs() if key(r, s) not in done][:int(sys.argv[2])]
    if todo: render(todo)


def photo_stats(x):
    """Scene-light numbers for one photo: tone percentiles, cast by L band, hue-sector chroma ceilings."""
    from skimage.color import rgb2lab
    lab = rgb2lab(x.astype(np.float64)).reshape(-1, 3)
    L, a, b = lab.T
    C = np.hypot(a, b); h = (np.degrees(np.arctan2(b, a)) + 360) % 360
    f = list(np.percentile(L, [1, 5, 10, 25, 50, 75, 90, 95, 99])) + [a.mean(), b.mean(), a.std(), b.std(), C.mean(), np.percentile(C, 90)]
    for lo, hi in ((0, 35), (35, 70), (70, 101)):
        m = (L >= lo) & (L < hi)
        n = (m & (C < 15))
        f += [m.mean()] + ([a[m].mean(), b[m].mean(), a[m].std(), b[m].std(), C[m].mean()] if m.sum() > 20 else [0] * 5)
        f += [a[n].mean(), b[n].mean()] if n.sum() > 20 else [0, 0]
    for s in range(8):
        m = (h >= s * 45) & (h < (s + 1) * 45) & (C > 3)
        f.append(np.percentile(C[m], 95) if m.sum() > 50 else 0.0)
    return np.array(f, np.float32)


def cmd_features():
    import torch
    import common, dino, encoder as enc, predict as pm
    cs, lib = cases(), library()
    photos = sorted({f for e in lib for f in e["files"]} | {f for c in cs for f in c["ref_files"]})
    imgs = {}
    for f in photos:
        try: imgs[f] = common.load_photo(f)
        except Exception as ex: print("unreadable", f, ex)
    print(len(imgs), "photos", flush=True)
    stats = {f: photo_stats(x) for f, x in imgs.items()}
    m = dino.load_model(ENCODERS[1], enc.dev)     # its backbone is the frozen ViT
    midd = {}
    with torch.no_grad():
        for f, x in imgs.items():
            t = torch.tensor(x)[None].permute(0, 3, 1, 2).to(enc.dev)
            up = torch.nn.functional.interpolate(t, dino.SIZE, mode="bilinear", align_corners=False)
            layers = m.backbone.get_intermediate_layers((up - m.mean) / m.std, n=[2, 5, 8], reshape=False, norm=False)
            midd[f] = torch.cat([torch.cat([l.mean(1), l.std(1)], 1) for l in layers], 1)[0].cpu().numpy()
    print("dino mid done", flush=True)
    emb = {}
    for name in ENCODERS:
        mod = dino.load_model(name, enc.dev)
        def embed(files):
            ok = [f for f in files if f in imgs]
            with torch.no_grad():
                t = torch.tensor(np.stack([imgs[f] for f in ok]))[None].to(enc.dev)
                e = mod.embed(t)
                probs, reg = pm.answer([mod], t)
            return {"e": e[0].cpu().numpy(), "film": probs["film"].numpy(), "answer": enc.decode(probs, reg[0].cpu().numpy())}
        out = {"lib": {e["id"]: embed(e["files"]) for e in lib}, "case": {}, "fold": {}}
        for c in cs:
            refs = c["ref_files"]
            out["case"][c["id"]] = embed(refs)
            # the recipe itself in the library, from one example; the others ask
            out["fold"][c["id"]] = [{"self": embed([refs[i]]), "query": embed(refs[:i] + refs[i + 1:])} for i in range(len(refs))]
        emb[name] = out
        print(name, "done", flush=True)
    import pickle
    pickle.dump({"stats": stats, "mid": midd, "emb": emb}, open(f"{OUT}/features.pkl", "wb"))


def lab_of(path):
    from PIL import Image
    from skimage.color import rgb2lab
    im = Image.open(path).convert("RGB")
    if im.size == (640, 480): im = im.crop((0, 28, 640, 452))     # score2's crop and shrink
    im = im.resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    return rgb2lab(np.asarray(im, dtype=np.float64) / 255.0)


def lit_delta(A, B):
    from skimage.color import deltaE_ciede2000
    h, w = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1])
    A, B = A[:h, :w], B[:h, :w]
    d = deltaE_ciede2000(A, B)
    lit = np.maximum(A[..., 0], B[..., 0]) >= LIT
    return float((d[lit] if lit.any() else d).mean())


def matrices():
    """E[(case, lib index, raf)] = lit ΔE to the case's truth; D[l, m] between library recipes on the first scenes."""
    cs, lib = cases(), library()
    done = done_map()
    col = [i for i, e in enumerate(lib) if e["settings"]["film"] not in MONO]
    p = f"{OUT}/matrix.json"
    cache = json.load(open(p)) if os.path.exists(p) else {}
    labs = {}
    def L(path):
        if path not in labs: labs[path] = lab_of(path).astype(np.float32).astype(np.float64)
        return labs[path]
    missing = 0
    for c in cs:
        for raf in c["evals"]:
            t = done.get(key(raf, canon(c["recipe"])))
            for i in col:
                k = f"{c['id']}|{lib[i]['id']}|{raf}"
                if k in cache: continue
                j = done.get(key(raf, lib[i]["settings"]))
                if not t or not j: missing += 1; continue
                cache[k] = round(lit_delta(L(t), L(j)), 4)
    json.dump(cache, open(p, "w"))
    if missing: print("no render yet for", missing, "case x recipe x scene cells")
    # recipe to recipe, for spreading: fixed scenes, no case involved
    p2 = f"{OUT}/recipe-delta.npy"
    scenes = scene_order(cs)[:6]
    if os.path.exists(p2): D = np.load(p2)
    else:
        D = np.zeros((len(lib), len(lib)))
        for a, b in itertools.combinations(col, 2):
            v = []
            for raf in scenes:
                ja, jb = done.get(key(raf, lib[a]["settings"])), done.get(key(raf, lib[b]["settings"]))
                if ja and jb: v.append(lit_delta(L(ja), L(jb)))
            D[a, b] = D[b, a] = np.mean(v) if v else np.nan
        if not missing: np.save(p2, D)
    return cache, D, col


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)).astype(float), np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


class Scorer:
    """Similarity arms: each returns, per query, a score per library index (higher = nearer)."""
    def __init__(self, lib, cs):
        import pickle
        self.lib, self.cs = lib, cs
        self.f = pickle.load(open(f"{OUT}/features.pkl", "rb"))
        self.hand = {}
        for name, src in (("lab", self.f["stats"]), ("mid", self.f["mid"])):
            self.hand[name] = self._prep(src)
        self.tau_emb = {}
        for name in ENCODERS:
            E = np.stack([self.f["emb"][name]["lib"][e["id"]]["e"] for e in lib])
            self.hand[name] = (E.mean(0), E.std(0) + 1e-6, (E - E.mean(0)) / (E.std(0) + 1e-6))

    def _prep(self, src):
        X = np.stack([np.mean([src[f] for f in e["files"] if f in src], 0) for e in self.lib])
        mu, sd = X.mean(0), X.std(0) + 1e-6
        return mu, sd, (X - mu) / sd

    def dist(self, name, q):
        mu, sd, Z = self.hand[name]
        return np.sqrt(((Z - (q - mu) / sd) ** 2).sum(1)) / math.sqrt(Z.shape[1])

    def z(self, d, allowed):
        return d / (d[allowed].std() + 1e-6)

    def query(self, files=None, case=None, fold=None):
        q = {"lab": np.mean([self.f["stats"][f] for f in files], 0), "mid": np.mean([self.f["mid"][f] for f in files], 0)}
        for name in ENCODERS:
            src = self.f["emb"][name]["case"][case] if fold is None else self.f["emb"][name]["fold"][case][fold]["query"]
            q[name] = src["e"]; q["film:" + name] = src["film"]; q["answer:" + name] = src["answer"]
        return q

    def arms(self, q, allowed, extra=None):
        """extra: name -> distance for an added entry (the recipe itself)."""
        import common
        lib = self.lib
        dd = {n: self.dist(n, q[n]) for n in ("lab", "mid", *ENCODERS)}
        film = np.array([common.FILMS.index(e["settings"]["film"]) for e in lib])
        out = {}
        z = lambda n: self.z(dd[n], allowed)
        out["lab"] = -z("lab")
        out["dino-mid"] = -z("mid")
        out["lab+dino (a)"] = -(z("lab") + z("mid")) / 2
        for n, short in zip(ENCODERS, ("wide0", "mid0")):
            out[f"{short} emb"] = -z(n)
            out[f"{short} emb+film"] = -z(n) + np.log(q["film:" + n][film] + 1e-6)
        both = (z(ENCODERS[0]) + z(ENCODERS[1])) / 2
        out["both emb"] = -both
        fp = (q["film:" + ENCODERS[0]] + q["film:" + ENCODERS[1]]) / 2
        out["both emb+film (b)"] = -both + np.log(fp[film] + 1e-6)
        # encoders' own answers, snapped to the nearest library recipe
        for n, short in zip(ENCODERS, ("wide0", "mid0")):
            out[f"snap {short}"] = -np.array([R.distance(canon(q["answer:" + n]), e["settings"]) for e in lib], float)
        return out


def triple(score, allowed, D, top=25):
    """The three that minimise the expected ΔE to a recipe drawn from the softmax of the score (Angle 43)."""
    idx = np.array(allowed)
    w = np.exp(score[idx] - score[idx].max()); w /= w.sum()
    cand = idx[np.argsort(-score[idx])[:top]]
    best, bc = None, 1e9
    for t in itertools.combinations(cand, 3):
        c = float((w * D[np.ix_(idx, t)].min(1)).sum())
        if c < bc: best, bc = t, c
    return list(best)


def fixed_triple(allowed, D):
    """No look at the examples: the library's three medoids (equal weights over the allowed recipes)."""
    idx = np.array(allowed); best, bc = None, 1e9
    for t in itertools.combinations(idx, 3):
        c = float(D[np.ix_(idx, t)].min(1).mean())
        if c < bc: best, bc = t, c
    return list(best)


def boot_line(name, a_per, b_per, day):
    """compare.py's numbers: b - a per case, case error, two-way error (recipes and days drawn together)."""
    ids = sorted(a_per)
    d = {i: np.mean([b_per[i][k] for k in a_per[i]]) - np.mean(list(a_per[i].values())) for i in ids}
    m = float(np.mean(list(d.values()))); se = float(np.std(list(d.values()), ddof=1) / math.sqrt(len(d)))
    cell = {i: [(day[k], b_per[i][k] - a_per[i][k]) for k in a_per[i]] for i in ids}
    groups = sorted({g for v in cell.values() for g, _ in v})
    rng = random.Random(0); boots = []
    for _ in range(2000):
        pick = [rng.choice(groups) for _ in groups]; n = {g: pick.count(g) for g in groups}
        s = w = 0.0
        for i in (rng.choice(ids) for _ in ids):
            for g, x in cell[i]: s += n[g] * x; w += n[g]
        if w: boots.append(s / w)
    sb = float(np.std(boots))
    return f"{name}: b-a {m:+.2f} case ±{se:.2f} two-way ±{sb:.2f} {'REAL' if abs(m) > 2 * sb else 'noise'}"


def baselines(cs):
    ids = {c["id"] for c in cs}
    out = {}
    for l in open(f"{DATA}/scores2.jsonl"):
        r = json.loads(l)
        if r.get("set") == "wild2" and "cases" in r and r["label"] in ("baseline library-mean", "r6 wide0", "r6 mid0", "r6 wide1"):
            out[r["label"]] = {x["id"]: x["per"] for x in r["cases"] if x["id"] in ids}
    return out


def cmd_eval():
    cs, lib = cases(), library()
    M, D, col = matrices()
    S = Scorer(lib, cs)
    sc = {s["raf"]: s for s in json.load(open(f"{DATA}/scenes.json"))}
    day = {os.path.basename(r): s["time"][:10] for r, s in sc.items()}
    base = baselines(cs)
    def per(c, i):
        return {os.path.basename(r): M[f"{c['id']}|{lib[i]['id']}|{r}"] for r in c["evals"] if f"{c['id']}|{lib[i]['id']}|{r}" in M}
    def E(c, i):
        p = per(c, i); return float(np.mean(list(p.values()))) if p else np.nan
    results = {}
    for mode in ("excl", "open"):
        print(f"\n=== {'recipes within 4 steps of the truth excluded' if mode == 'excl' else 'nothing excluded'} ===")
        rows = {}; ceil = {"best": [], "median": [], "worst": [], "n": [], "rand3": [], "fixed1": [], "fixed3": []}
        arms_rows = {}
        for c in cs:
            truth = canon(c["recipe"])
            allowed = [i for i in col if mode == "open" or R.distance(truth, lib[i]["settings"]) > NEAR]
            allowed = [i for i in allowed if not np.isnan(E(c, i))]
            e = np.array([E(c, i) for i in allowed])
            ceil["best"].append(e.min()); ceil["median"].append(np.median(e)); ceil["worst"].append(e.max()); ceil["n"].append(len(e))
            # the expected best of 3 random recipes, exact from order statistics
            s = np.sort(e); n = len(s)
            ceil["rand3"].append(sum(s[k] * math.comb(n - k - 1, 2) for k in range(n)) / math.comb(n, 3))
            medoid = allowed[int(np.argmin(D[np.ix_(allowed, allowed)].mean(1)))]
            ceil["fixed1"].append(E(c, medoid))
            ceil["fixed3"].append(min(E(c, i) for i in fixed_triple(allowed, D)))
            q = S.query(c["ref_files"], c["id"])
            for name, score in S.arms(q, allowed).items():
                rank = sorted(allowed, key=lambda i: -score[i])
                top3 = rank[:3]; spread = triple(score, allowed, D)
                a = arms_rows.setdefault(name, {"top1": {}, "best3": {}, "spread3": {}, "rho": [], "film": [], "picks": {}})
                a["top1"][c["id"]] = per(c, top3[0])
                a["best3"][c["id"]] = per(c, min(top3, key=lambda i: E(c, i)))
                a["spread3"][c["id"]] = per(c, min(spread, key=lambda i: E(c, i)))
                a["rho"].append(spearman(-score[allowed], e))
                a["film"].append(lib[top3[0]]["settings"]["film"] == c["recipe"]["film"])
                a["picks"][c["id"]] = {"top3": [lib[i]["id"] for i in top3], "spread": [lib[i]["id"] for i in spread]}
        print("library size per case", int(np.min(ceil["n"])), "-", int(np.max(ceil["n"])))
        for k in ("best", "median", "worst", "rand3", "fixed1", "fixed3"):
            v = np.array(ceil[k]); print(f"{k:8s} {v.mean():.2f} ±{v.std(ddof=1) / math.sqrt(len(v)):.2f}")
        mean = lambda d: float(np.mean([np.mean(list(v.values())) for v in d.values()]))
        print(f"{'arm':22s} top1  best3 spread3 rho   film")
        for name, a in arms_rows.items():
            print(f"{name:22s} {mean(a['top1']):.2f}  {mean(a['best3']):.2f}  {mean(a['spread3']):.2f}   {np.mean(a['rho']):+.2f}  {np.mean(a['film']):.2f}")
        results[mode] = {"ceil": {k: [float(x) for x in v] for k, v in ceil.items()}, "arms": arms_rows}
        for b in base:
            print(f"-- against {b} ({mean(base[b]):.2f})")
            for name in ("lab+dino (a)", "both emb+film (b)"):
                for kind in ("top1", "best3", "spread3"):
                    if not all(arms_rows[name][kind][i].keys() == base[b][i].keys() for i in base[b]):
                        print(name, kind, "scenes incomplete"); continue
                    print("  ", boot_line(f"{name} {kind}", base[b], arms_rows[name][kind], day))
    # the recipe itself in the library, represented by one of the case's photos; the others ask
    print("\n=== the true recipe in the library, one example as its sample, the others asking ===")
    hits = {}
    for c in cs:
        truth = canon(c["recipe"])
        allowed = [i for i in col if R.distance(truth, lib[i]["settings"]) > NEAR and not np.isnan(E(c, i))]
        n = len(c["ref_files"])
        for fold in range(n):
            self_f = c["ref_files"][fold]; ask = c["ref_files"][:fold] + c["ref_files"][fold + 1:]
            q = S.query(ask, c["id"], fold)
            scores = S.arms(q, allowed)
            # distances for the extra entry, by the same formulas
            dd = {n2: float(np.sqrt((((S.f[src][self_f] - q[n2]) / S.hand[n2][1]) ** 2).mean())) for n2, src in (("lab", "stats"), ("mid", "mid"))}
            for n2 in ENCODERS:
                dd[n2] = float(np.sqrt((((S.f["emb"][n2]["fold"][c["id"]][fold]["self"]["e"] - q[n2]) / S.hand[n2][1]) ** 2).mean()))
            base_d = {n2: S.dist(n2, q[n2]) for n2 in dd}
            tau = {n2: base_d[n2][allowed].std() + 1e-6 for n2 in dd}
            import common
            fi = common.FILMS.index(c["recipe"]["film"])
            selfscore = {"lab": -dd["lab"] / tau["lab"], "dino-mid": -dd["mid"] / tau["mid"], "lab+dino (a)": -(dd["lab"] / tau["lab"] + dd["mid"] / tau["mid"]) / 2}
            for n2, short in zip(ENCODERS, ("wide0", "mid0")):
                selfscore[f"{short} emb"] = -dd[n2] / tau[n2]
                selfscore[f"{short} emb+film"] = -dd[n2] / tau[n2] + float(np.log(q["film:" + n2][fi] + 1e-6))
            b = (dd[ENCODERS[0]] / tau[ENCODERS[0]] + dd[ENCODERS[1]] / tau[ENCODERS[1]]) / 2
            selfscore["both emb"] = -b
            selfscore["both emb+film (b)"] = -b + float(np.log((q["film:" + ENCODERS[0]][fi] + q["film:" + ENCODERS[1]][fi]) / 2 + 1e-6))
            for name, ss in selfscore.items():
                score = scores[name]
                rank = sorted(allowed, key=lambda i: -score[i])
                pos = sum(score[i] > ss for i in allowed)     # 0 = the recipe itself comes first
                vals = [E(c, i) for i in rank[:3]]
                t1 = 0.0 if pos == 0 else vals[0]
                b3 = 0.0 if pos < 3 else min(vals)
                h = hits.setdefault(name, {"r1": [], "r3": [], "t1": {}, "b3": {}})
                h["r1"].append(pos == 0); h["r3"].append(pos < 3)
                h["t1"].setdefault(c["id"], []).append(t1); h["b3"].setdefault(c["id"], []).append(b3)
    print(f"{'arm':22s} R@1   R@3   top1  best3  (chance R@1 about {1 / (len(col) - 2):.3f})")
    for name, h in hits.items():
        print(f"{name:22s} {np.mean(h['r1']):.2f}  {np.mean(h['r3']):.2f}  {np.mean([np.mean(v) for v in h['t1'].values()]):.2f}  {np.mean([np.mean(v) for v in h['b3'].values()]):.2f}")
    json.dump(results, open(f"{OUT}/results.json", "w"), default=float)


def nulls(cs, lib, M, D, col, trios=True):
    """Per case, no look at the examples: the library's medoid and three medoids, the oracle."""
    out = {}
    for c in cs:
        allowed = [i for i in col if R.distance(canon(c["recipe"]), lib[i]["settings"]) > NEAR]
        E = lambda i: float(np.mean([M[f"{c['id']}|{lib[i]['id']}|{r}"] for r in c["evals"]]))
        medoid = allowed[int(np.argmin(D[np.ix_(allowed, allowed)].mean(1)))]
        trio = fixed_triple(allowed, D) if trios else [medoid]
        out[c["id"]] = {"medoid": medoid, "fixed3": min(trio, key=E), "trio": trio, "oracle": min(allowed, key=E)}
    return out


def cmd_extra():
    """Does retrieval know anything a fixed list doesn't? Paired, plus the medoids chosen on scenes other than the case's."""
    cs, lib = cases(), library()
    M, D, col = matrices()
    res = json.load(open(f"{OUT}/results.json"))["excl"]["arms"]
    sc = json.load(open(f"{DATA}/scenes.json"))
    day = {os.path.basename(s["raf"]): s["time"][:10] for s in sc}
    base = baselines(cs)
    N = nulls(cs, lib, M, D, col)
    per = lambda c, i: {os.path.basename(r): M[f"{c['id']}|{lib[i]['id']}|{r}"] for r in c["evals"]}
    P = {k: {c["id"]: per(c, N[c["id"]][k]) for c in cs} for k in ("medoid", "fixed3", "oracle")}
    mean = lambda d: float(np.mean([np.mean(list(v.values())) for v in d.values()]))
    print({k: round(mean(v), 2) for k, v in P.items()})
    import collections
    print("medoids", collections.Counter(lib[N[c["id"]]["medoid"]]["id"] for c in cs).most_common(4))
    print("trios", collections.Counter(tuple(sorted(lib[i]["id"] for i in N[c["id"]]["trio"])) for c in cs).most_common(3))
    print("medoid recipe", json.dumps(lib[N[cs[0]["id"]]["medoid"]]["settings"]))
    for b in base:
        print(f"-- against {b} ({mean(base[b]):.2f})")
        for k in P: print("  ", boot_line(k, base[b], P[k], day))
        print("  ", boot_line("wide0 emb top1 (post hoc)", base[b], res["wide0 emb"]["top1"], day))
    print("-- against the medoid")
    for arm in ("lab+dino (a)", "both emb+film (b)", "wide0 emb"):
        print("  ", boot_line(arm + " top1", P["medoid"], res[arm]["top1"], day))
    print("-- against the best of the three fixed medoids (both assume a perfect pick)")
    for arm in ("lab+dino (a)", "both emb+film (b)", "wide0 emb"):
        print("  ", boot_line(arm + " best3", P["fixed3"], res[arm]["best3"], day))
        print("  ", boot_line(arm + " spread3", P["fixed3"], res[arm]["spread3"], day))
    # the same medoids measured on scenes that aren't the case's, so the choice can't lean on them
    done = done_map(); scenes = scene_order(cs)
    p = f"{OUT}/recipe-delta-scenes.npy"
    if os.path.exists(p): Ds = np.load(p)
    else:
        labs = {key(r, lib[i]["settings"]): lab_of(done[key(r, lib[i]["settings"])]).astype(np.float64) for r in scenes for i in col}
        Ds = np.zeros((len(scenes), len(lib), len(lib)))
        for si, r in enumerate(scenes):
            for a, b in itertools.combinations(col, 2):
                Ds[si, a, b] = Ds[si, b, a] = lit_delta(labs[key(r, lib[a]["settings"])], labs[key(r, lib[b]["settings"])])
        np.save(p, Ds)
    m1, m3 = {}, {}
    for c in cs:
        keep = [si for si, r in enumerate(scenes) if r not in c["evals"]]
        d = Ds[keep].mean(0)
        allowed = [i for i in col if R.distance(canon(c["recipe"]), lib[i]["settings"]) > NEAR]
        E = lambda i: float(np.mean([M[f"{c['id']}|{lib[i]['id']}|{r}"] for r in c["evals"]]))
        m1[c["id"]] = per(c, allowed[int(np.argmin(d[np.ix_(allowed, allowed)].mean(1)))])
        m3[c["id"]] = per(c, min(fixed_triple(allowed, d), key=E))
    print(f"medoid on other scenes {mean(m1):.2f}, three medoids on other scenes {mean(m3):.2f}")
    for b in base:
        print("  ", boot_line(f"other-scene medoid vs {b}", base[b], m1, day))
    json.dump({"oracle": P["oracle"], "medoid": P["medoid"], "fixed3": P["fixed3"], "medoid-other": m1, "fixed3-other": m3}, open(f"{OUT}/nulls.json", "w"))


def cmd_exact():
    """score2's own protocol for the oracle, the primary arms' top-1 and the medoid: the truth with its texture, the answer with the truth's texture."""
    cs, lib = cases(), library()
    res = json.load(open(f"{OUT}/results.json"))["excl"]
    byid = {e["id"]: e for e in lib}
    M, D, col = matrices()
    N = nulls(cs, lib, M, D, col, trios=False)
    groups = {"oracle": {c["id"]: lib[N[c["id"]]["oracle"]]["id"] for c in cs}, "medoid": {c["id"]: lib[N[c["id"]]["medoid"]]["id"] for c in cs},
              "a top1": {c["id"]: res["arms"]["lab+dino (a)"]["picks"][c["id"]]["top3"][0] for c in cs},
              "b top1": {c["id"]: res["arms"]["both emb+film (b)"]["picks"][c["id"]]["top3"][0] for c in cs}}
    jobs, seen = [], set()
    done = done_map()
    for c in cs:
        for pid in {g[c["id"]] for g in groups.values()}:
            for raf in c["evals"]:
                for s in (c["recipe"], canon(byid[pid]["settings"], c["recipe"])):
                    k = key(raf, s)
                    if k not in seen and k not in done: seen.add(k); jobs.append((raf, s))
    jobs.sort(key=lambda j: j[0])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    if jobs:
        render(jobs[:n]); print("left", max(0, len(jobs) - n)); return
    day = {os.path.basename(s["raf"]): s["time"][:10] for s in json.load(open(f"{DATA}/scenes.json"))}
    base = baselines(cs); diffs = []; ex = {}
    for name, g in groups.items():
        ex[name] = {}
        for c in cs:
            ex[name][c["id"]] = {}
            for raf in c["evals"]:
                v = lit_delta(lab_of(done[key(raf, c["recipe"])]), lab_of(done[key(raf, canon(byid[g[c["id"]]]["settings"], c["recipe"]))]))
                ex[name][c["id"]][os.path.basename(raf)] = v
                diffs.append(v - M[f"{c['id']}|{g[c['id']]}|{raf}"])
    print(f"exact minus canonical: mean {np.mean(diffs):+.3f} sd {np.std(diffs):.3f} over {len(diffs)} scene results")
    mean = lambda d: float(np.mean([np.mean(list(v.values())) for v in d.values()]))
    for name in ex:
        print(f"{name}: exact {mean(ex[name]):.2f}")
        for b in base: print("  ", boot_line(f"vs {b}", base[b], ex[name], day))
    json.dump(ex, open(f"{OUT}/exact.json", "w"))
    print("left 0")


if __name__ == "__main__":
    {"library": cmd_library, "jobs": cmd_jobs, "render": cmd_render, "features": cmd_features, "eval": cmd_eval, "extra": cmd_extra, "exact": cmd_exact}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
