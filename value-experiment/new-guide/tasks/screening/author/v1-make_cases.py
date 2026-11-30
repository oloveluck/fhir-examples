#!/usr/bin/env python3
"""Generate cases.json for one version of the school vision and hearing screening brief.

The version (1, 2 or 3) is taken from the name of the directory this script is in.
The script holds a reference reading of the briefs (check_*), uses it to confirm that
every record's verdict is what the case says, that each faulty record breaks exactly one
requirement, and to compute "change" (the verdict under the version before differs).
Run:  python3 make_cases.py
"""
import copy
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V = int(os.path.basename(HERE).lstrip("v"))

BASE = "http://example.org/fhir/screening"


def sd(i):
    return f"{BASE}/StructureDefinition/{i}"


def csu(i):
    return f"{BASE}/CodeSystem/{i}"


P_SESSION = sd("screening-session")
P_VISION = sd("vision-screening-reading")
P_HEARING = sd("hearing-screening-reading")
EXT_YEAR = sd("school-year-group")
EXT_SPECS = sd("spectacles-worn")
SID = f"{BASE}/sid/session-number"

SCT = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"

CS_TYPE = csu("screening-type")
CS_REASON = csu("not-screened-reason")
CS_OUTCOME = csu("screening-outcome")
CS_FREQ = csu("sweep-frequency")
CS_EAR = csu("ear")
CS_CHART = csu("acuity-chart")

TYPE_CODES = ["vision-and-hearing", "vision", "hearing"]
REASON_CODES = ["absent", "declined", "unable-to-cooperate", "under-specialist-care"]
OUTCOME_CODES = ["pass", "refer", "rescreen"]
FREQ_CODES = ["500", "1000", "2000", "4000"]
EAR_CODES = ["right", "left"]


def chart_codes(v):
    if v < 3:
        return ["crowded-logmar", "single-logmar", "snellen"]
    return ["crowded-logmar", "single-logmar", "kay-pictures", "lea-symbols"]


SESSION_CAT = "103693007"
VISION_CODE = "363983007"
RIGHT_EYE = "386708005"
LEFT_EYE = "386709002"
HEARING_CODE = "28615-3"
LOGMAR = "{logMAR}"


# ---------------------------------------------------------------- reference reading

def coded(cc, system, codes):
    """G2: exactly one coding, with this system and one of these codes."""
    if not isinstance(cc, dict):
        return False
    cod = cc.get("coding")
    if not isinstance(cod, list) or len(cod) != 1:
        return False
    return cod[0].get("system") == system and cod[0].get("code") in codes


def ref_ok(ref, typ):
    """G3: reference text of the form <typ>/<id>."""
    if not isinstance(ref, dict):
        return False
    s = ref.get("reference")
    return isinstance(s, str) and s.startswith(typ + "/") and len(s) > len(typ) + 1


def profile_ok(r, url):
    return r.get("meta", {}).get("profile") == [url]


def check_session(r, v):
    f = []
    if not profile_ok(r, P_SESSION):
        f.append("profile")
    yg = [e for e in r.get("extension", []) if e.get("url") == EXT_YEAR]
    if len(yg) != 1:
        f.append("year group count")
    elif "valueInteger" not in yg[0]:
        f.append("year group type")
    elif not 0 <= yg[0]["valueInteger"] <= 13:
        f.append("rule 3")
    ids = r.get("identifier", [])
    if len(ids) != 1:
        f.append("identifier count")
    else:
        if ids[0].get("system") != SID:
            f.append("identifier system")
        if not ids[0].get("value"):
            f.append("identifier value")
    if r.get("status") not in ("completed", "not-done"):
        f.append("status")
    sr = r.get("statusReason")
    if sr is not None and not coded(sr, CS_REASON, REASON_CODES):
        f.append("statusReason code")
    if (r.get("status") == "not-done") != (sr is not None):
        f.append("rule 1")
    if not coded(r.get("category"), SCT, [SESSION_CAT]):
        f.append("category")
    if not coded(r.get("code"), CS_TYPE, TYPE_CODES):
        f.append("code")
    if not ref_ok(r.get("subject"), "Patient"):
        f.append("subject")
    pp = r.get("performedPeriod")
    if pp is None:
        f.append("performedPeriod")
    elif "start" not in pp or "end" not in pp:
        f.append("performedPeriod start/end")
    elif pp["start"][:10] != pp["end"][:10]:
        f.append("rule 2")
    perf = r.get("performer", [])
    if len(perf) != 1:
        f.append("performer count")
    elif not ref_ok(perf[0].get("actor"), "Practitioner"):
        f.append("performer actor")
    if "location" in r and not ref_ok(r["location"], "Location"):
        f.append("location")
    return f


def check_obs_common(r, v, f):
    if not ref_ok(r.get("subject"), "Patient"):
        f.append("subject")
    po = r.get("partOf", [])
    if len(po) != 1:
        f.append("partOf count")
    elif not ref_ok(po[0], "Procedure"):
        f.append("partOf type")
    if "effectiveDateTime" not in r:
        f.append("effectiveDateTime")
    perf = r.get("performer", [])
    if len(perf) > 1:
        f.append("performer count")
    elif perf and not ref_ok(perf[0], "Practitioner"):
        f.append("performer type")
    cat = r.get("category", [])
    if len(cat) != 1:
        f.append("category count")
    elif not coded(cat[0], OBSCAT, ["exam"]):
        f.append("category value")
    if "valueCodeableConcept" not in r:
        f.append("value")
    elif not coded(r["valueCodeableConcept"], CS_OUTCOME, OUTCOME_CODES):
        f.append("value code")


def outcome(r):
    try:
        c = r["valueCodeableConcept"]["coding"][0]
        return c["code"] if c.get("system") == CS_OUTCOME else None
    except (KeyError, IndexError, TypeError):
        return None


def check_vision(r, v):
    f = []
    if not profile_ok(r, P_VISION):
        f.append("profile")
    if r.get("status") != "final":
        f.append("status")
    if not coded(r.get("code"), SCT, [VISION_CODE]):
        f.append("code")
    check_obs_common(r, v, f)
    if "method" in r and not coded(r["method"], CS_CHART, chart_codes(v)):
        f.append("method")
    eyes = {"R": [], "L": []}
    for c in r.get("component", []):
        if coded(c.get("code"), SCT, [RIGHT_EYE]):
            eyes["R"].append(c)
        elif coded(c.get("code"), SCT, [LEFT_EYE]):
            eyes["L"].append(c)
        else:
            f.append("component other")
    values = []
    for k in "RL":
        if len(eyes[k]) != 1:
            f.append(f"component {k} count")
        for c in eyes[k]:
            q = c.get("valueQuantity")
            if q is None:
                f.append("component value")
                continue
            if q.get("system") != UCUM or q.get("code") != LOGMAR:
                f.append("component unit")
            if "value" not in q:
                f.append("component value number")
                continue
            values.append(q["value"])
            if not -0.3 <= q["value"] <= 1.0:
                f.append("rule 4")
    if outcome(r) == "pass" and any(x > 0.2 for x in values):
        f.append("rule 5")
    if v >= 2:
        sp = [e for e in r.get("extension", []) if e.get("url") == EXT_SPECS]
        if len(sp) != 1:
            f.append("spectacles count")
        elif "valueBoolean" not in sp[0]:
            f.append("spectacles type")
    if v >= 3 and outcome(r) == "refer" and "method" not in r:
        f.append("rule 7")
    return f


def check_hearing(r, v):
    f = []
    if not profile_ok(r, P_HEARING):
        f.append("profile")
    if r.get("status") not in ("final", "amended"):
        f.append("status")
    if not coded(r.get("code"), LOINC, [HEARING_CODE]):
        f.append("code")
    check_obs_common(r, v, f)
    if "bodySite" not in r:
        f.append("bodySite")
    elif not coded(r["bodySite"], CS_EAR, EAR_CODES):
        f.append("bodySite code")
    by = {c: [] for c in FREQ_CODES}
    for c in r.get("component", []):
        hit = [k for k in FREQ_CODES if coded(c.get("code"), CS_FREQ, [k])]
        if hit:
            by[hit[0]].append(c)
        else:
            f.append("component other")
    for k in ("1000", "2000", "4000"):
        if len(by[k]) != 1:
            f.append(f"component {k} count")
    if len(by["500"]) > 1:
        f.append("component 500 count")
    heard = []
    for k in FREQ_CODES:
        for c in by[k]:
            if "valueBoolean" not in c:
                f.append("component value")
            else:
                heard.append(c["valueBoolean"])
    if (outcome(r) == "pass") != all(heard):
        f.append("rule 6")
    if len(r.get("note", [])) > 1:
        f.append("note count")
    return f


CHECK = {"session": check_session, "vision": check_vision, "hearing": check_hearing}

# ---------------------------------------------------------------- builders

_n = [0]


def nxt():
    _n[0] += 1
    return _n[0]


def cc(system, code):
    return {"coding": [{"system": system, "code": code}]}


def session(status="completed", code="vision-and-hearing", reason=None, year=3,
            location=True, day="2026-03-10", start="09:00", end="09:25", nurse=1):
    n = nxt()
    r = {"resourceType": "Procedure", "id": f"session-{n:03d}",
         "meta": {"profile": [P_SESSION]},
         "extension": [{"url": EXT_YEAR, "valueInteger": year}],
         "identifier": [{"system": SID, "value": f"S-2026-{n:04d}"}],
         "status": status}
    if reason:
        r["statusReason"] = cc(CS_REASON, reason)
    r["category"] = cc(SCT, SESSION_CAT)
    r["code"] = cc(CS_TYPE, code)
    r["subject"] = {"reference": f"Patient/pupil-{n:03d}"}
    r["performedPeriod"] = {"start": f"{day}T{start}:00+00:00", "end": f"{day}T{end}:00+00:00"}
    r["performer"] = [{"actor": {"reference": f"Practitioner/nurse-{nurse}"}}]
    if location:
        r["location"] = {"reference": "Location/school-1"}
    return r


def eye(code, value):
    return {"code": cc(SCT, code),
            "valueQuantity": {"value": value, "unit": "logMAR", "system": UCUM, "code": LOGMAR}}


def vision(right=0.1, left=0.0, out="pass", method="crowded-logmar", performer=True,
           specs=False, day="2026-03-10", time="09:05"):
    n = nxt()
    r = {"resourceType": "Observation", "id": f"vision-{n:03d}",
         "meta": {"profile": [P_VISION]}}
    if V >= 2 and specs is not None:
        r["extension"] = [{"url": EXT_SPECS, "valueBoolean": specs}]
    r["partOf"] = [{"reference": f"Procedure/session-{n:03d}"}]
    r["status"] = "final"
    r["category"] = [cc(OBSCAT, "exam")]
    r["code"] = cc(SCT, VISION_CODE)
    r["subject"] = {"reference": f"Patient/pupil-{n:03d}"}
    r["effectiveDateTime"] = f"{day}T{time}:00+00:00"
    if performer:
        r["performer"] = [{"reference": "Practitioner/nurse-1"}]
    r["valueCodeableConcept"] = cc(CS_OUTCOME, out)
    if method:
        r["method"] = cc(CS_CHART, method)
    r["component"] = [eye(RIGHT_EYE, right), eye(LEFT_EYE, left)]
    return r


def tone(code, heard):
    return {"code": cc(CS_FREQ, code), "valueBoolean": heard}


def hearing(ear="right", tones=None, out=None, status="final", performer=True, note=None,
            day="2026-03-10", time="09:15"):
    n = nxt()
    if tones is None:
        tones = {"1000": True, "2000": True, "4000": True}
    if out is None:
        out = "pass" if all(tones.values()) else "refer"
    r = {"resourceType": "Observation", "id": f"hearing-{n:03d}",
         "meta": {"profile": [P_HEARING]},
         "partOf": [{"reference": f"Procedure/session-{n:03d}"}],
         "status": status,
         "category": [cc(OBSCAT, "exam")],
         "code": cc(LOINC, HEARING_CODE),
         "subject": {"reference": f"Patient/pupil-{n:03d}"},
         "effectiveDateTime": f"{day}T{time}:00+00:00"}
    if performer:
        r["performer"] = [{"reference": "Practitioner/nurse-2"}]
    r["valueCodeableConcept"] = cc(CS_OUTCOME, out)
    r["bodySite"] = cc(CS_EAR, ear)
    r["component"] = [tone(k, tones[k]) for k in FREQ_CODES if k in tones]
    if note:
        r["note"] = [{"text": note}]
    return r


def mut(res, fn):
    r = copy.deepcopy(res)
    fn(r)
    return r


def setk(**kw):
    def f(r):
        r.update(kw)
    return f


def delk(*keys):
    def f(r):
        for k in keys:
            r.pop(k)
    return f


# ---------------------------------------------------------------- cases

cases = []


def ok(kind, about, res):
    cases.append({"kind": kind, "about": about, "why": "", "resource": res})


def bad(kind, about, why, res):
    cases.append({"kind": kind, "about": about, "why": why, "resource": res})


# ---- sessions that conform
ok("session", "session: vision and hearing, reception pupil (year 0)", session(year=0))
ok("session", "session: vision only, year 13, no location", session(code="vision", year=13, location=False))
ok("session", "session: hearing only, year 6", session(code="hearing", year=6, nurse=2))
for i, rc in enumerate(REASON_CODES):
    ok("session", f"session not done: reason {rc}",
       session(status="not-done", reason=rc, code=TYPE_CODES[i % 3], year=1 + i,
               location=(i % 2 == 0)))

# ---- session faults
S = session(year=2)
bad("session", "session: identifier missing", "the session number (identifier) is required",
    mut(S, delk("identifier")))
bad("session", "session: two identifiers", "exactly one identifier is allowed",
    mut(S, lambda r: r["identifier"].append({"system": SID, "value": "S-2026-9999"})))
bad("session", "session: identifier system changed",
    "the identifier system is fixed to " + SID,
    mut(S, lambda r: r["identifier"][0].update(system=f"{BASE}/sid/booking-number")))
bad("session", "session: identifier without value", "the identifier value is required",
    mut(S, lambda r: r["identifier"][0].pop("value")))
bad("session", "session: year group extension missing", "the school-year-group extension is required",
    mut(S, delk("extension")))
bad("session", "session: year group given twice", "the school-year-group extension may be given only once",
    mut(S, lambda r: r["extension"].append({"url": EXT_YEAR, "valueInteger": 3})))
bad("session", "session: year group as a string", "school-year-group takes valueInteger, not valueString",
    mut(S, setk(extension=[{"url": EXT_YEAR, "valueString": "Year 2"}])))
bad("session", "session: year group 14", "rule 3: the year group is 0 to 13",
    mut(S, setk(extension=[{"url": EXT_YEAR, "valueInteger": 14}])))
bad("session", "session: year group -1", "rule 3: the year group is 0 to 13",
    mut(S, setk(extension=[{"url": EXT_YEAR, "valueInteger": -1}])))
bad("session", "session: status in-progress", "status is completed or not-done",
    mut(S, setk(status="in-progress")))
bad("session", "session: reason outside list", "statusReason takes only codes of not-screened-reason",
    mut(S, setk(status="not-done", statusReason=cc(CS_REASON, "school-trip"))))
bad("session", "session: reason code under another system",
    "statusReason takes only codes of not-screened-reason (system " + CS_REASON + ")",
    mut(S, setk(status="not-done", statusReason=cc(CS_TYPE, "absent"))))
bad("session", "session: category missing", "category is required", mut(S, delk("category")))
bad("session", "session: category changed", "category is fixed to SNOMED CT 103693007",
    mut(S, setk(category=cc(SCT, "387713003"))))
bad("session", "session: code missing", "code (what was screened) is required", mut(S, delk("code")))
bad("session", "session: code outside list", "code takes only codes of screening-type",
    mut(S, setk(code=cc(CS_TYPE, "dental"))))
bad("session", "session: code under another system",
    "code takes only codes of screening-type (system " + CS_TYPE + ")",
    mut(S, setk(code=cc(CS_REASON, "vision"))))
bad("session", "session: code with two codings", "G2: a coded item holds exactly one coding",
    mut(S, setk(code={"coding": [{"system": CS_TYPE, "code": "vision"},
                                 {"system": CS_TYPE, "code": "hearing"}]})))
bad("session", "session: subject is a Group", "subject refers to a Patient",
    mut(S, setk(subject={"reference": "Group/class-2b"})))
bad("session", "session: subject without reference text", "G3: a reference gives its reference text",
    mut(S, setk(subject={"display": "A. Pupil"})))
bad("session", "session: performedPeriod missing", "performedPeriod is required",
    mut(S, delk("performedPeriod")))
bad("session", "session: performedDateTime instead of Period", "performed is given as performedPeriod",
    mut(S, lambda r: (r.pop("performedPeriod"), r.update(performedDateTime="2026-03-10T09:00:00+00:00"))))
bad("session", "session: period without end", "performedPeriod.end is required",
    mut(S, lambda r: r["performedPeriod"].pop("end")))
bad("session", "session: period without start", "performedPeriod.start is required",
    mut(S, lambda r: r["performedPeriod"].pop("start")))
bad("session", "session: performer missing", "performer (the nurse) is required", mut(S, delk("performer")))
bad("session", "session: two performers", "exactly one performer is allowed",
    mut(S, lambda r: r["performer"].append({"actor": {"reference": "Practitioner/nurse-2"}})))
bad("session", "session: performer is an Organization", "performer.actor refers to a Practitioner",
    mut(S, setk(performer=[{"actor": {"reference": "Organization/school-nursing"}}])))
bad("session", "session: location without reference text", "G3: a reference gives its reference text",
    mut(S, setk(location={"display": "Hill Street Primary"})))
bad("session", "session: not done without reason", "rule 1: a session not done gives statusReason",
    mut(S, setk(status="not-done")))
bad("session", "session: completed with a reason", "rule 1: a completed session gives no statusReason",
    mut(S, setk(statusReason=cc(CS_REASON, "absent"))))
bad("session", "session: ends on another day", "rule 2: start and end fall on the same date",
    mut(S, setk(performedPeriod={"start": "2026-03-10T15:30:00+00:00", "end": "2026-03-11T09:10:00+00:00"})))

# ---- vision readings that conform
charts = chart_codes(V)
ok("vision", "vision: pass, both eyes 0.2 (boundary)", vision(0.2, 0.2, "pass", charts[0]))
ok("vision", "vision: pass, -0.3 (lower bound), no method, no performer",
   vision(-0.3, 0.0, "pass", None, performer=False))
ok("vision", "vision: refer, right eye 1.0 (upper bound)", vision(1.0, 0.1, "refer", charts[1]))
ok("vision", "vision: rescreen with good values", vision(0.1, 0.1, "rescreen", charts[-1], specs=True))
ok("vision", "vision: refer, left eye 0.4", vision(0.0, 0.4, "refer", charts[2 % len(charts)]))
if V < 3:
    ok("vision", "vision: rescreen, no method", vision(0.3, 0.3, "rescreen", None, specs=True))
for c in charts:
    ok("vision", f"vision: chart {c}", vision(0.1, 0.2, "pass", c, specs=(c == charts[0])))

# ---- vision faults
VB = vision(0.1, 0.0, "pass", "crowded-logmar")
bad("vision", "vision: status preliminary", "status is fixed to final", mut(VB, setk(status="preliminary")))
bad("vision", "vision: category missing", "category is required", mut(VB, delk("category")))
bad("vision", "vision: two categories", "exactly one category is allowed",
    mut(VB, lambda r: r["category"].append(cc(OBSCAT, "survey"))))
bad("vision", "vision: category survey", "category is fixed to exam",
    mut(VB, setk(category=[cc(OBSCAT, "survey")])))
bad("vision", "vision: code changed", "code is fixed to SNOMED CT 363983007",
    mut(VB, setk(code=cc(SCT, "16310003"))))
bad("vision", "vision: code under LOINC", "code is fixed to SNOMED CT 363983007 (system http://snomed.info/sct)",
    mut(VB, setk(code=cc(LOINC, VISION_CODE))))
bad("vision", "vision: subject missing", "subject is required", mut(VB, delk("subject")))
bad("vision", "vision: subject is a Group", "subject refers to a Patient",
    mut(VB, setk(subject={"reference": "Group/class-2b"})))
bad("vision", "vision: partOf missing", "partOf (the session) is required", mut(VB, delk("partOf")))
bad("vision", "vision: partOf twice", "exactly one partOf is allowed",
    mut(VB, lambda r: r["partOf"].append({"reference": "Procedure/session-900"})))
bad("vision", "vision: partOf an Immunization", "partOf refers to a Procedure",
    mut(VB, setk(partOf=[{"reference": "Immunization/imm-1"}])))
bad("vision", "vision: effective missing", "effectiveDateTime is required", mut(VB, delk("effectiveDateTime")))
bad("vision", "vision: effectivePeriod", "effective is given as effectiveDateTime",
    mut(VB, lambda r: (r.pop("effectiveDateTime"),
                       r.update(effectivePeriod={"start": "2026-03-10T09:05:00+00:00",
                                                 "end": "2026-03-10T09:10:00+00:00"}))))
bad("vision", "vision: two performers", "at most one performer is allowed",
    mut(VB, lambda r: r["performer"].append({"reference": "Practitioner/nurse-2"})))
bad("vision", "vision: performer an Organization", "performer refers to a Practitioner",
    mut(VB, setk(performer=[{"reference": "Organization/school-nursing"}])))
bad("vision", "vision: method outside list", "method takes only codes of acuity-chart",
    mut(VB, setk(method=cc(CS_CHART, "ishihara"))))
bad("vision", "vision: method under another system",
    "method takes only codes of acuity-chart (system " + CS_CHART + ")",
    mut(VB, setk(method=cc(CS_TYPE, "crowded-logmar"))))
bad("vision", "vision: outcome missing", "valueCodeableConcept (outcome) is required",
    mut(VB, delk("valueCodeableConcept")))
bad("vision", "vision: outcome as string", "the outcome is valueCodeableConcept, not valueString",
    mut(VB, lambda r: (r.pop("valueCodeableConcept"), r.update(valueString="pass"))))
bad("vision", "vision: outcome outside list", "the outcome takes only codes of screening-outcome",
    mut(VB, setk(valueCodeableConcept=cc(CS_OUTCOME, "fail"))))
bad("vision", "vision: outcome under another system",
    "the outcome takes only codes of screening-outcome (system " + CS_OUTCOME + ")",
    mut(VB, setk(valueCodeableConcept=cc(CS_CHART, "pass"))))
bad("vision", "vision: right eye missing", "the right-eye component is required",
    mut(VB, lambda r: r["component"].pop(0)))
bad("vision", "vision: left eye missing", "the left-eye component is required",
    mut(VB, lambda r: r["component"].pop(1)))
bad("vision", "vision: right eye twice", "the right-eye component may be given only once",
    mut(VB, lambda r: r["component"].append(eye(RIGHT_EYE, 0.1))))
bad("vision", "vision: extra component", "no component other than right eye and left eye is allowed",
    mut(VB, lambda r: r["component"].append(eye("260246004", 0.1))))
bad("vision", "vision: eye value as string", "an eye component takes valueQuantity, not valueString",
    mut(VB, lambda r: r["component"][0].update(valueString="6/9") or r["component"][0].pop("valueQuantity")))
bad("vision", "vision: eye without value", "an eye component's valueQuantity is required",
    mut(VB, lambda r: r["component"][1].pop("valueQuantity")))
bad("vision", "vision: eye quantity without number", "the valueQuantity value is required",
    mut(VB, lambda r: r["component"][1]["valueQuantity"].pop("value")))
bad("vision", "vision: unit changed", "the unit is fixed to UCUM {logMAR}",
    mut(VB, lambda r: r["component"][0]["valueQuantity"].update(code="{decimal}", unit="decimal")))
bad("vision", "vision: value 1.3", "rule 4: an eye value is -0.3 to 1.0",
    mut(vision(0.1, 1.3, "refer", "single-logmar"), lambda r: None))
bad("vision", "vision: value -0.4", "rule 4: an eye value is -0.3 to 1.0",
    mut(VB, lambda r: r["component"][0]["valueQuantity"].update(value=-0.4)))
bad("vision", "vision: pass with right eye 0.3", "rule 5: a pass needs both eyes at 0.2 or better",
    mut(VB, lambda r: r["component"][0]["valueQuantity"].update(value=0.3)))

if V >= 2:
    variants = [(0.1, 0.0, "pass", "crowded-logmar"), (0.5, 0.2, "refer", "single-logmar"),
                (0.0, 0.0, "rescreen", None), (0.2, 0.1, "pass", None),
                (0.7, 0.6, "refer", "crowded-logmar"), (-0.1, 0.0, "pass", "single-logmar"),
                (0.3, 0.1, "rescreen", "crowded-logmar"), (0.9, 1.0, "refer", "single-logmar")]
    for rv, lv, o, m in variants:
        bad("vision", f"vision: no spectacles-worn ({o})", "spectacles-worn is required",
            vision(rv, lv, o, m, specs=None))
    bad("vision", "vision: spectacles-worn as string", "spectacles-worn takes valueBoolean, not valueString",
        mut(VB, setk(extension=[{"url": EXT_SPECS, "valueString": "yes"}])))
    bad("vision", "vision: spectacles-worn twice", "spectacles-worn may be given only once",
        mut(VB, lambda r: r["extension"].append({"url": EXT_SPECS, "valueBoolean": True})))
    ok("vision", "vision: spectacles worn, refer", vision(0.4, 0.3, "refer", "crowded-logmar", specs=True))

if V >= 3:
    for i, (rv, lv, o) in enumerate([(0.1, 0.1, "pass"), (0.6, 0.2, "refer"), (0.0, 0.3, "rescreen")]):
        bad("vision", f"vision: withdrawn chart snellen ({o})",
            "method takes only codes of acuity-chart; snellen is withdrawn",
            vision(rv, lv, o, "snellen", specs=bool(i % 2)))
    for rv, lv in [(0.5, 0.1), (0.3, 0.3), (1.0, 0.8)]:
        bad("vision", "vision: refer without method", "rule 7: a refer outcome gives method",
            vision(rv, lv, "refer", None, specs=(rv > 0.4)))
    for c, (rv, lv, o) in [("kay-pictures", (0.0, 0.1, "pass")), ("kay-pictures", (0.5, 0.4, "refer")),
                           ("lea-symbols", (0.2, 0.0, "pass")), ("lea-symbols", (0.3, 0.2, "rescreen"))]:
        ok("vision", f"vision: new chart {c} ({o})", vision(rv, lv, o, c, specs=(o != "pass")))
    ok("vision", "vision: rescreen without method", vision(0.3, 0.3, "rescreen", None, specs=True))
    ok("vision", "vision: pass without method", vision(0.0, 0.1, "pass", None))

# ---- hearing readings that conform
ok("hearing", "hearing: right ear pass, 3 tones", hearing("right"))
ok("hearing", "hearing: left ear pass, 4 tones, note",
   hearing("left", {"500": True, "1000": True, "2000": True, "4000": True},
           note="Quiet room, pupil settled."))
ok("hearing", "hearing: refer, 4000 Hz not heard", hearing("right", {"1000": True, "2000": True, "4000": False}))
ok("hearing", "hearing: rescreen, 500 Hz not heard (congested)",
   hearing("left", {"500": False, "1000": True, "2000": True, "4000": True}, out="rescreen",
           note="Pupil has a cold."))
ok("hearing", "hearing: amended, no performer", hearing("left", status="amended", performer=False))
ok("hearing", "hearing: refer, nothing heard",
   hearing("right", {"500": False, "1000": False, "2000": False, "4000": False}, status="amended"))

# ---- hearing faults
HB = hearing("right", {"500": True, "1000": True, "2000": True, "4000": True})
bad("hearing", "hearing: status preliminary", "status is final or amended", mut(HB, setk(status="preliminary")))
bad("hearing", "hearing: category missing", "category is required", mut(HB, delk("category")))
bad("hearing", "hearing: two categories", "exactly one category is allowed",
    mut(HB, lambda r: r["category"].append(cc(OBSCAT, "exam"))))
bad("hearing", "hearing: category survey", "category is fixed to exam",
    mut(HB, setk(category=[cc(OBSCAT, "survey")])))
bad("hearing", "hearing: code changed", "code is fixed to LOINC 28615-3",
    mut(HB, setk(code=cc(LOINC, "28616-1"))))
bad("hearing", "hearing: subject is a Group", "subject refers to a Patient",
    mut(HB, setk(subject={"reference": "Group/class-2b"})))
bad("hearing", "hearing: subject missing", "subject is required", mut(HB, delk("subject")))
bad("hearing", "hearing: partOf missing", "partOf (the session) is required", mut(HB, delk("partOf")))
bad("hearing", "hearing: partOf an ImagingStudy", "partOf refers to a Procedure",
    mut(HB, setk(partOf=[{"reference": "ImagingStudy/img-1"}])))
bad("hearing", "hearing: effective missing", "effectiveDateTime is required", mut(HB, delk("effectiveDateTime")))
bad("hearing", "hearing: effectivePeriod", "effective is given as effectiveDateTime",
    mut(HB, lambda r: (r.pop("effectiveDateTime"),
                       r.update(effectivePeriod={"start": "2026-03-10T09:15:00+00:00"}))))
bad("hearing", "hearing: performer an Organization", "performer refers to a Practitioner",
    mut(HB, setk(performer=[{"reference": "Organization/school-nursing"}])))
bad("hearing", "hearing: two performers", "at most one performer is allowed",
    mut(HB, lambda r: r["performer"].append({"reference": "Practitioner/nurse-1"})))
bad("hearing", "hearing: bodySite missing", "bodySite (the ear) is required", mut(HB, delk("bodySite")))
bad("hearing", "hearing: ear outside list", "bodySite takes only codes of ear",
    mut(HB, setk(bodySite=cc(CS_EAR, "both"))))
bad("hearing", "hearing: ear under another system", "bodySite takes only codes of ear (system " + CS_EAR + ")",
    mut(HB, setk(bodySite=cc(CS_TYPE, "right"))))
bad("hearing", "hearing: ear with two codings", "G2: a coded item holds exactly one coding",
    mut(HB, setk(bodySite={"coding": [{"system": CS_EAR, "code": "right"},
                                      {"system": SCT, "code": "25577004"}]})))
HN = hearing("left", {"1000": True, "2000": False, "4000": True}, out="refer")
bad("hearing", "hearing: outcome missing", "valueCodeableConcept (outcome) is required",
    mut(HN, delk("valueCodeableConcept")))
bad("hearing", "hearing: outcome as string", "the outcome is valueCodeableConcept, not valueString",
    mut(HN, lambda r: (r.pop("valueCodeableConcept"), r.update(valueString="pass"))))
bad("hearing", "hearing: outcome outside list", "the outcome takes only codes of screening-outcome",
    mut(HN, setk(valueCodeableConcept=cc(CS_OUTCOME, "normal"))))
bad("hearing", "hearing: outcome under another system",
    "the outcome takes only codes of screening-outcome (system " + CS_OUTCOME + ")",
    mut(HN, setk(valueCodeableConcept=cc(CS_EAR, "pass"))))
for k in ("1000", "2000", "4000"):
    bad("hearing", f"hearing: {k} Hz tone missing", f"the {k} Hz component is required",
        mut(HB, lambda r, k=k: r.update(component=[c for c in r["component"]
                                                   if c["code"]["coding"][0]["code"] != k])))
bad("hearing", "hearing: 500 Hz twice", "the 500 Hz component may be given only once",
    mut(HB, lambda r: r["component"].append(tone("500", True))))
bad("hearing", "hearing: 8000 Hz tone", "component codes are only those of sweep-frequency",
    mut(HB, lambda r: r["component"].append(tone("8000", True))))
bad("hearing", "hearing: tone code under another system",
    "component codes are only those of sweep-frequency (system " + CS_FREQ + ")",
    mut(HB, lambda r: r["component"][0]["code"]["coding"][0].update(system=CS_EAR)))
bad("hearing", "hearing: tone as string", "a tone component takes valueBoolean, not valueString",
    mut(HB, lambda r: (r["component"][1].pop("valueBoolean"), r["component"][1].update(valueString="heard"))))
bad("hearing", "hearing: tone without value", "a tone component's valueBoolean is required",
    mut(HB, lambda r: r["component"][2].pop("valueBoolean")))
bad("hearing", "hearing: two notes", "at most one note is allowed",
    mut(HB, setk(note=[{"text": "Noisy hall."}, {"text": "Moved to library."}])))
bad("hearing", "hearing: pass with a tone not heard", "rule 6: pass exactly when every tone is heard",
    mut(HB, lambda r: r["component"][3].update(valueBoolean=False)))
bad("hearing", "hearing: refer with every tone heard", "rule 6: pass exactly when every tone is heard",
    mut(HB, setk(valueCodeableConcept=cc(CS_OUTCOME, "refer"))))
bad("hearing", "hearing: rescreen with every tone heard", "rule 6: pass exactly when every tone is heard",
    mut(hearing("left", out="rescreen"), lambda r: None))

# ---- more conforming records, to bring the share of conforming records to about 3/5
rng = random.Random(20260310 + V)
n_bad = sum(1 for c in cases if c["why"])
n_ok = sum(1 for c in cases if not c["why"])
want_ok = round(n_bad * 1.5)
k = 0
while n_ok < want_ok:
    kind = ("session", "vision", "hearing")[k % 3]
    day = f"2026-{rng.choice(['01', '02', '03', '05', '06', '09', '10', '11'])}-{rng.randint(1, 28):02d}"
    if kind == "session":
        st = "not-done" if rng.random() < 0.3 else "completed"
        r = session(status=st, reason=rng.choice(REASON_CODES) if st == "not-done" else None,
                    code=rng.choice(TYPE_CODES), year=rng.randint(0, 13), location=rng.random() < 0.6,
                    day=day, start=f"{rng.randint(8, 13):02d}:{rng.choice(['00', '15', '30'])}",
                    end=f"{rng.randint(14, 16):02d}:{rng.choice(['05', '20', '45'])}", nurse=rng.randint(1, 3))
        about = f"session: {st}, {r['code']['coding'][0]['code']}"
    elif kind == "vision":
        rv, lv = (round(rng.choice([-0.1, 0.0, 0.1, 0.2, 0.3, 0.5, 0.8]), 1) for _ in range(2))
        o = "pass" if max(rv, lv) <= 0.2 and rng.random() < 0.8 else rng.choice(["refer", "rescreen"])
        m = rng.choice(charts + [None])
        if V >= 3 and o == "refer" and m is None:
            m = charts[0]
        r = vision(rv, lv, o, m, performer=rng.random() < 0.7, specs=rng.random() < 0.3, day=day)
        about = f"vision: {o}, chart {m or 'not given'}"
    else:
        tones = {f: (rng.random() < 0.85) for f in ("1000", "2000", "4000")}
        if rng.random() < 0.5:
            tones["500"] = rng.random() < 0.85
        o = "pass" if all(tones.values()) else rng.choice(["refer", "rescreen"])
        r = hearing(rng.choice(EAR_CODES), tones, o, status=rng.choice(["final", "final", "amended"]),
                    performer=rng.random() < 0.7, note="Retest advised." if o == "rescreen" else None, day=day)
        about = f"hearing: {r['bodySite']['coding'][0]['code']} ear, {o}"
    ok(kind, about, r)
    n_ok += 1
    k += 1

# ---------------------------------------------------------------- verify, order, write

errors = []
for c in cases:
    fails = CHECK[c["kind"]](c["resource"], V)
    if c["why"] and len(fails) != 1:
        errors.append(f"{c['about']}: expected one fault, got {fails}")
    if not c["why"] and fails:
        errors.append(f"{c['about']}: expected to conform, got {fails}")
    c["change"] = V > 1 and (not CHECK[c["kind"]](c["resource"], V - 1)) != (not fails)

# coverage of every code of every list by conforming records
conforming = [c["resource"] for c in cases if not c["why"]]
blob = json.dumps(conforming)
lists = {CS_TYPE: TYPE_CODES, CS_REASON: REASON_CODES, CS_OUTCOME: OUTCOME_CODES,
         CS_FREQ: FREQ_CODES, CS_EAR: EAR_CODES, CS_CHART: chart_codes(V)}
for system, codes in lists.items():
    for code in codes:
        if json.dumps({"system": system, "code": code}) not in blob:
            errors.append(f"code {system}#{code} not used by a conforming record")

if errors:
    print("\n".join(errors))
    sys.exit(1)

rng = random.Random(7 * V + 1)
rng.shuffle(cases)
out = []
for i, c in enumerate(cases, 1):
    out.append({"id": f"r{i:02d}",
                "about": c["about"], "change": c["change"], "conforms": not c["why"],
                "why": c["why"], "resource": c["resource"]})

with open(os.path.join(HERE, "cases.json"), "w") as fh:
    json.dump(out, fh, indent=1)
    fh.write("\n")

# sanity: parses, ids unique, profiles under the canonical base
data = json.load(open(os.path.join(HERE, "cases.json")))
ids = [d["id"] for d in data]
assert len(ids) == len(set(ids)), "duplicate ids"
for d in data:
    r = d["resource"]
    assert r.get("resourceType") and r.get("id"), d["id"]
    prof = r["meta"]["profile"]
    assert all(p.startswith(BASE + "/StructureDefinition/") for p in prof), d["id"]
# sanity: each resource keeps to the FHIR R4 shape of its type (elements used here only)
ALLOWED = {
    "Procedure": set("resourceType id meta extension identifier status statusReason category code "
                     "subject performedPeriod performedDateTime performer location".split()),
    "Observation": set("resourceType id meta extension partOf status category code subject "
                       "effectiveDateTime effectivePeriod performer valueCodeableConcept valueString "
                       "method component bodySite note".split())}
STATUSES = {"Procedure": {"completed", "not-done", "in-progress"},
            "Observation": {"final", "amended", "preliminary"}}
for d in data:
    r = d["resource"]
    t = r["resourceType"]
    assert set(r) <= ALLOWED[t], (d["id"], set(r) - ALLOWED[t])
    assert r["status"] in STATUSES[t], d["id"]
    assert ("code" in r) if t == "Observation" else ("subject" in r), d["id"]
    assert sum(k.startswith("value") for k in r) <= 1 and sum(k.startswith("effective") for k in r) <= 1
    assert sum(k.startswith("performed") for k in r) <= 1, d["id"]
    for comp in r.get("component", []):
        assert "code" in comp and sum(k.startswith("value") for k in comp) <= 1, d["id"]
    for e in r.get("extension", []):
        assert e.get("url") and sum(k.startswith("value") for k in e) == 1, d["id"]
    for p in r.get("performer", []):
        assert "actor" in p if t == "Procedure" else "reference" in p, d["id"]
    for n in r.get("note", []):
        assert n.get("text"), d["id"]
nc = sum(d["conforms"] for d in data)
print(f"v{V}: {len(data)} cases, {nc} conform ({nc / len(data):.0%}), "
      f"{sum(d['change'] for d in data)} change")
