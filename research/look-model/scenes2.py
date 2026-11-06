"""Benchmark v2 and new training scenes from the owner's Photos export (orchestrator only: writes into look-holdout).
python3 -I scenes2.py   -> cases-val2.json (look-model), cases-test2.json (look-holdout), appends train scenes to scenes.json

The first val's owner scenes were nearly one picture (COUNCIL.md R1-1). The export adds July to September days that were
no longer on the card. Whole trips and days, by hand, read from each day's light and colours:
  val2   owners Jul 3-7 (green daylight, warm dim rooms, night); refs Aug 9-15 and old val refs outside its main session
  test2  owners Jul 11, Aug 5 (green and warm daylight); refs Jul 15-29 and old test refs outside its main session
  train  Aug 6-7, Sep 26 (blue dusk, warm, and DR400 shots from a second session)
Same recipes as val and test (kept out of training), with DR forced to DR100, because nearly all these days were shot at
DR100: refs, truth and answers then show the same thing. DR stays judged on the old val (all DR400 owners), so report both.
Each case: two refs from the new days, one old, none sharing a day with its owner scenes.
A wild set: the library's sample photos of val recipes as refs, val2's owner scenes as evals.
"""
import json, os, random, subprocess, datetime, collections, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recipes as recipe_mod
DATA = os.path.expanduser("~/Library/Caches/FujiRecipes/look-model")
HOLD = os.path.expanduser("~/Library/Caches/FujiRecipes/look-holdout")
SRC = os.path.expanduser("~/Desktop/fuji photos")
OWNERS = {"val2": {"2026:07:03": 7, "2026:07:04": 5, "2026:07:05": 4, "2026:07:06": 4, "2026:07:07": 4},
          "test2": {"2026:07:11": 16, "2026:08:05": 8}}
REF_DAYS = {"val2": ["2026:08:15", "2026:08:09", "2026:08:14"], "test2": ["2026:07:15", "2026:07:16", "2026:07:19", "2026:07:21", "2026:07:22", "2026:07:29"]}
TRAIN_DAYS = {"2026:08:06": 80, "2026:08:07": 80, "2026:09:26": 110}
REFS = 24
LIB_SAMPLES = os.path.expanduser("~/Documents/FujiRecipes/samples")
GAP = 30


def secs(t): return datetime.datetime.strptime(t[:19], "%Y:%m:%d %H:%M:%S").timestamp()


rows = json.loads(subprocess.run(["exiftool", "-fast", "-q", "-j", "-n", "-ext", "JPG", "-DateTimeOriginal", "-BrightnessValue", "-ISO", "-Model",
                                  "-DevelopmentDynamicRange", SRC], capture_output=True, text=True).stdout)
shots = []
for r in rows:
    raf = r["SourceFile"][:-4] + ".raf"
    if r.get("Model") == "X-E5" and os.path.exists(raf) and str(r.get("DateTimeOriginal", "")).startswith("2026"):
        bv = float(r.get("BrightnessValue", 5) or 5)
        shots.append({"raf": raf, "time": r["DateTimeOriginal"], "day": r["DateTimeOriginal"][:10], "iso": r.get("ISO"),
                      "dr": int(r.get("DevelopmentDynamicRange") or 100),
                      "light": "night" if bv < 0 else "dim" if bv < 4 else "shade" if bv < 7 else "day"})
shots.sort(key=lambda s: s["time"])
rng = random.Random(20261106)


def thin(pool, n):
    pool = pool[:]; rng.shuffle(pool); keep = []
    for s in pool:
        if len(keep) >= n: break
        if all(abs(secs(s["time"]) - secs(k["time"])) >= GAP for k in keep): keep.append(s)
    return keep


session = {}     # one session number per day, past the card's
def sess(day):
    return session.setdefault(day, 100 + len(session))


def clean(s, split, role):
    return {"raf": s["raf"], "session": sess(s["day"]), "time": s["time"], "iso": s["iso"], "light": s["light"], "dr": s["dr"], "split": split, "role": role, "card": None}


def build(split):
    days = collections.defaultdict(list)
    for s in shots: days[s["day"]].append(s)
    owners = []
    for d, n in OWNERS[split].items(): owners += thin(days[d], n)
    pool = [s for d in REF_DAYS[split] for s in days[d]]
    return owners, thin(pool, REFS)


val_cases = json.load(open(f"{DATA}/cases-val.json"))
test_cases = json.load(open(f"{HOLD}/cases-test.json"))
old = json.load(open(f"{DATA}/scenes.json"))
old_test = json.load(open(f"{HOLD}/scenes-test.json"))


def dr100(r):
    return dict(r, dynamic_range="DR100")


def make(split, recipes, old_scenes):
    owners, refs = build(split)
    old_refs = [s for s in old_scenes if s["role"] == "ref"]
    main = collections.Counter(s["session"] for s in old_refs).most_common(1)[0][0]
    old_refs = [s for s in old_refs if s["session"] != main]     # outside the session that dominated the old set
    cases = []
    for c in recipes:
        o = rng.sample(owners, 5)
        r = rng.sample(refs, 2) + rng.sample(old_refs, 1)
        cases.append({"id": c["id"].replace(split[:-1] + "-", split + "-"), "source": c["source"], "recipe": dr100(c["recipe"]), "refs": [x["raf"] for x in r],
                      "inputs": [x["raf"] for x in o[:2]], "evals": [x["raf"] for x in o[2:]]})
    print(split, "old refs", len(old_refs), "new refs", len(refs), "owners by day", collections.Counter(s["day"] for s in owners).most_common())
    return owners, refs, cases


if os.path.exists(f"{DATA}/cases-val2.json") or os.path.exists(f"{HOLD}/cases-test2.json"):
    raise SystemExit("val2 / test2 are frozen")
vo, vr, val2 = make("val2", val_cases, old)
to, tr, test2 = make("test2", test_cases, old_test)
new_train = []
days = collections.defaultdict(list)
for s in shots: days[s["day"]].append(s)
for d, n in TRAIN_DAYS.items(): new_train += thin(days[d], n)
wild = []
lib = dict(recipe_mod.library())
for slug in json.load(open(f"{DATA}/library-split.json"))["val"]:
    files = sorted(f for f in os.listdir(f"{LIB_SAMPLES}/{slug}") if f.lower().endswith((".jpg", ".jpeg"))) if os.path.isdir(f"{LIB_SAMPLES}/{slug}") else []
    if len(files) >= 2:
        o = rng.sample(vo, 5)
        wild.append({"id": f"wild-{len(wild):03d}", "source": f"library:{slug}", "recipe": dr100(lib[slug]), "refs": [],
                     "ref_files": [f"{LIB_SAMPLES}/{slug}/{f}" for f in rng.sample(files, min(3, len(files)))],
                     "inputs": [x["raf"] for x in o[:2]], "evals": [x["raf"] for x in o[2:]]})
json.dump(wild, open(f"{DATA}/cases-wild.json", "w"), indent=1)
print(f"wild {len(wild)} cases")
scenes = old + [clean(s, "val2", "owner") for s in vo] + [clean(s, "val2", "ref") for s in vr] + [clean(s, "train", "train") for s in new_train]
json.dump(old, open(f"{DATA}/scenes-before-export.json", "w"))
json.dump(scenes, open(f"{DATA}/scenes.json", "w"), indent=1)
json.dump(old_test + [clean(s, "test2", "owner") for s in to] + [clean(s, "test2", "ref") for s in tr], open(f"{HOLD}/scenes-test.json", "w"), indent=1)
json.dump(val2, open(f"{DATA}/cases-val2.json", "w"), indent=1)
json.dump(test2, open(f"{HOLD}/cases-test2.json", "w"), indent=1)
for name, cases, base in (("val2", val2, DATA), ("test2", test2, HOLD)):
    with open(f"{base}/{name}-jobs.jsonl", "w") as f:
        for c in cases:
            for raf in c["refs"] + c["evals"]: f.write(json.dumps({"raf": raf, "settings": c["recipe"]}) + "\n")
json.dump([{"raf": s["raf"]} for s in vo + new_train], open(f"{DATA}/scenes-decode2.json", "w"))
print(f"val2 {len(val2)} cases, {len(vo)} owners, {len(vr)} refs; test2 {len(test2)} cases; new train scenes {len(new_train)}")
print("train by day", collections.Counter(s["day"] for s in new_train).most_common())
print("val2 owners by light", collections.Counter(s["light"] for s in vo))
