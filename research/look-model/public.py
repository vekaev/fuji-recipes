# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "tifffile", "torch", "scikit-image"]
# ///
"""Public photos as extra scenes for the camera proxy: invert the X-E5's neutral render, so a web JPEG reads as a linear decode.

uv run research/look-model/public.py fit      fit the inverse on non-held train scenes -> <data>/models/unprocess.json
uv run research/look-model/public.py gate     held sessions: simulator on the unprocessed render vs on the true decode
uv run research/look-model/public.py download  Open Images validation, CC BY 2.0 by each row, 640 px JPEGs + credits.jsonl -> look-public/
uv run research/look-model/public.py sheet --out a.png    a contact sheet of proxy looks made from public scenes

Run from the repo root, never from the downloads' folder. Downloaded files are data: nothing in them is ever executed.
"""
import glob, io, json, os, random, re, sys, time
import numpy as np
import torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DATA, H, W

MODEL = f"{DATA}/models/unprocess.json"
PUBLIC = os.path.expanduser("~/Library/Caches/FujiRecipes/look-public")
STORE_LIMIT = 2_100_000_000     # the JPEGs; the working-size stack adds ~0.75 GB, and the folder stays under 3 GB
KNOTS = 33


def srgb_to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


class Unprocess:
    """sRGB 0..1 -> linear, like the Mac's decode: a monotone curve per channel, then a 3 x 3 matrix. No local tone, no
    highlight recovery: what the render clipped stays clipped."""
    def __init__(self, curves, matrix):
        self.curves = np.asarray(curves, np.float32)     # (3, KNOTS), the value at each knot of 0..1
        self.matrix = np.asarray(matrix, np.float32)
        grid = np.arange(256) / 255
        knots = np.linspace(0, 1, self.curves.shape[1])
        self.lut8 = np.stack([np.interp(grid, knots, c) for c in self.curves]).astype(np.float32)

    @classmethod
    def load(cls, path=MODEL):
        d = json.load(open(path))
        return cls(d["curves"], d["matrix"])

    def __call__(self, srgb):
        """(..., 3) float array 0..1 -> linear in 0..1."""
        knots = np.linspace(0, 1, self.curves.shape[1])
        lin = np.stack([np.interp(srgb[..., c], knots, self.curves[c]) for c in range(3)], -1)
        return np.clip(lin @ self.matrix.T, 0, 1).astype(np.float32)

    def tensors(self, dev):
        """The same mapping for uint8 pictures on the GPU (see apply_u8)."""
        return torch.tensor(self.lut8, device=dev), torch.tensor(self.matrix, device=dev)


def apply_u8(u8, lut, matrix):
    """(B, H, W, 3) uint8 sRGB -> linear (B, H, W, 3), through tensors()."""
    i = u8.long()
    lin = torch.stack([lut[c][i[..., c]] for c in range(3)], -1)
    return (lin @ matrix.T).clamp(0, 1)


# Near-neutral renders: no scene but three (DR400 shots, the sweep) has the true neutral recipe on camera, so the proxy
# says how far each render's recipe sits from neutral, on that scene.

def neutral_recipe():
    s = common.finish(common.neutral())
    s["dynamic_range"] = "DR100"
    return s


def lit_delta(a, b):
    """Mean ΔE00 on lit pixels (L >= 10 in either), as score2 counts it. a, b: (H, W, 3) sRGB."""
    from skimage.color import rgb2lab, deltaE_ciede2000
    A, B = rgb2lab(a), rgb2lab(b)
    d = deltaE_ciede2000(A, B)
    m = np.maximum(A[..., 0], B[..., 0]) >= 10
    return float(d[m].mean()) if m.any() else float(d.mean())


def train_scenes():
    return {s["raf"]: s for s in json.load(open(f"{DATA}/scenes.json")) if s["role"] == "train" and not common.bad_scene(s["raf"])}


def camera_renders():
    """[(raf, settings, jpeg)] on train scenes shot at DR100: the sweep and the train chunks, nothing else. A manifest may be
    half written by a render going on right now: its last line is skipped."""
    import proxy as proxy_mod
    scenes, banned = train_scenes(), common.banned_ids()
    out = []
    for mf, jf in zip(*proxy_mod.train_files()):
        if not os.path.exists(mf): continue
        jobs = [json.loads(l) for l in open(jf)]
        for l in open(mf):
            try: m = json.loads(l)
            except json.JSONDecodeError: continue
            if not m.get("jpeg"): continue
            j = jobs[m["line"]]
            s = scenes.get(j["raf"])
            if s is None or s["dr"] >= 400 or j.get("recipe_id") in banned: continue
            if not os.path.exists(f"{DATA}/raw/{os.path.splitext(os.path.basename(j['raf']))[0]}.tiff"): continue
            out.append((j["raf"], j["settings"], m["jpeg"]))
    return out


def load_proxy(dev, name="p5-lab.pt"):
    import proxy as proxy_mod
    m = proxy_mod.Proxy().to(dev)
    m.load_state_dict(torch.load(f"{DATA}/models/{name}", map_location=dev)); m.eval()
    return m


@torch.no_grad()
def proxy_run(model, dev, raw, sc, recs, size=48):
    """raw (N, H, W, 3), sc (N, 12), recs (N, R): numpy in, numpy (N, H, W, 3) sRGB out."""
    out = []
    for k in range(0, len(raw), size):
        out.append(model(torch.tensor(raw[k:k + size], device=dev), torch.tensor(recs[k:k + size], device=dev),
                         torch.tensor(sc[k:k + size], device=dev)).cpu().numpy())
    return np.concatenate(out)


def near_neutral(dev, model, renders):
    """{raf: [(ΔE from neutral says the proxy, jpeg, settings)]} closest first."""
    n = common.recipe_vec(neutral_recipe())
    by = {}
    for raf, s, jpg in renders: by.setdefault(raf, []).append((s, jpg))
    out = {}
    for raf, items in by.items():
        raw = common.load_raw(raf)
        sc = common.scene_vec(raw, common.raf_meta(raf))
        recs = np.stack([n] + [common.recipe_vec(s) for s, _ in items])
        p = proxy_run(model, dev, np.repeat(raw[None], len(recs), 0), np.repeat(sc[None], len(recs), 0), recs)
        out[raf] = sorted(((lit_delta(p[0], p[i + 1]), jpg, s) for i, (s, jpg) in enumerate(items)), key=lambda t: t[0])
    return out


def pseudo_neutral(dev, model, raf, jpg, s):
    """The camera's render with the recipe's own difference from neutral taken off, by the proxy."""
    raw = common.load_raw(raf)
    sc = common.scene_vec(raw, common.raf_meta(raf))
    recs = np.stack([common.recipe_vec(neutral_recipe()), common.recipe_vec(s)])
    p = proxy_run(model, dev, np.repeat(raw[None], 2, 0), np.repeat(sc[None], 2, 0), recs)
    return np.clip(common.load_render(jpg) + p[0] - p[1], 0, 1)


def fit_curves(pairs, steps=4000, seed=0):
    """pairs: [(render (H,W,3), decode (H,W,3))], scene by scene. Fit in display-like space (gamma 2.2), where the simulator
    and the score both look; clipped render pixels say nothing about the decode, so they're left out."""
    torch.manual_seed(seed)
    C = torch.tensor(np.stack([p[0] for p in pairs]).reshape(-1, 3))
    L = torch.tensor(np.stack([p[1] for p in pairs]).reshape(-1, 3))
    keep = C.max(1).values < 0.98
    C, L = C[keep], L[keep]
    init = torch.tensor(srgb_to_linear(np.linspace(0, 1, KNOTS)), dtype=torch.float32)
    inc = torch.log(torch.expm1(init.diff().clamp_min(1e-4))).repeat(3, 1).requires_grad_()
    start = init[0].repeat(3).requires_grad_()
    M = torch.eye(3).requires_grad_()
    opt = torch.optim.Adam([inc, start, M], 3e-3)
    def curves():
        return torch.cat([start[:, None], start[:, None] + torch.cumsum(torch.nn.functional.softplus(inc), 1)], 1)
    x = C * (KNOTS - 1)
    lo = x.floor().long().clamp(0, KNOTS - 2); w = x - lo
    def forward(idx):
        c = curves()
        lin = torch.stack([c[i][lo[idx, i]] * (1 - w[idx, i]) + c[i][lo[idx, i] + 1] * w[idx, i] for i in range(3)], 1)
        return lin @ M.T
    for step in range(steps):
        idx = torch.randint(0, len(C), (200000,))
        p = forward(idx).clamp(1e-4, 1) ** (1 / 2.2)
        t = L[idx].clamp(1e-4, 1) ** (1 / 2.2)
        rough = (curves().diff(dim=1).diff(dim=1) ** 2).sum()
        loss = (p - t).abs().mean() + 0.1 * rough
        for g in opt.param_groups: g["lr"] = 3e-3 * 0.5 * (1 + np.cos(np.pi * step / steps))
        opt.zero_grad(); loss.backward(); opt.step()
    return curves().detach().numpy(), M.detach().numpy(), float(loss)


def fit():
    import proxy as proxy_mod
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = load_proxy(dev)
    scenes = train_scenes()
    renders = [r for r in camera_renders() if scenes[r[0]]["session"] not in proxy_mod.HELD_SESSIONS]
    t0 = time.time()
    near = near_neutral(dev, model, renders)
    print(f"{len(renders)} renders of {len(near)} non-held DR100 scenes ({time.time() - t0:.0f} s)", flush=True)
    closest = sorted(v[0][0] for v in near.values())
    print("closest render to neutral on each scene, proxy ΔE: median %.2f, p90 %.2f" % (np.median(closest), np.percentile(closest, 90)), flush=True)
    tau = float(common_arg("--tau", 3.0))
    per = int(common_arg("--per", 3))
    pairs, plain = [], []
    for raf, v in near.items():
        for d, jpg, s in [t for t in v if t[0] <= tau][:per]:
            plain.append((common.load_render(jpg), common.load_raw(raf)))
            pairs.append((pseudo_neutral(dev, model, raf, jpg, s), common.load_raw(raf)))
    print(f"fit on {len(pairs)} renders of {len({id(p[1]) for p in pairs})} scenes within {tau} of neutral", flush=True)
    curves, M, loss = fit_curves(pairs)
    print(f"final loss {loss:.4f}\nmatrix\n{np.round(M, 3)}\ncurves at sRGB 0, .25, .5, .75, 1:\n{np.round(curves[:, [0, 8, 16, 24, 32]], 4)}"
          f"\nsRGB would be {np.round(srgb_to_linear(np.array([0, .25, .5, .75, 1])), 4)}", flush=True)
    json.dump({"curves": curves.tolist(), "matrix": M.tolist(), "tau": tau, "per": per, "renders": len(pairs), "proxy": "p5-lab.pt"}, open(MODEL + ".tmp", "w"))
    os.replace(MODEL + ".tmp", MODEL)
    print(f"saved {MODEL} ({time.time() - t0:.0f} s)")


def facts(raw, kind, meta=None):
    """A scene's 12 facts: the percentiles and the mean always from the picture; the rest as `kind` says."""
    if kind == "none": return common.scene_vec(raw, {"temperature": 5500, "tint": 0, "baseline_exposure": 0, "iso": 400, "dr": 100})
    return common.scene_vec(raw, meta)


def donors():
    """[(mean log2 luma of the decode, its meta)] of non-held train scenes shot at DR100."""
    import proxy as proxy_mod
    out = []
    for raf, s in train_scenes().items():
        if s["dr"] >= 400 or s["session"] in proxy_mod.HELD_SESSIONS: continue
        if not os.path.exists(f"{DATA}/raw/{os.path.splitext(os.path.basename(raf))[0]}.tiff"): continue
        out.append((float(common.scene_vec(common.load_raw(raf), None)[8]), common.raf_meta(raf)))
    return sorted(out, key=lambda t: t[0])


def similar_donor(ds, brightness, rng, near=20):
    """A real scene's facts, drawn at random among the `near` closest in brightness."""
    i = int(np.searchsorted([d[0] for d in ds], brightness))
    lo = max(0, min(i - near // 2, len(ds) - near))
    return rng.choice(ds[lo:lo + near])[1]


def _delta_pair(pair):
    return lit_delta(*pair)


def gate():
    import proxy as proxy_mod
    from concurrent.futures import ProcessPoolExecutor
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = load_proxy(dev)
    unp = Unprocess.load(f"{DATA}/models/{common_arg('--model', 'unprocess.json')}")
    scenes = train_scenes()
    renders = [r for r in camera_renders() if scenes[r[0]]["session"] in proxy_mod.HELD_SESSIONS]
    near = near_neutral(dev, model, renders)
    src = sorted(v[0][0] for v in near.values())
    print(f"held: {len(renders)} renders of {len(near)} scenes (all DR100 shots). Closest render to neutral, proxy ΔE: "
          f"min {src[0]:.2f} median {np.median(src):.2f} max {src[-1]:.2f}", flush=True)
    rng = random.Random(7)
    pool = [r for r in json.load(open(f"{DATA}/synth-recipes.json")) if r["dynamic_range"] == "DR100"]
    n_recipes = int(common_arg("--recipes", 100))
    recipes = rng.sample(pool, n_recipes)
    rv = np.stack([common.recipe_vec(r) for r in recipes])
    auto = np.array([r["wb"] in ("Auto", "Auto White Priority", "Auto Ambience Priority") for r in recipes])
    mono = np.array([r["film"] in common.MONO for r in recipes])
    ds = donors()
    print(f"{n_recipes} DR100 recipes ({auto.sum()} Auto WB, {mono.sum()} B&W), {len(ds)} donor scenes", flush=True)
    names = ["fit pseudo-neutral, true facts", "fit pseudo-neutral, donor facts", "fit pseudo-neutral, no facts",
             "fit plain near-neutral, true facts", "fit plain near-neutral, donor facts",
             "sRGB curve pseudo-neutral, true facts", "sRGB curve pseudo-neutral, donor facts",
             "fit on the proxy's neutral, donor facts", "true decode, donor facts"]
    gaps = {k: [] for k in names}
    t0 = time.time()
    per_scene = []
    with ProcessPoolExecutor(8) as ex:
        for count, (raf, v) in enumerate(sorted(near.items())):
            L = common.load_raw(raf); meta = common.raf_meta(raf); S = common.scene_vec(L, meta)
            d0, jpg, s = v[0]
            plain = common.load_render(jpg); pseudo = pseudo_neutral(dev, model, raf, jpg, s)
            pn = proxy_run(model, dev, L[None], S[None], common.recipe_vec(neutral_recipe())[None])[0]
            ref = proxy_run(model, dev, np.repeat(L[None], n_recipes, 0), np.repeat(S[None], n_recipes, 0), rv)
            inputs = {
                names[0]: (unp(pseudo), "true"), names[1]: (unp(pseudo), "donor"), names[2]: (unp(pseudo), "none"),
                names[3]: (unp(plain), "true"), names[4]: (unp(plain), "donor"),
                names[5]: (srgb_to_linear(pseudo).astype(np.float32), "true"), names[6]: (srgb_to_linear(pseudo).astype(np.float32), "donor"),
                names[7]: (unp(pn), "donor"), names[8]: (L, "donor"),
            }
            row = {"raf": os.path.basename(raf), "session": scenes[raf]["session"], "source": d0}
            for k, (x, kind) in inputs.items():
                if kind == "donor":
                    b = float(common.scene_vec(x, None)[8])
                    sc = np.stack([common.scene_vec(x, similar_donor(ds, b, rng)) for _ in range(n_recipes)])
                else:
                    sc = np.repeat(facts(x, kind, meta)[None], n_recipes, 0)
                out = proxy_run(model, dev, np.repeat(x[None], n_recipes, 0), sc, rv)
                d = np.array(list(ex.map(_delta_pair, zip(out, ref), chunksize=8)))
                gaps[k].append(d); row[k] = float(d.mean())
            # against the camera itself: the simulator on the decode vs on the unprocessed render, recipes the camera rendered
            others = [t for t in v[1:]]
            rng.shuffle(others); others = others[:12]
            if others:
                rr = np.stack([common.recipe_vec(t[2]) for t in others])
                cam = [common.load_render(t[1]) for t in others]
                x = unp(pseudo)
                a = proxy_run(model, dev, np.repeat(L[None], len(rr), 0), np.repeat(S[None], len(rr), 0), rr)
                b = proxy_run(model, dev, np.repeat(x[None], len(rr), 0), np.stack([common.scene_vec(x, meta)] * len(rr)), rr)
                c = proxy_run(model, dev, np.repeat(x[None], len(rr), 0), np.stack([common.scene_vec(x, similar_donor(ds, float(common.scene_vec(x, None)[8]), rng)) for _ in rr]), rr)
                row["camera: decode"] = float(np.mean(list(ex.map(_delta_pair, zip(a, cam)))))
                row["camera: unprocessed, true facts"] = float(np.mean(list(ex.map(_delta_pair, zip(b, cam)))))
                row["camera: unprocessed, donor facts"] = float(np.mean(list(ex.map(_delta_pair, zip(c, cam)))))
            per_scene.append(row)
            if count % 10 == 0: print(f"{count} scenes, {(time.time() - t0) / 60:.1f} min", flush=True)
    print("\nlit ΔE00 between the simulator on the decode and on the input below (scene means; se over scenes)")
    print(f"{'input':42s} {'all':>12s} {'Auto WB':>8s} {'fixed WB':>8s} {'colour':>8s} {'B&W':>8s} {'p90 scene':>9s}")
    for k in names:
        g = np.stack(gaps[k]); m = g.mean(1)
        print(f"{k:42s} {m.mean():5.2f} ±{m.std() / np.sqrt(len(m)):.2f}  {g[:, auto].mean():8.2f} {g[:, ~auto].mean():8.2f} {g[:, ~mono].mean():8.2f} {g[:, mono].mean():8.2f} {np.percentile(m, 90):9.2f}")
    for sess in sorted(proxy_mod.HELD_SESSIONS):
        print(f"session {sess}: " + "  ".join(f"{k.split(',')[0][:18]}/{k.split(',')[-1].strip()[:5]} {np.mean([r[k] for r in per_scene if r['session'] == sess]):.2f}" for k in names[:2]))
    close = [r for r in per_scene if r["source"] <= 4]
    far = [r for r in per_scene if r["source"] > 4]
    for lab, rows in (("source within 4 of neutral", close), ("source further", far)):
        if rows: print(f"{lab}: {len(rows)} scenes: " + "  ".join(f"{k} {np.mean([r[k] for r in rows]):.2f}" for k in (names[1], names[4])))
    print("against the camera itself (lit ΔE00):")
    for k in ("camera: decode", "camera: unprocessed, true facts", "camera: unprocessed, donor facts"):
        print(f"  {k}: {np.mean([r[k] for r in per_scene if k in r]):.2f}")
    json.dump(per_scene, open(f"{DATA}/models/{common_arg('--model', 'unprocess.json')}.gate", "w"))
    print(f"done in {(time.time() - t0) / 60:.1f} min")


def diagnose():
    """Where a failing gate's gap comes from: the source render, the facts, or each scene's exposure and colour cast."""
    import proxy as proxy_mod
    from concurrent.futures import ProcessPoolExecutor
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = load_proxy(dev); unp = Unprocess.load(); scenes = train_scenes()
    renders = [r for r in camera_renders() if scenes[r[0]]["session"] in proxy_mod.HELD_SESSIONS]
    near = near_neutral(dev, model, renders)
    rng = random.Random(7)
    pool = [r for r in json.load(open(f"{DATA}/synth-recipes.json")) if r["dynamic_range"] == "DR100"]
    n = int(common_arg("--recipes", 40)); recipes = rng.sample(pool, n)
    rv = np.stack([common.recipe_vec(r) for r in recipes])
    auto = np.array([r["wb"] in ("Auto", "Auto White Priority", "Auto Ambience Priority") for r in recipes])
    luma = lambda a: 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    def gains(x, L):
        m = (L > 0.003) & (L < 0.9) & (x > 0.003) & (x < 0.9)
        return np.array([np.median(np.log2(L[..., c][m[..., c]] / x[..., c][m[..., c]])) for c in range(3)])
    rows = {}; exposure, casts, resid = [], [], []
    with ProcessPoolExecutor(8) as ex:
        for raf, v in sorted(near.items()):
            L = common.load_raw(raf); meta = common.raf_meta(raf); S = common.scene_vec(L, meta)
            d0, jpg, s = v[0]
            x = unp(pseudo_neutral(dev, model, raf, jpg, s))
            pn = unp(proxy_run(model, dev, L[None], S[None], common.recipe_vec(neutral_recipe())[None])[0])
            g = gains(x, L); gm = np.mean(g); exposure.append(gm); casts.append(g - gm)
            ge = np.clip(x * 2 ** gm, 0, 1).astype(np.float32); gc = np.clip(x * 2 ** g, 0, 1).astype(np.float32)
            g2 = gains(pn, L); pc = np.clip(pn * 2 ** g2, 0, 1).astype(np.float32)
            resid.append(float(np.median(np.abs(gc ** (1 / 2.2) - L ** (1 / 2.2)))))
            fixed = np.array([*S[:6], 0, 0, S[8], 0, 0, 0], np.float32)
            cases = {"camera source, all facts true (percentiles too)": (x, S),
                     "camera source, true meta": (x, common.scene_vec(x, meta)),
                     "camera source, exposure oracle, true meta": (ge, common.scene_vec(ge, meta)),
                     "camera source, exposure + cast oracle, true meta": (gc, common.scene_vec(gc, meta)),
                     "proxy source, true meta": (pn, common.scene_vec(pn, meta)),
                     "proxy source, exposure + cast oracle, true meta": (pc, common.scene_vec(pc, meta))}
            ref = proxy_run(model, dev, np.repeat(L[None], n, 0), np.repeat(S[None], n, 0), rv)
            for k, (inp, sc) in cases.items():
                out = proxy_run(model, dev, np.repeat(inp[None], n, 0), np.repeat(sc[None], n, 0), rv)
                rows.setdefault(k, []).append(np.array(list(ex.map(_delta_pair, zip(out, ref), chunksize=8))))
    print(f"{'input':52s} {'all':>6s} {'Auto':>6s} {'fixed':>6s}")
    for k, g in rows.items():
        g = np.stack(g); print(f"{k:52s} {g.mean():6.2f} {g[:, auto].mean():6.2f} {g[:, ~auto].mean():6.2f}")
    casts = np.array(casts); exposure = np.array(exposure)
    print(f"per-scene exposure error, log2: mean {exposure.mean():+.2f} sd {exposure.std():.2f}; cast (R, G, B relative) sd {np.round(casts.std(0), 2)}; "
          f"median |gamma error| after both oracles {np.median(resid):.3f}")


def fit_through_proxy():
    """Same curves and matrix, tuned so the simulator's picture on the unprocessed render matches its picture on the decode:
    non-held scenes, random DR100 recipes, Lab L1 on lit pixels (what the gate counts). Starts from unprocess.json."""
    import proxy as proxy_mod
    from encoder import rgb_to_lab
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = load_proxy(dev)
    for q in model.parameters(): q.requires_grad_(False)
    scenes = train_scenes()
    renders = [r for r in camera_renders() if scenes[r[0]]["session"] not in proxy_mod.HELD_SESSIONS]
    near = near_neutral(dev, model, renders)
    C, L, M0 = [], [], []
    for raf, v in near.items():
        for d, jpg, st in [t for t in v if t[0] <= 4.0][:2]:
            C.append(pseudo_neutral(dev, model, raf, jpg, st)); L.append(common.load_raw(raf)); M0.append(common.raf_meta(raf))
    print(f"{len(C)} renders of {len({m['raf'] for m in M0})} scenes", flush=True)
    C, L = torch.tensor(np.stack(C), device=dev), torch.tensor(np.stack(L), device=dev)
    d = json.load(open(MODEL))
    curves0 = torch.tensor(d["curves"], dtype=torch.float32, device=dev)
    inc = torch.log(torch.expm1(curves0.diff(dim=1).clamp_min(1e-4))).requires_grad_()
    start = curves0[:, 0].clone().requires_grad_()
    mat = torch.tensor(d["matrix"], dtype=torch.float32, device=dev).requires_grad_()
    opt = torch.optim.Adam([inc, start, mat], 1e-3)
    pool = [r for r in json.load(open(f"{DATA}/synth-recipes.json")) if r["dynamic_range"] == "DR100"]
    rng = random.Random(3)
    steps = int(common_arg("--steps", 1200)); t0 = time.time(); avg = None
    for step in range(steps):
        idx = torch.randint(0, len(C), (16,), device=dev)
        rv = torch.tensor(np.stack([common.recipe_vec(rng.choice(pool)) for _ in idx]), device=dev)
        cv = torch.cat([start[:, None], start[:, None] + torch.cumsum(torch.nn.functional.softplus(inc), 1)], 1)
        x = C[idx] * (KNOTS - 1); lo = x.floor().long().clamp(0, KNOTS - 2); w = x - lo
        lin = torch.stack([cv[c][lo[..., c]] * (1 - w[..., c]) + cv[c][lo[..., c] + 1] * w[..., c] for c in range(3)], -1)
        hat = (lin @ mat.T).clamp(0, 1)
        hn, ln = hat.detach().cpu().numpy(), L[idx].cpu().numpy()
        sh = torch.tensor(np.stack([common.scene_vec(hn[i], M0[j]) for i, j in enumerate(idx.tolist())]), device=dev)
        st = torch.tensor(np.stack([common.scene_vec(ln[i], M0[j]) for i, j in enumerate(idx.tolist())]), device=dev)
        with torch.no_grad(): ref = rgb_to_lab(model(L[idx], rv, st).permute(0, 3, 1, 2))
        out = rgb_to_lab(model(hat, rv, sh).permute(0, 3, 1, 2))
        lit = (torch.maximum(out[:, 0], ref[:, 0]) >= 10).float()
        loss = ((out - ref).abs().sum(1) * (0.1 + 0.9 * lit)).mean()
        for g in opt.param_groups: g["lr"] = 1e-3 * 0.5 * (1 + np.cos(np.pi * step / steps))
        opt.zero_grad(); loss.backward(); opt.step()
        avg = loss.item() if avg is None else 0.98 * avg + 0.02 * loss.item()
        if step % 200 == 0: print(f"step {step} loss {avg:.3f} ({(time.time() - t0) / 60:.1f} min)", flush=True)
    path = f"{DATA}/models/unprocess-proxy.json"
    json.dump({"curves": cv.detach().cpu().tolist(), "matrix": mat.detach().cpu().tolist(), "from": "fit_through_proxy", "steps": steps}, open(path + ".tmp", "w"))
    os.replace(path + ".tmp", path)
    print(f"matrix\n{np.round(mat.detach().cpu().numpy(), 3)}\nsaved {path}")


# Open Images V7's validation split: Google's metadata, the images from the CVDF's public bucket, plain HTTPS. Downloads are
# data: only ever opened by Pillow, in this process, and written back out as our own JPEGs.

OI_META = ["https://storage.googleapis.com/openimages/2018_04/validation/validation-images-with-rotation.csv",
           "https://storage.googleapis.com/openimages/v7/oidv7-val-annotations-human-imagelabels.csv",
           "https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv"]
OI_IMAGE = "https://open-images-dataset.s3.amazonaws.com/validation/{}.jpg"
OI_SPLITS = {"validation": (OI_META, OI_IMAGE),
             "test": (["https://storage.googleapis.com/openimages/2018_04/test/test-images-with-rotation.csv",
                       "https://storage.googleapis.com/openimages/v7/oidv7-test-annotations-human-imagelabels.csv", OI_META[2]],
                      "https://open-images-dataset.s3.amazonaws.com/test/{}.jpg")}
CC_BY_2 = "https://creativecommons.org/licenses/by/2.0/"
LONG_SIDE = 640
NOT_A_PHOTO = {"Illustration", "Cartoon", "Drawing", "Sketch", "Clip art", "Screenshot", "Poster", "Logo", "Font", "Diagram", "Painting",
               "Art", "Artwork", "Modern art", "Visual arts", "Comics", "Map", "Document", "Graphic design", "Graphics", "Line art",
               "Book cover", "Handwriting", "Calligraphy", "Fictional character", "Anime", "3d modeling", "Flyer", "Website", "Web page",
               "Computer program", "Multimedia", "Advertising", "Black-and-white", "Monochrome", "Monochrome photography"}
# Cars alone are a sixth of the split. The first group a photo's labels hit is its subject; subjects are taken in turn.
SUBJECTS = {"people": {"Person", "Man", "Woman", "Girl", "Boy", "People", "Human face", "Human body", "Clothing"},
            "food": {"Food", "Dish", "Cuisine", "Meal", "Snack", "Produce", "Drink", "Fruit", "Vegetable", "Baked goods", "Dessert"},
            "animals": {"Animal", "Mammal", "Fauna", "Wildlife", "Bird", "Dog", "Cat", "Pet", "Horse", "Fish", "Insect", "Marine biology"},
            "vehicles": {"Vehicle", "Land vehicle", "Motor vehicle", "Car", "Wheel", "Aviation", "Boat", "Train", "Bicycle", "Motorcycle", "Transport"},
            "places": {"Building", "House", "Room", "Interior design", "Furniture", "Architecture", "City", "Street", "Road", "Property", "Window"},
            "nature": {"Tree", "Plant", "Flora", "Flower", "Leaf", "Sky", "Water", "Sea", "Nature", "Grass", "Cloud", "Rock", "Meadow",
                       "Landscape", "Mountain", "Forest", "Beach", "Lake", "River", "Sunset"}}


def oi_candidates(folder, limit, seed=0, split="validation"):
    """(rows in download order, counts): CC BY 2.0 by the row's own licence, no human-verified label saying it isn't a photo."""
    import csv, urllib.request
    OI_META = OI_SPLITS[split][0]
    os.makedirs(f"{folder}/.meta", exist_ok=True)
    for url in OI_META:
        path = f"{folder}/.meta/{os.path.basename(url)}"
        if not os.path.exists(path):
            urllib.request.urlretrieve(url, path + ".tmp"); os.replace(path + ".tmp", path)
    names = dict(tuple(r[:2]) for r in csv.reader(open(f"{folder}/.meta/{os.path.basename(OI_META[2])}", encoding="utf-8")))
    labels = {}
    for r in csv.DictReader(open(f"{folder}/.meta/{os.path.basename(OI_META[1])}", encoding="utf-8")):
        if float(r["Confidence"]) == 1: labels.setdefault(r["ImageID"], set()).add(names.get(r["LabelName"], ""))
    rows = list(csv.DictReader(open(f"{folder}/.meta/{os.path.basename(OI_META[0])}", encoding="utf-8")))
    counts = {"split": len(rows)}
    rows = [r for r in rows if r["License"].strip() == CC_BY_2]
    counts["cc-by-2.0"] = len(rows)
    rows = [r for r in rows if not labels.get(r["ImageID"], set()) & NOT_A_PHOTO]
    counts["after labels"] = len(rows)
    groups = {k: [] for k in [*SUBJECTS, "other"]}
    for r in sorted(rows, key=lambda r: r["ImageID"]):
        have = labels.get(r["ImageID"], set())
        r["subject"] = next((k for k, v in SUBJECTS.items() if have & v), "other")
        groups[r["subject"]].append(r)
    rng = random.Random(seed)
    for g in groups.values(): rng.shuffle(g)
    counts["available"] = {k: len(v) for k, v in groups.items()}
    order = []
    while len(order) < limit and any(groups.values()):
        for g in groups.values():
            if g and len(order) < limit: order.append(g.pop())
    return order, counts


def as_srgb(im):
    """A downloaded picture as sRGB RGB. Most are; a wide-gamut one would read as a strong look."""
    from PIL import ImageCms
    icc = im.info.get("icc_profile")
    if icc and im.mode == "RGB":
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            if "srgb" not in ImageCms.getProfileDescription(src).lower():
                return ImageCms.profileToProfile(im, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    return im.convert("RGB")


def why_not(im):
    """Why a picture (RGB, long side 640) isn't a useful scene, or None. Near-monochrome: colour hardly varies (B&W, sepia).
    Flat: many pixels of exactly one colour, or of a few, which JPEGs of real scenes don't have (graphics, screenshots, frames)."""
    a = np.asarray(im, dtype=np.int32)
    small = np.asarray(im.resize((128, 128)), dtype=np.float32)
    rg, by = small[..., 0] - small[..., 1], (small[..., 0] + small[..., 1]) / 2 - small[..., 2]
    if np.hypot(rg.std(), by.std()) < MONO_SPREAD: return "near-monochrome"
    _, n = np.unique(a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2], return_counts=True)
    n = np.sort(n)[::-1] / a[..., 0].size
    if n[0] > FLAT_ONE or n[:8].sum() > FLAT_EIGHT: return "flat colours"
    return None


MONO_SPREAD, FLAT_ONE, FLAT_EIGHT = 5.0, 0.15, 0.30


def oi_fetch(r, folder, save_dropped=None, image_url=OI_IMAGE):
    """One image: (id, 'kept' or why not, bytes stored)."""
    import urllib.error, urllib.request
    from PIL import Image, ImageOps
    id = r["ImageID"]
    if not re.fullmatch(r"[0-9a-f]{16}", id): return id, "bad id", 0
    data = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(image_url.format(id), timeout=60) as resp:
                data = resp.read(40_000_001)
            break
        except urllib.error.HTTPError as e:
            if e.code < 500: return id, f"http {e.code}", 0
        except OSError:
            pass
        time.sleep(2 ** attempt)
    if data is None: return id, "no answer", 0
    if len(data) > 40_000_000 or data[:3] != b"\xff\xd8\xff": return id, "not a JPEG", 0
    try:
        im = Image.open(io.BytesIO(data))
        if im.format != "JPEG": return id, "not a JPEG", 0
        if max(im.size) < 500 or min(im.size) < 300: return id, "too small", 0
        if im.mode == "L": return id, "near-monochrome", 0
        im = ImageOps.exif_transpose(as_srgb(im))
    except Exception:
        return id, "unreadable", 0
    rot = float(r.get("Rotation") or 0)
    if rot: im = im.rotate(-rot, expand=True)      # the metadata's rotation: clockwise degrees
    f = LONG_SIDE / max(im.size)
    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    reason = why_not(im)
    if reason:
        if save_dropped:
            os.makedirs(save_dropped, exist_ok=True); im.save(f"{save_dropped}/{reason.split()[0]}-{id}.jpg", quality=80)
        return id, reason, 0
    path = f"{folder}/{id}.jpg"
    im.save(path + ".tmp", "JPEG", quality=90)
    os.replace(path + ".tmp", path)
    return id, "kept", os.path.getsize(path)


def download():
    """public.py download [--limit 15000] [--folder <look-public>] [--split validation|test] [--store-gb 2.1]: at most `limit`
    images fetched; run again to resume. One split per folder."""
    import threading, collections
    from concurrent.futures import ThreadPoolExecutor
    folder = os.path.expanduser(common_arg("--folder", PUBLIC))
    limit = int(common_arg("--limit", 15000))
    os.makedirs(folder, exist_ok=True)
    split = common_arg("--split", "validation")
    store_limit = float(common_arg("--store-gb", STORE_LIMIT / 1e9)) * 1e9
    order, counts = oi_candidates(folder, limit, split=split)
    print(counts, flush=True)
    credits, dropped = f"{folder}/credits.jsonl", f"{folder}/.meta/dropped.jsonl"
    done = {json.loads(l)["id"] for p in (credits, dropped) if os.path.exists(p) for l in open(p)}
    todo = [r for r in order if r["ImageID"] not in done]
    print(f"{len(order)} chosen, {len(todo)} to fetch", flush=True)
    tally, stored, lock, t0 = collections.Counter(), [0], threading.Lock(), time.time()
    save = common_arg("--save-dropped")
    def one(r):
        if stored[0] > store_limit: return
        id, why, size = oi_fetch(r, folder, save, OI_SPLITS[split][1])
        with lock:
            tally[why] += 1; stored[0] += size
            if why == "kept":
                with open(credits, "a") as f:
                    f.write(json.dumps({"id": id, "author": r["Author"], "author_url": r["AuthorProfileURL"], "licence": r["License"],
                                        "url": r["OriginalLandingURL"], "original_url": r["OriginalURL"], "title": r["Title"], "subject": r["subject"]}) + "\n")
            elif not why.startswith(("http", "no answer")):        # a failed fetch is tried again on the next run
                with open(dropped, "a") as f: f.write(json.dumps({"id": id, "why": why}) + "\n")
            n = sum(tally.values())
            if n % 500 == 0: print(f"{n} of {len(todo)}: {dict(tally)}, {stored[0] / 1e9:.2f} GB, {(time.time() - t0) / 60:.1f} min", flush=True)
    with ThreadPoolExecutor(int(common_arg("--threads", 12))) as ex:
        list(ex.map(one, todo))
    print(f"done: {dict(tally)}, {stored[0] / 1e9:.2f} GB new, {(time.time() - t0) / 60:.1f} min")


def public_scenes(folder):
    """The folder's kept photos as sRGB bytes at the working size, (M, H, W, 3), read-only and mapped from one file made on first
    use, so several trainings share one copy that the system can drop under memory pressure. common.load_photo's framing."""
    from concurrent.futures import ThreadPoolExecutor
    ids = sorted(json.loads(l)["id"] for l in open(f"{folder}/credits.jsonl"))
    path = f"{folder}/.meta/scenes-{W}x{H}.npy"
    if os.path.exists(path):
        a = np.load(path, mmap_mode="r")
        if len(a) == len(ids) and os.path.getmtime(path) >= os.path.getmtime(f"{folder}/credits.jsonl"): return a
    def one(id):
        return np.round(common.load_photo(f"{folder}/{id}.jpg") * 255).astype(np.uint8)
    with ThreadPoolExecutor(6) as ex:
        a = np.stack(list(ex.map(one, ids)))
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "wb") as f: np.save(f, a)
    os.replace(tmp, path)
    return np.load(path, mmap_mode="r")


def public_facts(u8, unp):
    """(M, 12) facts for bytes from public_scenes: the percentiles and mean from the unprocessed picture, the camera's own facts at the
    gate's fixed defaults ("no facts"). The gate: 4.54 from the simulator on the decode, against 5.39 for a donor's and 4.63 for the true."""
    lut, m = unp.lut8, unp.matrix.T
    out = np.empty((len(u8), 12), np.float32)
    for i in range(len(u8)):
        a = u8[i]
        lin = np.stack([lut[c][a[..., c]] for c in range(3)], -1)
        out[i] = facts(np.clip(lin @ m, 0, 1), "none")
    return out


def recipe_text(s):
    wb = s["wb"] + (f" {s['wb_kelvin']}K" if s.get("wb_kelvin") else "")
    colour = "" if s["film"] in common.MONO else f" col {s.get('color') or 0}"
    return [s["film"], f"{wb} R{s['wb_red']:+d} B{s['wb_blue']:+d}", f"H{s['highlight']:+g} S{s['shadow']:+g}{colour}",
            f"CC {s['color_chrome']} FX {s['color_chrome_fx_blue']}"]


@torch.no_grad()
def sheet():
    """public.py sheet --out a.png [--proxy p6-lab.pt] [--n 12] [--seed 1]: looks made from public scenes as training makes them, source beside."""
    from PIL import Image, ImageDraw
    import synth
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    t0 = time.time()
    gen = synth.Generator(f"{DATA}/models/{common_arg('--proxy', 'p6-lab.pt')}", dev, augment=True, extra=os.path.expanduser(common_arg("--folder", PUBLIC)))
    print(f"generator {time.time() - t0:.0f} s", flush=True)
    rng = random.Random(int(common_arg("--seed", 1)))
    n = int(common_arg("--n", 12))
    recs = rng.sample(gen.pool100, n)
    I = torch.tensor([len(gen.scenes) + rng.randrange(len(gen.P)) for _ in recs], device=dev)
    raw, sc = gen.scene_batch(I)
    looks = gen.model(raw, torch.tensor(np.stack([common.recipe_vec(s) for s in recs]), device=dev), sc).clamp(0, 1).cpu().numpy()
    src = np.asarray(gen.P[(I.cpu().numpy() - len(gen.scenes))])
    f = gen.PS.numpy(); o = gen.S.cpu().numpy()
    print("facts, median of public vs owner: log2 luma p5..p99 " + str(np.round(np.median(f[:, :6], 0) * 8, 2)) + " vs " + str(np.round(np.median(o[:, :6], 0) * 8, 2)), flush=True)
    # The same DR100 recipes on both kinds of scene: are the public looks of the same family?
    from encoder import rgb_to_lab
    many = rng.sample(gen.pool100, 300)
    X = torch.tensor(np.stack([common.recipe_vec(s) for s in many]), device=dev)
    colour = torch.tensor([s["film"] not in common.MONO for s in many], device=dev)
    for name, J in (("public", [len(gen.scenes) + rng.randrange(len(gen.P)) for _ in many]), ("owner", [rng.randrange(len(gen.scenes)) for _ in many])):
        im = torch.cat([gen.model(*(lambda r, c: (r, X[k:k + 48], c))(*gen.scene_batch(torch.tensor(J[k:k + 48], device=dev)))) for k in range(0, 300, 48)]).clamp(0, 1)
        lab = rgb_to_lab(im.permute(0, 3, 1, 2))
        print(f"{name} looks: L mean {lab[:, 0].mean():.1f}, L p5 {lab[:, 0].flatten().cpu().quantile(0.05):.1f}, chroma of colour films {lab[colour][:, 1:].norm(dim=1).mean():.1f}, "
              f"pixels clipped white {100 * (im.min(-1).values > 0.98).float().mean():.1f}%, near black {100 * (lab[:, 0] < 10).float().mean():.1f}%, finite {bool(torch.isfinite(im).all())}", flush=True)
    tw, th, cols = W * 2, H * 2, 3
    canvas = Image.new("RGB", (cols * (2 * tw + 12), (n + cols - 1) // cols * (th + 62)), "white")
    draw = ImageDraw.Draw(canvas)
    for i, s in enumerate(recs):
        x, y = (i % cols) * (2 * tw + 12), (i // cols) * (th + 62)
        canvas.paste(Image.fromarray(src[i]).resize((tw, th), Image.BOX), (x, y))
        canvas.paste(Image.fromarray((looks[i] * 255).round().astype(np.uint8)).resize((tw, th), Image.BOX), (x + tw, y))
        for j, t in enumerate(recipe_text(s)): draw.text((x + 2, y + th + 1 + j * 14), t, fill="black")
    canvas.save(common_arg("--out"))
    print(f"saved {common_arg('--out')}")


def common_arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d


if __name__ == "__main__":
    {"fit": fit, "gate": gate, "diagnose": diagnose, "fit-proxy": fit_through_proxy, "download": download, "sheet": sheet}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
