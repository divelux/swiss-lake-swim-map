#!/usr/bin/env python3
"""Swiss Lake & River Swim Map: rebuild data/snapshot.json from Swiss open data listed on opendata.swiss.

Run:  python3 update.py
Python 3 standard library only.

Sources (all listed on opendata.swiss, terms of use "Open use" / "Open use. Must provide the source"):
  - FOEN/BAFU "Bathing water quality" (EEA classification of every Swiss bathing water), geo.admin.ch download
  - Canton of Zurich, Gesundheitsdirektion: "Badewasserqualität in öffentlichen Badeanstalten an Flüssen und Seen"
  - Canton of Zug: "Wasserqualität an Badeplätzen" (sites, E. coli, enterococci, assessment)
  - Canton of Thurgau: "Gewässerqualität an öffentlichen Badeplätzen im Kanton Thurgau" (results)
    and "Badegewässerqualität" (positions of the bathing sites, WFS)
  - Canton of Geneva: "Qualité de l'eau des plages genevoises du lac" (SITG)
The page reads the copy this script saves, so it works without asking five different servers from the browser.

(c) 2026 DIVELUX Inc. Code under the MIT License.
"""
import csv, io, json, math, re, struct, sys, unicodedata, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path

UA = {"User-Agent": "swiss-lake-swim-map/1.0 (+https://github.com/divelux/swiss-lake-swim-map)"}
OUT = Path(__file__).resolve().parent / "data" / "snapshot.json"
CKAN = "https://ckan.opendata.swiss/api/3/action/package_show?id="
ODS = "https://opendata.swiss/en/dataset/"

BAFU_ZIP = ("https://data.geo.admin.ch/ch.bafu.gewaesserschutz-badewasserqualitaet/"
            "gewaesserschutz-badewasserqualitaet/gewaesserschutz-badewasserqualitaet_2056.shp.zip")
BAFU_STAC = "https://data.geo.admin.ch/api/stac/v1/collections/ch.bafu.gewaesserschutz-badewasserqualitaet/items"
ZH_CSV = "https://daten.statistik.zh.ch/ogd/daten/ressourcen/KTZH_00000729_00003341.csv"
ZG = {"sites": "https://data.zg.ch/store/1/resource/1828", "ent": "https://data.zg.ch/store/1/resource/1835",
      "ec": "https://data.zg.ch/store/1/resource/1837", "assess": "https://data.zg.ch/store/1/resource/1841"}
TG_JSON = "https://data.tg.ch/api/v2/catalog/datasets/dfs-klf-1/exports/json"
TG_WFS = ("https://ows.geo.tg.ch/geofy_access_proxy/badegewaesserqualitaet"
          "?service=WFS&version=2.0.0&request=GetFeature&typeNames=ms:badeplaetze")
GE_QUERY = ("https://vector.sitg.ge.ch/arcgis/rest/services/ECO_PLAGES/FeatureServer/0/query"
            "?where=1%3D1&outFields=*&outSR=4326&f=geojson")

DATASETS = [  # key, opendata.swiss id
    ("bafu", "badegewasserqualitat1"),
    ("zh", "badewasserqualitat-in-offentlichen-badeanstalten-an-flussen-und-seen-im-kanton-zurich"),
    ("zg", "wasserqualitat-an-badeplatzen"),
    ("tg", "gewasserqualitat-an-offentlichen-badeplatzen-im-kanton-thurgau"),
    ("tgsites", "badegewasserqualitat"),
    ("ge", "qualite-de-leau-des-plages-genevoises-du-lac1"),
]
TERMS = {"terms_open": "Open use", "terms_by": "Open use. Must provide the source",
         "terms_ask": "Open use. Commercial use requires permission", "terms_by_ask": "Open use. Must provide the source. Commercial use requires permission"}
MATCH_M = 450  # a cantonal sampling point this close to a FOEN bathing water is treated as the same place
HIST = 6


def fetch(url, timeout=120):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def lv95(e, n):
    """Swiss LV95 (EPSG:2056) to WGS84, swisstopo approximation (about 1 m)."""
    y, x = (e - 2600000) / 1e6, (n - 1200000) / 1e6
    lon = 2.6779094 + 4.728982 * y + 0.791484 * y * x + 0.1306 * y * x * x - 0.0436 * y ** 3
    lat = 16.9023892 + 3.238272 * x - 0.270978 * y * y - 0.002528 * x * x - 0.0447 * y * y * x - 0.0140 * x ** 3
    return round(lat * 100 / 36, 6), round(lon * 100 / 36, 6)


def dist(a, b):
    k = math.pi / 180
    dx = (a[1] - b[1]) * k * math.cos((a[0] + b[0]) / 2 * k)
    return 6371000 * math.hypot(dx, (a[0] - b[0]) * k)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def csv_rows(raw):
    t = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    return list(csv.DictReader(io.StringIO(t)))


def iso(d):
    d = (d or "").strip()
    m = re.match(r"^(\d{2})[-./](\d{2})[-./](\d{4})", d)
    return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)) if m else d[:10]


# ---------- step classes: 1 best ... 4 worst ----------
def step_of(label):
    s = norm(label)
    if s in ("a",) or s.startswith(("ausgezeichnet", "excellent", "bonne")):
        return 1
    if s in ("b",) or s.startswith(("gut", "good", "moyenne")):
        return 2
    if s in ("c",) or s.startswith(("ausreichend", "sufficient", "peut etre")):
        return 3
    if s in ("d",) or s.startswith(("mangelhaft", "poor", "mauvaise", "polluee")):
        return 4
    return 0


EN = {"Ausgezeichnet": "Excellent", "Gut": "Good", "Ausreichend": "Sufficient", "Mangelhaft": "Poor",
      "Bonne": "Good", "Moyenne": "Average", "Peut être momentanément polluée": "May be temporarily polluted",
      "A": "Class A", "B": "Class B", "C": "Class C", "D": "Class D"}


# ---------- FOEN / BAFU ----------
def read_bafu():
    z = zipfile.ZipFile(io.BytesIO(fetch(BAFU_ZIP)))
    name = lambda ext: next(n for n in z.namelist() if n.lower().endswith(ext))
    shp, dbf = z.read(name(".shp")), z.read(name(".dbf"))
    try:
        enc = z.read(name(".cpg")).decode().strip() or "utf-8"
    except StopIteration:
        enc = "utf-8"
    enc = {"utf-8": "utf-8", "65001": "utf-8"}.get(enc.lower(), enc)
    pts, pos = [], 100
    while pos + 8 <= len(shp):
        clen = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        st = struct.unpack("<i", shp[pos + 8:pos + 12])[0]
        pts.append(struct.unpack("<2d", shp[pos + 12:pos + 28]) if st in (1, 11, 21) else None)
        pos += 8 + clen
    nrec, hlen, rlen = struct.unpack("<IHH", dbf[4:12])
    fields, p = [], 32
    while dbf[p] != 0x0D:
        fields.append((dbf[p:p + 11].split(b"\0")[0].decode(), dbf[p + 16]))
        p += 32
    recs = []
    for i in range(nrec):
        r = dbf[hlen + i * rlen: hlen + (i + 1) * rlen]
        if r[:1] == b"*":
            continue
        o, rec = 1, {}
        for fn, fl in fields:
            rec[fn.lower()] = r[o:o + fl].decode(enc, "replace").strip()
            o += fl
        rec["_pt"] = pts[i] if i < len(pts) else None
        recs.append(rec)
    return recs, [f[0] for f in fields]


def pick(rec, *keys):
    for k in keys:
        if rec.get(k):
            return rec[k]
    return ""


def bafu_waters():
    recs, fields = read_bafu()
    out = []
    for r in recs:
        if not r["_pt"]:
            continue
        e, n = r["_pt"]
        lat, lon = lv95(e, n) if e > 2e6 else (round(n, 6), round(e, 6))
        q = pick(r, "qualitaet_", "qualitaet", "quality", "qualite")
        cat = pick(r, "bwatercat", "category")
        out.append({
            "id": pick(r, "bwid", "id", "bw_id"), "name": pick(r, "bwname", "name"), "canton": pick(r, "canton", "kanton"),
            "muni": pick(r, "gemeinde", "municipal", "commune"), "water": pick(r, "nwunitname", "waterbody"),
            "cat": "river" if norm(cat) in ("r", "f") or norm(cat).startswith(("fluss", "riv", "fleuve")) else "lake",
            "lat": lat, "lon": lon, "eea": int(q) if q.isdigit() else 0, "eeaYear": pick(r, "year_bw", "year", "season"),
            "office": pick(r, "url", "link"), "src": ["bafu"],
        })
    if not out or not all(w["id"] and w["name"] for w in out):
        sys.exit("FOEN data: unexpected fields %s" % fields)
    return out


# ---------- cantons ----------
def zh_sites():
    rows = csv_rows(fetch(ZH_CSV))
    by = {}
    for r in rows:
        if not r.get("id") or not r.get("date"):
            continue
        by.setdefault(r["id"], []).append(r)
    out = []
    for sid, rs in by.items():
        rs.sort(key=lambda r: r["date"], reverse=True)
        r0 = rs[0]
        out.append({"key": "zh:" + sid, "name": r0["location"], "canton": "ZH", "lat": float(r0["lat"]), "lon": float(r0["long"]),
                    "hist": [{"d": iso(r["date"]), "lab": r["quality"], "st": step_of(r["quality"])} for r in rs[:HIST]], "src": "zh"})
    return out


def zg_sites():
    g = json.loads(fetch(ZG["sites"]))
    pos = {}
    for f in g["features"]:
        ring, c = [], f["geometry"]["coordinates"]
        while isinstance(c[0][0], list):
            c = c[0]
        e = sum(p[0] for p in c) / len(c); n = sum(p[1] for p in c) / len(c)
        pos[f["properties"]["probestellennummer"]] = (f["properties"]["probestelle"], lv95(e, n))
    vals = {}
    for k in ("ec", "ent"):
        for r in csv_rows(fetch(ZG[k])):
            v = (r.get("operator") or "") + (r.get("wert") or "")
            vals.setdefault(r["probestellennummer"], {}).setdefault(r["datum"], {})[k] = "n.d." if v.strip() in ("n.n.", "") else v
    assess = {}
    for r in csv_rows(fetch(ZG["assess"])):
        a = assess.get(r["probestellennummer"])
        if not a or r["datum"] > a["d"]:
            assess[r["probestellennummer"]] = {"d": r["datum"], "lab": r["wert"], "st": step_of(r["wert"]), "note": r.get("grenzwertverletzung", "")}
    out = []
    for sid, (nm, (lat, lon)) in pos.items():
        ds = sorted(vals.get(sid, {}).items(), reverse=True)
        hist = [{"d": d, "ec": v.get("ec", ""), "ie": v.get("ent", "")} for d, v in ds[:HIST]]
        out.append({"key": "zg:" + sid, "name": nm, "canton": "ZG", "lat": lat, "lon": lon, "hist": hist, "assess": assess.get(sid), "src": "zg"})
    return out


def tg_sites():
    """Thurgau: sample results (JSON) placed with the canton's WFS layer of bathing sites (same ps_id)."""
    gml = fetch(TG_WFS).decode("utf-8")
    pos = {}
    for m in re.finditer(r"<ms:badeplaetze\b.*?</ms:badeplaetze>", gml, re.S):
        x = m.group(0)
        pid = re.search(r"<ms:ps_id>([^<]+)<", x); xy = re.search(r"<gml:pos>([\d.]+) ([\d.]+)<", x)
        if pid and xy:
            pos[pid.group(1).strip()] = lv95(float(xy.group(1)), float(xy.group(2)))
    by = {}
    for r in json.loads(fetch(TG_JSON)):
        by.setdefault(str(r.get("psid")), []).append(r)
    out, missing = [], []
    for pid, rs in by.items():
        rs.sort(key=lambda r: r["erhebungsdatum"], reverse=True)
        if pid not in pos:
            missing.append(rs[0]["badeplatz"])
            continue
        lat, lon = pos[pid]
        out.append({"key": "tg:" + pid, "name": rs[0]["badeplatz"], "canton": "TG", "water": rs[0].get("gewaesser", ""), "lat": lat, "lon": lon,
                    "hist": [{"d": r["erhebungsdatum"][:10], "lab": r["qualitaetsklasse"], "st": step_of(r["qualitaetsklasse"])} for r in rs[:HIST]], "src": "tg"})
    if missing:
        print("Thurgau sites without a position:", missing, file=sys.stderr)
    return out


def ge_sites():
    g = json.loads(fetch(GE_QUERY))
    out = []
    for f in g["features"]:
        p = f["properties"]; lon, lat = f["geometry"]["coordinates"][:2]
        out.append({"key": "ge:" + str(p.get("CODE_PLAGE") or p.get("OBJECTID")), "name": p["NOM_PLAGE"], "canton": "GE",
                    "muni": p.get("NOM_COMMUNE", ""), "lat": round(lat, 6), "lon": round(lon, 6),
                    "hist": [{"d": iso(p.get("MISE_A_JOUR")), "lab": p["QUALITE"], "st": step_of(p["QUALITE"])}], "src": "ge"})
    return out


def meta():
    res = {}
    for key, pid in DATASETS:
        try:
            p = json.loads(fetch(CKAN + pid, 60))["result"]
        except Exception as e:  # metadata is nice to have; the data itself is already loaded
            print("metadata %s: %s" % (key, e), file=sys.stderr)
            res[key] = {"url": ODS + pid}
            continue
        g = lambda x: (x.get("en") or x.get("de") or x.get("fr") or x.get("it")) if isinstance(x, dict) else x
        lic = next((r.get("license") or r.get("rights") for r in p.get("resources", []) if r.get("license") or r.get("rights")), "")
        res[key] = {"title": g(p.get("title")), "publisher": g(p.get("organization", {}).get("title")),
                    "modified": (p.get("modified") or p.get("metadata_modified") or "")[:10], "url": ODS + p["name"],
                    "terms": TERMS.get(lic.split("#")[-1], lic.split("#")[-1]), "termsUrl": lic}
    return res


def main():
    waters = bafu_waters()
    extra = []

    def attach(site):
        best, bd = None, MATCH_M
        for w in waters:
            if w["canton"] == site["canton"]:
                d = dist((w["lat"], w["lon"]), (site["lat"], site["lon"]))
                if d < bd:
                    best, bd = w, d
        if best and "cant" not in best:
            best["cant"] = site
            best["src"].append(site["src"])
        else:
            extra.append({"id": site["key"], "name": site["name"], "canton": site["canton"], "muni": site.get("muni", ""), "water": site.get("water", ""),
                          "cat": "", "lat": site["lat"], "lon": site["lon"], "eea": None, "eeaYear": "", "office": "", "src": [site["src"]], "cant": site})

    for s in zh_sites() + zg_sites() + tg_sites() + ge_sites():
        attach(s)
    allw = waters + extra
    sources = meta()
    try:  # the FOEN download carries its own "data status" date (newer than the catalogue entry)
        it = json.loads(fetch(BAFU_STAC, 60))["features"][0]["properties"]
        sources.setdefault("bafu", {})["dataStatus"] = (it.get("datetime") or "")[:10]
    except Exception as e:
        print("STAC:", e, file=sys.stderr)
    for w in allw:
        c = w.get("cant")
        if c:
            h = c.get("hist") or []
            last = h[0] if h else None
            if c["src"] == "zg" and c.get("assess"):
                last = dict(c["assess"])
                if h:
                    last.update({"sd": h[0]["d"], "ec": h[0]["ec"], "ie": h[0]["ie"]})
            w["last"] = last
            w["hist"] = h
            w["cname"] = c["name"]
            del w["cant"]
    allw.sort(key=lambda w: (w["canton"], w["name"]))
    dates = [w["last"].get("sd") or w["last"]["d"] for w in allw if w.get("last")] + [h["d"] for w in allw for h in w.get("hist", [])]
    snap = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "newestSample": max(dates) if dates else None,
        "eeaYear": max((w["eeaYear"] for w in waters if w["eeaYear"]), default=""),
        "sources": sources,
        "waters": allw,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    from collections import Counter
    print("FOEN bathing waters:", len(waters), "EEA classes:", dict(Counter(w["eea"] for w in waters)))
    print("with cantonal results:", sum(1 for w in allw if w.get("last")), "by source:", dict(Counter(s for w in allw for s in w["src"][1:] + (w["src"] if w["eea"] is None else []))))
    print("cantonal-only spots:", len(extra))
    print("newest sample:", snap["newestSample"], "->", OUT)


if __name__ == "__main__":
    main()
