"""Télécharge une photo libre (Wikimedia Commons) par lieu, avec auteur et licence.
Lancé par GitHub Actions (.github/workflows/rome-photos.yml)."""
import json, os, re, time, urllib.parse, urllib.request
UA = {"User-Agent": "RomeGuide/1.0 (https://isco2905.github.io/rome/)"}
HERE = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(HERE, "photos.json"), encoding="utf-8"))
out_dir = os.path.join(HERE, "img")
os.makedirs(out_dir, exist_ok=True)

def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:
            print("  retry", attempt + 1, e)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("failed: " + url)

def api(host, **p):
    p.update(format="json", formatversion="2")
    for attempt in range(5):
        d = json.loads(get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(p)))
        if "query" in d:
            return d
        print("  api error", d.get("error", d)); time.sleep(10 * (attempt + 1))
    raise RuntimeError("api failed")

def commons_info(fname):
    d = api("commons.wikimedia.org", action="query", titles="File:" + fname, prop="imageinfo",
            iiprop="url|extmetadata|mime", iiurlwidth="1000")
    pg = d["query"]["pages"][0]
    if pg.get("missing") or "imageinfo" not in pg:
        return None
    ii = pg["imageinfo"][0]
    if ii.get("mime") != "image/jpeg":
        return None
    md = ii.get("extmetadata", {})
    clean = lambda v: re.sub(r"<[^>]+>", "", (md.get(v, {}) or {}).get("value", "")).strip()
    return {"thumb": ii.get("thumburl") or ii["url"], "page": ii["descriptionurl"],
            "artist": clean("Artist")[:80], "license": clean("LicenseShortName")}

def from_article(lang, title):
    d = api(f"{lang}.wikipedia.org", action="query", titles=title.replace("_", " "), redirects="1",
            prop="pageimages", piprop="name")
    pg = d["query"]["pages"][0]
    name = pg.get("pageimage")
    return commons_info(name) if name and not name.lower().endswith(".svg") else None

def from_search(q):
    d = api("commons.wikimedia.org", action="query", list="search", srsearch=q + " filetype:bitmap",
            srnamespace="6", srlimit="5")
    for hit in d["query"]["search"]:
        info = commons_info(hit["title"].split(":", 1)[1])
        if info:
            return info
    return None

credits = {}
for pid, c in cfg.items():
    info = None
    for lang, t in c["wp"]:
        try:
            info = from_article(lang, t)
        except Exception as e:
            print(pid, "article error", e)
        if info: break
    if not info and c["q"]:
        try:
            info = from_search(c["q"])
        except Exception as e:
            print(pid, "search error", e)
    if not info:
        print(pid, "no photo"); continue
    try:
        data = get(info["thumb"])
        open(os.path.join(out_dir, pid + ".jpg"), "wb").write(data)
        credits[pid] = {"page": info["page"], "artist": info["artist"], "license": info["license"]}
        print(pid, "ok", info["page"])
    except Exception as e:
        print(pid, "download error", e)
    time.sleep(3)

import glob
for f in glob.glob(os.path.join(out_dir, "*.jpg")):
    if os.path.basename(f)[:-4] not in credits: os.remove(f)
json.dump(credits, open(os.path.join(out_dir, "credits.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(credits), "photos")
