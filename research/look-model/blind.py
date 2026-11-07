"""The owner's blind test: when do two renders of one scene look the same to him? (IDEAS Angle 8)

  build   pairs and triplets from training renders already made on the camera (no new renders)
  serve   a local page at http://127.0.0.1:8777 that shows them and stores each answer
  fit     P(same look) against lit ΔE00, with a bootstrap interval; triplet agreement with ΔE order

Everything stays in DATA/blind: the owner's photos are never published.
Pairs: same scene, two camera renders at a target lit ΔE (0 = the same picture twice, a catch), random sides, no scores.
Answer: same look / slightly different / clearly different. Triplets: a reference and two candidates; which is closer.
"""
import glob, http.server, json, os, random, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA

B = f"{DATA}/blind"
# Two with people, two indoor, two park and sky, two very colourful: picked by eye from a contact sheet, all upright.
SCENES = ["DSCF4035", "DSCF5570", "DSCF0073", "DSCF2672", "DSCF4363", "DSCF4637", "DSCF4366", "DSCF4590"]
LEVELS = [1, 2, 3, 4, 5, 6, 8]
PER_LEVEL = 9            # 63 graded pairs + 12 catch pairs
CATCH = 12
TRIPLETS = [(2, 3), (2, 4), (3, 5), (3, 6), (4, 6), (4, 8), (2, 6), (5, 8)]     # 5 each: 40
TOL = 0.3


LIT = 10.0       # as score2.py (importing it would run its argument check)


def lab(path):
    """As score2.lab: the camera preview without its black bars, shrunk 4x, in CIELAB."""
    from PIL import Image
    from skimage.color import rgb2lab
    im = Image.open(path).convert("RGB")
    if im.size == (640, 480): im = im.crop((0, 28, 640, 452))
    im = im.resize((max(1, im.width // 4), max(1, im.height // 4)), Image.BOX)
    return rgb2lab(np.asarray(im, dtype=np.float64) / 255.0)


def lit_delta(A, B):
    """score2.delta on two already-converted images: mean CIEDE2000 over lit pixels."""
    from skimage.color import deltaE_ciede2000
    d = deltaE_ciede2000(A, B); lit = np.maximum(A[..., 0], B[..., 0]) >= LIT
    return float(d[lit].mean() if lit.any() else d.mean())


def renders():
    """Colour renders per scene from the training chunks: [(settings, jpeg)]."""
    by = {}
    for jf in sorted(glob.glob(f"{DATA}/chunks/*")):
        if jf.endswith(".manifest") or not os.path.exists(jf + ".manifest"): continue
        jobs = [json.loads(l) for l in open(jf)]
        for l in open(jf + ".manifest"):
            m = json.loads(l); j = jobs[m["line"]]
            name = os.path.basename(m["raf"]).split(".")[0]
            if name in SCENES and j["settings"].get("color") is not None and os.path.exists(m["jpeg"]):
                by.setdefault(name, []).append((j["settings"], m["jpeg"]))
    return by


def build():
    rng = random.Random(7)
    by = renders()
    D = {}           # scene -> (paths, settings, matrix of lit ΔE)
    for s in SCENES:
        rs = by[s]
        labs = [lab(p) for _, p in rs]
        n = len(rs); M = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                M[i, j] = M[j, i] = lit_delta(labs[i], labs[j])
        D[s] = ([p for _, p in rs], [x for x, _ in rs], M)
        print(s, n, "renders", flush=True)

    def near(s, i, target, used):
        paths, _, M = D[s]
        js = [j for j in range(len(paths)) if j != i and abs(M[i, j] - target) <= TOL and (s, j) not in used]
        return rng.choice(js) if js else None

    items, used = [], set()
    def pair(s, i, j, lv):
        paths, sets, M = D[s]
        if rng.random() < 0.5: i, j = j, i
        return {"kind": "pair", "scene": s, "left": paths[i], "right": paths[j], "dE": round(float(M[i, j]), 2), "level": lv,
                "diff": sorted(k for k in sets[i] if sets[i][k] != sets[j][k])}
    def pick_pair(s, target):
        paths, _, M = D[s]
        for _ in range(400):
            i = rng.randrange(len(paths))
            if (s, i) in used: continue
            j = near(s, i, target, used)
            if j is not None: return i, j
        return None

    for lv in LEVELS:
        scenes = (SCENES * 2)[:PER_LEVEL] if PER_LEVEL > len(SCENES) else rng.sample(SCENES, PER_LEVEL)
        rng.shuffle(scenes)
        for s in scenes:
            ij = pick_pair(s, lv)
            if ij is None: print("no pair", s, lv); continue
            i, j = ij; used |= {(s, i), (s, j)}
            items.append(pair(s, i, j, lv))
    for k in range(CATCH):
        s = SCENES[k % len(SCENES)]
        i = rng.choice([i for i in range(len(D[s][0])) if (s, i) not in used]); used.add((s, i))
        items.append(pair(s, i, i, 0))

    trips = []
    for a, b in TRIPLETS:
        for k in range(5):
            s = rng.choice(SCENES); paths, _, M = D[s]
            for _ in range(400):
                r = rng.randrange(len(paths))
                ja = near(s, r, a, set()); jb = near(s, r, b, set())
                if ja is not None and jb is not None and ja != jb and abs(M[ja, jb] - 0) > 0.5: break
            else:
                print("no triplet", s, a, b); continue
            left = rng.random() < 0.5
            trips.append({"kind": "triplet", "scene": s, "ref": paths[r], "left": paths[ja] if left else paths[jb],
                          "right": paths[jb] if left else paths[ja], "dE_left": round(M[r, ja] if left else M[r, jb], 2),
                          "dE_right": round(M[r, jb] if left else M[r, ja], 2), "levels": [a, b]})

    rng.shuffle(items); rng.shuffle(trips)
    for n, it in enumerate(items + trips): it["id"] = n
    os.makedirs(B, exist_ok=True)
    json.dump({"made": time.strftime("%Y-%m-%d %H:%M"), "items": items + trips}, open(f"{B}/items.json", "w"), indent=1)
    print(len(items), "pairs,", len(trips), "triplets ->", f"{B}/items.json")


PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blind.html")


def serve(port=8777):
    items = json.load(open(f"{B}/items.json"))["items"]
    files = {}
    for it in items:
        for k in ("left", "right", "ref"):
            if k in it: files[str(len(files))] = it[k]; it[k + "_url"] = f"/img/{len(files) - 1}"
    public = [{k: v for k, v in it.items() if k in ("id", "kind", "left_url", "right_url", "ref_url")} for it in items]
    ans = f"{B}/answers.jsonl"

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send(self, code, body, ctype):
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path == "/": return self.send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
            if self.path == "/items":
                done = {}
                if os.path.exists(ans):
                    for l in open(ans): a = json.loads(l); done[a["id"]] = a["answer"]
                return self.send(200, json.dumps({"items": public, "done": done}).encode(), "application/json")
            if self.path.startswith("/img/") and self.path[5:] in files:
                return self.send(200, open(files[self.path[5:]], "rb").read(), "image/jpeg")
            self.send(404, b"not found", "text/plain")
        def do_POST(self):
            if self.path != "/answer": return self.send(404, b"", "text/plain")
            a = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not isinstance(a.get("id"), int) or a["id"] >= len(items): return self.send(400, b"bad id", "text/plain")
            with open(ans, "a") as f: f.write(json.dumps({"id": a["id"], "answer": str(a.get("answer"))[:20], "ms": int(a.get("ms", 0)), "t": time.time()}) + "\n")
            self.send(200, b"ok", "text/plain")

    print(f"http://127.0.0.1:{port}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def logistic(x, y, iters=50):
    X = np.stack([np.ones_like(x), x], 1); w = np.zeros(2)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (y - p); Hm = X.T @ (X * (p * (1 - p))[:, None]) + 1e-6 * np.eye(2)
        w += np.linalg.solve(Hm, g)
    return w


def fit():
    items = {it["id"]: it for it in json.load(open(f"{B}/items.json"))["items"]}
    last = {}
    for l in open(f"{B}/answers.jsonl"): a = json.loads(l); last[a["id"]] = a
    pairs = [(items[i], a["answer"]) for i, a in last.items() if items[i]["kind"] == "pair"]
    catch = [ans for it, ans in pairs if it["level"] == 0]
    print(f"catch pairs called same: {sum(a == 'same' for a in catch)} of {len(catch)}")
    graded = [(it, ans) for it, ans in pairs if it["level"] > 0]
    print("level  n  same  slight  clear")
    for lv in LEVELS:
        g = [ans for it, ans in graded if it["level"] == lv]
        print(f"{lv:>5} {len(g):>2} {g.count('same'):>5} {g.count('slight'):>7} {g.count('clear'):>6}")
    x = np.array([it["dE"] for it, _ in pairs])
    rng = np.random.default_rng(0)
    for name, ok in (("same look", ("same",)), ("same or slightly different", ("same", "slight"))):
        y = np.array([a in ok for _, a in pairs], float)
        def at(w, p): return (np.log(p / (1 - p)) - w[0]) / w[1]
        w = logistic(x, y); boots = []
        for _ in range(2000):
            k = rng.integers(0, len(x), len(x))
            if y[k].min() == y[k].max(): continue
            wb = logistic(x[k], y[k]); boots.append([at(wb, .5), at(wb, .75)])
        lo, hi = np.percentile(np.array(boots), [5, 95], axis=0)
        print(f"{name}: 50% at ΔE {at(w, .5):.2f} ({lo[0]:.2f}-{hi[0]:.2f}), 75% at {at(w, .75):.2f} ({lo[1]:.2f}-{hi[1]:.2f}) [90% interval]")
    trips = [(items[i], a["answer"]) for i, a in last.items() if items[i]["kind"] == "triplet"]
    if trips:
        agree = [(a == "left") == (it["dE_left"] < it["dE_right"]) for it, a in trips]
        print(f"triplets: ΔE order agrees with yours in {sum(agree)} of {len(agree)}")
        for a, b in TRIPLETS:
            g = [ok for (it, _), ok in zip(trips, agree) if it["levels"] == [a, b]]
            if g: print(f"  {a} vs {b}: {sum(g)} of {len(g)}")


def share():
    """blind.py share: for each scored run with per-case results, the share of eval photos that would look the same to
    the owner (P(same) from his fit, averaged over a case's eval photos, then over cases), with a 90% interval that
    resamples both his answers and the cases."""
    items = {it["id"]: it for it in json.load(open(f"{B}/items.json"))["items"]}
    last = {}
    for l in open(f"{B}/answers.jsonl"): a = json.loads(l); last[a["id"]] = a
    pairs = [(items[i]["dE"], a["answer"]) for i, a in last.items() if items[i]["kind"] == "pair"]
    x = np.array([d for d, _ in pairs])
    hold = os.path.join(os.path.dirname(DATA), "look-holdout")
    runs = []
    for f in (f"{DATA}/scores2.jsonl", f"{hold}/scores2.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if "cases" in r and all("per" in c for c in r["cases"]) and (len(sys.argv) < 3 or r["label"].startswith(sys.argv[2])): runs.append(r)
    rng = np.random.default_rng(1)
    for name, ok in (("same look", ("same",)), ("same or slightly different", ("same", "slight"))):
        y = np.array([a in ok for _, a in pairs], float)
        ws = [logistic(x, y)]
        while len(ws) < 1000:
            k = rng.integers(0, len(x), len(x))
            if y[k].min() != y[k].max(): ws.append(logistic(x[k], y[k]))
        print(f"\n{name}:")
        for r in runs:
            per = [np.array(list(c["per"].values())) for c in r["cases"] if c["dE"] < 90]
            def val(w, cs): return float(np.mean([np.mean(1 / (1 + np.exp(-(w[0] + w[1] * d)))) for d in cs]))
            est = val(ws[0], per)
            boots = [val(ws[b], [per[j] for j in rng.integers(0, len(per), len(per))]) for b in range(1, 400)]
            lo, hi = np.percentile(boots, [5, 95])
            print(f"  {r['set']:>6} {r['label']:<28} {100 * est:4.0f}%  ({100 * lo:.0f}-{100 * hi:.0f}%)  of {len(per)} cases")


if __name__ == "__main__":
    {"build": build, "serve": serve, "fit": fit, "share": share}[sys.argv[1]]()
