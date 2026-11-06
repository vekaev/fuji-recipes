"""Is a change real? Paired comparison of two val runs: python3 -I research/look-model/compare.py "<label a>" "<label b>" [val|val2|wild]
Reads scores2.jsonl (lit pixels) when both runs are there, else scores.jsonl. Prints mean(b - a) and two errors: per case,
and from resampling the eval scenes, which is the honest one because cases share few scenes.
A gain counts when it's more than twice the two-way error, or holds across two seeds."""
import json, math, os, random, sys
D = os.path.expanduser("~/Library/Caches/FujiRecipes/look-model")
def runs(name):
    p = f"{D}/{name}"
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []
want = sys.argv[3] if len(sys.argv) > 3 else "val"       # val, val2 or wild: labels repeat across sets
def get(rs, label):
    r = [x for x in rs if x["label"] == label and "cases" in x and x.get("set", "val") == want]
    return r[-1] if r else None
la, lb = sys.argv[1:3]
for name in ("scores2.jsonl", "scores.jsonl"):
    rs = runs(name); a, b = get(rs, la), get(rs, lb)
    if a and b: break
else:
    sys.exit(f"no file has both runs: {la!r}, {lb!r}")
print("measure:", "lit pixels" if name == "scores2.jsonl" else "all pixels")
A = {c["id"]: c for c in a["cases"]}; B = {c["id"]: c for c in b["cases"]}
which = a.get("set", "val")
cases = json.load(open(f"{D}/cases-{which}.json"))
evals = {c["id"]: c["evals"] for c in cases}
scenes = sorted({r for v in evals.values() for r in v})
if which != "val":     # val2's owner scenes sit on a few days: days are what's independent, so resample those (val has two)
    day = {s["raf"]: s["time"][:10] for s in json.load(open(f"{D}/scenes.json"))}
    evals = {i: [day[r] for r in v] for i, v in evals.items()}
    scenes = sorted({r for v in evals.values() for r in v})
per = all("per" in A[i] and "per" in B[i] for i in A)
if not per: print("no per-scene results: this error is too small, rerun with the current score2.py")
sess = {os.path.basename(s["raf"]): (s["time"][:10] if which != "val" else s["raf"]) for s in json.load(open(f"{D}/scenes.json"))}
def line(name, ids):
    if len(ids) < 2: return
    d = {i: B[i]["dE"] - A[i]["dE"] for i in ids}
    m = sum(d.values()) / len(d); se = math.sqrt(sum((x - m) ** 2 for x in d.values()) / (len(d) - 1) / len(d))
    rng = random.Random(0); boots = []
    if per:     # recipes and days (or scenes on val) drawn together; a day's own difference counts, not just its weight
        cell = {i: [(sess.get(k, k), B[i]["per"][k] - A[i]["per"][k]) for k in A[i]["per"]] for i in ids}
        groups = sorted({g for v in cell.values() for g, _ in v})
        for _ in range(2000):
            pick = [rng.choice(groups) for _ in groups]; n = {g: pick.count(g) for g in groups}
            s = w = 0.0
            for i in (rng.choice(ids) for _ in ids):
                for g, x in cell[i]: s += n[g] * x; w += n[g]
            if w: boots.append(s / w)
    else:
        for _ in range(2000):
            pick = [rng.choice(scenes) for _ in scenes]
            drawn = [rng.choice(ids) for _ in ids]
            w = [sum(pick.count(r) for r in evals[i]) for i in drawn]
            tot = sum(w)
            if tot: boots.append(sum(x * d[i] for x, i in zip(w, drawn)) / tot)
    mb = sum(boots) / len(boots); sb = math.sqrt(sum((x - mb) ** 2 for x in boots) / len(boots))
    print(f"{name:8s} n {len(d):3d}  a {sum(A[i]['dE'] for i in ids) / len(d):.2f}  b {sum(B[i]['dE'] for i in ids) / len(d):.2f}  b-a {m:+.2f}  case ±{se:.2f}  two-way ±{sb:.2f}  {'REAL' if abs(m) > 2 * sb else 'noise'}{'' if per else ' (error understated)'}")
line("all", list(A))
line("colour", [i for i in A if not A[i]["mono"]])
line("mono", [i for i in A if A[i]["mono"]])
line("real", [i for i in A if A[i]["source"] != "random"])
line("random", [i for i in A if A[i]["source"] == "random"])
if which == "wild2":     # cases with sound labels (COUNCIL R4-1), decided before round 6's scores
    clean = set(json.load(open(f"{D}/wild2-clean.json")))
    line("clean", [i for i in A if i in clean])
    line("clean col", [i for i in A if i in clean and not A[i]["mono"]])
