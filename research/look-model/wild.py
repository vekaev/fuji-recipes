"""Wild evaluation set: photos by strangers on Wikimedia Commons, shot on Fujifilm X-E5 / X-T5, recipe in their EXIF.

EVALUATION ONLY. Never train on these. Data lives in ~/Library/Caches/FujiRecipes/look-wild/ only.

Run from a directory that is not the data folder, with -I (it reads untrusted downloads):
  python3 -I wild.py list      -> index.json: every file in the two categories (sizes summed and printed)
  uv run --no-project --with pillow python -I wild.py fetch     -> download each original, EXIF -> manifest.jsonl, 1600 px JPEG q92 without EXIF,
                                  original deleted at once. Resumable. Stops cleanly under 40 GB free or at 3 GB stored.
  python3 -I wild.py cases     -> cases-wild.json from the camera-trust files
  python3 -I wild.py report    -> counts

to_recipe(tags) maps the maker-note numbers (exiftool -n) to this project's recipe JSON (see schema.md).
"""
import hashlib, html, io, json, os, random, re, shutil, subprocess, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)            # recipes.py (our own code) for finish()

ROOT = os.path.expanduser("~/Library/Caches/FujiRecipes/look-wild")
IMG = f"{ROOT}/img"
TMP = f"{ROOT}/tmp"
INDEX = f"{ROOT}/index.json"
MANIFEST = f"{ROOT}/manifest.jsonl"
SKIPPED = f"{ROOT}/skipped.jsonl"
CASES = f"{ROOT}/cases-wild.json"

UA = "FujiRecipesLookModel/0.1 research"
API = "https://commons.wikimedia.org/w/api.php"
CATS = ["Category:Taken with Fujifilm X-E5", "Category:Taken with Fujifilm X-T5"]
MIN_FREE_GB = float(os.environ.get("WILD_MIN_FREE_GB", 40))
CAP_BYTES = 3 * 1024 ** 3
LONG_SIDE = 1600
SEED = 20261105

RECIPE_TAGS = ["FilmMode", "Saturation", "WhiteBalance", "WhiteBalanceFineTune", "ColorTemperature",
               "DevelopmentDynamicRange", "DynamicRangeSetting", "HighlightTone", "ShadowTone", "Clarity",
               "ColorChromeEffect", "ColorChromeFXBlue", "GrainEffectRoughness", "GrainEffectSize", "Sharpness",
               "NoiseReduction"]
EXTRA_TAGS = ["DynamicRange", "BWAdjustment", "BWMagentaGreen", "DRangePriority", "DRangePriorityAuto",
              "DRangePriorityFixed"]          # kept for checking, not used for trust

# ---------------------------------------------------------------- maker-note numbers -> recipe
FILM = {0: "Provia", 256: "Astia", 272: "Astia", 288: "Astia", 304: "Astia", 512: "Velvia", 1024: "Velvia",
        1280: "Pro Neg. Std", 1281: "Pro Neg. Hi", 1536: "Classic Chrome", 1792: "Eterna", 2048: "Classic Neg.",
        2304: "Eterna Bleach Bypass", 2560: "Nostalgic Neg.", 2816: "Reala Ace"}
BW = {768: "Monochrome", 769: "Monochrome+R", 770: "Monochrome+Ye", 771: "Monochrome+G", 784: "Sepia",
      1280: "Acros", 1281: "Acros+R", 1282: "Acros+Ye", 1283: "Acros+G"}
COLOR = {0: 0, 128: 1, 256: 2, 192: 3, 224: 4, 384: -1, 1024: -2, 1216: -3, 1248: -4}
WB = {0: "Auto", 1: "Auto White Priority", 2: "Auto Ambience Priority", 256: "Daylight", 512: "Shade",
      768: "Fluorescent 1", 769: "Fluorescent 2", 770: "Fluorescent 3", 1024: "Incandescent", 1536: "Underwater",
      4080: "Kelvin"}
EFFECT = {0: "Off", 32: "Weak", 64: "Strong"}
GRAIN_SIZE = {16: "Small", 32: "Large"}
SHARP = {0: -4, 1: -3, 2: -2, 130: -1, 3: 0, 132: 1, 4: 2, 5: 3, 6: 4}
NR = {736: -4, 704: -3, 512: -2, 640: -1, 0: 0, 384: 1, 256: 2, 448: 3, 480: 4}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def to_recipe(t):
    """t: dict of the recipe tags as exiftool -n gives them (any group prefix already stripped).
    Returns the project's recipe settings, or None when a needed tag is missing or has a value we can't map.
    Colour is None for B&W films; Saturation = 32768 ("Film Simulation") is read as colour 0 (flag in `assumed`)."""
    g = lambda k: t.get(k)
    if any(g(k) is None for k in ("FilmMode", "Saturation", "WhiteBalance", "HighlightTone", "ShadowTone",
                                  "ColorChromeEffect", "GrainEffectRoughness")):
        return None
    sat, fm = _num(g("Saturation")), _num(g("FilmMode"))
    if sat is None or fm is None:
        return None
    sat, fm = int(sat), int(fm)
    mono = sat in BW
    film = BW.get(sat) if mono else FILM.get(fm)
    if film is None:
        return None
    if mono:
        color = None
    elif sat == 32768:
        color = 0
    else:
        color = COLOR.get(sat)
        if color is None:
            return None
    wb = WB.get(int(_num(g("WhiteBalance")) or 0)) if _num(g("WhiteBalance")) is not None else None
    if wb is None:
        return None
    kelvin = None
    if wb == "Kelvin":
        kelvin = _num(g("ColorTemperature"))
        kelvin = int(kelvin) if kelvin else None
    ft = g("WhiteBalanceFineTune")
    try:
        r, b = [float(x) / 20 for x in str(ft).split()[:2]]
    except (ValueError, TypeError):
        r = b = 0.0
    dev, dset = _num(g("DevelopmentDynamicRange")), _num(g("DynamicRangeSetting"))
    if dev is None:
        return None
    dr = "Auto" if dset == 0 else "DR%d" % int(dev)
    if dr not in ("Auto", "DR100", "DR200", "DR400"):
        return None
    hi, sh = _num(g("HighlightTone")), _num(g("ShadowTone"))
    if hi is None or sh is None:
        return None
    cc, fxb = EFFECT.get(int(_num(g("ColorChromeEffect")) or 0)), EFFECT.get(int(_num(g("ColorChromeFXBlue")) or 0))
    gr = EFFECT.get(int(_num(g("GrainEffectRoughness")) or 0))
    if cc is None or fxb is None or gr is None:
        return None
    gs = GRAIN_SIZE.get(int(_num(g("GrainEffectSize")) or 0), "Off") if gr != "Off" else "Off"
    clar = _num(g("Clarity"))
    s = {"film": film, "grain_roughness": gr, "grain_size": gs, "color_chrome": cc, "color_chrome_fx_blue": fxb,
         "wb": wb, "wb_kelvin": kelvin, "wb_red": round(r), "wb_blue": round(b), "dynamic_range": dr,
         "d_range_priority": "Off", "highlight": -hi / 16, "shadow": -sh / 16, "color": color,
         "mono_warm_cool": None, "mono_magenta_green": None,
         "sharpness": SHARP.get(int(_num(g("Sharpness"))), 0) if _num(g("Sharpness")) is not None else 0,
         "high_iso_nr": NR.get(int(_num(g("NoiseReduction"))), 0) if _num(g("NoiseReduction")) is not None else 0,
         "clarity": int(round(clar / 1000)) if clar is not None else 0}
    if mono:
        # BWAdjustment / BWMagentaGreen are kept in the manifest but their scale is not verified, so mono toning
        # stays 0 here and the case grouping ignores it.
        s["mono_warm_cool"] = s["mono_magenta_green"] = 0
    for k in ("highlight", "shadow"):
        s[k] = int(s[k]) if s[k] == int(s[k]) else s[k]
    from recipes import finish
    return finish(s)


def look_key(r):
    """Identical look settings (what the model must see): film, WB mode, shift, Kelvin, DR, tones, colour, clarity,
    Color Chrome, FX Blue."""
    return json.dumps([r["film"], r["wb"], r["wb_red"], r["wb_blue"], r["wb_kelvin"], r["dynamic_range"],
                       r["highlight"], r["shadow"], r["color"], r["clarity"], r["color_chrome"],
                       r["color_chrome_fx_blue"]])


EDITORS = re.compile(r"lightroom|capture ?one|photoshop|darktable|rawtherapee|gimp|affinity|luminar|dxo|on1|"
                     r"snapseed|photomator|pixelmator|paint\.net|photoscape|acdsee|silkypix|nik |topaz|"
                     r"camera raw|irfan|imagemagick|picasa|apple photos|iphoto|fastone|xnview|digikam|"
                     r"gwenview|krita|exiftool|photos ?\d|adobe|canva|picsart|vsco|lr classic|"
                     r"fujifilm x raw studio|x raw studio|raw file converter", re.I)
CAMERA_SW = re.compile(r"^Digital Camera X-(E5|T5) Ver", re.I)


def trust_of(tags, software, model):
    """camera: the camera's own firmware string, X-E5 / X-T5, every recipe tag present and mappable.
    edited: names an editor, or the maker notes are missing. unknown: anything else (not counted either way)."""
    sw = software or ""
    if EDITORS.search(sw):
        return "edited"
    if tags.get("FilmMode") is None or tags.get("Saturation") is None:
        return "edited"
    if CAMERA_SW.match(sw) and model in ("X-E5", "X-T5") and all(tags.get(k) is not None for k in RECIPE_TAGS
                                                              if k != "ColorTemperature") \
            and to_recipe(tags) is not None:
        return "camera"
    return "unknown"


# ---------------------------------------------------------------- licences
def licence_ok(short, url):
    s = (short or "").strip()
    u = (url or "").lower()
    if re.search(r"\b(nc|nd)\b|-nc|-nd|noncommercial|no ?derivatives", s, re.I) or "/by-nc" in u or "/by-nd" in u:
        return False
    if re.match(r"^(cc[- ]by(-sa)?\b|cc[- ]0|cc0|public domain|pd\b|pd-|cc zero)", s, re.I):
        return True
    return False


# ---------------------------------------------------------------- HTTP
def http(url, params=None, binary=False, tries=12, headers=None):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    delay = 2
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity", **(headers or {})})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if binary:
                return data
            j = json.loads(data)
            if "error" in j and j["error"].get("code") == "maxlag":
                time.sleep(max(5, int(j["error"].get("lag", 5))))
                continue
            return j
        except urllib.error.HTTPError as e:
            wait = e.headers.get("Retry-After") if e.headers else None
            if e.code in (404, 403, 410):
                raise
            # 429 on upload.wikimedia.org advertises Retry-After 600; honour Retry-After (600 s)
            time.sleep(int(wait) if e.code == 429 and wait and wait.isdigit() else delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            time.sleep(delay)
        delay = min(delay * 2, 200)
    raise RuntimeError("giving up on " + url)


def strip_html(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def cmd_list():
    os.makedirs(ROOT, exist_ok=True)
    out = {}
    for cat in CATS:
        cont = {}
        while True:
            p = {"action": "query", "format": "json", "maxlag": 5, "generator": "categorymembers", "gcmtitle": cat,
                 "gcmtype": "file", "gcmlimit": 50, "prop": "imageinfo",
                 "iiprop": "url|size|mime|user|timestamp|extmetadata", "iiextmetadatafilter":
                 "LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|ObjectName", **cont}
            j = http(API, p)
            for pg in j.get("query", {}).get("pages", {}).values():
                ii = (pg.get("imageinfo") or [{}])[0]
                em = ii.get("extmetadata", {})
                v = lambda k: (em.get(k) or {}).get("value")
                out[pg["title"]] = {"title": pg["title"], "category": cat, "url": ii.get("url"),
                                    "page_url": ii.get("descriptionurl"), "size": ii.get("size", 0),
                                    "mime": ii.get("mime"), "user": ii.get("user"),
                                    "author": strip_html(v("Artist")) or None,
                                    "license": v("LicenseShortName"), "license_url": v("LicenseUrl")}
            if "continue" not in j:
                break
            cont = j["continue"]
            time.sleep(0.3)
        print(cat, sum(1 for x in out.values() if x["category"] == cat), "files", flush=True)
    items = sorted(out.values(), key=lambda x: x["title"])
    json.dump(items, open(INDEX, "w"), indent=0)
    tot = sum(x["size"] for x in items)
    ok = [x for x in items if licence_ok(x["license"], x["license_url"])]
    print(f"{len(items)} files, {tot / 1e9:.2f} GB of originals; {len(ok)} with a reusable licence, "
          f"{sum(x['size'] for x in ok) / 1e9:.2f} GB")
    print(Counter(x["license"] for x in items).most_common(15))


def cmd_meta():
    """MediaWiki already stores Software / Model / DateTimeOriginal / pixel size for every file: read them from the API
    (no download) so that only files from the camera's own firmware are fetched."""
    items = json.load(open(INDEX))
    for i in range(0, len(items), 40):
        chunk = items[i:i + 40]
        if all("software" in x for x in chunk):
            continue
        j = http(API, {"action": "query", "format": "json", "maxlag": 5, "prop": "imageinfo",
                       "iiprop": "metadata|size", "titles": "|".join(x["title"] for x in chunk)})
        by = {}
        for pg in j["query"]["pages"].values():
            ii = (pg.get("imageinfo") or [{}])[0]
            m = {d["name"]: d["value"] for d in ii.get("metadata") or [] if isinstance(d.get("value"), (str, int, float))}
            by[pg["title"]] = {"software": m.get("Software") or "", "api_model": m.get("Model"), "width": ii.get("width"),
                               "height": ii.get("height")}
        norm = {t.replace("_", " "): v for t, v in by.items()}
        for x in chunk:
            x.update(norm.get(x["title"].replace("_", " "), {"software": ""}))
        json.dump(items, open(INDEX, "w"), indent=0)
        print(i + len(chunk), "/", len(items), flush=True)
        time.sleep(1)
    print(Counter((x.get("software") or "")[:34] for x in items).most_common(25))


# ---------------------------------------------------------------- fetch
def free_gb():
    return shutil.disk_usage(os.path.expanduser("~")).free / 1e9


def stored_bytes():
    n = 0
    if os.path.isdir(IMG):
        for f in os.listdir(IMG):
            n += os.path.getsize(f"{IMG}/{f}")
    return n


def safe_name(title):
    base = re.sub(r"^File:", "", title)
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.splitext(base)[0])[:80]
    return base + "-" + hashlib.sha1(title.encode()).hexdigest()[:8] + ".jpg"


lock = threading.Lock()


def log_skip(item, why):
    with lock:
        with open(SKIPPED, "a") as f:
            f.write(json.dumps({"title": item["title"], "why": why}) + "\n")


def process(item):
    from PIL import Image, ImageOps
    name = safe_name(item["title"])
    tmp = f"{TMP}/{name}.orig"
    try:
        # Wikimedia throttles whole originals hard (HTTP 429), so: the first 256 kB of the original (all of the EXIF
        # incl. maker notes) and Wikimedia's own 1920 px rendering for the pixels, then our resize to 1600 px.
        try:
            head = http(item["url"].split("?")[0], binary=True, headers={"Range": "bytes=0-262143"})
        except urllib.error.HTTPError as e:
            return log_skip(item, f"download failed HTTP {e.code}")
        with open(tmp, "wb") as f:
            f.write(head)
        r = subprocess.run(["exiftool", "-j", "-n", "-G1", "-struct", "-api", "LargeFileSupport=1", tmp],
                           capture_output=True, text=True, timeout=120)
        try:
            ex = json.loads(r.stdout)[0]
        except Exception:
            return log_skip(item, "exiftool failed")
        # group-prefixed -> plain name for the tags we need
        plain = {}
        for k, v in ex.items():
            g, _, n = k.partition(":")
            if g == "FujiFilm" and n in RECIPE_TAGS + EXTRA_TAGS:
                plain[n] = v
        get = lambda k: ex.get(k)
        model, sw = get("IFD0:Model"), get("IFD0:Software")
        dto = get("ExifIFD:DateTimeOriginal") or get("Composite:SubSecDateTimeOriginal")
        if not model or "FUJI" not in str(get("IFD0:Make") or "").upper():
            return log_skip(item, f"not a Fujifilm file (Model {model})")
        trust = trust_of(plain, sw, model)
        try:
            w = item.get("width") or 0
            if w > 1920:
                base, rest = item["url"].split("?")[0].split("/commons/")
                pix = http(f"{base}/commons/thumb/{rest}/1920px-{urllib.parse.quote(rest.split('/')[-1], safe='%')}", binary=True)
            else:
                pix = http(item["url"].split("?")[0], binary=True)
            im = Image.open(io.BytesIO(pix))
            im.draft("RGB", (LONG_SIDE * 2, LONG_SIDE * 2))
            icc = im.info.get("icc_profile")
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((LONG_SIDE, LONG_SIDE), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=92, icc_profile=icc) if icc else im.save(buf, "JPEG", quality=92)
        except Exception as e:
            return log_skip(item, f"image decode failed: {type(e).__name__}")
        exif_keep = {k: v for k, v in ex.items()
                     if not k.startswith(("File:", "ExifTool:", "System:", "SourceFile")) and not (isinstance(v, str) and len(v) > 300)}
        row = {"title": item["title"], "page_url": item["page_url"], "author": item["author"] or item.get("user"),
               "uploader": item.get("user"), "license": item["license"], "license_url": item["license_url"],
               "category": item["category"], "Model": model, "DateTimeOriginal": dto, "Software": sw,
               "recipe_tags": plain, "trust": trust, "recipe": to_recipe(plain) if plain.get("FilmMode") is not None else None,
               "file": name, "bytes": buf.tell(), "orig_bytes": item["size"], "exif": exif_keep}
        with lock:
            with open(f"{IMG}/{name}", "wb") as f:
                f.write(buf.getvalue())
            with open(MANIFEST, "a") as f:
                f.write(json.dumps(row) + "\n")
    except Exception as e:
        log_skip(item, f"error {type(e).__name__}: {e}")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def cmd_fetch():
    import PIL  # fail fast; run with: uv run --no-project --with pillow python -I wild.py fetch
    os.makedirs(IMG, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    for f in os.listdir(TMP):
        os.remove(f"{TMP}/{f}")
    items = json.load(open(INDEX))
    done = set()
    for p in (MANIFEST, SKIPPED):
        if os.path.exists(p):
            done |= {json.loads(l)["title"] for l in open(p) if l.strip()}
    todo = []
    for it in items:
        if it["title"] in done:
            continue
        if not licence_ok(it["license"], it["license_url"]):
            log_skip(it, f"licence not reusable: {it['license']}")
            continue
        if not CAMERA_SW.match(it.get("software") or ""):
            log_skip(it, f"edited or not camera firmware per API Software: {(it.get('software') or '(none)')[:40]}")
            continue
        if it["mime"] != "image/jpeg":
            log_skip(it, f"not a JPEG: {it['mime']}")
            continue
        todo.append(it)
    # Wikimedia lets only a few originals through per ten minutes, so the order matters: authors with few files first,
    # the big ones (one author has most of the camera-firmware files) spread over their whole list, bursts last.
    cnt = Counter((x["author"] or "").lower() for x in items if CAMERA_SW.match(x.get("software") or ""))
    todo.sort(key=lambda x: (cnt[(x["author"] or "").lower()] > 20, cnt[(x["author"] or "").lower()] > 60,
                             hashlib.sha1(x["title"].encode()).hexdigest()))
    print(len(todo), "to fetch", flush=True)
    BATCH = 20
    for i in range(0, len(todo), BATCH):
        if free_gb() < MIN_FREE_GB:
            print(f"STOP: only {free_gb():.1f} GB free (< {MIN_FREE_GB})")
            return
        if stored_bytes() >= CAP_BYTES:
            print("STOP: 3 GB cap reached")
            return
        for it in todo[i:i + BATCH]:
            process(it)
            time.sleep(45)
        print(f"{i + len(todo[i:i + BATCH])}/{len(todo)} stored {stored_bytes() / 1e6:.0f} MB, free {free_gb():.0f} GB",
              flush=True)
    print("done")


# ---------------------------------------------------------------- cases
def hashed(author):
    return hashlib.sha256(("wild|" + (author or "").strip().lower()).encode()).hexdigest()[:12]


def moment(dto):
    try:
        return datetime.strptime(str(dto)[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def pick_refs(rows, rng):
    """3 photos with at least 2 moments over 10 minutes apart; None if impossible."""
    rows = [r for r in rows if moment(r["DateTimeOriginal"]) is not None]
    rows.sort(key=lambda r: moment(r["DateTimeOriginal"]))
    # clusters: new moment when more than 10 min after the previous
    clusters, last = [], None
    for r in rows:
        t = moment(r["DateTimeOriginal"])
        if last is None or t - last > 600:
            clusters.append([])
        clusters[-1].append(r)
        last = t
    if len(clusters) < 2 or len(rows) < 3:
        return None
    for _ in range(50):
        pick = rng.sample(rows, 3)
        ts = sorted(moment(r["DateTimeOriginal"]) for r in pick)
        if ts[-1] - ts[0] > 600:
            return pick
    return None


def load_rows():
    return [json.loads(l) for l in open(MANIFEST) if l.strip()]


def cmd_cases():
    rng = random.Random(SEED)
    rows = [r for r in load_rows() if r["trust"] == "camera" and r["recipe"]]
    groups = defaultdict(list)
    for r in rows:
        groups[(hashed(r["author"]), look_key(r["recipe"]))].append(r)
    cands = []
    for (ph, key), rs in sorted(groups.items()):
        refs = pick_refs(rs, rng)
        if refs:
            cands.append((ph, key, rs, refs))
    rng.shuffle(cands)
    per_ph, per_rec, cases = Counter(), Counter(), []
    for ph, key, rs, refs in cands:
        if per_ph[ph] >= 3 or per_rec[key] >= 8:
            continue
        per_ph[ph] += 1
        per_rec[key] += 1
        recipe = Counter(json.dumps(r["recipe"], sort_keys=True) for r in rs).most_common(1)[0][0]
        cases.append({"id": "wild-%03d" % (len(cases) + 1), "recipe": json.loads(recipe),
                      "refs": [f"{IMG}/{r['file']}" for r in refs], "photographer": ph,
                      "source_urls": [r["page_url"] for r in refs], "group_size": len(rs)})
    json.dump(cases, open(CASES, "w"), indent=1)
    print(len(cases), "cases;", len(cands), "candidate groups")
    print("by film", Counter(c["recipe"]["film"] for c in cases).most_common())
    print("by wb", Counter(c["recipe"]["wb"] for c in cases).most_common())


def cmd_report():
    rows = load_rows()
    print(len(rows), "kept;", Counter(r["trust"] for r in rows), "model", Counter(r["Model"] for r in rows))
    print("stored", sum(r["bytes"] for r in rows) / 1e6, "MB")
    if os.path.exists(SKIPPED):
        print("skipped", Counter(re.sub(r":.*", "", json.loads(l)["why"]) for l in open(SKIPPED)).most_common())
    print("software", Counter((r["Software"] or "")[:40] for r in rows).most_common(15))


if __name__ == "__main__":
    {"list": cmd_list, "meta": cmd_meta, "fetch": cmd_fetch, "cases": cmd_cases, "report": cmd_report}[sys.argv[1]]()
