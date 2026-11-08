"""Three deliberately different answers per case, for a picker (council round 6): the model's first guess, its
second film, its second WB mode (with that mode's own shift), and its third film. Then: how often does one of three
sit close to the truth, against the first guess alone?

  dino-env python pick3.py cands <set> --model r9-xlong0.pt[,more.pt] [--out pick3-<set>.json]
  dino-env python pick3.py score <set> [--cands pick3-<set>.json]      (the camera; take cam_lock first)

Set: wild2 (dev) or val2. Case folders (refs) come from score2.py's packages-<set>. Texture is copied from the truth,
as score2 does. Writes <DATA>/pick3-<set>-scores.json with each case's lit ΔE per candidate.
"""
import json, os, sys, glob, subprocess, tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.expanduser("~/Library/Caches/FujiRecipes/look-model")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FUJI = os.path.join(REPO, ".build/debug/fuji")
TEXTURE = ("grain_roughness", "grain_size", "sharpness", "high_iso_nr")
SCHEMES = {"first guess": ["top"], "film2": ["top", "film2"], "top+film2+wb2": ["top", "film2", "wb2"],
           "top+film2+film3": ["top", "film2", "film3"]}
LIT = 10.0


def arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d


def cases(which):
    return json.load(open(f"{DATA}/cases-{which}.json"))


def cands():
    import torch
    import common, dino, encoder as enc
    from common import FILMS, WBS
    import predict as P
    which = sys.argv[2]
    dev = P.dev
    models = [dino.load_model(n, dev) for n in arg("--model", "r9-xlong0.pt").split(",")]
    out = {}
    for c in cases(which):
        d = f"{DATA}/packages-{which}/{c['id']}"
        if not glob.glob(f"{d}/refs/*.jpg"): sys.exit(f"no case folder for {c['id']}: run score2.py {which} --packages first")
        refs = torch.tensor(P.load_refs(d))[None].to(dev)
        with torch.no_grad():
            es = [(m, m.embed(refs)) for m in models]
            probs = {k: torch.stack([torch.softmax(m.heads[k](e), -1) for m, e in es]).mean(0) for k in enc.HEADS}
            r = torch.stack([m.reg(e) for m, e in es]).mean(0)
            shifts = torch.stack([m.shift(e) for m, e in es]).mean(0).reshape(-1, len(WBS), 2)
        films = probs["film"][0].argsort(descending=True).tolist()
        wbs = probs["wb"][0].argsort(descending=True).tolist()

        def one(film, wb):
            p = {k: v[0].cpu().clone() for k, v in probs.items()}
            p["film"] = torch.zeros_like(p["film"]); p["film"][film] = 1
            p["wb"] = torch.zeros_like(p["wb"]); p["wb"][wb] = 1
            reg = models[0].read(r, r, shifts, torch.tensor([wb], device=r.device))
            return enc.decode(p, reg[0].cpu().numpy())

        out[c["id"]] = {"top": one(films[0], wbs[0]), "film2": one(films[1], wbs[0]), "film3": one(films[2], wbs[0]),
                        "wb2": one(films[0], wbs[1]),
                        "p_film": [[FILMS[i], round(float(probs["film"][0][i]), 3)] for i in films[:3]],
                        "p_wb": [[WBS[i], round(float(probs["wb"][0][i]), 3)] for i in wbs[:2]]}
        print(c["id"], out[c["id"]]["p_film"], out[c["id"]]["p_wb"], flush=True)
    path = f"{DATA}/{arg('--out', f'pick3-{which}.json')}"
    json.dump({"model": arg("--model", "r9-xlong0.pt"), "cases": out}, open(path, "w"), indent=1)
    print("wrote", path)


def lab(path):
    from PIL import Image
    from skimage.color import rgb2lab
    im = Image.open(path).convert("RGB")
    if im.size == (640, 480): im = im.crop((0, 28, 640, 452))
    im = im.resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    return rgb2lab(np.asarray(im, dtype=np.float64) / 255.0)


def lit_delta(a, b):
    from skimage.color import deltaE_ciede2000
    A, B = lab(a), lab(b)
    h, w = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1])
    A, B = A[:h, :w], B[:h, :w]
    d = deltaE_ciede2000(A, B)
    lit = np.maximum(A[..., 0], B[..., 0]) >= LIT
    return float((d[lit] if lit.any() else d).mean())


def render(jobs, cache):
    with tempfile.TemporaryDirectory() as t:
        jp, mp = os.path.join(t, "jobs.jsonl"), os.path.join(t, "manifest.jsonl")
        with open(jp, "w") as f:
            for raf, s in jobs: f.write(json.dumps({"raf": raf, "settings": s}) + "\n")
        r = subprocess.run([FUJI, "render-batch", jp, "--cache", cache, "--manifest", mp], capture_output=True, text=True)
        if r.returncode != 0: sys.exit("render-batch failed: " + (r.stdout + r.stderr).strip()[-400:])
        got = {json.loads(l)["line"]: json.loads(l)["jpeg"] for l in open(mp)}
        return [got.get(i) for i in range(len(jobs))]


def central():
    return json.load(open(os.path.expanduser("~/Library/Caches/FujiRecipes/look-code/central-recipe.json")))


def score():
    which = sys.argv[2]
    C = json.load(open(f"{DATA}/{arg('--cands', f'pick3-{which}.json')}"))["cases"]
    names = ["top", "film2", "film3", "wb2", "central"]
    jobs, keys = [], []
    for c in cases(which):
        for raf in c["evals"]:
            jobs.append((raf, c["recipe"])); keys.append((c["id"], raf, "truth"))
            for n in names:
                s = dict(central() if n == "central" else C[c["id"]][n])
                for k in TEXTURE: s[k] = c["recipe"].get(k, s.get(k))
                jobs.append((raf, s)); keys.append((c["id"], raf, n))
    paths = dict(zip(keys, render(jobs, f"{DATA}/eval-renders")))
    rows = {}
    for c in cases(which):
        per = {n: [] for n in names}
        for raf in c["evals"]:
            t = paths[(c["id"], raf, "truth")]
            for n in names:
                f = paths[(c["id"], raf, n)]
                per[n].append(lit_delta(t, f) if t and f else 99.0)
        rows[c["id"]] = {"mono": c["recipe"].get("color") is None, "per": per,
                         "paths": {raf: {n: paths[(c["id"], raf, n)] for n in names + ["truth"]} for raf in c["evals"]},
                         "dE": {n: round(float(np.mean(v)), 2) for n, v in per.items()}}
    json.dump(rows, open(f"{DATA}/pick3-{which}-scores.json", "w"), indent=1)
    clean = set(json.load(open(f"{DATA}/wild2-clean.json"))) if which == "wild2" else set(rows)
    for label, ids in (("all", list(rows)), ("clean", [i for i in rows if i in clean]),
                       ("clean colour", [i for i in rows if i in clean and not rows[i]["mono"]])):
        print(f"{which} {label} ({len(ids)} cases): mean lit ΔE of the best of the set; share with best ≤ 3.2 / ≤ 5.9")
        for s, ns in list(SCHEMES.items()) + [("central", ["central"])]:
            best = [min(rows[i]["dE"][n] for n in ns) for i in ids]
            print(f"  {s:18s} {np.mean(best):5.2f}   {np.mean([b <= 3.2 for b in best]):4.0%} / {np.mean([b <= 5.9 for b in best]):4.0%}")


if __name__ == "__main__":
    {"cands": cands, "score": score}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
