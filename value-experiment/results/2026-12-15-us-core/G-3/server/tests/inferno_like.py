"""For each loaded example resource and each US Core search parameter of its type, derive a search
value from the resource (the way Inferno does) and check the resource is found."""
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.parse

from client import req

B = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
PKG = os.path.join(os.path.dirname(__file__), "..", "us-core", "package")
cs = json.load(open(os.path.join(PKG, "CapabilityStatement-us-core-server.json")))
spdefs = {}
for f in glob.glob(os.path.join(PKG, "SearchParameter-*.json")):
    s = json.load(open(f))
    spdefs[(s["base"][0], s["code"])] = s


def nav(res, expr):
    expr = re.sub(r"\.where\(resolve\(\) is \w+\)", "", expr)
    expr = expr.replace("(", "").replace(")", "")
    out = []
    for alt in expr.split("|"):
        alt = alt.strip()
        alt = re.sub(r"\.as\w+$", "", alt)
        alt = re.sub(r" as \w+$", "", alt)
        parts = alt.split(".")[1:]
        if "where" in alt:
            continue
        cur = [res]
        for p in parts:
            nxt = []
            for c in cur:
                if not isinstance(c, dict):
                    continue
                keys = [k for k in c if k == p or (k.startswith(p) and len(k) > len(p) and k[len(p)].isupper())]
                for k in keys:
                    v = c[k]
                    nxt.extend(v if isinstance(v, list) else [v])
            cur = nxt
        out.extend(cur)
    return out


def shift(s, days):
    if len(s) == 4:
        s += "-01-01"
    elif len(s) == 7:
        s += "-01"
    if "T" in s:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    else:
        d = dt.datetime.fromisoformat(s)
    return (d + dt.timedelta(days=days)).isoformat()


def value_for(el, ptype):
    if ptype == "date":
        if isinstance(el, dict):
            s = el.get("start") or el.get("end")
            return ("gt" + shift(s, -1)) if el.get("start") else ("lt" + shift(s, 1)), s
        return el, el
    if ptype == "reference":
        return el.get("reference") if isinstance(el, dict) else el, None
    if ptype == "token":
        if isinstance(el, dict):
            if "coding" in el:
                c = next((c for c in el["coding"] if c.get("code")), None)
                return ("%s|%s" % (c.get("system"), c["code"]) if c and c.get("system") else (c or {}).get("code")), None
            if "value" in el:
                return "%s|%s" % (el.get("system"), el["value"]) if el.get("system") else el["value"], None
            if "code" in el:
                return "%s|%s" % (el.get("system"), el["code"]) if el.get("system") else el["code"], None
            return None, None
        return str(el).lower() if isinstance(el, bool) else el, None
    if ptype == "string":
        if isinstance(el, dict):
            return el.get("family") or (el.get("given") or [None])[0] or el.get("text") or el.get("city") or \
                el.get("state") or el.get("postalCode"), None
        return el, None
    return None, None


def search_all(q):
    st, b, _ = req(B, "GET", q)
    if st != 200:
        return st, set(), b
    found = set()
    while True:
        for e in b.get("entry", []):
            found.add(e["resource"]["resourceType"] + "/" + e["resource"]["id"])
        nxt = [l["url"] for l in b.get("link", []) if l["relation"] == "next"]
        if not nxt:
            break
        st, b, _ = req(B, "GET", nxt[0])
    return st, found, None


fails = checks = 0
for r in cs["rest"][0]["resource"]:
    rtype = r["type"]
    st, b, _ = req(B, "GET", "%s?_count=500" % rtype)
    for e in b.get("entry", []):
        res = e["resource"]
        key = "%s/%s" % (rtype, res["id"])
        pat = None
        for sp in r.get("searchParam", []):
            d = spdefs.get((rtype, sp["name"]))
            if sp["name"] == "_id":
                vals = [(res["id"], None)]
            elif sp["name"] == "_lastUpdated":
                vals = [(res["meta"]["lastUpdated"], res["meta"]["lastUpdated"])]
            elif d is None:
                continue
            else:
                els = nav(res, d["expression"])
                vals = [value_for(el, sp["type"]) for el in els[:1]]
            for v, raw in vals:
                if v is None:
                    continue
                qs = [(sp["name"], v)]
                if sp["type"] == "date" and raw and isinstance(raw, str):
                    for comp, days in (("gt", -1), ("ge", 0), ("lt", 1), ("le", 0)):
                        cv = comp + (shift(raw, days) if days else raw)
                        checks += 1
                        st, found, err = search_all("%s?%s" % (rtype, urllib.parse.urlencode([(sp["name"], cv)])))
                        if key not in found:
                            fails += 1
                            print("FAIL", key, sp["name"], cv, st, err)
                checks += 1
                st, found, err = search_all("%s?%s" % (rtype, urllib.parse.urlencode(qs)))
                if key not in found:
                    fails += 1
                    print("FAIL", key, qs, st, err)
print("checks", checks, "fails", fails)
