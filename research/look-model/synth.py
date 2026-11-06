"""Synthetic training looks from the camera proxy: random recipes rendered on train scenes (encoder.py --proxy)."""
import json, os, random, sys
import numpy as np
import torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DATA
import proxy as proxy_mod
import recipes as recipe_mod
from encoder import targets, HEADS


class Generator:
    def __init__(self, model_path, dev, augment=True, pool="synth-recipes.json", wide=False):
        self.dev = dev
        self.augment = augment
        self.wide = wide       # more colourful scenes, and all scenes for DR200/400 recipes half the time
        self.model = proxy_mod.Proxy().to(dev)
        self.model.load_state_dict(torch.load(model_path, map_location=dev)); self.model.eval()
        scenes = [s for s in json.load(open(f"{DATA}/scenes.json")) if s["role"] == "train" and not common.bad_scene(s["raf"])]
        self.scenes = scenes
        self.R = torch.tensor(np.stack([common.load_raw(s["raf"]) for s in scenes])).to(dev)
        self.S = torch.tensor(np.stack([common.scene_vec(common.load_raw(s["raf"]), common.raf_meta(s["raf"])) for s in scenes])).to(dev)
        self.dr400 = [i for i, s in enumerate(scenes) if s["dr"] >= 400]
        # A frozen pool made by jobs.py pool: none within 4 steps of a val or test recipe.
        self.pool = json.load(open(f"{DATA}/{pool}"))
        self.rng = random.Random(12345)

    def recipe(self):
        return self.rng.choice(self.pool)

    def scene_batch(self, I):
        """The raw scenes and their facts, changed a little so the encoder can't memorise them: exposure, mirror.
        No change of the light's colour: the scene facts (as-shot white balance) wouldn't follow, so Auto looks would
        get a cast the camera would have taken out, under a label that says there is none."""
        raw, sc = self.R[I], self.S[I]
        if not self.augment: return raw, sc
        n = len(I)
        ev = torch.randn(n, device=self.dev) * 0.4
        raw = (raw * (2 ** ev)[:, None, None, None]).clamp(0, 1)
        if self.wide:      # the owner's scenes are muted: colourfulness around each pixel's luma, so high chroma isn't read as a film
            f = torch.exp(torch.empty(n, device=self.dev).uniform_(np.log(0.7), np.log(2.5)))[:, None, None, None]
            y = (raw * torch.tensor([0.2126, 0.7152, 0.0722], device=self.dev)).sum(-1, keepdim=True)
            raw = (y + f * (raw - y)).clamp(0, 1)
        flip = torch.rand(n, device=self.dev) < 0.5
        raw = torch.where(flip[:, None, None, None], raw.flip(2), raw)
        sc = sc.clone()
        sc[:, :6] += ev[:, None] / 8     # the luminance percentiles
        sc[:, 8] += ev / 8               # the mean
        return raw, sc

    @torch.no_grad()
    def batch(self, n, k):
        recs = [self.recipe() for _ in range(n)]
        idx, rv = [], []
        for i, s in enumerate(recs):
            if self.wide and s["dynamic_range"] != "DR100" and self.rng.random() < 0.5:
                # On a DR100 shot the camera renders DR200/400 at DR100, so that is what the label says.
                s = recs[i] = common.finish(dict(s, dynamic_range="DR100"))
            pool = self.dr400 if s["dynamic_range"] != "DR100" else range(len(self.scenes))
            idx.append(self.rng.sample(list(pool), k)); rv.append(common.recipe_vec(s))
        I = torch.tensor(idx, device=self.dev).reshape(-1)
        X = torch.tensor(np.stack(rv), device=self.dev).repeat_interleave(k, 0)
        raw, sc = self.scene_batch(I)
        imgs = self.model(raw, X, sc).reshape(n, k, common.H, common.W, 3)
        cls, reg, mask = {h: [] for h in HEADS}, [], []
        for s in recs:
            c, r, m = targets(s)
            for h in HEADS: cls[h].append(c[h])
            reg.append(r); mask.append(m)
        return (imgs, {h: torch.tensor(cls[h], device=self.dev) for h in HEADS},
                torch.tensor(np.stack(reg), device=self.dev), torch.tensor(np.stack(mask), device=self.dev))
