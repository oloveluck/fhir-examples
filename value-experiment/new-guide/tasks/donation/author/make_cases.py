#!/usr/bin/env python3
"""Generate v1/cases.json, v2/cases.json and v3/cases.json for the blood
donation brief, then check them.

Usage:  python3 make_cases.py [1 2 3]     (default: all three versions)

Besides the structural checks the task asks for (JSON parses, ids unique,
meta.profile under the canonical base) every record is run through
`judge()`, a plain-Python reading of the brief of its version: a conforming
record must break no requirement, a non-conforming one exactly one.
"""
import copy
import datetime as dt
import json
import os
import random
import re
import sys

BASE = "http://example.org/fhir/donation"
SD = BASE + "/StructureDefinition/"
CS = BASE + "/CodeSystem/"
DONOR_NO = BASE + "/donor-number"
NAT_ID = BASE + "/national-id"
DONATION_NO = BASE + "/donation-number"
UCUM = "http://unitsofmeasure.org"
LOINC = "http://loinc.org"
OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"
LEGACY = "http://example.org/legacy-codes/"          # "another system"

PROFILES = {"Patient": "donor", "Observation": "donor-screening",
            "Procedure": "donation-session"}

# ---------------------------------------------------------------- code lists
BLOOD_GROUP = [
    ("O-POS", "Group O, RhD positive"), ("O-NEG", "Group O, RhD negative"),
    ("A-POS", "Group A, RhD positive"), ("A-NEG", "Group A, RhD negative"),
    ("B-POS", "Group B, RhD positive"), ("B-NEG", "Group B, RhD negative"),
    ("AB-POS", "Group AB, RhD positive"), ("AB-NEG", "Group AB, RhD negative"),
]
SCREENING_TYPE = [("first-time", "First-time donor screening"),
                  ("repeat", "Repeat donor screening")]
SCREENING_OUTCOME = [("eligible", "Eligible to donate"),
                     ("temporarily-deferred", "Temporarily deferred"),
                     ("permanently-deferred", "Permanently deferred")]
DEFERRAL_V1 = [
    ("low-hemoglobin", "Hemoglobin below the donation threshold"),
    ("blood-pressure", "Blood pressure outside donation limits"),
    ("low-weight", "Body weight below the donation minimum"),
    ("fever", "Fever or current infection"),
    ("recent-travel", "Recent travel to a risk area"),
    ("medication", "Medication that defers donation"),
]
DEFERRAL_ADDED_V3 = [
    ("malaria-risk-travel", "Stay in a malaria risk area in the last 12 months"),
    ("recent-tattoo", "Tattoo or piercing in the last 4 months"),
]
DEFERRAL_WITHDRAWN_V3 = "recent-travel"
DONATION_TYPE = [("whole-blood", "Whole blood donation"),
                 ("plasma", "Plasma donation by apheresis"),
                 ("platelets", "Platelet donation by apheresis")]
DONOR_REACTION = [("vasovagal", "Vasovagal reaction"),
                  ("hematoma", "Hematoma at the venipuncture site"),
                  ("citrate-reaction", "Citrate reaction"),
                  ("arterial-puncture", "Arterial puncture")]


def deferral_list(v):
    if v >= 3:
        return [c for c in DEFERRAL_V1 if c[0] != DEFERRAL_WITHDRAWN_V3] + DEFERRAL_ADDED_V3
    return list(DEFERRAL_V1)


ALL_DISPLAYS = {c: d for lst in (BLOOD_GROUP, SCREENING_TYPE, SCREENING_OUTCOME,
                                 DEFERRAL_V1, DEFERRAL_ADDED_V3, DONATION_TYPE,
                                 DONOR_REACTION) for c, d in lst}

# component key -> (LOINC code, UCUM code, unit text)
COMPONENTS = {
    "hb": ("718-7", "g/dL", "g/dL"),
    "sys": ("8480-6", "mm[Hg]", "mmHg"),
    "dia": ("8462-4", "mm[Hg]", "mmHg"),
    "wt": ("29463-7", "kg", "kg"),
    "temp": ("8310-5", "Cel", "°C"),
}
REQUIRED_COMPONENTS = ["hb", "sys", "dia", "wt"]
LOINC_TO_KEY = {v[0]: k for k, v in COMPONENTS.items()}

GENDERS = ["female", "male", "other", "unknown"]
FAMILY = ["Jansen", "Okafor", "Lindqvist", "Moreau", "Haddad", "Novak",
          "Tanaka", "Silva", "Kowalski", "Byrne", "Mensah", "Achterberg"]
GIVEN = ["Anna", "Kwame", "Sofia", "Luc", "Yusuf", "Petra", "Hiro", "Marta",
         "Tomasz", "Aoife", "Ama", "Ruben"]


# ------------------------------------------------------------------ helpers
def coding(system, code, display=True):
    c = {"system": system, "code": code}
    if display and code in ALL_DISPLAYS and system.startswith(CS):
        c["display"] = ALL_DISPLAYS[code]
    return c


def concept(system, code):
    return {"coding": [coding(system, code)]}


def when(i, minutes=0):
    t = dt.datetime(2026, 1, 5, 8, 30) + dt.timedelta(days=(i * 3) % 330,
                                                      minutes=(i * 17) % 300 + minutes)
    return t.strftime("%Y-%m-%dT%H:%M:00+01:00")


def qty(value, ucum, unit):
    return {"value": value, "unit": unit, "system": UCUM, "code": ucum}


def component(key, value):
    loinc, ucum, unit = COMPONENTS[key]
    return {"code": {"coding": [{"system": LOINC, "code": loinc}]},
            "valueQuantity": qty(value, ucum, unit)}


def comp_of(r, key):
    return [c for c in r.get("component", [])
            if c["code"]["coding"][0].get("code") == COMPONENTS[key][0]]


# ------------------------------------------------------------ record makers
def donor(i, v, bg=None, nat=False, tel=False, gender=None, given=True):
    r = {"resourceType": "Patient", "meta": {"profile": [SD + "donor"]}}
    if bg:
        r["extension"] = [{"url": SD + "blood-group",
                           "valueCoding": coding(CS + "blood-group", bg)}]
    ids = [{"system": DONOR_NO, "value": "D%07d" % (1000000 + (i * 7919) % 8999999)}]
    if nat:
        ids.append({"system": NAT_ID, "value": "%09d" % (100000000 + (i * 104729) % 899999999)})
    r["identifier"] = ids
    r["active"] = True
    name = {"family": FAMILY[i % 12]}
    if given:
        name["given"] = [GIVEN[(i * 5) % 12]]
    r["name"] = [name]
    if tel:
        r["telecom"] = [{"system": "phone", "value": "+31 6 %04d %04d" % ((i * 37) % 10000, (i * 91) % 10000),
                         "use": "mobile"}]
        if i % 2:
            r["telecom"].append({"system": "email", "value": "donor%d@example.net" % i})
    r["gender"] = gender or GENDERS[i % 4]
    r["birthDate"] = "%04d-%02d-%02d" % (1958 + (i * 7) % 47, 1 + i % 12, 1 + (i * 3) % 28)
    return r


def screening(i, v, stype="repeat", outcome="eligible", reasons=(), hb=14.2,
              sys_=122, dia=78, wt=72.5, temp=None):
    r = {"resourceType": "Observation", "meta": {"profile": [SD + "donor-screening"]}}
    if reasons:
        r["extension"] = [{"url": SD + "deferral-reason",
                           "valueCoding": coding(CS + "deferral-reason", c)} for c in reasons]
    r["status"] = "final"
    r["category"] = [{"coding": [{"system": OBS_CAT, "code": "exam"}]}]
    r["code"] = concept(CS + "screening-type", stype)
    r["subject"] = {"reference": "Patient/donor-%d" % (100 + i)}
    r["effectiveDateTime"] = when(i)
    r["valueCodeableConcept"] = concept(CS + "screening-outcome", outcome)
    comps = [component("hb", hb), component("sys", sys_), component("dia", dia),
             component("wt", wt)]
    if temp is not None:
        comps.append(component("temp", temp))
    r["component"] = comps
    return r


DURATION = {"whole-blood": 12, "plasma": 45, "platelets": 80}


def session(i, v, dtype="whole-blood", status="completed", vol=470, comps=(),
            reason=None, location=None):
    r = {"resourceType": "Procedure", "meta": {"profile": [SD + "donation-session"]}}
    r["extension"] = [{"url": SD + "collected-volume", "valueQuantity": qty(vol, "mL", "mL")}]
    r["identifier"] = [{"system": DONATION_NO, "value": "DN%08d" % (20260000 + i * 13)}]
    r["status"] = status
    if status == "stopped":
        r["statusReason"] = {"text": reason or "Donation stopped by staff"}
    r["code"] = concept(CS + "donation-type", dtype)
    r["subject"] = {"reference": "Patient/donor-%d" % (100 + i)}
    minutes = DURATION[dtype] if status == "completed" else max(4, DURATION[dtype] // 3)
    r["performedPeriod"] = {"start": when(i, 20), "end": when(i, 20 + minutes)}
    r["performer"] = [{"actor": {"reference": "Practitioner/phlebotomist-%d" % (1 + i % 5)}}]
    if v >= 2:
        r["location"] = {"reference": location or ("Location/main-centre" if i % 2 else
                                                   "Location/mobile-unit-%d" % (1 + i % 3))}
    r["reasonReference"] = [{"reference": "Observation/screening-%d" % (100 + i)}]
    if comps:
        r["complication"] = [concept(CS + "donor-reaction", c) for c in comps]
    return r


# ------------------------------------------------------------ the judge
def is_ref(x, typ):
    return (isinstance(x, dict) and isinstance(x.get("reference"), str)
            and re.fullmatch(typ + r"/[A-Za-z0-9\-.]{1,64}", x["reference"]) is not None)


def one_coding(cc, system, codes):
    cs = cc.get("coding", []) if isinstance(cc, dict) else []
    return len(cs) == 1 and cs[0].get("system") == system and cs[0].get("code") in codes


def quantity_ok(q, ucum):
    return isinstance(q, dict) and isinstance(q.get("value"), (int, float)) \
        and q.get("system") == UCUM and q.get("code") == ucum


def exts(r, name):
    return [e for e in r.get("extension", []) if e["url"] == SD + name]


def judge_donor(r, v):
    e = []
    ids = r.get("identifier", [])
    dn = [x for x in ids if x.get("system") == DONOR_NO]
    ni = [x for x in ids if x.get("system") == NAT_ID]
    if len(dn) != 1:
        e.append("donor number 1..1")
    if len(ni) > 1:
        e.append("national id 0..1")
    if len(dn) + len(ni) != len(ids):
        e.append("no other identifiers")
    if any("value" not in x for x in dn + ni):
        e.append("identifier value")
    if any("value" in x and not re.fullmatch(r"D[0-9]{7}", x["value"]) for x in dn):
        e.append("rule 1")
    if "active" not in r:
        e.append("active required")
    elif r["active"] is not True:
        e.append("active fixed true")
    names = r.get("name", [])
    if len(names) != 1:
        e.append("name 1..1")
    if any(not n.get("family") for n in names):
        e.append("name family")
    if "gender" not in r:
        e.append("gender required")
    if "birthDate" not in r:
        e.append("birthDate required")
    bg = exts(r, "blood-group")
    if len(bg) > 1:
        e.append("blood group 0..1")
    for x in bg:
        if "valueCoding" not in x:
            e.append("blood group type")
        elif not one_coding({"coding": [x["valueCoding"]]}, CS + "blood-group",
                            [c for c, _ in BLOOD_GROUP]):
            e.append("blood group code")
    return e


def judge_screening(r, v):
    e = []
    if r.get("status") != "final":
        e.append("status fixed final")
    cat = r.get("category", [])
    if not cat:
        e.append("category required")
    elif len(cat) > 1 or not one_coding(cat[0], OBS_CAT, ["exam"]):
        e.append("category fixed exam")
    if not one_coding(r.get("code"), CS + "screening-type", [c for c, _ in SCREENING_TYPE]):
        e.append("screening type code")
    if "subject" not in r:
        e.append("subject required")
    elif not is_ref(r["subject"], "Patient"):
        e.append("subject Patient")
    if "effectiveDateTime" not in r:
        e.append("effectiveDateTime required")
    outcome = None
    if "valueCodeableConcept" not in r:
        e.append("outcome required")
    elif not one_coding(r["valueCodeableConcept"], CS + "screening-outcome",
                        [c for c, _ in SCREENING_OUTCOME]):
        e.append("outcome code")
    else:
        outcome = r["valueCodeableConcept"]["coding"][0]["code"]
    vals = {}
    keys = []
    for c in r.get("component", []):
        cs = c["code"].get("coding", [])
        k = LOINC_TO_KEY.get(cs[0].get("code")) if len(cs) == 1 and cs[0].get("system") == LOINC else None
        if k is None:
            e.append("no other components")
            continue
        keys.append(k)
        if "valueQuantity" not in c:
            e.append("component %s valueQuantity" % k)
        elif not quantity_ok(c["valueQuantity"], COMPONENTS[k][1]):
            e.append("component %s quantity" % k)
        else:
            vals[k] = c["valueQuantity"]["value"]
    for k in REQUIRED_COMPONENTS:
        if keys.count(k) == 0:
            e.append("component %s required" % k)
    for k in COMPONENTS:
        if keys.count(k) > 1:
            e.append("component %s 0..1/1..1" % k)
    reasons = exts(r, "deferral-reason")
    codes = [c for c, _ in deferral_list(v)]
    for x in reasons:
        if "valueCoding" not in x:
            e.append("deferral reason type")
        elif not one_coding({"coding": [x["valueCoding"]]}, CS + "deferral-reason", codes):
            e.append("deferral reason code")
    deferred = outcome in ("temporarily-deferred", "permanently-deferred")
    if bool(reasons) != deferred:
        e.append("rule 2")
    if outcome == "eligible" and "hb" in vals and vals["hb"] < 12.5:
        e.append("rule 3")
    if "sys" in vals and "dia" in vals and not vals["sys"] > vals["dia"]:
        e.append("rule 4")
    if v >= 3 and outcome == "eligible" and "wt" in vals and vals["wt"] < 50:
        e.append("rule 8")
    return e


def judge_session(r, v):
    e = []
    ids = r.get("identifier", [])
    if len(ids) != 1:
        e.append("donation number 1..1")
    for x in ids:
        if x.get("system") != DONATION_NO:
            e.append("donation number system")
        if "value" not in x:
            e.append("donation number value")
    if r.get("status") not in ("completed", "stopped"):
        e.append("status completed|stopped")
    if "statusReason" in r and not r["statusReason"].get("text"):
        e.append("statusReason text")
    if ("statusReason" in r) != (r.get("status") == "stopped"):
        e.append("rule 5")
    dtype = None
    if not one_coding(r.get("code"), CS + "donation-type", [c for c, _ in DONATION_TYPE]):
        e.append("donation type code")
    else:
        dtype = r["code"]["coding"][0]["code"]
    if not is_ref(r.get("subject"), "Patient"):
        e.append("subject Patient")
    if "performedPeriod" not in r:
        e.append("performedPeriod required")
    else:
        p = r["performedPeriod"]
        if "start" not in p or "end" not in p:
            e.append("period start and end")
    perf = r.get("performer", [])
    if len(perf) != 1:
        e.append("performer 1..1")
    if any(not is_ref(p.get("actor"), "Practitioner") for p in perf):
        e.append("performer Practitioner")
    rr = r.get("reasonReference", [])
    if len(rr) != 1:
        e.append("reasonReference 1..1")
    if any(not is_ref(x, "Observation") for x in rr):
        e.append("reasonReference Observation")
    for c in r.get("complication", []):
        if not one_coding(c, CS + "donor-reaction", [c for c, _ in DONOR_REACTION]):
            e.append("complication code")
    vol = exts(r, "collected-volume")
    value = None
    if len(vol) == 0:
        e.append("collected volume required")
    if len(vol) > 1:
        e.append("collected volume 1..1")
    for x in vol:
        if "valueQuantity" not in x:
            e.append("collected volume type")
        elif not quantity_ok(x["valueQuantity"], "mL"):
            e.append("collected volume unit")
        else:
            value = x["valueQuantity"]["value"]
    if len(vol) == 1 and value is not None:
        if not 0 <= value <= 800:
            e.append("rule 6")
        if dtype == "whole-blood" and value > 500:
            e.append("rule 7")
    if v >= 2:
        if "location" not in r:
            e.append("location required")
        elif not is_ref(r["location"], "Location"):
            e.append("location reference")
    return e


def judge(r, v):
    return {"Patient": judge_donor, "Observation": judge_screening,
            "Procedure": judge_session}[r["resourceType"]](r, v)


# ------------------------------------------------------------ conforming records
def conforming(v):
    """(about, resource, change) for the hand-picked conforming records."""
    out = []
    # donors: every blood group, and none; national id, telecom, given name both ways
    for k, (bg, _) in enumerate(BLOOD_GROUP):
        out.append(("donor, blood group %s" % bg,
                    donor(k, v, bg=bg, nat=k % 2 == 0, tel=k % 3 != 0, gender=GENDERS[k % 4]), False))
    out.append(("donor, no blood group yet, national id", donor(8, v, nat=True), False))
    out.append(("donor, no blood group, no national id, no telecom", donor(9, v), False))
    out.append(("donor, phone and email, no blood group", donor(11, v, tel=True), False))
    out.append(("donor, family name only", donor(10, v, bg="O-NEG", given=False), False))

    # screenings
    out.append(("eligible, hemoglobin exactly 12.5", screening(20, v, hb=12.5), False))
    out.append(("eligible first-time, with temperature",
                screening(21, v, stype="first-time", hb=15.1, temp=36.6), False))
    out.append(("eligible repeat, no temperature", screening(22, v, hb=13.8, wt=88.0), False))
    out.append(("deferred with low hemoglobin value",
                screening(23, v, outcome="temporarily-deferred", reasons=["low-hemoglobin"], hb=10.9), False))
    profiles = {
        "low-hemoglobin": dict(hb=11.8),
        "blood-pressure": dict(sys_=186, dia=104),
        "low-weight": dict(wt=47.0),
        "fever": dict(temp=38.4),
        "recent-travel": dict(),
        "medication": dict(),
        "malaria-risk-travel": dict(temp=36.9),
        "recent-tattoo": dict(),
    }
    for j, (code, _) in enumerate(deferral_list(v)):
        outcome = "permanently-deferred" if code == "medication" else "temporarily-deferred"
        new = v >= 3 and code in dict(DEFERRAL_ADDED_V3)
        out.append(("%s, deferral reason %s" % (outcome, code),
                    screening(30 + j, v, stype=SCREENING_TYPE[j % 2][0], outcome=outcome,
                              reasons=[code], **profiles[code]), new))
    out.append(("permanently deferred, two reasons",
                screening(40, v, outcome="permanently-deferred", reasons=["medication", "blood-pressure"],
                          sys_=192, dia=110, temp=36.8), False))
    if v >= 3:
        out.append(("temporarily deferred, two new reasons",
                    screening(41, v, stype="first-time", outcome="temporarily-deferred",
                              reasons=["recent-tattoo", "malaria-risk-travel"]), True))
        out.append(("eligible, weight exactly 50 kg", screening(42, v, wt=50.0), False))
        out.append(("deferred for low weight, weight 46 kg",
                    screening(43, v, outcome="temporarily-deferred", reasons=["low-weight"], wt=46.0), False))
    else:
        out.append(("eligible, body weight 48 kg", screening(42, v, wt=48.0), False))
        out.append(("temporarily deferred, travel and fever",
                    screening(41, v, stype="first-time", outcome="temporarily-deferred",
                              reasons=["recent-travel", "fever"], temp=38.1), False))

    # sessions
    out.append(("whole blood, volume exactly 500 mL", session(60, v, vol=500), False))
    out.append(("whole blood with hematoma", session(61, v, vol=455, comps=["hematoma"]), False))
    out.append(("plasma, volume exactly 800 mL",
                session(62, v, dtype="plasma", vol=800, comps=["citrate-reaction"]), False))
    out.append(("platelets, no complication", session(63, v, dtype="platelets", vol=280), False))
    out.append(("whole blood stopped after faint",
                session(64, v, status="stopped", vol=120, comps=["vasovagal"],
                        reason="Donor felt faint, needle removed"), False))
    out.append(("plasma stopped, 0 mL",
                session(65, v, dtype="plasma", status="stopped", vol=0, comps=["arterial-puncture"],
                        reason="Arterial puncture, needle removed at once"), False))
    out.append(("whole blood, two complications",
                session(66, v, vol=470, comps=["vasovagal", "hematoma"]), False))
    out.append(("platelets stopped by machine alarm",
                session(67, v, dtype="platelets", status="stopped", vol=150,
                        reason="Apheresis machine alarm"), False))
    out.append(("plasma 650 mL (over 500 allowed)", session(68, v, dtype="plasma", vol=650), False))
    return out


def filler(kind, i, v, rnd):
    """A random conforming record of the kind."""
    if kind == "Patient":
        bg = rnd.choice([None, None] + [c for c, _ in BLOOD_GROUP])
        return "donor, routine", donor(i, v, bg=bg, nat=rnd.random() < .5, tel=rnd.random() < .6)
    if kind == "Observation":
        outcome = rnd.choice(["eligible", "eligible", "temporarily-deferred", "permanently-deferred"])
        temp = rnd.choice([None, round(rnd.uniform(36.1, 37.4), 1)])
        stype = rnd.choice(SCREENING_TYPE)[0]
        dia = rnd.randint(62, 92)
        sys_ = dia + rnd.randint(25, 55)
        wt = round(rnd.uniform(52, 110), 1)
        if outcome == "eligible":
            return "eligible screening, routine", screening(
                i, v, stype=stype, hb=round(rnd.uniform(12.5, 17.0), 1), sys_=sys_, dia=dia, wt=wt, temp=temp)
        codes = [c for c, _ in deferral_list(v)]
        reasons = rnd.sample(codes, rnd.choice([1, 1, 2]))
        return "%s screening, routine" % outcome, screening(
            i, v, stype=stype, outcome=outcome, reasons=reasons, hb=round(rnd.uniform(10.5, 16.0), 1),
            sys_=sys_, dia=dia, wt=wt, temp=temp)
    dtype = rnd.choice(DONATION_TYPE)[0]
    status = rnd.choice(["completed", "completed", "completed", "stopped"])
    top = 500 if dtype == "whole-blood" else 800
    vol = rnd.randint(380, top) if status == "completed" else rnd.randint(0, 250)
    comps = rnd.sample([c for c, _ in DONOR_REACTION], rnd.choice([0, 0, 0, 1, 2]))
    return "%s session %s, routine" % (dtype, status), session(
        i, v, dtype=dtype, status=status, vol=vol, comps=comps,
        reason="Donor asked to stop" if status == "stopped" else None)


# ------------------------------------------------------------ faulty records
def faults(v):
    """(about, why, resource, change) for records that break exactly one requirement."""
    F = []

    def add(about, why, base, mutate, change=False):
        r = copy.deepcopy(base)
        mutate(r)
        F.append((about, why, r, change))

    def setk(k, val):
        return lambda r: r.__setitem__(k, val)

    def delk(k):
        return lambda r: r.pop(k)

    # ---- donor
    d = lambda i, **kw: donor(i, v, **kw)
    add("donor number missing", "The donor number identifier is required.",
        d(200, nat=True), lambda r: r.__setitem__("identifier", r["identifier"][1:]))
    add("two donor numbers", "Only one donor number identifier may be given.",
        d(201), lambda r: r["identifier"].append({"system": DONOR_NO, "value": "D7654321"}))
    add("donor number of 6 digits", "Rule 1: the donor number is D followed by exactly 7 digits.",
        d(202, bg="A-POS"), lambda r: r["identifier"][0].__setitem__("value", "D123456"))
    add("donor number lower-case d", "Rule 1: the donor number is D followed by exactly 7 digits.",
        d(203), lambda r: r["identifier"][0].__setitem__("value", "d1234567"))
    add("donor number without value", "Every identifier entry has a value.",
        d(204, tel=True), lambda r: r["identifier"][0].pop("value"))
    add("two national ids", "At most one national id identifier may be given.",
        d(205, nat=True), lambda r: r["identifier"].append({"system": NAT_ID, "value": "998877665"}))
    add("identifier of another system", "No identifier other than donor number and national id is allowed.",
        d(206), lambda r: r["identifier"].append({"system": BASE + "/member-card", "value": "MC-4471"}))
    add("active missing", "active is required.", d(207, bg="B-NEG"), delk("active"))
    add("active false", "active is fixed to true.", d(208), setk("active", False))
    add("name missing", "name is required.", d(209, nat=True), delk("name"))
    add("two names", "Only one name may be given.", d(210),
        lambda r: r["name"].append({"use": "nickname", "family": "Smit"}))
    add("name without family", "The name's family is required.", d(211),
        lambda r: r["name"][0].pop("family"))
    add("gender missing", "gender is required.", d(212, tel=True), delk("gender"))
    add("birth date missing", "birthDate is required.", d(213, bg="AB-POS"), delk("birthDate"))
    add("blood group code not in list", "Blood group code must come from the blood-group list.",
        d(214, bg="A-POS"), lambda r: r["extension"][0]["valueCoding"].update(code="A2-POS", display="A2 positive"))
    add("blood group code under another system", "Blood group codes are in the blood-group code system only.",
        d(215, bg="O-POS"), lambda r: r["extension"][0].__setitem__(
            "valueCoding", {"system": LEGACY + "blood-group", "code": "O-POS"}))
    add("blood group as valueString", "The blood-group extension carries a valueCoding.",
        d(216, bg="B-POS"), lambda r: r["extension"][0].__setitem__("valueString", "B+") or
        r["extension"][0].pop("valueCoding"))
    add("blood group given twice", "At most one blood-group extension may be given.",
        d(217, bg="A-NEG"), lambda r: r["extension"].append(
            {"url": SD + "blood-group", "valueCoding": coding(CS + "blood-group", "A-NEG")}))

    # ---- screening
    s = lambda i, **kw: screening(i, v, **kw)
    sd = lambda i, **kw: screening(i, v, outcome="temporarily-deferred", reasons=["fever"], temp=38.3, **kw)
    add("status preliminary", "status is fixed to final.", s(300), setk("status", "preliminary"))
    add("category missing", "category is required.", s(301, temp=36.7), delk("category"))
    add("category laboratory", "category is fixed to observation-category exam.",
        s(302), lambda r: r["category"][0]["coding"][0].update(code="laboratory"))
    add("screening type not in list", "The screening type code must come from the screening-type list.",
        s(303), lambda r: r["code"]["coding"][0].update(code="walk-in", display="Walk-in screening"))
    add("screening type under another system", "Screening type codes are in the screening-type code system only.",
        sd(304), lambda r: r.__setitem__("code", {"coding": [{"system": LEGACY + "screening", "code": "repeat"}]}))
    add("subject missing", "subject (the donor) is required.", s(305), delk("subject"))
    add("subject is a Group", "subject must reference a Patient.",
        sd(306), lambda r: r.__setitem__("subject", {"reference": "Group/blood-drive-12"}))
    add("screening time missing", "effectiveDateTime is required.", s(307), delk("effectiveDateTime"))
    add("screening time as period", "The screening time is an effectiveDateTime.",
        s(308), lambda r: r.__setitem__("effectivePeriod", {"start": r.pop("effectiveDateTime")}))
    add("outcome missing", "The outcome (valueCodeableConcept) is required.", s(309), delk("valueCodeableConcept"))
    add("outcome as valueString", "The outcome is a valueCodeableConcept.",
        s(310), lambda r: r.__setitem__("valueString", "eligible") or r.pop("valueCodeableConcept"))
    add("outcome code not in list", "The outcome code must come from the screening-outcome list.",
        s(311), lambda r: r["valueCodeableConcept"]["coding"][0].update(code="accepted", display="Accepted"))
    add("outcome under another system", "Outcome codes are in the screening-outcome code system only.",
        s(312), lambda r: r.__setitem__("valueCodeableConcept",
                                        {"coding": [{"system": LEGACY + "outcome", "code": "eligible"}]}))
    add("hemoglobin component missing", "The hemoglobin component is required.",
        sd(313), lambda r: r["component"].pop(0))
    add("hemoglobin as valueString", "The hemoglobin component has a valueQuantity.",
        sd(314), lambda r: r["component"][0].__setitem__("valueString", "14.2 g/dL") or
        r["component"][0].pop("valueQuantity"))
    add("hemoglobin in g/L", "Hemoglobin is given in g/dL (UCUM g/dL).",
        sd(315), lambda r: r["component"][0].__setitem__("valueQuantity", qty(142, "g/L", "g/L")))
    add("systolic component missing", "The systolic blood pressure component is required.",
        s(316), lambda r: r["component"].pop(1))
    add("diastolic component missing", "The diastolic blood pressure component is required.",
        s(317, temp=36.5), lambda r: r["component"].pop(2))
    add("weight component missing", "The body weight component is required.",
        sd(318), lambda r: r["component"].pop(3))
    add("weight without a number", "Every component quantity has a value.",
        sd(319), lambda r: r["component"][3]["valueQuantity"].pop("value"))
    add("temperature given twice", "At most one temperature component may be given.",
        sd(320), lambda r: r["component"].append(component("temp", 38.1)))
    add("hemoglobin given twice", "Only one hemoglobin component may be given.",
        sd(321), lambda r: r["component"].append(component("hb", 14.0)))
    add("pulse component added", "No component other than the five listed is allowed.",
        s(322), lambda r: r["component"].append(
            {"code": {"coding": [{"system": LOINC, "code": "8867-4"}]}, "valueQuantity": qty(72, "/min", "/min")}))
    add("deferral reason not in list", "Deferral reason codes must come from the deferral-reason list.",
        sd(323), lambda r: r["extension"][0]["valueCoding"].update(code="pregnancy", display="Pregnancy"))
    add("deferral reason under another system", "Deferral reason codes are in the deferral-reason code system only.",
        sd(324), lambda r: r["extension"][0].__setitem__("valueCoding", {"system": LEGACY + "deferral", "code": "fever"}))
    add("deferral reason as valueString", "The deferral-reason extension carries a valueCoding.",
        sd(325), lambda r: r["extension"][0].__setitem__("valueString", "fever") or r["extension"][0].pop("valueCoding"))
    add("eligible with a deferral reason", "Rule 2: a deferral reason is given only when the donor is deferred.",
        s(326), lambda r: r.__setitem__("extension", [{"url": SD + "deferral-reason",
                                                       "valueCoding": coding(CS + "deferral-reason", "medication")}]))
    add("temporarily deferred without reason", "Rule 2: a deferred donor has at least one deferral reason.",
        sd(327), delk("extension"))
    add("permanently deferred without reason", "Rule 2: a deferred donor has at least one deferral reason.",
        s(328, outcome="permanently-deferred"), lambda r: None)
    add("eligible with hemoglobin 12.4", "Rule 3: an eligible donor's hemoglobin is at least 12.5 g/dL.",
        s(329, hb=12.4), lambda r: None)
    add("eligible with hemoglobin 11.0", "Rule 3: an eligible donor's hemoglobin is at least 12.5 g/dL.",
        s(330, hb=11.0, stype="first-time"), lambda r: None)
    add("systolic equal to diastolic", "Rule 4: systolic is greater than diastolic.",
        s(331, sys_=80, dia=80), lambda r: None)
    add("systolic below diastolic", "Rule 4: systolic is greater than diastolic.",
        sd(332, sys_=70, dia=95), lambda r: None)
    if v >= 3:
        add("eligible with weight 48 kg", "Rule 8: an eligible donor weighs at least 50 kg.",
            s(333, wt=48.0), lambda r: None, change=True)
        add("eligible with weight 49.9 kg", "Rule 8: an eligible donor weighs at least 50 kg.",
            s(334, wt=49.9, stype="first-time", temp=36.4), lambda r: None, change=True)
        add("eligible with weight 41 kg", "Rule 8: an eligible donor weighs at least 50 kg.",
            s(335, wt=41.0, hb=13.3), lambda r: None, change=True)
        add("withdrawn reason recent-travel", "Deferral reason recent-travel was withdrawn from the list.",
            sd(336), lambda r: r["extension"][0].__setitem__("valueCoding", {
                "system": CS + "deferral-reason", "code": "recent-travel"}), change=True)
        add("withdrawn reason recent-travel, with display",
            "Deferral reason recent-travel was withdrawn from the list.",
            s(337, outcome="temporarily-deferred", reasons=["fever"], temp=38.2),
            lambda r: r["extension"].append({"url": SD + "deferral-reason", "valueCoding": {
                "system": CS + "deferral-reason", "code": "recent-travel",
                "display": "Recent travel to a risk area"}}), change=True)
        add("permanently deferred, recent-travel only", "Deferral reason recent-travel was withdrawn from the list.",
            s(338, outcome="permanently-deferred"), lambda r: r.__setitem__("extension", [
                {"url": SD + "deferral-reason", "valueCoding": {"system": CS + "deferral-reason",
                                                                "code": "recent-travel"}}]), change=True)

    # ---- session
    p = lambda i, **kw: session(i, v, **kw)
    add("donation number missing", "The donation number identifier is required.", p(400), delk("identifier"))
    add("two donation numbers", "Only one donation number identifier may be given.",
        p(401, dtype="plasma", vol=620), lambda r: r["identifier"].append({"system": DONATION_NO, "value": "DN20269999"}))
    add("donation number under another system", "The donation number's system is fixed.",
        p(402), lambda r: r["identifier"][0].update(system=BASE + "/bag-number"))
    add("donation number without value", "The donation number has a value.",
        p(403, dtype="platelets", vol=300), lambda r: r["identifier"][0].pop("value"))
    add("status in-progress", "status is completed or stopped.", p(404), setk("status", "in-progress"))
    add("status entered-in-error", "status is completed or stopped.", p(405, dtype="plasma", vol=700),
        setk("status", "entered-in-error"))
    add("completed with a status reason", "Rule 5: statusReason is given only when status is stopped.",
        p(406), setk("statusReason", {"text": "Bag full"}))
    add("stopped without status reason", "Rule 5: a stopped session has a statusReason.",
        p(407, status="stopped", vol=90), delk("statusReason"))
    add("status reason without text", "statusReason holds its text.",
        p(408, status="stopped", vol=60, comps=["vasovagal"]),
        setk("statusReason", {"coding": [coding(CS + "donor-reaction", "vasovagal")]}))
    add("donation type not in list", "The donation type code must come from the donation-type list.",
        p(409, vol=410), lambda r: r["code"]["coding"][0].update(code="double-red-cells", display="Double red cells"))
    add("donation type under another system", "Donation type codes are in the donation-type code system only.",
        p(410, dtype="plasma", vol=640), lambda r: r.__setitem__(
            "code", {"coding": [{"system": LEGACY + "donation", "code": "plasma"}]}))
    add("donation type with two codings", "The donation type has exactly one coding.",
        p(411, dtype="plasma", vol=600), lambda r: r["code"]["coding"].append(coding(CS + "donation-type", "platelets")))
    add("subject is a Group", "subject must reference a Patient.",
        p(412), lambda r: r.__setitem__("subject", {"reference": "Group/blood-drive-12"}))
    add("session time missing", "performedPeriod is required.", p(413), delk("performedPeriod"))
    add("session time as dateTime", "The session time is a performedPeriod.",
        p(414, dtype="platelets", vol=310), lambda r: r.__setitem__("performedDateTime", r.pop("performedPeriod")["start"]))
    add("session without end", "performedPeriod has both start and end.",
        p(415), lambda r: r["performedPeriod"].pop("end"))
    add("session without start", "performedPeriod has both start and end.",
        p(416, dtype="plasma", vol=560), lambda r: r["performedPeriod"].pop("start"))
    add("phlebotomist missing", "performer is required.", p(417), delk("performer"))
    add("two performers", "Only one performer may be given.",
        p(418), lambda r: r["performer"].append({"actor": {"reference": "Practitioner/phlebotomist-9"}}))
    add("performer is an Organization", "performer.actor must reference a Practitioner.",
        p(419, dtype="platelets", vol=290), lambda r: r["performer"][0]["actor"].update(reference="Organization/blood-service"))
    add("screening reference missing", "reasonReference (the screening) is required.", p(420), delk("reasonReference"))
    add("two screening references", "Only one reasonReference may be given.",
        p(421), lambda r: r["reasonReference"].append({"reference": "Observation/screening-77"}))
    add("screening reference is a Condition", "reasonReference must reference an Observation.",
        p(422, dtype="plasma", vol=700), lambda r: r["reasonReference"][0].update(reference="Condition/anemia-1"))
    add("complication not in list", "Complication codes must come from the donor-reaction list.",
        p(423, comps=["hematoma"]), lambda r: r["complication"][0]["coding"][0].update(code="nausea", display="Nausea"))
    add("complication under another system", "Complication codes are in the donor-reaction code system only.",
        p(424, dtype="plasma", vol=610, comps=["citrate-reaction"]), lambda r: r["complication"].__setitem__(
            0, {"coding": [{"system": LEGACY + "reaction", "code": "citrate-reaction"}]}))
    add("collected volume missing", "The collected-volume extension is required.",
        p(425, dtype="plasma", vol=650), delk("extension"))
    add("collected volume as valueString", "The collected-volume extension carries a valueQuantity.",
        p(426), lambda r: r["extension"][0].__setitem__("valueString", "470 mL") or r["extension"][0].pop("valueQuantity"))
    add("collected volume twice", "Exactly one collected-volume extension is given.",
        p(427), lambda r: r["extension"].append({"url": SD + "collected-volume", "valueQuantity": qty(470, "mL", "mL")}))
    add("collected volume in litres", "Collected volume is in mL (UCUM mL).",
        p(428), lambda r: r["extension"][0].__setitem__("valueQuantity", qty(0.47, "L", "L")))
    add("collected volume 820 mL", "Rule 6: collected volume is from 0 to 800 mL.",
        p(429, dtype="plasma", vol=820), lambda r: None)
    add("collected volume negative", "Rule 6: collected volume is from 0 to 800 mL.",
        p(430, dtype="platelets", status="stopped", vol=-5, reason="Line occluded"), lambda r: None)
    add("whole blood 520 mL", "Rule 7: a whole blood donation is at most 500 mL.",
        p(431, vol=520), lambda r: None)
    add("whole blood 650 mL", "Rule 7: a whole blood donation is at most 500 mL.",
        p(432, vol=650, comps=["vasovagal"]), lambda r: None)
    if v >= 2:
        ch = v == 2
        miss = [dict(), dict(dtype="plasma", vol=640), dict(dtype="platelets", vol=320),
                dict(status="stopped", vol=80, reason="Donor felt unwell"), dict(comps=["hematoma"]),
                dict(dtype="plasma", status="stopped", vol=20, reason="Venous access failed"),
                dict(vol=500), dict(dtype="platelets", vol=410, comps=["citrate-reaction"])]
        for k, kw in enumerate(miss if ch else miss[:1]):
            add("collection site missing", "The collection site (location) is required.",
                p(440 + k, **kw), delk("location"), change=ch)
        for k, kw in enumerate([dict(), dict(dtype="plasma", vol=700)] if ch else [dict()]):
            add("collection site by display only", "location.reference is required and names a Location.",
                p(450 + k, **kw), lambda r: r.__setitem__("location", {"display": "Mobile unit 2"}), change=ch)
    return F


# ------------------------------------------------------------ assembly
def build(v):
    rnd = random.Random(1000 + v)
    bad = faults(v)
    good = conforming(v)
    target = round(len(bad) * 1.5)
    kinds = ["Observation", "Procedure", "Patient"]
    k = 0
    while len(good) < target:
        about, r = filler(kinds[k % 3], 500 + k, v, rnd)
        good.append((about, r, False))
        k += 1
    cases = [dict(about=a, change=c, conforms=True, why="", resource=r) for a, r, c in good]
    cases += [dict(about=a, change=c, conforms=False, why=w, resource=r) for a, w, r, c in bad]
    if v >= 2:
        # a record is a change case when the brief before would judge it the other way
        for c in cases:
            c["change"] = (judge(c["resource"], v - 1) == []) != c["conforms"]
    rnd.shuffle(cases)
    out = []
    for n, c in enumerate(cases, 1):
        cid = "r%02d" % n
        res = c["resource"]
        res = {"resourceType": res["resourceType"], "id": cid,
               **{kk: vv for kk, vv in res.items() if kk != "resourceType"}}
        out.append({"id": cid, "about": c["about"], "change": c["change"], "conforms": c["conforms"],
                    "why": c["why"], "resource": res})
    return out


def check(v, path):
    with open(path) as f:
        cases = json.load(f)
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate ids"
    assert len(cases) >= 40
    for c in cases:
        r = c["resource"]
        prof = r["meta"]["profile"]
        assert len(prof) == 1 and prof[0].startswith(BASE + "/StructureDefinition/"), c["id"]
        assert prof[0] == SD + PROFILES[r["resourceType"]], c["id"]
        assert r["id"] and r["resourceType"]
        errs = judge(r, v)
        if c["conforms"]:
            assert errs == [] and c["why"] == "", (v, c["id"], c["about"], errs)
        else:
            assert len(errs) == 1 and c["why"], (v, c["id"], c["about"], errs)
        if c["change"]:
            prev = judge(r, v - 1)
            assert (prev == []) != c["conforms"], (v, c["id"], "not a change", prev)
    n_ok = sum(c["conforms"] for c in cases)
    n_ch = sum(c["change"] for c in cases)
    if v >= 2:
        assert n_ch >= 10, n_ch
    by_kind = {}
    for c in cases:
        by_kind.setdefault(c["resource"]["resourceType"], [0, 0])[0 if c["conforms"] else 1] += 1
    print("v%d: %d cases, %d conform (%.0f%%), %d change; per kind (ok, fault): %s"
          % (v, len(cases), n_ok, 100.0 * n_ok / len(cases), n_ch, by_kind))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    versions = [int(a) for a in sys.argv[1:]] or [1, 2, 3]
    for v in versions:
        d = os.path.join(here, "v%d" % v)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "cases.json")
        with open(path, "w") as f:
            json.dump(build(v), f, indent=1, ensure_ascii=False)
            f.write("\n")
        check(v, path)


if __name__ == "__main__":
    main()
