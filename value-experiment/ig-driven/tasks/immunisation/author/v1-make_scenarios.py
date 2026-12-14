#!/usr/bin/env python3
"""Generate scenarios.json for one version of the school immunisation register.

The version is the name of the directory this script lives in (v1, v2 or v3);
the same script is kept in each.  It holds a small model of the requirements of
every version.  Each expectation is worked out by running the steps against the
model of this version; a step is marked "change" when the model of the version
before would answer it otherwise.  The script also checks that every body is
valid FHIR R4 on its own, that each refused write breaks exactly the one
requirement it names, and that the scenarios cover what they must.

    python3 make_scenarios.py          # writes scenarios.json next to itself
"""
import copy
import datetime
import json
import os
import re
import sys

BASE = "http://example.org/fhir/immunisation/"
CS = BASE + "CodeSystem/"
VACC = CS + "vaccine"
REASON = CS + "not-done-reason"
POLICY = CS + "consent-policy"
PUPIL = BASE + "pupil-number"
SCHOOL = BASE + "school-urn"
LOINC = "http://loinc.org"
SCOPE = "http://terminology.hl7.org/CodeSystem/consentscope"
UCUM = "http://unitsofmeasure.org"

GENDERS = ["male", "female", "other", "unknown"]
CONSENT_STATUS = ["active", "inactive", "entered-in-error"]
DECISIONS = ["permit", "deny"]
DOSE_STATUS = ["completed", "not-done", "entered-in-error"]
REASONS = ["refused", "absent", "unwell", "contraindicated"]


def vaccine_codes(v):
    codes = ["hpv", "td-ipv", "menacwy", "laiv"]
    if v >= 3:
        codes = ["hpv", "td-ipv", "menacwy", "flu-inj", "mmr"]
    return codes


def flu(v):
    return "laiv" if v < 3 else "flu-inj"


DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_day(x):
    return isinstance(x, str) and bool(DAY.match(x))


def days(a, b):
    """Days from date a to date b."""
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


# --------------------------------------------------------------------------
# FHIR R4 structural validity (only what these bodies use)
# --------------------------------------------------------------------------
FHIR_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
FHIR_DATETIME = re.compile(
    r"^\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2}))?)?)?$")


def _keys(d, allowed, where, errs):
    if not isinstance(d, dict):
        errs.append(where + ": not an object")
        return False
    for k in d:
        if k not in allowed:
            errs.append("%s: unknown element %s" % (where, k))
    return True


def _str(x, where, errs):
    if not isinstance(x, str) or x == "":
        errs.append(where + ": not a non-empty string")


def _coding(c, where, errs):
    if _keys(c, {"system", "code", "display", "version"}, where, errs):
        for k in c:
            _str(c[k], where + "." + k, errs)


def _cc(c, where, errs):
    if _keys(c, {"coding", "text"}, where, errs):
        if "coding" in c:
            if not isinstance(c["coding"], list) or not c["coding"]:
                errs.append(where + ".coding: not a non-empty array")
            else:
                for i, x in enumerate(c["coding"]):
                    _coding(x, "%s.coding[%d]" % (where, i), errs)
        if "text" in c:
            _str(c["text"], where + ".text", errs)


def _identifier(x, where, errs):
    if _keys(x, {"system", "value", "use"}, where, errs):
        for k in x:
            _str(x[k], where + "." + k, errs)


def _ref(x, where, errs):
    if _keys(x, {"reference", "identifier", "display"}, where, errs):
        if "reference" in x:
            _str(x["reference"], where + ".reference", errs)
        if "display" in x:
            _str(x["display"], where + ".display", errs)
        if "identifier" in x:
            _identifier(x["identifier"], where + ".identifier", errs)


def _array(x, where, errs, fn):
    if not isinstance(x, list) or not x:
        errs.append(where + ": not a non-empty array")
        return
    for i, y in enumerate(x):
        fn(y, "%s[%d]" % (where, i), errs)


def fhir_errors(b):
    errs = []
    t = b.get("resourceType")
    if "id" in b and not re.match(r"^[A-Za-z0-9\-\.]{1,64}$", b["id"]):
        errs.append("bad id")
    if "meta" in b:
        errs.append("meta not used")
    if t == "Patient":
        _keys(b, {"resourceType", "id", "identifier", "active", "name", "telecom",
                  "gender", "birthDate", "managingOrganization"}, "Patient", errs)
        if "identifier" in b:
            _array(b["identifier"], "identifier", errs, _identifier)
        if "active" in b and not isinstance(b["active"], bool):
            errs.append("active not boolean")

        def name(n, w, e):
            if _keys(n, {"family", "given", "use", "text"}, w, e):
                if "family" in n:
                    _str(n["family"], w + ".family", e)
                if "given" in n:
                    _array(n["given"], w + ".given", e, _str)
        if "name" in b:
            _array(b["name"], "name", errs, name)

        def cp(c, w, e):
            if _keys(c, {"system", "value", "use"}, w, e):
                if "value" in c and "system" not in c:
                    e.append(w + ": cpt-2 value without system")
                if "system" in c and c["system"] not in (
                        "phone", "fax", "email", "pager", "url", "sms", "other"):
                    e.append(w + ".system: not a ContactPointSystem code")
                if "use" in c and c["use"] not in ("home", "work", "temp", "old", "mobile"):
                    e.append(w + ".use: bad code")
                if "value" in c:
                    _str(c["value"], w + ".value", e)
        if "telecom" in b:
            _array(b["telecom"], "telecom", errs, cp)
        if "gender" in b and b["gender"] not in GENDERS:
            errs.append("gender not an AdministrativeGender code")
        if "birthDate" in b and not (isinstance(b["birthDate"], str)
                                     and FHIR_DATE.match(b["birthDate"])):
            errs.append("birthDate not a FHIR date")
        if "managingOrganization" in b:
            _ref(b["managingOrganization"], "managingOrganization", errs)
    elif t == "Consent":
        _keys(b, {"resourceType", "id", "status", "scope", "category", "patient",
                  "dateTime", "policyRule", "provision"}, "Consent", errs)
        if b.get("status") not in ("draft", "proposed", "active", "rejected",
                                   "inactive", "entered-in-error"):
            errs.append("status missing or not a ConsentState code")
        if "scope" not in b:
            errs.append("scope missing")
        else:
            _cc(b["scope"], "scope", errs)
        if "category" not in b:
            errs.append("category missing")
        else:
            _array(b["category"], "category", errs, _cc)
        if "patient" in b:
            _ref(b["patient"], "patient", errs)
        else:
            errs.append("ppc-5: treatment scope needs a patient")
        if "dateTime" in b and not (isinstance(b["dateTime"], str)
                                    and FHIR_DATETIME.match(b["dateTime"])):
            errs.append("dateTime not a FHIR dateTime")
        if "policyRule" in b:
            _cc(b["policyRule"], "policyRule", errs)
        else:
            errs.append("ppc-1: policy or policyRule needed")
        if "provision" in b:
            p = b["provision"]
            if _keys(p, {"type", "code", "period"}, "provision", errs):
                if "type" in p and p["type"] not in DECISIONS:
                    errs.append("provision.type not a ConsentProvisionType code")
                if "code" in p:
                    _array(p["code"], "provision.code", errs, _cc)
                if "period" in p:
                    per = p["period"]
                    if _keys(per, {"start", "end"}, "provision.period", errs):
                        for k in per:
                            if not (isinstance(per[k], str) and FHIR_DATETIME.match(per[k])):
                                errs.append("period." + k + " not a dateTime")
                        if "start" in per and "end" in per and per["end"] < per["start"] \
                                and len(per["start"]) == len(per["end"]):
                            errs.append("per-1: period end before start")
    elif t == "Immunization":
        _keys(b, {"resourceType", "id", "status", "statusReason", "vaccineCode",
                  "patient", "occurrenceDateTime", "lotNumber", "doseQuantity",
                  "protocolApplied"}, "Immunization", errs)
        if b.get("status") not in DOSE_STATUS:
            errs.append("status missing or not an ImmunizationStatusCodes code")
        if "statusReason" in b:
            _cc(b["statusReason"], "statusReason", errs)
        if "vaccineCode" not in b:
            errs.append("vaccineCode missing")
        else:
            _cc(b["vaccineCode"], "vaccineCode", errs)
        if "patient" not in b:
            errs.append("patient missing")
        else:
            _ref(b["patient"], "patient", errs)
        if not (isinstance(b.get("occurrenceDateTime"), str)
                and FHIR_DATETIME.match(b["occurrenceDateTime"])):
            errs.append("occurrence[x] missing or bad")
        if "lotNumber" in b:
            _str(b["lotNumber"], "lotNumber", errs)
        if "doseQuantity" in b:
            q = b["doseQuantity"]
            if _keys(q, {"value", "unit", "system", "code"}, "doseQuantity", errs):
                if "value" in q and (isinstance(q["value"], bool)
                                     or not isinstance(q["value"], (int, float))):
                    errs.append("doseQuantity.value not a decimal")
                if "code" in q and "system" not in q:
                    errs.append("qty-3: code without system")

        def pa(x, w, e):
            if _keys(x, {"doseNumberPositiveInt", "doseNumberString", "series"}, w, e):
                n = x.get("doseNumberPositiveInt")
                if "doseNumberPositiveInt" in x and (isinstance(n, bool) or not isinstance(n, int) or n < 1):
                    e.append(w + ".doseNumberPositiveInt not a positiveInt")
                if "doseNumberPositiveInt" not in x and "doseNumberString" not in x:
                    e.append(w + ": doseNumber[x] missing")
        if "protocolApplied" in b:
            _array(b["protocolApplied"], "protocolApplied", errs, pa)
    else:
        errs.append("resource type not used here")
    return errs


# --------------------------------------------------------------------------
# The model of the requirements
# --------------------------------------------------------------------------
def one_coding(cc, system, codes):
    if not isinstance(cc, dict) or set(cc) - {"coding", "text"}:
        return False
    c = cc.get("coding")
    return (isinstance(c, list) and len(c) == 1 and c[0].get("system") == system
            and c[0].get("code") in codes)


def pupil_ref(r):
    if isinstance(r, dict) and isinstance(r.get("reference"), str):
        m = re.match(r"^Patient/([A-Za-z0-9\-\.]{1,64})$", r["reference"])
        if m:
            return m.group(1)
    return None


def get_path(res, path):
    cur = res
    for part in path.split("."):
        m = re.match(r"^([A-Za-z]+)(?:\[(\d+)\])?$", part)
        if not isinstance(cur, dict) or m.group(1) not in cur:
            return "<missing>"
        cur = cur[m.group(1)]
        if m.group(2) is not None:
            i = int(m.group(2))
            if not isinstance(cur, list) or i >= len(cur):
                return "<missing>"
            cur = cur[i]
    return cur


class Model:
    def __init__(self, v):
        self.v = v
        self.db = {}      # (type, id) -> {"versions": [...], "deleted": bool}
        self.seq = 0

    def held(self, t, i):
        e = self.db.get((t, i))
        return e is not None and not e["deleted"]

    def cur(self, t, i):
        return self.db[(t, i)]["versions"][-1] if self.held(t, i) else None

    def all(self, t):
        return [(i, e["versions"][-1]) for (tt, i), e in self.db.items()
                if tt == t and not e["deleted"]]

    # ---- rules -----------------------------------------------------------
    def violations(self, t, rid, b):
        v = self.v
        out = set()
        if t == "Patient":
            ids = b.get("identifier")
            r1 = (isinstance(ids, list) and len(ids) == 1 and ids[0].get("system") == PUPIL
                  and isinstance(ids[0].get("value"), str)
                  and re.fullmatch(r"[0-9]{8}", ids[0]["value"]) is not None)
            if not r1:
                out.add("R1")
            n = b.get("name")
            if not (isinstance(n, list) and len(n) == 1 and n[0].get("family")
                    and isinstance(n[0].get("given"), list) and n[0]["given"]):
                out.add("Name")
            if b.get("gender") not in GENDERS:
                out.add("Gender")
            bd = b.get("birthDate")
            if not is_day(bd):
                out.add("Date of birth")
            elif not ("2004-09-01" <= bd <= "2022-08-31"):
                out.add("R2")
            tel = b.get("telecom")
            if tel is not None and not (1 <= len(tel) <= 2 and all(
                    x.get("system") == "phone" and x.get("value") for x in tel)):
                out.add("Parent phone")
            if v >= 2:
                mo = b.get("managingOrganization")
                ok = (isinstance(mo, dict) and set(mo) <= {"identifier", "display"}
                      and isinstance(mo.get("identifier"), dict)
                      and mo["identifier"].get("system") == SCHOOL
                      and isinstance(mo["identifier"].get("value"), str)
                      and re.fullmatch(r"[0-9]{6}", mo["identifier"]["value"]) is not None)
                if not ok:
                    out.add("School")
            if v >= 3 and r1:
                for oid, o in self.all("Patient"):
                    if oid != rid and o["identifier"][0]["value"] == ids[0]["value"]:
                        out.add("X4")
        elif t == "Consent":
            if b.get("status") not in CONSENT_STATUS:
                out.add("Consent status")
            if not one_coding(b.get("scope"), SCOPE, ["treatment"]):
                out.add("Scope")
            cat = b.get("category")
            if not (isinstance(cat, list) and len(cat) == 1
                    and one_coding(cat[0], LOINC, ["59284-0"])):
                out.add("Category")
            if not one_coding(b.get("policyRule"), POLICY, ["school-immunisation"]):
                out.add("Policy")
            pid = pupil_ref(b.get("patient"))
            if pid is None:
                out.add("Consent pupil")
            elif not self.held("Patient", pid):
                out.add("X1")
            dt = b.get("dateTime")
            if not is_day(dt):
                out.add("Date signed")
            p = b.get("provision") or {}
            if p.get("type") not in DECISIONS:
                out.add("Decision")
            codes = p.get("code")
            if not (isinstance(codes, list) and 1 <= len(codes) <= 4 and all(
                    one_coding(c, VACC, vaccine_codes(v)) for c in codes)):
                out.add("Vaccines")
            else:
                cs = [c["coding"][0]["code"] for c in codes]
                if len(set(cs)) != len(cs):
                    out.add("R4")
            per = p.get("period")
            if per is not None:
                s, e = per.get("start"), per.get("end")
                if not (is_day(s) and is_day(e) and 0 <= days(s, e) <= 365):
                    out.add("R3")
                if v >= 3 and is_day(s) and is_day(dt) and s < dt:
                    out.add("R9")
        elif t == "Immunization":
            st = b.get("status")
            sr = b.get("statusReason")
            if sr is not None and not one_coding(sr, REASON, REASONS):
                out.add("Reason not given")
            if (st == "not-done" and sr is None) or (st == "completed" and sr is not None):
                out.add("R5")
            vok = one_coding(b.get("vaccineCode"), VACC, vaccine_codes(v))
            if not vok:
                out.add("Vaccine")
            pid = pupil_ref(b.get("patient"))
            if pid is None:
                out.add("Dose pupil")
            elif not self.held("Patient", pid):
                out.add("X1")
            day = b.get("occurrenceDateTime")
            if not is_day(day):
                out.add("Date given")
            pa = b.get("protocolApplied")
            dose = None
            if not (isinstance(pa, list) and len(pa) == 1
                    and isinstance(pa[0].get("doseNumberPositiveInt"), int)
                    and set(pa[0]) == {"doseNumberPositiveInt"}):
                out.add("Dose number")
            else:
                dose = pa[0]["doseNumberPositiveInt"]
                if not 1 <= dose <= 3:
                    out.add("R7")
            lot = b.get("lotNumber")
            if lot is not None and not 1 <= len(lot) <= 20:
                out.add("Batch")
            q = b.get("doseQuantity")
            if (st == "completed" and lot is None) or (
                    st == "not-done" and (lot is not None or q is not None)):
                out.add("R6")
            if q is not None and not (q.get("system") == UCUM and q.get("code") == "mL"
                                      and isinstance(q.get("value"), (int, float))
                                      and 0.1 <= q["value"] <= 1.0):
                out.add("R8")
            stored = self.cur("Immunization", rid)
            if stored is not None and stored["status"] == "entered-in-error":
                out.add("L4")
            if st == "completed" and vok and pid and is_day(day):
                code = b["vaccineCode"]["coding"][0]["code"]
                if stored is None or stored["status"] != "completed":
                    found = False
                    for _, c in self.all("Consent"):
                        if (c["patient"]["reference"] == "Patient/" + pid
                                and c["status"] == "active"
                                and c["provision"]["type"] == "permit"
                                and code in [x["coding"][0]["code"] for x in c["provision"]["code"]]
                                and c["dateTime"] <= day):
                            found = True
                    if not found:
                        out.add("X2")
                if dose is not None:
                    for oid, o in self.all("Immunization"):
                        if (oid != rid and o["status"] == "completed"
                                and o["patient"]["reference"] == "Patient/" + pid
                                and o["vaccineCode"]["coding"][0]["code"] == code
                                and o["protocolApplied"][0]["doseNumberPositiveInt"] == dose):
                            out.add("X3")
        return out

    # ---- searches --------------------------------------------------------
    def search(self, t, qs):
        v = self.v

        def ref(res, val):
            val = val if val.startswith("Patient/") else "Patient/" + val
            return res["patient"]["reference"] == val

        def token(codings, val):
            if "|" in val:
                s, c = val.split("|", 1)
                return any(x.get("system") == s and x.get("code") == c for x in codings)
            return any(x.get("code") == val for x in codings)

        def date(day, val):
            m = re.match(r"^(eq|ge|gt|le|lt)?(\d{4}-\d{2}-\d{2})$", val)
            assert m, val
            p, d = m.group(1) or "eq", m.group(2)
            return {"eq": day == d, "ge": day >= d, "gt": day > d,
                    "le": day <= d, "lt": day < d}[p]

        params = {
            "Patient": {
                "identifier": lambda r, x: token(
                    [{"system": i["system"], "code": i["value"]} for i in r["identifier"]], x),
                "birthdate": lambda r, x: date(r["birthDate"], x),
            },
            "Consent": {
                "patient": ref,
                "status": lambda r, x: r["status"] == x,
            },
            "Immunization": {
                "patient": ref,
                "vaccine-code": lambda r, x: token(r["vaccineCode"]["coding"], x),
                "date": lambda r, x: date(r["occurrenceDateTime"], x),
                "status": lambda r, x: r["status"] == x,
            },
        }[t]
        if t == "Immunization" and v >= 2:
            params["lot-number"] = lambda r, x: r.get("lotNumber", "").lower().startswith(x.lower())
        sorts = {"Patient": {"family": lambda r: r["name"][0]["family"]},
                 "Immunization": {"date": lambda r: r["occurrenceDateTime"]}}.get(t, {})
        res = self.all(t)
        sort = count = include = None
        summary = False
        for part in qs.split("&"):
            k, val = part.split("=", 1)
            if k == "_sort":
                key = val.lstrip("-")
                if key not in sorts:
                    return None
                sort = (sorts[key], val.startswith("-"))
            elif k == "_count":
                count = int(val)
            elif k == "_summary":
                if val != "count":
                    return None
                summary = True
            elif k == "_include":
                if not (t == "Immunization" and val == "Immunization:patient"):
                    return None
                include = True
            elif k in params:
                res = [(i, r) for i, r in res if any(params[k](r, x) for x in val.split(","))]
            else:
                return None
        if sort:
            keys = [sort[0](r) for _, r in res]
            assert len(set(keys)) == len(keys), "a sorted search with ties: " + qs
            res.sort(key=lambda ir: sort[0](ir[1]), reverse=sort[1])
        total = len(res)
        if summary:
            return {"ids": [], "included": [], "total": total, "count": 0, "ordered": False}
        if count is not None:
            res = res[:count]
        inc = []
        if include:
            for _, r in res:
                pid = r["patient"]["reference"].split("/")[1]
                if self.held("Patient", pid) and "Patient/" + pid not in inc:
                    inc.append("Patient/" + pid)
        return {"ids": [t + "/" + i for i, _ in res], "included": inc, "total": total,
                "count": len(res) + len(inc), "ordered": bool(sort)}

    # ---- one request -----------------------------------------------------
    def apply(self, st):
        do, path = st["do"], st["path"]
        if do in ("PUT", "POST"):
            b = st["body"]
            t = b["resourceType"]
            if do == "PUT":
                t2, rid = path.split("/")
                assert t2 == t and b["id"] == rid
            else:
                assert path == t and "id" not in b
                self.seq += 1
                rid = "srv%d" % self.seq
            viol = self.violations(t, rid, b)
            if not viol:
                nb = copy.deepcopy(b)
                nb["id"] = rid
                e = self.db.get((t, rid))
                if e is None or e["deleted"]:
                    self.db[(t, rid)] = {"versions": [nb], "deleted": False}
                else:
                    e["versions"].append(nb)
            return {"status": "refused" if viol else "ok"}, viol
        if do == "DELETE":
            t, rid = path.split("/")
            if not self.held(t, rid):
                return {"status": "unknown"}, set()
            if t == "Patient":
                self.db[(t, rid)]["deleted"] = True
                return {"status": "ok"}, set()
            return {"status": "refused"}, {"L3" if t == "Consent" else "L4"}
        assert do == "GET"
        if "?" in path:
            t, qs = path.split("?", 1)
            return self.search(t, qs), None
        parts = path.split("/")
        if len(parts) == 3:
            assert parts[2] == "_history"
            if not self.held(parts[0], parts[1]):
                return {"status": "absent"}, None
            return {"status": "ok", "history": len(self.db[(parts[0], parts[1])]["versions"])}, None
        t, rid = parts
        if self.held(t, rid):
            return {"status": "ok", "resource": self.cur(t, rid)}, None
        return {"status": "absent"}, None


def expectation(st, ans):
    """The expect object of a step, in the contract's terms, from a model answer."""
    if ans is None:
        return None
    do, path = st["do"], st["path"]
    if do != "GET":
        return {"status": ans["status"]}
    if "?" in path:
        e = {}
        for w in st["want"]:
            if w == "ids":
                e["ids"] = ans["ids"]
                if ans["ordered"]:
                    e["ordered"] = True
            else:
                e[w] = ans[w]
        return e
    if path.endswith("/_history"):
        if ans["status"] != "ok":
            return {"status": ans["status"]}
        return {"count": ans["history"]}
    if ans["status"] == "ok" and st.get("values"):
        return {"status": "ok",
                "values": {p: get_path(ans["resource"], p) for p in st["values"]}}
    return {"status": ans["status"]}


def same(a, b):
    if a is None or b is None:
        return False
    a, b = dict(a), dict(b)
    for e in (a, b):
        if "ids" in e and not e.get("ordered"):
            e["ids"] = sorted(e["ids"])
        if "included" in e:
            e["included"] = sorted(e["included"])
    return a == b


# --------------------------------------------------------------------------
# Building scenarios
# --------------------------------------------------------------------------
class Sc:
    def __init__(self, about):
        self.about = about
        self.steps = []

    def _add(self, **kw):
        self.steps.append(kw)

    def put(self, body, kind="setup", tests="setup"):
        self._add(do="PUT", path="%s/%s" % (body["resourceType"], body["id"]),
                  body=body, kind=kind, tests=tests)

    def post(self, body, kind, tests):
        self._add(do="POST", path=body["resourceType"], body=body, kind=kind, tests=tests)

    def get(self, path, kind, tests, values=None):
        self._add(do="GET", path=path, kind=kind, tests=tests, values=values)

    def hist(self, path, kind="life", tests="L5"):
        self._add(do="GET", path=path + "/_history", kind=kind, tests=tests)

    def search(self, path, tests, want=("ids", "total"), kind="query"):
        self._add(do="GET", path=path, kind=kind, tests=tests, want=list(want))

    def delete(self, path, kind="life", tests="L2"):
        self._add(do="DELETE", path=path, kind=kind, tests=tests)


_D = object()


def P(v, pid, family, given="Sam", birth="2012-05-04", gender="female", number=None,
      phone=None, active=None, urn="100234", omit=(), **raw):
    if number is None:
        number = "20260%03d" % int(re.sub(r"\D", "", pid))
    b = {"resourceType": "Patient"}
    if pid is not None:
        b["id"] = pid
    b.update({"identifier": [{"system": PUPIL, "value": number}],
              "name": [{"family": family, "given": [given]}],
              "gender": gender, "birthDate": birth})
    if phone:
        b["telecom"] = [{"system": "phone", "value": x} for x in phone]
    if active is not None:
        b["active"] = active
    if v >= 2 and urn is not None:
        b["managingOrganization"] = {"identifier": {"system": SCHOOL, "value": urn}}
    for k in omit:
        b.pop(k, None)
    b.update(raw)
    return b


def C(cid, pid, date="2026-01-10", vacc=("hpv",), type="permit", status="active",
      period=None, **raw):
    b = {"resourceType": "Consent", "id": cid, "status": status,
         "scope": {"coding": [{"system": SCOPE, "code": "treatment"}]},
         "category": [{"coding": [{"system": LOINC, "code": "59284-0",
                                   "display": "Patient Consent"}]}],
         "patient": {"reference": "Patient/" + pid},
         "dateTime": date,
         "policyRule": {"coding": [{"system": POLICY, "code": "school-immunisation"}]},
         "provision": {"type": type,
                       "code": [{"coding": [{"system": VACC, "code": c}]} for c in vacc]}}
    if period is not None:
        b["provision"]["period"] = {k: x for k, x in zip(("start", "end"), period)
                                    if x is not None}
    b.update(raw)
    return b


def I(iid, pid, date, vacc="hpv", dose=1, status="completed", lot=_D, qty=_D,
      reason=_D, **raw):
    given = status != "not-done"
    if lot is _D:
        lot = "AB1234" if given else None
    if qty is _D:
        qty = 0.5 if given else None
    if reason is _D:
        reason = "absent" if status == "not-done" else None
    b = {"resourceType": "Immunization", "id": iid, "status": status}
    if reason is not None:
        b["statusReason"] = {"coding": [{"system": REASON, "code": reason}]}
    b["vaccineCode"] = {"coding": [{"system": VACC, "code": vacc}]}
    b["patient"] = {"reference": "Patient/" + pid}
    b["occurrenceDateTime"] = date
    if lot is not None:
        b["lotNumber"] = lot
    if qty is not None:
        b["doseQuantity"] = qty if isinstance(qty, dict) else {
            "value": qty, "unit": "mL", "system": UCUM, "code": "mL"}
    if dose is not None:
        b["protocolApplied"] = [{"doseNumberPositiveInt": dose}]
    b.update(raw)
    return b


# ---- the scenarios --------------------------------------------------------
def sc_patient_items(v):
    s = Sc("pupil items and the pupil number (R1)")
    s.put(P(v, "p1", "Okafor", "Ada", phone=["07700900001", "07700900002"], active=True),
          "rule", "Parent phone")
    s.put(P(v, "p2", "Brown", "Ben", gender="male"), "rule", "Active")
    s.put(P(v, "p3", "Clarke", "Cy", number="2026003"), "rule", "R1")
    s.get("Patient/p3", "rule", "R1")
    s.put(P(v, "p4", "Dunn", "Di", identifier=[{"system": BASE + "nhs-number",
                                                  "value": "20260004"}]), "rule", "R1")
    s.put(P(v, "p5", "Evans", "Eli", identifier=[{"system": PUPIL, "value": "20260005"},
                                                   {"system": PUPIL, "value": "20260055"}]),
          "rule", "R1")
    s.put(P(v, "p6", "Fox", "Fay", name=[{"family": "Fox"}]), "rule", "Name")
    s.put(P(v, "p7", "Gill", "Gus", phone=["07700900071", "07700900072", "07700900073"]),
          "rule", "Parent phone")
    s.put(P(v, "p8", "Hale", "Hal", telecom=[{"system": "email", "value": "hale@example.org"}]),
          "rule", "Parent phone")
    s.search("Patient?identifier=%s|20260001" % PUPIL, "Q1")
    s.search("Patient?identifier=20260005", "Q1", ("total",))
    s.search("Patient?identifier=2026003", "Q1", ("total",))
    s.get("Patient/p1", "life", "L1",
          ["name[0].family", "telecom[1].value", "active", "gender"])
    s.get("Patient/p2", "life", "L1", ["gender", "birthDate"])
    return s


def sc_classlist(v):
    s = Sc("class list by date of birth, sorted by family name (Q2)")
    s.put(P(v, "p1", "Okafor", "Ada", birth="2012-09-01", gender="other"))
    s.put(P(v, "p2", "Brown", "Ben", birth="2013-08-31", gender="male"))
    s.put(P(v, "p3", "Clarke", "Cy", birth="2012-08-31"))
    s.put(P(v, "p4", "Adams", "Al", birth="2013-09-01", gender="unknown"))
    s.put(P(v, "p5", "Nowak", "Nia", birth="2013-01-15"))
    s.put(P(v, "p6", "Evans", "Eve", birth="2013-03-03"))
    s.delete("Patient/p6")
    s.search("Patient?birthdate=ge2012-09-01&birthdate=le2013-08-31&_sort=family", "Q2")
    s.search("Patient?birthdate=ge2012-09-01&birthdate=le2013-08-31&_sort=-family", "Q2", ("ids",))
    s.search("Patient?birthdate=gt2012-09-01&birthdate=lt2013-08-31&_sort=family", "Q2")
    s.search("Patient?birthdate=2012-08-31,2013-09-01&_sort=family", "Q2")
    s.search("Patient?identifier=20260004", "Q1")
    s.get("Patient/p6", "life", "L2")
    return s


def sc_x1(v):
    s = Sc("consents and doses need a pupil the service holds (X1)")
    s.put(C("c1", "p9"), "across", "X1")
    s.get("Consent/c1", "across", "X1")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1"))
    s.put(I("i1", "p9", "2026-03-10", status="not-done", reason="refused"), "across", "X1")
    s.put(I("i1", "p1", "2026-03-10", status="not-done", reason="refused"), "across", "X1")
    s.delete("Patient/p2")
    s.put(C("c2", "p2"), "across", "X1")
    s.put(I("i2", "p2", "2026-03-10", status="not-done"), "across", "X1")
    s.search("Consent?patient=p2&status=active", "Q5")
    s.search("Consent?patient=Patient/p1&status=active", "Q5")
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    return s


def sc_patient_life(v):
    s = Sc("a pupil updated, its versions, then deleted (L2, L5)")
    s.put(P(v, "p1", "Okafor", "Ada", phone=["07700900001"]))
    s.put(P(v, "p1", "Okafor", "Ada", phone=["07700900111"], active=False), "life", "L2")
    s.get("Patient/p1", "life", "L1", ["telecom[0].value", "active"])
    s.hist("Patient/p1")
    s.put(P(v, "p1", "Okafor", "Ada", birth="2023-01-01"), "rule", "R2")
    s.hist("Patient/p1")
    s.get("Patient/p1", "rule", "R2", ["birthDate", "telecom[0].value"])
    s.delete("Patient/p1")
    s.get("Patient/p1", "life", "L2")
    s.search("Patient?identifier=%s|20260001" % PUPIL, "Q1", ("total",))
    s.get("Patient/p77", "life", "L1")
    return s


def sc_consent_items(v):
    s = Sc("consent items, valid period (R3) and vaccines (R4)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", vacc=("td-ipv", "menacwy"), period=("2026-01-10", "2026-07-31")),
          "rule", "Valid period")
    s.put(C("c2", "p2", vacc=("hpv",), type="deny"), "rule", "Decision")
    s.put(C("c3", "p1", period=("2026-01-10", "2027-01-11")), "rule", "R3")
    s.put(C("c11", "p2", period=("2026-01-10", "2027-01-10")), "rule", "R3")
    s.put(C("c4", "p1", period=("2026-01-10", None)), "rule", "R3")
    s.put(C("c5", "p1", vacc=("hpv", "hpv")), "rule", "R4")
    s.put(C("c6", "p1", status="draft"), "rule", "Consent status")
    s.put(C("c7", "p1", category=[{"coding": [{"system": LOINC, "code": "57016-8"}]}]),
          "rule", "Category")
    s.put(C("c8", "p1", vacc=("bcg",)), "rule", "Vaccines")
    s.put(C("c9", "p1", date="2026-01-10T09:30:00Z"), "rule", "Date signed")
    s.put(C("c10", "p1", policyRule={"coding": [{"system": POLICY, "code": "research"}]}),
          "rule", "Policy")
    s.search("Consent?patient=p1&status=active", "Q5")
    s.get("Consent/c1", "rule", "Valid period",
          ["provision.period.end", "provision.code[1].coding[0].code"])
    s.get("Consent/c2", "rule", "Decision", ["provision.type"])
    return s


def sc_dose_items(v):
    s = Sc("dose items: reason not given (R5) and batch (R6)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", vacc=("hpv", "menacwy")))
    s.put(I("i1", "p1", "2026-03-10", "hpv"), "rule", "Dose volume")
    s.put(I("i2", "p1", "2026-03-11", "menacwy", qty=None, lot="MN0001"), "rule", "Dose volume")
    s.put(I("i3", "p1", "2026-03-12", "hpv", dose=2, status="not-done", reason="unwell"),
          "rule", "R5")
    s.put(I("i4", "p1", "2026-03-13", "hpv", dose=2, reason="unwell"), "rule", "R5")
    s.put(I("i5", "p1", "2026-03-13", "hpv", dose=2, status="not-done", reason=None),
          "rule", "R5")
    s.put(I("i6", "p1", "2026-03-13", "hpv", dose=2, lot=None), "rule", "R6")
    s.put(I("i7", "p1", "2026-03-13", "hpv", dose=2, status="not-done", lot="AB1234"),
          "rule", "R6")
    s.put(I("i8", "p1", "2026-03-13", "hpv", dose=2, status="not-done", qty=0.5), "rule", "R6")
    s.put(I("i9", "p1", "2026-03-13", "hpv", dose=2, status="not-done", reason="holiday"),
          "rule", "Reason not given")
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    s.get("Immunization/i3", "rule", "R5", ["statusReason.coding[0].code", "status"])
    return s


def sc_x2(v):
    s = Sc("a completed dose needs an active consent given for it (X2)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", "2026-01-10", ("hpv",), type="deny"))
    s.put(C("c4", "p2", "2026-01-10", ("hpv",)))
    s.put(I("i1", "p1", "2026-03-10", "hpv"), "across", "X2")
    s.put(C("c2", "p1", "2026-02-01", ("menacwy",)))
    s.put(I("i2", "p1", "2026-03-10", "hpv", lot="HP0002"), "across", "X2")
    s.put(I("i3", "p1", "2026-01-31", "menacwy"), "across", "X2")
    s.put(I("i4", "p1", "2026-02-01", "menacwy"), "across", "X2")
    s.put(C("c3", "p1", "2026-01-10", ("td-ipv",), status="inactive"))
    s.put(I("i5", "p1", "2026-03-01", "td-ipv"), "across", "X2")
    s.put(I("i6", "p1", "2026-03-01", "td-ipv", status="not-done", reason="refused"),
          "across", "X2")
    s.put(I("i6", "p1", "2026-03-01", "td-ipv"), "across", "X2")
    s.get("Immunization/i6", "across", "X2", ["status"])
    s.put(C("c2", "p1", "2026-02-01", ("menacwy",), status="inactive"), "life", "L3")
    s.put(I("i4", "p1", "2026-02-01", "menacwy", lot="MN0042"), "across", "X2")
    s.get("Immunization/i4", "across", "X2", ["lotNumber"])
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    return s


def sc_q4(v):
    f = flu(v)
    s = Sc("doses of a vaccine in a date range (Q4)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", vacc=("hpv", f)))
    s.put(C("c2", "p2", vacc=("hpv", "menacwy")))
    s.put(I("i1", "p1", "2026-03-10", "hpv"))
    s.put(I("i2", "p2", "2026-03-31", "hpv"))
    s.put(I("i3", "p1", "2026-04-01", "hpv", dose=2))
    s.put(I("i4", "p2", "2026-03-09", "hpv", status="not-done", reason="absent"))
    s.put(I("i5", "p2", "2026-03-15", "menacwy"))
    s.put(I("i6", "p1", "2026-03-20", f, qty=0.2), "rule", "Vaccine")
    s.put(I("i7", "p1", "2026-03-25", "hpv", dose=3, status="not-done", reason="absent"))
    s.search("Immunization?vaccine-code=%s|hpv&date=ge2026-03-10&date=le2026-03-31" % VACC, "Q4")
    s.search("Immunization?vaccine-code=hpv,menacwy&date=gt2026-03-10&date=lt2026-03-31", "Q4")
    s.search("Immunization?vaccine-code=hpv&date=2026-03-09", "Q4")
    s.search("Immunization?vaccine-code=%s&date=ge2026-03-01&date=le2026-03-31" % f, "Q4")
    return s


def sc_x3(v):
    s = Sc("no second completed dose of the same number (X3)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1"))
    s.put(C("c2", "p2"))
    s.put(I("i1", "p1", "2026-03-10"))
    s.put(I("i2", "p1", "2026-03-24"), "across", "X3")
    s.put(I("i3", "p2", "2026-03-10"), "across", "X3")
    s.put(I("i4", "p1", "2026-03-17", status="not-done", reason="refused"), "across", "X3")
    s.put(I("i1", "p1", "2026-03-10", status="entered-in-error"), "life", "L4")
    s.put(I("i5", "p1", "2026-03-24"), "across", "X3")
    s.put(I("i6", "p1", "2026-09-10", dose=2))
    s.search("Immunization?vaccine-code=hpv&status=completed&_summary=count", "Q6", ("total",))
    s.put(I("i6", "p1", "2026-09-10", dose=1), "across", "X3")
    s.get("Immunization/i6", "across", "X3", ["protocolApplied[0].doseNumberPositiveInt"])
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    return s


def sc_dose_life(v):
    s = Sc("a dose corrected, then entered in error (L4, L5)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", vacc=("menacwy",)))
    s.put(I("i1", "p1", "2026-02-10", "menacwy", lot="MN0001"))
    s.put(I("i1", "p1", "2026-02-10", "menacwy", lot="MN0002"), "life", "L4")
    s.hist("Immunization/i1")
    s.delete("Immunization/i1", "life", "L4")
    s.get("Immunization/i1", "life", "L4", ["lotNumber", "status"])
    s.put(I("i1", "p1", "2026-02-10", "menacwy", lot="MN0002", status="entered-in-error"),
          "life", "L4")
    s.put(I("i1", "p1", "2026-02-10", "menacwy", lot="MN0002"), "life", "L4")
    s.get("Immunization/i1", "life", "L4", ["status"])
    s.hist("Immunization/i1")
    s.put(I("i2", "p1", "2026-02-24", "menacwy", lot="MN0003"), "across", "X3")
    s.search("Immunization?patient=p1&_sort=-date", "Q3")
    return s


def sc_q5(v):
    f = flu(v)
    s = Sc("a pupil's consents in force (Q5); consents are kept (L3)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", vacc=("hpv",)))
    s.put(C("c2", "p1", vacc=("menacwy",), status="inactive"), "rule", "Consent status")
    s.put(C("c3", "p2", vacc=("hpv",)))
    s.put(C("c4", "p1", vacc=("td-ipv",), status="entered-in-error"), "rule", "Consent status")
    s.put(C("c5", "p1", vacc=(f,), type="deny"))
    s.search("Consent?patient=p1&status=active", "Q5")
    s.search("Consent?patient=Patient/p1&status=inactive,entered-in-error", "Q5")
    s.delete("Consent/c1", "life", "L3")
    s.search("Consent?patient=p1&status=active", "Q5")
    s.get("Consent/c1", "life", "L3", ["status", "provision.code[0].coding[0].code"])
    return s


def sc_r7_r8(v):
    s = Sc("dose number (R7), dose volume (R8) and other dose items")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", vacc=("hpv", "td-ipv", "menacwy")))
    s.put(I("i1", "p1", "2026-03-02", "hpv", dose=4), "rule", "R7")
    s.put(I("i2", "p1", "2026-03-02", "hpv", dose=3, qty=1.0), "rule", "R7")
    s.put(I("i3", "p1", "2026-03-05", "td-ipv", qty=1.5), "rule", "R8")
    s.put(I("i4", "p1", "2026-03-05", "td-ipv", qty=0.05), "rule", "R8")
    s.put(I("i5", "p1", "2026-03-05", "td-ipv", qty={"value": 0.5, "unit": "L",
                                                     "system": UCUM, "code": "L"}), "rule", "R8")
    s.put(I("i6", "p1", "2026-03-05", "td-ipv", qty=0.1), "rule", "R8")
    s.put(I("i7", "p1", "2026-03-09", "menacwy", lot="MN-2026-0001-ABCDEFGH"), "rule", "Batch")
    s.put(I("i8", "p1", "2026-03-09", "menacwy", dose=None), "rule", "Dose number")
    s.put(I("i9", "p1", "2026-03-09T10:00:00Z", "menacwy"), "rule", "Date given")
    s.put(I("i10", "p1", "2026-03-09", "mmrv"), "rule", "Vaccine")
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    s.get("Immunization/i6", "rule", "R8", ["doseQuantity.value", "doseQuantity.code"])
    return s


def sc_q7(v):
    f = flu(v)
    s = Sc("a pupil's latest doses, a page of them (Q7)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", "2025-10-01", ("hpv", "menacwy", "td-ipv", f)))
    s.put(C("c2", "p2", "2025-10-01", ("hpv",)))
    s.put(I("i1", "p1", "2025-11-03", "hpv"))
    s.put(I("i2", "p1", "2025-11-20", f, qty=0.2))
    s.put(I("i3", "p1", "2026-05-11", "hpv", dose=2))
    s.put(I("i4", "p1", "2026-02-09", "menacwy"))
    s.put(I("i5", "p1", "2026-02-10", "td-ipv", status="not-done", reason="contraindicated"),
          "rule", "Reason not given")
    s.put(I("i6", "p2", "2026-06-01", "hpv"))
    s.search("Immunization?patient=p1&_sort=-date&_count=2", "Q7", ("ids", "total", "count"))
    s.search("Immunization?patient=Patient/p1&_sort=-date&_count=3", "Q7", ("ids",))
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    return s


def sc_q8(v):
    s = Sc("a session day's doses with their pupils (Q8)")
    for i, fam in ((1, "Okafor"), (2, "Brown"), (3, "Clarke")):
        s.put(P(v, "p%d" % i, fam))
        s.put(C("c%d" % i, "p%d" % i, vacc=("menacwy", "td-ipv")))
    s.put(I("i1", "p1", "2026-05-12", "menacwy"))
    s.put(I("i2", "p2", "2026-05-12", "menacwy"))
    s.put(I("i3", "p1", "2026-05-12", "td-ipv", lot="TD0001"))
    s.put(I("i4", "p3", "2026-05-13", "menacwy"))
    s.search("Immunization?date=2026-05-12&_include=Immunization:patient", "Q8",
             ("ids", "included"))
    s.search("Immunization?date=eq2026-05-13&_include=Immunization:patient", "Q8",
             ("ids", "included", "total"))
    s.search("Immunization?date=2026-05-11&_include=Immunization:patient", "Q8",
             ("ids", "included", "total"))
    return s


def sc_q6(v):
    f = flu(v)
    s = Sc("how many doses given, by vaccine and status (Q6)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", vacc=("hpv", f)))
    s.put(C("c2", "p2", vacc=("hpv",)))
    s.put(I("i1", "p1", "2026-03-10", "hpv"))
    s.put(I("i2", "p2", "2026-03-10", "hpv"))
    s.put(I("i3", "p1", "2026-09-10", "hpv", dose=2, status="not-done", reason="absent"))
    s.put(I("i4", "p1", "2026-10-01", f, qty=0.2))
    s.put(I("i5", "p2", "2026-09-10", "hpv", dose=2, status="entered-in-error"),
          "rule", "Dose status")
    s.search("Immunization?vaccine-code=hpv&status=completed&_summary=count", "Q6",
             ("total", "count"))
    s.search("Immunization?vaccine-code=hpv&status=not-done,entered-in-error&_summary=count",
             "Q6", ("total",))
    s.search("Immunization?vaccine-code=%s|%s&status=completed&_summary=count" % (VACC, f),
             "Q6", ("total",))
    s.search("Immunization?vaccine-code=menacwy&status=completed&_summary=count", "Q6",
             ("total",))
    return s


def sc_birthdate(v):
    s = Sc("date of birth range (R2); a pupil created by POST")
    s.put(P(v, "p1", "Okafor", "Ada", birth="2004-09-01"), "rule", "R2")
    s.put(P(v, "p2", "Brown", "Ben", birth="2022-08-31"), "rule", "R2")
    s.put(P(v, "p3", "Clarke", "Cy", birth="2004-08-31"), "rule", "R2")
    s.put(P(v, "p4", "Dunn", "Di", birth="2022-09-01"), "rule", "R2")
    s.put(P(v, "p5", "Evans", "Eli", omit=("birthDate",)), "rule", "Date of birth")
    s.put(P(v, "p6", "Fox", "Fay", birth="2015-03"), "rule", "Date of birth")
    s.put(P(v, "p7", "Gill", "Gus", omit=("gender",)), "rule", "Gender")
    s.post(P(v, None, "Hale", "Hal", number="20269999", birth="2011-02-02"), "life", "L2")
    s.search("Patient?identifier=20269999", "Q1", ("total",))
    s.post(P(v, None, "Ince", "Ivy", number="20268888", birth="2023-02-02"), "rule", "R2")
    s.search("Patient?identifier=%s|20268888" % PUPIL, "Q1", ("total",))
    s.search("Patient?birthdate=lt2005-01-01&_sort=family", "Q2")
    s.search("Patient?birthdate=ge2022-01-01&_sort=family", "Q2")
    return s


def sc_consent_life(v):
    s = Sc("a consent withdrawn, its versions; not deleted (L3, L5)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", period=("2026-01-10", "2026-12-31")))
    s.put(C("c1", "p1", period=("2026-01-10", "2026-12-31"), status="inactive"), "life", "L3")
    s.get("Consent/c1", "life", "L3", ["status", "provision.period.start"])
    s.hist("Consent/c1")
    s.put(C("c1", "p1", period=("2026-01-10", "2027-03-31"), status="inactive"), "rule", "R3")
    s.hist("Consent/c1")
    s.delete("Consent/c1", "life", "L3")
    s.get("Consent/c1", "life", "L3", ["status"])
    s.put(I("i1", "p1", "2026-03-10"), "across", "X2")
    s.search("Consent?patient=p1&status=inactive", "Q5")
    return s


# ---- v2 ------------------------------------------------------------------
def sc_school(v):
    s = Sc("every pupil records the school (v2)")
    s.put(P(v, "p1", "Okafor", "Ada"), "rule", "School")
    s.put(P(v, "p2", "Brown", "Ben", urn=None), "rule", "School")
    s.get("Patient/p2", "rule", "School")
    s.put(P(v, "p3", "Clarke", "Cy", urn="10023"), "rule", "School")
    s.put(P(v, "p4", "Dunn", "Di", managingOrganization={
        "identifier": {"system": BASE + "school-code", "value": "100234"}}), "rule", "School")
    s.put(P(v, "p5", "Evans", "Eli", urn="10A234"), "rule", "School")
    s.put(P(v, "p1", "Okafor", "Ada", urn=None, active=False), "rule", "School")
    s.get("Patient/p1", "rule", "School", ["managingOrganization.identifier.value"])
    s.hist("Patient/p1", "rule", "School")
    s.put(P(v, "p1", "Okafor", "Ada", urn="100999"), "rule", "School")
    s.get("Patient/p1", "rule", "School", ["managingOrganization.identifier.value"])
    s.search("Patient?identifier=20260002,20260003,20260004,20260005", "Q1", ("total",))
    s.search("Patient?birthdate=ge2012-01-01&_sort=family", "Q2")
    return s


def sc_lot(v):
    s = Sc("batch recall by lot number (Q9)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male"))
    s.put(C("c1", "p1", vacc=("hpv", "menacwy")))
    s.put(C("c2", "p2", vacc=("hpv", "menacwy")))
    s.put(I("i1", "p1", "2026-03-10", "hpv", lot="AB1234"))
    s.put(I("i2", "p2", "2026-03-10", "hpv", lot="ab1299"))
    s.put(I("i3", "p1", "2026-03-11", "menacwy", lot="XAB12"))
    s.put(I("i4", "p2", "2026-03-11", "menacwy", lot="AB12345"))
    s.put(I("i5", "p1", "2026-09-10", "hpv", dose=2, lot="AC0001"))
    s.put(I("i6", "p2", "2026-09-10", "hpv", dose=2, status="not-done", reason="absent"))
    s.search("Immunization?lot-number=AB12", "Q9")
    s.search("Immunization?lot-number=ab1234", "Q9")
    s.search("Immunization?lot-number=XAB", "Q9")
    s.search("Immunization?lot-number=ZZ9", "Q9", ("total",))
    s.search("Immunization?lot-number=AC0001", "Q9")
    return s


def sc_school_cascade(v):
    s = Sc("a pupil refused for want of a school holds nothing (v2, X1)")
    s.put(P(v, "p1", "Okafor", "Ada", urn=None), "rule", "School")
    s.put(C("c1", "p1"), "across", "X1")
    s.put(I("i1", "p1", "2026-03-10", status="not-done"), "across", "X1")
    s.get("Consent/c1", "across", "X1")
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1"))
    s.put(I("i1", "p1", "2026-03-10", status="not-done"))
    s.put(I("i2", "p1", "2026-03-17", lot="AB7777"))
    s.search("Consent?patient=p1&status=active", "Q5")
    s.search("Immunization?lot-number=ab77", "Q9")
    s.search("Immunization?patient=p1&_sort=date", "Q3")
    return s


def sc_school_post(v):
    s = Sc("pupils created by POST must give the school (v2)")
    s.post(P(v, None, "Hale", "Hal", number="20269999", urn=None), "rule", "School")
    s.search("Patient?identifier=20269999", "Q1", ("total",))
    s.post(P(v, None, "Hale", "Hal", number="20269999", birth="2011-02-02"), "life", "L2")
    s.search("Patient?identifier=20269999", "Q1", ("total",))
    s.put(P(v, "p1", "Okafor", "Ada", urn="1002345"), "rule", "School")
    s.put(P(v, "p2", "Brown", "Ben", gender="male", urn="100235"), "rule", "School")
    s.search("Patient?birthdate=2012-05-04&_sort=family", "Q2")
    s.get("Patient/p1", "rule", "School")
    return s


# ---- v3 ------------------------------------------------------------------
def sc_codes3(v):
    s = Sc("vaccine list of v3: flu injection and MMR, no nasal flu")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", vacc=("mmr", "flu-inj")), "rule", "Vaccines")
    s.put(C("c2", "p1", vacc=("laiv",)), "rule", "Vaccines")
    s.get("Consent/c2", "rule", "Vaccines")
    s.put(I("i1", "p1", "2026-03-10", "mmr"), "rule", "Vaccine")
    s.put(I("i2", "p1", "2026-10-05", "flu-inj"), "rule", "Vaccine")
    s.put(I("i3", "p1", "2026-10-05", "laiv", status="not-done", reason="refused"),
          "rule", "Vaccine")
    s.put(I("i4", "p1", "2026-04-14", "mmr", dose=2))
    s.put(C("c1", "p1", vacc=("mmr", "flu-inj", "laiv")), "rule", "Vaccines")
    s.get("Consent/c1", "rule", "Vaccines", ["provision.code[1].coding[0].code"])
    s.search("Immunization?vaccine-code=mmr&date=ge2026-03-01&date=le2026-04-30", "Q4")
    s.search("Immunization?vaccine-code=laiv,flu-inj&date=ge2026-10-01&date=le2026-10-31", "Q4")
    s.search("Immunization?vaccine-code=%s|mmr&status=completed&_summary=count" % VACC, "Q6",
             ("total",))
    return s


def sc_r9(v):
    s = Sc("a consent's period starts no earlier than it was signed (R9)")
    s.put(P(v, "p1", "Okafor", "Ada"))
    s.put(C("c1", "p1", "2026-01-10", period=("2026-01-09", "2026-07-31")), "rule", "R9")
    s.put(C("c2", "p1", "2026-01-10", period=("2026-01-10", "2026-07-31")), "rule", "R9")
    s.put(C("c3", "p1", "2026-02-01", ("menacwy",), period=("2026-02-02", "2026-02-02")),
          "rule", "R9")
    s.put(C("c2", "p1", "2026-01-10", period=("2026-01-01", "2026-07-31")), "rule", "R9")
    s.get("Consent/c2", "rule", "R9", ["provision.period.start"])
    s.hist("Consent/c2", "rule", "R9")
    s.put(C("c4", "p1", "2026-03-01", ("td-ipv",), period=("2025-09-01", "2026-08-31")),
          "rule", "R9")
    s.search("Consent?patient=p1&status=active", "Q5")
    s.put(I("i1", "p1", "2026-03-10", "td-ipv"), "across", "X2")
    return s


def sc_x4(v):
    s = Sc("no two pupils share a pupil number (X4)")
    s.put(P(v, "p1", "Okafor", "Ada", number="20261111"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male", number="20261111"), "across", "X4")
    s.get("Patient/p2", "across", "X4")
    s.search("Patient?identifier=20261111", "Q1")
    s.put(P(v, "p1", "Okafor", "Ada", number="20261111", phone=["07700900001"]), "across", "X4")
    s.put(P(v, "p2", "Brown", "Ben", gender="male", number="20262222"))
    s.put(P(v, "p2", "Brown", "Ben", gender="male", number="20261111"), "across", "X4")
    s.get("Patient/p2", "across", "X4", ["identifier[0].value"])
    s.post(P(v, None, "Clarke", "Cy", number="20262222"), "across", "X4")
    s.search("Patient?identifier=%s|20262222" % PUPIL, "Q1", ("ids", "total"))
    s.delete("Patient/p1")
    s.put(P(v, "p3", "Clarke", "Cy", number="20261111"), "across", "X4")
    s.search("Patient?identifier=20261111", "Q1")
    return s


def scenarios_for(v):
    base = [sc_patient_items, sc_classlist, sc_x1, sc_patient_life,
            sc_consent_items, sc_q4, sc_x2, sc_dose_life,
            sc_dose_items, sc_q7, sc_x3, sc_consent_life,
            sc_r7_r8, sc_q8, sc_q5, sc_q6, sc_birthdate]
    if v >= 2:
        base[3:3] = [sc_school]
        base[9:9] = [sc_lot]
        base[14:14] = [sc_school_cascade]
        base.append(sc_school_post)
    if v >= 3:
        base[1:1] = [sc_codes3]
        base[7:7] = [sc_x4]
        base[12:12] = [sc_r9]
    return [f(v) for f in base]


# --------------------------------------------------------------------------
# Generation and checks
# --------------------------------------------------------------------------
def build(v):
    out = []
    accepted = []
    refused_tests = set()
    tests_seen = set()
    changes = 0
    for n, sc in enumerate(scenarios_for(v), 1):
        sid = "s%02d" % n
        assert 6 <= len(sc.steps) <= 25, (sid, len(sc.steps))
        m, old = Model(v), (Model(v - 1) if v > 1 else None)
        steps = []
        for st in sc.steps:
            if "body" in st:
                errs = fhir_errors(st["body"])
                assert not errs, (sid, st["path"], errs)
            ans, viol = m.apply(st)
            exp = expectation(st, ans)
            where = (sid, st["do"], st["path"], st["tests"])
            if st["do"] != "GET":
                if st["kind"] == "setup":
                    assert not viol and exp["status"] == "ok", (where, viol)
                elif exp["status"] == "refused":
                    assert viol == {st["tests"]}, (where, viol)
                    refused_tests.add(st["tests"])
                else:
                    assert exp["status"] == "ok" and not viol, (where, viol)
                if exp["status"] == "ok" and st["do"] != "DELETE":
                    accepted.append(st["body"])
            else:
                assert exp is not None, where
                if "values" in exp:
                    assert "<missing>" not in exp["values"].values(), (where, exp)
                if st["path"].endswith("_history"):
                    assert "count" in exp, where
            tests_seen.add(st["tests"])
            o = dict(do=st["do"], path=st["path"])
            if "body" in st:
                o["body"] = st["body"]
            o["expect"] = exp
            o["kind"] = st["kind"]
            o["tests"] = st["tests"]
            if old is not None:
                oans, _ = old.apply(st)
                if not same(expectation(st, oans), exp):
                    o["change"] = True
                    changes += 1
            assert "srv" not in json.dumps(exp), (where, "names a service-chosen id")
            steps.append(o)
        out.append({"id": sid, "about": sc.about, "steps": steps})
    return out, accepted, refused_tests, tests_seen, changes


def coverage(v, accepted, refused_tests, tests_seen, changes):
    rules = ["R%d" % i for i in range(1, 9)] + (["R9"] if v >= 3 else [])
    across = ["X1", "X2", "X3"] + (["X4"] if v >= 3 else [])
    queries = ["Q%d" % i for i in range(1, 9)] + (["Q9"] if v >= 2 else [])
    lives = ["L%d" % i for i in range(1, 6)]
    missing = [r for r in rules + across if r not in refused_tests]
    missing += [q for q in queries + lives if q not in tests_seen]
    assert not missing, ("not covered", missing)

    def by(t):
        return [b for b in accepted if b["resourceType"] == t]
    pats, cons, imms = by("Patient"), by("Consent"), by("Immunization")
    want = {
        "gender": (set(GENDERS), {b["gender"] for b in pats}),
        "consent status": (set(CONSENT_STATUS), {b["status"] for b in cons}),
        "decision": (set(DECISIONS), {b["provision"]["type"] for b in cons}),
        "dose status": (set(DOSE_STATUS), {b["status"] for b in imms}),
        "reason": (set(REASONS), {b["statusReason"]["coding"][0]["code"]
                                  for b in imms if "statusReason" in b}),
        "vaccine (consent)": (set(vaccine_codes(v)), {c["coding"][0]["code"] for b in cons
                                                      for c in b["provision"]["code"]}),
        "vaccine (dose)": (set(vaccine_codes(v)),
                           {b["vaccineCode"]["coding"][0]["code"] for b in imms}),
    }
    for k, (need, got) in want.items():
        assert need <= got, ("codes not all used", k, need - got)
    opt = [(pats, lambda b: "telecom" in b), (pats, lambda b: "active" in b),
           (cons, lambda b: "period" in b["provision"]),
           (imms, lambda b: "statusReason" in b), (imms, lambda b: "lotNumber" in b),
           (imms, lambda b: "doseQuantity" in b)]
    for rs, f in opt:
        assert any(f(b) for b in rs) and not all(f(b) for b in rs), "optional item coverage"
    if v >= 2:
        assert changes >= 20, ("too few change steps", changes)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    name = os.path.basename(here)
    v = int(sys.argv[1]) if len(sys.argv) > 1 else int(name.lstrip("v"))
    out, accepted, refused, seen, changes = build(v)
    coverage(v, accepted, refused, seen, changes)
    ids = [s["id"] for s in out]
    assert len(ids) == len(set(ids)) and len(out) >= 16
    with open(os.path.join(here, "scenarios.json"), "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    nsteps = sum(len(s["steps"]) for s in out)
    print("v%d: %d scenarios, %d steps, %d change steps" % (v, len(out), nsteps, changes))


if __name__ == "__main__":
    main()
