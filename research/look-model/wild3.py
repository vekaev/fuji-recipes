"""A second real-photo set, kept in the holdout (orchestrator only, final checks only: wild2 has been looked at too often).
python3 -I wild3.py -> look-holdout/cases-wild3.json, its photos, wild3-paths.json. Stricter than wild2: every recipe row present,
a known DR, a single named film, no video recipes. Those recipes leave the training prior. Owner scenes are test2's."""
import base64, json, os, random, re, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prior
from recipes import DATA, HOLD
W = f"{HOLD}/wild3"; os.makedirs(W, exist_ok=True)
if os.path.exists(f"{HOLD}/cases-wild3.json"): sys.exit("cases-wild3.json is frozen")
tree = json.loads(prior.gh(f"repos/{prior.REPO}/git/trees/HEAD?recursive=1"))["tree"]
assets = [t["path"] for t in tree if t["path"].startswith("assets/")]
used = set(json.load(open(f"{DATA}/wild2-paths.json")))
paths = sorted(t["path"] for t in tree if t["type"] == "blob" and t["path"].endswith(".md") and "/" in t["path"] and t["path"] not in used)
random.Random(31).shuffle(paths)
owners = [s for s in json.load(open(f"{HOLD}/scenes-test.json")) if s.get("split") == "test2" and s["role"] == "owner"]
rng = random.Random(32); cases, chosen = [], []
for p in paths:
    if len(cases) >= 20: break
    stem = os.path.splitext(os.path.basename(p))[0]
    if "video" in stem.lower(): continue
    pics = sorted(a for a in assets if os.path.basename(a).startswith(stem + "-") and a.lower().endswith((".jpg", ".jpeg", ".png")))
    if len(pics) < 2: continue
    md = base64.b64decode(json.loads(prior.gh(f"repos/{prior.REPO}/contents/{urllib.parse.quote(p)}"))["content"]).decode("utf-8", "ignore")
    row = dict(re.findall(r"^\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$", md, re.M))
    if any(not row.get(k) for k in ("胶片模拟", "动态范围", "高光色调", "阴影色调", "色彩", "清晰度", "白平衡", "色彩效果", "色彩效果蓝")): continue
    if not re.search(r"\b(100|200|400)\b|DR\s*(100|200|400)", row["动态范围"]) or "including" in row["胶片模拟"].lower() or "视频" in md[:200]: continue
    s = prior.parse(md)
    if not s: continue
    files = []
    for a in pics[:3]:
        dest = f"{W}/{os.path.basename(a)}"
        if not os.path.exists(dest):
            req = urllib.request.Request(f"https://raw.githubusercontent.com/{prior.REPO}/HEAD/{urllib.parse.quote(a)}", headers={"User-Agent": "FujiRecipesLookModel/0.1"})
            open(dest, "wb").write(urllib.request.urlopen(req, timeout=60).read())
        files.append(dest)
    o = rng.sample(owners, 5)
    cases.append({"id": f"wild3-{len(cases):03d}", "source": "library:" + stem, "recipe": dict(s, dynamic_range="DR100"), "refs": [], "ref_files": files, "inputs": [x["raf"] for x in o[:2]], "evals": [x["raf"] for x in o[2:]]})
    chosen.append(p)
json.dump(cases, open(f"{HOLD}/cases-wild3.json", "w"), indent=1); json.dump(chosen, open(f"{HOLD}/wild3-paths.json", "w"))
print(len(cases), "cases held back; not printing them")
