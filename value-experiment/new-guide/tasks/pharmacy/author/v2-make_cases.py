#!/usr/bin/env python3
"""Generate cases.json for one version of the pharmacy medication-review brief.

The same script sits in v1/, v2/ and v3/; it reads its version from the name of
the directory it is in.  Every record is checked here against a small Python
reading of the brief (check_*), so that each conforming record meets every
requirement and each non-conforming record breaks exactly the one it is meant
to break.  The "change" flag is computed by judging the record against the
brief of the version before.

Run:  python3 make_cases.py         (writes cases.json and checks it)
"""
import copy
import json
import os
import random
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = int(os.path.basename(HERE).lstrip("v"))

BASE = "http://example.org/fhir/pharmacy"


def cs(i):
    return f"{BASE}/CodeSystem/{i}"


def sd(i):
    return f"{BASE}/StructureDefinition/{i}"


SID_BOOKING = BASE + "/sid/booking"
SID_CLAIM = BASE + "/sid/claim"
SCT = "http://snomed.info/sct"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"

P_SESSION = sd("medication-review")
P_ADHERENCE = sd("adherence-check")
P_PROBLEM = sd("medication-problem")
X_MODE = sd("consultation-mode")
X_FOUND = sd("found-in-review")

# ---------------------------------------------------------------- code lists


def lists(v):
    L = {
        "review-type": {
            "new-medicine": "New medicine review",
            "annual": "Annual medication review",
            "post-discharge": "Post-discharge medication review",
        },
        "not-done-reason": {
            "patient-declined": "Patient declined the review",
            "did-not-attend": "Patient did not attend",
            "referred-elsewhere": "Patient referred to GP practice for review",
        },
        "review-outcome": {
            "no-change": "No change needed",
            "changes-recommended": "Changes recommended to prescriber",
            "referred-gp": "Patient referred to GP",
        },
        "consultation-mode": {
            "in-person": "In person at the pharmacy",
            "telephone": "By telephone",
            "video": "By video call",
        },
        "adherence-item": {
            "adherence-check": "Medication adherence check",
            "missed-doses": "Doses missed in the last 7 days",
            "reason-missed": "Main reason doses were missed",
            "uses-aid": "Uses a compliance aid",
            "confidence": "Confidence in taking medicines (1-10)",
        },
        "missed-dose-reason": {
            "forgot": "Forgot to take",
            "side-effects": "Stopped because of side effects",
            "not-needed": "Believes the medicine is not needed",
            "supply": "Ran out of supply",
            "difficulty": "Difficulty using the medicine",
        },
        "problem-type": {
            "adherence": "Medicine not taken as prescribed",
            "side-effect": "Side effect reported",
            "interaction": "Interaction between medicines",
            "dose": "Dose not right for the patient",
            "no-indication": "Medicine with no current indication",
            "monitoring": "Monitoring overdue",
        },
        "pharmacist-action": {
            "advice-given": "Advice given to patient",
            "prescriber-contacted": "Prescriber contacted",
            "referred-gp": "Patient referred to GP",
            "compliance-aid": "Compliance aid supplied",
        },
    }
    if v >= 2:
        L["assessment-method"] = {
            "patient-report": "Patient's own report",
            "dose-count": "Count of remaining doses",
            "refill-record": "Pharmacy refill record",
        }
    if v >= 3:
        pt = L["problem-type"]
        del pt["no-indication"]
        pt["duplication"] = "Two medicines for the same purpose"
        pt["allergy"] = "Medicine conflicts with a recorded allergy"
    return L


DISPLAYS = {}
for _v in (1, 2, 3):
    for _s, _codes in lists(_v).items():
        for _c, _d in _codes.items():
            DISPLAYS[(_s, _c)] = _d

COMPONENTS = ["missed-doses", "reason-missed", "uses-aid", "confidence"]


def coding(sysid, code, disp=True, system=None):
    c = {"system": system or cs(sysid), "code": code}
    if disp and system is None and (sysid, code) in DISPLAYS:
        c["display"] = DISPLAYS[(sysid, code)]
    return c


def cc(sysid, code, disp=True):
    return {"coding": [coding(sysid, code, disp)]}


# ------------------------------------------------------------- the checker
# A Python reading of the brief; returns a list of fault tags (empty = conforms).

REF_RE = re.compile(r"^([A-Za-z]+)/[A-Za-z0-9\-.]{1,64}$")


def chk_coded(x, sysid, v, tag):
    if not isinstance(x, dict):
        return [tag + ":shape"]
    cod = x.get("coding", [])
    if len(cod) != 1:
        return [tag + ":codings"]
    c = cod[0]
    if not c.get("code"):
        return [tag + ":code"]
    if c.get("system") != cs(sysid):
        return [tag + ":system"]
    if c["code"] not in lists(v)[sysid]:
        return [tag + ":code"]
    return []


def chk_ref(r, types, tag):
    if r is None:
        return [tag + ":missing"]
    if "reference" not in r:
        return [tag + ":noref"]
    m = REF_RE.match(r["reference"])
    if not m or m.group(1) not in types:
        return [tag + ":type"]
    return []


def chk_fixed(x, system, code, tag):
    if not isinstance(x, dict):
        return [tag + ":fixed"]
    cod = x.get("coding", [])
    if len(cod) != 1 or cod[0].get("system") != system or cod[0].get("code") != code:
        return [tag + ":fixed"]
    return []


def value_keys(d):
    return [k for k in d if k.startswith("value")]


def dt(s):
    return datetime.fromisoformat(s)


def check_session(r, v):
    f = []
    ids = r.get("identifier", [])
    book = [i for i in ids if i.get("system") == SID_BOOKING]
    claim = [i for i in ids if i.get("system") == SID_CLAIM]
    if len(book) + len(claim) != len(ids):
        f.append("identifier:other")
    if not book:
        f.append("booking:missing")
    elif len(book) > 1:
        f.append("booking:many")
    for b in book:
        if not re.fullmatch(r"BK-[0-9]{6}", b.get("value", "")):
            f.append("booking:value")
    if len(claim) > 1:
        f.append("claim:many")
    for c in claim:
        if not c.get("value"):
            f.append("claim:value")
    st = r.get("status")
    if st not in ("completed", "not-done"):
        f.append("status:value")
    if "statusReason" in r:
        f += chk_coded(r["statusReason"], "not-done-reason", v, "statusReason")
    if ("statusReason" in r) != (st == "not-done"):
        f.append("rule1")
    if "category" not in r:
        f.append("category:missing")
    else:
        f += chk_coded(r["category"], "review-type", v, "category")
    f += chk_fixed(r.get("code"), SCT, "182836005", "code")
    f += chk_ref(r.get("subject"), ["Patient"], "subject")
    pk = [k for k in r if k.startswith("performed")]
    if "performedPeriod" not in r:
        f.append("performed:type" if pk else "performed:missing")
    else:
        p = r["performedPeriod"]
        if "start" not in p:
            f.append("performed:start")
        if "end" not in p:
            f.append("performed:end")
    perf = r.get("performer", [])
    if len(perf) != 1:
        f.append("performer:count")
    for p in perf:
        f += chk_ref(p.get("actor"), ["Practitioner"], "performer")
    if "outcome" in r:
        f += chk_coded(r["outcome"], "review-outcome", v, "outcome")
    if ("outcome" in r) != (st == "completed"):
        f.append("rule2")
    if len(r.get("note", [])) > 1:
        f.append("note:many")
    modes = [e for e in r.get("extension", []) if e.get("url") == X_MODE]
    if not modes:
        f.append("mode:missing")
    elif len(modes) > 1:
        f.append("mode:many")
    for e in modes:
        if "valueCode" not in e:
            f.append("mode:type")
        elif e["valueCode"] not in lists(v)["consultation-mode"]:
            f.append("mode:code")
    if v >= 3 and claim and st != "completed":
        f.append("rule10")
    return f


def check_adherence(r, v):
    f = []
    if r.get("status") != "final":
        f.append("status:fixed")
    cat = r.get("category", [])
    if len(cat) != 1:
        f.append("category:count")
    else:
        f += chk_fixed(cat[0], OBSCAT, "survey", "category")
    f += chk_fixed(r.get("code"), cs("adherence-item"), "adherence-check", "code")
    f += chk_ref(r.get("subject"), ["Patient"], "subject")
    ek = [k for k in r if k.startswith("effective")]
    if "effectiveDateTime" not in r:
        f.append("effective:type" if ek else "effective:missing")
    po = r.get("partOf", [])
    if len(po) != 1:
        f.append("partOf:count")
    for p in po:
        f += chk_ref(p, ["Procedure"], "partOf")
    perf = r.get("performer", [])
    if len(perf) > 1:
        f.append("performer:many")
    for p in perf:
        f += chk_ref(p, ["Practitioner"], "performer")
    if value_keys(r):
        f.append("rule6")
    if v >= 2:
        if "method" not in r:
            f.append("method:missing")
        else:
            f += chk_coded(r["method"], "assessment-method", v, "method")
    groups = {c: [] for c in COMPONENTS}
    for comp in r.get("component", []):
        cod = comp.get("code", {}).get("coding", [])
        if (len(cod) != 1 or cod[0].get("system") != cs("adherence-item")
                or cod[0].get("code") not in COMPONENTS):
            f.append("component:code")
            continue
        groups[cod[0]["code"]].append(comp)
    want = {"missed-doses": ("missed", "valueInteger", 1, 1),
            "reason-missed": ("reason", "valueCodeableConcept", 0, 1),
            "uses-aid": ("usesaid", "valueBoolean", 1, 1),
            "confidence": ("confidence", "valueInteger", 0, 1)}
    for code, (tag, vt, lo, hi) in want.items():
        g = groups[code]
        if len(g) < lo or len(g) > hi:
            f.append(tag + ":count")
        for comp in g:
            vk = value_keys(comp)
            if not vk:
                f.append(tag + ":novalue")
            elif vk != [vt]:
                f.append(tag + ":type")
            elif code == "reason-missed":
                f += chk_coded(comp[vt], "missed-dose-reason", v, "reason")
    missed = [c["valueInteger"] for c in groups["missed-doses"] if "valueInteger" in c]
    if len(groups["missed-doses"]) == 1 and len(missed) == 1:
        m = missed[0]
        if not (0 <= m <= 28):
            f.append("rule3")
        if bool(groups["reason-missed"]) != (m > 0):
            f.append("rule4")
    for c in groups["confidence"]:
        if "valueInteger" in c and not (1 <= c["valueInteger"] <= 10):
            f.append("rule5")
    return f


def check_problem(r, v):
    f = []
    found = [e for e in r.get("extension", []) if e.get("url") == X_FOUND]
    if not found:
        f.append("found:missing")
    elif len(found) > 1:
        f.append("found:many")
    for e in found:
        if "valueReference" not in e:
            f.append("found:type")
        else:
            f += chk_ref(e["valueReference"], ["Procedure"], "found")
    if r.get("status") != "final":
        f.append("status:fixed")
    code = None
    if "code" not in r:
        f.append("code:missing")
    else:
        e = chk_coded(r["code"], "problem-type", v, "code")
        f += e
        code = r["code"]["coding"][0].get("code")
    if code in ("interaction", "side-effect") and "severity" not in r:
        f.append("rule7")
    f += chk_ref(r.get("patient"), ["Patient"], "patient")
    ik = [k for k in r if k.startswith("identified")]
    if "identifiedDateTime" not in r:
        f.append("identified:type" if ik else "identified:missing")
    f += chk_ref(r.get("author"), ["Practitioner"], "author")
    imp = r.get("implicated", [])
    if not (1 <= len(imp) <= 3):
        f.append("implicated:count")
    for i in imp:
        f += chk_ref(i, ["MedicationStatement", "MedicationRequest"], "implicated")
    if code == "interaction" and len(imp) < 2:
        f.append("rule8")
    mit = r.get("mitigation", [])
    if not (1 <= len(mit) <= 2):
        f.append("mitigation:count")
    for m in mit:
        f += chk_coded(m.get("action"), "pharmacist-action", v, "action")
        if "date" in m and "identifiedDateTime" in r:
            if dt(m["date"]) < dt(r["identifiedDateTime"]):
                f.append("rule9")
    return f


CHECK = {"Procedure": check_session, "Observation": check_adherence,
         "DetectedIssue": check_problem}

# ------------------------------------------- FHIR R4 base validity (sanity)

ALLOWED = {
    "Procedure": {"resourceType", "id", "meta", "extension", "identifier", "status",
                  "statusReason", "category", "code", "subject", "performedPeriod",
                  "performedDateTime", "performer", "outcome", "note"},
    "Observation": {"resourceType", "id", "meta", "status", "category", "code", "subject",
                    "effectiveDateTime", "effectivePeriod", "partOf", "performer",
                    "valueString", "method", "component"},
    "DetectedIssue": {"resourceType", "id", "meta", "extension", "status", "code",
                      "severity", "patient", "identifiedDateTime", "identifiedPeriod",
                      "author", "implicated", "detail", "mitigation"},
}
STATUS = {
    "Procedure": {"preparation", "in-progress", "not-done", "on-hold", "stopped",
                  "completed", "entered-in-error", "unknown"},
    "Observation": {"registered", "preliminary", "final", "amended", "corrected",
                    "cancelled", "entered-in-error", "unknown"},
}
STATUS["DetectedIssue"] = STATUS["Observation"]
BASE_TARGETS = {
    ("Procedure", "subject"): {"Patient", "Group"},
    ("Procedure", "performer"): {"Practitioner", "PractitionerRole", "Organization",
                                 "Patient", "RelatedPerson", "Device"},
    ("Observation", "subject"): {"Patient", "Group", "Device", "Location"},
    ("Observation", "partOf"): {"MedicationAdministration", "MedicationDispense",
                                "MedicationStatement", "Procedure", "Immunization",
                                "ImagingStudy"},
    ("Observation", "performer"): {"Practitioner", "PractitionerRole", "Organization",
                                   "CareTeam", "Patient", "RelatedPerson"},
    ("DetectedIssue", "patient"): {"Patient"},
    ("DetectedIssue", "author"): {"Practitioner", "PractitionerRole", "Device"},
}


def fhir_valid(r):
    t = r["resourceType"]
    bad = set(r) - ALLOWED[t]
    assert not bad, (r["id"], bad)
    assert re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", r["id"])
    assert r["meta"]["profile"] and len(r["meta"]["profile"]) == 1
    assert r.get("status") in STATUS[t], r["id"]
    for e in r.get("extension", []):
        assert "url" in e and len(value_keys(e)) == 1, r["id"]
    for i in r.get("identifier", []):
        assert set(i) <= {"system", "value"}

    def refok(ref, key):
        if ref is None or "reference" not in ref:
            return
        typ = ref["reference"].split("/")[0]
        if (t, key) in BASE_TARGETS:
            assert typ in BASE_TARGETS[(t, key)], (r["id"], key, typ)

    if t == "Procedure":
        assert "subject" in r, r["id"]
        refok(r["subject"], "subject")
        for p in r.get("performer", []):
            assert "actor" in p
            refok(p["actor"], "performer")
        if "performedPeriod" in r and {"start", "end"} <= set(r["performedPeriod"]):
            assert dt(r["performedPeriod"]["start"]) <= dt(r["performedPeriod"]["end"])
        for n in r.get("note", []):
            assert "text" in n
        for k in ("category", "statusReason", "outcome", "code"):
            assert k not in r or isinstance(r[k], dict)
    if t == "Observation":
        assert "code" in r
        refok(r.get("subject"), "subject")
        for p in r.get("partOf", []):
            refok(p, "partOf")
        for p in r.get("performer", []):
            refok(p, "performer")
        for c in r.get("component", []):
            assert "code" in c and len(value_keys(c)) <= 1
            assert set(c) <= {"code", "valueInteger", "valueBoolean",
                              "valueCodeableConcept", "valueString"}
            # obs-7: component code differs from Observation.code
            assert c["code"] != r["code"] or not value_keys(r)
        assert len(value_keys(r)) <= 1
    if t == "DetectedIssue":
        refok(r.get("patient"), "patient")
        refok(r.get("author"), "author")
        if "severity" in r:
            assert r["severity"] in ("high", "moderate", "low")
        for m in r.get("mitigation", []):
            assert "action" in m and set(m) <= {"action", "date", "author"}
        assert isinstance(r.get("detail", ""), str)


# ------------------------------------------------------------------ builders

TYPES = ["new-medicine", "annual", "post-discharge"]
ND_REASONS = ["patient-declined", "did-not-attend", "referred-elsewhere"]
OUTCOMES = ["no-change", "changes-recommended", "referred-gp"]
MODES = ["in-person", "telephone", "video"]
MISS_REASONS = ["forgot", "side-effects", "not-needed", "supply", "difficulty"]
METHODS = ["patient-report", "dose-count", "refill-record"]
ACTIONS = ["advice-given", "prescriber-contacted", "referred-gp", "compliance-aid"]
SEVERITIES = ["high", "moderate", "low"]
AUTO = object()


def when(n, hh="10:00"):
    month = 1 + n % 12
    day = 1 + (n * 7) % 28
    return f"2026-{month:02d}-{day:02d}T{hh}:00+00:00"


def session(n, status="completed", category=None, reason=None, outcome=AUTO,
            mode=None, claim=False, note=False, disp=True):
    category = category or TYPES[n % 3]
    mode = mode or MODES[n % 3]
    if outcome is AUTO:
        outcome = OUTCOMES[n % 3] if status == "completed" else None
    if status == "not-done" and reason is None and outcome is None:
        reason = ND_REASONS[n % 3]
    r = {"resourceType": "Procedure", "id": f"review-{n:03d}",
         "meta": {"profile": [P_SESSION]},
         "extension": [{"url": X_MODE, "valueCode": mode}],
         "identifier": [{"system": SID_BOOKING, "value": f"BK-{(104729 * n) % 1000000:06d}"}]}
    if claim:
        r["identifier"].append({"system": SID_CLAIM, "value": f"NMS-2026-{n:04d}"})
    r["status"] = status
    if reason:
        r["statusReason"] = cc("not-done-reason", reason, disp)
    r["category"] = cc("review-type", category, disp)
    r["code"] = {"coding": [{"system": SCT, "code": "182836005"}]}
    if disp:
        r["code"]["coding"][0]["display"] = "Review of medication"
    r["subject"] = {"reference": f"Patient/pt-{1000 + n}"}
    r["performedPeriod"] = {"start": when(n, "10:00"), "end": when(n, "10:25")}
    r["performer"] = [{"actor": {"reference": f"Practitioner/ph-{1 + n % 3:02d}"}}]
    if outcome:
        r["outcome"] = cc("review-outcome", outcome, disp)
    if note:
        r["note"] = [{"text": "Patient brought all current medicines to the review."}]
    return r


def adherence(n, missed=0, reason=AUTO, uses_aid=False, confidence=None,
              performer=True, method=AUTO, disp=True, v=VERSION):
    if reason is AUTO:
        reason = MISS_REASONS[n % 5] if missed > 0 else None
    if method is AUTO:
        method = METHODS[n % 3] if v >= 2 else None
    r = {"resourceType": "Observation", "id": f"adherence-{n:03d}",
         "meta": {"profile": [P_ADHERENCE]},
         "partOf": [{"reference": f"Procedure/review-{n:03d}"}],
         "status": "final",
         "category": [{"coding": [{"system": OBSCAT, "code": "survey"}]}],
         "code": cc("adherence-item", "adherence-check", disp),
         "subject": {"reference": f"Patient/pt-{1000 + n}"},
         "effectiveDateTime": when(n, "10:10")}
    if disp:
        r["category"][0]["coding"][0]["display"] = "Survey"
    if performer:
        r["performer"] = [{"reference": f"Practitioner/ph-{1 + n % 3:02d}"}]
    if method:
        r["method"] = cc("assessment-method", method, disp)
    comps = [{"code": cc("adherence-item", "missed-doses", disp), "valueInteger": missed}]
    if reason:
        comps.append({"code": cc("adherence-item", "reason-missed", disp),
                      "valueCodeableConcept": cc("missed-dose-reason", reason, disp)})
    comps.append({"code": cc("adherence-item", "uses-aid", disp), "valueBoolean": uses_aid})
    if confidence is not None:
        comps.append({"code": cc("adherence-item", "confidence", disp),
                      "valueInteger": confidence})
    r["component"] = comps
    return r


def comp(r, code):
    for c in r["component"]:
        if c["code"]["coding"][0]["code"] == code:
            return c
    raise KeyError(code)


def problem(n, code, severity=AUTO, implicated=AUTO, actions=None, dates=None,
            detail=False, disp=True):
    if severity is AUTO:
        severity = SEVERITIES[n % 3] if code in ("interaction", "side-effect") else None
    if implicated is AUTO:
        implicated = 2 if code == "interaction" else 1
    actions = actions or [ACTIONS[n % 4]]
    dates = dates or [None] * len(actions)
    ident = when(n, "10:15")
    r = {"resourceType": "DetectedIssue", "id": f"problem-{n:03d}",
         "meta": {"profile": [P_PROBLEM]},
         "extension": [{"url": X_FOUND,
                        "valueReference": {"reference": f"Procedure/review-{n:03d}"}}],
         "status": "final",
         "code": cc("problem-type", code, disp)}
    if severity:
        r["severity"] = severity
    r["patient"] = {"reference": f"Patient/pt-{1000 + n}"}
    r["identifiedDateTime"] = ident
    r["author"] = {"reference": f"Practitioner/ph-{1 + n % 3:02d}"}
    imp = []
    for k in range(implicated):
        kind = "MedicationStatement" if (n + k) % 2 == 0 else "MedicationRequest"
        pre = "ms" if kind == "MedicationStatement" else "mr"
        imp.append({"reference": f"{kind}/{pre}-{n:03d}-{k + 1}"})
    r["implicated"] = imp
    if detail:
        r["detail"] = "Patient reports dizziness when standing since the dose was increased."
    mit = []
    for a, d in zip(actions, dates):
        m = {"action": cc("pharmacist-action", a, disp)}
        if d == "equal":
            m["date"] = ident
        elif d == "later":
            m["date"] = when(n, "16:40")
        elif d == "before":
            m["date"] = when(n, "09:05")
        mit.append(m)
    r["mitigation"] = mit
    return r


# -------------------------------------------------------------- the faults

FAULTS = []  # (from version, to version, tag, why, about, builder)


def F(tag, why, build, about=None, minv=1, maxv=3):
    FAULTS.append((minv, maxv, tag, why, about or why, build))


def m(build, *muts):
    def b(n):
        r = build(n)
        for mu in muts:
            mu(r)
        return r
    return b


def pop(*path):
    def mu(r):
        x = r
        for p in path[:-1]:
            x = x[p]
        del x[path[-1]]
    return mu


def put(path, value):
    def mu(r):
        x = r
        for p in path[:-1]:
            x = x[p]
        x[path[-1]] = copy.deepcopy(value)
    return mu


def add(path, value):
    def mu(r):
        x = r
        for p in path:
            x = x[p]
        x.append(copy.deepcopy(value))
    return mu


S = session
# --- review session
F("booking:missing", "the booking number identifier is missing",
  m(lambda n: S(n, claim=True), lambda r: r["identifier"].pop(0)))
F("booking:many", "the booking number identifier is given twice",
  m(S, add(["identifier"], {"system": SID_BOOKING, "value": "BK-777001"})))
F("booking:value", "the booking number is not BK- followed by six digits",
  m(S, put(["identifier", 0, "value"], "BK-12345")))
F("booking:value", "the booking number is not BK- followed by six digits",
  m(lambda n: S(n, status="not-done"), put(["identifier", 0, "value"], "bk-004213")))
F("identifier:other", "an identifier with a system the brief does not allow",
  m(S, add(["identifier"], {"system": BASE + "/sid/till-receipt", "value": "T-0099"})))
F("claim:many", "the claim reference is given twice",
  m(lambda n: S(n, claim=True),
    add(["identifier"], {"system": SID_CLAIM, "value": "NMS-2026-9999"})))
F("claim:value", "the claim reference identifier has no value",
  m(lambda n: S(n, claim=True), pop("identifier", 1, "value")))
F("status:value", "status is in-progress, not completed or not-done",
  m(lambda n: S(n, outcome=None), put(["status"], "in-progress")))
F("rule1", "rule 1: statusReason is given on a completed session",
  lambda n: S(n, reason="patient-declined"))
F("rule1", "rule 1: a not-done session has no statusReason",
  m(lambda n: S(n, status="not-done"), pop("statusReason")))
F("statusReason:code", "statusReason has a code outside the not-done-reason list",
  lambda n: S(n, status="not-done", reason="bad-weather"))
F("category:missing", "the type of review (category) is missing", m(S, pop("category")))
F("category:code", "category has a code outside the review-type list",
  lambda n: S(n, category="quarterly"))
F("category:system", "category code 'annual' is given under the not-done-reason system",
  m(S, put(["category"], {"coding": [{"system": cs("not-done-reason"), "code": "annual"}]})))
F("category:codings", "category carries two codings instead of exactly one",
  m(S, add(["category", "coding"], {"system": SCT, "code": "719478008"})))
F("code:fixed", "code is a SNOMED CT code other than 182836005",
  m(S, put(["code"], {"coding": [{"system": SCT, "code": "430193006"}]})))
F("code:fixed", "code 182836005 is given under LOINC instead of SNOMED CT",
  m(S, put(["code"], {"coding": [{"system": "http://loinc.org", "code": "182836005"}]})))
F("subject:type", "subject refers to a Group, not a Patient",
  m(S, put(["subject"], {"reference": "Group/household-12"})))
F("subject:noref", "subject has only a display, no reference",
  m(S, put(["subject"], {"display": "Mrs J. Patel"})))
F("performed:type", "the session time is a performedDateTime, not a performedPeriod",
  m(S, pop("performedPeriod"), put(["performedDateTime"], "2026-03-08T10:00:00+00:00")))
F("performed:end", "performedPeriod has no end",
  m(S, pop("performedPeriod", "end")))
F("performed:start", "performedPeriod has no start",
  m(lambda n: S(n, status="not-done"), pop("performedPeriod", "start")))
F("performed:missing", "the session time (performedPeriod) is missing",
  m(S, pop("performedPeriod")))
F("performer:count", "the pharmacist (performer) is missing", m(S, pop("performer")))
F("performer:count", "two performers are given",
  m(S, add(["performer"], {"actor": {"reference": "Practitioner/ph-09"}})))
F("performer:type", "performer.actor refers to an Organization, not a Practitioner",
  m(S, put(["performer", 0, "actor"], {"reference": "Organization/riverside-pharmacy"})))
F("rule2", "rule 2: a completed session has no outcome", lambda n: S(n, outcome=None))
F("rule2", "rule 2: a not-done session has an outcome",
  lambda n: S(n, status="not-done", reason="did-not-attend", outcome="referred-gp"))
F("outcome:code", "outcome has a code outside the review-outcome list",
  lambda n: S(n, outcome="medicine-stopped"))
F("outcome:system", "outcome code 'referred-gp' is given under the pharmacist-action system",
  m(S, put(["outcome"], {"coding": [{"system": cs("pharmacist-action"),
                                     "code": "referred-gp"}]})))
F("note:many", "two notes are given",
  m(lambda n: S(n, note=True), add(["note"], {"text": "Second note."})))
F("mode:missing", "the consultation-mode extension is missing", m(S, pop("extension")))
F("mode:type", "the consultation-mode extension has a valueString, not a valueCode",
  m(S, put(["extension", 0], {"url": X_MODE, "valueString": "telephone"})))
F("mode:code", "consultation mode has a code outside the consultation-mode list",
  lambda n: S(n, mode="home-visit"))
F("mode:many", "the consultation-mode extension is given twice",
  m(S, add(["extension"], {"url": X_MODE, "valueCode": "video"})))
F("rule10", "rule 10: a not-done session carries a claim reference",
  lambda n: S(n, status="not-done", reason="did-not-attend", claim=True), minv=3)
F("rule10", "rule 10: a not-done session carries a claim reference",
  lambda n: S(n, status="not-done", reason="patient-declined", claim=True, note=True), minv=3)
F("rule10", "rule 10: a not-done session carries a claim reference",
  lambda n: S(n, status="not-done", reason="referred-elsewhere", claim=True,
              category="new-medicine"), minv=3)

A = adherence
# --- adherence check
F("status:fixed", "status is preliminary, not final", m(A, put(["status"], "preliminary")))
F("category:count", "the survey category is missing", m(A, pop("category")))
F("category:fixed", "category is exam, not survey",
  m(A, put(["category"], [{"coding": [{"system": OBSCAT, "code": "exam"}]}])))
F("category:count", "a second category is given",
  m(A, add(["category"], {"coding": [{"system": OBSCAT, "code": "social-history"}]})))
F("code:fixed", "code is not adherence-item#adherence-check",
  m(A, put(["code"], {"coding": [{"system": SCT, "code": "418633004"}]})))
F("subject:missing", "the patient (subject) is missing", m(A, pop("subject")))
F("subject:type", "subject refers to a Group, not a Patient",
  m(lambda n: A(n, missed=2), put(["subject"], {"reference": "Group/household-12"})))
F("effective:missing", "the time of the check (effectiveDateTime) is missing",
  m(A, pop("effectiveDateTime")))
F("effective:type", "the time is an effectivePeriod, not an effectiveDateTime",
  m(A, pop("effectiveDateTime"),
    put(["effectivePeriod"], {"start": "2026-04-02T10:00:00+00:00",
                              "end": "2026-04-02T10:20:00+00:00"})))
F("partOf:count", "the link to the review session (partOf) is missing", m(A, pop("partOf")))
F("partOf:count", "partOf is given twice",
  m(A, add(["partOf"], {"reference": "Procedure/review-999"})))
F("partOf:type", "partOf refers to a MedicationStatement, not a Procedure",
  m(A, put(["partOf"], [{"reference": "MedicationStatement/ms-001-1"}])))
F("performer:many", "two performers are given",
  m(A, add(["performer"], {"reference": "Practitioner/ph-09"})))
F("performer:type", "performer refers to an Organization, not a Practitioner",
  m(A, put(["performer"], [{"reference": "Organization/riverside-pharmacy"}])))
F("rule6", "rule 6: the check carries a value of its own (valueString)",
  m(A, put(["valueString"], "good adherence")))
F("missed:count", "the missed-doses component is missing",
  m(A, lambda r: r["component"].pop(0)))
F("missed:count", "the missed-doses component is given twice",
  m(A, lambda r: r["component"].insert(1, copy.deepcopy(r["component"][0]))))
F("missed:type", "missed-doses has a valueString, not a valueInteger",
  m(A, lambda r: (comp(r, "missed-doses").pop("valueInteger"),
                  comp(r, "missed-doses").update(valueString="0"))))
F("missed:novalue", "the missed-doses component has no value",
  m(lambda n: A(n, confidence=4), lambda r: comp(r, "missed-doses").pop("valueInteger")))
F("rule3", "rule 3: missed-doses is 29, above 28",
  lambda n: A(n, missed=29))
F("rule3", "rule 3: missed-doses is -1, below 0",
  lambda n: A(n, missed=-1, reason=None))
F("rule4", "rule 4: reason-missed is given though no dose was missed",
  lambda n: A(n, missed=0, reason="forgot"))
F("rule4", "rule 4: doses were missed but reason-missed is not given",
  lambda n: A(n, missed=3, reason=None, uses_aid=True))
F("reason:code", "reason-missed has a code outside the missed-dose-reason list",
  lambda n: A(n, missed=4, reason="too-many-tablets"))
F("reason:system", "reason code 'forgot' is given under the problem-type system",
  m(lambda n: A(n, missed=2),
    lambda r: comp(r, "reason-missed").update(
        valueCodeableConcept={"coding": [{"system": cs("problem-type"), "code": "forgot"}]})))
F("reason:type", "reason-missed has a valueString, not a valueCodeableConcept",
  m(lambda n: A(n, missed=1),
    lambda r: (comp(r, "reason-missed").pop("valueCodeableConcept"),
               comp(r, "reason-missed").update(valueString="forgot"))))
F("usesaid:count", "the uses-aid component is missing",
  m(A, lambda r: r["component"].remove(comp(r, "uses-aid"))))
F("usesaid:type", "uses-aid has a valueString, not a valueBoolean",
  m(A, lambda r: (comp(r, "uses-aid").pop("valueBoolean"),
                  comp(r, "uses-aid").update(valueString="yes"))))
F("rule5", "rule 5: confidence is 0, below 1", lambda n: A(n, confidence=0))
F("rule5", "rule 5: confidence is 11, above 10", lambda n: A(n, missed=2, confidence=11))
F("confidence:count", "the confidence component is given twice",
  m(lambda n: A(n, confidence=6),
    lambda r: r["component"].append(copy.deepcopy(comp(r, "confidence")))))
F("component:code", "a component with a code outside the adherence-item list",
  m(A, add(["component"], {"code": {"coding": [{"system": cs("adherence-item"),
                                                "code": "pill-burden"}]},
                           "valueInteger": 6})))
# v2: assessment method
for i, kw in enumerate([dict(), dict(missed=3), dict(confidence=8), dict(uses_aid=True),
                        dict(missed=28, performer=False), dict(missed=1, confidence=1),
                        dict(disp=False, confidence=10)]):
    F("method:missing", "the assessment method (method) is missing",
      m(lambda n, kw=kw: A(n, **kw), pop("method")), minv=2)
F("method:code", "method has a code outside the assessment-method list",
  lambda n: A(n, method="pharmacist-estimate"), minv=2)
F("method:code", "method has a code outside the assessment-method list",
  lambda n: A(n, missed=5, method="carer-report"), minv=2)
F("method:system", "method code 'patient-report' is given under the review-type system",
  m(A, put(["method"], {"coding": [{"system": cs("review-type"),
                                    "code": "patient-report"}]})), minv=2)
F("method:system", "method code 'dose-count' is given under the adherence-item system",
  m(lambda n: A(n, missed=2), put(["method"], {"coding": [{"system": cs("adherence-item"),
                                                           "code": "dose-count"}]})), minv=2)

P = problem
# --- medication problem
F("found:missing", "the found-in-review extension is missing",
  m(lambda n: P(n, "dose"), pop("extension")))
F("found:type", "found-in-review carries a valueString, not a valueReference",
  m(lambda n: P(n, "adherence"),
    put(["extension", 0], {"url": X_FOUND, "valueString": "review-001"})))
F("found:type", "found-in-review refers to an Encounter, not a Procedure",
  m(lambda n: P(n, "monitoring"),
    put(["extension", 0, "valueReference"], {"reference": "Encounter/enc-55"})))
F("found:many", "the found-in-review extension is given twice",
  m(lambda n: P(n, "dose"),
    add(["extension"], {"url": X_FOUND, "valueReference": {"reference": "Procedure/review-998"}})))
F("status:fixed", "status is preliminary, not final",
  m(lambda n: P(n, "adherence"), put(["status"], "preliminary")))
F("code:missing", "the problem type (code) is missing", m(lambda n: P(n, "dose"), pop("code")))
F("code:code", "code is outside the problem-type list",
  lambda n: P(n, "cost"))
F("code:system", "problem code 'adherence' is given under the pharmacist-action system",
  m(lambda n: P(n, "adherence"),
    put(["code"], {"coding": [{"system": cs("pharmacist-action"), "code": "adherence"}]})))
F("rule7", "rule 7: an interaction problem has no severity",
  lambda n: P(n, "interaction", severity=None))
F("rule7", "rule 7: a side-effect problem has no severity",
  lambda n: P(n, "side-effect", severity=None, detail=True))
F("patient:missing", "the patient is missing", m(lambda n: P(n, "monitoring"), pop("patient")))
F("identified:missing", "identifiedDateTime is missing",
  m(lambda n: P(n, "dose"), pop("identifiedDateTime")))
F("identified:type", "the time found is an identifiedPeriod, not an identifiedDateTime",
  m(lambda n: P(n, "adherence"), pop("identifiedDateTime"),
    put(["identifiedPeriod"], {"start": "2026-05-06T10:00:00+00:00"})))
F("author:missing", "the pharmacist (author) is missing",
  m(lambda n: P(n, "side-effect"), pop("author")))
F("author:type", "author refers to a Device, not a Practitioner",
  m(lambda n: P(n, "dose"), put(["author"], {"reference": "Device/pmr-system"})))
F("implicated:count", "no medicine is implicated",
  m(lambda n: P(n, "monitoring"), pop("implicated")))
F("implicated:count", "four medicines are implicated, more than 3",
  lambda n: P(n, "interaction", implicated=4))
F("implicated:type", "implicated refers to an Observation, not a medicine",
  m(lambda n: P(n, "dose"), put(["implicated", 0], {"reference": "Observation/inr-7"})))
F("rule8", "rule 8: an interaction problem implicates only one medicine",
  lambda n: P(n, "interaction", implicated=1))
F("mitigation:count", "no action taken (mitigation) is given",
  m(lambda n: P(n, "adherence"), pop("mitigation")))
F("mitigation:count", "three actions taken (mitigation) are given, more than 2",
  lambda n: P(n, "side-effect", actions=["advice-given", "prescriber-contacted", "referred-gp"]))
F("action:code", "mitigation.action has a code outside the pharmacist-action list",
  lambda n: P(n, "dose", actions=["stopped-medicine"]))
F("action:system", "action code 'referred-gp' is given under the review-outcome system",
  m(lambda n: P(n, "monitoring"),
    put(["mitigation", 0, "action"], {"coding": [{"system": cs("review-outcome"),
                                                  "code": "referred-gp"}]})))
F("rule9", "rule 9: mitigation.date is before identifiedDateTime",
  lambda n: P(n, "adherence", dates=["before"]))
F("rule9", "rule 9: the second mitigation.date is before identifiedDateTime",
  lambda n: P(n, "interaction", actions=["advice-given", "prescriber-contacted"],
              dates=["later", "before"]))
F("code:code", "problem code no-indication has been withdrawn from the problem-type list",
  lambda n: P(n, "no-indication"), minv=3)
F("code:code", "problem code no-indication has been withdrawn from the problem-type list",
  lambda n: P(n, "no-indication", severity="low", detail=True,
              dates=["later"]), minv=3)

# ------------------------------------------------------ conforming records


def conforming(v, count):
    out = []
    k = {"Procedure": 0, "Observation": 0, "DetectedIssue": 0}
    codes = list(lists(v)["problem-type"])
    miss_cycle = [0, 2, 0, 28, 1, 0, 5, 3, 0, 7, 14, 0]
    conf_cycle = [None, 1, 10, None, 5, 7, None, 3]
    kinds = ["Procedure", "Observation", "DetectedIssue"]
    i = 0
    while len(out) < count:
        kind = kinds[i % 3]
        i += 1
        j = k[kind]
        k[kind] += 1
        n = 500 + len(out)
        if kind == "Procedure":
            if j % 4 == 3:
                reason = ND_REASONS[(j // 4) % 3]
                claim = v < 3 and j % 8 == 3
                r = session(n, status="not-done", category=TYPES[j % 3], reason=reason,
                            outcome=None, mode=MODES[(j // 2) % 3], claim=claim,
                            note=j % 3 == 1, disp=j % 5 != 2)
                about = f"session not done ({reason}){', with claim' if claim else ''}"
            else:
                oc = OUTCOMES[j % 3]
                claim = j % 2 == 0
                r = session(n, category=TYPES[(j // 3) % 3], outcome=oc,
                            mode=MODES[(j // 2) % 3], claim=claim, note=j % 3 == 1,
                            disp=j % 5 != 2)
                about = (f"completed {TYPES[(j // 3) % 3]} session, {oc}, "
                         f"{MODES[(j // 2) % 3]}{', with claim' if claim else ''}"
                         f"{', with note' if j % 3 == 1 else ''}")
        elif kind == "Observation":
            missed = miss_cycle[j % len(miss_cycle)]
            conf = conf_cycle[j % len(conf_cycle)]
            reason = MISS_REASONS[(j // 2) % 5] if missed else None
            r = adherence(n, missed=missed, reason=reason, uses_aid=j % 2 == 1,
                          confidence=conf, performer=j % 3 != 0,
                          method=METHODS[j % 3] if v >= 2 else None, disp=j % 4 != 3, v=v)
            about = (f"adherence check, {missed} missed{' (' + reason + ')' if reason else ''}"
                     f"{', confidence ' + str(conf) if conf is not None else ''}")
        else:
            code = codes[j % len(codes)]
            needs = code in ("interaction", "side-effect")
            sev = SEVERITIES[j % 3] if (needs or j % 3 == 0) else None
            imp = (2 + j % 2) if code == "interaction" else 1 + j % 3
            nmit = 2 if j % 4 == 0 else 1
            acts = [ACTIONS[(j + q) % 4] for q in range(nmit)]
            dsel = [None, "later", "equal"]
            dates = [dsel[(j + q) % 3] for q in range(nmit)]
            r = problem(n, code, severity=sev, implicated=imp, actions=acts, dates=dates,
                        detail=j % 2 == 1, disp=j % 5 != 4)
            about = (f"{code} problem, {imp} medicine(s), {nmit} action(s)"
                     f"{', severity ' + sev if sev else ''}")
        out.append((about, r))
    return out


# ------------------------------------------------------------------- build


def judge(r, v):
    return CHECK[r["resourceType"]](r, v)


def build(v):
    faults = [f for f in FAULTS if f[0] <= v <= f[1]]
    nconf = round(len(faults) * 1.5)
    cases = []
    for about, r in conforming(v, nconf):
        cases.append({"about": about, "conforms": True, "why": "", "resource": r})
    for idx, (_, _, tag, why, about, b) in enumerate(faults):
        r = b(100 + idx)
        cases.append({"about": about, "conforms": False, "why": why, "resource": r,
                      "_tag": tag})
    random.Random(1000 + v).shuffle(cases)
    out = []
    for i, c in enumerate(cases, 1):
        r = c["resource"]
        fhir_valid(r)
        got = judge(r, v)
        if c["conforms"]:
            assert got == [], (c["about"], got)
        else:
            assert got == [c["_tag"]], (c["about"], c["_tag"], got)
        change = False
        if v > 1:
            change = (judge(r, v - 1) == []) != c["conforms"]
        out.append({"id": f"r{i:02d}", "about": c["about"], "change": change,
                    "conforms": c["conforms"], "why": c["why"], "resource": r})
    return out


def coverage(cases, v):
    """Every code of every list appears in a conforming record."""
    seen = set()

    def walk(x):
        if isinstance(x, dict):
            if "system" in x and "code" in x:
                seen.add((x["system"], x["code"]))
            for k, val in x.items():
                if k == "valueCode":
                    seen.add((cs("consultation-mode"), val))
                walk(val)
        elif isinstance(x, list):
            for y in x:
                walk(y)
    for c in cases:
        if c["conforms"]:
            walk(c["resource"])
    missing = [(s, c) for s, codes in lists(v).items() for c in codes
               if (cs(s), c) not in seen]
    assert not missing, missing
    tags = {}
    for c in cases:
        tags[c["resource"]["resourceType"]] = tags.get(c["resource"]["resourceType"], 0) + 1
    return tags


def verify(path, v):
    data = json.load(open(path))
    ids = [c["id"] for c in data]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for c in data:
        assert set(c) == {"id", "about", "change", "conforms", "why", "resource"}
        r = c["resource"]
        assert r.get("resourceType") and r.get("id")
        prof = r["meta"]["profile"]
        assert len(prof) == 1 and prof[0].startswith(BASE + "/StructureDefinition/")
        assert bool(c["why"]) != c["conforms"]
    n = len(data)
    nc = sum(c["conforms"] for c in data)
    nch = sum(c["change"] for c in data)
    if v > 1:
        assert nch >= 10, nch
    assert n >= 40
    return n, nc, nch


def main():
    v = VERSION
    cases = build(v)
    kinds = coverage(cases, v)
    path = os.path.join(HERE, "cases.json")
    with open(path, "w") as fh:
        json.dump(cases, fh, indent=1)
        fh.write("\n")
    n, nc, nch = verify(path, v)
    print(f"v{v}: {n} records, {nc} conform ({nc / n:.0%}), {nch} change; per kind {kinds}")


if __name__ == "__main__":
    main()
