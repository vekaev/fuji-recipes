"""A real-photo benchmark from a public recipe collection (orchestrator only: bans go through jobs.py). Stays local.
python3 -I wild2.py  -> look-wild/fxw/*.jpg, cases-wild2.json, wild2-paths.json

Half of the collection's recipes, chosen by seed, with their own sample photos as the examples: strangers' scenes and bodies,
the settings the creator published. Those recipes leave the training prior and join the ban list, so nothing trains on them.
Owner scenes are val2's. Recipes at DR100, as in val2.
"""
import json, os, random, sys, urllib.parse, urllib.request, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prior
from recipes import DATA
W = os.path.expanduser("~/Library/Caches/FujiRecipes/look-wild/fxw")
os.makedirs(W, exist_ok=True)
if os.path.exists(f"{DATA}/cases-wild2.json"): sys.exit("cases-wild2.json is frozen")
tree = json.loads(prior.gh(f"repos/{prior.REPO}/git/trees/HEAD?recursive=1"))["tree"]
assets = {t["path"]: t.get("size", 0) for t in tree if t["path"].startswith("assets/")}
paths = sorted(t["path"] for t in tree if t["type"] == "blob" and t["path"].endswith(".md") and "/" in t["path"])
rng = random.Random(20261106); rng.shuffle(paths)
owners = [s for s in json.load(open(f"{DATA}/scenes.json")) if s.get("split") == "val2" and s["role"] == "owner"]
cases, chosen, total = [], [], 0
for p in paths:
    if len(cases) >= 40: break
    stem = os.path.splitext(os.path.basename(p))[0]
    pics = sorted(a for a in assets if os.path.basename(a).startswith(stem + "-") and a.lower().endswith((".jpg", ".jpeg", ".png")))
    if len(pics) < 2: continue
    d = json.loads(prior.gh(f"repos/{prior.REPO}/contents/{urllib.parse.quote(p)}"))
    s = prior.parse(base64.b64decode(d["content"]).decode("utf-8", "ignore"))
    if not s: continue
    files = []
    for a in pics[:3]:
        dest = f"{W}/{os.path.basename(a)}"
        if not os.path.exists(dest):
            req = urllib.request.Request(f"https://raw.githubusercontent.com/{prior.REPO}/HEAD/{urllib.parse.quote(a)}", headers={"User-Agent": "FujiRecipesLookModel/0.1"})
            data = urllib.request.urlopen(req, timeout=60).read(); open(dest, "wb").write(data); total += len(data)
        files.append(dest)
    o = rng.sample(owners, 5)
    cases.append({"id": f"wild2-{len(cases):03d}", "source": "library:" + stem, "recipe": dict(s, dynamic_range="DR100"), "refs": [], "ref_files": files,
                  "inputs": [x["raf"] for x in o[:2]], "evals": [x["raf"] for x in o[2:]]})
    chosen.append(p)
json.dump(cases, open(f"{DATA}/cases-wild2.json", "w"), indent=1)
json.dump(chosen, open(f"{DATA}/wild2-paths.json", "w"))
print(f"{len(cases)} cases, {total / 1e6:.0f} MB downloaded; films", sorted({c['recipe']['film'] for c in cases}))
