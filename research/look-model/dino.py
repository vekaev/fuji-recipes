# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "tifffile", "torch", "scikit-image", "timm", "safetensors"]
# ///
"""Recipe encoder on frozen DINOv2 features: knowing what a thing is (skin, sky, foliage) should separate colour cast and
tone from scene content. Same outputs, loss, targets and decode as encoder.Encoder, so the answer means the same thing.

uv run research/look-model/dino.py train [--minutes 40] [--proxy proxy.pt] [--batch 24] [--seed n] [--spread] [--steps N] [--mid] [--degrade] [--wide] [--pool synth-recipes-prior.json] [--extra <folder of public photos>] [--out dino1.pt]
uv run research/look-model/dino.py predict --model dino1.pt[,more.pt] [--cnn encoder.pt,...] <case dir>   (the recipe JSON on the last line)

Half the steps are camera renders, half are looks made by the proxy, as encoder.py --proxy. The checkpoint holds the
backbone too (with its position embedding resized), so predict reads the case folder and that one file, no network.
"""
import json, os, sys, time, random
import numpy as np
import timm
import torch, torch.nn as nn, torch.nn.functional as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DATA, WBS
import encoder as enc
from encoder import HEADS, REG, arg, rgb_to_lab, histograms

ARCH = "vit_small_patch14_dinov2.lvd142m"
SIZE = (154, 224)   # 11 x 16 patches of 14 px
PATCH = 14
LR = 3e-4           # a transformer head: encoder.py's 1e-3 is for its CNN
WARMUP = 200


def near_neutral_cast(lab):
    """Each photo's cast: mean a, b of its near-neutral pixels in shadows, mids and highlights (B, 6), scaled."""
    L, a, b = lab[:, 0], lab[:, 1], lab[:, 2]
    near = torch.sigmoid((15 - torch.sqrt(a * a + b * b + 1e-6)) / 3)
    bands = [torch.sigmoid((40 - L) / 5), torch.sigmoid((L - 30) / 5) * torch.sigmoid((70 - L) / 5), torch.sigmoid((L - 60) / 5)]
    out = []
    for w in bands:
        w = w * near
        n = w.sum((1, 2)) + 1e-3
        out += [(a * w).sum((1, 2)) / n / 20, (b * w).sum((1, 2)) / n / 20]
    return torch.stack(out, 1)


def degrade(imgs):
    """Examples as they arrive in real life, per photo: a looser crop, softened by resizing, text or a banner on top."""
    B, N, H, W, _ = imgs.shape
    x = imgs.reshape(B * N, H, W, 3).permute(0, 3, 1, 2)
    out = []
    for im in x:
        im = im[None]
        s = random.uniform(0.55, 1.0); ar = random.uniform(0.8, 1.25)
        ch, cw = min(H, max(16, int(H * s ** 0.5 * ar))), min(W, max(16, int(W * s ** 0.5 / ar)))
        y0, x0 = random.randint(0, H - ch), random.randint(0, W - cw)
        im = F.interpolate(im[:, :, y0:y0 + ch, x0:x0 + cw], (H, W), mode="bilinear", align_corners=False)
        if random.random() < 0.5:
            f = random.uniform(0.4, 0.9)
            small = F.interpolate(im, size=(max(8, int(H * f)), max(8, int(W * f))), mode="bilinear", align_corners=False, antialias=False)
            im = F.interpolate(small, (H, W), mode="bilinear", align_corners=False)
        if random.random() < 0.25:
            im = im.clone()
            for _ in range(random.randint(1, 3)):
                rh, rw = random.randint(3, 14), random.randint(10, 70)
                ry, rx = random.randint(0, H - rh), random.randint(0, W - rw)
                im[:, :, ry:ry + rh, rx:rx + rw] = random.choice([0.0, 1.0])
        out.append(im)
    return torch.cat(out).permute(0, 2, 3, 1).reshape(B, N, H, W, 3)


def load_model(name, dev):
    state = torch.load(f"{DATA}/models/{name}", map_location=dev)
    m = Dino(spread="set.0.weight" in state, mid="midp.0.weight" in state).to(dev)
    m.load_state_dict(state); m.eval()
    return m


class Dino(nn.Module):
    """Frozen ViT -> per patch: its token and its mean Lab -> 2 transformer layers -> pooled over patches, with the Lab
    histograms -> averaged over the 2-3 photos -> Encoder's heads."""
    def __init__(self, pretrained=False, d=192, keep=128, spread=False, mid=False):
        super().__init__()
        self.spread = spread
        self.mid = mid
        # The last layer is trained to ignore colour and tone. Middle layers' token statistics keep more of them (AdaIN style).
        if mid: self.midp = nn.Sequential(nn.Linear(2 * 3 * 384, 256), nn.SiLU())
        # Keep how the photos differ: Auto WB leaves about the same small cast on every photo, a fixed mode or Kelvin
        # follows each scene's light. A plain mean over the photos erases that.
        if spread: self.set = nn.Sequential(nn.Linear(2 * (384 + 6), 384), nn.SiLU())
        self.backbone = timm.create_model(ARCH, pretrained=pretrained, img_size=SIZE, num_classes=0)
        self.backbone.eval()
        for p in self.backbone.parameters(): p.requires_grad_(False)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406])[None, :, None, None], persistent=False)
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225])[None, :, None, None], persistent=False)
        self.register_buffer("lab_scale", torch.tensor([100.0, 128.0, 128.0]), persistent=False)
        self.token = nn.Linear(self.backbone.embed_dim, keep)
        self.join = nn.Linear(keep + 3, d)
        layer = nn.TransformerEncoderLayer(d, 4, 2 * d, dropout=0.0, activation="gelu", batch_first=True, norm_first=True)
        self.blocks = nn.TransformerEncoder(layer, 2, norm=nn.LayerNorm(d), enable_nested_tensor=False)
        self.hist = nn.Sequential(nn.Linear(3 * 3 * 16, 256), nn.SiLU())
        self.mix = nn.Sequential(nn.Linear(2 * d + 256 + (256 if mid else 0), 384), nn.SiLU(), nn.Linear(384, 384), nn.SiLU())
        self.heads = nn.ModuleDict({k: nn.Linear(384, n) for k, n in HEADS.items()})
        self.reg = nn.Linear(384, len(REG))
        self.shift = nn.Linear(384, 2 * len(WBS))

    def head_parameters(self):
        return [p for p in self.parameters() if p.requires_grad]

    def embed(self, imgs):
        """imgs (B, N, H, W, 3) sRGB 0..1 -> (B, 384)."""
        B, N = imgs.shape[:2]
        x = imgs.reshape(B * N, *imgs.shape[2:]).permute(0, 3, 1, 2).clamp(0, 1)
        h = self.hist(histograms(rgb_to_lab(x)))
        up = F.interpolate(x, SIZE, mode="bilinear", align_corners=False)
        with torch.no_grad():
            norm = (up - self.mean) / self.std
            t = self.backbone.forward_features(norm)[:, self.backbone.num_prefix_tokens:]
            if self.mid:
                layers = self.backbone.get_intermediate_layers(norm, n=[2, 5, 8], reshape=False, norm=False)
                stats = torch.cat([torch.cat([l.mean(1), l.std(1)], 1) for l in layers], 1)
            lab = F.avg_pool2d(rgb_to_lab(up), PATCH).flatten(2).transpose(1, 2) / self.lab_scale
        p = self.blocks(self.join(torch.cat([self.token(t), lab], -1)))
        f = torch.cat([p.mean(1), p.amax(1)], 1)
        if self.mid: h = torch.cat([h, self.midp(stats)], 1)
        e = self.mix(torch.cat([f, h], 1))
        if not self.spread: return e.reshape(B, N, -1).mean(1)
        z = torch.cat([e, near_neutral_cast(rgb_to_lab(x))], 1).reshape(B, N, -1)
        return self.set(torch.cat([z.mean(1), z.std(1, unbiased=False)], 1))

    read = enc.Encoder.read
    forward = enc.Encoder.forward


def load_groups():
    """real_groups, again if a manifest's last line is half written by a render going on right now."""
    for attempt in range(5):
        try:
            return enc.real_groups()
        except json.JSONDecodeError:
            print("a manifest is being written: reading again", flush=True); time.sleep(5)
    return enc.real_groups()


def train():
    seed = int(arg("--seed", 0)); random.seed(seed); torch.manual_seed(seed); np.random.seed(seed)
    dev = enc.dev
    groups = load_groups()
    print(f"{len(groups)} recipes to train on, {sum(len(g[1]) for g in groups)} renders", flush=True)
    import synth
    gen = synth.Generator(f"{DATA}/models/{arg('--proxy', 'proxy.pt')}", dev, augment=True, pool=arg("--pool", "synth-recipes.json"), wide="--wide" in sys.argv, extra=arg("--extra"))
    for p in gen.model.parameters(): p.requires_grad_(False)
    model = Dino(pretrained=True, spread="--spread" in sys.argv, mid="--mid" in sys.argv).to(dev)
    params = model.head_parameters()
    print(f"head {sum(p.numel() for p in params) / 1e6:.2f} M parameters, backbone frozen", flush=True)
    opt = torch.optim.AdamW(params, LR, weight_decay=1e-4)
    n = int(arg("--batch", 24))
    minutes = float(arg("--minutes", 40)); t0 = time.time(); end = t0 + 60 * minutes; step = 0
    steps = int(arg("--steps", 0))      # a fixed count, so runs sharing the GPU stay comparable
    out = f"{DATA}/models/{arg('--out', 'dino1.pt')}"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    avg = None
    while (step < steps) if steps else (time.time() < end):
        frac = step / steps if steps else (time.time() - t0) / (60 * minutes)
        lr = LR * 0.5 * (1 + np.cos(np.pi * min(1, frac))) * min(1, (step + 1) / WARMUP)
        for g in opt.param_groups: g["lr"] = lr
        k = random.choice([2, 3])
        imgs, cls, reg, mask = gen.batch(n, k) if step % 2 == 1 else enc.batch_real(groups, n, k)
        if "--degrade" in sys.argv: imgs = degrade(imgs)
        logits, r, _ = model(imgs, wb=cls["wb"])
        loss = enc.loss_fn((logits, r), cls, reg, mask)
        opt.zero_grad(); loss.backward()
        nn.utils.clip_grad_norm_(params, 5.0)
        opt.step(); step += 1
        avg = loss.item() if avg is None else 0.98 * avg + 0.02 * loss.item()
        if step % 50 == 0 and step <= 200 or step % 500 == 0:
            print(f"step {step} loss {avg:.3f} ({(time.time() - t0) / 60:.1f} min, {(time.time() - t0) / step:.3f} s/step)", flush=True)
        if step % 1000 == 0:
            torch.save(model.state_dict(), out)
    torch.save(model.state_dict(), out)
    print(f"saved {out} after {step} steps in {(time.time() - t0) / 60:.1f} min", flush=True)


def predict():
    """--model a.pt,b.pt, and optionally --cnn c.pt,d.pt: several encoders vote (predict.answer)."""
    import predict as predict_mod
    case = sys.argv[-1]
    models = []
    for name in arg("--model", "dino1.pt").split(","):
        models.append(load_model(name, enc.dev))
    if arg("--cnn"): models += predict_mod.load_models(arg("--cnn"))
    refs = torch.tensor(predict_mod.load_refs(case))[None].to(enc.dev)
    probs, reg = predict_mod.answer(models, refs)
    print(json.dumps(enc.decode(probs, reg[0].cpu().numpy())))


if __name__ == "__main__":
    {"train": train, "predict": predict}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
