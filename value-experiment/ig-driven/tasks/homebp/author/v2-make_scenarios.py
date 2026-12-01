#!/usr/bin/env python3
"""Builds scenarios.json for one version of the home blood-pressure monitoring service.

The script holds a small model of REQUIREMENTS.md (of all three versions; the version is
taken from the name of the directory the script is in, or from the first argument) and
works out every expectation by sending the scenario's requests to that model.  In v2 and
v3 every step is also sent to the model of the version before; a step whose expectation
differs there is marked "change": true.

It checks as it goes: every setup write is accepted; every refused write of kind rule,
across or life breaks exactly the one requirement it names; every request body is valid
FHIR R4 (to the extent of the elements used here); every R, X, Q and L is exercised; and
the written file parses with unique scenario ids.

Usage: python3 make_scenarios.py [version]
"""
import copy
import json
import os
import re
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
V = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.path.basename(HERE).lstrip("v"))

BASE = "http://example.org/fhir/homebp/"
CS = BASE + "CodeSystem/"
KIND_CS = CS + "device-kind"
POS_CS = CS + "reading-position"
ENROL = BASE + "enrolment-number"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
SCT = "http://snomed.info/sct"
CAT = "http://terminology.hl7.org/CodeSystem/observation-category"
BP_PANEL, SYS, DIA, HR = "85354-9", "8480-6", "8462-4", "8867-4"
LEFT, RIGHT = "368208006", "368209003"


# --------------------------------------------------------------------------- the model

def kinds(v):
    return {"upper-arm": "Upper-arm cuff monitor", "wrist": "Wrist cuff monitor"}


def positions(v):
    if v < 3:
        return {"seated": "Seated", "standing": "Standing", "supine": "Lying on the back"}
    return {"seated": "Seated", "supine": "Lying on the back",
            "standing-1min": "Standing, 1 minute after rising",
            "standing-3min": "Standing, 3 minutes after rising"}


ALL_POSITIONS = {**positions(1), **positions(3)}
SITES = {LEFT: "Left upper arm structure", RIGHT: "Right upper arm structure"}

FULL_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
UTC_SECOND = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

# item name, unit code, low, high
COMPONENTS = {SYS: ("Observation.component:systolic", "mm[Hg]", 50, 300),
              DIA: ("Observation.component:diastolic", "mm[Hg]", 30, 200),
              HR: ("Observation.component:heartRate", "/min", 20, 250)}


def one_coding(cc, system, codes):
    if not isinstance(cc, dict):
        return False
    c = cc.get("coding")
    return (isinstance(c, list) and len(c) == 1 and isinstance(c[0], dict)
            and c[0].get("system") == system and c[0].get("code") in codes)


def ref_id(ref, typ):
    if not isinstance(ref, dict):
        return None
    s = ref.get("reference")
    p = typ + "/"
    if isinstance(s, str) and s.startswith(p) and s[len(p):] and "/" not in s[len(p):]:
        return s[len(p):]
    return None


def check_patient(v, r):
    e = []
    ids = r.get("identifier")
    if not (isinstance(ids, list) and len(ids) == 1 and ids[0].get("system") == ENROL
            and isinstance(ids[0].get("value"), str)):
        e.append("Patient.identifier")
    elif not re.fullmatch(r"BP-\d{6}", ids[0]["value"]):
        e.append("R1")
    names = r.get("name")
    if not (isinstance(names, list) and len(names) == 1):
        e.append("Patient.name")
    elif not names[0].get("family"):
        e.append("Patient.name.family")
    if r.get("gender") not in ("male", "female", "other", "unknown"):
        e.append("Patient.gender")
    bd = r.get("birthDate")
    if bd is None:
        e.append("Patient.birthDate")
    elif not FULL_DATE.fullmatch(bd):
        e.append("R2")
    tel = r.get("telecom")
    if tel is not None and not (len(tel) == 1 and tel[0].get("system") == "phone"
                                and tel[0].get("value")):
        e.append("Patient.telecom")
    if "active" in r and not isinstance(r["active"], bool):
        e.append("Patient.active")
    return e


def check_device(v, r):
    e = []
    if not r.get("serialNumber"):
        e.append("Device.serialNumber")
    if not one_coding(r.get("type"), KIND_CS, kinds(v)):
        e.append("Device.type")
    if r.get("status") not in ("active", "inactive"):
        e.append("Device.status")
    if ref_id(r.get("patient"), "Patient") is None:
        e.append("Device.patient")
    if "manufacturer" in r and not r["manufacturer"]:
        e.append("Device.manufacturer")
    made, exp = r.get("manufactureDate"), r.get("expirationDate")
    if (made is not None and not FULL_DATE.fullmatch(made)) or \
       (exp is not None and not FULL_DATE.fullmatch(exp)):
        e.append("R3")
    elif made is not None and exp is not None and exp < made:
        e.append("R4")
    return e


def check_observation(v, r):
    e = []
    if r.get("status") not in ("final", "amended", "entered-in-error"):
        e.append("Observation.status")
    cat = r.get("category")
    if not (isinstance(cat, list) and len(cat) == 1 and one_coding(cat[0], CAT, {"vital-signs"})):
        e.append("Observation.category")
    if not one_coding(r.get("code"), LOINC, {BP_PANEL}):
        e.append("Observation.code")
    if ref_id(r.get("subject"), "Patient") is None:
        e.append("Observation.subject")
    eff = r.get("effectiveDateTime")
    if eff is None:
        e.append("Observation.effectiveDateTime")
    elif not UTC_SECOND.fullmatch(eff):
        e.append("R7")
    if "device" in r and ref_id(r["device"], "Device") is None:
        e.append("Observation.device")
    if not one_coding(r.get("method"), POS_CS, positions(v)):
        e.append("Observation.method")
    if v >= 2 and not one_coding(r.get("bodySite"), SCT, SITES):
        e.append("Observation.bodySite")
    found = {}
    for c in r.get("component") or []:
        if not one_coding(c.get("code"), LOINC, COMPONENTS):
            e.append("Observation.component")
            continue
        found.setdefault(c["code"]["coding"][0]["code"], []).append(c)
    good = {}
    for code, (name, unit, lo, hi) in COMPONENTS.items():
        lst = found.get(code, [])
        if not ((1 if code != HR else 0) <= len(lst) <= 1):
            e.append(name)
            continue
        for c in lst:
            q = c.get("valueQuantity")
            if not (isinstance(q, dict) and isinstance(q.get("value"), (int, float))
                    and not isinstance(q.get("value"), bool)
                    and q.get("system") == UCUM and q.get("code") == unit):
                e.append(name)
            elif not lo <= q["value"] <= hi:
                e.append("R5")
            else:
                good[code] = q["value"]
    if SYS in good and DIA in good and good[SYS] <= good[DIA]:
        e.append("R6")
    if v >= 3 and "device" in r and not found.get(HR):
        e.append("R8")
    return list(dict.fromkeys(e))


CHECKS = {"Patient": check_patient, "Device": check_device, "Observation": check_observation}


class Store:
    def __init__(self, v):
        self.v = v
        self.res = {}      # (type, id) -> resource, or None once deleted
        self.hist = {}     # (type, id) -> list of versions
        self.posted = 0
        self.post_ids = set()

    def held(self, typ, rid):
        return rid is not None and self.res.get((typ, rid)) is not None

    def across(self, typ, rid, r):
        e = []
        if typ == "Device":
            pid = ref_id(r.get("patient"), "Patient")
            if pid is not None and not self.held("Patient", pid):
                e.append("X1")
        if typ == "Observation":
            pid = ref_id(r.get("subject"), "Patient")
            if pid is not None and not self.held("Patient", pid):
                e.append("X1")
            if "device" in r:
                did = ref_id(r.get("device"), "Device")
                if did is not None:
                    d = self.res.get(("Device", did))
                    if d is None or ref_id(d.get("patient"), "Patient") != pid:
                        e.append("X2")
            old = self.res.get(("Observation", rid))
            if old is not None and old.get("status") == "entered-in-error":
                e.append("X3")
            if self.v >= 3 and r.get("status") != "entered-in-error":
                for (t, i), o in self.res.items():
                    if (t == "Observation" and o is not None and i != rid
                            and o.get("status") != "entered-in-error"
                            and ref_id(o.get("subject"), "Patient") == pid
                            and o.get("effectiveDateTime") == r.get("effectiveDateTime")):
                        e.append("X4")
                        break
        return e

    def write(self, typ, rid, body):
        r = copy.deepcopy(body)
        if rid is None:
            self.posted += 1
            rid = "posted-%d" % self.posted
            r["id"] = rid
        errs = CHECKS[typ](self.v, r) + self.across(typ, rid, r)
        if errs:
            return "refused", errs, rid
        self.res[(typ, rid)] = r
        self.hist.setdefault((typ, rid), []).append(r)
        if typ and body.get("id") is None:
            self.post_ids.add(rid)
        return "ok", [], rid

    def delete(self, typ, rid):
        if typ in ("Patient", "Observation"):
            return "refused", ["L1" if typ == "Patient" else "L3"]
        assert self.held(typ, rid), "DELETE of a record not held is not sent"
        self.res[(typ, rid)] = None
        return "ok", []

    # ------------------------------------------------------------------ search
    def params(self, typ):
        if typ == "Patient":
            return {"identifier": ("token", lambda r: [(i.get("system"), i.get("value"))
                                                        for i in r.get("identifier", [])])}
        if typ == "Device":
            return {"patient": ("reference", lambda r: [ref_id(r.get("patient"), "Patient")]),
                    "status": ("token", lambda r: [(None, r.get("status"))])}
        p = {"patient": ("reference", lambda r: [ref_id(r.get("subject"), "Patient")]),
             "date": ("date", lambda r: [r.get("effectiveDateTime")]),
             "method": ("token", lambda r: [(c.get("system"), c.get("code"))
                                            for c in r.get("method", {}).get("coding", [])])}
        if self.v >= 2:
            p["body-site"] = ("token", lambda r: [(c.get("system"), c.get("code"))
                                                  for c in r.get("bodySite", {}).get("coding", [])])
        return p

    @staticmethod
    def match(kind, vals, a):
        if kind == "reference":
            a = a.split("/", 1)[1] if "/" in a else a
            return a in vals
        if kind == "token":
            if "|" in a:
                s, c = a.split("|", 1)
                return any(vs == s and vc == c for vs, vc in vals)
            return any(vc == a for _, vc in vals)
        if kind == "date":
            m = re.fullmatch(r"(eq|ge|gt|le|lt)?(.+)", a)
            pre, d = m.group(1) or "eq", m.group(2)
            if FULL_DATE.fullmatch(d):
                lo = datetime.strptime(d, "%Y-%m-%d")
                hi = lo + timedelta(days=1) - timedelta(seconds=1)
            else:
                lo = hi = datetime.strptime(d, "%Y-%m-%dT%H:%M:%SZ")
            x = datetime.strptime(vals[0], "%Y-%m-%dT%H:%M:%SZ")
            return {"eq": lo <= x <= hi, "ge": x >= lo, "gt": x > hi,
                    "le": x <= hi, "lt": x < lo}[pre]
        raise ValueError(kind)

    def search(self, path):
        typ, q = path.split("?", 1)
        params = self.params(typ)
        rows = sorted(((i, r) for (t, i), r in self.res.items() if t == typ and r is not None),
                      key=lambda x: x[0])
        sort = count = summary = include = None
        for part in q.split("&"):
            k, val = part.split("=", 1)
            if k == "_sort":
                sort = val
            elif k == "_count":
                count = int(val)
            elif k == "_summary":
                summary = val
            elif k == "_include":
                include = val
            elif k in params:
                kind, get = params[k]
                rows = [(i, r) for i, r in rows
                        if any(self.match(kind, get(r), a) for a in val.split(","))]
            # a parameter this version does not know is ignored, as a lenient server does
        if sort:
            assert typ == "Observation" and sort.lstrip("-") == "date"
            keys = [r["effectiveDateTime"] for _, r in rows]
            assert len(set(keys)) == len(keys), "a sorted search must have no ties"
            rows.sort(key=lambda x: x[1]["effectiveDateTime"], reverse=sort.startswith("-"))
        total = len(rows)
        page = rows if count is None else rows[:count]
        if count is not None:
            assert sort, "_count is only sent with _sort"
        if summary == "count":
            page = []
        inc = []
        if include:
            assert include == "Observation:device"
            for _, r in page:
                did = ref_id(r.get("device"), "Device")
                if self.held("Device", did) and "Device/" + did not in inc:
                    inc.append("Device/" + did)
        return {"ids": [typ + "/" + i for i, _ in page], "included": sorted(inc),
                "total": total, "count": len(page) + len(inc), "sorted": bool(sort),
                "posted": [i for i, _ in page if i in self.post_ids]}


def get_path(r, path):
    cur = r
    for part in path.split("."):
        m = re.fullmatch(r"([A-Za-z]+)(?:\[(\d+)\])?", part)
        if not isinstance(cur, dict) or m.group(1) not in cur:
            return "<missing>"
        cur = cur[m.group(1)]
        if m.group(2) is not None:
            if not isinstance(cur, list) or int(m.group(2)) >= len(cur):
                return "<missing>"
            cur = cur[int(m.group(2))]
    return cur


def run(v, steps, strict):
    """Sends the steps to a model of version v; returns the expectation of each step."""
    st = Store(v)
    out = []
    for s in steps:
        do, path = s["do"], s["path"]
        if do in ("PUT", "POST"):
            typ = path.split("/")[0]
            rid = path.split("/")[1] if do == "PUT" else None
            if do == "PUT":
                assert s["body"].get("id") == rid and s["body"]["resourceType"] == typ, path
            status, errs, _ = st.write(typ, rid, s["body"])
            exp = {"status": status}
        elif do == "DELETE":
            status, errs = st.delete(*path.split("/"))
            exp = {"status": status}
        elif "?" in path:
            errs = []
            res = st.search(path)
            exp = {}
            for w in s["want"]:
                if w == "ids":
                    assert not res["posted"], "an id the service chose cannot be named"
                    exp["ids"] = res["ids"]
                    if res["sorted"]:
                        exp["ordered"] = True
                else:
                    exp[w] = res[w]
        elif path.endswith("/_history"):
            errs = []
            typ, rid, _ = path.split("/")
            assert typ in ("Patient", "Observation") and (typ, rid) in st.hist
            exp = {"count": len(st.hist[(typ, rid)])}
        else:
            errs = []
            typ, rid = path.split("/")
            r = st.res.get((typ, rid))
            if r is None:
                exp = {"status": "absent"}
            elif s.get("values"):
                exp = {"values": {p: get_path(r, p) for p in s["values"]}}
                if strict:
                    assert "<missing>" not in exp["values"].values(), (path, exp)
            else:
                exp = {"status": "ok"}
        if strict:
            if s["kind"] == "setup":
                assert exp.get("status") == "ok", (s["path"], errs)
            if exp.get("status") == "refused":
                assert errs == [s["tests"]], (s["path"], s["tests"], errs)
        out.append((exp, errs))
    return out


# --------------------------------------------------------------- FHIR validity check

FHIR_DT = re.compile(r"([0-9]([0-9]([0-9][1-9]|[1-9]0)|[1-9]00)|[1-9]000)(-(0[1-9]|1[0-2])"
                     r"(-(0[1-9]|[1-2][0-9]|3[0-1])(T([01][0-9]|2[0-3]):[0-5][0-9]:([0-5][0-9]|60)"
                     r"(\.[0-9]+)?(Z|(\+|-)((0[0-9]|1[0-3]):[0-5][0-9]|14:00)))?)?)?")
FHIR_DATE = re.compile(r"([0-9]([0-9]([0-9][1-9]|[1-9]0)|[1-9]00)|[1-9]000)(-(0[1-9]|1[0-2])"
                       r"(-(0[1-9]|[1-2][0-9]|3[0-1]))?)?")
ELEMENTS = {
    "Patient": {"resourceType", "id", "identifier", "active", "name", "telecom", "gender",
                "birthDate"},
    "Device": {"resourceType", "id", "serialNumber", "type", "status", "patient",
               "manufacturer", "manufactureDate", "expirationDate"},
    "Observation": {"resourceType", "id", "status", "category", "code", "subject",
                    "effectiveDateTime", "device", "method", "bodySite", "component"},
}


def check_cc(cc):
    assert isinstance(cc, dict) and set(cc) <= {"coding", "text"} and cc
    for c in cc.get("coding", []):
        assert set(c) <= {"system", "code", "display"} and c
        assert all(isinstance(x, str) and x for x in c.values())
    if "coding" in cc:
        assert cc["coding"]


def check_ref(r):
    assert isinstance(r, dict) and set(r) == {"reference"}
    assert re.fullmatch(r"[A-Z][A-Za-z]+/[A-Za-z0-9\-.]{1,64}", r["reference"])


def fhir_valid(r):
    typ = r["resourceType"]
    assert set(r) <= ELEMENTS[typ], set(r) - ELEMENTS[typ]
    assert "meta" not in r
    if "id" in r:
        assert re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", r["id"])
    for k, val in r.items():
        if isinstance(val, list):
            assert val, k
    if typ == "Patient":
        for i in r.get("identifier", []):
            assert set(i) <= {"system", "value"}
        for n in r.get("name", []):
            assert set(n) <= {"family", "given"} and n
            assert all(isinstance(g, str) for g in n.get("given", []))
        for t in r.get("telecom", []):
            assert set(t) <= {"system", "value"}
            assert t["system"] in ("phone", "fax", "email", "pager", "url", "sms", "other")
        assert r.get("gender", "male") in ("male", "female", "other", "unknown")
        assert FHIR_DATE.fullmatch(r.get("birthDate", "2000"))
        assert isinstance(r.get("active", True), bool)
    if typ == "Device":
        assert r.get("status", "active") in ("active", "inactive", "entered-in-error", "unknown")
        if "type" in r:
            check_cc(r["type"])
        if "patient" in r:
            check_ref(r["patient"])
        for k in ("manufactureDate", "expirationDate"):
            if k in r:
                assert FHIR_DT.fullmatch(r[k]), r[k]
    if typ == "Observation":
        assert r["status"] in ("registered", "preliminary", "final", "amended", "corrected",
                               "cancelled", "entered-in-error", "unknown")
        check_cc(r["code"])
        for c in r.get("category", []):
            check_cc(c)
        for k in ("method", "bodySite"):
            if k in r:
                check_cc(r[k])
        for k in ("subject", "device"):
            if k in r:
                check_ref(r[k])
        if "effectiveDateTime" in r:
            assert FHIR_DT.fullmatch(r["effectiveDateTime"]), r["effectiveDateTime"]
        for c in r.get("component", []):
            assert set(c) <= {"code", "valueQuantity"} and "code" in c
            check_cc(c["code"])
            q = c["valueQuantity"]
            assert set(q) <= {"value", "unit", "system", "code"}
            assert isinstance(q["value"], (int, float))


# ------------------------------------------------------------------------- builders

STAND = "standing" if V < 3 else "standing-1min"
STAND2 = "standing" if V < 3 else "standing-3min"


def t(day, hms="08:00:00"):
    return "2026-%sT%sZ" % (day, hms)


def mod(r, *fs):
    r = copy.deepcopy(r)
    for f in fs:
        f(r)
    return r


def P(rid, num, family="Brown", given=("Alice",), gender="female", birth="1958-04-12",
      phone=None, active=None):
    r = {"resourceType": "Patient", "id": rid,
         "identifier": [{"system": ENROL, "value": num}]}
    if active is not None:
        r["active"] = active
    name = {"family": family}
    if given:
        name["given"] = list(given)
    r["name"] = [name]
    if phone:
        r["telecom"] = [{"system": "phone", "value": phone}]
    r["gender"] = gender
    r["birthDate"] = birth
    return r


def D(rid, pat, serial=None, kind="upper-arm", status="active", manufacturer=None,
      made=None, expires=None):
    r = {"resourceType": "Device", "id": rid, "serialNumber": serial or "SN-" + rid.upper(),
         "type": {"coding": [{"system": KIND_CS, "code": kind, "display": kinds(V)[kind]}]},
         "status": status, "patient": {"reference": "Patient/" + pat}}
    if manufacturer:
        r["manufacturer"] = manufacturer
    if made:
        r["manufactureDate"] = made
    if expires:
        r["expirationDate"] = expires
    return r


def qty(code, display, value, unit, ucum):
    return {"code": {"coding": [{"system": LOINC, "code": code, "display": display}]},
            "valueQuantity": {"value": value, "unit": unit, "system": UCUM, "code": ucum}}


def O(rid, pat, when, sys_=128, dia=82, hr=None, pos="seated", dev=None, status="final",
      site=LEFT):
    r = {"resourceType": "Observation"}
    if rid:
        r["id"] = rid
    r["status"] = status
    r["category"] = [{"coding": [{"system": CAT, "code": "vital-signs",
                                  "display": "Vital Signs"}]}]
    r["code"] = {"coding": [{"system": LOINC, "code": BP_PANEL,
                             "display": "Blood pressure panel with all children optional"}]}
    r["subject"] = {"reference": "Patient/" + pat}
    r["effectiveDateTime"] = when
    if dev:
        r["device"] = {"reference": "Device/" + dev}
        if hr is None:
            hr = 72          # a monitor always reports the heart rate
    coding = {"system": POS_CS, "code": pos}
    if pos in ALL_POSITIONS:
        coding["display"] = ALL_POSITIONS[pos]
    r["method"] = {"coding": [coding]}
    if V >= 2 and site:
        r["bodySite"] = {"coding": [{"system": SCT, "code": site, "display": SITES[site]}]}
    comps = [qty(SYS, "Systolic blood pressure", sys_, "mmHg", "mm[Hg]"),
             qty(DIA, "Diastolic blood pressure", dia, "mmHg", "mm[Hg]")]
    if hr not in (None, False):
        comps.append(qty(HR, "Heart rate", hr, "beats/minute", "/min"))
    r["component"] = comps
    return r


def W(body, kind="setup", tests="setup"):
    return {"do": "PUT", "path": "%s/%s" % (body["resourceType"], body["id"]), "body": body,
            "kind": kind, "tests": tests}


def POST(body, kind="setup", tests="setup"):
    return {"do": "POST", "path": body["resourceType"], "body": body, "kind": kind,
            "tests": tests}


def G(path, kind, tests, values=None):
    s = {"do": "GET", "path": path, "kind": kind, "tests": tests}
    if values:
        s["values"] = values
    return s


def S(path, tests, want=("ids", "total"), kind="query"):
    return {"do": "GET", "path": path, "kind": kind, "tests": tests, "want": list(want)}


def H(path, kind, tests):
    return {"do": "GET", "path": path + "/_history", "kind": kind, "tests": tests}


def DEL(path, kind, tests):
    return {"do": "DELETE", "path": path, "kind": kind, "tests": tests}


def pop(k):
    return lambda r: r.pop(k)


def setv(k, val):
    return lambda r: r.__setitem__(k, val)


SYSV = "component[0].valueQuantity.value"
DIAV = "component[1].valueQuantity.value"
HRV = "component[2].valueQuantity.value"
TWO_PATIENTS = [W(P("p1", "BP-100001")), W(P("p2", "BP-100002", "Okafor", ("Ben",), "male",
                                               "1949-11-30"))]


# ------------------------------------------------------------------------ scenarios

def s_patient_items():
    p5 = P("p5", "BP-100005", "Lund", ("Eva",))
    return "patient data items given and left out", [
        W(P("p1", "BP-100001", given=("Alice", "May"), phone="+44 20 7946 0001", active=True),
          "rule", "Patient.telecom"),
        W(P("p2", "BP-100002", "Okafor", None, "male", "1949-11-30"), "rule", "Patient.name.given"),
        G("Patient/p1", "rule", "Patient.telecom",
          ["identifier[0].value", "name[0].given[1]", "telecom[0].value", "active"]),
        G("Patient/p2", "rule", "Patient.gender", ["gender", "birthDate", "name[0].family"]),
        W(P("p3", "BP-100003", "Ito", ("Ken",), "other", active=False), "rule", "Patient.active"),
        W(P("p4", "BP-100004", "Silva", ("Rui",), "unknown"), "rule", "Patient.gender"),
        W(mod(p5, setv("telecom", [{"system": "email", "value": "eva@example.org"}])),
          "rule", "Patient.telecom"),
        W(mod(p5, lambda r: r["name"].append({"family": "Berg", "given": ["Eva"]})),
          "rule", "Patient.name"),
        W(mod(p5, lambda r: r["identifier"][0].update(system="http://example.org/mrn")),
          "rule", "Patient.identifier"),
        W(mod(p5, setv("name", [{"given": ["Eva"]}])), "rule", "Patient.name.family"),
        G("Patient/p5", "rule", "Patient.identifier"),
        S("Patient?identifier=BP-100005", "Q8"),
        W(p5, "rule", "Patient.identifier"),
        S("Patient?identifier=BP-100005", "Q8"),
    ]


def s_date_range():
    return "readings of a patient in a date range, sorted", TWO_PATIENTS + [
        W(O("o1", "p1", t("02-28", "23:59:59"))),
        W(O("o2", "p1", t("03-01", "00:00:00"), 131, 85)),
        W(O("o3", "p1", t("03-15", "07:30:00"), 142, 91)),
        W(O("o4", "p1", t("03-31", "23:59:59"), 125, 80)),
        W(O("o5", "p1", t("04-01", "00:00:00"), 119, 77)),
        W(O("o6", "p2", t("03-10"), 150, 95)),
        S("Observation?patient=p1", "Q1"),
        S("Observation?patient=Patient/p2", "Q1"),
        S("Observation?patient=p1&date=ge2026-03-01&date=le2026-03-31", "Q2"),
        S("Observation?patient=p1&date=ge2026-03-01&date=le2026-03-31&_sort=date", "Q2"),
        S("Observation?patient=p1&date=gt2026-03-01&date=lt2026-04-01&_sort=-date", "Q2"),
        S("Observation?patient=p1&date=2026-03-15", "Q2"),
        S("Observation?patient=p1&date=eq2026-03-01", "Q2"),
        S("Observation?patient=p1&date=lt2026-03-01", "Q2"),
        S("Observation?patient=p2&date=ge2026-03-11", "Q2"),
    ]


def s_x1():
    return "a device or reading must refer to a patient held", [
        W(P("p1", "BP-100001")),
        W(D("d1", "p9"), "across", "X1"),
        W(O("o1", "p9", t("05-01")), "across", "X1"),
        G("Device/d1", "across", "X1"),
        G("Observation/o1", "across", "X1"),
        W(D("d1", "p1")),
        W(O("o1", "p1", t("05-01"), dev="d1")),
        W(O("o2", "p1", t("05-02"))),
        W(O("o2", "p9", t("05-02")), "across", "X1"),
        G("Observation/o2", "across", "X1", ["subject.reference"]),
        W(mod(D("d1", "p1"), setv("patient", {"reference": "Patient/p8"})), "across", "X1"),
        S("Device?patient=p1", "Q4"),
        S("Observation?patient=p1", "Q1"),
    ]


def s_obs_life():
    return "a reading is updated, never deleted; versions kept", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("06-01"), 140, 90)),
        W(O("o1", "p1", t("06-01"), 135, 88, status="amended"), "life", "L3"),
        G("Observation/o1", "life", "L3", ["status", SYSV, DIAV]),
        DEL("Observation/o1", "life", "L3"),
        G("Observation/o1", "life", "L3", ["status", SYSV]),
        H("Observation/o1", "life", "L4"),
        S("Observation?patient=p1", "Q1"),
        G("Observation/o99", "life", "L5"),
        G("Patient/p99", "life", "L5"),
        G("Device/d99", "life", "L5"),
    ]


def s_values():
    return "pressure and heart-rate ranges, systolic above diastolic", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("01-10"), 300, 120), "rule", "R5"),
        W(O("o2", "p1", t("01-11"), 50, 30, hr=20), "rule", "R5"),
        W(O("o3", "p1", t("01-12"), 210, 200, hr=250), "rule", "Observation.component:heartRate"),
        W(O("o4", "p1", t("01-13"), 301, 90), "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 120, 29), "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 120, 80, hr=251), "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 120, 80, hr=19), "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 49, 30), "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 250, 201), "rule", "R5"),
        G("Observation/o4", "rule", "R5"),
        W(O("o4", "p1", t("01-13"), 120, 120), "rule", "R6"),
        W(O("o4", "p1", t("01-13"), 110, 115), "rule", "R6"),
        S("Observation?patient=p1", "Q1"),
        W(O("o4", "p1", t("01-13"), 121, 120), "rule", "R6"),
        G("Observation/o4", "rule", "R6", [SYSV, DIAV]),
        G("Observation/o2", "rule", "R5", [SYSV, DIAV, HRV]),
        G("Observation/o1", "rule", "Observation.component:heartRate", ["component[1].code.coding[0].code"]),
    ]


def s_method():
    return "readings by position code", TWO_PATIENTS + [
        W(O("o1", "p1", t("02-01"), pos="seated"), "rule", "Observation.method"),
        W(O("o2", "p1", t("02-02"), pos=STAND), "rule", "Observation.method"),
        W(O("o3", "p1", t("02-03"), pos="supine"), "rule", "Observation.method"),
        W(O("o4", "p1", t("02-04"), pos=STAND2)),
        W(O("o5", "p2", t("02-05"), pos=STAND)),
        S("Observation?patient=p1&method=" + STAND, "Q3"),
        S("Observation?patient=p1&method=%s|supine" % POS_CS, "Q3"),
        S("Observation?patient=p1&method=seated,supine", "Q3"),
        S("Observation?patient=p1&method=%s|seated" % SCT, "Q3"),
        S("Observation?patient=p2&method=seated", "Q3"),
        S("Observation?patient=p1&method=%s&_sort=-date"
          % (STAND if STAND == STAND2 else STAND + "," + STAND2), "Q3"),
        G("Observation/o3", "rule", "Observation.method", ["method.coding[0].code"]),
    ]


def s_x2():
    return "a reading's monitor must be one lent to its patient", TWO_PATIENTS + [
        W(D("d1", "p1")),
        W(D("d2", "p2", kind="wrist")),
        W(O("o1", "p1", t("03-01"), dev="d1", hr=66), "across", "X2"),
        W(O("o2", "p1", t("03-02"), dev="d2"), "across", "X2"),
        W(O("o2", "p1", t("03-02"), dev="d9"), "across", "X2"),
        G("Observation/o2", "across", "X2"),
        W(O("o2", "p2", t("03-02"), dev="d2"), "across", "X2"),
        W(D("d1", "p2"), "life", "L2"),
        W(O("o3", "p1", t("03-03"), dev="d1"), "across", "X2"),
        W(O("o3", "p2", t("03-03"), dev="d1"), "across", "X2"),
        G("Observation/o1", "across", "X2", ["device.reference", HRV]),
        S("Observation?patient=p1", "Q1"),
        S("Device?patient=p2", "Q4"),
        S("Observation?patient=p2&_include=Observation:device", "Q7",
          ("ids", "included", "count")),
    ]


def s_device_life():
    return "a device is updated and deleted", [
        W(P("p1", "BP-100001")),
        W(D("d1", "p1")),
        W(D("d1", "p1", manufacturer="Acme Medical"), "life", "L2"),
        G("Device/d1", "life", "L2", ["manufacturer", "status"]),
        W(O("o1", "p1", t("04-01"), dev="d1")),
        DEL("Device/d1", "life", "L2"),
        G("Device/d1", "life", "L2"),
        S("Device?patient=p1", "Q4"),
        W(O("o2", "p1", t("04-02"), dev="d1"), "across", "X2"),
        G("Observation/o1", "life", "L2", ["device.reference"]),
        S("Observation?patient=p1&_include=Observation:device", "Q7",
          ("ids", "included", "total")),
        W(O("o2", "p1", t("04-02"))),
        S("Observation?patient=p1", "Q1"),
    ]


def s_obs_items():
    base = O("o2", "p1", t("01-20"), hr=70)
    hr2 = qty(HR, "Heart rate", 70, "beats/minute", "/min")
    return "reading data items and their values", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("01-19"), hr=64), "rule", "Observation.status"),
        W(mod(base, setv("status", "preliminary")), "rule", "Observation.status"),
        W(mod(base, lambda r: r["category"][0]["coding"][0].update(code="survey", display="Survey")),
          "rule", "Observation.category"),
        W(mod(base, lambda r: r["code"]["coding"][0].update(
            code="55284-4", display="Blood pressure systolic and diastolic")),
          "rule", "Observation.code"),
        W(mod(base, setv("subject", {"reference": "Group/g1"})), "rule", "Observation.subject"),
        W(mod(base, lambda r: r["component"].pop(1)), "rule", "Observation.component:diastolic"),
        W(mod(base, lambda r: r["component"][0]["valueQuantity"].update(
            value=16.5, unit="kPa", code="kPa")), "rule", "Observation.component:systolic"),
        W(mod(base, lambda r: r["component"].append(
            qty("8478-0", "Mean blood pressure", 97, "mmHg", "mm[Hg]"))),
          "rule", "Observation.component"),
        W(mod(base, lambda r: r["component"].extend([hr2, copy.deepcopy(hr2)])),
          "rule", "Observation.component:heartRate"),
        W(O("o2", "p1", t("01-20"), pos="kneeling"), "rule", "Observation.method"),
        W(mod(base, lambda r: r["method"]["coding"][0].update(system=SCT)), "rule",
          "Observation.method"),
        W(mod(base, pop("method")), "rule", "Observation.method"),
        W(mod(base, setv("device", {"reference": "DeviceMetric/m1"})), "rule",
          "Observation.device"),
        G("Observation/o2", "rule", "Observation.method"),
        S("Observation?patient=p1", "Q1"),
        W(O("o3", "p1", t("01-21"), status="amended"), "rule", "Observation.status"),
        G("Observation/o1", "rule", "Observation.code",
          ["code.coding[0].code", "category[0].coding[0].code", HRV, "effectiveDateTime"]),
    ]


def s_device_status():
    return "devices of a patient by status", TWO_PATIENTS + [
        W(D("d1", "p1")),
        W(D("d2", "p1", kind="wrist", status="inactive")),
        W(D("d3", "p2", kind="wrist")),
        W(D("d4", "p2", status="inactive")),
        S("Device?patient=p1&status=active", "Q4"),
        S("Device?status=inactive", "Q4"),
        S("Device?patient=p1", "Q4"),
        S("Device?patient=Patient/p2&status=active,inactive", "Q4"),
        S("Device?status=active", "Q4"),
        W(D("d1", "p1", status="inactive"), "life", "L2"),
        S("Device?patient=p1&status=active", "Q4"),
        S("Device?patient=p1&status=inactive", "Q4"),
    ]


def s_x3():
    return "a reading entered in error is final", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("07-01"), 150, 95)),
        W(O("o1", "p1", t("07-01"), 145, 93, status="amended"), "across", "X3"),
        W(O("o1", "p1", t("07-01"), 145, 93, status="entered-in-error"), "across", "X3"),
        W(O("o1", "p1", t("07-01"), 145, 93, status="final"), "across", "X3"),
        W(O("o1", "p1", t("07-01"), 140, 93, status="entered-in-error"), "across", "X3"),
        G("Observation/o1", "across", "X3", ["status", SYSV]),
        H("Observation/o1", "life", "L4"),
        W(O("o2", "p1", t("07-02"), status="entered-in-error"), "rule", "Observation.status"),
        W(O("o2", "p1", t("07-02"), status="amended"), "across", "X3"),
        G("Observation/o2", "across", "X3", ["status"]),
        S("Observation?patient=p1", "Q1"),
        DEL("Observation/o2", "life", "L3"),
    ]


def s_patient_life():
    p = P("p1", "BP-100001")
    return "a patient is updated, never deleted; versions kept", [
        W(p),
        W(P("p1", "BP-100001", phone="+44 20 7946 0101"), "life", "L1"),
        G("Patient/p1", "life", "L1", ["telecom[0].value"]),
        DEL("Patient/p1", "life", "L1"),
        G("Patient/p1", "life", "L1", ["name[0].family", "birthDate"]),
        H("Patient/p1", "life", "L4"),
        W(P("p1", "BP-100001", phone="+44 20 7946 0101", birth="1958-04"), "rule", "R2"),
        H("Patient/p1", "life", "L4"),
        G("Patient/p1", "rule", "R2", ["birthDate"]),
        W(P("p1", "BP-100001", phone="+44 20 7946 0101", active=False), "life", "L1"),
        H("Patient/p1", "life", "L4"),
        G("Patient/p1", "life", "L1", ["active"]),
        S("Patient?identifier=%s|BP-100001" % ENROL, "Q8"),
    ]


def s_device_items():
    d4 = D("d4", "p1")
    return "device data items, dates in order", [
        W(P("p1", "BP-100001")),
        W(D("d1", "p1", "A1-0042", "wrist", manufacturer="Acme Medical", made="2024-05-01",
            expires="2029-04-30"), "rule", "Device.manufacturer"),
        W(D("d2", "p1", "B7-1180"), "rule", "Device.expirationDate"),
        G("Device/d1", "rule", "Device.type",
          ["serialNumber", "type.coding[0].code", "manufacturer", "manufactureDate",
           "expirationDate", "patient.reference"]),
        W(D("d3", "p1", made="2025-01-15", expires="2025-01-15"), "rule", "R4"),
        W(D("d5", "p1", made="2025-02-01"), "rule", "Device.manufactureDate"),
        W(mod(d4, setv("status", "unknown")), "rule", "Device.status"),
        W(mod(d4, setv("status", "entered-in-error")), "rule", "Device.status"),
        W(mod(d4, lambda r: r["type"]["coding"][0].update(code="finger", display="Finger")),
          "rule", "Device.type"),
        W(mod(d4, lambda r: r["type"]["coding"][0].update(system=SCT)), "rule", "Device.type"),
        W(mod(d4, pop("serialNumber")), "rule", "Device.serialNumber"),
        W(D("d4", "p1", made="2024-05"), "rule", "R3"),
        W(D("d4", "p1", expires="2029"), "rule", "R3"),
        W(D("d4", "p1", made="2025-06-01", expires="2025-05-31"), "rule", "R4"),
        G("Device/d4", "rule", "R4"),
        S("Device?patient=p1", "Q4"),
        W(D("d2", "p1", "B7-1180", expires="2030-01-01"), "rule", "Device.expirationDate"),
        G("Device/d2", "rule", "Device.expirationDate", ["expirationDate"]),
    ]


def s_count_page():
    return "counting and paging a patient's readings", TWO_PATIENTS + [
        W(O("o1", "p1", t("05-01"))),
        W(O("o2", "p1", t("05-02"))),
        W(O("o3", "p1", t("05-03"))),
        W(O("o4", "p1", t("05-04"))),
        W(O("o5", "p1", t("05-05"))),
        W(O("o6", "p2", t("05-06"))),
        W(O("o7", "p2", t("05-07"))),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
        S("Observation?patient=p1&_sort=-date&_count=2", "Q6", ("ids", "count", "total")),
        S("Observation?patient=p1&_sort=date&_count=3", "Q6", ("ids", "count", "total")),
        S("Observation?patient=p2&_sort=-date&_count=10", "Q6", ("ids", "count", "total")),
        POST(O(None, "p1", t("05-08"))),
        POST(O(None, "p1", t("05-09"), 100, 100), "rule", "R6"),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
        S("Observation?patient=p1&date=ge2026-05-03&_summary=count", "Q5", ("total",)),
        S("Observation?patient=p2&_summary=count", "Q5", ("total",)),
    ]


def s_formats():
    return "enrolment number, birth date and reading time forms", [
        W(P("p1", "BP-100001")),
        W(P("p2", "BP-10002"), "rule", "R1"),
        W(P("p2", "bp-100002"), "rule", "R1"),
        W(P("p2", "BP-1000021"), "rule", "R1"),
        W(P("p2", "BP-100002", birth="1950"), "rule", "R2"),
        W(P("p2", "BP-100002", birth="1950-07"), "rule", "R2"),
        G("Patient/p2", "rule", "R1"),
        W(P("p2", "BP-100002", birth="1950-07-14"), "rule", "R1"),
        W(O("o1", "p1", "2026-06-01"), "rule", "R7"),
        W(O("o1", "p1", "2026-06-01T09:00:00+01:00"), "rule", "R7"),
        W(O("o1", "p1", "2026-06-01T08:00:00.250Z"), "rule", "R7"),
        W(mod(O("o1", "p1", t("06-01")), pop("effectiveDateTime")), "rule",
          "Observation.effectiveDateTime"),
        S("Observation?patient=p1", "Q1", ("total",)),
        W(O("o1", "p1", t("06-01")), "rule", "R7"),
        G("Observation/o1", "rule", "R7", ["effectiveDateTime"]),
        S("Observation?patient=p1&date=eq2026-06-01", "Q2"),
    ]


def s_include():
    return "readings with the monitors that took them", TWO_PATIENTS + [
        W(D("d1", "p1")),
        W(D("d2", "p1", kind="wrist")),
        W(D("d3", "p2")),
        W(O("o1", "p1", t("08-01"), dev="d1")),
        W(O("o2", "p1", t("08-02"), dev="d1")),
        W(O("o3", "p1", t("08-03"), pos="supine")),
        W(O("o4", "p1", t("08-04"), dev="d2")),
        W(O("o5", "p2", t("08-05"), dev="d3")),
        S("Observation?patient=p1&_include=Observation:device", "Q7",
          ("ids", "included", "total", "count")),
        S("Observation?patient=p2&_include=Observation:device", "Q7", ("ids", "included")),
        S("Observation?patient=p1&method=supine&_include=Observation:device", "Q7",
          ("ids", "included")),
        S("Observation?patient=p1&date=le2026-08-02&_include=Observation:device", "Q7",
          ("ids", "included")),
        DEL("Device/d2", "life", "L2"),
        S("Observation?patient=p1&_include=Observation:device", "Q7",
          ("ids", "included", "count")),
    ]


def s_refused_updates():
    return "refused updates leave a reading as it was", TWO_PATIENTS + [
        W(O("o1", "p1", t("07-01"), 128, 82)),
        W(O("o1", "p1", t("07-01"), 120, 125), "rule", "R6"),
        G("Observation/o1", "rule", "R6", [SYSV, DIAV]),
        W(O("o1", "p9", t("07-01"), 128, 82), "across", "X1"),
        W(O("o1", "p1", "2026-07-02", 128, 82), "rule", "R7"),
        S("Observation?patient=p1&date=eq2026-07-01", "Q2"),
        S("Observation?patient=p1&date=eq2026-07-02", "Q2", ("total",)),
        H("Observation/o1", "life", "L4"),
        W(O("o1", "p1", t("07-01"), 132, 84, status="amended"), "life", "L3"),
        H("Observation/o1", "life", "L4"),
        W(D("d1", "p2")),
        W(O("o1", "p1", t("07-01"), 132, 84, dev="d1", status="amended"), "across", "X2"),
        G("Observation/o1", "across", "X2", ["status", SYSV]),
        S("Observation?patient=p2", "Q1", ("total",)),
    ]


def s_identifier():
    return "patients by enrolment number", [
        W(P("p1", "BP-200001")),
        W(P("p2", "BP-200002", "Nakamura", ("Yui",))),
        W(P("p3", "BP-200010", "Haddad", ("Omar",), "male")),
        S("Patient?identifier=BP-200001", "Q8"),
        S("Patient?identifier=%s|BP-200002" % ENROL, "Q8"),
        S("Patient?identifier=http://example.org/mrn|BP-200001", "Q8"),
        S("Patient?identifier=BP-200001,BP-200010", "Q8"),
        S("Patient?identifier=BP-20000", "Q8"),
        W(P("p1", "BP-200099"), "life", "L1"),
        S("Patient?identifier=BP-200001", "Q8"),
        S("Patient?identifier=%s|BP-200099" % ENROL, "Q8"),
    ]


# ---- v2

def s_body_site():
    base = O("o3", "p1", t("09-03"))
    return "the arm a reading was taken on", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("09-01"), site=LEFT), "rule", "Observation.bodySite"),
        W(O("o2", "p1", t("09-02"), site=RIGHT), "rule", "Observation.bodySite"),
        W(mod(base, pop("bodySite")), "rule", "Observation.bodySite"),
        W(mod(base, setv("bodySite", {"coding": [{"system": SCT, "code": "5951000",
                                                  "display": "Structure of left wrist region"}]})),
          "rule", "Observation.bodySite"),
        W(mod(base, setv("bodySite", {"coding": [{"system": POS_CS, "code": LEFT}]})),
          "rule", "Observation.bodySite"),
        W(mod(base, setv("bodySite", {"text": "left arm"})), "rule", "Observation.bodySite"),
        W(mod(base, setv("bodySite", {"coding": [
            {"system": SCT, "code": LEFT, "display": SITES[LEFT]},
            {"system": SCT, "code": RIGHT, "display": SITES[RIGHT]}]})),
          "rule", "Observation.bodySite"),
        G("Observation/o3", "rule", "Observation.bodySite"),
        S("Observation?patient=p1", "Q1"),
        G("Observation/o2", "rule", "Observation.bodySite", ["bodySite.coding[0].code"]),
        W(mod(O("o1", "p1", t("09-01"), 130, 84, status="amended"), pop("bodySite")),
          "rule", "Observation.bodySite"),
        G("Observation/o1", "rule", "Observation.bodySite",
          ["bodySite.coding[0].code", SYSV, "status"]),
        H("Observation/o1", "life", "L4"),
        POST(mod(O(None, "p1", t("09-04")), pop("bodySite")), "rule", "Observation.bodySite"),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
    ]


def s_body_site_query():
    return "readings by the arm they were taken on", TWO_PATIENTS + [
        W(O("o1", "p1", t("10-01"), site=LEFT)),
        W(O("o2", "p1", t("10-02"), site=RIGHT)),
        W(O("o3", "p1", t("10-03"), site=RIGHT)),
        W(O("o4", "p2", t("10-04"), site=RIGHT)),
        W(O("o5", "p2", t("10-05"), site=LEFT)),
        S("Observation?patient=p1&body-site=" + RIGHT, "Q9"),
        S("Observation?patient=p1&body-site=%s|%s" % (SCT, LEFT), "Q9"),
        S("Observation?patient=p1&body-site=%s|%s" % (LOINC, LEFT), "Q9"),
        S("Observation?patient=p1&body-site=%s,%s" % (LEFT, RIGHT), "Q9"),
        S("Observation?body-site=" + RIGHT, "Q9"),
        S("Observation?patient=p2&body-site=%s&_summary=count" % RIGHT, "Q9", ("total",)),
        S("Observation?patient=p1&body-site=%s&_sort=-date" % RIGHT, "Q9"),
        S("Observation?patient=p1&body-site=%s&date=ge2026-10-03" % RIGHT, "Q9"),
        W(O("o2", "p1", t("10-02"), site=LEFT, status="amended")),
        S("Observation?patient=p1&body-site=" + RIGHT, "Q9"),
    ]


def s_body_site_mixed():
    return "readings without an arm are refused alongside other rules", TWO_PATIENTS + [
        W(D("d1", "p1")),
        W(mod(O("o1", "p1", t("11-01"), dev="d1"), pop("bodySite")), "rule",
          "Observation.bodySite"),
        G("Observation/o1", "rule", "Observation.bodySite"),
        S("Observation?patient=p1&_include=Observation:device", "Q7", ("ids", "included")),
        W(O("o1", "p1", t("11-01"), dev="d1", site=RIGHT)),
        W(mod(O("o2", "p2", t("11-02")), pop("bodySite")), "rule", "Observation.bodySite"),
        W(O("o2", "p2", t("11-02"), dev="d1"), "across", "X2"),
        S("Observation?patient=p2", "Q1", ("total",)),
        W(O("o2", "p2", t("11-02"), site=LEFT)),
        W(mod(O("o3", "p1", t("11-03")), pop("bodySite")), "rule", "Observation.bodySite"),
        S("Observation?patient=p1&date=ge2026-11-01&_sort=date", "Q2"),
        S("Observation?patient=p1&body-site=" + RIGHT, "Q9"),
    ]


# ---- v3

def s_new_positions():
    return "standing readings now say how long after rising", [
        W(P("p1", "BP-100001")),
        W(O("o1", "p1", t("12-01"), pos="standing-1min"), "rule", "Observation.method"),
        W(O("o2", "p1", t("12-02"), pos="standing-3min"), "rule", "Observation.method"),
        W(O("o3", "p1", t("12-03"), pos="seated")),
        W(O("o4", "p1", t("12-04"), pos="supine")),
        W(O("o5", "p1", t("12-05"), pos="standing"), "rule", "Observation.method"),
        G("Observation/o5", "rule", "Observation.method"),
        W(O("o4", "p1", t("12-04"), pos="standing", status="amended"), "rule",
          "Observation.method"),
        G("Observation/o4", "rule", "Observation.method", ["method.coding[0].code", "status"]),
        S("Observation?patient=p1&method=standing-1min,standing-3min", "Q3"),
        S("Observation?patient=p1&method=%s|standing-3min" % POS_CS, "Q3"),
        S("Observation?patient=p1&method=standing", "Q3", ("total",)),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
        W(O("o4", "p1", t("12-04"), pos="standing-3min", status="amended"), "rule",
          "Observation.method"),
        S("Observation?patient=p1&method=standing-3min&_sort=-date", "Q3"),
    ]


def s_r8():
    return "a monitor's reading carries the heart rate", [
        W(P("p1", "BP-100001")),
        W(D("d1", "p1")),
        W(O("o1", "p1", t("12-10"), dev="d1", hr=70), "rule", "R8"),
        W(O("o2", "p1", t("12-11"), dev="d1", hr=False), "rule", "R8"),
        G("Observation/o2", "rule", "R8"),
        W(O("o2", "p1", t("12-11"), hr=False), "rule", "R8"),
        W(O("o1", "p1", t("12-10"), dev="d1", hr=False, status="amended"), "rule", "R8"),
        G("Observation/o1", "rule", "R8", [HRV, "status"]),
        H("Observation/o1", "life", "L4"),
        W(O("o2", "p1", t("12-11"), dev="d1", hr=False, status="amended"), "rule", "R8"),
        G("Observation/o2", "rule", "R8", ["status"]),
        W(O("o3", "p1", t("12-12"), dev="d1", hr=88), "rule", "R8"),
        S("Observation?patient=p1&_include=Observation:device", "Q7",
          ("ids", "included", "count")),
        POST(O(None, "p1", t("12-13"), dev="d1", hr=False), "rule", "R8"),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
    ]


def s_x4():
    T = t("08-01", "07:15:00")
    return "no two readings of a patient at the same moment", TWO_PATIENTS + [
        W(O("o1", "p1", T)),
        W(O("o2", "p1", T, 135, 85), "across", "X4"),
        G("Observation/o2", "across", "X4"),
        W(O("o2", "p2", T, 135, 85), "across", "X4"),
        H("Observation/o2", "life", "L4"),
        W(O("o3", "p1", t("08-01", "07:15:01"), 133, 84), "across", "X4"),
        W(O("o3", "p1", T, 133, 84, status="amended"), "across", "X4"),
        G("Observation/o3", "across", "X4", ["effectiveDateTime"]),
        S("Observation?patient=p1&date=eq%s" % T, "Q2"),
        W(O("o1", "p1", T, status="entered-in-error"), "across", "X3"),
        W(O("o4", "p1", T, 140, 88), "across", "X4"),
        W(O("o4", "p1", T, 141, 88, status="amended"), "across", "X4"),
        W(O("o1", "p1", T, 129, 82, status="entered-in-error"), "across", "X3"),
        S("Observation?patient=p1&date=2026-08-01", "Q2"),
        W(O("o5", "p1", T, status="entered-in-error"), "across", "X4"),
        S("Observation?patient=p1&_summary=count", "Q5", ("total",)),
    ]


SCENARIOS = [
    (1, s_patient_items), (1, s_date_range), (1, s_x1), (1, s_obs_life),
    (1, s_values), (1, s_method), (1, s_x2), (1, s_device_life),
    (1, s_obs_items), (1, s_device_status), (1, s_x3), (1, s_patient_life),
    (1, s_device_items), (1, s_count_page), (1, s_formats), (1, s_include),
    (1, s_refused_updates), (1, s_identifier),
    (2, s_body_site), (2, s_body_site_query), (2, s_body_site_mixed),
    (3, s_new_positions), (3, s_x4), (3, s_r8),
]

RULES = {1: ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "X1", "X2", "X3"],
         2: ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "X1", "X2", "X3"],
         3: ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "X1", "X2", "X3", "X4"]}
QUERIES = {1: 8, 2: 9, 3: 9}
LIVES = ["L1", "L2", "L3", "L4", "L5"]


def main():
    out = []
    changed = 0
    refused_by = set()
    tested = set()
    for n, (since, fn) in enumerate([s for s in SCENARIOS if s[0] <= V], 1):
        about, steps = fn()
        for s in steps:
            if "body" in s:
                fhir_valid(s["body"])
        cur = run(V, steps, strict=True)
        prev = run(V - 1, steps, strict=False) if V > 1 else None
        sc = {"id": "s%02d" % n, "about": about, "steps": []}
        for i, s in enumerate(steps):
            exp, errs = cur[i]
            step = {"do": s["do"], "path": s["path"]}
            if "body" in s:
                step["body"] = s["body"]
            step["expect"] = exp
            step["kind"] = s["kind"]
            step["tests"] = s["tests"]
            if prev is not None and prev[i][0] != exp:
                step["change"] = True
                changed += 1
            sc["steps"].append(step)
            tested.add(s["tests"])
            if exp.get("status") == "refused":
                refused_by.update(errs)
        assert 6 <= len(sc["steps"]) <= 25, (sc["id"], len(sc["steps"]))
        out.append(sc)
    missing = [r for r in RULES[V] if r not in refused_by]
    assert not missing, "never broken: %s" % missing
    missing = [q for q in ["Q%d" % i for i in range(1, QUERIES[V] + 1)] + LIVES
               if q not in tested]
    assert not missing, "never tested: %s" % missing
    assert len(out) >= 16
    if V > 1:
        assert changed >= 20, changed
    path = os.path.join(HERE, "scenarios.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(path) as f:
        back = json.load(f)
    ids = [s["id"] for s in back]
    assert len(ids) == len(set(ids))
    print("v%d: %d scenarios, %d steps, %d marked change"
          % (V, len(back), sum(len(s["steps"]) for s in back), changed))


if __name__ == "__main__":
    main()
