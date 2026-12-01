#!/usr/bin/env python3
"""Generate cases.json for one version of the physiotherapy brief.

The version is taken from the name of the directory this script lives in
(v1, v2 or v3); the same script is kept in each directory.  Every record is
checked against a small model of the brief (`faults`): a conforming record
must show no fault, a non-conforming one exactly one.  In v2 and v3 a case is
marked "change" when the model of the version before gives another verdict.
"""
import copy
import json
import os
import random
import re
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
V = int(os.path.basename(HERE).lstrip("v"))

BASE = "http://example.org/fhir/physio"
SD = BASE + "/StructureDefinition/"
CS = BASE + "/CodeSystem/"
SID = BASE + "/sid/session-number"
P_SESSION = SD + "physio-session"
P_RX = SD + "physio-exercise-prescription"
P_PAIN = SD + "physio-pain-reading"
EXT_REVIEWED = SD + "home-programme-reviewed"
EXT_SETS = SD + "exercise-sets"
SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"

SESSION_TYPE = [("initial-assessment", "Initial assessment"),
                ("treatment", "Treatment session"),
                ("review", "Progress review"),
                ("discharge", "Discharge session")]
EXERCISE = [("squat", "Squat"), ("glute-bridge", "Glute bridge"),
            ("heel-raise", "Heel raise"), ("wall-slide", "Wall slide"),
            ("band-row", "Resistance band row"), ("plank", "Plank"),
            ("hamstring-stretch", "Hamstring stretch"),
            ("calf-stretch", "Calf stretch")]
PAIN_CONTEXT = [("at-rest", "Pain at rest"), ("on-movement", "Pain on movement"),
                ("at-night", "Pain at night")]


def body_regions(v):
    back = [("back", "Back")] if v < 3 else [("upper-back", "Upper back"),
                                             ("lower-back", "Lower back")]
    return ([("neck", "Neck"), ("shoulder", "Shoulder")] + back +
            [("hip", "Hip"), ("knee", "Knee"), ("ankle-foot", "Ankle and foot")])


def lists(v):
    return {"session-type": SESSION_TYPE, "body-region": body_regions(v),
            "exercise": EXERCISE, "pain-context": PAIN_CONTEXT}


DISPLAY = {}
for _v in (1, 3):
    for _cs, _codes in lists(_v).items():
        for _c, _d in _codes:
            DISPLAY[(_cs, _c)] = _d


def cc(cs, code, display=None):
    """A CodeableConcept with one coding of one of the guide's code systems."""
    d = display or DISPLAY.get((cs, code))
    coding = {"system": CS + cs, "code": code}
    if d:
        coding["display"] = d
    return {"coding": [coding]}


def ref(t, i):
    return {"reference": "%s/%s" % (t, i)}


CAT_SNOMED = {"coding": [{"system": SNOMED, "code": "91251008",
                          "display": "Physical therapy procedure"}]}
CAT_SURVEY = {"coding": [{"system": OBSCAT, "code": "survey", "display": "Survey"}]}
CODE_PAIN = {"coding": [{"system": LOINC, "code": "72514-3",
                         "display": "Pain severity - 0-10 verbal numeric rating [Score] - Reported"}]}

# ---------------------------------------------------------------- builders


def session(v, stype="treatment", body=("knee",), outcome=None, note=None,
            start="2026-03-02T09:00:00Z", end="2026-03-02T09:45:00Z",
            reviewed=True, num="S-26-0100", patient="pat-001", pract="pr-01",
            loc="room-1"):
    r = {"resourceType": "Procedure", "id": "x",
         "meta": {"profile": [P_SESSION]},
         "extension": [{"url": EXT_REVIEWED, "valueBoolean": reviewed}],
         "identifier": [{"system": SID, "value": num}],
         "status": "completed",
         "code": cc("session-type", stype),
         "subject": ref("Patient", patient),
         "performedPeriod": {"start": start, "end": end},
         "performer": [{"actor": ref("Practitioner", pract)}]}
    if v >= 2:
        r["location"] = ref("Location", loc)
    if body:
        r["bodySite"] = [cc("body-region", b) for b in body]
    if outcome:
        r["outcome"] = {"text": outcome}
    if note:
        r["note"] = [{"text": note}]
    return r


def rx(v, ex="squat", body=None, authored="2026-03-02", start="2026-03-02",
       end="2026-04-13", reps=10, sets=3, instr=None, unit=True,
       patient="pat-001", pract="pr-01"):
    q = {"value": reps, "system": UCUM, "code": "{repetitions}"}
    if unit:
        q["unit"] = "repetitions"
    r = {"resourceType": "ServiceRequest", "id": "x",
         "meta": {"profile": [P_RX]},
         "extension": [{"url": EXT_SETS, "valueInteger": sets}],
         "status": "active", "intent": "order",
         "category": [copy.deepcopy(CAT_SNOMED)],
         "code": cc("exercise", ex),
         "subject": ref("Patient", patient),
         "occurrencePeriod": {"start": start},
         "authoredOn": authored,
         "requester": ref("Practitioner", pract),
         "quantityQuantity": q}
    if end:
        r["occurrencePeriod"]["end"] = end
    if body:
        r["bodySite"] = [cc("body-region", body)]
    if instr:
        r["patientInstruction"] = instr
    return r


def pain(v, comps=(("at-rest", 2), ("on-movement", 5)),
         when="2026-03-02T09:10:00Z", sess="sess-0100", performer="pr-01",
         body=None, note=None, patient="pat-001"):
    r = {"resourceType": "Observation", "id": "x",
         "meta": {"profile": [P_PAIN]},
         "status": "final",
         "category": [copy.deepcopy(CAT_SURVEY)],
         "code": copy.deepcopy(CODE_PAIN),
         "subject": ref("Patient", patient),
         "effectiveDateTime": when,
         "partOf": [ref("Procedure", sess)],
         "component": [{"code": cc("pain-context", c), "valueInteger": n}
                       for c, n in comps]}
    if performer:
        r["performer"] = [ref("Practitioner", performer)]
    if body:
        r["bodySite"] = cc("body-region", body)
    if note:
        r["note"] = [{"text": note}]
    return r

# ------------------------------------------------------- model of the brief


def is_cc(x, cs, codes):
    if not isinstance(x, dict) or not x.get("coding"):
        return False
    return all(c.get("system") == CS + cs and c.get("code") in codes
               for c in x["coding"])


def first_code(x):
    try:
        return x["coding"][0]["code"]
    except (KeyError, IndexError, TypeError):
        return None


def ref_ok(x, t):
    return (isinstance(x, dict) and isinstance(x.get("reference"), str)
            and re.fullmatch(t + r"/[A-Za-z0-9\-.]{1,64}", x["reference"]) is not None)


def is_date(s):
    return isinstance(s, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) is not None


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fixed(x, system, code):
    return (isinstance(x, dict) and bool(x.get("coding")) and
            all(c.get("system") == system and c.get("code") == code for c in x["coding"]))


def ext_faults(r, url, vtype, f, name):
    ext = [e for e in r.get("extension", []) if e.get("url") == url]
    if not ext:
        f.append(name + "-missing")
        return None
    if len(ext) > 1:
        f.append(name + "-count")
        return None
    keys = [k for k in ext[0] if k.startswith("value")]
    if keys != [vtype]:
        f.append(name + "-type")
        return None
    return ext[0][vtype]


def faults_session(r, v):
    L = {k: [c for c, _ in cs] for k, cs in lists(v).items()}
    f = []
    ext_faults(r, EXT_REVIEWED, "valueBoolean", f, "reviewed")
    ids = r.get("identifier", [])
    if not ids:
        f.append("identifier-missing")
    elif len(ids) > 1:
        f.append("identifier-count")
    else:
        if ids[0].get("system") != SID:
            f.append("identifier-system")
        if not ids[0].get("value"):
            f.append("identifier-value")
    if r.get("status") != "completed":
        f.append("status")
    if "code" not in r:
        f.append("code-missing")
    elif not is_cc(r["code"], "session-type", L["session-type"]):
        f.append("code-list")
    if not ref_ok(r.get("subject"), "Patient"):
        f.append("subject")
    if [k for k in r if k.startswith("performed") and k != "performedPeriod"]:
        f.append("performed-type")
    elif "performedPeriod" not in r:
        f.append("performed-missing")
    else:
        p = r["performedPeriod"]
        if "start" not in p:
            f.append("start-missing")
        if "end" not in p:
            f.append("end-missing")
        if "start" in p and "end" in p and not dt(p["end"]) > dt(p["start"]):
            f.append("rule2")
    perf = r.get("performer", [])
    if not perf:
        f.append("performer-missing")
    elif len(perf) > 1:
        f.append("performer-count")
    elif not ref_ok(perf[0].get("actor"), "Practitioner"):
        f.append("performer-type")
    if v >= 2 and not ref_ok(r.get("location"), "Location"):
        f.append("location")
    bs = r.get("bodySite", [])
    for b in bs:
        if not is_cc(b, "body-region", L["body-region"]):
            f.append("body-list")
    code = first_code(r.get("code"))
    if code == "discharge" and not r.get("outcome", {}).get("text"):
        f.append("rule1")
    if v >= 3 and code == "initial-assessment" and not bs:
        f.append("rule8")
    return f


def faults_rx(r, v):
    L = {k: [c for c, _ in cs] for k, cs in lists(v).items()}
    f = []
    sets = ext_faults(r, EXT_SETS, "valueInteger", f, "sets")
    if sets is not None and not 1 <= sets <= 5:
        f.append("rule5")
    if r.get("status") != "active":
        f.append("status")
    if r.get("intent") != "order":
        f.append("intent")
    cat = r.get("category", [])
    if not cat:
        f.append("category-missing")
    elif len(cat) > 1:
        f.append("category-count")
    elif not fixed(cat[0], SNOMED, "91251008"):
        f.append("category-value")
    if "code" not in r:
        f.append("code-missing")
    elif not is_cc(r["code"], "exercise", L["exercise"]):
        f.append("code-list")
    if not ref_ok(r.get("subject"), "Patient"):
        f.append("subject")
    a = r.get("authoredOn")
    if a is None:
        f.append("authored-missing")
    elif not is_date(a):
        f.append("rule4-authored")
    if "requester" not in r:
        f.append("requester-missing")
    elif not ref_ok(r["requester"], "Practitioner"):
        f.append("requester-type")
    if [k for k in r if k.startswith("occurrence") and k != "occurrencePeriod"]:
        f.append("occurrence-type")
    elif "occurrencePeriod" not in r:
        f.append("occurrence-missing")
    else:
        p = r["occurrencePeriod"]
        if "start" not in p:
            f.append("start-missing")
        elif not is_date(p["start"]):
            f.append("rule4-start")
        elif is_date(a) and p["start"] < a:
            f.append("rule3")
        if "end" in p and not is_date(p["end"]):
            f.append("rule4-end")
    if [k for k in r if k.startswith("quantity") and k != "quantityQuantity"]:
        f.append("quantity-type")
    elif "quantityQuantity" not in r:
        f.append("quantity-missing")
    else:
        q = r["quantityQuantity"]
        if q.get("system") != UCUM or q.get("code") != "{repetitions}":
            f.append("quantity-unit")
        if "value" not in q:
            f.append("quantity-value-missing")
        elif not 1 <= q["value"] <= 30:
            f.append("rule6")
    bs = r.get("bodySite", [])
    if len(bs) > 1:
        f.append("body-count")
    for b in bs:
        if not is_cc(b, "body-region", L["body-region"]):
            f.append("body-list")
    return f


def faults_pain(r, v):
    L = {k: [c for c, _ in cs] for k, cs in lists(v).items()}
    f = []
    if r.get("status") != "final":
        f.append("status")
    cat = r.get("category", [])
    if not cat:
        f.append("category-missing")
    elif len(cat) > 1:
        f.append("category-count")
    elif not fixed(cat[0], OBSCAT, "survey"):
        f.append("category-value")
    if not fixed(r.get("code"), LOINC, "72514-3"):
        f.append("code-value")
    if "subject" not in r:
        f.append("subject-missing")
    elif not ref_ok(r["subject"], "Patient"):
        f.append("subject-type")
    if [k for k in r if k.startswith("effective") and k != "effectiveDateTime"]:
        f.append("effective-type")
    elif "effectiveDateTime" not in r:
        f.append("effective-missing")
    po = r.get("partOf", [])
    if not po:
        f.append("partof-missing")
    elif len(po) > 1:
        f.append("partof-count")
    elif not ref_ok(po[0], "Procedure"):
        f.append("partof-type")
    perf = r.get("performer", [])
    if len(perf) > 1:
        f.append("performer-count")
    for p in perf:
        if not ref_ok(p, "Practitioner"):
            f.append("performer-type")
    if [k for k in r if k.startswith("value")]:
        f.append("value-given")
    count = {}
    for c in r.get("component", []):
        if not is_cc(c.get("code"), "pain-context", L["pain-context"]):
            f.append("component-code")
        else:
            k = first_code(c["code"])
            count[k] = count.get(k, 0) + 1
        keys = [k for k in c if k.startswith("value")]
        if keys and keys != ["valueInteger"]:
            f.append("component-type")
        elif not keys:
            f.append("component-value-missing")
        elif not 0 <= c["valueInteger"] <= 10:
            f.append("rule7")
    if count.get("at-rest", 0) == 0:
        f.append("at-rest-missing")
    for k, n in count.items():
        if n > 1:
            f.append(k + "-count")
    if "bodySite" in r and not is_cc(r["bodySite"], "body-region", L["body-region"]):
        f.append("body-list")
    return f


def faults(r, v):
    prof = r["meta"]["profile"][0]
    return {P_SESSION: faults_session, P_RX: faults_rx, P_PAIN: faults_pain}[prof](r, v)

# ------------------------------------------------------ conforming records

OUTCOMES = ["Pain eased; full squat without pain.", "Range of movement improved by 20 degrees.",
            "Goals met; patient manages the home programme alone.",
            "Walking without a stick; discharged to self-management."]
NOTES = ["Patient arrived late.", "Heat pack applied before exercise.",
         "Patient asked for a written copy of the programme."]
INSTR = ["Do the exercise slowly; stop if pain rises above 5 out of 10.",
         "Hold each repetition for two seconds.", "Morning and evening."]


def session_pos(v, i):
    B = [c for c, _ in body_regions(v)]
    stype = SESSION_TYPE[i % 4][0]
    k = i % 3
    body = [] if k == 0 else [B[(i // 3) % len(B)]] if k == 1 else \
        [B[(i // 3) % len(B)], B[(i // 3 + 3) % len(B)]]
    if v >= 3 and stype == "initial-assessment" and not body:
        body = [B[i % len(B)]]
    outcome = OUTCOMES[i % 4] if stype == "discharge" or (i // 4) % 2 == 1 else None
    note = NOTES[i % 3] if (i // 2) % 3 == 0 else None
    day = 2 + i % 26
    hour = 8 + i % 9
    start = datetime(2026, 3, day, hour, (i % 4) * 15)
    end = start + timedelta(minutes=[30, 45, 60][i % 3])
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return session(v, stype, body, outcome, note, start.strftime(fmt), end.strftime(fmt),
                   reviewed=(i % 5 != 2), num="S-26-%04d" % (1000 + i),
                   patient="pat-%03d" % (i % 12 + 1), pract="pr-%02d" % (i % 4 + 1),
                   loc=["room-1", "room-2", "gym", "home-visit"][i % 4])


def rx_pos(v, i):
    B = [c for c, _ in body_regions(v)]
    ex = EXERCISE[i % 8][0]
    body = None if i % 3 == 0 else B[(i // 3) % len(B)]
    authored = date(2026, 3, 2) + timedelta(days=i % 25)
    start = authored if i % 2 == 0 else authored + timedelta(days=i % 5 + 1)
    end = None if i % 4 == 3 else start + timedelta(days=42)
    return rx(v, ex, body, authored.isoformat(), start.isoformat(),
              end.isoformat() if end else None,
              reps=[1, 8, 10, 12, 15, 20, 30][i % 7], sets=1 + i % 5,
              instr=INSTR[i % 3] if (i // 2) % 2 == 0 else None, unit=(i % 2 == 0),
              patient="pat-%03d" % (i % 12 + 1), pract="pr-%02d" % (i % 4 + 1))


def pain_pos(v, i):
    B = [c for c, _ in body_regions(v)]
    pattern = [["at-rest"], ["at-rest", "on-movement"], ["at-rest", "at-night"],
               ["at-rest", "on-movement", "at-night"]][i % 4]
    val = {"at-rest": i % 11, "on-movement": (i * 3 + 4) % 11, "at-night": 10 - i % 11}
    when = datetime(2026, 3, 2 + i % 26, 8 + i % 9, 5)
    return pain(v, [(c, val[c]) for c in pattern], when.strftime("%Y-%m-%dT%H:%M:%SZ"),
                sess="sess-%04d" % (1000 + i), performer=None if i % 3 == 2 else "pr-%02d" % (i % 4 + 1),
                body=None if i % 2 == 0 else B[(i // 2) % len(B)],
                note="Patient rated pain on the 0-10 scale." if i % 5 == 4 else None,
                patient="pat-%03d" % (i % 12 + 1))

# --------------------------------------------------- non-conforming records


def pop(*path):
    def m(r):
        x = r
        for p in path[:-1]:
            x = x[p]
        del x[path[-1]]
    return m


def setv(path, value):
    def m(r):
        x = r
        for p in path[:-1]:
            x = x[p]
        x[path[-1]] = copy.deepcopy(value)
    return m


def seq(*ms):
    def m(r):
        for f in ms:
            f(r)
    return m


def negatives(v):
    S = lambda: session(v)
    R = lambda: rx(v)
    O = lambda: pain(v)
    n = []

    def add(build, about, why, m):
        r = build()
        m(r)
        n.append((about, why, r))

    # ---- treatment session
    add(S, "session without identifier", "Session number (identifier) is required", pop("identifier"))
    add(S, "session with two identifiers", "Exactly one identifier is allowed",
        lambda r: r["identifier"].append({"system": SID, "value": "S-26-0999"}))
    add(S, "session identifier of another system",
        "The identifier's system must be " + SID,
        setv(["identifier", 0, "system"], BASE + "/sid/booking-number"))
    add(S, "session identifier without value", "The identifier's value is required",
        pop("identifier", 0, "value"))
    add(S, "session status in-progress", "status is fixed to completed",
        setv(["status"], "in-progress"))
    add(S, "session without session type", "Session type (code) is required", pop("code"))
    add(S, "session type not in list", "Session type must be a code of the session-type list",
        setv(["code"], cc("session-type", "hydrotherapy", "Hydrotherapy")))
    add(S, "session type code under body-region system",
        "Session type must be a code of the session-type list, under its system",
        setv(["code"], {"coding": [{"system": CS + "body-region", "code": "treatment"}]}))
    add(S, "session subject is a Group", "subject must reference a Patient",
        setv(["subject"], ref("Group", "grp-01")))
    add(S, "session without performedPeriod", "Session time (performedPeriod) is required",
        pop("performedPeriod"))
    add(S, "session time as performedDateTime", "Session time must be a performedPeriod",
        seq(pop("performedPeriod"), setv(["performedDateTime"], "2026-03-02T09:00:00Z")))
    add(S, "session period without end", "performedPeriod.end is required",
        pop("performedPeriod", "end"))
    add(S, "session period without start", "performedPeriod.start is required",
        pop("performedPeriod", "start"))
    add(S, "session without performer", "Therapist (performer) is required", pop("performer"))
    add(S, "session with two performers", "Exactly one performer is allowed",
        lambda r: r["performer"].append({"actor": ref("Practitioner", "pr-02")}))
    add(S, "session performer is a PractitionerRole", "performer.actor must reference a Practitioner",
        setv(["performer", 0, "actor"], ref("PractitionerRole", "role-01")))
    add(S, "session body region not in list", "bodySite must be a code of the body-region list",
        setv(["bodySite"], [cc("body-region", "wrist", "Wrist")]))
    add(S, "session body region under exercise system",
        "bodySite must be a code of the body-region list, under its system",
        setv(["bodySite"], [{"coding": [{"system": CS + "exercise", "code": "knee"}]}]))
    add(S, "session without reviewed extension",
        "Extension home-programme-reviewed is required", pop("extension"))
    add(S, "session reviewed extension as valueString",
        "home-programme-reviewed takes a valueBoolean",
        setv(["extension"], [{"url": EXT_REVIEWED, "valueString": "yes"}]))
    add(S, "session reviewed extension twice", "home-programme-reviewed is allowed once",
        lambda r: r["extension"].append({"url": EXT_REVIEWED, "valueBoolean": False}))
    add(S, "discharge session without outcome", "Rule 1: a discharge session requires outcome.text",
        setv(["code"], cc("session-type", "discharge")))
    add(S, "session ends when it starts", "Rule 2: performedPeriod.end must be later than start",
        setv(["performedPeriod", "end"], "2026-03-02T09:00:00Z"))
    # ---- exercise prescription
    add(R, "prescription status draft", "status is fixed to active", setv(["status"], "draft"))
    add(R, "prescription intent plan", "intent is fixed to order", setv(["intent"], "plan"))
    add(R, "prescription without category", "category is required", pop("category"))
    add(R, "prescription category other SNOMED code",
        "category is fixed to SNOMED CT 91251008",
        setv(["category"], [{"coding": [{"system": SNOMED, "code": "386053000",
                                         "display": "Evaluation procedure"}]}]))
    add(R, "prescription with two categories", "Exactly one category is allowed",
        lambda r: r["category"].append(copy.deepcopy(CAT_SNOMED)))
    add(R, "prescription without exercise", "Exercise (code) is required", pop("code"))
    add(R, "prescription exercise not in list", "Exercise must be a code of the exercise list",
        setv(["code"], cc("exercise", "lunge", "Lunge")))
    add(R, "prescription exercise under session-type system",
        "Exercise must be a code of the exercise list, under its system",
        setv(["code"], {"coding": [{"system": CS + "session-type", "code": "squat"}]}))
    add(R, "prescription subject is a Group", "subject must reference a Patient",
        setv(["subject"], ref("Group", "grp-01")))
    add(R, "prescription without authoredOn", "Prescribed on (authoredOn) is required",
        pop("authoredOn"))
    add(R, "prescription authoredOn with time", "Rule 4: authoredOn is a date without time",
        seq(setv(["authoredOn"], "2026-03-02T11:30:00Z"),
            setv(["occurrencePeriod", "start"], "2026-03-05")))
    add(R, "prescription without requester", "Prescriber (requester) is required", pop("requester"))
    add(R, "prescription requester is an Organization", "requester must reference a Practitioner",
        setv(["requester"], ref("Organization", "org-01")))
    add(R, "prescription without occurrencePeriod", "Programme period (occurrencePeriod) is required",
        pop("occurrencePeriod"))
    add(R, "prescription period as occurrenceDateTime", "Programme period must be an occurrencePeriod",
        seq(pop("occurrencePeriod"), setv(["occurrenceDateTime"], "2026-03-02")))
    add(R, "prescription period without start", "occurrencePeriod.start is required",
        pop("occurrencePeriod", "start"))
    add(R, "prescription period start with time", "Rule 4: occurrencePeriod.start is a date without time",
        setv(["occurrencePeriod", "start"], "2026-03-04T10:00:00Z"))
    add(R, "prescription period end with time", "Rule 4: occurrencePeriod.end is a date without time",
        setv(["occurrencePeriod", "end"], "2026-04-13T18:00:00Z"))
    add(R, "prescription without repetitions", "Repetitions per set (quantityQuantity) is required",
        pop("quantityQuantity"))
    add(R, "prescription repetitions as quantityRange", "Repetitions per set must be a quantityQuantity",
        seq(pop("quantityQuantity"),
            setv(["quantityRange"], {"low": {"value": 8, "system": UCUM, "code": "{repetitions}"},
                                     "high": {"value": 12, "system": UCUM, "code": "{repetitions}"}})))
    add(R, "prescription repetitions with other unit code",
        "quantityQuantity code is fixed to {repetitions} (UCUM)",
        setv(["quantityQuantity"], {"value": 10, "unit": "sets", "system": UCUM, "code": "{sets}"}))
    add(R, "prescription with 0 repetitions", "Rule 6: repetitions between 1 and 30",
        setv(["quantityQuantity", "value"], 0))
    add(R, "prescription with 31 repetitions", "Rule 6: repetitions between 1 and 30",
        setv(["quantityQuantity", "value"], 31))
    add(R, "prescription without sets extension", "Extension exercise-sets is required", pop("extension"))
    add(R, "prescription sets as valueString", "exercise-sets takes a valueInteger",
        setv(["extension"], [{"url": EXT_SETS, "valueString": "3"}]))
    add(R, "prescription with 0 sets", "Rule 5: sets between 1 and 5",
        setv(["extension", 0, "valueInteger"], 0))
    add(R, "prescription with 6 sets", "Rule 5: sets between 1 and 5",
        setv(["extension", 0, "valueInteger"], 6))
    add(R, "prescription sets extension twice", "exercise-sets is allowed once",
        lambda r: r["extension"].append({"url": EXT_SETS, "valueInteger": 2}))
    add(R, "prescription starts before authoredOn", "Rule 3: occurrencePeriod.start not before authoredOn",
        setv(["occurrencePeriod", "start"], "2026-03-01"))
    add(R, "prescription body region not in list", "bodySite must be a code of the body-region list",
        setv(["bodySite"], [cc("body-region", "elbow", "Elbow")]))
    add(R, "prescription with two body regions", "At most one bodySite is allowed",
        setv(["bodySite"], [cc("body-region", "knee"), cc("body-region", "hip")]))
    # ---- pain reading
    add(O, "pain reading status preliminary", "status is fixed to final",
        setv(["status"], "preliminary"))
    add(O, "pain reading without category", "category is required", pop("category"))
    add(O, "pain reading category exam", "category is fixed to observation-category survey",
        setv(["category"], [{"coding": [{"system": OBSCAT, "code": "exam", "display": "Exam"}]}]))
    add(O, "pain reading with two categories", "Exactly one category is allowed",
        lambda r: r["category"].append(copy.deepcopy(CAT_SURVEY)))
    add(O, "pain reading other LOINC code", "code is fixed to LOINC 72514-3",
        setv(["code"], {"coding": [{"system": LOINC, "code": "38208-5",
                                    "display": "Pain severity - Reported"}]}))
    add(O, "pain reading without subject", "Patient (subject) is required", pop("subject"))
    add(O, "pain reading subject is a Group", "subject must reference a Patient",
        setv(["subject"], ref("Group", "grp-01")))
    add(O, "pain reading without effectiveDateTime", "Taken at (effectiveDateTime) is required",
        pop("effectiveDateTime"))
    add(O, "pain reading time as effectivePeriod", "Taken at must be an effectiveDateTime",
        seq(pop("effectiveDateTime"),
            setv(["effectivePeriod"], {"start": "2026-03-02T09:10:00Z", "end": "2026-03-02T09:12:00Z"})))
    add(O, "pain reading without partOf", "Session (partOf) is required", pop("partOf"))
    add(O, "pain reading partOf an Immunization", "partOf must reference a Procedure",
        setv(["partOf"], [ref("Immunization", "imm-01")]))
    add(O, "pain reading partOf two sessions", "Exactly one partOf is allowed",
        lambda r: r["partOf"].append(ref("Procedure", "sess-0101")))
    add(O, "pain reading performer is the Patient", "performer must reference a Practitioner",
        setv(["performer"], [ref("Patient", "pat-001")]))
    add(O, "pain reading with two performers", "At most one performer is allowed",
        lambda r: r["performer"].append(ref("Practitioner", "pr-02")))
    add(O, "pain reading without at-rest score", "The at-rest component is required",
        setv(["component"], [{"code": cc("pain-context", "on-movement"), "valueInteger": 5},
                             {"code": cc("pain-context", "at-night"), "valueInteger": 3}]))
    add(O, "pain reading with two at-rest scores", "The at-rest component is allowed once",
        lambda r: r["component"].append({"code": cc("pain-context", "at-rest"), "valueInteger": 4}))
    add(O, "pain reading with two on-movement scores", "The on-movement component is allowed once",
        lambda r: r["component"].append({"code": cc("pain-context", "on-movement"), "valueInteger": 6}))
    add(O, "pain score context not in list", "component.code must be a code of the pain-context list",
        lambda r: r["component"].append({"code": cc("pain-context", "at-work", "Pain at work"),
                                         "valueInteger": 4}))
    add(O, "pain score context under session-type system",
        "component.code must be a code of the pain-context list, under its system",
        setv(["component", 1, "code"], {"coding": [{"system": CS + "session-type", "code": "on-movement"}]}))
    add(O, "pain score as valueString", "component value must be a valueInteger",
        seq(pop("component", 0, "valueInteger"), setv(["component", 0, "valueString"], "2")))
    add(O, "pain score without value", "component valueInteger is required",
        pop("component", 0, "valueInteger"))
    add(O, "pain score 11", "Rule 7: each score between 0 and 10",
        setv(["component", 0, "valueInteger"], 11))
    add(O, "pain score -1", "Rule 7: each score between 0 and 10",
        setv(["component", 1, "valueInteger"], -1))
    add(O, "pain reading with a top-level value", "value[x] must not be given",
        setv(["valueInteger"], 4))
    add(O, "pain reading body region not in list", "bodySite must be a code of the body-region list",
        setv(["bodySite"], cc("body-region", "wrist", "Wrist")))

    # ---- v2: location of the session
    if v >= 2:
        for i in range(10 if v == 2 else 2):
            r = session_pos(v, 3 * i + 1)
            del r["location"]
            n.append(("session without location", "Location (location) is required", r))
    # ---- v3: body-region list and rule 8
    if v >= 3:
        add(lambda: session(v, body=("back",)), "session body region back (withdrawn)",
            "bodySite must be a code of the body-region list (back is withdrawn)", lambda r: None)
        add(lambda: rx(v, body="back"), "prescription body region back (withdrawn)",
            "bodySite must be a code of the body-region list (back is withdrawn)", lambda r: None)
        add(lambda: pain(v, body="back"), "pain reading body region back (withdrawn)",
            "bodySite must be a code of the body-region list (back is withdrawn)", lambda r: None)
        add(lambda: session(v, "initial-assessment", body=()), "initial assessment without body region",
            "Rule 8: an initial assessment requires at least one bodySite", lambda r: None)
        add(lambda: session(v, "initial-assessment", body=(), note="Patient prefers mornings.",
                            reviewed=False),
            "initial assessment with note but no body region",
            "Rule 8: an initial assessment requires at least one bodySite", lambda r: None)
        add(lambda: session(v, "initial-assessment", body=(), outcome="Plan agreed."),
            "initial assessment with outcome but no body region",
            "Rule 8: an initial assessment requires at least one bodySite", lambda r: None)
    return n


def about_pos(r):
    t = r["resourceType"]
    if t == "Procedure":
        return "session: %s, %d body regions%s" % (
            first_code(r["code"]), len(r.get("bodySite", [])),
            ", outcome" if "outcome" in r else "")
    if t == "ServiceRequest":
        return "prescription: %s, %d sets x %s reps%s" % (
            first_code(r["code"]), r["extension"][0]["valueInteger"],
            r["quantityQuantity"]["value"], "" if "end" in r["occurrencePeriod"] else ", open-ended")
    return "pain reading: %s" % ", ".join(first_code(c["code"]) for c in r["component"])


def coverage(pos, v):
    """Every code of every list and every optional item, given and left out."""
    seen = set()
    for r in pos:
        for path in (["code"], ["bodySite"], ["component"]):
            x = r.get(path[0])
            items = x if isinstance(x, list) else [x] if x else []
            for it in items:
                c = it.get("code", it) if path[0] == "component" else it
                seen.add((c["coding"][0]["system"].rsplit("/", 1)[-1], c["coding"][0]["code"]))
    for cs, codes in lists(v).items():
        for c, _ in codes:
            assert (cs, c) in seen, (cs, c)
    opt = {"Procedure": ["bodySite", "outcome", "note"],
           "ServiceRequest": ["bodySite", "patientInstruction"],
           "Observation": ["performer", "bodySite", "note"]}
    for t, keys in opt.items():
        rs = [r for r in pos if r["resourceType"] == t]
        for k in keys:
            assert any(k in r for r in rs) and any(k not in r for r in rs), (t, k)
    rxs = [r for r in pos if r["resourceType"] == "ServiceRequest"]
    assert any("end" in r["occurrencePeriod"] for r in rxs)
    assert any("end" not in r["occurrencePeriod"] for r in rxs)
    assert any(r["occurrencePeriod"]["start"] == r["authoredOn"] for r in rxs)
    assert any(r["occurrencePeriod"]["start"] > r["authoredOn"] for r in rxs)
    for b in (1, 5):
        assert any(r["extension"][0]["valueInteger"] == b for r in rxs)
    for b in (1, 30):
        assert any(r["quantityQuantity"]["value"] == b for r in rxs)
    obs = [r for r in pos if r["resourceType"] == "Observation"]
    vals = {c["valueInteger"] for r in obs for c in r["component"]}
    assert 0 in vals and 10 in vals
    ses = [r for r in pos if r["resourceType"] == "Procedure"]
    assert any(first_code(r["code"]) != "discharge" and "outcome" in r for r in ses)
    assert any(first_code(r["code"]) != "discharge" and "outcome" not in r for r in ses)
    assert any(r["extension"][0]["valueBoolean"] is False for r in ses)


def main():
    neg = negatives(V)
    n_pos = round(len(neg) * 1.5)
    per = [n_pos // 3 + (1 if k < n_pos % 3 else 0) for k in range(3)]
    pos = ([session_pos(V, i) for i in range(per[0])] +
           [rx_pos(V, i) for i in range(per[1])] +
           [pain_pos(V, i) for i in range(per[2])])
    coverage(pos, V)

    cases = []
    for r in pos:
        assert faults(r, V) == [], (faults(r, V), r)
        cases.append({"about": about_pos(r), "conforms": True, "why": "", "resource": r})
    for about, why, r in neg:
        fl = faults(r, V)
        assert len(fl) == 1, (about, fl)
        cases.append({"about": about, "conforms": False, "why": why, "resource": r})

    random.Random(4100 + V).shuffle(cases)
    out = []
    prefix = {"Procedure": "sess", "ServiceRequest": "rx", "Observation": "pain"}
    n_change = 0
    for k, c in enumerate(cases, 1):
        r = c["resource"]
        r["id"] = "%s-%03d" % (prefix[r["resourceType"]], k)
        change = V > 1 and (faults(r, V - 1) == []) != c["conforms"]
        n_change += change
        out.append({"id": "r%02d" % k, "about": c["about"], "change": change,
                     "conforms": c["conforms"], "why": c["why"], "resource": r})
    if V > 1:
        assert n_change >= 10, n_change
    with open(os.path.join(HERE, "cases.json"), "w") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print("v%d: %d cases, %d conform, %d change" % (
        V, len(out), sum(c["conforms"] for c in out), n_change))


if __name__ == "__main__":
    main()
