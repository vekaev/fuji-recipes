# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "tifffile", "torch", "scikit-image", "timm", "safetensors"]
# ///
"""Analysis by synthesis: render candidate recipes on the owner's own RAWs, and let a learned critic say which renders
look most like the examples. The critic never reads a setting, so equivalent answers can't fight and nothing shrinks.

uv run research/look-model/critic.py train [--minutes 50] [--proxy proxy.pt] [--seed n] [--out critic1.pt]
uv run research/look-model/critic.py check [--model critic1.pt]        (held-out sessions: rank correlation, top-1 regret)
uv run research/look-model/critic.py heldcases [--model critic1.pt] [--cases 40]   (whole method on held sessions, proxy truth)
uv run research/look-model/critic.py labels                             (the label code against skimage)
uv run research/look-model/critic.py predict --model critic1.pt [--encoder dino1.pt] [--proxy proxy.pt] [--n 400]
        [--zoom 100] [--camera 8] [--log file] <case dir>               (the recipe JSON on the last line)

Critic: set A (2-3 photos, one recipe, some scenes) and set B (2-3 photos, another recipe, other scenes) -> predicted
lit-pixel CIEDE2000 between the two recipes on a shared scene. Frozen DINOv2 tokens + Lab per patch, a transformer over
both sets, soft matches between like patches (sky to sky) and their Lab difference, and the Lab histograms.

Groups: one set A against 8 candidates on the same input scenes, as at run time, so a listwise loss can teach ranking.
- proxy labels: both recipes through the proxy on shared scenes (proxy against proxy, so most of its error cancels).
- camera labels: two recipes the camera rendered on one train scene.
Set A is a camera render or a proxy look; set B is always a proxy look, which is what it sees at run time.
Candidates near a (one setting moved), mid, far. Perturbed recipes can land near a val recipe by chance: the critic only
ever learns a distance between images, never a recipe.

Held out from the critic: sessions 7, 18, 26 (their scenes, and every recipe with a render on them). The proxy and the
encoders did train on them, so this check is about the critic only. They hold no DR400 shots, so it can't test DR.
"""
import glob, hashlib, json, os, random, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import timm
import torch, torch.nn as nn, torch.nn.functional as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DATA, FILMS, WBS, DRS, EFF, MONO
import encoder as enc
from encoder import arg, histograms, rgb_to_lab
import dino as dino_mod
from dino import ARCH, SIZE, Dino
import predict as predict_mod
import proxy as proxy_mod

dev = enc.dev
HELD_SESSIONS = {7, 18, 26}
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FUJI = os.path.join(REPO, ".build/debug/fuji")
LIT = 10.0
LR, WARMUP = 3e-4, 200
GROUPS, CANDS = 4, 8      # a step: 4 set A's, each against 8 candidates


# ---------- labels: exact CIEDE2000 on lit pixels, in torch so they're fast ----------

_XYZ = [[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169], [0.019334, 0.119193, 0.950227]]
_WHITE = [0.95047, 1.0, 1.08883]


def lab_exact(rgb):
    """sRGB (..., 3) 0..1 -> CIELAB with skimage's constants."""
    lin = torch.where(rgb <= 0.04045, rgb / 12.92, ((rgb.clamp_min(0) + 0.055) / 1.055) ** 2.4)
    xyz = lin @ torch.tensor(_XYZ, device=rgb.device, dtype=rgb.dtype).T / torch.tensor(_WHITE, device=rgb.device, dtype=rgb.dtype)
    f = torch.where(xyz > 0.008856, xyz.clamp_min(1e-9) ** (1 / 3), 7.787 * xyz + 16 / 116)
    return torch.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def ciede2000(lab1, lab2):
    """CIEDE2000 per pixel (Sharma et al.), the same formula as skimage's deltaE_ciede2000."""
    L1, a1, b1 = lab1.unbind(-1)
    L2, a2, b2 = lab2.unbind(-1)
    tau = 2 * torch.pi
    deg = torch.pi / 180
    Cbar = (torch.sqrt(a1 ** 2 + b1 ** 2) + torch.sqrt(a2 ** 2 + b2 ** 2)) / 2
    c7 = Cbar ** 7
    G = 0.5 * (1 - torch.sqrt(c7 / (c7 + 25.0 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1, C2 = torch.sqrt(a1p ** 2 + b1 ** 2), torch.sqrt(a2p ** 2 + b2 ** 2)
    h1 = torch.atan2(b1, a1p) % tau
    h2 = torch.atan2(b2, a2p) % tau
    both = (C1 * C2) > 0
    dL, dC = L2 - L1, C2 - C1
    dh = h2 - h1
    dh = torch.where(dh > torch.pi, dh - tau, torch.where(dh < -torch.pi, dh + tau, dh))
    dh = torch.where(both, dh, torch.zeros_like(dh))
    dH = 2 * torch.sqrt(C1 * C2) * torch.sin(dh / 2)
    Lb, Cb = (L1 + L2) / 2, (C1 + C2) / 2
    hs = h1 + h2
    hb = torch.where((h1 - h2).abs() > torch.pi, torch.where(hs < tau, hs + tau, hs - tau), hs) / 2
    hb = torch.where(both, hb, hs)
    T = 1 - 0.17 * torch.cos(hb - 30 * deg) + 0.24 * torch.cos(2 * hb) + 0.32 * torch.cos(3 * hb + 6 * deg) - 0.20 * torch.cos(4 * hb - 63 * deg)
    dth = 30 * deg * torch.exp(-(((hb / deg - 275) / 25) ** 2))
    c7 = Cb ** 7
    Rc = 2 * torch.sqrt(c7 / (c7 + 25.0 ** 7))
    Sl = 1 + 0.015 * (Lb - 50) ** 2 / torch.sqrt(20 + (Lb - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cb, 1 + 0.015 * Cb * T
    Rt = -torch.sin(2 * dth) * Rc
    tc, th = dC / Sc, dH / Sh
    return torch.sqrt((((dL / Sl) ** 2) + tc ** 2 + th ** 2 + Rt * tc * th).clamp_min(0))


def lit_delta(a, b):
    """Mean CIEDE2000 over pixels where either picture has L >= 10. a, b: (..., H, W, 3) sRGB 0..1 -> (...)."""
    A, B = lab_exact(a), lab_exact(b)
    d = ciede2000(A, B)
    lit = (torch.maximum(A[..., 0], B[..., 0]) >= LIT).float()
    n = lit.sum((-1, -2))
    return torch.where(n > 0, (d * lit).sum((-1, -2)) / n.clamp_min(1), d.mean((-1, -2)))


def labels_check():
    from skimage.color import rgb2lab, deltaE_ciede2000
    rng = np.random.default_rng(0)
    a = rng.random((106, 160, 3), dtype=np.float32); b = np.clip(a + rng.normal(0, 0.1, a.shape), 0, 1).astype(np.float32)
    a[:50] *= 0.03
    A, B = rgb2lab(a.astype(np.float64)), rgb2lab(b.astype(np.float64))
    d = deltaE_ciede2000(A, B); lit = np.maximum(A[..., 0], B[..., 0]) >= LIT
    t = lit_delta(torch.tensor(a).to(dev), torch.tensor(b).to(dev)).item()
    print(f"skimage lit {d[lit].mean():.5f}, torch lit {t:.5f}, share lit {lit.mean():.2f}")


# ---------- the critic ----------

def load_backbone():
    """The frozen ViT, from an encoder checkpoint (position embedding already resized), so no network at prediction."""
    m = timm.create_model(ARCH, pretrained=False, img_size=SIZE, num_classes=0)
    sd = torch.load(f"{DATA}/models/dino1.pt", map_location="cpu")
    m.load_state_dict({k[len("backbone."):]: v for k, v in sd.items() if k.startswith("backbone.")})
    m.eval()
    for p in m.parameters(): p.requires_grad_(False)
    return m.to(dev)


class Critic(nn.Module):
    def __init__(self, backbone, d=192, keep=128):
        super().__init__()
        self.backbone = [backbone]     # in a list: not a submodule, so it isn't saved with the head
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406])[None, :, None, None], persistent=False)
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225])[None, :, None, None], persistent=False)
        self.register_buffer("lab_scale", torch.tensor([100.0, 128.0, 128.0, 30.0, 30.0, 30.0]), persistent=False)
        self.token = nn.Linear(backbone.embed_dim, keep)
        self.join = nn.Sequential(nn.Linear(keep + 6, d), nn.LayerNorm(d))
        self.sets = nn.Parameter(torch.randn(2, d) * 0.02)
        self.cls = nn.Parameter(torch.randn(1, 1, d) * 0.02)
        layer = nn.TransformerEncoderLayer(d, 4, 2 * d, dropout=0.0, activation="gelu", batch_first=True, norm_first=True)
        self.blocks = nn.TransformerEncoder(layer, 3, norm=nn.LayerNorm(d), enable_nested_tensor=False)
        self.hist = nn.Sequential(nn.Linear(3 * 144, 256), nn.SiLU())
        self.stat = nn.Sequential(nn.Linear(36, 64), nn.SiLU())
        self.out = nn.Sequential(nn.Linear(d + 256 + 64, 256), nn.SiLU(), nn.Linear(256, 1))

    @torch.no_grad()
    def features(self, imgs, chunk=96):
        """imgs (N, H, W, 3) -> tokens (N, 40, 384), patch Lab mean + spread (N, 40, 6), histograms (N, 144)."""
        ts, ls, hs = [], [], []
        bb = self.backbone[0]
        for i in range(0, len(imgs), chunk):
            x = imgs[i:i + chunk].permute(0, 3, 1, 2).clamp(0, 1)
            hs.append(histograms(rgb_to_lab(x)))
            up = F.interpolate(x, SIZE, mode="bilinear", align_corners=False)
            t = bb.forward_features((up - self.mean) / self.std)[:, bb.num_prefix_tokens:]
            t = t.transpose(1, 2).reshape(len(x), -1, SIZE[0] // 14, SIZE[1] // 14)
            ts.append(F.avg_pool2d(t, (3, 2), (2, 2)).flatten(2).transpose(1, 2))
            lab = rgb_to_lab(up)
            m = F.avg_pool2d(lab, (42, 28), (28, 28))
            s = (F.avg_pool2d(lab ** 2, (42, 28), (28, 28)) - m ** 2).clamp_min(0).sqrt()
            ls.append(torch.cat([m, s], 1).flatten(2).transpose(1, 2) / self.lab_scale)
        return torch.cat(ts), torch.cat(ls), torch.cat(hs)

    def match(self, tq, lq, tk, lk):
        """For each patch of q, its soft match in k by what it is (DINO token), and the Lab difference, per luminance band."""
        w = torch.softmax(20 * F.normalize(tq, dim=-1) @ F.normalize(tk, dim=-1).transpose(1, 2), -1)
        d = (lq[..., :3] - w @ lk[..., :3]) * 10
        L = lq[..., 0] * 100
        out = []
        for b in (torch.sigmoid((40 - L) / 5), torch.sigmoid((L - 30) / 5) * torch.sigmoid((70 - L) / 5), torch.sigmoid((L - 60) / 5)):
            b = b.unsqueeze(-1); n = b.sum(1) + 1e-3
            out += [(d * b).sum(1) / n, (d.abs() * b).sum(1) / n]
        return torch.cat(out, -1)

    def compare(self, A, B):
        """A, B: features of one set each per pair: tokens (P, K*40, 384), Lab (P, K*40, 6), histograms (P, 144) -> (P,) ΔE."""
        ta, la, ha = A
        tb, lb, hb = B
        stats = torch.cat([self.match(tb, lb, ta, la), self.match(ta, la, tb, lb)], -1)
        za = self.join(torch.cat([self.token(ta), la], -1)) + self.sets[0]
        zb = self.join(torch.cat([self.token(tb), lb], -1)) + self.sets[1]
        c = self.blocks(torch.cat([self.cls.expand(len(za), -1, -1), za, zb], 1))[:, 0]
        h = self.hist(torch.cat([ha, hb, ha - hb], -1))
        return F.softplus(self.out(torch.cat([c, h, self.stat(stats)], -1))).squeeze(-1)


def pack(f, n):
    """Features of (S sets x K images) -> per set: tokens (S, K*40, ..), Lab (S, K*40, ..), mean histogram (S, ..)."""
    t, l, h = f
    K = len(t) // n
    return t.reshape(n, K * t.shape[1], -1), l.reshape(n, K * l.shape[1], -1), h.reshape(n, K, -1).mean(1)


def repeat(A, n):
    return tuple(x.expand(n, *x.shape[1:]) for x in A)


@torch.no_grad()
def score_candidates(critic, Afeat, renders, chunk=64):
    """Afeat: one set's packed features (S=1). renders (N, K, H, W, 3) -> predicted ΔE (N,) on the CPU."""
    N, K = renders.shape[:2]
    out = []
    for i in range(0, N, chunk):
        r = renders[i:i + chunk]
        B = pack(critic.features(r.reshape(-1, *r.shape[2:])), len(r))
        out.append(critic.compare(repeat(Afeat, len(r)), B).cpu())
    return torch.cat(out)


# ---------- recipes: perturbations and candidates ----------

def clip(v, lo, hi): return max(lo, min(hi, v))


def half(v): return clip(round(v * 2) / 2, -2.0, 4.0)


def perturb(s, level, rng, low=False):
    """A small change of one setting (near), or of 2-4 settings, bigger, film and WB mode included (mid)."""
    t = dict(s)
    near = level == "near"
    for _ in range(1 if near else rng.randint(2, 4)):
        mono = t["film"] in MONO
        knobs = ["highlight", "shadow", "wb_red", "wb_blue", "cc"]
        if not mono: knobs += ["color", "fxb", "clarity"]
        else: knobs += ["clarity"]
        if mono and t["film"] != "Sepia": knobs += ["wc", "mg"]
        if t["wb"] == "Kelvin": knobs += ["kelvin"]
        if not low: knobs += ["dr"]
        if not near: knobs += ["film", "mode"]
        k = rng.choice(knobs)
        step = rng.choice([1, 2]) * rng.choice([-1, 1]) * (1 if near else rng.randint(1, 3))
        if k in ("highlight", "shadow"): t[k] = half(t[k] + step / 2)
        elif k in ("wb_red", "wb_blue"): t[k] = clip(t[k] + step, -9, 9)
        elif k == "color": t[k] = clip((t.get(k) or 0) + step, -4, 4)
        elif k == "clarity": t[k] = clip(t.get(k, 0) + step, -5, 5)
        elif k == "wc": t["mono_warm_cool"] = clip((t.get("mono_warm_cool") or 0) + step, -9, 9)
        elif k == "mg": t["mono_magenta_green"] = clip((t.get("mono_magenta_green") or 0) + step, -9, 9)
        elif k == "kelvin": t["wb_kelvin"] = int(clip((t.get("wb_kelvin") or 5500) + 200 * step, 2500, 10000))
        elif k == "cc": t["color_chrome"] = EFF[clip(EFF.index(t["color_chrome"]) + rng.choice([-1, 1]), 0, 2)]
        elif k == "fxb": t["color_chrome_fx_blue"] = EFF[clip(EFF.index(t["color_chrome_fx_blue"]) + rng.choice([-1, 1]), 0, 2)]
        elif k == "dr": t["dynamic_range"] = DRS[clip(DRS.index(t["dynamic_range"]) + rng.choice([-1, 1]), 0, 2)]
        elif k == "film": t["film"] = rng.choice(sorted(MONO) if mono else FILMS[:11])
        elif k == "mode":
            t["wb"] = rng.choice(WBS)
            t["wb_kelvin"] = rng.randrange(2800, 9001, 100) if t["wb"] == "Kelvin" else None
    return common.finish(t)


class Posterior:
    """What an encoder (or a vote of several) says about the examples: probabilities, settings, the shift of every mode."""
    def __init__(self, models, refs):
        with torch.no_grad():
            es = [(m, m.embed(refs)) for m in models]
            self.probs = {k: torch.stack([torch.softmax(m.heads[k](e), -1) for m, e in es]).mean(0)[0].cpu().numpy() for k in enc.HEADS}
            self.reg = torch.stack([m.reg(e) for m, e in es]).mean(0)[0].cpu().numpy()
            self.shifts = torch.stack([m.shift(e) for m, e in es]).mean(0)[0].reshape(len(WBS), 2).cpu().numpy()

    def top1(self):
        """The same answer dino.py predict gives."""
        r = self.reg.copy(); r[1:3] = self.shifts[int(self.probs["wb"].argmax())]
        return enc.decode({k: torch.tensor(v) for k, v in self.probs.items()}, r)


def top_of(p, cover, most, least=2):
    order = np.argsort(-p)
    keep = []
    for i in order:
        keep.append(int(i))
        if len(keep) >= most or (p[keep].sum() >= cover and len(keep) >= least): break
    return keep


def tone(rng, pred):
    """Highlight or shadow, wide on purpose: the encoder shrinks, so often stretch it away from zero; sometimes anything."""
    u = rng.random()
    if u < 0.45: v = pred * rng.uniform(1, 2.5) + rng.gauss(0, 0.6)
    elif u < 0.75: v = pred + rng.gauss(0, 0.5)
    else: v = rng.uniform(-2, 4)
    return half(v)


def candidates(post, rng, n=400):
    """Top films x top WB modes (every pair gets its share), spread around the settings. First: the encoder's own answer."""
    films = top_of(post.probs["film"], 0.9, 5)
    modes = top_of(post.probs["wb"], 0.85, 4)
    wf = post.probs["film"][films] ** 0.5; wm = post.probs["wb"][modes] ** 0.5
    pairs = [(f, m) for f in films for m in modes]
    w = np.array([wf[i] * wm[j] for i in range(len(films)) for j in range(len(modes))]); w = w / w.sum()
    floor = min(8, n // (2 * len(pairs)))
    counts = [floor + int(round((n - floor * len(pairs)) * x)) for x in w]
    sample = lambda k, power=0.5: rng.choices(range(len(post.probs[k])), weights=(post.probs[k] ** power).tolist())[0]
    r = post.reg
    out, seen = [post.top1()], set()
    seen.add(json.dumps(common.recipe_vec(out[0]).round(3).tolist()))
    for (f, m), c in zip(pairs, counts):
        for _ in range(c):
            s = common.neutral()
            s["film"], s["wb"] = FILMS[f], WBS[m]
            s["dynamic_range"] = DRS[sample("dr")]
            s["color_chrome"] = EFF[sample("cc")]
            s["color_chrome_fx_blue"] = EFF[sample("fxb")]
            base = post.shifts[m]
            wide = 4.0 if rng.random() < 0.15 else 2.0
            s["wb_red"] = int(clip(round(9 * base[0] + rng.gauss(0, wide)), -9, 9))
            s["wb_blue"] = int(clip(round(9 * base[1] + rng.gauss(0, wide)), -9, 9))
            if WBS[m] == "Kelvin":
                k = rng.uniform(2500, 10000) if rng.random() < 0.25 else 5500 + 2000 * r[0] + rng.gauss(0, 800)
                s["wb_kelvin"] = int(round(clip(k, 2500, 10000) / 100) * 100)
            s["highlight"] = tone(rng, 2 * r[3])
            s["shadow"] = tone(rng, 2 * r[4])
            s["color"] = int(clip(round(rng.uniform(-4, 4) if rng.random() < 0.2 else 4 * r[5] + rng.gauss(0, 1.5)), -4, 4))
            s["clarity"] = int(clip(round(rng.uniform(-5, 5) if rng.random() < 0.15 else 5 * r[8] + rng.gauss(0, 1.5)), -5, 5))
            s["mono_warm_cool"] = int(clip(round(9 * r[6] + rng.gauss(0, 2.5)), -9, 9))
            s["mono_magenta_green"] = int(clip(round(9 * r[7] + rng.gauss(0, 2.5)), -9, 9))
            s = common.finish(s)
            key = json.dumps(common.recipe_vec(s).round(3).tolist())
            if key not in seen:
                seen.add(key); out.append(s)
    return out


def zoom(tops, rng, n):
    """More candidates around the critic's best ones."""
    out, seen = [], {json.dumps(common.recipe_vec(s).round(3).tolist()) for s in tops}
    while len(out) < n and tops:
        s = perturb(rng.choice(tops), "near", rng)
        key = json.dumps(common.recipe_vec(s).round(3).tolist())
        if key not in seen:
            seen.add(key); out.append(s)
    return out


def render_proxy(proxy, raws, scenes, vecs, chunk=48):
    """raws (K, H, W, 3), scenes (K, S), vecs (M, R) -> (M, K, H, W, 3)."""
    M, K = len(vecs), len(raws)
    out = []
    with torch.no_grad():
        for i in range(0, M, chunk):
            v = vecs[i:i + chunk]
            out.append(proxy(raws.repeat(len(v), 1, 1, 1), v.repeat_interleave(K, 0), scenes.repeat(len(v), 1)))
    return torch.cat(out).reshape(M, K, common.H, common.W, 3)


def recipe_tensor(rs):
    return torch.tensor(np.stack([common.recipe_vec(s) for s in rs]), device=dev)


# ---------- training data ----------

class Camera:
    """The camera's renders by recipe, as bytes: {recipe id: settings, vector, {scene index: image}}, split by held session."""
    def __init__(self, gen):
        index = {s["raf"]: i for i, s in enumerate(gen.scenes)}
        banned = common.banned_ids()
        items = []
        for c in sorted(glob.glob(f"{DATA}/chunks/train-??")):
            mf = c + ".manifest"
            if not os.path.exists(mf): continue
            jobs = [json.loads(l) for l in open(c)]
            for l in open(mf):
                try: m = json.loads(l)
                except json.JSONDecodeError: continue
                j = jobs[m["line"]]
                if m.get("jpeg") and j["raf"] in index and j["recipe_id"] not in banned:
                    items.append((j["recipe_id"], j["settings"], index[j["raf"]], m["jpeg"]))
        with ThreadPoolExecutor(8) as ex:
            pics = list(ex.map(lambda it: (common.load_render(it[3]) * 255).round().astype(np.uint8), items))
        self.rec = {}
        for (rid, s, sc, _), p in zip(items, pics):
            r = self.rec.setdefault(rid, {"s": s, "vec": common.recipe_vec(s), "imgs": {}})
            r["imgs"][sc] = p
        held = {i for i, s in enumerate(gen.scenes) if s["session"] in HELD_SESSIONS}
        self.held_recipes = [i for i, r in self.rec.items() if held & set(r["imgs"])]
        self.train_recipes = [i for i, r in self.rec.items() if not held & set(r["imgs"])]
        self.on_scene = {}
        for i in self.train_recipes:
            for sc in self.rec[i]["imgs"]: self.on_scene.setdefault(sc, []).append(i)
        self.held_on_scene = {}
        for i in self.held_recipes:
            for sc in self.rec[i]["imgs"]:
                if sc in held: self.held_on_scene.setdefault(sc, []).append(i)
        self.anchors = [i for i in self.train_recipes if len(self.rec[i]["imgs"]) >= 3]
        self.low_anchors = [i for i in self.anchors if self.rec[i]["s"]["dynamic_range"] == "DR100"]

    def img(self, rid, sc):
        return torch.tensor(self.rec[rid]["imgs"][sc].astype(np.float32) / 255.0, device=dev)

    def nearest(self, a, others, near, far, rng):
        """near of the 40 recipes closest to a, far at random."""
        v = np.stack([self.rec[o]["vec"] for o in others])
        order = np.argsort(np.abs(v - self.rec[a]["vec"]).sum(1))[:40].tolist()
        got = [others[i] for i in rng.sample(order, min(near, len(order)))]
        rest = [o for o in others if o not in set(got)]
        return got + rng.sample(rest, min(far, len(rest)))


class Sampler:
    def __init__(self, gen, cam, seed=0):
        self.gen, self.cam, self.rng = gen, cam, random.Random(seed + 77)
        self.train = [i for i, s in enumerate(gen.scenes) if s["session"] not in HELD_SESSIONS]
        self.high = [i for i in self.train if gen.scenes[i]["dr"] >= 400]

    def take(self, pool, k, without=()):
        rest = [x for x in pool if x not in set(without)]
        return self.rng.sample(rest, k)

    def camera_a(self, rid, k, without=()):
        """k camera renders of one recipe (repeats if it has too few), mirrored at random."""
        scs = [s for s in self.cam.rec[rid]["imgs"] if s not in set(without)]
        sel = self.rng.choices(scs, k=k) if len(scs) < k else self.rng.sample(scs, k)
        ims = [self.cam.img(rid, s) for s in sel]
        ims = [im.flip(1) if self.rng.random() < 0.5 else im for im in ims]
        return torch.stack(ims), sel

    def proxy_look(self, recipe, scenes):
        raw, sc = self.gen.scene_batch(torch.tensor(scenes, device=dev))
        return render_proxy(self.gen.model, raw, sc, recipe_tensor([recipe]))[0]

    def group_proxy(self, ka, kb):
        """Proxy labels: a against near / mid / far candidates, ΔE proxy against proxy on shared scenes."""
        rng, cam = self.rng, self.cam
        high = rng.random() < 0.5
        scenes = self.high if high else self.train
        A_scenes = []
        if rng.random() < 0.6:
            rid = rng.choice(cam.anchors if high else cam.low_anchors)
            a = cam.rec[rid]["s"]
            A, A_scenes = self.camera_a(rid, ka)
        else:
            a = dict(self.gen.recipe())
            if not high: a["dynamic_range"] = "DR100"
            a = common.finish(a)
            A = None
        shared = self.take(scenes, kb + 1, A_scenes)
        if A is None: A = self.proxy_look(a, self.take(scenes, ka, shared))
        low = not high
        cands = [perturb(a, "near", rng, low) for _ in range(3)] + [perturb(a, "mid", rng, low) for _ in range(3)]
        for _ in range(CANDS - 6):
            f = dict(self.gen.recipe())
            if low: f["dynamic_range"] = "DR100"
            cands.append(common.finish(f))
        if rng.random() < 0.15: cands[-1] = dict(a)
        raw, sc = self.gen.scene_batch(torch.tensor(shared, device=dev))
        imgs = render_proxy(self.gen.model, raw, sc, recipe_tensor([a] + cands))
        y = lit_delta(imgs[:1].expand(CANDS, -1, -1, -1, -1), imgs[1:]).mean(1)
        return A, imgs[1:, :kb], y, "proxy"

    def group_camera(self, ka, kb):
        """Camera labels: a and the candidates are recipes the camera rendered on one scene; the candidates' set B is
        still made by the proxy, on other scenes."""
        rng, cam = self.rng, self.cam
        while True:
            rid = rng.choice(cam.anchors)
            s = rng.choice(list(cam.rec[rid]["imgs"]))
            others = [o for o in cam.on_scene[s] if o != rid]
            if len(others) >= CANDS: break
        got = cam.nearest(rid, others, CANDS // 2, CANDS - CANDS // 2, rng)
        A, A_scenes = self.camera_a(rid, ka, (s,))
        pool = self.high if self.gen.scenes[s]["dr"] >= 400 else self.train
        input_scenes = self.take(pool, kb, [s, *A_scenes])
        raw, sc = self.gen.scene_batch(torch.tensor(input_scenes, device=dev))
        B = render_proxy(self.gen.model, raw, sc, recipe_tensor([cam.rec[o]["s"] for o in got]))
        truth = torch.stack([cam.img(o, s) for o in got])
        y = lit_delta(cam.img(rid, s)[None].expand(len(got), -1, -1, -1), truth)
        return A, B, y, "camera"


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)).astype(float), np.argsort(np.argsort(b)).astype(float)
    if ra.std() == 0 or rb.std() == 0: return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


# ---------- the held-out check: never trained on, val untouched ----------

def build_check(gen, cam, anchors=60, m=24):
    """A fixed list of checks on held sessions. Each: recipe a with camera renders, candidates on two held scenes.
    camera: the labels are the camera's ΔE on a held scene. proxy: proxy against proxy, with near / mid / far candidates."""
    rng = random.Random(999)
    held = [i for i, s in enumerate(gen.scenes) if s["session"] in HELD_SESSIONS]
    cam_checks, proxy_checks = [], []
    ids = cam.held_recipes[:]; rng.shuffle(ids)
    for rid in ids:
        r = cam.rec[rid]
        scs = [s for s in r["imgs"] if s in cam.held_on_scene]
        if not scs or len(r["imgs"]) < 3: continue
        s = rng.choice(scs)
        others = [o for o in cam.held_on_scene[s] if o != rid]
        if len(others) < m: continue
        A = [x for x in r["imgs"] if x != s]
        A.sort(key=lambda x: x not in cam.held_on_scene)     # held scenes first
        A = A[:3]
        inputs = rng.sample([x for x in held if x != s and x not in A], 2)
        if len(cam_checks) < anchors:
            cam_checks.append({"a": rid, "scene": s, "A": A, "inputs": inputs, "cands": cam.nearest(rid, others, m // 2, m - m // 2, rng)})
        if len(proxy_checks) < anchors:
            shared = inputs + rng.sample([x for x in held if x != s and x not in A and x not in inputs], 1)
            cands = [perturb(r["s"], "near", rng, True) for _ in range(m // 3)] + [perturb(r["s"], "mid", rng, True) for _ in range(m // 3)]
            while len(cands) < m:
                f = dict(gen.recipe()); f["dynamic_range"] = "DR100"; cands.append(common.finish(f))
            proxy_checks.append({"a": rid, "A": A, "inputs": inputs, "shared": shared, "cands": cands})
        if len(cam_checks) >= anchors and len(proxy_checks) >= anchors: break
    return cam_checks, proxy_checks


def report(name, rows):
    """rows: [(predicted, truth, baseline)]: rank correlation and how much worse the pick is than the best candidate."""
    sp = np.mean([spearman(p, y) for p, y, _ in rows])
    reg = np.mean([y[np.argmin(p)] - y.min() for p, y, _ in rows])
    pick = np.mean([y[np.argmin(p)] for p, y, _ in rows])
    rnd = np.mean([y.mean() - y.min() for p, y, _ in rows])
    best = np.mean([y.min() for p, y, _ in rows])
    bsp = np.mean([spearman(b, y) for p, y, b in rows])
    breg = np.mean([y[np.argmin(b)] - y.min() for p, y, b in rows])
    top3 = np.mean([np.argsort(p)[:3].tolist().count(int(np.argmin(y))) for p, y, _ in rows])
    print(f"  {name:22s} n {len(rows):3d} spearman {sp:+.3f} regret {reg:.2f} (pick {pick:.2f}, best {best:.2f}, random regret {rnd:.2f}) "
          f"best-in-top3 {top3:.2f} | histogram baseline spearman {bsp:+.3f} regret {breg:.2f}", flush=True)


def run_check(critic, gen, cam, checks):
    critic.eval()
    cam_checks, proxy_checks = checks
    rows_cam, rows_proxy, rows_near = [], [], []
    with torch.no_grad():
        for c in cam_checks + proxy_checks:
            A_imgs = torch.stack([cam.img(c["a"], s) for s in c["A"]])
            Af = pack(critic.features(A_imgs), 1)
            I = torch.tensor(c["inputs"], device=dev)
            raw, sc = gen.R[I], gen.S[I]
            if "scene" in c:
                recs = [cam.rec[o]["s"] for o in c["cands"]]
                B = render_proxy(gen.model, raw, sc, recipe_tensor(recs))
                truth = torch.stack([cam.img(o, c["scene"]) for o in c["cands"]])
                y = lit_delta(cam.img(c["a"], c["scene"])[None].expand(len(truth), -1, -1, -1), truth).cpu().numpy()
            else:
                J = torch.tensor(c["shared"], device=dev)
                vecs = recipe_tensor([cam.rec[c["a"]]["s"]] + c["cands"])
                imgs = render_proxy(gen.model, gen.R[J], gen.S[J], vecs)
                y = lit_delta(imgs[:1].expand(len(c["cands"]), -1, -1, -1, -1), imgs[1:]).mean(1).cpu().numpy()
                B = imgs[1:, :2]
            p = score_candidates(critic, Af, B).numpy()
            ha = Af[2]
            hb = pack(critic.features(B.reshape(-1, *B.shape[2:])), len(B))[2]
            base = (ha - hb).abs().sum(-1).cpu().numpy()
            if "scene" in c: rows_cam.append((p, y, base))
            else:
                rows_proxy.append((p, y, base))
                n = len(c["cands"]) // 3
                rows_near.append((p[:n], y[:n], base[:n]))
    critic.train()
    print("held sessions:", flush=True)
    report("camera labels", rows_cam)
    report("proxy labels", rows_proxy)
    report("proxy, near only", rows_near)


# ---------- train ----------

def setup_gen(seed):
    import synth
    gen = synth.Generator(f"{DATA}/models/{arg('--proxy', 'proxy.pt')}", dev, augment=True)
    gen.rng = random.Random(4000 + seed)
    for p in gen.model.parameters(): p.requires_grad_(False)
    return gen


def train():
    seed = int(arg("--seed", 0)); random.seed(seed); torch.manual_seed(seed); np.random.seed(seed)
    t0 = time.time()
    gen = setup_gen(seed)
    cam = Camera(gen)
    print(f"{len(gen.scenes)} scenes; camera recipes: train {len(cam.train_recipes)} ({sum(len(cam.rec[i]['imgs']) for i in cam.train_recipes)} renders), "
          f"held {len(cam.held_recipes)}; loaded in {time.time() - t0:.0f} s", flush=True)
    critic = Critic(load_backbone()).to(dev)
    params = [p for p in critic.parameters() if p.requires_grad]
    print(f"head {sum(p.numel() for p in params) / 1e6:.2f} M parameters", flush=True)
    sampler = Sampler(gen, cam, seed)
    checks = build_check(gen, cam)
    print(f"checks: {len(checks[0])} camera, {len(checks[1])} proxy", flush=True)
    opt = torch.optim.AdamW(params, LR, weight_decay=1e-4)
    minutes = float(arg("--minutes", 50)); t0 = time.time(); end = t0 + 60 * minutes; step = 0
    out = f"{DATA}/models/{arg('--out', 'critic1.pt')}"
    every = float(arg("--check-every", 15)) * 60; next_check = t0 + every
    log = {"proxy": [], "camera": []}
    avg = None
    while time.time() < end:
        frac = (time.time() - t0) / (60 * minutes)
        lr = LR * 0.5 * (1 + np.cos(np.pi * min(1, frac))) * min(1, (step + 1) / WARMUP)
        for g in opt.param_groups: g["lr"] = lr
        ka = random.choice([2, 3]); kb = 2 if random.random() < 0.8 else 3
        groups = [sampler.group_camera(ka, kb) if random.random() < 0.5 else sampler.group_proxy(ka, kb) for _ in range(GROUPS)]
        A = torch.stack([g[0] for g in groups]); B = torch.stack([g[1] for g in groups]); y = torch.stack([g[2] for g in groups])
        G, M = y.shape
        fa = pack(critic.features(A.reshape(-1, *A.shape[2:])), G)
        fb = pack(critic.features(B.reshape(-1, *B.shape[3:])), G * M)
        pred = critic.compare(tuple(x.repeat_interleave(M, 0) for x in fa), fb).reshape(G, M)
        huber = F.smooth_l1_loss(torch.log1p(pred), torch.log1p(y), beta=0.2)
        lst = -(torch.softmax(-y, 1) * torch.log_softmax(-pred, 1)).sum(1).mean()
        loss = 2 * huber + lst
        opt.zero_grad(); loss.backward()
        nn.utils.clip_grad_norm_(params, 5.0)
        opt.step(); step += 1
        avg = loss.item() if avg is None else 0.98 * avg + 0.02 * loss.item()
        p_, y_ = pred.detach().cpu().numpy(), y.cpu().numpy()
        for g, pi, yi in zip(groups, p_, y_):
            log[g[3]].append((spearman(pi, yi), float(np.abs(pi - yi).mean())))
        if step % 50 == 0 and step <= 200 or step % 500 == 0:
            l = {k: np.mean(v, 0) if v else (0, 0) for k, v in log.items()}
            print(f"step {step} loss {avg:.3f} | spearman proxy {l['proxy'][0]:+.2f} camera {l['camera'][0]:+.2f} | "
                  f"abs err proxy {l['proxy'][1]:.2f} camera {l['camera'][1]:.2f} ({(time.time() - t0) / 60:.1f} min, {(time.time() - t0) / step:.3f} s/step)", flush=True)
            log = {"proxy": [], "camera": []}
            torch.save(critic.state_dict(), out)
        if time.time() > next_check:
            run_check(critic, gen, cam, checks); next_check = time.time() + every
    torch.save(critic.state_dict(), out)
    print(f"saved {out} after {step} steps in {(time.time() - t0) / 60:.1f} min", flush=True)
    run_check(critic, gen, cam, checks)


def load_critic(name):
    c = Critic(load_backbone()).to(dev)
    c.load_state_dict(torch.load(f"{DATA}/models/{name}", map_location=dev)); c.eval()
    return c


def check():
    gen = setup_gen(0)
    cam = Camera(gen)
    run_check(load_critic(arg("--model", "critic1.pt")), gen, cam, build_check(gen, cam))


# ---------- predict ----------

def load_encoders(names):
    models = []
    for name in names.split(","):
        sd = torch.load(f"{DATA}/models/{name}", map_location=dev)
        m = Dino().to(dev) if any(k.startswith("backbone.") for k in sd) else enc.Encoder().to(dev)
        m.load_state_dict(sd); m.eval()
        models.append(m)
    return models


def load_proxy(name):
    p = proxy_mod.Proxy().to(dev)
    p.load_state_dict(torch.load(f"{DATA}/models/{name}", map_location=dev)); p.eval()
    return p


def rank(critic, proxy, Af, raws, scenes, pool):
    renders = render_proxy(proxy, raws, scenes, recipe_tensor(pool))
    return score_candidates(critic, Af, renders).numpy()


def camera_stage(critic, Af, rafs, recipes):
    """Develop recipes on the input RAWs on the camera (the caller holds the camera lock) and rank again -> (scores, how many rendered)."""
    cache = f"{DATA}/critic-renders"
    os.makedirs(cache, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        jp, mp = os.path.join(t, "jobs.jsonl"), os.path.join(t, "manifest.jsonl")
        with open(jp, "w") as f:
            for s in recipes:
                for raf in rafs: f.write(json.dumps({"raf": raf, "settings": s}) + "\n")
        r = subprocess.run([FUJI, "render-batch", jp, "--cache", cache, "--manifest", mp], capture_output=True, text=True)
        if r.returncode != 0: raise RuntimeError("render-batch failed: " + (r.stdout + r.stderr).strip()[-300:])
        paths = {json.loads(l)["line"]: json.loads(l).get("jpeg") for l in open(mp)}
    K = len(rafs); ok = []
    for i in range(len(recipes)):
        ps = [paths.get(i * K + k) for k in range(K)]
        if all(ps): ok.append((i, np.stack([common.load_render(p) for p in ps])))
    if not ok: raise RuntimeError("no renders came back")
    scores = score_candidates(critic, Af, torch.tensor(np.stack([x[1] for x in ok]), device=dev)).numpy()
    return [(float(p), i) for p, (i, _) in zip(scores, ok)]


def predict():
    t0 = time.time()
    case = sys.argv[-1]
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(case, "refs", "*.jpg")))
    seed = int(hashlib.sha256("".join(names).encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    encoders = load_encoders(arg("--encoder", "dino1.pt"))
    critic = load_critic(arg("--model", "critic1.pt"))
    proxy = load_proxy(arg("--proxy", "proxy.pt"))
    refs = torch.tensor(predict_mod.load_refs(case)).to(dev)
    rafs = json.load(open(os.path.join(case, "inputs.json")))["inputs"]
    raw_list = predict_mod.decode_inputs(rafs)
    raws = torch.tensor(np.stack(raw_list), device=dev)
    metas = [common.raf_meta(r) for r in rafs]
    scenes = torch.tensor(np.stack([common.scene_vec(r, m) for r, m in zip(raw_list, metas)]), device=dev)
    post = Posterior(encoders, refs[None])
    top1 = post.top1()
    pool = candidates(post, rng, int(arg("--n", 400)))
    if all(m.get("dr", 100) < 200 for m in metas):      # these shots can't show DR200 / 400
        for s in pool: s["dynamic_range"] = "DR100"
    Af = pack(critic.features(refs), 1)
    t1 = time.time()
    scores = rank(critic, proxy, Af, raws, scenes, pool)
    z = int(arg("--zoom", 0))
    if z:
        order = np.argsort(scores)[:8]
        extra = zoom([pool[i] for i in order], rng, z)
        if extra:
            scores = np.concatenate([scores, rank(critic, proxy, Af, raws, scenes, extra)])
            pool = pool + extra
    t2 = time.time()
    order = np.argsort(scores)
    best = pool[order[0]]
    cam_info = None
    N = int(arg("--camera", 0))
    if N:
        top = [pool[i] for i in order[:N]]
        if top1 not in top: top[-1] = top1
        try:
            res = sorted(camera_stage(critic, Af, rafs, top))
            best = top[res[0][1]]
            cam_info = {"rendered": len(res), "best": res[0][0], "worst": res[-1][0], "proxy_pick_rank": [i for _, i in res].index(0) if any(i == 0 for _, i in res) else None}
        except RuntimeError as e:
            print(f"camera stage failed, keeping the proxy's pick: {e}", file=sys.stderr)
    if arg("--log"):
        with open(arg("--log"), "a") as f:
            f.write(json.dumps({"refs": names, "pick": best, "top1": top1, "pool": len(pool), "best_score": float(scores[order[0]]),
                                "top1_score": float(scores[0]), "top1_rank": int(np.where(order == 0)[0][0]),
                                "median_score": float(np.median(scores)), "camera": cam_info,
                                "seconds": {"load": round(t1 - t0, 1), "rank": round(t2 - t1, 1), "total": round(time.time() - t0, 1)}}) + "\n")
    print(json.dumps(best))


# ---------- the whole method on held sessions, without val ----------

def heldcases():
    """Refs: the camera's renders of a held recipe. Inputs: 2 held scenes. Truth: lit ΔE, proxy against proxy, on 3 other
    held scenes. The encoder trained on these scenes and recipes, so its top-1 is flattered and the critic's job is harder."""
    gen = setup_gen(0)
    cam = Camera(gen)
    critic = load_critic(arg("--model", "critic1.pt"))
    encoders = load_encoders(arg("--encoder", "dino1.pt"))
    n_cases, n_pool = int(arg("--cases", 40)), int(arg("--n", 400))
    rng = random.Random(4242)
    held = [i for i, s in enumerate(gen.scenes) if s["session"] in HELD_SESSIONS]
    ids = [i for i in cam.held_recipes if len(cam.rec[i]["imgs"]) >= 3 and cam.rec[i]["s"]["dynamic_range"] == "DR100"]
    rng.shuffle(ids)
    rows = []
    with torch.no_grad():
        for rid in ids[:n_cases]:
            r = cam.rec[rid]
            A = list(r["imgs"])[:3]
            refs = torch.stack([cam.img(rid, s) for s in A])
            rest = [x for x in held if x not in A]
            sel = rng.sample(rest, 5)
            I, J = torch.tensor(sel[:2], device=dev), torch.tensor(sel[2:], device=dev)
            t0 = time.time()
            post = Posterior(encoders, refs[None])
            pool = candidates(post, rng, n_pool)
            for s in pool: s["dynamic_range"] = "DR100"
            Af = pack(critic.features(refs), 1)
            s0 = rank(critic, gen.model, Af, gen.R[I], gen.S[I], pool)
            top = [pool[i] for i in np.argsort(s0)[:8]]
            ex = zoom(top, rng, 100)
            for s in ex: s["dynamic_range"] = "DR100"
            s1 = rank(critic, gen.model, Af, gen.R[I], gen.S[I], ex) if ex else np.array([])
            secs = time.time() - t0
            vecs = recipe_tensor([r["s"]] + pool + ex)
            imgs = render_proxy(gen.model, gen.R[J], gen.S[J], vecs)
            y = lit_delta(imgs[:1].expand(len(vecs) - 1, -1, -1, -1, -1), imgs[1:]).mean(1).cpu().numpy()
            ypool = y[:len(pool)]
            order = np.argsort(s0)
            top5 = order[:5]
            imgs5 = imgs[1:][top5]
            d5 = torch.stack([lit_delta(imgs5[i:i + 1].expand(5, -1, -1, -1, -1), imgs5).mean(1).sum() for i in range(5)]).cpu().numpy()
            rows.append({"top1": ypool[0], "critic": ypool[order[0]], "medoid5": ypool[top5[int(np.argmin(d5))]], "oracle": ypool.min(), "mean": ypool.mean(),
                         "zoomed": y[int(np.argmin(np.concatenate([s0, s1])))], "spearman": spearman(s0, ypool), "secs": secs,
                         "mono": r["s"]["film"] in MONO, "film_in_pool": any(s["film"] == r["s"]["film"] for s in pool),
                         "picked_film": pool[order[0]]["film"] == r["s"]["film"], "top1_film": pool[0]["film"] == r["s"]["film"]})
    k = lambda n: np.array([x[n] for x in rows], float)
    print(f"{len(rows)} held cases, truth = lit ΔE proxy against proxy on 3 other held scenes; ranking {k('secs').mean():.1f} s per case")
    print(f"  encoder top-1 {k('top1').mean():.2f} | critic pick {k('critic').mean():.2f} | medoid of top 5 {k('medoid5').mean():.2f} | with zoom {k('zoomed').mean():.2f} | "
          f"best in pool {k('oracle').mean():.2f} | pool mean {k('mean').mean():.2f} | spearman in pool {k('spearman').mean():+.3f}")
    d = k("critic") - k("top1")
    print(f"  critic - top-1 {d.mean():+.2f} ± {d.std(ddof=1) / np.sqrt(len(d)):.2f}, critic better on {(d < 0).sum()} of {len(d)}; "
          f"film right: top-1 {k('top1_film').mean():.2f}, critic {k('picked_film').mean():.2f}, film in pool {k('film_in_pool').mean():.2f}")
    d = k("medoid5") - k("top1")
    print(f"  medoid - top-1 {d.mean():+.2f} ± {d.std(ddof=1) / np.sqrt(len(d)):.2f}; zoom - top-1 {(k('zoomed') - k('top1')).mean():+.2f}")


if __name__ == "__main__":
    {"train": train, "check": check, "predict": predict, "heldcases": heldcases, "labels": labels_check}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
