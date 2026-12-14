#!/usr/bin/env python3
"""Generate scenarios.json for one version of the laboratory results service.

The version is taken from the name of the directory this script is in (v1, v2, v3).
The script holds a small model of the requirements of every version; each
scenario is run through the model of its version, which works out (and checks)
every expectation, and, from v2 on, through the model of the version before,
which marks the steps an outdated service would answer wrongly ("change": true).
Run:  python3 make_scenarios.py
"""
import copy
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = int(os.path.basename(HERE).lstrip("v"))

CS = "http://example.org/fhir/labresults/CodeSystem/"
LAB = CS + "lab-test"
FLAG = CS + "flag"
MRN = "http://example.org/fhir/labresults/mrn"
SCT = "http://snomed.info/sct"
LAB_PROC = "108252007"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"
DAR = "http://terminology.hl7.org/CodeSystem/data-absent-reason"
UCUM = "http://unitsofmeasure.org"


def lab_tests(v):
    t = {"GLU": ("Glucose", "mmol/L"), "HGB": ("Hemoglobin", "g/dL"),
         "K": ("Potassium", "mmol/L"), "NA": ("Sodium", "mmol/L"),
         "CRP": ("C-reactive protein", "mg/L")}
    if v >= 3:
        del t["CRP"]
        t["TSH"] = ("Thyroid stimulating hormone", "m[IU]/L")
        t["HBA1C"] = ("Hemoglobin A1c", "%")
    return t


FLAGS = {"L": "Below reference range", "N": "Within reference range",
         "H": "Above reference range", "C": "Critical value"}
DAR_CODES = {"not-performed": "Not Performed", "error": "Error"}
GENDERS = ["male", "female", "other", "unknown"]
TELECOM = ["phone", "email"]
SR_STATUS = ["active", "completed", "revoked"]
PRIORITY = ["routine", "urgent", "stat"]
OBS_STATUS = ["preliminary", "final", "corrected", "cancelled"]
INSTANT_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")


def rules(v):
    r = ["R1", "R2", "R3", "R4", "R5", "R6", "R7"] + (["R8"] if v >= 2 else []) + (["R9"] if v >= 3 else [])
    x = ["X1", "X2", "X3", "X4"]
    q = ["Q%d" % i for i in range(1, 9)] + (["Q9"] if v >= 2 else [])
    l = ["L1", "L2", "L3", "L4"]
    return r, x, q, l


def kept(t, v):
    common = {"resourceType", "id", "meta"}
    return common | {
        "Patient": {"identifier", "active", "name", "gender", "birthDate", "deceasedDateTime", "telecom"},
        "ServiceRequest": {"status", "intent", "category", "code", "subject", "authoredOn",
                           "occurrenceDateTime", "priority", "note"},
        "Observation": {"status", "category", "code", "subject", "basedOn", "effectiveDateTime",
                        "valueQuantity", "dataAbsentReason", "interpretation"} | ({"issued"} if v >= 2 else set()),
    }[t]


def full_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def one_coding(cc, system, codes):
    if not isinstance(cc, dict):
        return None
    cs = cc.get("coding")
    if not isinstance(cs, list) or len(cs) != 1:
        return None
    c = cs[0]
    if c.get("system") != system or c.get("code") not in codes:
        return None
    return c["code"]


def ref_id(ref, typ):
    if not isinstance(ref, dict):
        return None
    r = ref.get("reference")
    p = typ + "/"
    if isinstance(r, str) and r.startswith(p) and len(r) > len(p) and "/" not in r[len(p):]:
        return r[len(p):]
    return None


# ---------------------------------------------------------------- the model
class Model:
    def __init__(self, v):
        self.v = v
        self.db = {}
        self.seq = 0

    def cur(self, t, i):
        r = self.db.get((t, i))
        if r and not r["deleted"]:
            return r["versions"][-1]
        return None

    def all(self, t):
        return [r["versions"][-1] for (tt, _), r in self.db.items() if tt == t and not r["deleted"]]

    # -- the requirements a write must meet; returns the ones broken
    def check(self, t, b, i):
        v = self.v
        out = []
        if t == "Patient":
            ids = b.get("identifier")
            if not (isinstance(ids, list) and len(ids) == 1 and ids[0].get("system") == MRN
                    and isinstance(ids[0].get("value"), str) and ids[0]["value"].strip()):
                out.append("identifier")
            if "active" in b and not isinstance(b["active"], bool):
                out.append("active")
            names = b.get("name")
            if not (isinstance(names, list) and len(names) == 1):
                out.append("name")
            else:
                n = names[0]
                if not (isinstance(n.get("family"), str) and n["family"].strip()):
                    out.append("name.family")
                if len(n.get("given", [])) > 3:
                    out.append("name.given")
            if b.get("gender") not in GENDERS:
                out.append("gender")
            if not full_date(b.get("birthDate")):
                out.append("birthDate")
            if "deceasedDateTime" in b:
                if not full_date(b["deceasedDateTime"]):
                    out.append("deceasedDateTime")
                elif full_date(b.get("birthDate")) and b["deceasedDateTime"] < b["birthDate"]:
                    out.append("R1")
            tel = b.get("telecom", [])
            if len(tel) > 2 or any(c.get("system") not in TELECOM or not c.get("value") for c in tel):
                out.append("telecom")
        elif t == "ServiceRequest":
            if b.get("status") not in SR_STATUS:
                out.append("status")
            if b.get("intent") != "order":
                out.append("intent")
            cat = b.get("category")
            if not (isinstance(cat, list) and len(cat) == 1 and one_coding(cat[0], SCT, {LAB_PROC})):
                out.append("category")
            if not one_coding(b.get("code"), LAB, lab_tests(v)):
                out.append("code")
            pid = ref_id(b.get("subject"), "Patient")
            if not pid:
                out.append("subject")
            elif not self.cur("Patient", pid):
                out.append("X1")
            auth = b.get("authoredOn")
            if not full_date(auth):
                out.append("authoredOn")
            if "occurrenceDateTime" in b:
                if not full_date(b["occurrenceDateTime"]):
                    out.append("occurrenceDateTime")
                elif full_date(auth) and b["occurrenceDateTime"] < auth:
                    out.append("R2")
            if "priority" in b and b["priority"] not in PRIORITY:
                out.append("priority")
            notes = b.get("note", [])
            if len(notes) > 1:
                out.append("note")
            if b.get("priority") == "stat" and not notes:
                out.append("R3")
            held = self.cur("ServiceRequest", i) if i else None
            if held and held["status"] in ("completed", "revoked"):
                out.append("X4")
        elif t == "Observation":
            tests = lab_tests(v)
            st = b.get("status")
            if st not in OBS_STATUS:
                out.append("status")
            cat = b.get("category")
            if not (isinstance(cat, list) and len(cat) == 1 and one_coding(cat[0], OBSCAT, {"laboratory"})):
                out.append("category")
            code = one_coding(b.get("code"), LAB, tests)
            if not code:
                out.append("code")
            pid = ref_id(b.get("subject"), "Patient")
            if not pid:
                out.append("subject")
            bo = b.get("basedOn")
            srid = ref_id(bo[0], "ServiceRequest") if isinstance(bo, list) and len(bo) == 1 else None
            if not srid:
                out.append("basedOn")
            eff = b.get("effectiveDateTime")
            if not full_date(eff):
                out.append("effectiveDateTime")
            vq = b.get("valueQuantity")
            if vq is not None:
                if not (isinstance(vq.get("value"), (int, float)) and vq.get("system") == UCUM
                        and isinstance(vq.get("code"), str)):
                    out.append("valueQuantity")
                else:
                    if not 0 <= vq["value"] <= 1000:
                        out.append("R6")
                    if code and vq["code"] != tests[code][1]:
                        out.append("R7")
            dar = b.get("dataAbsentReason")
            if dar is not None and not one_coding(dar, DAR, DAR_CODES):
                out.append("dataAbsentReason")
            interp = b.get("interpretation")
            if interp is not None and not (isinstance(interp, list) and len(interp) == 1
                                           and one_coding(interp[0], FLAG, FLAGS)):
                out.append("interpretation")
            if vq is None and dar is None:
                out.append("R4")
            if (st == "cancelled" and vq is not None) or (st in ("final", "corrected") and dar is not None):
                out.append("R5")
            if v >= 2:
                iss = b.get("issued")
                if not (isinstance(iss, str) and INSTANT_Z.fullmatch(iss)):
                    out.append("issued")
                elif full_date(eff) and iss[:10] < eff:
                    out.append("R8")
            if v >= 3 and interp is not None and vq is None:
                out.append("R9")
            if srid:
                sr = self.cur("ServiceRequest", srid)
                bad = sr is None
                if not bad:
                    if pid and ref_id(sr["subject"], "Patient") != pid:
                        bad = True
                    if code and sr["code"]["coding"][0]["code"] != code:
                        bad = True
                    if sr["status"] == "revoked":
                        bad = True
                    if v >= 3 and full_date(eff) and eff < sr["authoredOn"]:
                        bad = True
                if bad:
                    out.append("X2")
            held = self.cur("Observation", i) if i else None
            if held:
                hs = held["status"]
                if hs == "cancelled" or (hs in ("final", "corrected") and st not in ("corrected", "cancelled")):
                    out.append("X3")
        return out

    def do(self, step):
        m, path = step["do"], step["path"]
        if m in ("PUT", "POST"):
            b = step["body"]
            t = path.split("/")[0]
            assert b["resourceType"] == t
            assert "meta" not in b
            if m == "PUT":
                i = path.split("/")[1]
                assert b.get("id") == i, path
            else:
                assert "id" not in b and "/" not in path
                i = None
            viol = self.check(t, b, i)
            if viol:
                return {"status": "refused", "viol": viol}
            if m == "POST":
                self.seq += 1
                i = "srv%d" % self.seq
            rec = self.db.get((t, i))
            if rec is None or rec["deleted"]:
                assert rec is None, "re-creating a deleted record is never sent"
                rec = self.db[(t, i)] = {"versions": [], "deleted": False}
            stored = {k: copy.deepcopy(x) for k, x in b.items() if k in kept(t, self.v)}
            stored["id"] = i
            stored["meta"] = {"versionId": str(len(rec["versions"]) + 1)}
            rec["versions"].append(stored)
            return {"status": "ok", "viol": []}
        if m == "DELETE":
            t, i = path.split("/")
            assert self.cur(t, i), "DELETE of a record not held is never sent"
            if t != "Observation":
                return {"status": "refused", "viol": ["L1" if t == "Patient" else "L2"]}
            self.db[(t, i)]["deleted"] = True
            return {"status": "ok", "viol": []}
        assert m == "GET"
        if "?" in path:
            return self.search(path)
        parts = path.split("/")
        if len(parts) == 3:
            assert parts[2] == "_history"
            rec = self.db.get((parts[0], parts[1]))
            assert rec and not rec["deleted"], "history is asked only of held records"
            return {"status": "ok", "count": len(rec["versions"])}
        t, i = parts
        r = self.cur(t, i)
        if r is None:
            return {"status": "absent"}
        return {"status": "ok", "resource": r}

    def search(self, path):
        t, q = path.split("?", 1)
        params = [p.split("=", 1) for p in q.split("&")]
        supported = {
            "Patient": {"identifier"},
            "ServiceRequest": {"patient", "status", "authored"},
            "Observation": {"patient", "code", "date", "status"} | ({"based-on"} if self.v >= 2 else set()),
        }[t]
        sorts = {"ServiceRequest": {"authored": "authoredOn"}, "Observation": {"date": "effectiveDateTime"}}.get(t, {})
        res = self.all(t)
        sort = count = summary = include = None
        for k, val in params:
            if k == "_sort":
                if val.lstrip("-") not in sorts:
                    return {"status": "unsupported"}
                sort = val
            elif k == "_count":
                count = int(val)
            elif k == "_summary":
                assert val == "count"
                summary = True
            elif k == "_include":
                if not (t == "Observation" and val == "Observation:based-on"):
                    return {"status": "unsupported"}
                include = True
            elif k in supported:
                res = [r for r in res if any(self.match(t, k, r, alt) for alt in val.split(","))]
            else:
                return {"status": "unsupported"}
        assert count is None or sort, "_count is only sent with _sort"
        if sort:
            el = sorts[sort.lstrip("-")]
            keys = [r[el] for r in res]
            assert len(set(keys)) == len(keys), "scenarios never sort ties: " + path
            res.sort(key=lambda r: r[el], reverse=sort.startswith("-"))
        total = len(res)
        if summary:
            return {"status": "ok", "ids": [], "total": total, "count": 0, "included": []}
        if count is not None:
            res = res[:count]
        ids = ["%s/%s" % (t, r["id"]) for r in res]
        inc = []
        if include:
            for r in res:
                ref = r["basedOn"][0]["reference"]
                if ref not in inc:
                    inc.append(ref)
        return {"status": "ok", "ids": ids, "total": total, "count": len(ids), "included": inc,
                "ordered": bool(sort)}

    @staticmethod
    def match(t, k, r, val):
        if k in ("patient", "based-on"):
            typ, el = ("Patient", "subject") if k == "patient" else ("ServiceRequest", "basedOn")
            ref = r[el] if el == "subject" else r[el][0]
            want = val if "/" in val else typ + "/" + val
            return ref["reference"] == want
        if k == "status":
            return r["status"] == val
        if k == "identifier":
            idf = r["identifier"][0]
            if "|" in val:
                s, c = val.split("|", 1)
                return idf["system"] == s and idf["value"] == c
            return idf["value"] == val
        if k == "code":
            c = r["code"]["coding"][0]
            if "|" in val:
                s, cc = val.split("|", 1)
                return c["system"] == s and c["code"] == cc
            return c["code"] == val
        if k in ("date", "authored"):
            d = r["effectiveDateTime"] if k == "date" else r["authoredOn"]
            m = re.fullmatch(r"(eq|ge|gt|le|lt)?(\d{4}-\d{2}-\d{2})", val)
            assert m, val
            p, x = m.group(1) or "eq", m.group(2)
            return {"eq": d == x, "ge": d >= x, "gt": d > x, "le": d <= x, "lt": d < x}[p]
        raise AssertionError(k)


MISSING = object()


def getpath(res, path):
    cur = res
    for part in path.split("."):
        m = re.fullmatch(r"([A-Za-z]+)(?:\[(\d+)\])?", part)
        name, idx = m.group(1), m.group(2)
        if not isinstance(cur, dict) or name not in cur:
            return MISSING
        cur = cur[name]
        if idx is not None:
            if not isinstance(cur, list) or int(idx) >= len(cur):
                return MISSING
            cur = cur[int(idx)]
    return cur


def agrees(ans, exp):
    if ans["status"] == "unsupported":
        return False
    for k, x in exp.items():
        if k == "status":
            if ans["status"] != x:
                return False
        elif k == "ordered":
            continue
        elif k == "ids":
            if ans["status"] != "ok" or "ids" not in ans:
                return False
            if exp.get("ordered"):
                if ans["ids"] != x:
                    return False
            elif sorted(ans["ids"]) != sorted(x):
                return False
        elif k == "included":
            if sorted(ans.get("included", [])) != sorted(x):
                return False
        elif k in ("total", "count"):
            if ans.get(k) != x:
                return False
        elif k == "values":
            if ans["status"] != "ok" or "resource" not in ans:
                return False
            for p, val in x.items():
                if getpath(ans["resource"], p) != val:
                    return False
        else:
            raise AssertionError(k)
    return True


# ---------------------------------------------------------------- body builders
V = VERSION


def patient(i, family="Novak", birth="1980-04-02", gender="female", mrn=None, given=None, **extra):
    name = {"family": family}
    if given:
        name["given"] = given
    b = {"resourceType": "Patient", "id": i,
         "identifier": [{"system": MRN, "value": mrn or "MRN-" + i}],
         "name": [name], "gender": gender, "birthDate": birth}
    b.update(extra)
    return b


def sr(i, pat, code="GLU", authored="2026-03-01", status="active", **extra):
    b = {"resourceType": "ServiceRequest", "id": i, "status": status, "intent": "order",
         "category": [{"coding": [{"system": SCT, "code": LAB_PROC, "display": "Laboratory procedure"}]}],
         "code": {"coding": [{"system": LAB, "code": code}]},
         "subject": {"reference": "Patient/" + pat}, "authoredOn": authored}
    b.update(extra)
    return b


def qty(value, unit):
    return {"value": value, "unit": unit, "system": UCUM, "code": unit}


def obs(i, pat, srid, code="GLU", eff="2026-03-02", status="final", value=5.4, unit=None,
        dar=None, interp=None, issued="auto", **extra):
    b = {"resourceType": "Observation", "id": i, "status": status,
         "category": [{"coding": [{"system": OBSCAT, "code": "laboratory"}]}],
         "code": {"coding": [{"system": LAB, "code": code}]},
         "subject": {"reference": "Patient/" + pat},
         "basedOn": [{"reference": "ServiceRequest/" + srid}],
         "effectiveDateTime": eff}
    if V >= 2 and issued is not None:
        b["issued"] = (eff + "T09:30:00Z") if issued == "auto" else issued
    if value is not None:
        u = unit or lab_tests(max(V, 1)).get(code, ("", "mmol/L"))[1]
        b["valueQuantity"] = qty(value, u)
    if dar:
        b["dataAbsentReason"] = {"coding": [{"system": DAR, "code": dar, "display": DAR_CODES.get(dar, dar)}]}
    if interp:
        b["interpretation"] = [{"coding": [{"system": FLAG, "code": interp}]}]
    b.update(extra)
    return b


def without(b, *keys):
    b = copy.deepcopy(b)
    for k in keys:
        b.pop(k, None)
    return b


def with_(b, **kv):
    b = copy.deepcopy(b)
    b.update(kv)
    return b


# ---------------------------------------------------------------- step builders
def PUT(body, kind="setup", tests="setup", st="ok"):
    return {"do": "PUT", "path": "%s/%s" % (body["resourceType"], body["id"]), "body": body,
            "kind": kind, "tests": tests, "_want": {"status": st}}


def POST(body, kind="setup", tests="setup", st="ok"):
    return {"do": "POST", "path": body["resourceType"], "body": body, "kind": kind, "tests": tests,
            "_want": {"status": st}}


def DEL(path, kind, tests, st):
    return {"do": "DELETE", "path": path, "kind": kind, "tests": tests, "_want": {"status": st}}


def GET(path, kind, tests, **want):
    """want: status, ids (+ordered), included, total, count, values; a value of None is
    filled in from the model."""
    return {"do": "GET", "path": path, "kind": kind, "tests": tests, "_want": want}


def S(about, *steps):
    return {"about": about, "steps": [s for s in steps if s]}


# ---------------------------------------------------------------- scenarios
def sc_patient_items():
    full = patient("p1", given=["Anna", "Maria"], active=True, deceasedDateTime="2026-01-10",
                   telecom=[{"system": "phone", "value": "+420 601 111 222"},
                            {"system": "email", "value": "anna.novak@example.org"}])
    return S("Patient items, accepted and refused",
             PUT(full, "rule", "telecom"),
             PUT(patient("p2", "Svoboda", gender="male"), "rule", "gender"),
             PUT(patient("p3", "Dvorak", gender="other"), "rule", "gender"),
             PUT(patient("p4", "Cerny", gender="unknown"), "rule", "gender"),
             PUT(with_(patient("p5", "Kral"), identifier=[{"system": "http://example.org/other-ids", "value": "MRN-p5"}]),
                 "rule", "identifier", "refused"),
             GET("Patient/p5", "rule", "identifier", status="absent"),
             PUT(patient("p5", "Kral", birth="1980"), "rule", "birthDate", "refused"),
             PUT(with_(patient("p5"), name=[{"given": ["Jan"]}]), "rule", "name.family", "refused"),
             PUT(patient("p5", "Kral", telecom=[{"system": "fax", "value": "+420 222 333 444"}]),
                 "rule", "telecom", "refused"),
             PUT(patient("p5", "Kral", birth="1980-04-02", deceasedDateTime="1980-04-01"), "rule", "R1", "refused"),
             GET("Patient?identifier=MRN-p5", "rule", "R1", ids=[]),
             PUT(patient("p5", "Kral", birth="1980-04-02", deceasedDateTime="1980-04-02"), "rule", "R1"),
             GET("Patient/p1", "rule", "name.given",
                 values={"name[0].given[1]": "Maria", "telecom[1].system": "email",
                         "deceasedDateTime": "2026-01-10", "active": True}),
             )


def sc_patient_items2():
    return S("Patient items: counts and missing ones",
             PUT(patient("p1", "Horak", given=["Petr"], active=False)),
             PUT(without(patient("p2", "Benes"), "gender"), "rule", "gender", "refused"),
             PUT(without(patient("p2", "Benes"), "identifier"), "rule", "identifier", "refused"),
             PUT(without(patient("p2", "Benes"), "birthDate"), "rule", "birthDate", "refused"),
             PUT(with_(patient("p2"), name=[{"family": "Benes"}, {"family": "Benesova"}]), "rule", "name", "refused"),
             PUT(patient("p2", "Benes", given=["A", "B", "C", "D"]), "rule", "name.given", "refused"),
             PUT(patient("p2", "Benes", given=["A", "B", "C"]), "rule", "name.given"),
             PUT(with_(patient("p3", "Pokorny"), identifier=[{"system": MRN, "value": "MRN-p3"},
                                                              {"system": MRN, "value": "MRN-p3b"}]),
                 "rule", "identifier", "refused"),
             PUT(patient("p3", "Pokorny", telecom=[{"system": "phone", "value": "1"}, {"system": "phone", "value": "2"},
                                                   {"system": "email", "value": "x@example.org"}]),
                 "rule", "telecom", "refused"),
             PUT(patient("p3", "Pokorny", deceasedDateTime="2025-11"), "rule", "deceasedDateTime", "refused"),
             PUT(patient("p1", "Horak", birth="1980-04", given=["Petr"]), "rule", "birthDate", "refused"),
             GET("Patient/p1", "rule", "birthDate", values={"birthDate": "1980-04-02", "active": False,
                                                            "meta.versionId": "1"}),
             GET("Patient?identifier=%s|MRN-p3" % MRN, "rule", "telecom", total=0),
             )


def sc_sr_items():
    return S("ServiceRequest items, accepted and refused",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1", priority="stat", note=[{"text": "Patient in emergency room"}],
                    occurrenceDateTime="2026-03-03"), "rule", "priority"),
             PUT(sr("sr2", "p1", "HGB"), "rule", "status"),
             PUT(sr("sr3", "p1", "K", priority="routine", note=[{"text": "Fasting"}]), "rule", "note"),
             PUT(sr("sr4", "p1", "NA", priority="urgent", occurrenceDateTime="2026-03-01"), "rule", "R2"),
             PUT(sr("sr5", "p1", status="draft"), "rule", "status", "refused"),
             PUT(with_(sr("sr5", "p1"), intent="plan"), "rule", "intent", "refused"),
             PUT(with_(sr("sr5", "p1"), category=[{"coding": [{"system": SCT, "code": "15220000"}]}]),
                 "rule", "category", "refused"),
             PUT(sr("sr5", "p1", "XYZ"), "rule", "code", "refused"),
             PUT(with_(sr("sr5", "p1"), code={"coding": [{"system": "http://loinc.org", "code": "2345-7"}]}),
                 "rule", "code", "refused"),
             PUT(sr("sr5", "p1", authored="2026-03"), "rule", "authoredOn", "refused"),
             PUT(sr("sr5", "p1", authored="2026-03-05", occurrenceDateTime="2026-03-04"), "rule", "R2", "refused"),
             PUT(sr("sr5", "p1", priority="stat"), "rule", "R3", "refused"),
             PUT(sr("sr5", "p1", priority="asap"), "rule", "priority", "refused"),
             PUT(sr("sr5", "p1", note=[{"text": "one"}, {"text": "two"}]), "rule", "note", "refused"),
             GET("ServiceRequest?patient=p1", "rule", "R3",
                 ids=["ServiceRequest/sr1", "ServiceRequest/sr2", "ServiceRequest/sr3", "ServiceRequest/sr4"]),
             GET("ServiceRequest/sr1", "rule", "priority",
                 values={"priority": "stat", "note[0].text": "Patient in emergency room",
                         "occurrenceDateTime": "2026-03-03"}),
             )


def sc_obs_items():
    return S("Observation items, accepted and refused",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(obs("o1", "p1", "sr1", interp="N"), "rule", "interpretation"),
             PUT(obs("o2", "p1", "sr1", status="preliminary", value=6.1), "rule", "status"),
             PUT(obs("o3", "p1", "sr1", status="cancelled", value=None, dar="not-performed"), "rule", "dataAbsentReason"),
             PUT(obs("o4", "p1", "sr1", status="preliminary", value=None, dar="error"), "rule", "dataAbsentReason"),
             PUT(obs("o5", "p1", "sr1", status="corrected", value=5.9), "rule", "status"),
             PUT(obs("o6", "p1", "sr1", status="registered"), "rule", "status", "refused"),
             PUT(obs("o6", "p1", "sr1", status="amended"), "rule", "status", "refused"),
             PUT(with_(obs("o6", "p1", "sr1"), category=[{"coding": [{"system": OBSCAT, "code": "vital-signs"}]}]),
                 "rule", "category", "refused"),
             PUT(without(obs("o6", "p1", "sr1"), "category"), "rule", "category", "refused"),
             PUT(obs("o6", "p1", "sr1", status="preliminary", value=None, dar="unknown"),
                 "rule", "dataAbsentReason", "refused"),
             PUT(obs("o6", "p1", "sr1", interp="HH"), "rule", "interpretation", "refused"),
             PUT(obs("o6", "p1", "sr1", eff="2026-03-02T10:00:00Z", issued="2026-03-02T11:00:00Z"),
                 "rule", "effectiveDateTime", "refused"),
             PUT(without(obs("o6", "p1", "sr1"), "basedOn"), "rule", "basedOn", "refused"),
             PUT(with_(obs("o6", "p1", "sr1"), valueQuantity={"unit": "mmol/L", "system": UCUM, "code": "mmol/L"}),
                 "rule", "valueQuantity", "refused"),
             GET("Observation?patient=p1", "rule", "valueQuantity",
                 ids=["Observation/o1", "Observation/o2", "Observation/o3", "Observation/o4", "Observation/o5"]),
             GET("Observation/o3", "rule", "dataAbsentReason",
                 values={"status": "cancelled", "dataAbsentReason.coding[0].code": "not-performed"}),
             GET("Observation/o1", "rule", "interpretation",
                 values={"interpretation[0].coding[0].code": "N", "valueQuantity.value": 5.4,
                         "valueQuantity.code": "mmol/L"}),
             )


def sc_obs_rules():
    return S("Observation rules R4 to R7",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(sr("sr2", "p1", "HGB")),
             PUT(obs("o1", "p1", "sr1", status="preliminary", value=None), "rule", "R4", "refused"),
             GET("Observation/o1", "rule", "R4", status="absent"),
             PUT(obs("o1", "p1", "sr1", status="cancelled", value=4.0), "rule", "R5", "refused"),
             PUT(obs("o1", "p1", "sr1", status="final", value=None, dar="error"), "rule", "R5", "refused"),
             PUT(obs("o1", "p1", "sr1", status="corrected", value=None, dar="error"), "rule", "R5", "refused"),
             PUT(obs("o1", "p1", "sr1", value=-0.1), "rule", "R6", "refused"),
             PUT(obs("o1", "p1", "sr1", value=1000.5), "rule", "R6", "refused"),
             PUT(obs("o1", "p1", "sr1", value=0), "rule", "R6"),
             PUT(obs("o2", "p1", "sr1", value=1000), "rule", "R6"),
             PUT(obs("o3", "p1", "sr2", "HGB", value=13.5, unit="mmol/L"), "rule", "R7", "refused"),
             PUT(obs("o3", "p1", "sr2", "HGB", value=13.5, unit="g/dL"), "rule", "R7"),
             PUT(obs("o4", "p1", "sr1", value=95, unit="mg/dL"), "rule", "R7", "refused"),
             GET("Observation?patient=p1", "rule", "R7",
                 ids=["Observation/o1", "Observation/o2", "Observation/o3"]),
             GET("Observation/o1", "rule", "R6", values={"valueQuantity.value": 0, "status": "final"}),
             )


def sc_x2():
    return S("X2: a result refers to a held, matching, unrevoked order",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", "GLU")),
             PUT(sr("sr2", "p2", "HGB")),
             PUT(sr("sr3", "p1", "K", status="revoked")),
             PUT(obs("o1", "p1", "sr9"), "across", "X2", "refused"),
             PUT(obs("o1", "p2", "sr1"), "across", "X2", "refused"),
             PUT(obs("o1", "p1", "sr1", "HGB", value=13.0), "across", "X2", "refused"),
             PUT(obs("o1", "p1", "sr3", "K", value=4.1), "across", "X2", "refused"),
             GET("Observation?patient=p1", "across", "X2", ids=[]),
             PUT(obs("o1", "p1", "sr1"), "across", "X2"),
             PUT(with_(sr("sr1", "p1"), status="completed")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-03"), "across", "X2"),
             PUT(obs("o3", "p2", "sr2", "HGB", value=12.8), "across", "X2"),
             PUT(with_(sr("sr2", "p2", "HGB"), status="revoked")),
             PUT(obs("o3", "p2", "sr2", "HGB", value=12.9, status="corrected"), "across", "X2", "refused"),
             GET("Observation/o3", "across", "X2", values={"valueQuantity.value": 12.8, "status": "final"}),
             GET("Observation?patient=p1", "across", "X2", ids=["Observation/o1", "Observation/o2"]),
             )


def sc_x3():
    o = lambda **k: obs("o1", "p1", "sr1", **k)
    return S("X3: how a result's status may change",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(o(status="preliminary", value=5.0)),
             PUT(o(status="preliminary", value=5.1), "across", "X3"),
             PUT(o(status="final", value=5.1), "across", "X3"),
             PUT(o(status="preliminary", value=5.1), "across", "X3", "refused"),
             GET("Observation/o1", "across", "X3", values={"status": "final", "meta.versionId": "3"}),
             PUT(o(status="final", value=5.2), "across", "X3", "refused"),
             PUT(o(status="corrected", value=5.3), "across", "X3"),
             PUT(o(status="corrected", value=5.4), "across", "X3"),
             PUT(o(status="final", value=5.4), "across", "X3", "refused"),
             GET("Observation/o1", "across", "X3", values={"status": "corrected", "valueQuantity.value": 5.4}),
             PUT(o(status="cancelled", value=None, dar="error"), "across", "X3"),
             PUT(o(status="cancelled", value=None, dar="not-performed"), "across", "X3", "refused"),
             PUT(o(status="corrected", value=5.4), "across", "X3", "refused"),
             GET("Observation/o1", "across", "X3", values={"status": "cancelled",
                                                           "dataAbsentReason.coding[0].code": "error"}),
             GET("Observation/o1/_history", "life", "L4", count=6),
             PUT(obs("o2", "p1", "sr1", status="final", value=6.0)),
             PUT(obs("o2", "p1", "sr1", status="cancelled", value=None, dar="error"), "across", "X3"),
             GET("Observation?patient=p1&status=cancelled", "query", "Q4",
                 ids=["Observation/o1", "Observation/o2"]),
             )


def sc_x4_x1():
    return S("X4 closed orders and X1 held patient",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(with_(sr("sr1", "p1"), status="completed"), "across", "X4"),
             PUT(with_(sr("sr1", "p1"), status="completed", note=[{"text": "late note"}]), "across", "X4", "refused"),
             PUT(with_(sr("sr1", "p1"), status="active"), "across", "X4", "refused"),
             GET("ServiceRequest/sr1", "across", "X4", values={"status": "completed", "meta.versionId": "2"}),
             PUT(sr("sr2", "p1", "HGB", status="revoked"), "across", "X4"),
             PUT(sr("sr2", "p1", "HGB", status="active"), "across", "X4", "refused"),
             PUT(sr("sr3", "p1", "K")),
             PUT(sr("sr3", "p1", "K", status="revoked"), "across", "X4"),
             PUT(sr("sr3", "p1", "K", status="completed"), "across", "X4", "refused"),
             GET("ServiceRequest?patient=p1&status=revoked", "query", "Q5",
                 ids=["ServiceRequest/sr2", "ServiceRequest/sr3"]),
             PUT(sr("sr4", "p9"), "across", "X1", "refused"),
             GET("ServiceRequest/sr4", "across", "X1", status="absent"),
             PUT(patient("p9", "Mares")),
             PUT(sr("sr4", "p9"), "across", "X1"),
             PUT(sr("sr5", "p8", "NA"), "across", "X1", "refused"),
             GET("ServiceRequest?status=active", "across", "X1", ids=["ServiceRequest/sr4"]),
             )


def sc_life():
    return S("Lives: updates, deletes and versions",
             PUT(patient("p1", "Novak")),
             PUT(patient("p1", "Novakova", given=["Eva"]), "life", "L1"),
             GET("Patient/p1", "life", "L1", values={"name[0].family": "Novakova", "meta.versionId": "2"}),
             DEL("Patient/p1", "life", "L1", "refused"),
             GET("Patient/p1", "life", "L1", status="ok"),
             GET("Patient/p1/_history", "life", "L4", count=2),
             PUT(sr("sr1", "p1")),
             PUT(sr("sr1", "p1", priority="urgent"), "life", "L2"),
             DEL("ServiceRequest/sr1", "life", "L2", "refused"),
             GET("ServiceRequest/sr1", "life", "L2", values={"priority": "urgent"}),
             GET("ServiceRequest/sr1/_history", "life", "L4", count=2),
             PUT(obs("o1", "p1", "sr1", status="preliminary")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-04")),
             PUT(obs("o1", "p1", "sr1", status="final", value=5.6), "life", "L3"),
             DEL("Observation/o1", "life", "L3", "ok"),
             GET("Observation/o1", "life", "L3", status="absent"),
             GET("Observation?patient=p1", "life", "L3", ids=["Observation/o2"]),
             GET("Observation?patient=p1&_summary=count", "life", "L3", total=1),
             GET("Observation/o2/_history", "life", "L4", count=1),
             )


def sc_q2():
    return S("Q2: results of a patient for a test",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", "GLU")),
             PUT(sr("sr2", "p1", "HGB")),
             PUT(sr("sr3", "p2", "GLU")),
             PUT(obs("o1", "p1", "sr1", "GLU")),
             PUT(obs("o2", "p1", "sr2", "HGB", value=14.1)),
             PUT(obs("o3", "p2", "sr3", "GLU")),
             PUT(obs("o4", "p1", "sr1", "GLU", eff="2026-03-09", value=6.2)),
             GET("Observation?patient=p1&code=GLU", "query", "Q2", ids=["Observation/o1", "Observation/o4"]),
             GET("Observation?patient=Patient/p1&code=%s|GLU" % LAB, "query", "Q2",
                 ids=["Observation/o1", "Observation/o4"]),
             GET("Observation?patient=p2&code=GLU", "query", "Q2", ids=["Observation/o3"]),
             GET("Observation?patient=p1&code=HGB", "query", "Q2", ids=["Observation/o2"]),
             GET("Observation?patient=p1&code=GLU,HGB", "query", "Q2",
                 ids=["Observation/o1", "Observation/o2", "Observation/o4"]),
             GET("Observation?patient=p1&code=http://loinc.org|GLU", "query", "Q2", ids=[]),
             GET("Observation?code=GLU", "query", "Q2", ids=["Observation/o1", "Observation/o3", "Observation/o4"]),
             GET("Observation?patient=p2&code=HGB", "query", "Q2", ids=[], total=0),
             )


def sc_q3():
    return S("Q3: results of a patient in a date range",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", authored="2026-02-01")),
             PUT(sr("sr2", "p2", authored="2026-02-01")),
             PUT(obs("o1", "p1", "sr1", eff="2026-02-28")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-01")),
             PUT(obs("o3", "p1", "sr1", eff="2026-03-15")),
             PUT(obs("o4", "p1", "sr1", eff="2026-03-31")),
             PUT(obs("o5", "p1", "sr1", eff="2026-04-01")),
             PUT(obs("o6", "p2", "sr2", eff="2026-03-10")),
             GET("Observation?patient=p1&date=ge2026-03-01&date=le2026-03-31", "query", "Q3",
                 ids=["Observation/o2", "Observation/o3", "Observation/o4"]),
             GET("Observation?date=gt2026-03-01&date=lt2026-03-31", "query", "Q3",
                 ids=["Observation/o3", "Observation/o6"]),
             GET("Observation?patient=p1&date=2026-03-15", "query", "Q3", ids=["Observation/o3"]),
             GET("Observation?patient=p1&date=eq2026-04-01", "query", "Q3", ids=["Observation/o5"]),
             GET("Observation?patient=p1&date=lt2026-03-01", "query", "Q3", ids=["Observation/o1"]),
             GET("Observation?patient=p2&date=ge2026-03-11", "query", "Q3", ids=[]),
             GET("Observation?patient=p1&date=ge2026-03-31", "query", "Q3", ids=["Observation/o4", "Observation/o5"]),
             )


def sc_q4():
    return S("Q4: results by status",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1")),
             PUT(sr("sr2", "p2")),
             PUT(obs("o1", "p1", "sr1", status="preliminary")),
             PUT(obs("o2", "p1", "sr1", status="final", eff="2026-03-03")),
             PUT(obs("o3", "p1", "sr1", status="corrected", eff="2026-03-04")),
             PUT(obs("o4", "p1", "sr1", status="cancelled", value=None, dar="not-performed", eff="2026-03-05")),
             PUT(obs("o5", "p2", "sr2", status="final")),
             GET("Observation?status=final", "query", "Q4", ids=["Observation/o2", "Observation/o5"]),
             GET("Observation?patient=p1&status=final,corrected", "query", "Q4",
                 ids=["Observation/o2", "Observation/o3"]),
             GET("Observation?status=cancelled", "query", "Q4", ids=["Observation/o4"]),
             GET("Observation?patient=p2&status=preliminary", "query", "Q4", ids=[]),
             PUT(obs("o1", "p1", "sr1", status="final", value=5.5)),
             GET("Observation?patient=p1&status=final", "query", "Q4", ids=["Observation/o1", "Observation/o2"]),
             GET("Observation?status=preliminary", "query", "Q4", ids=[]),
             )


def sc_q5():
    return S("Q5: orders of a patient by status, sorted by date",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", authored="2026-03-05")),
             PUT(sr("sr2", "p1", "HGB", authored="2026-03-01")),
             PUT(sr("sr3", "p1", "K", authored="2026-03-10", status="completed")),
             PUT(sr("sr4", "p1", "NA", authored="2026-02-20", status="revoked")),
             PUT(sr("sr5", "p1", authored="2026-03-15")),
             PUT(sr("sr6", "p2", authored="2026-03-12")),
             GET("ServiceRequest?patient=p1&status=active&_sort=-authored", "query", "Q5",
                 ids=["ServiceRequest/sr5", "ServiceRequest/sr1", "ServiceRequest/sr2"], ordered=True),
             GET("ServiceRequest?patient=p1&status=active,completed&_sort=authored", "query", "Q5",
                 ids=["ServiceRequest/sr2", "ServiceRequest/sr1", "ServiceRequest/sr3", "ServiceRequest/sr5"],
                 ordered=True),
             GET("ServiceRequest?patient=p1&status=revoked", "query", "Q5", ids=["ServiceRequest/sr4"]),
             GET("ServiceRequest?patient=Patient/p2", "query", "Q5", ids=["ServiceRequest/sr6"]),
             GET("ServiceRequest?status=active&_sort=-authored&_count=2", "query", "Q5",
                 ids=["ServiceRequest/sr5", "ServiceRequest/sr6"], ordered=True, count=2, total=4),
             GET("ServiceRequest?patient=p1&authored=ge2026-03-05&_sort=authored", "query", "Q5",
                 ids=["ServiceRequest/sr1", "ServiceRequest/sr3", "ServiceRequest/sr5"], ordered=True),
             )


def sc_q6():
    dates = ["2026-03-12", "2026-03-02", "2026-03-20", "2026-03-05", "2026-03-09"]
    steps = [PUT(patient("p1")), PUT(patient("p2", "Svoboda")), PUT(sr("sr1", "p1")), PUT(sr("sr2", "p2"))]
    for n, d in enumerate(dates, 1):
        steps.append(PUT(obs("o%d" % n, "p1", "sr1", eff=d, value=5.0 + n / 10)))
    steps.append(PUT(obs("o6", "p2", "sr2", eff="2026-03-25")))
    return S("Q6: newest results a page at a time",
             *steps,
             GET("Observation?patient=p1&_sort=-date&_count=2", "query", "Q6",
                 ids=["Observation/o3", "Observation/o1"], ordered=True, count=2, total=5),
             GET("Observation?patient=p1&_sort=date&_count=3", "query", "Q6",
                 ids=["Observation/o2", "Observation/o4", "Observation/o5"], ordered=True, count=3, total=5),
             GET("Observation?patient=p1&_sort=-date&_count=10", "query", "Q6",
                 ids=["Observation/o3", "Observation/o1", "Observation/o5", "Observation/o4", "Observation/o2"],
                 ordered=True, count=5),
             GET("Observation?_sort=-date&_count=1", "query", "Q6", ids=["Observation/o6"], ordered=True, count=1,
                 total=6),
             DEL("Observation/o3", "life", "L3", "ok"),
             GET("Observation?patient=p1&_sort=-date&_count=2", "life", "L3",
                 ids=["Observation/o1", "Observation/o5"], ordered=True, count=2, total=4),
             )


def sc_q7_q1():
    return S("Q1 patient by MRN, Q7 counts",
             PUT(patient("p1", mrn="MRN-001")),
             PUT(patient("p2", "Svoboda", mrn="MRN-002")),
             POST(without(patient("x", "Mares", mrn="MRN-777"), "id"), "query", "Q1"),
             GET("Patient?identifier=%s|MRN-777" % MRN, "query", "Q1", total=1),
             GET("Patient?identifier=MRN-001", "query", "Q1", ids=["Patient/p1"]),
             GET("Patient?identifier=MRN-001,MRN-002", "query", "Q1", ids=["Patient/p1", "Patient/p2"]),
             GET("Patient?identifier=http://example.org/other-ids|MRN-001", "query", "Q1", ids=[], total=0),
             PUT(sr("sr1", "p1")),
             PUT(sr("sr2", "p2")),
             PUT(obs("o1", "p1", "sr1")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-03")),
             PUT(obs("o3", "p1", "sr1", status="preliminary", eff="2026-03-04")),
             PUT(obs("o4", "p2", "sr2")),
             GET("Observation?patient=p1&_summary=count", "query", "Q7", total=3),
             GET("Observation?patient=p1&status=final&_summary=count", "query", "Q7", total=2),
             GET("Observation?patient=p2&status=preliminary&_summary=count", "query", "Q7", total=0),
             GET("Patient?identifier=MRN-777&_summary=count", "query", "Q7", total=1),
             )


def sc_q8():
    return S("Q8: results with their orders",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", "GLU")),
             PUT(sr("sr2", "p1", "HGB")),
             PUT(sr("sr3", "p1", "K")),
             PUT(sr("sr4", "p2", "GLU")),
             PUT(obs("o1", "p1", "sr1")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-05")),
             PUT(obs("o3", "p1", "sr2", "HGB", value=13.2)),
             PUT(obs("o4", "p2", "sr4")),
             GET("Observation?patient=p1&_include=Observation:based-on", "query", "Q8",
                 ids=["Observation/o1", "Observation/o2", "Observation/o3"],
                 included=["ServiceRequest/sr1", "ServiceRequest/sr2"]),
             GET("Observation?code=GLU&_include=Observation:based-on", "query", "Q8",
                 ids=["Observation/o1", "Observation/o2", "Observation/o4"],
                 included=["ServiceRequest/sr1", "ServiceRequest/sr4"]),
             GET("Observation?patient=p2&code=HGB&_include=Observation:based-on", "query", "Q8",
                 ids=[], included=[]),
             GET("Observation?patient=p1&code=HGB", "query", "Q8", ids=["Observation/o3"], included=[]),
             )


def sc_codes():
    v = V
    tests = lab_tests(v)
    steps = [PUT(patient("p1"))]
    flags = list(FLAGS)
    prio = [("routine", None), ("urgent", None), ("stat", [{"text": "Call result to ward"}])]
    ids = []
    for n, (code, (_, unit)) in enumerate(sorted(tests.items())):
        p, note = prio[n % 3]
        extra = {"priority": p}
        if note:
            extra["note"] = note
        steps.append(PUT(sr("sr-" + code.lower(), "p1", code, **extra), "rule", "code"))
        kw = {"interp": flags[n]} if n < len(flags) else {}
        steps.append(PUT(obs("o-" + code.lower(), "p1", "sr-" + code.lower(), code, value=4.5, unit=unit, **kw),
                         "rule", "interpretation" if kw else "code"))
        ids.append(code)
    for f in flags[len(ids):]:
        steps.append(PUT(obs("o-flag-" + f.lower(), "p1", "sr-glu", "GLU", value=3.0, interp=f), "rule", "interpretation"))
    steps.append(PUT(obs("o-dar1", "p1", "sr-glu", "GLU", status="cancelled", value=None, dar="not-performed",
                         eff="2026-03-04"), "rule", "dataAbsentReason"))
    steps.append(PUT(obs("o-dar2", "p1", "sr-glu", "GLU", status="preliminary", value=None, dar="error",
                         eff="2026-03-05"), "rule", "dataAbsentReason"))
    steps.append(PUT(sr("sr-done", "p1", "GLU", status="completed"), "rule", "status"))
    steps.append(PUT(sr("sr-off", "p1", "GLU", status="revoked"), "rule", "status"))
    for code in sorted(tests)[:3]:
        steps.append(GET("Observation?code=" + code, "query", "Q2", ids=None))
    steps.append(GET("ServiceRequest?patient=p1&status=active", "query", "Q5", ids=None))
    return S("every code of every coded list", *steps)


# ---- v2
def sc_issued():
    return S("issued is required, in UTC",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(obs("o1", "p1", "sr1", issued=None), "rule", "issued", "refused"),
             GET("Observation/o1", "rule", "issued", status="absent"),
             PUT(obs("o1", "p1", "sr1", issued="2026-03-02T10:30:00+01:00"), "rule", "issued", "refused"),
             PUT(obs("o1", "p1", "sr1", issued="2026-03-02T09:30:00Z"), "rule", "issued"),
             PUT(obs("o2", "p1", "sr1", status="preliminary", issued=None), "rule", "issued", "refused"),
             PUT(obs("o3", "p1", "sr1", status="cancelled", value=None, dar="error", issued=None),
                 "rule", "issued", "refused"),
             GET("Observation?patient=p1", "rule", "issued", ids=["Observation/o1"]),
             GET("Observation?patient=p1&_summary=count", "query", "Q7", total=1),
             PUT(obs("o1", "p1", "sr1", status="corrected", value=5.8, issued=None), "rule", "issued", "refused"),
             GET("Observation/o1", "rule", "issued", values={"status": "final", "issued": "2026-03-02T09:30:00Z"}),
             PUT(obs("o1", "p1", "sr1", status="corrected", value=5.8, issued="2026-03-04T08:00:00.250Z"), "rule", "issued"),
             GET("Observation/o1", "rule", "issued", values={"status": "corrected",
                                                             "issued": "2026-03-04T08:00:00.250Z"}),
             )


def sc_r8():
    return S("R8: issued not before the result's date",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-02", issued="2026-03-01T23:59:59Z"), "rule", "R8", "refused"),
             GET("Observation/o1", "rule", "R8", status="absent"),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-02", issued="2026-03-02T00:00:00Z"), "rule", "R8"),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-02", status="corrected", value=5.9,
                     issued="2026-02-28T12:00:00Z"), "rule", "R8", "refused"),
             GET("Observation/o1", "rule", "R8", values={"status": "final", "valueQuantity.value": 5.4}),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-10", status="preliminary", issued="2026-03-09T12:00:00Z"),
                 "rule", "R8", "refused"),
             PUT(obs("o3", "p1", "sr1", eff="2026-03-10", issued="2026-03-11T08:00:00Z"), "rule", "R8"),
             GET("Observation?patient=p1&date=ge2026-03-01", "rule", "R8", ids=["Observation/o1", "Observation/o3"]),
             GET("Observation?patient=p1&status=preliminary&_summary=count", "query", "Q7", total=0),
             )


def sc_q9():
    return S("Q9: results of one order",
             PUT(patient("p1")),
             PUT(patient("p2", "Svoboda")),
             PUT(sr("sr1", "p1", "GLU")),
             PUT(sr("sr2", "p1", "GLU", authored="2026-03-02")),
             PUT(sr("sr3", "p2", "GLU")),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-02")),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-06", status="preliminary")),
             PUT(obs("o3", "p1", "sr2", eff="2026-03-04")),
             PUT(obs("o4", "p2", "sr3")),
             GET("Observation?based-on=ServiceRequest/sr1", "query", "Q9", ids=["Observation/o1", "Observation/o2"]),
             GET("Observation?based-on=sr2", "query", "Q9", ids=["Observation/o3"]),
             GET("Observation?based-on=sr1,sr3", "query", "Q9",
                 ids=["Observation/o1", "Observation/o2", "Observation/o4"]),
             GET("Observation?based-on=sr1&status=final", "query", "Q9", ids=["Observation/o1"]),
             GET("Observation?based-on=sr1&_sort=-date", "query", "Q9",
                 ids=["Observation/o2", "Observation/o1"], ordered=True),
             GET("Observation?based-on=sr2&_summary=count", "query", "Q9", total=1),
             GET("Observation?based-on=sr3&_include=Observation:based-on", "query", "Q9",
                 ids=["Observation/o4"], included=["ServiceRequest/sr3"]),
             DEL("Observation/o2", "life", "L3", "ok"),
             GET("Observation?based-on=ServiceRequest/sr1", "query", "Q9", ids=["Observation/o1"]),
             )


# ---- v3
def sc_codes_v3():
    return S("lab-test list: TSH and HBA1C added, CRP withdrawn",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1", "TSH"), "rule", "code"),
             PUT(sr("sr2", "p1", "HBA1C", authored="2026-03-03"), "rule", "code"),
             PUT(sr("sr3", "p1", "CRP"), "rule", "code", "refused"),
             GET("ServiceRequest/sr3", "rule", "code", status="absent"),
             PUT(obs("o1", "p1", "sr1", "TSH", value=2.1, unit="m[IU]/L"), "rule", "code"),
             PUT(obs("o2", "p1", "sr2", "HBA1C", eff="2026-03-04", value=6.1, unit="%"), "rule", "code"),
             PUT(obs("o3", "p1", "sr1", "TSH", eff="2026-03-05", value=2.4, unit="mIU/L"), "rule", "R7", "refused"),
             PUT(obs("o3", "p1", "sr2", "HBA1C", eff="2026-03-05", value=6.0, unit="mmol/L"), "rule", "R7", "refused"),
             GET("ServiceRequest?patient=p1", "query", "Q5", ids=["ServiceRequest/sr1", "ServiceRequest/sr2"]),
             GET("Observation?code=TSH", "query", "Q2", ids=["Observation/o1"]),
             GET("Observation?patient=p1&code=%s|HBA1C,TSH" % LAB, "query", "Q2",
                 ids=["Observation/o1", "Observation/o2"]),
             GET("Observation?patient=p1&_summary=count", "query", "Q7", total=2),
             PUT(sr("sr4", "p1", "GLU")),
             PUT(sr("sr4", "p1", "CRP"), "rule", "code", "refused"),
             GET("ServiceRequest/sr4", "rule", "code", values={"code.coding[0].code": "GLU"}),
             )


def sc_r9():
    return S("R9: a flag only with a measured value",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1")),
             PUT(obs("o1", "p1", "sr1", status="cancelled", value=None, dar="not-performed", interp="N"),
                 "rule", "R9", "refused"),
             GET("Observation/o1", "rule", "R9", status="absent"),
             PUT(obs("o1", "p1", "sr1", status="preliminary", value=None, dar="error", interp="H"),
                 "rule", "R9", "refused"),
             PUT(obs("o1", "p1", "sr1", status="final", value=12.5, interp="H"), "rule", "R9"),
             PUT(obs("o1", "p1", "sr1", status="cancelled", value=None, dar="error", interp="H"),
                 "rule", "R9", "refused"),
             GET("Observation/o1", "rule", "R9", values={"status": "final", "interpretation[0].coding[0].code": "H"}),
             PUT(obs("o1", "p1", "sr1", status="cancelled", value=None, dar="error"), "rule", "R9"),
             PUT(obs("o2", "p1", "sr1", status="preliminary", value=None, dar="error", interp="C"),
                 "rule", "R9", "refused"),
             GET("Observation?patient=p1&status=cancelled", "query", "Q4", ids=["Observation/o1"]),
             GET("Observation?patient=p1&_summary=count", "query", "Q7", total=1),
             )


def sc_x2_date():
    return S("X2: a result not dated before its order",
             PUT(patient("p1")),
             PUT(sr("sr1", "p1", authored="2026-03-10")),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-09"), "across", "X2", "refused"),
             GET("Observation/o1", "across", "X2", status="absent"),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-10"), "across", "X2"),
             PUT(obs("o2", "p1", "sr1", eff="2026-03-01", status="preliminary"), "across", "X2", "refused"),
             PUT(obs("o3", "p1", "sr1", eff="2026-03-12"), "across", "X2"),
             GET("Observation?based-on=sr1", "query", "Q9", ids=["Observation/o1", "Observation/o3"]),
             GET("Observation?patient=p1&date=lt2026-03-10", "query", "Q3", ids=[]),
             PUT(obs("o1", "p1", "sr1", eff="2026-03-05", status="corrected", value=5.5), "across", "X2", "refused"),
             GET("Observation/o1", "across", "X2", values={"effectiveDateTime": "2026-03-10", "status": "final"}),
             GET("Observation?patient=p1&_sort=date&_count=1", "query", "Q6",
                 ids=["Observation/o1"], ordered=True, count=1, total=2),
             )


def build(v):
    base = [sc_patient_items, sc_q2, sc_x2, sc_life, sc_sr_items, sc_q3, sc_x3, sc_q6, sc_obs_items, sc_q5,
            sc_x4_x1, sc_q7_q1, sc_obs_rules, sc_q4, sc_codes, sc_q8, sc_patient_items2]
    if v >= 2:
        base += [sc_issued, sc_q9, sc_r8]
    if v >= 3:
        base += [sc_codes_v3, sc_x2_date, sc_r9]
    return [f() for f in base]


# ---------------------------------------------------------------- run and check
def run(v):
    scenarios = build(v)
    out = []
    changes = 0
    seen = {"refused": set(), "Q": set(), "L": set()}
    accepted = []
    for n, s in enumerate(scenarios, 1):
        sid = "s%02d" % n
        assert 6 <= len(s["steps"]) <= 25, (sid, len(s["steps"]))
        m = Model(v)
        old = Model(v - 1) if v > 1 else None
        steps = []
        for st in s["steps"]:
            want = st.pop("_want")
            ans = m.do(st)
            exp = {}
            for k, x in want.items():
                if k == "ordered":
                    exp[k] = x
                    continue
                if x is None:
                    x = ans[k]
                exp[k] = x
            where = "%s %s %s" % (sid, st["do"], st["path"])
            assert agrees(ans, exp), (where, ans, exp)
            if st["do"] in ("PUT", "POST"):
                if ans["status"] == "refused":
                    assert ans["viol"] == [st["tests"]], (where, ans["viol"], st["tests"])
                    seen["refused"].add(st["tests"])
                else:
                    accepted.append(st["body"])
                assert st["kind"] != "setup" or exp["status"] == "ok", where
            if st["kind"] == "query":
                seen["Q"].add(st["tests"])
            if st["kind"] == "life":
                seen["L"].add(st["tests"])
            for ref in exp.get("ids", []) + exp.get("included", []):
                t, i = ref.split("/")
                assert m.cur(t, i), where
            if old is not None:
                oans = old.do(st)
                if not agrees(oans, exp):
                    st["change"] = True
                    changes += 1
            step = {"do": st["do"], "path": st["path"]}
            if "body" in st:
                step["body"] = st["body"]
            step["expect"] = exp
            step["kind"] = st["kind"]
            step["tests"] = st["tests"]
            if st.get("change"):
                step["change"] = True
            steps.append(step)
        out.append({"id": sid, "about": s["about"], "steps": steps})

    # coverage of the requirements
    R, X, Q, L = rules(v)
    missing = [r for r in R + X if r not in seen["refused"]]
    assert not missing, "rules never broken: %s" % missing
    assert set(Q) <= seen["Q"], "queries not run: %s" % (set(Q) - seen["Q"])
    assert set(L) <= seen["L"], "lives not shown: %s" % (set(L) - seen["L"])
    used = {"lab": set(), "flag": set(), "dar": set(), "gender": set(), "telecom": set(),
            "srstatus": set(), "priority": set(), "obsstatus": set()}
    optional = {"Patient": ["active", "deceasedDateTime", "telecom"],
                "ServiceRequest": ["occurrenceDateTime", "priority", "note"],
                "Observation": ["valueQuantity", "dataAbsentReason", "interpretation"]}
    given = set()
    left = set()
    for b in accepted:
        t = b["resourceType"]
        for o in optional[t]:
            (given if o in b else left).add((t, o))
        if t == "Patient":
            (given if b["name"][0].get("given") else left).add((t, "name.given"))
            used["gender"].add(b["gender"])
            used["telecom"] |= {c["system"] for c in b.get("telecom", [])}
        elif t == "ServiceRequest":
            used["lab"].add(b["code"]["coding"][0]["code"])
            used["srstatus"].add(b["status"])
            if "priority" in b:
                used["priority"].add(b["priority"])
        else:
            used["lab"].add(b["code"]["coding"][0]["code"])
            used["obsstatus"].add(b["status"])
            if "interpretation" in b:
                used["flag"].add(b["interpretation"][0]["coding"][0]["code"])
            if "dataAbsentReason" in b:
                used["dar"].add(b["dataAbsentReason"]["coding"][0]["code"])
    for t, opts in optional.items():
        for o in opts:
            assert (t, o) in given and (t, o) in left, (t, o)
    assert ("Patient", "name.given") in given and ("Patient", "name.given") in left
    full = {"lab": set(lab_tests(v)), "flag": set(FLAGS), "dar": set(DAR_CODES), "gender": set(GENDERS),
            "telecom": set(TELECOM), "srstatus": set(SR_STATUS), "priority": set(PRIORITY),
            "obsstatus": set(OBS_STATUS)}
    for k in full:
        assert used[k] == full[k], (k, used[k], full[k])
    if v > 1:
        assert changes >= 20, "only %d change steps" % changes
    assert len(out) >= 16
    ids = [s["id"] for s in out]
    assert len(ids) == len(set(ids))
    return out, changes


def main():
    out, changes = run(VERSION)
    path = os.path.join(HERE, "scenarios.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(path) as f:
        back = json.load(f)
    assert [s["id"] for s in back] == [s["id"] for s in out]
    nsteps = sum(len(s["steps"]) for s in out)
    print("v%d: %d scenarios, %d steps, %d change steps" % (VERSION, len(out), nsteps, changes))


if __name__ == "__main__":
    main()
