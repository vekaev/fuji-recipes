"""Benchmark v2 and new training scenes from the owner's Photos export (orchestrator only: writes into look-holdout).
python3 -I scenes2.py   -> cases-val2.json (look-model), cases-test2.json (look-holdout), appends train scenes to scenes.json

The first val's owner scenes were nearly one picture (COUNCIL.md R1-1). The export adds July to September days that were
no longer on the card. Whole trips, by hand, read from each day's light and colours:
  val2   Jul 3-7    green daylight, warm dim rooms, night
  test2  Jul 11-29  green and warm daylight, warm low light
  train  Aug 5-15, Sep 26   warm and blue, flat light, and Sep 26's DR400 shots (train's DR400 was nearly all one session)
Same recipes as val and test (already kept out of training), so nothing new leaks. Refs never share a day with the case's
owner scenes, and include the old val or test's ref scenes. A DR200/400 recipe's refs come from DR400 shots; owner scenes
may be DR100, where the camera renders both recipes at DR100.
"""
import json, os, random, subprocess, datetime, collections
DATA = os.path.expanduser("~/Library/Caches/FujiRecipes/look-model")
HOLD = os.path.expanduser("~/Library/Caches/FujiRecipes/look-holdout")
SRC = os.path.expanduser("~/Desktop/fuji photos")
TRIPS = {"val2": ("2026:07:03", "2026:07:07"), "test2": ("2026:07:11", "2026:07:29"),
         "train": ("2026:08:05", "2026:08:15"), "train2": ("2026:09:26", "2026:09:26")}
OWNERS = {"val2": {"2026:07:03": 7, "2026:07:04": 5, "2026:07:05": 4, "2026:07:06": 4, "2026:07:07": 4},
          "test2": {"2026:07:11": 14, "2026:07:15": 5, "2026:07:16": 1, "2026:07:22": 1, "2026:07:29": 3}}
REFS = 18
TRAIN_CAP = {"2026:09:26": 110}; DAY_CAP = 50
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


def in_trip(s, t): return TRIPS[t][0] <= s["day"] <= TRIPS[t][1]


session = {}     # one session number per day, past the card's
def sess(day):
    return session.setdefault(day, 100 + len(session))


def clean(s, split, role):
    return {"raf": s["raf"], "session": sess(s["day"]), "time": s["time"], "iso": s["iso"], "light": s["light"], "dr": s["dr"], "split": split, "role": role, "card": None}


def build(split, old_refs):
    owners, refs = [], []
    days = collections.defaultdict(list)
    for s in shots:
        if in_trip(s, split): days[s["day"]].append(s)
    for d, n in OWNERS[split].items():
        chosen = thin(days[d], n + 8)
        owners += chosen[:n]; refs += chosen[n:]
    extra = [s for d, v in days.items() if d not in OWNERS[split] for s in v]
    refs = rng.sample(refs + extra, min(REFS, len(refs + extra)))
    return owners, refs


val_cases = json.load(open(f"{DATA}/cases-val.json"))
test_cases = json.load(open(f"{HOLD}/cases-test.json"))
old = json.load(open(f"{DATA}/scenes.json"))
old_test = json.load(open(f"{HOLD}/scenes-test.json"))


def make(split, recipes, old_scenes):
    owners, refs = build(split, None)
    old_refs = [dict(s, day=s["time"][:10]) for s in old_scenes if s["role"] == "ref"]
    cases = []
    for c in recipes:
        need = int(c["recipe"]["dynamic_range"][2:])
        by_day = collections.defaultdict(list)
        for s in owners: by_day[s["day"]].append(s)
        o = rng.sample(owners, 5)
        days = {s["day"] for s in o}
        fresh = [s for s in refs if s["day"] not in days and s["dr"] >= need]
        far = [s for s in old_refs if s["dr"] >= need]
        r = rng.sample(fresh, min(2, len(fresh))) ; r += rng.sample(far, 3 - len(r))
        cases.append({"id": c["id"].replace(split[:-1] + "-", split + "-"), "source": c["source"], "recipe": c["recipe"], "refs": [x["raf"] for x in r],
                      "inputs": [x["raf"] for x in o[:2]], "evals": [x["raf"] for x in o[2:]]})
    return owners, refs, cases


if os.path.exists(f"{DATA}/cases-val2.json") or os.path.exists(f"{HOLD}/cases-test2.json"):
    raise SystemExit("val2 / test2 are frozen")
vo, vr, val2 = make("val2", val_cases, old)
to, tr, test2 = make("test2", test_cases, old_test)
new_train = []
days = collections.defaultdict(list)
for s in shots:
    if in_trip(s, "train") or in_trip(s, "train2"): days[s["day"]].append(s)
for d, v in sorted(days.items()):
    new_train += thin(v, TRAIN_CAP.get(d, DAY_CAP))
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
