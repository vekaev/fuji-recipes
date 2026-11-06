"""Real recipes as plain settings, for a training prior (orchestrator only: reads val / test recipes to stay away from them).
python3 -I prior.py   -> <data>/real-recipes.json and synth-recipes-prior.json

Published settings from a public collection plus the owner's train pool; anything within 4 steps of a val or test recipe
is dropped. Only numbers are kept, locally. The pool: half small changes of real recipes, 35% drawn setting by setting from
their marginals (smoothed, film-conditional color and clarity, R and B shift as a pair), 15% uniform, so extremes still appear.
"""
import base64, collections, json, os, random, re, subprocess, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recipes as R
from recipes import DATA, HOLD
REPO = "adrianzzk/fujifilm-recipes"
NEAR = 4


def gh(path):
    return subprocess.run(["gh", "api", path], capture_output=True, text=True).stdout


FILM = [("nostalgic", "Nostalgic Neg."), ("classic neg", "Classic Neg."), ("classic chrome", "Classic Chrome"), ("reala", "Reala Ace"), ("bleach", "Eterna Bleach Bypass"),
        ("eterna", "Eterna"), ("pro neg. hi", "Pro Neg. Hi"), ("pro neg hi", "Pro Neg. Hi"), ("pro neg. std", "Pro Neg. Std"), ("pro neg std", "Pro Neg. Std"), ("velvia", "Velvia"), ("astia", "Astia"), ("provia", "Provia"), ("sepia", "Sepia")]
def film(v):
    v = v.lower()
    for k, f in FILM:
        if k in v: return f
    base = "Acros" if "acros" in v else "Monochrome" if "mono" in v else None
    if not base: return None
    m = re.search(r"\+\s*(ye|r|g)\b|[+ ](yellow|red|green)", v)
    return base + ("+" + {"ye": "Ye", "yellow": "Ye", "r": "R", "red": "R", "g": "G", "green": "G"}[(m.group(1) or m.group(2))] if m else "")


def num(v, default=0.0):
    m = re.search(r"[-+−]?\d+(\.\d+)?", v.replace("−", "-"))
    return float(m.group()) if m else default


def eff(v):
    v = v.lower()
    return "Strong" if "strong" in v else "Weak" if "weak" in v else "Off"


def wb(v):
    low = v.lower()
    r = re.search(r"r\s*([-+−]?\d+)", low); b = re.search(r"b\s*([-+−]?\d+)", low)
    red = int(r.group(1).replace("−", "-")) if r else 0; blue = int(b.group(1).replace("−", "-")) if b else 0
    k = re.search(r"(\d{4,5})\s*k", low)
    if k: return "Kelvin", int(k.group(1)), red, blue
    for key, name in (("white priority", "Auto White Priority"), ("ambience", "Auto Ambience Priority"), ("ambiance", "Auto Ambience Priority"), ("auto", "Auto"), ("daylight", "Daylight"), ("fine", "Daylight"), ("shade", "Shade"),
                      ("fluorescent 1", "Fluorescent 1"), ("fluorescent 2", "Fluorescent 2"), ("fluorescent 3", "Fluorescent 3"), ("incandescent", "Incandescent"), ("underwater", "Underwater")):
        if key in low: return name, None, red, blue
    return None


def parse(md):
    row = dict(re.findall(r"^\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$", md, re.M))
    f = film(row.get("胶片模拟", "")); w = wb(row.get("白平衡", ""))
    if not f or not w: return None
    dr = row.get("动态范围", "")
    s = {"film": f, "wb": w[0], "wb_kelvin": w[1], "wb_red": max(-9, min(9, w[2])), "wb_blue": max(-9, min(9, w[3])),
         "dynamic_range": "DR400" if "400" in dr else "DR200" if "200" in dr else "DR100",
         "highlight": max(-2.0, min(4.0, num(row.get("高光色调", "0")))), "shadow": max(-2.0, min(4.0, num(row.get("阴影色调", "0")))),
         "color": int(num(row.get("色彩", "0"))), "clarity": int(num(row.get("清晰度", "0"))), "sharpness": int(num(row.get("锐度", "0"))), "high_iso_nr": int(num(row.get("高感降噪", "0"))),
         "color_chrome": eff(row.get("色彩效果", "Off")), "color_chrome_fx_blue": eff(row.get("色彩效果蓝", "Off")), "grain_roughness": "Off", "grain_size": "Off",
         "mono_warm_cool": 0, "mono_magenta_green": 0, "d_range_priority": "Off"}
    s["clarity"] = max(-5, min(5, s["clarity"])); s["color"] = max(-4, min(4, s["color"]))
    return R.finish(s)


def main():
    tree = json.loads(gh(f"repos/{REPO}/git/trees/HEAD?recursive=1"))["tree"]
    paths = [t["path"] for t in tree if t["type"] == "blob" and t["path"].endswith(".md") and "/" in t["path"]]
    real = []
    wild2 = set(json.load(open(f"{DATA}/wild2-paths.json"))) if os.path.exists(f"{DATA}/wild2-paths.json") else set()
    if os.path.exists(f"{HOLD}/wild3-paths.json"): wild2 |= set(json.load(open(f"{HOLD}/wild3-paths.json")))
    for p in paths:
        if p in wild2: continue
        d = json.loads(gh(f"repos/{REPO}/contents/{urllib.parse.quote(p)}"))
        s = parse(base64.b64decode(d["content"]).decode("utf-8", "ignore"))
        if s: real.append(s)
    print(f"{len(paths)} files, {len(real)} parsed")
    held = [c["recipe"] for f in (f"{DATA}/cases-val.json", f"{HOLD}/cases-test.json", f"{DATA}/cases-wild2.json", f"{HOLD}/cases-wild3.json") if os.path.exists(f) for c in json.load(open(f))]
    split = json.load(open(f"{DATA}/library-split.json"))
    own = [s for a, s in R.library() if a in set(split["train_pool"])]
    kept = [s for s in real + own if all(R.distance(s, h) > NEAR for h in held)]
    print(f"{len(kept)} kept of {len(real) + len(own)} (the rest sit near held-out recipes)")
    json.dump(kept, open(f"{DATA}/real-recipes.json", "w"))
    rng = random.Random(909)
    pick = lambda c: rng.choices(list(c), [v + 0.5 for v in c.values()])[0]
    M = {k: collections.Counter(s[k] for s in kept) for k in ("film", "wb", "dynamic_range", "highlight", "shadow", "color_chrome", "color_chrome_fx_blue")}
    pairs = collections.Counter((s["wb_red"], s["wb_blue"]) for s in kept)
    kelv = collections.Counter(s["wb_kelvin"] for s in kept if s["wb_kelvin"])
    byfilm = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
    for s in kept:
        byfilm[s["film"]][0][s.get("color") or 0] += 1; byfilm[s["film"]][1][s["clarity"]] += 1
    def marginal():
        s = {k: pick(c) for k, c in M.items()}
        s["wb_red"], s["wb_blue"] = pick(pairs)
        s["wb_kelvin"] = pick(kelv) if s["wb"] == "Kelvin" else None
        cc, cl = byfilm[s["film"]]
        s["color"] = pick(cc) if cc else 0; s["clarity"] = pick(cl) if cl else 0
        s.update(grain_roughness="Off", grain_size="Off", sharpness=0, high_iso_nr=0, mono_warm_cool=0, mono_magenta_green=0, d_range_priority="Off")
        return R.finish(s)
    out = []
    while len(out) < 100000:
        u = rng.random()
        s = R.perturb(rng, rng.choice(kept)) if u < 0.5 else marginal() if u < 0.85 else R.random_recipe(rng)
        if not any(R.distance(s, h) <= NEAR for h in held): out.append(s)
    json.dump(out, open(f"{DATA}/synth-recipes-prior.json", "w"))
    c = collections.Counter(s["film"] for s in out)
    print("pool films", c.most_common(5), "clarity 0 share %.2f" % (sum(s["clarity"] == 0 for s in out) / len(out)), "kelvin %.2f" % (sum(s["wb"] == "Kelvin" for s in out) / len(out)))


if __name__ == "__main__":
    main()
