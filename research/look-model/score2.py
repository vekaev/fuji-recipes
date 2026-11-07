# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "scikit-image"]
# ///
"""Benchmark v2's referee (after the council review of 2026-11-05). score.py stays as it was, so old runs stay comparable.

  uv run research/look-model/score2.py <set> --predict "<command>" --label name
  uv run research/look-model/score2.py <set> --predictions preds.json --label name

Sets are case files: val (the old cases), val2 (new sessions, spread by light and hue), wild (strangers' photos as
examples), test2 (milestones only; orchestrator only). Case folders and the contract are score.py's.

What changed from score.py:
- Lit pixels: the mean counts only pixels with L >= 10 in either render. On the old val scenes 44% of pixels are near
  black, where two very different recipes differ by about 2 (lit 9.9, all 6.6), so plain means flatter any method.
- match3 / match5: worst scene's lit mean <= 3 / <= 5. Neither is calibrated yet; the owner's blind A/B will set it.
- Texture is still copied from the truth; `grain` etc. are judged separately later.
Prints: "lit 5.1 p90 9.0 match3 .. match5 .. all 3.4 film .. | colour .. | mono .. | real .. | random .. | label"
"""
import json, os, shutil, subprocess, sys, tempfile, time, hashlib
import numpy as np
from PIL import Image
from skimage.color import rgb2lab, deltaE_ciede2000

DATA = os.path.expanduser("~/Library/Caches/FujiRecipes/look-model")
HOLD = os.path.expanduser("~/Library/Caches/FujiRecipes/look-holdout")
WILD = os.path.expanduser("~/Library/Caches/FujiRecipes/look-wild")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FUJI = os.path.join(REPO, ".build/debug/fuji")
TEXTURE = ("grain_roughness", "grain_size", "sharpness", "high_iso_nr")
SETS = {"val": (DATA, "cases-val.json"), "val2": (DATA, "cases-val2.json"), "wild": (DATA, "cases-wild.json"), "wild2": (DATA, "cases-wild2.json"), "test2": (HOLD, "cases-test2.json"), "wild3": (HOLD, "cases-wild3.json")}
LIT = 10.0


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def lab(path):
    im = Image.open(path).convert("RGB")
    if im.size == (640, 480): im = im.crop((0, 28, 640, 452))     # the camera's preview: letterboxed
    im = im.resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    return rgb2lab(np.asarray(im, dtype=np.float64) / 255.0)


def delta(a, b):
    A, B = lab(a), lab(b)
    h, w = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1])
    A, B = A[:h, :w], B[:h, :w]
    d = deltaE_ciede2000(A, B)
    lit = np.maximum(A[..., 0], B[..., 0]) >= LIT
    dl = d[lit] if lit.any() else d
    return {"all": float(d.mean()), "lit": float(dl.mean()), "p90": float(np.percentile(dl, 90)), "share": float(lit.mean())}


def render(jobs, cache):
    with tempfile.TemporaryDirectory() as t:
        jp, mp = os.path.join(t, "jobs.jsonl"), os.path.join(t, "manifest.jsonl")
        with open(jp, "w") as f:
            for raf, s in jobs: f.write(json.dumps({"raf": raf, "settings": s}) + "\n")
        r = subprocess.run([FUJI, "render-batch", jp, "--cache", cache, "--manifest", mp], capture_output=True, text=True)
        if r.returncode != 0: sys.exit("render-batch failed: " + (r.stdout + r.stderr).strip()[-400:])
        out = {json.loads(l)["line"]: json.loads(l)["jpeg"] for l in open(mp)}
        return [out.get(i) for i in range(len(jobs))]


def package(c, base, cache, prefix):
    """The case folder a method sees. Refs are the camera's renders of the hidden recipe, or ready files (wild)."""
    d = os.path.join(base, prefix, c["id"])
    if os.path.exists(os.path.join(d, "inputs.json")): return d
    os.makedirs(os.path.join(d, "refs"), exist_ok=True)
    salt_file = os.path.join(base, ".salt")
    if not os.path.exists(salt_file): open(salt_file, "w").write(os.urandom(16).hex())
    salt = open(salt_file).read()
    paths = c.get("ref_files") or render([(raf, c["recipe"]) for raf in c["refs"]], cache)
    for i, p in enumerate(paths):
        if not p: sys.exit(f"reference render failed for {c['id']}")
        name = hashlib.sha256(f"{salt}{c['id']}{i}".encode()).hexdigest()[:12]
        Image.open(p).convert("RGB").save(os.path.join(d, "refs", name + ".jpg"), quality=92)    # no EXIF
    json.dump({"inputs": c["inputs"]}, open(os.path.join(d, "inputs.json"), "w"))
    return d


def predict(cmd, d):
    with tempfile.TemporaryDirectory() as t:
        w = os.path.join(t, "case"); shutil.copytree(d, w)
        r = subprocess.run(cmd + " " + json.dumps(w), shell=True, capture_output=True, text=True, timeout=900)
        lines = [l for l in r.stdout.strip().splitlines() if l.strip().startswith("{")]
        if r.returncode != 0 or not lines:
            print(f"  predictor failed on {os.path.basename(d)}: {(r.stderr or r.stdout).strip()[-300:]}", file=sys.stderr)
            return None
        return json.loads(lines[-1])


def main():
    which = sys.argv[1]
    if which not in SETS: sys.exit("set: " + ", ".join(SETS))
    base, name = SETS[which]
    cases = json.load(open(os.path.join(base, name)))
    cache = f"{base}/eval-renders"
    label = arg("--label", "unnamed")
    prefix = "packages" if which == "val" else f"packages-{which}"
    if "--packages" in sys.argv:
        for c in cases: package(c, base, cache, prefix)
        print(f"{len(cases)} case folders in {base}/{prefix}"); return
    if arg("--predictions"):
        if which in ("test2", "wild3"): sys.exit(which + " takes --predict only")
        preds = json.load(open(arg("--predictions")))
    else:
        cmd = arg("--predict") or sys.exit("--predict <command> or --predictions <file>")
        preds = {c["id"]: predict(cmd, package(c, base, cache, prefix)) for c in cases}
    jobs = []
    for c in cases:
        f = dict(preds.get(c["id"]) or c["recipe"] | {"film": "__none__"})
        for k in TEXTURE: f[k] = c["recipe"].get(k, f.get(k))
        preds[c["id"]] = f
        if f["film"] == "__none__": continue
        for raf in c["evals"]: jobs += [(raf, c["recipe"]), (raf, f)]
    paths = render(jobs, cache); it = iter(paths); rows = []
    for c in cases:
        failed = preds[c["id"]].get("film") == "__none__"
        ds = []
        for raf in c["evals"]:
            if failed: ds.append({"all": 99.0, "lit": 99.0, "p90": 99.0, "share": 1.0}); continue
            t, f = next(it), next(it)
            ds.append(delta(t, f) if t and f else {"all": 99.0, "lit": 99.0, "p90": 99.0, "share": 1.0})
        rows.append({"id": c["id"], "source": c["source"].split(":")[0], "mono": c["recipe"].get("color") is None,
                     "dE": round(float(np.mean([d["lit"] for d in ds])), 2), "all": round(float(np.mean([d["all"] for d in ds])), 2),
                     "worst": round(max(d["lit"] for d in ds), 2), "p90": round(float(np.mean([d["p90"] for d in ds])), 2),
                     "match3": max(d["lit"] for d in ds) <= 3, "match5": max(d["lit"] for d in ds) <= 5,
                     "per": {os.path.basename(r): round(d["lit"], 2) for r, d in zip(c["evals"], ds)},
                     "film": preds[c["id"]].get("film") == c["recipe"]["film"]})

    def part(rs):
        if not rs: return "-"
        return f"lit {np.mean([r['dE'] for r in rs]):.2f} m3 {sum(r['match3'] for r in rs)} m5 {sum(r['match5'] for r in rs)}/{len(rs)}"
    line = (f"lit {np.mean([r['dE'] for r in rows]):.2f} p90 {np.mean([r['p90'] for r in rows]):.2f} match3 {sum(r['match3'] for r in rows)} match5 {sum(r['match5'] for r in rows)} of {len(rows)} "
            f"all {np.mean([r['all'] for r in rows]):.2f} film {np.mean([r['film'] for r in rows]):.2f}"
            f" | colour {part([r for r in rows if not r['mono']])} | mono {part([r for r in rows if r['mono']])}"
            f" | real {part([r for r in rows if r['source'] != 'random'])} | random {part([r for r in rows if r['source'] == 'random'])} | {which} {label}")
    print(line)
    rec = {"time": time.strftime("%Y-%m-%d %H:%M"), "set": which, "label": label, "line": line}
    if which not in ("test2", "wild3") or "--cases" in sys.argv: rec["cases"] = rows     # --cases: held-back sets after the final check, for reporting only
    with open(f"{base}/scores2.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")


main()
