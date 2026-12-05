# -*- coding: utf-8 -*-
"""
Harvest circuit centrelines from OpenStreetMap, checked against the lengths
this database already holds.

    python3 tools/osm_geometry.py --resolve   # find Wikidata ids, check them
    python3 tools/osm_geometry.py             # fetch geometry for admitted ids
    python3 tools/osm_geometry.py --only long-beach   # refetch named rows only

Reads:   data/circuits.py     CIRCUITS, LAYOUTS, and the admitted WIKIDATA map
Writes:  harvest/circuit_wikidata.txt  (--resolve) candidate ids and their checks
         harvest/circuit_geometry.txt  the accepted centrelines
         harvest/circuit_geometry.log  every circuit, and why it was refused

Not Overpass
------------
Every Overpass mirror tried - overpass-api.de, overpass.kumi.systems,
overpass.private.coffee - is unreachable from the environment this was
written in. The plain OSM API is not, so a circuit is addressed by its
*relation id* rather than by a bounding-box query. That is the better shape
anyway: a bbox returns whatever happens to be inside a rectangle, while a
relation id names one object and returns it reproducibly.

The relation id comes from Wikidata (P402), which is CC0 and places no
obligation on anything. Wikidata brokers the identifier; OSM supplies the
geometry; this database supplies the number that decides whether to keep it.

Why the length check is the whole point
---------------------------------------
A circuit relation is not an ordered ring. Its members include the pit lane,
and summing them naively double-counts. Monaco, relation 148194:

    all 42 member ways                    3.745 km   +12.2%
    excluding role=pit_lane (0.357 km)    3.388 km    +1.5%
    published, already in this database   3.337 km

A naive implementation stores 3.745 and is wrong by 408 metres, and nothing
about the number looks wrong on its own. What catches it is `length_km`,
which this database held before OSM was ever consulted. So the rule is:
exclude the pit lane, measure, compare, and refuse anything outside
tolerance rather than storing it with a caveat.

Geometry belongs to a layout, not to a circuit
----------------------------------------------
Monza 1955 is not Monza 2026, and `circuit_layouts` already keeps them apart
with their own lengths. OSM maps what is on the ground now, so a trace can
only ever be the CURRENT layout. Wikidata does model historic layouts as
separate entities - "Circuit de Monaco Grand Prix Circuit (1929-1972)" is
Q66712049, with its own length and date range - but those entities carry no
coordinates and no relation id. There is no geometry source for a layout that
no longer exists.

So a trace is attached to the layout that covers the present day where the
circuit has a layout timeline, and to the circuit alone where it does not.
Historic layouts get nothing, which is the correct answer rather than a gap.
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HARVEST = os.path.join(ROOT, "harvest")
sys.path.insert(0, ROOT)

WD_API = "https://www.wikidata.org/w/api.php"
OSM_REL = "https://api.openstreetmap.org/api/0.6/relation/{}/full.json"
UA = ("formula-1-data/2.14 (https://github.com/Alex-Farley/formula-1-data; "
      "circuit centreline harvest)")

DELAY = 1.0

# Wikidata labels a country the way its article is titled; this database uses
# the short form the sport uses. Only cases actually seen in the candidate
# sweep are listed - a general-purpose country table is not the job here.
COUNTRY_ALIASES = {
    "people's republic of china": "china",
    "united states of america": "united states",
    "kingdom of the netherlands": "netherlands",
    "kingdom of spain": "spain",
    "republic of korea": "south korea",
    "south korea": "south korea",
}

# Half-width of the bounding box drawn round a circuit's coordinates when
# Wikidata has no relation id. 0.03 degrees is about 3.3 km north-south and
# less east-west; big enough to contain any Grand Prix circuit centred on its
# own coordinates, small enough that the OSM map call stays a few megabytes.
# The OSM map call refuses a box containing more than 50,000 nodes, and a
# circuit inside a city hits that easily - Suzuka does. The box only has to
# TOUCH the circuit for its relation to be listed (the geometry is fetched
# separately by id), so shrinking is free and these are tried in order.
BBOX_PADS = (0.03, 0.018, 0.010, 0.005, 0.002)

OSM_MAP = ("https://api.openstreetmap.org/api/0.6/map.json"
           "?bbox={w:.5f},{s:.5f},{e:.5f},{n:.5f}")

# Wikidata units for P2043 (length). Anything else and the stated length
# cannot be compared, so the candidate is refused rather than guessed at.
UNITS = {"Q11573": 0.001,      # metre
         "Q828224": 1.0,       # kilometre
         "Q253276": 1.609344}  # mile

# How far a measured or stated length may sit from the published figure.
# 2% accepts Monaco's pit-lane-excluded 3.388 against a published 3.337 and
# rejects the naive 3.745. It is deliberately not looser than that: the
# failure this guards against overshot by 12%.
TOLERANCE = 0.02

# The identity check on a Wikidata candidate is stated length and country.
# Length alone would admit any circuit of about the right size; country alone
# would admit any circuit in the right nation. Together they constrain which
# circuit the entity is, which is the thing being decided.
IDENT_TOLERANCE = 0.02

GEOM_COLUMNS = ["circuit_id", "layout_key", "wikidata_id", "osm_relation",
                "measured_km", "published_km", "delta_pct", "node_count",
                "osm_timestamp", "centreline"]


# ------------------------------------------------------------------ http

def _get_status(url, delay=DELAY, timeout=60):
    """(http status, body). The status matters: a 400 from the OSM map call
    means the box was too big, which is a retry with a smaller one rather
    than a failure."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            time.sleep(delay)
            return r.status, data
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return e.code, None
            if e.code in (429, 503) and attempt < 5:
                time.sleep(5 * (attempt + 1))
                continue
            return e.code, None
        except Exception:
            if attempt < 5:
                time.sleep(5 * (attempt + 1))
                continue
            return 0, None
    return 0, None


def _get(url, delay=DELAY, timeout=60):
    return _get_status(url, delay, timeout)[1]


def wd(**params):
    params.setdefault("format", "json")
    url = WD_API + "?" + urllib.parse.urlencode(params)
    raw = _get(url)
    return json.loads(raw.decode("utf-8")) if raw else {}


# ------------------------------------------------------------- geometry

def haversine(a, b):
    """Metres between two (lat, lon) pairs on the IUGG mean-radius sphere."""
    R = 6371008.8
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def way_length(coords):
    return sum(haversine(coords[i], coords[i + 1])
               for i in range(len(coords) - 1))


def relation_geometry(relation_id):
    """(centreline, metres, node_count, timestamp) for an OSM circuit relation.

    The pit lane is excluded by member role. It is tagged highway=raceway like
    the track itself, so nothing about the way distinguishes it - only its
    role in the relation does, which is why this reads members rather than
    ways.
    """
    raw = _get(OSM_REL.format(relation_id))
    if raw is None:
        return None, 0.0, 0, None
    doc = json.loads(raw.decode("utf-8"))
    els = doc.get("elements", [])
    rels = [e for e in els if e["type"] == "relation"]
    if not rels:
        return None, 0.0, 0, None
    rel = rels[0]
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in els if e["type"] == "node"}
    ways = {e["id"]: e for e in els if e["type"] == "way"}

    lines, total = [], 0.0
    for m in rel.get("members", []):
        if m["type"] != "way" or m.get("role") == "pit_lane":
            continue
        w = ways.get(m["ref"])
        if not w:
            continue
        coords = [nodes[n] for n in w["nodes"] if n in nodes]
        if len(coords) < 2:
            continue
        lines.append(coords)
        total += way_length(coords)

    if not lines:
        return None, 0.0, 0, None

    geo = {"type": "MultiLineString",
           # GeoJSON is lon,lat. Writing lat,lon here would put every circuit
           # in the wrong hemisphere and still measure the right length, so
           # nothing downstream would catch it.
           "coordinates": [[[round(lon, 6), round(lat, 6)]
                            for lat, lon in line] for line in lines]}
    n = sum(len(l) for l in lines)
    return geo, total, n, rel.get("timestamp")


# ------------------------------------------------------------- data side

def same_country(a, b):
    a = COUNTRY_ALIASES.get((a or "").strip().lower(), (a or "").strip().lower())
    b = COUNTRY_ALIASES.get((b or "").strip().lower(), (b or "").strip().lower())
    return bool(a) and a == b


def circuit_relations_near(lat, lon):
    """OSM relation ids tagged as a motor-racing circuit near a point.

    Wikidata's P402 covers only 7 of the 80 circuits here, so for the rest the
    relation has to be found some other way. A bounding box drawn round the
    coordinates Wikidata DOES have returns every element inside it; the ones
    that matter are relations tagged type=circuit, which is how OSM models a
    track as a whole rather than as a set of roads.

    Nothing here decides anything. Every candidate this returns still has to
    measure to the length this database already holds, and that is what
    settles which relation - if any - is the circuit.
    """
    for pad in BBOX_PADS:
        url = OSM_MAP.format(w=lon - pad, s=lat - pad,
                             e=lon + pad, n=lat + pad)
        code, raw = _get_status(url, timeout=120)
        if code == 400:
            continue                      # too many nodes; try a smaller box
        if raw is None:
            return []
        try:
            doc = json.loads(raw.decode("utf-8"))
        except Exception:
            return []
        out = []
        for e in doc.get("elements", []):
            if e.get("type") != "relation":
                continue
            tags = e.get("tags", {}) or {}
            name = tags.get("name") or ""
            if tags.get("type") == "circuit" or tags.get("sport") == "motor":
                out.append((e["id"], name))
        if out:
            return out
    return []


def load_circuits():
    from data import circuits as C
    out = {}
    for row in C.CIRCUITS:
        out[row[0]] = {"id": row[0], "name": row[1], "official": row[2],
                       "country": row[4], "length_km": row[8],
                       "last_gp": row[7]}
    return out


def current_layout(circuit_id):
    """The layout_key covering the present day, or None if there is no timeline.

    A trace is only ever of what is on the ground now, so it may only be
    attached to a layout that is still current. A circuit whose timeline ends
    in the past gets no layout key and no geometry.
    """
    from data import circuits as C
    if circuit_id in C.TRACE_NOT_CURRENT_LAYOUT:
        return None                          # declared: the trace is another shape
    best = None
    for row in C.LAYOUTS:
        cid, key, _name, frm, to = row[0], row[1], row[2], row[3], row[4]
        by_year = row[5] if len(row) > 5 else 1
        if cid != circuit_id or not by_year:
            continue
        if to is None:                       # open-ended: still in use
            return key
        if best is None or (frm or 0) > best[0]:
            best = ((frm or 0), key)
    return None                              # a closed timeline is historic


# -------------------------------------------------------------- resolve

def resolve():
    """Find a Wikidata entity and an OSM relation for each circuit, and MEASURE.

    Identity is settled by the geometry, not by a label. A candidate is
    admissible when it is in the right country and its traced centreline
    measures to the length this database already holds. A stated length on
    Wikidata is corroboration where it exists and is missing for a third of
    these circuits; a measured one is the thing being stored, so it is the
    thing that has to agree.

    Nothing here is used until it is admitted by hand in data/circuits.py.
    """
    circuits = load_circuits()
    rows = []

    for cid, c in sorted(circuits.items()):
        seen = []
        for term in [t for t in (c["official"], c["name"]) if t]:
            d = wd(action="wbsearchentities", search=term, language="en",
                   limit=5, type="item")
            for hit in d.get("search", []):
                if hit["id"] not in seen:
                    seen.append(hit["id"])
        if not seen:
            print(f"  {cid}: no Wikidata hit", flush=True)
            continue

        d = wd(action="wbgetentities", ids="|".join(seen[:8]),
               props="claims|labels", languages="en")
        ents = d.get("entities", {})

        # Resolve every country item referenced, in one call.
        cids = {cl["mainsnak"].get("datavalue", {}).get("value", {}).get("id")
                for e in ents.values()
                for cl in (e.get("claims", {}).get("P17") or [])}
        cids.discard(None)
        countries = {}
        if cids:
            cd = wd(action="wbgetentities", ids="|".join(sorted(cids)),
                    props="labels", languages="en")
            for q, e in cd.get("entities", {}).items():
                countries[q] = e.get("labels", {}).get("en", {}).get("value")

        # Only entities in the right country are worth measuring. That check
        # is cheap and it keeps the OSM traffic down to circuits that could
        # plausibly be this one.
        candidates = []
        for qid in seen[:8]:
            e = ents.get(qid)
            if not e:
                continue
            claims = e.get("claims", {})
            label = e.get("labels", {}).get("en", {}).get("value")

            country = None
            for cl in (claims.get("P17") or []):
                country = countries.get(
                    cl["mainsnak"].get("datavalue", {}).get("value", {}).get("id"))
                break
            if not same_country(country, c["country"]):
                continue

            stated_km = None
            for cl in (claims.get("P2043") or []):
                v = cl["mainsnak"].get("datavalue", {}).get("value", {})
                unit = (v.get("unit") or "").rsplit("/", 1)[-1]
                if unit in UNITS:
                    stated_km = abs(float(v["amount"])) * UNITS[unit]
                    break

            rels = []
            for cl in (claims.get("P402") or []):
                v = cl["mainsnak"].get("datavalue", {}).get("value")
                if v:
                    rels.append((int(v), "P402"))

            coord = None
            for cl in (claims.get("P625") or []):
                v = cl["mainsnak"].get("datavalue", {}).get("value", {})
                if v.get("latitude") is not None:
                    coord = (v["latitude"], v["longitude"])
                    break

            candidates.append({"qid": qid, "label": label, "country": country,
                               "stated_km": stated_km, "rels": rels,
                               "coord": coord})

        if not candidates:
            print(f"  {cid}: no candidate in {c['country']}", flush=True)
            continue

        published = c["length_km"]
        best = [None]

        def measure(cand, rel, how):
            """Trace one relation and record what it measured. Returns True
            if it agrees with the length this database holds."""
            geo, metres, nodes, ts = relation_geometry(rel)
            if geo is None:
                return False
            measured = metres / 1000.0
            delta = ((measured - published) / published) if published else None
            ok = delta is not None and abs(delta) <= TOLERANCE
            rows.append({
                "circuit_id": cid, "wikidata_id": cand["qid"],
                "label": cand["label"] or "", "osm_relation": rel,
                "found_by": how,
                "stated_km": round(cand["stated_km"], 3) if cand["stated_km"] else "",
                "measured_km": round(measured, 3),
                "our_km": published if published else "",
                "delta_pct": round(delta * 100, 2) if delta is not None else "",
                "country": cand["country"] or "",
                "our_country": c["country"],
                "admissible": int(bool(ok)),
            })
            if ok and (best[0] is None or abs(delta) < best[0]):
                best[0] = abs(delta)
            return ok

        # Phase one: whatever Wikidata names outright.
        for cand in candidates:
            for rel, how in cand["rels"]:
                measure(cand, rel, how)

        # Phase two: look near the coordinates.
        #
        # This runs whenever phase one produced nothing that measured, NOT
        # merely when no P402 existed. Searching for "Suzuka International
        # Racing Course" offers the CITY of Suzuka first, and a city has a
        # P402 - its administrative boundary, 114 km round. Treating the
        # presence of any relation id as success would have stopped there and
        # left the circuit unfound. The length check caught the boundary; this
        # is what then goes and finds the track.
        if best[0] is None:
            tried = 0
            for cand in candidates:
                if not cand["coord"] or tried >= 2:
                    continue
                tried += 1
                for rel, name in circuit_relations_near(*cand["coord"])[:6]:
                    if measure(cand, rel, f"bbox:{name[:40]}"):
                        break
        best = best[0]
        if best is not None:
            print(f"  {cid}: admissible, best {best * 100:+.2f}%", flush=True)
        else:
            print(f"  {cid}: no relation measured to "
                  f"{published} km", flush=True)

    out = os.path.join(HARVEST, "circuit_wikidata.txt")
    cols = ["circuit_id", "wikidata_id", "label", "osm_relation", "found_by",
            "stated_km", "measured_km", "our_km", "delta_pct", "country",
            "our_country", "admissible"]
    with open(out, "w", encoding="utf-8") as f:
        f.write("# Generated by tools/osm_geometry.py --resolve on "
                + time.strftime("%Y-%m-%d") + ". Do not edit by hand.\n")
        f.write("# Wikidata (CC0) for ids and coordinates; OpenStreetMap "
                "(ODbL 1.0) for the geometry measured here.\n")
        f.write("# CANDIDATES ONLY - nothing is used until it is admitted in "
                "data/circuits.py WIKIDATA_CIRCUITS.\n")
        f.write("# admissible = right country AND the traced centreline "
                "measures to the length this database already holds.\n")
        f.write("# " + "|".join(cols) + "\n")
        for r in rows:
            f.write("|".join(str(r[c]) for c in cols) + "\n")

    ok = sum(r["admissible"] for r in rows)
    circuits_ok = len({r["circuit_id"] for r in rows if r["admissible"]})
    print(f"\n{len(rows)} measured candidates, {ok} admissible, covering "
          f"{circuits_ok} of {len(circuits)} circuits")
    print(f"wrote {out}")
# --------------------------------------------------------------- harvest

def _kept(path, only, header):
    """The lines of an earlier harvest file for every circuit NOT in `only`,
    byte for byte, keyed by circuit id - and its first `header` comment lines.

    A partial run must not move a row it was not asked to refetch: OSM is
    edited continuously, and a full run four weeks after the last one moves
    traces nobody meant to touch (PM-63)."""
    if not os.path.exists(path):
        raise SystemExit(f"--only needs an earlier {os.path.relpath(path, ROOT)} "
                         f"to keep the other rows from; run a full harvest first")
    head, kept = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                if len(head) < header:
                    head.append(line)
                continue
            if line and line.split("\t" if "\t" in line else "|", 1)[0] not in only:
                kept.append(line)
    return head, kept


def harvest(only=None):
    from data import circuits as C
    admitted = getattr(C, "WIKIDATA_CIRCUITS", {})
    if not admitted:
        raise SystemExit(
            "data/circuits.py has no WIKIDATA_CIRCUITS map. Run --resolve, "
            "read harvest/circuit_wikidata.txt, and admit the ids you accept.")
    if only:
        unknown = sorted(set(only) - set(admitted))
        if unknown:
            raise SystemExit(f"--only names {', '.join(unknown)}, not admitted "
                             f"in data/circuits.py WIKIDATA_CIRCUITS")

    circuits = load_circuits()
    rows, log = [], []

    for cid, admission in sorted(admitted.items()):
        if only and cid not in only:
            continue
        # The admitted entry names BOTH the entity and the relation, and the
        # relation is not looked up again here. P402 covers only seven of
        # these circuits; the rest were found by searching OpenStreetMap near
        # the coordinates Wikidata holds, and re-deriving from P402 would
        # silently drop two thirds of the register.
        qid, rel = admission
        c = circuits.get(cid)
        if not c:
            log.append(f"{cid}\tREFUSED\tnot a circuit in this database")
            continue

        geo, metres, nodes, ts = relation_geometry(rel)
        if geo is None:
            log.append(f"{cid}\tREFUSED\tOSM relation {rel} unreadable "
                       f"or has no member ways")
            continue

        layout_key = current_layout(cid)
        published = c["length_km"]
        # Where a layout timeline names the current configuration, its length
        # is the one to check against - it is the figure for the shape OSM
        # actually maps, and circuits.length_km may be a different era.
        if layout_key:
            for row in C.LAYOUTS:
                if row[0] == cid and row[1] == layout_key and row[6]:
                    published = row[6]
                    break
        if not published:
            log.append(f"{cid}\tREFUSED\tno published length to check against")
            continue

        measured = metres / 1000.0
        delta = (measured - published) / published
        if abs(delta) > TOLERANCE:
            log.append(f"{cid}\tREFUSED\tmeasured {measured:.3f} km against "
                       f"published {published:.3f} km, {delta * 100:+.1f}% "
                       f"- outside {TOLERANCE * 100:.0f}%")
            continue

        rows.append({
            "circuit_id": cid,
            "layout_key": layout_key or "",
            "wikidata_id": qid,
            "osm_relation": rel,
            "measured_km": round(measured, 4),
            "published_km": published,
            "delta_pct": round(delta * 100, 2),
            "node_count": nodes,
            "osm_timestamp": ts or "",
            "centreline": json.dumps(geo, separators=(",", ":")),
        })
        print(f"  {cid}: {measured:.3f} km vs {published:.3f} "
              f"({delta * 100:+.1f}%)", flush=True)

    out = os.path.join(HARVEST, "circuit_geometry.txt")
    log_path = os.path.join(HARVEST, "circuit_geometry.log")
    today = time.strftime("%Y-%m-%d")
    lines = ["|".join(str(r[c]) for c in GEOM_COLUMNS) for r in rows]
    log_lines = sorted(log) + [
        f"{r['circuit_id']}\tACCEPTED\trelation {r['osm_relation']}\t"
        f"{r['measured_km']} km ({r['delta_pct']:+}%)" for r in rows]
    stamp = "# Generated by tools/osm_geometry.py on " + today
    if only:
        # The first line keeps the date of the last full run and adds this
        # one, so the file still says which rows are older than which.
        head, kept = _kept(out, only, 1)
        if not head:
            raise SystemExit(f"{os.path.relpath(out, ROOT)} has no header line "
                             f"to keep; run a full harvest first")
        stamp = head[0].removesuffix(". Do not edit by hand.")
        clause = f"; {', '.join(sorted(only))} refetched on {today}"
        if not stamp.endswith(clause):     # a rerun the same day says it once
            stamp += clause
        lines = sorted(kept + lines, key=lambda x: x.split("|", 1)[0])
        _, kept_log = _kept(log_path, only, 0)
        refused = [x for x in kept_log + log_lines if "\tACCEPTED\t" not in x]
        accepted = [x for x in kept_log + log_lines if "\tACCEPTED\t" in x]
        log_lines = sorted(refused) + sorted(accepted)
    with open(out, "w", encoding="utf-8") as f:
        f.write(stamp + ". Do not edit by hand.\n")
        f.write("# Source: OpenStreetMap via api.openstreetmap.org, "
                "ODbL 1.0. Relation ids from Wikidata (CC0).\n")
        f.write("# Pit lane excluded by member role. Every row was measured "
                "and checked against the published length before it was "
                "written.\n")
        f.write("# " + "|".join(GEOM_COLUMNS) + "\n")
        for line in lines:
            f.write(line + "\n")

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("# Every admitted circuit, and why it was refused.\n")
        for line in log_lines:
            f.write(line + "\n")

    print(f"\naccepted {len(rows)} of {len(only or admitted)} "
          f"{'named' if only else 'admitted'} circuits")
    print(f"refused  {len(log)}  (see harvest/circuit_geometry.log)")
    print(f"wrote {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--resolve", action="store_true",
                    help="find and check Wikidata candidates, then stop")
    ap.add_argument("--only", metavar="CIRCUIT[,CIRCUIT]",
                    help="refetch only these admitted circuits and keep every "
                         "other row of the harvest files as it is")
    args = ap.parse_args()
    if args.resolve:
        resolve()
    else:
        harvest({c.strip() for c in args.only.split(",") if c.strip()}
                if args.only else None)


if __name__ == "__main__":
    main()
