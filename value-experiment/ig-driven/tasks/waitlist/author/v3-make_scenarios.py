#!/usr/bin/env python3
"""Generate scenarios.json for the referral waiting list service.

The script holds a small model of the requirements of each version (v1..v3):
the checks of the data items, the rules R, X and L, and the searches Q.  Every
expectation is worked out by running the scenario's requests against the model
of its version; a step is marked "change" when the model of the version before
would answer it differently.

Run it from a version directory (v1, v2 or v3) to write that version's
scenarios.json, or from the parent directory to write all three.
"""
import copy
import datetime as dt
import json
import os
import re
import sys

# --------------------------------------------------------------------------
# Constants of the requirements
# --------------------------------------------------------------------------
BASE = "http://example.org/fhir/waitlist/"
CS = BASE + "CodeSystem/"
SPEC_SYS = CS + "referral-specialty"
MODE_SYS = CS + "appointment-mode"
CANC_SYS = CS + "cancellation-reason"
MRN_SYS = BASE + "identifier/mrn"
REF_SYS = BASE + "identifier/referral-number"
SCT = "http://snomed.info/sct"
REFERRAL_CODE = "3457005"

SPEC_V1 = [("cardiology", "Cardiology"), ("dermatology", "Dermatology"),
           ("ent", "Ear, nose and throat"), ("gastroenterology", "Gastroenterology"),
           ("neurology", "Neurology"), ("orthopaedics", "Orthopaedics")]
SPEC_V3_ADDED = [("rheumatology", "Rheumatology"), ("urology", "Urology")]
SPEC_V3_WITHDRAWN = "ent"
ALL_SPEC_DISPLAY = dict(SPEC_V1 + SPEC_V3_ADDED)


def specialties(V):
    s = [c for c in SPEC_V1 if not (V >= 3 and c[0] == SPEC_V3_WITHDRAWN)]
    if V >= 3:
        s += SPEC_V3_ADDED
    return dict(s)


MODES = {"in-person": "In person at the clinic", "telephone": "Telephone consultation",
         "video": "Video consultation"}
CANCEL = {"patient-declined": "Patient declined the offer",
          "clinic-cancelled": "Clinic cancelled the session",
          "referral-closed": "Referral completed or revoked"}

GENDERS = ("male", "female", "other", "unknown")
SR_STATUS = ("active", "on-hold", "completed", "revoked")
AP_STATUS = ("proposed", "booked", "fulfilled", "cancelled", "noshow")
PART_STATUS = ("accepted", "declined", "tentative", "needs-action")
OPEN = ("proposed", "booked")

# --------------------------------------------------------------------------
# Small parsers
# --------------------------------------------------------------------------


def full_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


INSTANT_RE = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})"


def instant(s):
    if not isinstance(s, str) or not re.fullmatch(INSTANT_RE, s):
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def nonempty(s):
    return isinstance(s, str) and s.strip() != ""


def ref_id(ref, typ):
    if not isinstance(ref, dict):
        return None
    m = re.fullmatch(typ + r"/([A-Za-z0-9\-.]{1,64})", str(ref.get("reference", "")))
    return m.group(1) if m else None


def one_coding(cc, system, codes):
    if not isinstance(cc, dict):
        return False
    cod = cc.get("coding")
    return (isinstance(cod, list) and len(cod) == 1 and cod[0].get("system") == system
            and cod[0].get("code") in codes)


# --------------------------------------------------------------------------
# FHIR R4 validity of request bodies (independent of the requirements)
# --------------------------------------------------------------------------
FHIR_EL = {
    "Patient": {"resourceType", "id", "meta", "text", "identifier", "active", "name", "telecom",
                "gender", "birthDate", "maritalStatus"},
    "ServiceRequest": {"resourceType", "id", "meta", "text", "identifier", "status", "intent",
                       "category", "priority", "code", "subject", "occurrenceDateTime",
                       "authoredOn", "note", "patientInstruction"},
    "Appointment": {"resourceType", "id", "meta", "text", "status", "cancelationReason",
                    "serviceType", "start", "end", "comment", "basedOn", "participant",
                    "description"},
}
FHIR_LISTS = {"Patient": {"identifier", "name", "telecom"},
              "ServiceRequest": {"identifier", "category", "note"},
              "Appointment": {"serviceType", "basedOn", "participant"}}
FHIR_DATE = r"\d{4}(-\d{2}(-\d{2})?)?"
FHIR_DATETIME = r"\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2}))?)?)?"


def fhir_check(b):
    t = b["resourceType"]
    assert set(b) <= FHIR_EL[t], ("not a FHIR element", t, set(b) - FHIR_EL[t])
    assert "profile" not in b.get("meta", {})
    for k in FHIR_LISTS[t]:
        if k in b:
            assert isinstance(b[k], list) and b[k], (t, k)
    for k, v in b.items():
        if k not in FHIR_LISTS[t] and k not in ("resourceType", "id"):
            assert not isinstance(v, list), (t, k)

    def cc(c):
        assert isinstance(c, dict) and ("coding" in c or "text" in c)
        for cd in c.get("coding", []):
            assert isinstance(cd.get("system"), str) and isinstance(cd.get("code"), str)

    def ref(r):
        assert isinstance(r, dict) and isinstance(r.get("reference"), str)

    if t == "Patient":
        if "gender" in b:
            assert b["gender"] in GENDERS
        if "birthDate" in b:
            assert re.fullmatch(FHIR_DATE, b["birthDate"])
        for n in b.get("name", []):
            if "given" in n:
                assert isinstance(n["given"], list) and n["given"]
            if "family" in n:
                assert isinstance(n["family"], str)
        for tc in b.get("telecom", []):
            assert tc.get("system") in ("phone", "fax", "email", "pager", "url", "sms", "other")
            assert "value" in tc  # cpt-2
        for i in b.get("identifier", []):
            assert isinstance(i.get("value"), str)
        if "maritalStatus" in b:
            cc(b["maritalStatus"])
    elif t == "ServiceRequest":
        for k in ("status", "intent", "subject"):
            assert k in b, ("FHIR requires", k)
        assert b["status"] in ("draft", "active", "on-hold", "revoked", "completed",
                               "entered-in-error", "unknown")
        assert b["intent"] in ("proposal", "plan", "directive", "order", "original-order",
                               "reflex-order", "filler-order", "instance-order", "option")
        if "priority" in b:
            assert b["priority"] in ("routine", "urgent", "asap", "stat")
        for c in b.get("category", []):
            cc(c)
        if "code" in b:
            cc(b["code"])
        ref(b["subject"])
        for k in ("authoredOn", "occurrenceDateTime"):
            if k in b:
                assert re.fullmatch(FHIR_DATETIME, b[k]), (k, b[k])
        for n in b.get("note", []):
            assert isinstance(n.get("text"), str)  # Annotation.text is 1..1
        if "patientInstruction" in b:
            assert isinstance(b["patientInstruction"], str)
    else:
        assert "status" in b and "participant" in b
        assert b["status"] in ("proposed", "pending", "booked", "arrived", "fulfilled",
                               "cancelled", "noshow", "entered-in-error", "checked-in",
                               "waitlist")
        for p in b["participant"]:
            assert p.get("status") in PART_STATUS
            assert "actor" in p or "type" in p  # app-1
            if "actor" in p:
                ref(p["actor"])
        for r in b.get("basedOn", []):
            ref(r)
        for c in b.get("serviceType", []):
            cc(c)
        for k in ("start", "end"):
            if k in b:
                assert re.fullmatch(INSTANT_RE, b[k])
        assert ("start" in b) == ("end" in b)  # app-2
        if "start" not in b:
            assert b["status"] in ("proposed", "cancelled", "waitlist")  # app-3
        if "cancelationReason" in b:
            cc(b["cancelationReason"])
            assert b["status"] in ("noshow", "cancelled")  # app-4


# --------------------------------------------------------------------------
# The model of the requirements
# --------------------------------------------------------------------------
class Model:
    def __init__(self, V):
        self.V = V
        self.store = {}   # (type, id) -> current resource, None once deleted
        self.versions = {}
        self.next_id = 0

    def get(self, t, i):
        return self.store.get((t, i))

    def held(self, t, i):
        return self.get(t, i) is not None

    # ---- checks of one record: data items and rules R ----
    def check_patient(self, b):
        out = []
        if set(b) - {"resourceType", "id", "meta", "text", "identifier", "name", "birthDate",
                     "gender", "telecom"}:
            out.append("R1")
        ids = b.get("identifier")
        if not ids:
            out.append("identifier")
        elif not (len(ids) == 1 and ids[0].get("system") == MRN_SYS
                  and re.fullmatch(r"[0-9]{8}", str(ids[0].get("value", "")))):
            out.append("R2")
        names = b.get("name")
        if not (isinstance(names, list) and len(names) == 1 and nonempty(names[0].get("family"))):
            out.append("name.family")
        elif "given" in names[0]:
            g = names[0]["given"]
            if not (1 <= len(g) <= 3 and all(nonempty(x) for x in g)):
                out.append("name.given")
        bd = full_date(b.get("birthDate"))
        if bd is None:
            out.append("birthDate")
        elif bd < dt.date(1900, 1, 1):
            out.append("R3")
        if b.get("gender") not in GENDERS:
            out.append("gender")
        tel = b.get("telecom")
        if tel is not None and not (1 <= len(tel) <= 2 and all(
                set(x) == {"system", "value"} and x["system"] == "phone" and nonempty(x["value"])
                for x in tel)):
            out.append("telecom")
        return out

    def check_sr(self, b):
        V = self.V
        out = []
        allowed = {"resourceType", "id", "meta", "text", "status", "intent", "category",
                   "priority", "code", "subject", "authoredOn", "occurrenceDateTime", "note"}
        if V >= 2:
            allowed.add("identifier")
        if set(b) - allowed:
            out.append("R1")
        if V >= 2:
            ids = b.get("identifier")
            if not (isinstance(ids, list) and len(ids) == 1 and ids[0].get("system") == REF_SYS
                    and re.fullmatch(r"REF-[0-9]{6}", str(ids[0].get("value", "")))):
                out.append("identifier")
        if b.get("status") not in SR_STATUS:
            out.append("status")
        if b.get("intent") != "order":
            out.append("intent")
        cat = b.get("category")
        if cat is None:
            out.append("category")
        elif not (len(cat) == 1 and one_coding(cat[0], SCT, {REFERRAL_CODE})):
            out.append("R4")
        pr = b.get("priority")
        if pr not in ("routine", "urgent"):
            out.append("priority")
        if not one_coding(b.get("code"), SPEC_SYS, specialties(V)):
            out.append("code")
        if ref_id(b.get("subject"), "Patient") is None:
            out.append("subject")
        au = full_date(b.get("authoredOn"))
        if au is None:
            out.append("authoredOn")
        occ = None
        if "occurrenceDateTime" in b:
            occ = full_date(b["occurrenceDateTime"])
            if occ is None:
                out.append("occurrenceDateTime")
        elif pr == "urgent":
            out.append("R5")
        if occ and au:
            if occ < au:
                out.append("R6")
            elif V >= 3 and (occ - au).days > 126:
                out.append("R10")
        notes = b.get("note")
        if notes is not None and not (1 <= len(notes) <= 3 and all(
                set(n) == {"text"} and nonempty(n["text"]) for n in notes)):
            out.append("note")
        return out

    def check_appt(self, b):
        out = []
        if set(b) - {"resourceType", "id", "meta", "text", "status", "basedOn", "participant",
                     "serviceType", "start", "end", "cancelationReason", "comment"}:
            out.append("R1")
        st = b.get("status")
        if st not in AP_STATUS:
            out.append("status")
            st = None
        bo = b.get("basedOn")
        if not (isinstance(bo, list) and len(bo) == 1 and ref_id(bo[0], "ServiceRequest")):
            out.append("basedOn")
        parts = b.get("participant") or []
        pst = None
        if not (len(parts) == 1 and ref_id(parts[0].get("actor"), "Patient")):
            out.append("participant.actor")
        if len(parts) == 1:
            pst = parts[0].get("status")
            if pst not in PART_STATUS:
                out.append("participant.status")
                pst = None
        stype = b.get("serviceType")
        if not (isinstance(stype, list) and len(stype) == 1 and one_coding(stype[0], MODE_SYS, MODES)):
            out.append("serviceType")
        s = instant(b.get("start"))
        if s is None:
            out.append("start")
        e = instant(b.get("end"))
        if e is None:
            out.append("end")
        if s and e and e <= s:
            out.append("R7")
        if "cancelationReason" in b and not one_coding(b["cancelationReason"], CANC_SYS, CANCEL):
            out.append("cancelationReason")
        if st and ("cancelationReason" in b) != (st == "cancelled"):
            out.append("R8")
        if "comment" in b and not nonempty(b["comment"]):
            out.append("comment")
        if st in ("booked", "fulfilled", "noshow") and pst and pst != "accepted":
            out.append("R9")
        return out

    # ---- checks across records: rules X and the update rule of L2 ----
    def check_across(self, t, i, b):
        out = []
        if t == "ServiceRequest":
            old = self.get(t, i)
            if old is not None and old["status"] in ("completed", "revoked"):
                out.append("L2")
            if not self.held("Patient", ref_id(b["subject"], "Patient")):
                out.append("X1")
        elif t == "Appointment":
            sid = ref_id(b["basedOn"][0], "ServiceRequest")
            pid = ref_id(b["participant"][0]["actor"], "Patient")
            sr = self.get("ServiceRequest", sid)
            if sr is None or ref_id(sr["subject"], "Patient") != pid:
                out.append("X2")
            if b["status"] in OPEN:
                for (tt, ii), a in self.store.items():
                    if (tt == "Appointment" and ii != i and a is not None and a["status"] in OPEN
                            and ref_id(a["basedOn"][0], "ServiceRequest") == sid):
                        out.append("X3")
                        break
                if self.V >= 3 and sr is not None and sr["status"] != "active":
                    out.append("X4")
        return out

    def write(self, method, path, body):
        t = path.split("/")[0]
        body = copy.deepcopy(body)
        if method == "POST":
            self.next_id += 1
            i = "srv%d" % self.next_id
            body["id"] = i
        else:
            i = path.split("/")[1]
            assert body.get("id") == i
        check = {"Patient": self.check_patient, "ServiceRequest": self.check_sr,
                 "Appointment": self.check_appt}[t]
        viol = check(body)
        if not viol:
            viol = self.check_across(t, i, body)
        if viol:
            return "refused", viol
        self.store[(t, i)] = body
        self.versions.setdefault((t, i), []).append(body)
        return "ok", []

    def delete(self, path):
        t, i = path.split("/")
        if t == "Patient":
            return "refused", ["L1"]
        if t == "ServiceRequest":
            return "refused", ["L2"]
        assert self.held(t, i), "a DELETE of a record not held is not sent"
        self.store[(t, i)] = None
        return "ok", []

    def read(self, path):
        t, i = path.split("/")
        return self.get(t, i)

    def history(self, path):
        t, i = path.split("/")[:2]
        assert t in ("ServiceRequest", "Appointment") and self.held(t, i)
        return len(self.versions[(t, i)])

    # ---- searches ----
    def search(self, path):
        t, q = path.split("?", 1)
        params = [p.split("=", 1) for p in q.split("&")]
        supported = {"Patient": {"identifier"},
                     "ServiceRequest": {"patient", "status", "code", "authored", "priority"},
                     "Appointment": {"patient", "status", "date", "based-on", "service-type"}}[t]
        if self.V >= 2 and t == "ServiceRequest":
            supported = supported | {"identifier"}
        sort = count = include = None
        summary = False
        filters = []
        for k, v in params:
            if k == "_sort":
                if v.lstrip("-") != {"ServiceRequest": "authored", "Appointment": "date"}.get(t):
                    return "unsupported"
                sort = v
            elif k == "_count":
                count = int(v)
            elif k == "_summary":
                assert v == "count"
                summary = True
            elif k == "_include":
                if not (t == "Appointment" and v == "Appointment:based-on"):
                    return "unsupported"
                include = v
            elif k in supported:
                filters.append((k, v.split(",")))
            else:
                return "unsupported"
        matches = []
        for (tt, ii), r in self.store.items():
            if tt != t or r is None:
                continue
            if all(any(self.match(t, r, k, val) for val in vals) for k, vals in filters):
                matches.append(r)
        if sort:
            key = (lambda r: r["authoredOn"]) if t == "ServiceRequest" else \
                  (lambda r: instant(r["start"]))
            matches.sort(key=lambda r: r["id"])  # ties stay in id order (sort is stable)
            matches.sort(key=key, reverse=sort.startswith("-"))
        else:
            matches.sort(key=lambda r: r["id"])
        total = len(matches)
        page = matches if count is None else matches[:count]
        if summary:
            page = []
        included = []
        if include:
            for a in page:
                sid = ref_id(a["basedOn"][0], "ServiceRequest")
                ref = "ServiceRequest/" + sid
                if self.held("ServiceRequest", sid) and ref not in included:
                    included.append(ref)
        return {"ids": [t + "/" + r["id"] for r in page], "total": total,
                "included": sorted(included), "sorted": bool(sort), "summary": summary,
                "paged": count is not None, "include": bool(include)}

    @staticmethod
    def token(codings, val):
        if "|" in val:
            s, c = val.split("|", 1)
            return any(x.get("system") == s and x.get("code") == c for x in codings)
        return any(x.get("code") == val for x in codings)

    @staticmethod
    def ident(idents, val):
        if "|" in val:
            s, c = val.split("|", 1)
            return any(x.get("system") == s and x.get("value") == c for x in idents)
        return any(x.get("value") == val for x in idents)

    @staticmethod
    def date_cmp(t_point, val):
        prefix = val[:2] if val[:2] in ("eq", "ge", "gt", "le", "lt") else "eq"
        d = dt.date.fromisoformat(val[2:] if val[:2] == prefix else val)
        lo = dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
        hi = lo + dt.timedelta(days=1)
        return {"eq": lo <= t_point < hi, "ge": t_point >= lo, "gt": t_point >= hi,
                "le": t_point < hi, "lt": t_point < lo}[prefix]

    def match(self, t, r, k, v):
        if k == "identifier":
            return self.ident(r.get("identifier", []), v)
        if k == "status":
            return r["status"] == v
        if k == "priority":
            return r["priority"] == v
        if k == "patient":
            pid = v.split("/", 1)[1] if v.startswith("Patient/") else v
            if t == "ServiceRequest":
                return ref_id(r["subject"], "Patient") == pid
            return any(ref_id(p.get("actor"), "Patient") == pid for p in r["participant"])
        if k == "based-on":
            sid = v.split("/", 1)[1] if v.startswith("ServiceRequest/") else v
            return any(ref_id(x, "ServiceRequest") == sid for x in r["basedOn"])
        if k == "code":
            return self.token(r["code"]["coding"], v)
        if k == "service-type":
            return any(self.token(c["coding"], v) for c in r["serviceType"])
        if k == "authored":
            d = dt.date.fromisoformat(r["authoredOn"])
            return self.date_cmp(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc), v)
        if k == "date":
            return self.date_cmp(instant(r["start"]), v)
        raise KeyError(k)


# --------------------------------------------------------------------------
# Building scenarios
# --------------------------------------------------------------------------
MISSING = object()


def getp(r, path):
    cur = r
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


def num(s):
    d = re.sub(r"\D", "", s)
    return int(d) if d else 0


def mod(body, fn):
    c = copy.deepcopy(body)
    fn(c)
    return c


def plus_minutes(s, minutes):
    t = instant(s) + dt.timedelta(minutes=minutes)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Sc:
    def __init__(self, V, about):
        self.V = V
        self.about = about
        self.m = Model(V)
        self.p = Model(V - 1) if V > 1 else None
        self.steps = []

    # ---- bodies ----
    def pat(self, pid, mrn=None, family="Smith", given=("Anna",), birth="1980-05-17",
            gender="female", phones=()):
        b = {"resourceType": "Patient", "id": pid,
             "identifier": [{"system": MRN_SYS, "value": mrn or "%08d" % (10000000 + num(pid))}],
             "name": [{"family": family}], "birthDate": birth, "gender": gender}
        if given:
            b["name"][0]["given"] = list(given)
        if phones:
            b["telecom"] = [{"system": "phone", "value": p} for p in phones]
        return b

    def sr(self, sid, pid, code="cardiology", status="active", priority="routine",
           authored="2026-01-12", occ=None, notes=(), number=None):
        b = {"resourceType": "ServiceRequest", "id": sid}
        if self.V >= 2:
            b["identifier"] = [{"system": REF_SYS, "value": number or "REF-%06d" % num(sid)}]
        coding = {"system": SPEC_SYS, "code": code}
        if code in ALL_SPEC_DISPLAY:
            coding["display"] = ALL_SPEC_DISPLAY[code]
        b.update({
            "status": status, "intent": "order",
            "category": [{"coding": [{"system": SCT, "code": REFERRAL_CODE,
                                      "display": "Patient referral"}]}],
            "priority": priority, "code": {"coding": [coding]},
            "subject": {"reference": "Patient/" + pid}, "authoredOn": authored})
        if occ:
            b["occurrenceDateTime"] = occ
        if notes:
            b["note"] = [{"text": n} for n in notes]
        return b

    def ap(self, aid, sid, pid, status="booked", pstatus=None, mode="in-person",
           start="2026-03-02T09:00:00Z", end=None, reason=None, comment=None):
        if pstatus is None:
            pstatus = {"proposed": "needs-action", "cancelled": "declined"}.get(status, "accepted")
        if reason is None and status == "cancelled":
            reason = "patient-declined"
        b = {"resourceType": "Appointment", "id": aid, "status": status,
             "basedOn": [{"reference": "ServiceRequest/" + sid}],
             "participant": [{"actor": {"reference": "Patient/" + pid}, "status": pstatus}],
             "serviceType": [{"coding": [{"system": MODE_SYS, "code": mode,
                                          "display": MODES.get(mode, mode)}]}],
             "start": start, "end": end or plus_minutes(start, 30)}
        if reason:
            b["cancelationReason"] = {"coding": [{"system": CANC_SYS, "code": reason,
                                                  "display": CANCEL.get(reason, reason)}]}
        if comment:
            b["comment"] = comment
        return b

    # ---- steps ----
    def _add(self, step, exp, pexp, kind, tests):
        step["expect"] = exp
        step["kind"] = kind
        step["tests"] = tests
        if self.V > 1 and pexp != exp:
            step["change"] = True
        self.steps.append(step)

    def write(self, method, body, want="ok", kind="setup", tests="setup"):
        rt = body["resourceType"]
        path = rt if method == "POST" else "%s/%s" % (rt, body["id"])
        fhir_check(body)
        st, viol = self.m.write(method, path, body)
        where = (self.V, self.about, len(self.steps) + 1)
        assert st == want, (where, "model says", st, viol)
        if st == "refused":
            assert viol == [tests], (where, "a refused write must break exactly", tests, viol)
        if kind == "setup":
            assert want == "ok" and tests == "setup", where
        pst = self.p.write(method, path, body)[0] if self.p else None
        self._add({"do": method, "path": path, "body": body},
                  {"status": st}, {"status": pst} if self.p else None, kind, tests)

    def put(self, body, **kw):
        self.write("PUT", body, **kw)

    def post(self, body, **kw):
        self.write("POST", body, **kw)

    def delete(self, path, want="ok", kind="life", tests="L3"):
        st, viol = self.m.delete(path)
        assert st == want, (self.about, path, st)
        if st == "refused":
            assert viol == [tests]
        pst = None
        if self.p:
            t, i = path.split("/")
            if t == "Appointment" and not self.p.held(t, i):
                pst = "absent"  # the older service never held it
            else:
                pst = self.p.delete(path)[0]
        self._add({"do": "DELETE", "path": path}, {"status": st},
                  {"status": pst} if self.p else None, kind, tests)

    def read(self, path, keys=None, want=None, kind="query", tests="setup"):
        r = self.m.read(path)
        pr = self.p.read(path) if self.p else None
        if keys:
            assert r is not None, (self.about, path)
            exp = {"values": {k: getp(r, k) for k in keys}}
            assert MISSING not in exp["values"].values(), (self.about, path, exp)
            pexp = {"values": {k: getp(pr, k) for k in keys}} if pr is not None else None
            if pexp and MISSING in pexp["values"].values():
                pexp = None
        else:
            exp = {"status": "ok" if r is not None else "absent"}
            pexp = {"status": "ok" if pr is not None else "absent"}
            if want:
                assert exp["status"] == want, (self.about, path, exp)
        self._add({"do": "GET", "path": path}, exp, pexp, kind, tests)

    @staticmethod
    def _search_exp(res, keys):
        if res == "unsupported":
            return "unsupported"
        if res["summary"]:
            return {"total": res["total"]}
        exp = {}
        if keys is None:
            keys = ["ids", "total"] + (["included"] if res["include"] else []) + \
                   (["count"] if res["paged"] else [])
        if "ids" in keys:
            exp["ids"] = res["ids"] if res["sorted"] else sorted(res["ids"])
            if res["sorted"]:
                exp["ordered"] = True
        if "included" in keys:
            exp["included"] = res["included"]
        if "total" in keys:
            exp["total"] = res["total"]
        if "count" in keys:
            exp["count"] = len(res["ids"]) + len(res["included"])
        return exp

    def search(self, path, tests, keys=None, kind="query"):
        res = self.m.search(path)
        assert res != "unsupported", (self.V, path)
        exp = self._search_exp(res, keys)
        pexp = self._search_exp(self.p.search(path), keys) if self.p else None
        self._add({"do": "GET", "path": path}, exp, pexp, kind, tests)

    def history(self, path, kind="life", tests="L4"):
        n = self.m.history(path)
        pn = None
        if self.p:
            t, i = path.split("/")[:2]
            pn = self.p.history(path) if self.p.held(t, i) else None
        self._add({"do": "GET", "path": path}, {"count": n},
                  {"count": pn} if self.p else None, kind, tests)


# --------------------------------------------------------------------------
# The scenarios
# --------------------------------------------------------------------------
REFUSED = dict(want="refused")


def sc_patient_items(V):
    S = Sc(V, "patient data items and rules R1-R3")
    p1 = S.pat("p1", given=("Anna", "Maria"), phones=("+44 20 7946 0001", "+44 7700 900001"))
    S.put(p1, kind="rule", tests="telecom")
    S.read("Patient/p1", ["name[0].given[1]", "telecom[1].value", "identifier[0].value", "gender"],
           kind="rule", tests="name.given")
    S.put(S.pat("p2", family="Jones", given=(), gender="male"), kind="rule", tests="name.given")
    S.put(mod(S.pat("p3", gender="other"), lambda b: b.pop("birthDate")),
          kind="rule", tests="birthDate", **REFUSED)
    S.put(S.pat("p3", gender="other", birth="1980-05"), kind="rule", tests="birthDate", **REFUSED)
    S.put(S.pat("p3", gender="other", birth="1899-12-31"), kind="rule", tests="R3", **REFUSED)
    S.put(S.pat("p3", gender="other", birth="1900-01-01"), kind="rule", tests="R3")
    p4 = S.pat("p4", gender="unknown")
    S.put(mod(p4, lambda b: b["identifier"][0].update(value="1000004")),
          kind="rule", tests="R2", **REFUSED)
    S.put(mod(p4, lambda b: b["identifier"].append({"system": MRN_SYS, "value": "10000099"})),
          kind="rule", tests="R2", **REFUSED)
    S.put(mod(p4, lambda b: b["identifier"][0].update(system="http://example.org/other-hospital/mrn")),
          kind="rule", tests="R2", **REFUSED)
    S.put(mod(p4, lambda b: b.pop("gender")), kind="rule", tests="gender", **REFUSED)
    S.put(mod(p4, lambda b: b.update(name=[{"given": ["Ola"]}])),
          kind="rule", tests="name.family", **REFUSED)
    S.put(mod(p4, lambda b: b.update(maritalStatus={"coding": [{
        "system": "http://terminology.hl7.org/CodeSystem/v3-MaritalStatus", "code": "M"}]})),
        kind="rule", tests="R1", **REFUSED)
    S.put(mod(p4, lambda b: b.update(telecom=[{"system": "email", "value": "ola@example.org"}])),
          kind="rule", tests="telecom", **REFUSED)
    S.put(mod(p4, lambda b: b["name"][0].update(given=["Ola", "Kari", "Liv", "Ane"])),
          kind="rule", tests="name.given", **REFUSED)
    S.read("Patient/p4", want="absent", kind="rule", tests="R2")
    S.search("Patient?identifier=%s|10000004" % MRN_SYS, "Q1")
    S.put(p4, kind="rule", tests="gender")
    S.search("Patient?identifier=10000004", "Q1")
    return S


def sc_sr_items(V):
    S = Sc(V, "referral data items and rules R1, R4-R6")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1", priority="urgent", occ="2026-02-09",
               notes=("Chest pain on exertion", "Prefers morning appointments")),
          kind="rule", tests="note")
    S.read("ServiceRequest/sr1", ["priority", "occurrenceDateTime", "note[1].text",
                                  "category[0].coding[0].code", "code.coding[0].code"],
           kind="rule", tests="occurrenceDateTime")
    S.put(S.sr("sr2", "p1", code="neurology"), kind="rule", tests="occurrenceDateTime")
    S.put(S.sr("sr3", "p1", priority="stat", occ="2026-01-20"), kind="rule", tests="priority", **REFUSED)
    S.put(S.sr("sr3", "p1", priority="urgent"), kind="rule", tests="R5", **REFUSED)
    S.put(S.sr("sr3", "p1", authored="2026-01-12", occ="2026-01-11"), kind="rule", tests="R6", **REFUSED)
    S.put(S.sr("sr3", "p1", authored="2026-01-12", occ="2026-01-12"), kind="rule", tests="R6")
    sr4 = S.sr("sr4", "p1", code="dermatology")
    S.put(mod(sr4, lambda b: b["category"][0]["coding"][0].update(code="306206005", display="Referral to service")),
          kind="rule", tests="R4", **REFUSED)
    S.put(mod(sr4, lambda b: b.pop("category")), kind="rule", tests="category", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(intent="plan")), kind="rule", tests="intent", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(status="draft")), kind="rule", tests="status", **REFUSED)
    S.put(S.sr("sr4", "p1", code="oncology"), kind="rule", tests="code", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(code={"coding": [{"system": SCT, "code": "394579002",
                                                         "display": "Cardiology"}]})),
          kind="rule", tests="code", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(authoredOn="2026-01-12T10:30:00Z")),
          kind="rule", tests="authoredOn", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(patientInstruction="Fasting not needed")),
          kind="rule", tests="R1", **REFUSED)
    S.put(S.sr("sr4", "p1", notes=("a", "b", "c", "d")), kind="rule", tests="note", **REFUSED)
    S.put(mod(sr4, lambda b: b.update(subject={"reference": "Group/g1"})),
          kind="rule", tests="subject", **REFUSED)
    S.read("ServiceRequest/sr4", want="absent", kind="rule", tests="R1")
    S.search("ServiceRequest?patient=p1", "Q2")
    return S


def sc_appt_items(V):
    S = Sc(V, "appointment data items and rules R1, R7-R9")
    S.put(S.pat("p1"))
    for s in ("sr1", "sr2", "sr3"):
        S.put(S.sr(s, "p1"))
    S.put(S.ap("a1", "sr1", "p1", status="booked", comment="Bring recent ECG"),
          kind="rule", tests="comment")
    S.read("Appointment/a1", ["serviceType[0].coding[0].code", "participant[0].status",
                              "comment", "start", "end"], kind="rule", tests="comment")
    S.put(S.ap("a2", "sr1", "p1", status="cancelled", reason="clinic-cancelled",
               comment="Clinic closed for training", start="2026-02-20T10:00:00Z"),
          kind="rule", tests="cancelationReason")
    S.put(S.ap("a3", "sr1", "p1", status="fulfilled", start="2026-02-23T10:00:00Z"),
          kind="rule", tests="status")
    S.put(S.ap("a4", "sr1", "p1", status="noshow", start="2026-02-16T10:00:00Z"),
          kind="rule", tests="status")
    S.put(S.ap("a5", "sr2", "p1", status="proposed", pstatus="tentative", mode="video"),
          kind="rule", tests="participant.status")
    a6 = S.ap("a6", "sr3", "p1", status="booked", start="2026-03-04T09:00:00Z")
    S.put(mod(a6, lambda b: b.update(status="arrived")), kind="rule", tests="status", **REFUSED)
    S.put(mod(a6, lambda b: b.update(end=b["start"])), kind="rule", tests="R7", **REFUSED)
    S.put(mod(a6, lambda b: b.update(end="2026-03-04T08:30:00Z")), kind="rule", tests="R7", **REFUSED)
    S.put(mod(a6, lambda b: b.update(status="cancelled", participant=[
        {"actor": {"reference": "Patient/p1"}, "status": "declined"}])),
        kind="rule", tests="R8", **REFUSED)
    S.put(mod(S.ap("a6", "sr3", "p1", status="noshow", start="2026-03-04T09:00:00Z"),
              lambda b: b.update(cancelationReason={"coding": [{"system": CANC_SYS,
                                                                 "code": "patient-declined"}]})),
          kind="rule", tests="R8", **REFUSED)
    S.put(mod(a6, lambda b: b["participant"][0].update(status="needs-action")),
          kind="rule", tests="R9", **REFUSED)
    S.put(mod(a6, lambda b: b["serviceType"][0]["coding"][0].update(code="home-visit", display="Home visit")),
          kind="rule", tests="serviceType", **REFUSED)
    S.put(mod(a6, lambda b: b["participant"][0].update(actor={"reference": "Practitioner/d1"})),
          kind="rule", tests="participant.actor", **REFUSED)
    S.put(mod(a6, lambda b: b.update(description="First outpatient visit")),
          kind="rule", tests="R1", **REFUSED)
    S.read("Appointment/a6", want="absent", kind="rule", tests="R9")
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.put(a6, kind="rule", tests="R9")
    return S


def sc_x1(V):
    S = Sc(V, "a referral must refer to a patient held (X1)")
    S.put(S.sr("sr1", "p1"), kind="across", tests="X1", **REFUSED)
    S.read("ServiceRequest/sr1", want="absent", kind="across", tests="X1")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1"), kind="across", tests="X1")
    S.put(S.sr("sr2", "p2", code="neurology"), kind="across", tests="X1", **REFUSED)
    S.put(S.sr("sr1", "p9"), kind="across", tests="X1", **REFUSED)
    S.read("ServiceRequest/sr1", ["subject.reference"], kind="across", tests="X1")
    S.search("ServiceRequest?patient=p2", "Q2")
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr2", "p2", code="neurology"), kind="across", tests="X1")
    S.search("ServiceRequest?patient=Patient/p2", "Q2")
    return S


def sc_x2(V):
    S = Sc(V, "an appointment's referral is held and is the same patient's (X2)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p2", code="orthopaedics"))
    S.put(S.ap("a1", "sr9", "p1"), kind="across", tests="X2", **REFUSED)
    S.put(S.ap("a1", "sr2", "p1"), kind="across", tests="X2", **REFUSED)
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.put(S.ap("a1", "sr1", "p1"), kind="across", tests="X2")
    S.put(S.ap("a1", "sr2", "p1"), kind="across", tests="X2", **REFUSED)
    S.read("Appointment/a1", ["basedOn[0].reference", "participant[0].actor.reference"],
           kind="across", tests="X2")
    S.put(S.ap("a2", "sr2", "p2", status="proposed", start="2026-03-05T13:00:00Z"),
          kind="across", tests="X2")
    S.search("Appointment?patient=p2&status=proposed,booked&_include=Appointment:based-on", "Q7")
    return S


def sc_x3(V):
    S = Sc(V, "one open offer per referral (X3)")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p1", code="dermatology"))
    S.put(S.ap("a1", "sr1", "p1", status="proposed"))
    S.put(S.ap("a2", "sr1", "p1", status="proposed", start="2026-03-09T09:00:00Z"),
          kind="across", tests="X3", **REFUSED)
    S.put(S.ap("a2", "sr1", "p1", status="booked", start="2026-03-09T09:00:00Z"),
          kind="across", tests="X3", **REFUSED)
    S.put(S.ap("a2", "sr1", "p1", status="cancelled", start="2026-03-09T09:00:00Z"),
          kind="across", tests="X3")
    S.put(S.ap("a3", "sr2", "p1", status="proposed", start="2026-03-10T09:00:00Z"),
          kind="across", tests="X3")
    S.put(S.ap("a1", "sr1", "p1", status="booked"), kind="across", tests="X3")
    S.put(S.ap("a2", "sr1", "p1", status="proposed", start="2026-03-09T09:00:00Z",
               pstatus="needs-action"), kind="across", tests="X3", **REFUSED)
    S.read("Appointment/a2", ["status"], kind="across", tests="X3")
    S.put(S.ap("a1", "sr1", "p1", status="cancelled", reason="patient-declined"),
          kind="across", tests="X3")
    S.put(S.ap("a4", "sr1", "p1", status="booked", start="2026-03-16T09:00:00Z"),
          kind="across", tests="X3")
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.history("Appointment/a1/_history")
    return S


def sc_q3(V):
    S = Sc(V, "a specialty's waiting list, sorted (Q3)")
    for p, fam in (("p1", "Smith"), ("p2", "Berg"), ("p3", "Khan")):
        S.put(S.pat(p, family=fam))
    S.put(S.sr("sr1", "p1", code="cardiology", authored="2026-01-20"))
    S.put(S.sr("sr2", "p2", code="cardiology", authored="2026-01-05"))
    S.put(S.sr("sr3", "p3", code="cardiology", status="on-hold", authored="2026-01-02"))
    S.put(S.sr("sr4", "p1", code="dermatology", authored="2026-01-03"))
    S.put(S.sr("sr5", "p3", code="cardiology", authored="2026-01-12", priority="urgent",
               occ="2026-02-02"))
    S.put(S.sr("sr6", "p2", code="cardiology", status="completed", authored="2026-01-01"))
    S.search("ServiceRequest?code=cardiology&status=active&_sort=authored", "Q3")
    S.search("ServiceRequest?code=cardiology&status=active&_sort=-authored", "Q3")
    S.search("ServiceRequest?code=%s|cardiology&status=active,on-hold&_sort=authored" % SPEC_SYS, "Q3")
    S.search("ServiceRequest?code=dermatology,cardiology&status=active&_sort=authored", "Q3")
    S.put(S.sr("sr2", "p2", code="cardiology", status="on-hold", authored="2026-01-05"),
          kind="life", tests="L2")
    S.search("ServiceRequest?code=cardiology&status=active&_sort=authored", "Q3")
    return S


def sc_q4_q5(V):
    S = Sc(V, "referrals received in a period (Q4) and counts (Q5)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1", authored="2025-12-31"))
    S.put(S.sr("sr2", "p2", authored="2026-01-01", priority="urgent", occ="2026-01-15"))
    S.put(S.sr("sr3", "p1", authored="2026-01-15", priority="urgent", occ="2026-02-01",
               code="neurology"))
    S.put(S.sr("sr4", "p2", authored="2026-01-31", priority="urgent", occ="2026-02-10",
               status="completed"))
    S.put(S.sr("sr5", "p1", authored="2026-02-01", code="gastroenterology"))
    S.search("ServiceRequest?authored=ge2026-01-01&authored=lt2026-02-01", "Q4")
    S.search("ServiceRequest?authored=gt2026-01-01&authored=le2026-01-31", "Q4")
    S.search("ServiceRequest?authored=eq2026-02-01", "Q4")
    S.search("ServiceRequest?authored=2025-12-31", "Q4")
    S.search("ServiceRequest?authored=lt2026-01-15", "Q4")
    S.search("ServiceRequest?status=active&priority=urgent&_summary=count", "Q5")
    S.search("ServiceRequest?priority=urgent&_summary=count", "Q5")
    S.search("ServiceRequest?status=active,on-hold&priority=routine&_summary=count", "Q5")
    return S


def sc_q6(V):
    S = Sc(V, "a clinic day's appointments, sorted and paged (Q6)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.pat("p3", family="Khan", gender="female"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p2", code="neurology"))
    S.put(S.sr("sr3", "p3", code="orthopaedics"))
    S.put(S.sr("sr4", "p3", code="dermatology"))
    S.put(S.ap("a1", "sr1", "p1", start="2026-03-02T09:00:00Z"))
    S.put(S.ap("a2", "sr2", "p2", status="proposed", start="2026-03-02T14:30:00Z"))
    S.put(S.ap("a3", "sr3", "p3", start="2026-03-02T11:00:00Z", mode="telephone"))
    S.put(S.ap("a4", "sr4", "p3", start="2026-03-03T09:00:00Z"))
    S.put(S.ap("a5", "sr1", "p1", status="fulfilled", start="2026-03-01T16:00:00Z"))
    S.search("Appointment?date=ge2026-03-02&date=lt2026-03-03&_sort=date&_count=2", "Q6")
    S.search("Appointment?date=ge2026-03-02&date=lt2026-03-03&_sort=-date", "Q6")
    S.search("Appointment?date=2026-03-02&_sort=date", "Q6")
    S.search("Appointment?date=gt2026-03-01&_sort=date&_count=10", "Q6")
    S.search("Appointment?date=le2026-03-02&_sort=-date&_count=2", "Q6")
    S.search("Appointment?date=eq2026-03-01&_sort=date", "Q6")
    return S


def sc_q7(V):
    S = Sc(V, "a patient's open offers with their referrals (Q7)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p1", code="neurology"))
    S.put(S.sr("sr3", "p2", code="neurology"))
    S.put(S.ap("a1", "sr1", "p1", status="proposed"))
    S.put(S.ap("a2", "sr2", "p1", status="booked", start="2026-03-03T10:00:00Z"))
    S.put(S.ap("a3", "sr1", "p1", status="cancelled", start="2026-02-25T10:00:00Z"))
    S.put(S.ap("a4", "sr3", "p2", status="booked", start="2026-03-03T11:00:00Z"))
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.search("Appointment?patient=Patient/p1&status=cancelled&_include=Appointment:based-on", "Q7")
    S.search("Appointment?patient=p2&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.search("Appointment?patient=p1&status=fulfilled&_include=Appointment:based-on", "Q7")
    S.delete("Appointment/a2")
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    return S


def sc_q8(V):
    S = Sc(V, "appointments by mode (Q8); every mode and cancellation reason")
    S.put(S.pat("p1"))
    for s, c in (("sr1", "cardiology"), ("sr2", "neurology"), ("sr3", "dermatology"),
                 ("sr4", "orthopaedics")):
        S.put(S.sr(s, "p1", code=c))
    S.put(S.ap("a1", "sr1", "p1", mode="in-person", start="2026-03-02T09:00:00Z"),
          kind="rule", tests="serviceType")
    S.put(S.ap("a2", "sr2", "p1", mode="telephone", start="2026-03-02T10:00:00Z"),
          kind="rule", tests="serviceType")
    S.put(S.ap("a3", "sr3", "p1", mode="video", start="2026-03-02T11:00:00Z"),
          kind="rule", tests="serviceType")
    S.put(S.ap("a4", "sr4", "p1", mode="video", status="proposed", start="2026-03-02T12:00:00Z"))
    S.put(S.ap("a5", "sr1", "p1", mode="video", status="cancelled", reason="clinic-cancelled",
               start="2026-02-27T09:00:00Z"), kind="rule", tests="cancelationReason")
    S.put(S.ap("a6", "sr2", "p1", mode="telephone", status="cancelled", reason="patient-declined",
               start="2026-02-27T10:00:00Z"), kind="rule", tests="cancelationReason")
    S.put(S.ap("a7", "sr3", "p1", mode="in-person", status="cancelled", reason="referral-closed",
               start="2026-02-27T11:00:00Z"), kind="rule", tests="cancelationReason")
    S.search("Appointment?service-type=%s|video&status=booked" % MODE_SYS, "Q8")
    S.search("Appointment?service-type=video", "Q8")
    S.search("Appointment?service-type=telephone,in-person&status=booked", "Q8")
    S.search("Appointment?service-type=%s|telephone&status=cancelled" % MODE_SYS, "Q8")
    S.read("Appointment/a7", ["cancelationReason.coding[0].code"], kind="rule", tests="cancelationReason")
    return S


def sc_specialties(V):
    S = Sc(V, "every specialty code and referral status")
    S.put(S.pat("p1"))
    codes = list(specialties(V))
    for n, c in enumerate(codes, 1):
        S.put(S.sr("sr%d" % n, "p1", code=c, authored="2026-01-%02d" % (n + 1)),
              kind="rule", tests="code")
    S.put(S.sr("sr1", "p1", code=codes[0], authored="2026-01-02", status="on-hold"),
          kind="rule", tests="status")
    S.put(S.sr("sr2", "p1", code=codes[1], authored="2026-01-03", status="completed"),
          kind="rule", tests="status")
    S.put(S.sr("sr3", "p1", code=codes[2], authored="2026-01-04", status="revoked"),
          kind="rule", tests="status")
    S.search("ServiceRequest?patient=p1&status=active", "Q2")
    S.search("ServiceRequest?code=%s|%s&status=active&_sort=-authored" % (SPEC_SYS, codes[-1]), "Q3")
    S.search("ServiceRequest?code=%s&status=on-hold&_sort=authored" % codes[0], "Q3")
    return S


def sc_sr_life(V):
    S = Sc(V, "a referral's life: updates, closing, no delete (L2, L4)")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1"), kind="life", tests="L2")
    S.put(S.sr("sr1", "p1", status="on-hold", notes=("Patient abroad until March",)),
          kind="life", tests="L2")
    S.put(S.sr("sr1", "p1", status="active"), kind="life", tests="L2")
    S.put(S.sr("sr1", "p1", status="completed"), kind="life", tests="L2")
    S.put(S.sr("sr1", "p1", status="active"), kind="life", tests="L2", **REFUSED)
    S.read("ServiceRequest/sr1", ["status"], kind="life", tests="L2")
    S.history("ServiceRequest/sr1/_history")
    S.delete("ServiceRequest/sr1", want="refused", tests="L2")
    S.read("ServiceRequest/sr1", want="ok", kind="life", tests="L2")
    S.put(S.sr("sr2", "p1", status="revoked", code="neurology"), kind="life", tests="L2")
    S.put(S.sr("sr2", "p1", status="revoked", code="neurology", notes=("Duplicate referral",)),
          kind="life", tests="L2", **REFUSED)
    S.history("ServiceRequest/sr2/_history")
    S.search("ServiceRequest?patient=p1&status=completed,revoked", "Q2")
    return S


def sc_patient_life(V):
    S = Sc(V, "a patient's life: update, no delete (L1)")
    S.put(S.pat("p1", family="Smith"))
    S.put(S.pat("p1", family="Smith-Berg", phones=("+44 20 7946 0002",)), kind="life", tests="L1")
    S.read("Patient/p1", ["name[0].family", "telecom[0].value"], kind="life", tests="L1")
    S.delete("Patient/p1", want="refused", tests="L1")
    S.read("Patient/p1", want="ok", kind="life", tests="L1")
    S.put(S.pat("p1", family="Smith-Berg", mrn="1000001X"), kind="rule", tests="R2", **REFUSED)
    S.read("Patient/p1", ["identifier[0].value", "name[0].family"], kind="rule", tests="R2")
    S.put(S.pat("p1", family="Smith-Berg", mrn="10000077"), kind="life", tests="L1")
    S.search("Patient?identifier=%s|10000077" % MRN_SYS, "Q1")
    S.search("Patient?identifier=%s|10000001" % MRN_SYS, "Q1")
    return S


def sc_appt_life(V):
    S = Sc(V, "an appointment's life: updates, versions, delete (L3, L4)")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.ap("a1", "sr1", "p1", status="proposed"), kind="life", tests="L3")
    S.put(S.ap("a1", "sr1", "p1", status="booked"), kind="life", tests="L3")
    S.put(S.ap("a1", "sr1", "p1", status="booked", comment="Interpreter needed"),
          kind="life", tests="L3")
    S.history("Appointment/a1/_history")
    S.put(S.ap("a1", "sr1", "p1", status="booked", end="2026-03-02T08:00:00Z"),
          kind="rule", tests="R7", **REFUSED)
    S.history("Appointment/a1/_history")
    S.read("Appointment/a1", ["comment", "end"], kind="life", tests="L4")
    S.delete("Appointment/a1")
    S.read("Appointment/a1", want="absent", kind="life", tests="L3")
    S.search("Appointment?date=ge2026-03-01&date=lt2026-03-08&_sort=date", "L3", kind="life")
    S.put(S.ap("a2", "sr1", "p1", status="proposed", start="2026-03-09T09:00:00Z"),
          kind="life", tests="L3")
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    return S


def sc_post(V):
    S = Sc(V, "creating with POST, the service choosing the id")
    b = S.pat("x", mrn="10000042", family="Olsen", gender="male")
    b.pop("id")
    S.post(b)
    S.search("Patient?identifier=%s|10000042" % MRN_SYS, "Q1", keys=["total"])
    S.put(S.pat("p1"))
    r = S.sr("x", "p1")
    r.pop("id")
    S.post(r)
    S.post(mod(r, lambda b: b.update(subject={"reference": "Patient/p9"})),
           kind="across", tests="X1", **REFUSED)
    S.post(mod(r, lambda b: b.update(priority="asap")), kind="rule", tests="priority", **REFUSED)
    S.search("ServiceRequest?patient=p1", "Q2", keys=["total"])
    S.search("ServiceRequest?status=active&priority=routine&_summary=count", "Q5")
    return S


def sc_q1(V):
    S = Sc(V, "finding a patient by hospital number (Q1)")
    S.put(S.pat("p1", mrn="10000001"))
    S.put(S.pat("p2", mrn="10000010", family="Berg", gender="male"))
    S.put(S.pat("p3", mrn="10000100", family="Khan"))
    S.search("Patient?identifier=%s|10000010" % MRN_SYS, "Q1")
    S.search("Patient?identifier=10000001", "Q1")
    S.search("Patient?identifier=%s|10000001,%s|10000100" % (MRN_SYS, MRN_SYS), "Q1")
    S.search("Patient?identifier=http://example.org/other-hospital/mrn|10000001", "Q1")
    S.search("Patient?identifier=10000011", "Q1")
    S.put(S.pat("p2", mrn="10000011", family="Berg", gender="male"), kind="life", tests="L1")
    S.search("Patient?identifier=10000011", "Q1")
    S.search("Patient?identifier=%s|10000010" % MRN_SYS, "Q1")
    return S


def sc_q2(V):
    S = Sc(V, "a patient's referrals, by status (Q2)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p1", status="on-hold", code="neurology"))
    S.put(S.sr("sr3", "p1", status="completed", code="dermatology"))
    S.put(S.sr("sr4", "p2", status="active", code="neurology"))
    S.search("ServiceRequest?patient=p1", "Q2")
    S.search("ServiceRequest?patient=Patient/p1&status=active,on-hold", "Q2")
    S.search("ServiceRequest?patient=p2&status=on-hold", "Q2")
    S.search("ServiceRequest?patient=p1&status=revoked", "Q2")
    S.put(S.sr("sr1", "p1", status="revoked"), kind="life", tests="L2")
    S.search("ServiceRequest?patient=p1&status=revoked", "Q2")
    return S


# ---- version 2 ----
def sc_refnum(V):
    S = Sc(V, "the referral number is required (v2)")
    S.put(S.pat("p1"))
    good = S.sr("sr1", "p1", number="REF-000123")
    S.put(mod(good, lambda b: b.pop("identifier")), kind="rule", tests="identifier", **REFUSED)
    S.put(mod(good, lambda b: b["identifier"][0].update(system="http://example.org/gp-system/letter")),
          kind="rule", tests="identifier", **REFUSED)
    S.put(mod(good, lambda b: b["identifier"][0].update(value="REF-12345")),
          kind="rule", tests="identifier", **REFUSED)
    S.put(mod(good, lambda b: b["identifier"][0].update(value="ref-000123")),
          kind="rule", tests="identifier", **REFUSED)
    S.put(mod(good, lambda b: b["identifier"].append({"system": REF_SYS, "value": "REF-000124"})),
          kind="rule", tests="identifier", **REFUSED)
    S.read("ServiceRequest/sr1", want="absent", kind="rule", tests="identifier")
    S.search("ServiceRequest?patient=p1", "Q2")
    S.put(good, kind="rule", tests="identifier")
    S.read("ServiceRequest/sr1", ["identifier[0].system", "identifier[0].value"],
           kind="rule", tests="identifier")
    S.put(mod(good, lambda b: b.pop("identifier")), kind="rule", tests="identifier", **REFUSED)
    S.history("ServiceRequest/sr1/_history")
    S.search("ServiceRequest?identifier=%s|REF-000123" % REF_SYS, "Q9")
    return S


def sc_q9(V):
    S = Sc(V, "finding a referral by its number (Q9)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1", number="REF-000101"))
    S.put(S.sr("sr2", "p2", number="REF-000110", code="neurology"))
    S.put(S.sr("sr3", "p1", number="REF-000111", status="completed", code="dermatology"))
    S.search("ServiceRequest?identifier=%s|REF-000110" % REF_SYS, "Q9")
    S.search("ServiceRequest?identifier=REF-000101", "Q9")
    S.search("ServiceRequest?identifier=%s|REF-000101,%s|REF-000111" % (REF_SYS, REF_SYS), "Q9")
    S.search("ServiceRequest?identifier=%s|REF-000100" % REF_SYS, "Q9")
    S.search("ServiceRequest?identifier=http://example.org/gp-system/letter|REF-000110", "Q9")
    S.put(S.sr("sr2", "p2", number="REF-000112", code="neurology"), kind="rule", tests="identifier")
    S.search("ServiceRequest?identifier=REF-000110", "Q9")
    S.search("ServiceRequest?identifier=REF-000112", "Q9")
    return S


# ---- version 3 ----
def sc_specialty_change(V):
    S = Sc(V, "specialty list changed: rheumatology, urology added; ent withdrawn (v3)")
    S.put(S.pat("p1"))
    S.put(S.pat("p2", family="Berg", gender="male"))
    S.put(S.sr("sr1", "p1", code="rheumatology", authored="2026-01-07"), kind="rule", tests="code")
    S.put(S.sr("sr2", "p2", code="urology", authored="2026-01-05"), kind="rule", tests="code")
    S.put(S.sr("sr3", "p1", code="ent", authored="2026-01-04"), kind="rule", tests="code", **REFUSED)
    S.read("ServiceRequest/sr3", want="absent", kind="rule", tests="code")
    S.put(S.sr("sr4", "p2", code="urology", authored="2026-01-09"), kind="rule", tests="code")
    S.put(S.sr("sr5", "p1", code="cardiology", authored="2026-01-03"))
    S.search("ServiceRequest?code=urology&status=active&_sort=authored", "Q3")
    S.search("ServiceRequest?code=%s|rheumatology,%s|urology&status=active&_sort=-authored"
             % (SPEC_SYS, SPEC_SYS), "Q3")
    S.put(S.sr("sr5", "p1", code="ent", authored="2026-01-03"), kind="rule", tests="code", **REFUSED)
    S.read("ServiceRequest/sr5", ["code.coding[0].code"], kind="rule", tests="code")
    S.put(S.sr("sr5", "p1", code="rheumatology", authored="2026-01-03"), kind="rule", tests="code")
    S.search("ServiceRequest?patient=p1&status=active", "Q2")
    S.search("ServiceRequest?code=rheumatology&status=active&_sort=authored", "Q3")
    return S


def sc_r10(V):
    S = Sc(V, "target date at most 126 days after receipt (R10)")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1", authored="2026-01-10", occ="2026-05-16"), kind="rule", tests="R10")
    S.put(S.sr("sr2", "p1", authored="2026-01-10", occ="2026-05-17", code="neurology"),
          kind="rule", tests="R10", **REFUSED)
    S.put(S.sr("sr2", "p1", authored="2026-01-10", occ="2026-07-30", code="neurology",
               priority="urgent"), kind="rule", tests="R10", **REFUSED)
    S.read("ServiceRequest/sr2", want="absent", kind="rule", tests="R10")
    S.put(S.sr("sr2", "p1", authored="2026-01-10", occ="2026-01-24", code="neurology",
               priority="urgent"), kind="rule", tests="R10")
    S.put(S.sr("sr1", "p1", authored="2026-01-10", occ="2026-06-01"), kind="rule", tests="R10",
          **REFUSED)
    S.read("ServiceRequest/sr1", ["occurrenceDateTime"], kind="rule", tests="R10")
    S.put(S.sr("sr3", "p1", authored="2025-11-01", occ="2026-03-07", code="orthopaedics"),
          kind="rule", tests="R10")
    S.put(S.sr("sr4", "p1", authored="2025-11-01", occ="2026-03-08", code="orthopaedics"),
          kind="rule", tests="R10", **REFUSED)
    S.search("ServiceRequest?patient=p1", "Q2")
    S.history("ServiceRequest/sr1/_history")
    return S


def sc_x4(V):
    S = Sc(V, "open offers only for an active referral (X4)")
    S.put(S.pat("p1"))
    S.put(S.sr("sr1", "p1"))
    S.put(S.sr("sr2", "p1", status="on-hold", code="neurology"))
    S.put(S.sr("sr3", "p1", status="revoked", code="dermatology"))
    S.put(S.sr("sr4", "p1", status="completed", code="orthopaedics"))
    S.put(S.ap("a1", "sr2", "p1", status="proposed"), kind="across", tests="X4", **REFUSED)
    S.put(S.ap("a1", "sr3", "p1", status="booked"), kind="across", tests="X4", **REFUSED)
    S.put(S.ap("a1", "sr4", "p1", status="proposed"), kind="across", tests="X4", **REFUSED)
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.put(S.ap("a1", "sr3", "p1", status="cancelled", reason="referral-closed"),
          kind="across", tests="X4")
    S.put(S.ap("a2", "sr4", "p1", status="fulfilled", start="2026-02-20T09:00:00Z"),
          kind="across", tests="X4")
    S.put(S.ap("a3", "sr1", "p1", status="proposed", start="2026-03-05T09:00:00Z"),
          kind="across", tests="X4")
    S.put(S.sr("sr1", "p1", status="on-hold"), kind="life", tests="L2")
    S.put(S.ap("a3", "sr1", "p1", status="booked", start="2026-03-05T09:00:00Z"),
          kind="across", tests="X4", **REFUSED)
    S.read("Appointment/a3", ["status"], kind="across", tests="X4")
    S.put(S.ap("a3", "sr1", "p1", status="cancelled", start="2026-03-05T09:00:00Z",
               reason="referral-closed"), kind="across", tests="X4")
    S.put(S.sr("sr1", "p1", status="active"), kind="life", tests="L2")
    S.put(S.ap("a4", "sr1", "p1", status="booked", start="2026-03-12T09:00:00Z"),
          kind="across", tests="X4")
    S.search("Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on", "Q7")
    S.history("Appointment/a3/_history")
    return S


# Order: kinds mixed so that every fourth scenario (the samples) differs in kind.
# Order: kinds mixed; every fourth scenario (s01, s05, s09, ...) is a sample, and the
# samples cover data items, queries, rules across records and lives.
ORDER = {
    1: [sc_patient_items, sc_q3, sc_x1, sc_sr_life, sc_q6, sc_sr_items, sc_x2, sc_q1,
        sc_x3, sc_q7, sc_appt_items, sc_q4_q5, sc_appt_life, sc_specialties, sc_patient_life,
        sc_q2, sc_q8, sc_post],
    2: [sc_patient_items, sc_refnum, sc_x1, sc_sr_life, sc_q9, sc_sr_items, sc_x2, sc_q3,
        sc_x3, sc_q6, sc_appt_items, sc_q7, sc_appt_life, sc_q1, sc_specialties, sc_q4_q5,
        sc_patient_life, sc_q2, sc_q8, sc_post],
    3: [sc_specialty_change, sc_q3, sc_specialties, sc_sr_life, sc_q6, sc_r10, sc_x2, sc_q9,
        sc_x3, sc_patient_items, sc_refnum, sc_q7, sc_appt_life, sc_sr_items, sc_x1, sc_q1,
        sc_patient_life, sc_appt_items, sc_q4_q5, sc_q2, sc_x4, sc_post, sc_q8],
}


def build(V):
    out = []
    for n, fn in enumerate(ORDER[V], 1):
        S = fn(V)
        assert 6 <= len(S.steps) <= 25, (V, fn.__name__, len(S.steps))
        out.append({"id": "s%02d" % n, "about": S.about, "steps": S.steps})
    return out


def coverage_check(V, scenarios):
    """Every rule R and X is broken at least once; every Q and L is shown."""
    steps = [s for sc in scenarios for s in sc["steps"]]
    broken = {s["tests"] for s in steps if s["expect"].get("status") == "refused"
              and s["do"] in ("PUT", "POST")}
    nR = 10 if V >= 3 else 9
    nX = 4 if V >= 3 else 3
    nQ = 9 if V >= 2 else 8
    for r in ["R%d" % i for i in range(1, nR + 1)] + ["X%d" % i for i in range(1, nX + 1)]:
        assert r in broken, (V, "never broken", r)
    tested = {s["tests"] for s in steps}
    for q in ["Q%d" % i for i in range(1, nQ + 1)] + ["L1", "L2", "L3", "L4"]:
        assert q in tested, (V, "never shown", q)
    if V > 1:
        n = sum(1 for s in steps if s.get("change"))
        assert n >= 20, (V, "change steps", n)
    ids = [sc["id"] for sc in scenarios]
    assert len(ids) == len(set(ids)) and len(ids) >= 16


def write_version(V, directory):
    sc = build(V)
    coverage_check(V, sc)
    path = os.path.join(directory, "scenarios.json")
    with open(path, "w") as f:
        json.dump(sc, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(path) as f:
        back = json.load(f)
    assert len({s["id"] for s in back}) == len(back)
    nsteps = sum(len(s["steps"]) for s in back)
    nchange = sum(1 for s in back for st in s["steps"] if st.get("change"))
    print("v%d: %d scenarios, %d steps, %d change steps -> %s" % (V, len(back), nsteps, nchange, path))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    m = re.fullmatch(r"v(\d)", os.path.basename(here))
    if m:
        write_version(int(m.group(1)), here)
    else:
        for V in (1, 2, 3):
            d = os.path.join(here, "v%d" % V)
            os.makedirs(d, exist_ok=True)
            write_version(V, d)


if __name__ == "__main__":
    main()
