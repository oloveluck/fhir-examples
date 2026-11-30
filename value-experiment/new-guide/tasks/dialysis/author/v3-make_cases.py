#!/usr/bin/env python3
"""Generate cases.json for one version of the home haemodialysis brief.

Usage:  python3 make_cases.py [v1|v2|v3]
With no argument the version is taken from the name of the directory the
script sits in (each of v1/, v2/, v3/ holds a copy) and cases.json is
written next to it.  With an argument, cases.json is written to ./<version>/.

Besides building the records, the script holds an independent checker of the
brief (check()) and asserts that every conforming record passes it and every
non-conforming record breaks exactly one requirement.
"""
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 1:
    VNAME = sys.argv[1]
    OUTDIR = os.path.join(os.getcwd(), VNAME)
else:
    VNAME = os.path.basename(HERE)
    OUTDIR = HERE
V = int(VNAME.lstrip("v"))
assert V in (1, 2, 3), VNAME

BASE = "http://example.org/fhir/dialysis"


def SD(i):
    return f"{BASE}/StructureDefinition/{i}"


def CS(i):
    return f"{BASE}/CodeSystem/{i}"


SESSION, READING, COMPL = "home-hd-session", "hd-session-reading", "hd-complication"
SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"
SESSNUM = f"{BASE}/session-number"
MACHLOG = f"{BASE}/machine-log"
CS_ACCESS, CS_OUTCOME = CS("vascular-access"), CS("session-outcome")
CS_TIMING, CS_COMPL = CS("reading-timing"), CS("complication-type")
EXT_BFR, EXT_UF, EXT_SALINE = SD("blood-flow-rate"), SD("ultrafiltration-volume"), SD("saline-bolus")

ACCESS = {"avf": "Arteriovenous fistula", "avg": "Arteriovenous graft",
          "cvc": "Central venous catheter"}
OUTCOME = {"as-prescribed": "Completed as prescribed",
           "early-patient": "Ended early at the patient's request",
           "early-machine": "Ended early because of a machine fault",
           "early-clinical": "Ended early for a clinical reason"}
EARLY = ["early-patient", "early-machine", "early-clinical"]
TIMING = {"pre-dialysis": "Reading before the session",
          "post-dialysis": "Reading after the session"}
COMPLS = {"hypotension": "Symptomatic hypotension", "cramps": "Muscle cramps",
          "nausea-vomiting": "Nausea or vomiting",
          "circuit-clotting": "Clotting of the extracorporeal circuit",
          "access-bleeding": "Bleeding from the vascular access"}
NEW_V3 = {"nausea": "Nausea", "vomiting": "Vomiting", "chest-pain": "Chest pain"}
if V >= 3:
    del COMPLS["nausea-vomiting"]
    COMPLS.update(NEW_V3)

WEIGHT, SYS, DIA, HR = "29463-7", "8480-6", "8462-4", "8867-4"
COMP_UNIT = {WEIGHT: "kg", SYS: "mm[Hg]", DIA: "mm[Hg]", HR: "/min"}
SESSION_CODE, COMPL_CODE = "302497006", "116223007"


# ---------------------------------------------------------------- builders
def cc(system, code, display=None):
    c = {"system": system, "code": code}
    if display:
        c["display"] = display
    return {"coding": [c]}


def qty(v, code, unit=None):
    q = {"value": v, "system": UCUM, "code": code}
    if unit:
        q["unit"] = unit
    return q


def ts(day, h, m=0):
    return datetime(2026, 3, day, h, m, tzinfo=timezone.utc)


def iso(dt):
    return dt.isoformat()


NOTES = ["Lines primed without problems.", "Patient felt tired afterwards.",
         "Carer present throughout."]


def session(**kw):
    d = dict(outcome="as-prescribed", access="avf", day=2, start_h=8, dur=240,
             bfr=300, uf=1800, machlog=False, performer="Patient/pat-1",
             notes=0, display=False)
    d.update(kw)
    st = ts(d["day"], d["start_h"])
    r = {"resourceType": "Procedure", "id": "x", "meta": {"profile": [SD(SESSION)]}}
    ext = [{"url": EXT_BFR, "valueQuantity": qty(d["bfr"], "mL/min", "mL/min")}]
    if V >= 2:
        ext.append({"url": EXT_UF, "valueQuantity": qty(d["uf"], "mL", "mL")})
    r["extension"] = ext
    r["identifier"] = [{"system": SESSNUM, "value": f"HHD-{d['day']:02d}{d['start_h']:02d}"}]
    if d["machlog"]:
        r["identifier"].append({"system": MACHLOG, "value": f"NX-{4400 + d['day']}"})
    r["status"] = "completed" if d["outcome"] == "as-prescribed" else "stopped"
    r["code"] = cc(SNOMED, SESSION_CODE)
    r["subject"] = {"reference": "Patient/pat-1"}
    r["performedPeriod"] = {"start": iso(st), "end": iso(st + timedelta(minutes=d["dur"]))}
    r["performer"] = [{"actor": {"reference": d["performer"]}}]
    r["bodySite"] = [cc(CS_ACCESS, d["access"], ACCESS[d["access"]] if d["display"] else None)]
    r["outcome"] = cc(CS_OUTCOME, d["outcome"], OUTCOME[d["outcome"]] if d["display"] else None)
    if d["notes"]:
        r["note"] = [{"text": t} for t in NOTES[:d["notes"]]]
    return r


def comp(code, value, unit):
    return {"code": cc(LOINC, code), "valueQuantity": qty(value, unit)}


def reading(**kw):
    d = dict(timing="pre-dialysis", status="final", performer=None, pulse=True,
             notes=0, weight=72.4, sys=138, dia=82, hr=76, display=False, day=2, h=7)
    d.update(kw)
    r = {"resourceType": "Observation", "id": "x", "meta": {"profile": [SD(READING)]}}
    r["status"] = d["status"]
    r["category"] = [cc(OBSCAT, "procedure")]
    r["code"] = cc(CS_TIMING, d["timing"], TIMING[d["timing"]] if d["display"] else None)
    r["subject"] = {"reference": "Patient/pat-1"}
    r["partOf"] = [{"reference": f"Procedure/sess-{d['day']:02d}"}]
    r["effectiveDateTime"] = iso(ts(d["day"], d["h"], 45))
    if d["performer"]:
        r["performer"] = [{"reference": d["performer"]}]
    r["component"] = [comp(WEIGHT, d["weight"], "kg"), comp(SYS, d["sys"], "mm[Hg]"),
                      comp(DIA, d["dia"], "mm[Hg]")]
    if d["pulse"]:
        r["component"].append(comp(HR, d["hr"], "/min"))
    if d["notes"]:
        r["note"] = [{"text": t} for t in NOTES[:d["notes"]]]
    return r


def compl(**kw):
    d = dict(code="cramps", status="final", saline=None, notes=0, display=False, day=2, h=10)
    d.update(kw)
    r = {"resourceType": "Observation", "id": "x", "meta": {"profile": [SD(COMPL)]}}
    if d["saline"] is not None:
        r["extension"] = [{"url": EXT_SALINE, "valueQuantity": qty(d["saline"], "mL", "mL")}]
    r["status"] = d["status"]
    r["code"] = cc(SNOMED, COMPL_CODE)
    r["subject"] = {"reference": "Patient/pat-1"}
    r["partOf"] = [{"reference": f"Procedure/sess-{d['day']:02d}"}]
    r["effectiveDateTime"] = iso(ts(d["day"], d["h"], 20))
    r["valueCodeableConcept"] = cc(CS_COMPL, d["code"], COMPLS.get(d["code"]) if d["display"] else None)
    if d["notes"]:
        r["note"] = [{"text": t} for t in NOTES[:d["notes"]]]
    return r


BUILD = {"S": session, "R": reading, "C": compl}
PREFIX = {"S": "sess", "R": "rdg", "C": "cmp"}


# ---------------------------------------------------------------- checker
def one_coding(c, system, codes, what):
    if not isinstance(c, dict) or "coding" not in c:
        return [f"{what} missing"]
    cs = c["coding"]
    if len(cs) != 1:
        return [f"{what} must have exactly one coding"]
    if cs[0].get("system") != system or cs[0].get("code") not in codes:
        return [f"{what} code not allowed"]
    return []


def ref_ok(ref, types):
    return isinstance(ref, dict) and any(ref.get("reference", "").startswith(t + "/") for t in types)


def check_qty(q, code, lo, hi, what):
    if not isinstance(q, dict):
        return [f"{what} must be a Quantity"]
    if q.get("system") != UCUM or q.get("code") != code or "value" not in q:
        return [f"{what} unit wrong"]
    if lo is not None and not (lo <= q["value"] <= hi):
        return [f"{what} out of range"]
    return []


def check_ext(r, url, code, lo, hi, minn, what):
    xs = [x for x in r.get("extension", []) if x.get("url") == url]
    if len(xs) < minn:
        return [f"{what} missing"]
    if len(xs) > 1:
        return [f"{what} repeated"]
    if not xs:
        return []
    x = xs[0]
    if set(k for k in x if k.startswith("value")) != {"valueQuantity"}:
        return [f"{what} wrong type"]
    return check_qty(x["valueQuantity"], code, lo, hi, what)


def dt(s):
    return datetime.fromisoformat(s)


def check_session(r):
    e = []
    ids = r.get("identifier", [])
    sn = [i for i in ids if i.get("system") == SESSNUM]
    ml = [i for i in ids if i.get("system") == MACHLOG]
    if len(sn) != 1:
        e.append("session number count")
    if len(ml) > 1:
        e.append("machine log count")
    if len(sn) + len(ml) != len(ids):
        e.append("other identifier")
    if any("value" not in i for i in sn + ml):
        e.append("identifier value")
    if r.get("status") not in ("completed", "stopped"):
        e.append("status")
    e += one_coding(r.get("code"), SNOMED, {SESSION_CODE}, "code")
    if not ref_ok(r.get("subject"), ["Patient"]):
        e.append("subject")
    if "performedPeriod" not in r:
        e.append("performedPeriod missing")
    else:
        p = r["performedPeriod"]
        if "start" not in p or "end" not in p:
            e.append("period start/end")
        elif not dt(p["end"]) > dt(p["start"]):
            e.append("R1")
    pf = r.get("performer", [])
    if len(pf) != 1:
        e.append("performer count")
    elif not ref_ok(pf[0].get("actor"), ["Patient", "RelatedPerson"]):
        e.append("performer type")
    bs = r.get("bodySite", [])
    if len(bs) != 1:
        e.append("bodySite count")
    else:
        e += one_coding(bs[0], CS_ACCESS, ACCESS, "bodySite")
    oc = one_coding(r.get("outcome"), CS_OUTCOME, OUTCOME, "outcome")
    e += oc
    if not oc and r.get("status") in ("completed", "stopped"):
        early = r["outcome"]["coding"][0]["code"] in EARLY
        if early != (r["status"] == "stopped"):
            e.append("R2")
    e += check_ext(r, EXT_BFR, "mL/min", 150, 500, 1, "blood flow")
    if V >= 2:
        e += check_ext(r, EXT_UF, "mL", 0, 6000, 1, "UF volume")
    return e


def check_reading(r):
    e = []
    if r.get("status") not in ("final", "amended", "corrected"):
        e.append("status")
    cat = r.get("category", [])
    if len(cat) != 1:
        e.append("category count")
    else:
        e += one_coding(cat[0], OBSCAT, {"procedure"}, "category")
    e += one_coding(r.get("code"), CS_TIMING, TIMING, "code")
    if not ref_ok(r.get("subject"), ["Patient"]):
        e.append("subject")
    po = r.get("partOf", [])
    if len(po) != 1 or not ref_ok(po[0], ["Procedure"]):
        e.append("partOf")
    if set(k for k in r if k.startswith("effective")) != {"effectiveDateTime"}:
        e.append("effective")
    pf = r.get("performer", [])
    if len(pf) > 1:
        e.append("performer count")
    elif pf and not ref_ok(pf[0], ["Patient", "RelatedPerson"]):
        e.append("performer type")
    if any(k.startswith("value") for k in r):
        e.append("value at root")
    by = {}
    for c in r.get("component", []):
        cs = c["code"].get("coding", [])
        key = cs[0]["code"] if len(cs) == 1 and cs[0].get("system") == LOINC and cs[0].get("code") in COMP_UNIT else None
        by.setdefault(key, []).append(c)
    if None in by:
        e.append("other component")
    vals = {}
    for code, unit in COMP_UNIT.items():
        cs = by.get(code, [])
        need = 1 if code != HR else (1 if V >= 3 and r.get("code", {}).get("coding", [{}])[0].get("code") == "post-dialysis" else 0)
        if len(cs) < need:
            e.append(f"component {code} missing" + (" (R8)" if code == HR else ""))
        if len(cs) > 1:
            e.append(f"component {code} repeated")
        for c in cs[:1]:
            vk = [k for k in c if k.startswith("value")]
            if vk != ["valueQuantity"]:
                e.append(f"component {code} value")
            else:
                q = check_qty(c["valueQuantity"], unit, None, None, f"component {code}")
                e += q
                if not q:
                    vals[code] = c["valueQuantity"]["value"]
    if SYS in vals and DIA in vals and not vals[SYS] > vals[DIA]:
        e.append("R4")
    if WEIGHT in vals and not 20 <= vals[WEIGHT] <= 300:
        e.append("R5")
    return e


def check_compl(r):
    e = []
    if r.get("status") not in ("final", "amended"):
        e.append("status")
    e += one_coding(r.get("code"), SNOMED, {COMPL_CODE}, "code")
    if not ref_ok(r.get("subject"), ["Patient"]):
        e.append("subject")
    po = r.get("partOf", [])
    if len(po) != 1 or not ref_ok(po[0], ["Procedure"]):
        e.append("partOf")
    if set(k for k in r if k.startswith("effective")) != {"effectiveDateTime"}:
        e.append("effective")
    if set(k for k in r if k.startswith("value")) != {"valueCodeableConcept"}:
        e.append("value")
        vc = []
    else:
        vc = one_coding(r["valueCodeableConcept"], CS_COMPL, COMPLS, "value")
        e += vc
    sal = check_ext(r, EXT_SALINE, "mL", 50, 1000, 0, "saline")
    e += sal
    has_sal = any(x.get("url") == EXT_SALINE for x in r.get("extension", []))
    if has_sal and not vc and "value" not in e and r["valueCodeableConcept"]["coding"][0]["code"] != "hypotension":
        e.append("R6")
    return e


CHECK = {"Procedure": check_session, "Observation": None}


def check(r):
    prof = r["meta"]["profile"][0]
    return {SD(SESSION): check_session, SD(READING): check_reading,
            SD(COMPL): check_compl}[prof](r)


# ---------------------------------------------------------------- faults
def setp(path, value):
    def f(r):
        r[path] = value
    return f


def delp(path):
    def f(r):
        del r[path]
    return f


def ext_set(url, **kv):
    def f(r):
        for x in r["extension"]:
            if x["url"] == url:
                for k in [k for k in x if k.startswith("value")]:
                    del x[k]
                x.update(kv)
    return f


def ext_del(url):
    def f(r):
        r["extension"] = [x for x in r["extension"] if x["url"] != url]
        if not r["extension"]:
            del r["extension"]
    return f


def ext_dup(url):
    def f(r):
        x = [x for x in r["extension"] if x["url"] == url][0]
        r["extension"].append(json.loads(json.dumps(x)))
    return f


def comp_where(code, fn):
    def f(r):
        for c in r["component"]:
            if c["code"]["coding"][0]["code"] == code:
                fn(c)
    return f


def comp_del(code):
    def f(r):
        r["component"] = [c for c in r["component"] if c["code"]["coding"][0]["code"] != code]
    return f


def chain(*fs):
    def f(r):
        for g in fs:
            g(r)
    return f


def period_end(minutes_after_start):
    def f(r):
        st = dt(r["performedPeriod"]["start"])
        r["performedPeriod"]["end"] = iso(st + timedelta(minutes=minutes_after_start))
    return f


ALL = {1, 2, 3}
V2UP = {2, 3}
# (kind, about, why, builder kwargs, mutation, versions, change)
FAULTS = [
    # ---- session
    ("S", "session number identifier missing", "the session-number identifier is required",
     dict(machlog=True), lambda r: r.__setitem__("identifier", r["identifier"][1:]), ALL, False),
    ("S", "two session numbers", "only one session-number identifier is allowed", {},
     lambda r: r["identifier"].append({"system": SESSNUM, "value": "HHD-9999"}), ALL, False),
    ("S", "identifier of another system", "identifiers of other systems than session-number and machine-log are not allowed", {},
     lambda r: r["identifier"].append({"system": "http://example.org/fhir/other-ids", "value": "A-17"}), ALL, False),
    ("S", "two machine log numbers", "at most one machine-log identifier is allowed", dict(machlog=True),
     lambda r: r["identifier"].append({"system": MACHLOG, "value": "NX-0001"}), ALL, False),
    ("S", "session number without value", "every identifier must carry a value", {},
     lambda r: r["identifier"][0].pop("value"), ALL, False),
    ("S", "status in-progress", "status must be completed or stopped", {}, setp("status", "in-progress"), ALL, False),
    ("S", "status not-done", "status must be completed or stopped", dict(outcome="early-patient"), setp("status", "not-done"), ALL, False),
    ("S", "procedure code missing", "code is required (SNOMED CT 302497006)", {}, delp("code"), ALL, False),
    ("S", "procedure code changed", "code must be SNOMED CT 302497006", {},
     setp("code", cc(SNOMED, "71192002")), ALL, False),
    ("S", "procedure code under LOINC", "code must be SNOMED CT 302497006", {},
     setp("code", cc(LOINC, SESSION_CODE)), ALL, False),
    ("S", "procedure code with two codings", "code must have exactly one coding", {},
     lambda r: r["code"]["coding"].append({"system": SNOMED, "code": "265764009"}), ALL, False),
    ("S", "subject is a Group", "subject must reference a Patient", {},
     setp("subject", {"reference": "Group/home-hd-cohort"}), ALL, False),
    ("S", "performedDateTime instead of period", "performed must be a performedPeriod", {},
     lambda r: (r.pop("performedPeriod"), r.__setitem__("performedDateTime", "2026-03-02T08:00:00+00:00")), ALL, False),
    ("S", "period without end", "performedPeriod.end is required", {},
     lambda r: r["performedPeriod"].pop("end"), ALL, False),
    ("S", "period without start", "performedPeriod.start is required", {},
     lambda r: r["performedPeriod"].pop("start"), ALL, False),
    ("S", "performer missing", "performer is required", {}, delp("performer"), ALL, False),
    ("S", "performer is a Practitioner", "performer.actor must reference a Patient or RelatedPerson", {},
     setp("performer", [{"actor": {"reference": "Practitioner/nurse-3"}}]), ALL, False),
    ("S", "two performers", "only one performer is allowed", {},
     lambda r: r["performer"].append({"actor": {"reference": "RelatedPerson/carer-1"}}), ALL, False),
    ("S", "vascular access missing", "bodySite (vascular access) is required", {}, delp("bodySite"), ALL, False),
    ("S", "access code outside list", "bodySite code must be from the vascular-access list", {},
     setp("bodySite", [cc(CS_ACCESS, "pd-catheter")]), ALL, False),
    ("S", "access code under outcome system", "bodySite code must be in the vascular-access code system", {},
     setp("bodySite", [cc(CS_OUTCOME, "avf")]), ALL, False),
    ("S", "two vascular accesses", "only one bodySite is allowed", {},
     lambda r: r["bodySite"].append(cc(CS_ACCESS, "cvc")), ALL, False),
    ("S", "access with two codings", "bodySite must have exactly one coding", {},
     lambda r: r["bodySite"][0]["coding"].append({"system": CS_ACCESS, "code": "avg"}), ALL, False),
    ("S", "outcome missing", "outcome is required", {}, delp("outcome"), ALL, False),
    ("S", "outcome code outside list", "outcome code must be from the session-outcome list", {},
     setp("outcome", cc(CS_OUTCOME, "abandoned")), ALL, False),
    ("S", "outcome code under access system", "outcome code must be in the session-outcome code system", {},
     setp("outcome", cc(CS_ACCESS, "as-prescribed")), ALL, False),
    ("S", "blood flow rate missing", "the blood-flow-rate extension is required", {}, ext_del(EXT_BFR), ALL, False),
    ("S", "blood flow rate as string", "blood-flow-rate must carry a valueQuantity", {},
     ext_set(EXT_BFR, valueString="300 mL/min"), ALL, False),
    ("S", "blood flow rate twice", "only one blood-flow-rate extension is allowed", {}, ext_dup(EXT_BFR), ALL, False),
    ("S", "blood flow rate in mL/h", "blood-flow-rate must be in UCUM mL/min", {},
     ext_set(EXT_BFR, valueQuantity=qty(300, "mL/h", "mL/h")), ALL, False),
    ("S", "end before start", "rule 1: performedPeriod.end must be after start", {}, period_end(-30), ALL, False),
    ("S", "end equals start", "rule 1: performedPeriod.end must be after start", {}, period_end(0), ALL, False),
    ("S", "stopped but as-prescribed", "rule 2: a stopped session must have an ended-early outcome", {},
     setp("status", "stopped"), ALL, False),
    ("S", "completed but ended early", "rule 2: a completed session must have outcome as-prescribed", dict(outcome="early-machine", dur=100),
     setp("status", "completed"), ALL, False),
    ("S", "blood flow 120", "rule 3: blood flow rate must be 150 to 500 mL/min", dict(bfr=120), lambda r: None, ALL, False),
    ("S", "blood flow 520", "rule 3: blood flow rate must be 150 to 500 mL/min", dict(bfr=520), lambda r: None, ALL, False),
    ("S", "UF volume as string", "ultrafiltration-volume must carry a valueQuantity", {},
     ext_set(EXT_UF, valueString="1800 mL"), V2UP, False),
    ("S", "UF volume 6500", "ultrafiltration volume must be 0 to 6000 mL", dict(uf=6500), lambda r: None, V2UP, False),
    ("S", "UF volume negative", "ultrafiltration volume must be 0 to 6000 mL", dict(uf=-100), lambda r: None, V2UP, False),
    ("S", "UF volume in litres", "ultrafiltration-volume must be in UCUM mL", {},
     ext_set(EXT_UF, valueQuantity=qty(1.8, "L", "L")), V2UP, False),
    ("S", "UF volume twice", "only one ultrafiltration-volume extension is allowed", {}, ext_dup(EXT_UF), V2UP, False),
    # ---- reading
    ("R", "status preliminary", "status must be final, amended or corrected", {}, setp("status", "preliminary"), ALL, False),
    ("R", "category missing", "category procedure is required", {}, delp("category"), ALL, False),
    ("R", "category laboratory", "category must be observation-category procedure", {},
     setp("category", [cc(OBSCAT, "laboratory")]), ALL, False),
    ("R", "two categories", "exactly one category is allowed", {},
     lambda r: r["category"].append(cc(OBSCAT, "exam")), ALL, False),
    ("R", "reading timing outside list", "code must be from the reading-timing list", {},
     setp("code", cc(CS_TIMING, "intra-dialysis")), ALL, False),
    ("R", "timing code under complication system", "code must be in the reading-timing code system", {},
     setp("code", cc(CS_COMPL, "pre-dialysis")), ALL, False),
    ("R", "timing code with two codings", "code must have exactly one coding", {},
     lambda r: r["code"]["coding"].append({"system": CS_TIMING, "code": "post-dialysis"}), ALL, False),
    ("R", "subject missing", "subject is required", {}, delp("subject"), ALL, False),
    ("R", "subject is a Group", "subject must reference a Patient", {},
     setp("subject", {"reference": "Group/home-hd-cohort"}), ALL, False),
    ("R", "partOf missing", "partOf (the session) is required", {}, delp("partOf"), ALL, False),
    ("R", "partOf a MedicationAdministration", "partOf must reference a Procedure", {},
     setp("partOf", [{"reference": "MedicationAdministration/epo-1"}]), ALL, False),
    ("R", "effectivePeriod instead of dateTime", "effective must be an effectiveDateTime", {},
     lambda r: (r.pop("effectiveDateTime"), r.__setitem__("effectivePeriod", {"start": "2026-03-02T07:40:00+00:00", "end": "2026-03-02T07:50:00+00:00"})), ALL, False),
    ("R", "effective time missing", "effectiveDateTime is required", {}, delp("effectiveDateTime"), ALL, False),
    ("R", "performer is a Practitioner", "performer must reference a Patient or RelatedPerson", {},
     setp("performer", [{"reference": "Practitioner/nurse-3"}]), ALL, False),
    ("R", "two performers", "at most one performer is allowed", dict(performer="Patient/pat-1"),
     lambda r: r["performer"].append({"reference": "RelatedPerson/carer-1"}), ALL, False),
    ("R", "weight component missing", "the body weight component is required", {}, comp_del(WEIGHT), ALL, False),
    ("R", "systolic component missing", "the systolic component is required", {}, comp_del(SYS), ALL, False),
    ("R", "diastolic component missing", "the diastolic component is required", {}, comp_del(DIA), ALL, False),
    ("R", "two heart rate components", "at most one heart rate component is allowed", {},
     lambda r: r["component"].append(comp(HR, 80, "/min")), ALL, False),
    ("R", "body temperature component", "components other than the four listed are not allowed", {},
     lambda r: r["component"].append(comp("8310-5", 36.8, "Cel")), ALL, False),
    ("R", "weight as string", "the weight component must carry a valueQuantity", {},
     comp_where(WEIGHT, lambda c: (c.pop("valueQuantity"), c.__setitem__("valueString", "72.4 kg"))), ALL, False),
    ("R", "heart rate without value", "every component must carry its valueQuantity", {},
     comp_where(HR, lambda c: c.pop("valueQuantity")), ALL, False),
    ("R", "weight in pounds", "the weight must be in UCUM kg", {},
     comp_where(WEIGHT, lambda c: c.__setitem__("valueQuantity", qty(160, "[lb_av]", "lb"))), ALL, False),
    ("R", "diastolic without unit code", "component quantities must carry the UCUM unit code", {},
     comp_where(DIA, lambda c: c["valueQuantity"].pop("code")), ALL, False),
    ("R", "systolic in cm[Hg]", "blood pressures must be in UCUM mm[Hg]", {},
     comp_where(SYS, lambda c: c.__setitem__("valueQuantity", qty(13.8, "cm[Hg]"))), ALL, False),
    ("R", "heart rate per second", "heart rate must be in UCUM /min", {},
     comp_where(HR, lambda c: c.__setitem__("valueQuantity", qty(1.3, "/s"))), ALL, False),
    ("R", "value given on the reading itself", "the reading has no value of its own (value[x] not allowed)", {},
     setp("valueQuantity", qty(72.4, "kg")), ALL, False),
    ("R", "systolic below diastolic", "rule 4: systolic must be greater than diastolic", dict(sys=78, dia=84), lambda r: None, ALL, False),
    ("R", "systolic equals diastolic", "rule 4: systolic must be greater than diastolic", dict(sys=90, dia=90), lambda r: None, ALL, False),
    ("R", "weight 19.5 kg", "rule 5: weight must be 20 to 300 kg", dict(weight=19.5), lambda r: None, ALL, False),
    ("R", "weight 301 kg", "rule 5: weight must be 20 to 300 kg", dict(weight=301), lambda r: None, ALL, False),
    # ---- complication
    ("C", "status preliminary", "status must be final or amended", {}, setp("status", "preliminary"), ALL, False),
    ("C", "status corrected", "status must be final or amended", {}, setp("status", "corrected"), ALL, False),
    ("C", "complication code changed", "code must be SNOMED CT 116223007", {},
     setp("code", cc(SNOMED, "404684003")), ALL, False),
    ("C", "complication code with two codings", "code must have exactly one coding", {},
     lambda r: r["code"]["coding"].append({"system": SNOMED, "code": "281647001"}), ALL, False),
    ("C", "subject missing", "subject is required", {}, delp("subject"), ALL, False),
    ("C", "subject is a Group", "subject must reference a Patient", {},
     setp("subject", {"reference": "Group/home-hd-cohort"}), ALL, False),
    ("C", "partOf missing", "partOf (the session) is required", {}, delp("partOf"), ALL, False),
    ("C", "partOf twice", "exactly one partOf is allowed", {},
     lambda r: r["partOf"].append({"reference": "Procedure/sess-03"}), ALL, False),
    ("C", "partOf a MedicationAdministration", "partOf must reference a Procedure", {},
     setp("partOf", [{"reference": "MedicationAdministration/epo-1"}]), ALL, False),
    ("C", "effective time missing", "effectiveDateTime is required", {}, delp("effectiveDateTime"), ALL, False),
    ("C", "effectivePeriod instead of dateTime", "effective must be an effectiveDateTime", {},
     lambda r: (r.pop("effectiveDateTime"), r.__setitem__("effectivePeriod", {"start": "2026-03-02T10:20:00+00:00"})), ALL, False),
    ("C", "complication type missing", "valueCodeableConcept (complication type) is required", {},
     delp("valueCodeableConcept"), ALL, False),
    ("C", "complication type outside list", "value code must be from the complication-type list", {},
     setp("valueCodeableConcept", cc(CS_COMPL, "headache")), ALL, False),
    ("C", "complication type under outcome system", "value code must be in the complication-type code system", {},
     setp("valueCodeableConcept", cc(CS_OUTCOME, "cramps")), ALL, False),
    ("C", "complication type as string", "value must be a valueCodeableConcept", {},
     lambda r: (r.pop("valueCodeableConcept"), r.__setitem__("valueString", "cramps")), ALL, False),
    ("C", "complication type with two codings", "value must have exactly one coding", dict(code="hypotension"),
     lambda r: r["valueCodeableConcept"]["coding"].append({"system": CS_COMPL, "code": "cramps"}), ALL, False),
    ("C", "saline bolus as string", "saline-bolus must carry a valueQuantity", dict(code="hypotension", saline=200),
     ext_set(EXT_SALINE, valueString="200 mL"), ALL, False),
    ("C", "saline bolus twice", "at most one saline-bolus extension is allowed", dict(code="hypotension", saline=200),
     ext_dup(EXT_SALINE), ALL, False),
    ("C", "saline bolus in litres", "saline-bolus must be in UCUM mL", dict(code="hypotension", saline=200),
     ext_set(EXT_SALINE, valueQuantity=qty(0.2, "L", "L")), ALL, False),
    ("C", "saline bolus for cramps", "rule 6: a saline bolus is recorded only for hypotension", dict(code="cramps", saline=200),
     lambda r: None, ALL, False),
    ("C", "saline bolus for clotting", "rule 6: a saline bolus is recorded only for hypotension", dict(code="circuit-clotting", saline=100),
     lambda r: None, ALL, False),
    ("C", "saline bolus 40 mL", "rule 7: saline bolus must be 50 to 1000 mL", dict(code="hypotension", saline=40), lambda r: None, ALL, False),
    ("C", "saline bolus 1200 mL", "rule 7: saline bolus must be 50 to 1000 mL", dict(code="hypotension", saline=1200), lambda r: None, ALL, False),
]

# Version-specific faults
UF_MISSING_VARIANTS = [dict(), dict(outcome="early-patient", dur=95, access="avg"),
                       dict(outcome="early-machine", dur=120, machlog=True),
                       dict(outcome="early-clinical", dur=70, access="cvc", notes=1),
                       dict(performer="RelatedPerson/carer-1", bfr=150),
                       dict(access="cvc", bfr=500, display=True),
                       dict(machlog=True, notes=2, day=9),
                       dict(access="avg", performer="RelatedPerson/carer-1", day=16),
                       dict(outcome="early-patient", dur=150, notes=1, day=20),
                       dict(bfr=420, day=23, start_h=18),
                       dict(access="avg", machlog=True, day=27, start_h=6)]
if V == 2:
    for kw in UF_MISSING_VARIANTS:
        FAULTS.append(("S", "UF volume missing", "the ultrafiltration-volume extension is required (new in v2)",
                       kw, ext_del(EXT_UF), {2}, True))
if V == 3:
    for kw in UF_MISSING_VARIANTS[:2]:
        FAULTS.append(("S", "UF volume missing", "the ultrafiltration-volume extension is required",
                       kw, ext_del(EXT_UF), {3}, False))
    for kw in [dict(), dict(status="amended", notes=1), dict(performer="RelatedPerson/carer-1"),
               dict(display=True, weight=80.2)]:
        FAULTS.append(("R", "post-dialysis reading without heart rate",
                       "rule 8: a post-dialysis reading must have the heart rate component",
                       dict(kw, timing="post-dialysis", pulse=False), lambda r: None, {3}, True))
    for kw in [dict(), dict(status="amended", notes=1), dict(display=True)]:
        FAULTS.append(("C", "withdrawn code nausea-vomiting",
                       "nausea-vomiting was withdrawn from the complication-type list",
                       kw, setp("valueCodeableConcept", cc(CS_COMPL, "nausea-vomiting")), {3}, True))


# ---------------------------------------------------------------- conforming
def conforming_session(i):
    out = list(OUTCOME)[i % 4]
    kw = dict(outcome=out, access=list(ACCESS)[(i // 4) % 3], machlog=(i // 2) % 2 == 1,
              performer=["Patient/pat-1", "RelatedPerson/carer-1"][(i // 3) % 2],
              notes=i % 3, bfr=[300, 150, 500, 260, 420, 350][i % 6],
              uf=[1800, 0, 6000, 2400, 950][i % 5], display=i % 7 == 3,
              day=1 + i % 28, start_h=6 + i % 13,
              dur=240 if out == "as-prescribed" else 60 + (i % 5) * 25)
    about = f"session {kw['outcome']}, {kw['access']}, " + \
        ("machine log, " if kw["machlog"] else "") + \
        ("carer" if "Related" in kw["performer"] else "patient") + \
        f", {kw['notes']} notes, flow {kw['bfr']}" + (f", UF {kw['uf']}" if V >= 2 else "")
    return kw, about, False


def conforming_reading(i):
    timing = list(TIMING)[i % 2]
    pulse = (i // 2) % 2 == 0 if not (V >= 3 and timing == "post-dialysis") else True
    bp = [(138, 82), (101, 100), (172, 96), (118, 70), (95, 60)][i % 5]
    kw = dict(timing=timing, status=["final", "amended", "corrected"][(i // 2) % 3],
              performer=[None, "Patient/pat-1", "RelatedPerson/carer-1"][i % 3],
              pulse=pulse, notes=(i // 3) % 3, weight=[72.4, 20, 300, 88.1, 64.9, 101.3][i % 6],
              sys=bp[0], dia=bp[1], hr=[76, 58, 104][i % 3], display=i % 5 == 2,
              day=1 + i % 28, h=7 if timing == "pre-dialysis" else 13)
    about = f"{timing} reading, {kw['status']}, " + \
        ("with" if pulse else "no") + f" pulse, weight {kw['weight']}, BP {bp[0]}/{bp[1]}" + \
        (f", by {kw['performer'].split('/')[0]}" if kw["performer"] else "")
    return kw, about, False


def conforming_compl(i):
    codes = list(COMPLS)
    code = codes[i % len(codes)]
    k = i // len(codes)
    saline = [None, 50, 1000, 250][k % 4] if code == "hypotension" else None
    kw = dict(code=code, status=["final", "amended"][(i // 3) % 2], saline=saline,
              notes=i % 3, display=i % 4 == 1, day=1 + i % 28, h=9 + i % 6)
    about = f"complication {code}, {kw['status']}" + \
        (f", saline {saline} mL" if saline is not None else "") + f", {kw['notes']} notes"
    return kw, about, (V >= 3 and code in NEW_V3)


# ---------------------------------------------------------------- assemble
def main():
    faults = [f for f in FAULTS if V in f[5]]
    n_conf = round(1.5 * len(faults))
    per = [n_conf // 3 + (1 if j < n_conf % 3 else 0) for j in range(3)]
    entries = []
    for kind, gen, n in (("S", conforming_session, per[0]), ("R", conforming_reading, per[1]),
                         ("C", conforming_compl, per[2])):
        for i in range(n):
            kw, about, change = gen(i)
            entries.append((kind, about, True, "", BUILD[kind](**kw), change))
    for kind, about, why, kw, mut, _, change in faults:
        r = BUILD[kind](**kw)
        mut(r)
        entries.append((kind, about, False, why, r, change))

    random.Random(4000 + V).shuffle(entries)
    cases = []
    for n, (kind, about, ok, why, r, change) in enumerate(entries, 1):
        rid = f"r{n:03d}" if len(entries) >= 100 else f"r{n:02d}"
        r["id"] = f"{PREFIX[kind]}-{rid}"
        errs = check(r)
        if ok:
            assert not errs, (rid, about, errs)
        else:
            assert len(errs) == 1, (rid, about, errs)
        cases.append({"id": rid, "about": about, "change": change, "conforms": ok,
                      "why": why, "resource": r})

    os.makedirs(OUTDIR, exist_ok=True)
    path = os.path.join(OUTDIR, "cases.json")
    with open(path, "w") as fh:
        json.dump(cases, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    verify(path)


def verify(path):
    with open(path) as fh:
        cases = json.load(fh)
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate ids"
    rids = [c["resource"]["id"] for c in cases]
    assert len(rids) == len(set(rids)), "duplicate resource ids"
    for c in cases:
        r = c["resource"]
        assert r["resourceType"] and r["id"]
        assert len(r["meta"]["profile"]) == 1
        assert r["meta"]["profile"][0].startswith(BASE + "/StructureDefinition/")
        assert c["conforms"] == (c["why"] == "")
    nconf = sum(c["conforms"] for c in cases)
    nchange = sum(c["change"] for c in cases)
    if V >= 2:
        assert nchange >= 10, nchange
    kinds = {c["resource"]["meta"]["profile"][0] for c in cases}
    assert len(kinds) == 3
    print(f"{path}: {len(cases)} cases, {nconf} conform ({nconf / len(cases):.0%}), "
          f"{len(cases) - nconf} do not, {nchange} change")


if __name__ == "__main__":
    main()
    if len(sys.argv) > 1 and os.path.abspath(OUTDIR) != HERE:
        # keep a copy of this script beside the cases it generated
        with open(os.path.abspath(__file__)) as src, \
                open(os.path.join(OUTDIR, "make_cases.py"), "w") as dst:
            dst.write(src.read())
