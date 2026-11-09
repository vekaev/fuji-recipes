"""The owner's cross-scene test (council round 6): does his own photo, rendered with a recipe, have the look of the
examples? It asks what every number so far couldn't (they compare one scene with itself), and three things at once:

- the ceiling: the examples' own recipe on his photo. If that often isn't "same look", the examples were edited after
  the camera (or the light carries the look), and no model reaches 9/10 on them;
- the picker: the model's first guess, its second film and its second WB mode (pick3.py). Does one of the three
  look right far more often than the first guess alone?
- how forgiving the task is: one fixed central recipe as a baseline.

  build   items from pick3.py's renders of wild2's clean cases (no new renders), one of his photos per case
  serve   http://127.0.0.1:8778, answers to DATA/cross/answers.jsonl
  fit     shares per candidate, best of three, repeats agreement

Blind: the page never sees which recipe made a render. Everything stays local.
"""
import json, os, random, subprocess, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA

C = os.environ.get("CROSS_DIR", f"{DATA}/cross")     # another folder for a throwaway check of the page
KINDS = ["top", "film2", "wb2", "truth", "central"]
PICK = ["top", "film2", "wb2"]
REPEATS = 15


def orientation(rafs):
    r = subprocess.run(["exiftool", "-n", "-T", "-Orientation", *rafs], capture_output=True, text=True)
    return dict(zip(rafs, [l.strip() for l in r.stdout.splitlines()]))


def build():
    rng = random.Random(11)
    cases = {c["id"]: c for c in json.load(open(f"{DATA}/cases-wild2.json"))}
    clean = json.load(open(f"{DATA}/wild2-clean.json"))
    S = json.load(open(f"{DATA}/pick3-wild2-scores.json"))
    rafs = sorted({r for i in clean for r in cases[i]["evals"]})
    ori = orientation(rafs)
    used = {r: 0 for r in rafs}
    items = []
    for i in clean:
        c = cases[i]
        land = [r for r in c["evals"] if ori.get(r) == "1"] or c["evals"]
        raf = min(land, key=lambda r: (used[r], rng.random())); used[raf] += 1
        k = c["evals"].index(raf)
        for kind in KINDS:
            p = S[i]["paths"][raf][kind]
            if not p or not os.path.exists(p): print("missing render", i, kind); continue
            items.append({"kind": "cross", "case": i, "cand": kind, "raf": raf, "photo": p, "examples": c["ref_files"],
                          "dE": S[i]["per"][kind][k] if kind != "truth" else 0.0})
    rng.shuffle(items)
    # Repeats: the same item again later, to see how steady the answers are.
    reps = [dict(it, repeat=True) for it in rng.sample(items, REPEATS)]
    for r in reps: items.insert(rng.randrange(len(items) // 2, len(items) + 1), r)
    for n, it in enumerate(items): it["id"] = n
    os.makedirs(C, exist_ok=True)
    json.dump({"made": time.strftime("%Y-%m-%d %H:%M"), "items": items}, open(f"{C}/items.json", "w"), indent=1)
    print(len(items), "items,", len(clean), "cases ->", f"{C}/items.json")


PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cross.html")


def serve(port=int(os.environ.get("CROSS_PORT", 8778))):
    import http.server
    items = json.load(open(f"{C}/items.json"))["items"]
    files, public = {}, []
    def url(p):
        k = str(len(files)); files[k] = p; return f"/img/{k}"
    for it in items:
        public.append({"id": it["id"], "photo_url": url(it["photo"]), "example_urls": [url(p) for p in it["examples"]]})
    ans = f"{C}/answers.jsonl"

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
            if not isinstance(a.get("id"), int) or not 0 <= a["id"] < len(items): return self.send(400, b"bad id", "text/plain")
            if a.get("answer") not in ("same", "slight", "clear"): return self.send(400, b"bad answer", "text/plain")
            with open(ans, "a") as f: f.write(json.dumps({"id": a["id"], "answer": a["answer"], "ms": int(a.get("ms", 0)), "t": time.time()}) + "\n")
            self.send(200, b"ok", "text/plain")

    print(f"http://127.0.0.1:{port}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def fit():
    items = {it["id"]: it for it in json.load(open(f"{C}/items.json"))["items"]}
    last = {}
    for l in open(f"{C}/answers.jsonl"): a = json.loads(l); last[a["id"]] = a["answer"]
    first = {(it["case"], it["cand"]): last[i] for i, it in items.items() if i in last and not it.get("repeat")}
    again = [(first.get((it["case"], it["cand"])), last[i]) for i, it in items.items() if i in last and it.get("repeat")]
    rank = {"same": 0, "slight": 1, "clear": 2}
    cases = sorted({c for c, _ in first})
    print(f"{len(last)} answers, {len(cases)} cases")
    print("candidate      same   same or slight")
    for k in KINDS:
        a = [first[(c, k)] for c in cases if (c, k) in first]
        print(f"  {k:10s} {np.mean([x == 'same' for x in a]):5.0%} {np.mean([x != 'clear' for x in a]):8.0%}   ({len(a)})")
    full = [c for c in cases if all((c, k) in first for k in PICK)]
    best = [min(rank[first[(c, k)]] for k in PICK) for c in full]
    print(f"  best of 3  {np.mean([b == 0 for b in best]):5.0%} {np.mean([b <= 1 for b in best]):8.0%}   ({len(full)})")
    reach = [c for c in cases if first.get((c, "truth")) == "same"]
    if reach:
        b = [min(rank[first[(c, k)]] for k in PICK) for c in full if c in reach]
        print(f"  where the examples' own recipe looked the same ({len(reach)} cases): best of 3 same {np.mean([x == 0 for x in b]):.0%}")
    if again:
        ok = [a == b for a, b in again if a]; near = [abs(rank[a] - rank[b]) <= 1 for a, b in again if a]
        print(f"repeats: same answer {sum(ok)} of {len(ok)}, at most one step apart {sum(near)} of {len(near)}")
    xs = [(items[i]["dE"], last[i]) for i in last if items[i]["cand"] != "truth" and not items[i].get("repeat")]
    if xs:
        for lo, hi in ((0, 3.2), (3.2, 5.9), (5.9, 99)):
            g = [a for d, a in xs if lo <= d < hi]
            if g: print(f"  same-scene ΔE to the truth {lo}-{hi}: same {np.mean([a == 'same' for a in g]):.0%} of {len(g)}")


if __name__ == "__main__":
    {"build": build, "serve": serve, "fit": fit}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
