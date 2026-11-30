#!/usr/bin/env python3
"""Generate cases.json for one version of the wound-care brief, and check it.

The same script is kept in v1/, v2/ and v3/; the version is taken from the name
of the directory the script lives in. Every record is checked against a plain
Python reading of the brief (check()) for this version and for the version
before; the "change" flag is set when the two readings disagree.
"""
import copy
import datetime as dt
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = int(os.path.basename(HERE).lstrip("v"))

BASE = "http://example.org/fhir/wound"


def SD(i):
    return f"{BASE}/StructureDefinition/{i}"


def CS(i):
    return f"{BASE}/CodeSystem/{i}"


SID_VISIT = BASE + "/sid/visit-number"
SID_REF = BASE + "/sid/referral"
SID_OTHER = "http://example.org/fhir/community-trust/sid/booking"
UCUM = "http://unitsofmeasure.org"
SCT = "http://snomed.info/sct"
LOINC = "http://loinc.org"
ACT = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
EXT_PHOTO = SD("photo-consent")
EXT_NEXT = SD("next-dressing-due")
P_VISIT, P_ASSESS, P_DRESS = SD("wound-visit"), SD("wound-assessment"), SD("wound-dressing")
ASSESS_CODE = ("225552003", "Wound assessment")
DRESS_CODE = ("182531007", "Dressing of wound")
LEGS = ("left-lower-leg", "right-lower-leg")
FEET = ("left-foot", "right-foot")


def lists(v):
    L = {
        "visit-type": {"first-assessment": "First assessment visit", "review": "Review visit",
                       "discharge": "Discharge visit"},
        "wound-site": {"left-lower-leg": "Left lower leg", "right-lower-leg": "Right lower leg",
                       "left-foot": "Left foot", "right-foot": "Right foot", "sacrum": "Sacrum",
                       "abdomen": "Abdomen"},
        "wound-type": {"venous-leg-ulcer": "Venous leg ulcer", "arterial-ulcer": "Arterial ulcer",
                       "diabetic-foot-ulcer": "Diabetic foot ulcer", "pressure-injury": "Pressure injury",
                       "surgical-wound": "Non-healing surgical wound"},
        "assessment-item": {"length": "Wound length", "width": "Wound width", "exudate": "Exudate amount",
                            "pain": "Pain score"},
        "exudate-amount": {"none": "None", "scant": "Scant", "moderate": "Moderate", "heavy": "Heavy"},
        "dressing-type": {"foam": "Foam dressing", "alginate": "Alginate dressing",
                          "hydrocolloid": "Hydrocolloid dressing", "hydrogel": "Hydrogel",
                          "silver": "Silver antimicrobial dressing", "compression": "Compression bandage"},
    }
    if v >= 2:
        L["assessment-item"]["tissue"] = "Predominant wound bed tissue"
        L["wound-bed-tissue"] = {"epithelial": "Epithelial tissue", "granulation": "Granulation tissue",
                                 "slough": "Slough", "necrotic": "Necrotic tissue"}
    if v >= 3:
        del L["dressing-type"]["hydrocolloid"]
        L["dressing-type"]["negative-pressure"] = "Negative pressure wound therapy dressing"
        L["dressing-type"]["contact-layer"] = "Silicone wound contact layer"
    return L


# ---------------------------------------------------------------- the brief, in Python

DT_FULL = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")
DATE_FULL = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def cc_code(cc, csid, v, errs, tag):
    """C2: one coding of the given code system with a listed code. Returns the code or None."""
    if not isinstance(cc, dict):
        errs.append(tag)
        return None
    codings = cc.get("coding", [])
    if len(codings) != 1:
        errs.append("C2.one-coding")
        return None
    c = codings[0]
    if c.get("system") != CS(csid) or c.get("code") not in lists(v)[csid]:
        errs.append(tag)
        return None
    return c["code"]


def fixed_cc(cc, system, code):
    return (isinstance(cc, dict) and len(cc.get("coding", [])) == 1
            and cc["coding"][0].get("system") == system and cc["coding"][0].get("code") == code)


def ref_ok(ref, typ):
    if not isinstance(ref, dict):
        return False
    r = ref.get("reference", "")
    return isinstance(r, str) and re.fullmatch(typ + r"/[A-Za-z0-9\-.]{1,64}", r) is not None


def choice_keys(r, prefix):
    return [k for k in r if k.startswith(prefix) and k[len(prefix):len(prefix) + 1].isupper()]


def exts(r, url):
    return [e for e in r.get("extension", []) if e.get("url") == url]


def ucum(q, code):
    return isinstance(q, dict) and q.get("system") == UCUM and q.get("code") == code


def check_visit(r, v):
    e = []
    ids = r.get("identifier", [])
    vn = [i for i in ids if i.get("system") == SID_VISIT]
    rf = [i for i in ids if i.get("system") == SID_REF]
    if len(vn) != 1:
        e.append("visit.visit-number.count")
    if len(rf) > 1:
        e.append("visit.referral.count")
    if any(not i.get("value") for i in vn + rf):
        e.append("visit.identifier.value")
    if r.get("status") != "finished":
        e.append("visit.status")
    cl = r.get("class", {})
    if cl.get("system") != ACT or cl.get("code") != "HH":
        e.append("visit.class")
    types = r.get("type", [])
    vt = None
    if len(types) != 1:
        e.append("visit.type.count")
    else:
        vt = cc_code(types[0], "visit-type", v, e, "visit.type.value")
    if not ref_ok(r.get("subject"), "Patient"):
        e.append("visit.subject")
    parts = r.get("participant", [])
    if not 1 <= len(parts) <= 2:
        e.append("visit.participant.count")
    if any(not ref_ok(p.get("individual"), "Practitioner") for p in parts):
        e.append("visit.participant.individual")
    per = r.get("period")
    if not per or not DT_FULL.match(per.get("start", "")) or not DT_FULL.match(per.get("end", "")):
        e.append("visit.period")
    if "length" in r:
        ln = r["length"]
        if not ucum(ln, "min"):
            e.append("visit.length.unit")
        elif not 5 <= ln.get("value", -1) <= 240:
            e.append("R5")
    ph = exts(r, EXT_PHOTO)
    if len(ph) != 1:
        e.append("visit.photo.count")
    elif not isinstance(ph[0].get("valueBoolean"), bool) or len(ph[0]) != 2:
        e.append("visit.photo.type")
    if vt == "first-assessment" and not rf:
        e.append("R1")
    return e


def check_assess(r, v):
    e = []
    if r.get("status") != "final":
        e.append("obs.status")
    if not fixed_cc(r.get("code"), SCT, ASSESS_CODE[0]):
        e.append("C2.one-coding" if len(r.get("code", {}).get("coding", [])) > 1 else "obs.code")
    if not ref_ok(r.get("subject"), "Patient"):
        e.append("obs.subject")
    if not ref_ok(r.get("encounter"), "Encounter"):
        e.append("obs.encounter")
    if "effectiveDateTime" not in r:
        e.append("obs.effective")
    elif not DT_FULL.match(r["effectiveDateTime"]):
        e.append("obs.effective.time")
    site = None
    if "bodySite" not in r:
        e.append("obs.bodysite")
    else:
        site = cc_code(r["bodySite"], "wound-site", v, e, "obs.bodysite")
    wt = None
    if "valueCodeableConcept" not in r:
        e.append("obs.value")
    else:
        wt = cc_code(r["valueCodeableConcept"], "wound-type", v, e, "obs.value.code")
    comps = {}
    for c in r.get("component", []):
        code = cc_code(c.get("code"), "assessment-item", v, e, "obs.component.code")
        if code:
            comps.setdefault(code, []).append(c)
    required = ["length", "width", "exudate"] + (["tissue"] if v >= 2 else [])
    for k in required:
        if len(comps.get(k, [])) != 1:
            e.append(f"obs.{k}.count")
    if len(comps.get("pain", [])) > 1:
        e.append("obs.pain.count")
    vals = {}
    for k in ("length", "width"):
        for c in comps.get(k, []):
            q = c.get("valueQuantity")
            if q is None:
                e.append("obs.measure.type")
            elif not ucum(q, "cm"):
                e.append("obs.measure.unit")
            elif not 0 < q.get("value", 0) <= 100:
                e.append("R6")
            else:
                vals[k] = q["value"]
    for k, cs in (("exudate", "exudate-amount"), ("tissue", "wound-bed-tissue")):
        for c in comps.get(k, []):
            if "valueCodeableConcept" not in c:
                e.append(f"obs.{k}.type")
            else:
                cc_code(c["valueCodeableConcept"], cs, v, e, f"obs.{k}.value")
    for c in comps.get("pain", []):
        if "valueInteger" not in c:
            e.append("obs.pain.type")
        elif not 0 <= c["valueInteger"] <= 10:
            e.append("R7")
    if "length" in vals and "width" in vals and vals["width"] > vals["length"]:
        e.append("R2")
    if v >= 3 and wt == "diabetic-foot-ulcer" and site and site not in FEET:
        e.append("R8")
    return e


def check_dress(r, v):
    e = []
    if r.get("status") != "completed":
        e.append("proc.status")
    if not fixed_cc(r.get("code"), SCT, DRESS_CODE[0]):
        e.append("proc.code")
    if not ref_ok(r.get("subject"), "Patient"):
        e.append("proc.subject")
    if not ref_ok(r.get("encounter"), "Encounter"):
        e.append("proc.encounter")
    if "performedDateTime" not in r:
        e.append("proc.performed")
    elif not DT_FULL.match(r["performedDateTime"]):
        e.append("proc.performed.time")
    sites = r.get("bodySite", [])
    site = None
    if len(sites) != 1:
        e.append("proc.bodysite.count")
    else:
        site = cc_code(sites[0], "wound-site", v, e, "proc.bodysite")
    used = r.get("usedCode", [])
    if not 1 <= len(used) <= 3:
        e.append("proc.usedcode.count")
    codes = [cc_code(u, "dressing-type", v, e, "proc.usedcode") for u in used]
    perf = r.get("performer", [])
    if len(perf) != 1:
        e.append("proc.performer.count")
    elif not ref_ok(perf[0].get("actor"), "Practitioner"):
        e.append("proc.performer.actor")
    nx = exts(r, EXT_NEXT)
    due = None
    if len(nx) != 1:
        e.append("proc.nextdue.count")
    elif "valueDate" not in nx[0] or len(nx[0]) != 2:
        e.append("proc.nextdue.type")
    elif not DATE_FULL.match(nx[0]["valueDate"]):
        e.append("proc.nextdue.date")
    else:
        due = nx[0]["valueDate"]
    pdt = r.get("performedDateTime")
    if due and pdt and due < pdt[:10]:
        e.append("R3")
    if "compression" in codes and site and site not in LEGS:
        e.append("R4")
    return e


def check(r, v):
    prof = r["meta"]["profile"]
    assert len(prof) == 1
    return {P_VISIT: check_visit, P_ASSESS: check_assess, P_DRESS: check_dress}[prof[0]](r, v)


# ---------------------------------------------------------------- builders

def cc(csid, code, v, display=True):
    c = {"system": CS(csid), "code": code}
    if display:
        c["display"] = lists(v)[csid][code]
    return {"coding": [c]}


def qty(value, code):
    return {"value": value, "unit": code, "system": UCUM, "code": code}


def when(i, minutes=0):
    d = dt.datetime(2026, 1, 5, 9, 0) + dt.timedelta(days=(i * 3) % 300, minutes=(i * 37) % 420 + minutes)
    tz = "+00:00" if d.month < 4 or d.month > 10 else "+01:00"
    return d.strftime("%Y-%m-%dT%H:%M:%S") + tz


def build_visit(i, v, vtype=None, referral=None, nparts=None, length="auto", photo=None,
                other_id=None, display=None):
    L = lists(v)
    vtype = vtype or list(L["visit-type"])[i % 3]
    if referral is None:
        referral = vtype == "first-assessment" or i % 3 == 1
    r = {"resourceType": "Encounter", "id": f"visit-{100 + i}", "meta": {"profile": [P_VISIT]},
         "extension": [{"url": EXT_PHOTO, "valueBoolean": (i % 2 == 0) if photo is None else photo}],
         "identifier": [{"system": SID_VISIT, "value": f"V{26000 + i}"}]}
    if referral:
        r["identifier"].append({"system": SID_REF, "value": f"REF-{4100 + i}"})
    if other_id if other_id is not None else i % 4 == 3:
        r["identifier"].append({"system": SID_OTHER, "value": f"B{900 + i}"})
    r["status"] = "finished"
    r["class"] = {"system": ACT, "code": "HH", "display": "home health"} if i % 2 else {"system": ACT, "code": "HH"}
    r["type"] = [cc("visit-type", vtype, v, display if display is not None else i % 5 != 2)]
    r["subject"] = {"reference": f"Patient/pat-{10 + i % 7}"}
    n = nparts or (2 if i % 3 == 2 else 1)
    r["participant"] = [{"individual": {"reference": f"Practitioner/nurse-{(i + k) % 5 + 1}"}} for k in range(n)]
    if i % 4 == 1:
        r["participant"][0]["type"] = [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType", "code": "PPRF"}]}]
    mins = 25 + (i * 7) % 50
    r["period"] = {"start": when(i), "end": when(i, mins)}
    if length == "auto":
        length = mins if i % 3 != 0 else None
    if length is not None:
        r["length"] = qty(length, "min")
    return r


def build_assess(i, v, site=None, wtype=None, exudate=None, pain="auto", lw=None, tissue=None,
                 display=None):
    L = lists(v)
    wtype = wtype or list(L["wound-type"])[i % 5]
    if site is None:
        if wtype == "diabetic-foot-ulcer":
            site = FEET[i % 2]
        elif wtype in ("venous-leg-ulcer", "arterial-ulcer"):
            site = (LEGS + FEET)[i % 4] if wtype == "arterial-ulcer" else LEGS[i % 2]
        elif wtype == "pressure-injury":
            site = ("sacrum", "left-foot", "right-foot")[i % 3]
        else:
            site = "abdomen"
    exudate = exudate or list(L["exudate-amount"])[i % 4]
    if lw is None:
        ln = round(1.5 + (i * 1.3) % 9, 1)
        lw = (ln, round(ln * (0.4 + (i % 5) * 0.15), 1))
    disp = display if display is not None else i % 6 != 4
    r = {"resourceType": "Observation", "id": f"assess-{100 + i}", "meta": {"profile": [P_ASSESS]},
         "status": "final",
         "code": {"coding": [{"system": SCT, "code": ASSESS_CODE[0], "display": ASSESS_CODE[1]}]},
         "subject": {"reference": f"Patient/pat-{10 + i % 7}"},
         "encounter": {"reference": f"Encounter/visit-{100 + i}"},
         "effectiveDateTime": when(i, 10),
         "bodySite": cc("wound-site", site, v, disp),
         "valueCodeableConcept": cc("wound-type", wtype, v, disp),
         "component": [
             {"code": cc("assessment-item", "length", v, disp), "valueQuantity": qty(lw[0], "cm")},
             {"code": cc("assessment-item", "width", v, disp), "valueQuantity": qty(lw[1], "cm")},
             {"code": cc("assessment-item", "exudate", v, disp),
              "valueCodeableConcept": cc("exudate-amount", exudate, v, disp)},
         ]}
    if pain == "auto":
        pain = None if i % 3 == 0 else (i * 3) % 11
    if pain is not None:
        r["component"].append({"code": cc("assessment-item", "pain", v, disp), "valueInteger": pain})
    if v >= 2:
        tissue = tissue or list(L["wound-bed-tissue"])[i % 4]
        r["component"].append({"code": cc("assessment-item", "tissue", v, disp),
                               "valueCodeableConcept": cc("wound-bed-tissue", tissue, v, disp)})
    if i % 4 == 2:
        r["component"].insert(0, r["component"].pop())  # components in any order
    return r


def build_dress(i, v, site=None, used=None, due_days=None, note=None, display=None):
    L = lists(v)
    dtypes = [c for c in L["dressing-type"] if c != "compression"]
    if site is None:
        site = list(L["wound-site"])[i % 6]
    if used is None:
        n = 1 + i % 3
        used = [dtypes[(i + k) % len(dtypes)] for k in range(n)]
        if site in LEGS and i % 2 == 0:
            used = used[:2] + ["compression"]
    disp = display if display is not None else i % 5 != 3
    performed = when(i, 30)
    if due_days is None:
        due_days = (i % 5) + (0 if i % 7 == 0 else 2)
    due = (dt.date.fromisoformat(performed[:10]) + dt.timedelta(days=due_days)).isoformat()
    r = {"resourceType": "Procedure", "id": f"dressing-{100 + i}", "meta": {"profile": [P_DRESS]},
         "extension": [{"url": EXT_NEXT, "valueDate": due}],
         "status": "completed",
         "code": {"coding": [{"system": SCT, "code": DRESS_CODE[0], "display": DRESS_CODE[1]}]},
         "subject": {"reference": f"Patient/pat-{10 + i % 7}"},
         "encounter": {"reference": f"Encounter/visit-{100 + i}"},
         "performedDateTime": performed,
         "performer": [{"actor": {"reference": f"Practitioner/nurse-{i % 5 + 1}"}}],
         "bodySite": [cc("wound-site", site, v, disp)],
         "usedCode": [cc("dressing-type", u, v, disp) for u in used]}
    if note if note is not None else i % 3 == 1:
        r["note"] = [{"text": "Periwound skin intact; patient tolerated change well."}]
        if i % 6 == 1:
            r["note"].append({"text": "Carer shown how to check the bandage."})
    return r


# ---------------------------------------------------------------- conforming cases

def conforming(v):
    L = lists(v)
    out = []  # (about, resource)
    # visits: every visit type, referral given/absent, other ids, 1-2 nurses, length given/absent
    for i in range(31):
        out.append(("visit", build_visit(i, v)))
    out.append(("visit, length at lower bound 5 min", build_visit(31, v, vtype="review", length=5)))
    out.append(("visit, length at upper bound 240 min", build_visit(32, v, vtype="discharge", length=240)))
    out.append(("visit, review without referral, no length", build_visit(33, v, vtype="review", referral=False, length=None)))
    out.append(("visit, discharge, 2 nurses, photo consent false", build_visit(34, v, vtype="discharge", nparts=2, photo=False)))
    out.append(("visit, first assessment with referral and booking id", build_visit(35, v, vtype="first-assessment", other_id=True)))
    # assessments
    for i in range(40):
        out.append(("assessment", build_assess(i, v)))
    out.append(("assessment, width equals length", build_assess(40, v, lw=(4.0, 4.0))))
    out.append(("assessment, length at 100 cm", build_assess(41, v, wtype="venous-leg-ulcer", lw=(100, 30.5))))
    out.append(("assessment, pain 0", build_assess(42, v, pain=0)))
    out.append(("assessment, pain 10", build_assess(43, v, pain=10)))
    out.append(("assessment, no pain score", build_assess(44, v, pain=None)))
    out.append(("assessment, small wound 0.2 x 0.1 cm", build_assess(45, v, lw=(0.2, 0.1), exudate="none")))
    if v < 3:
        out.append(("assessment, diabetic foot ulcer on lower leg", build_assess(46, v, wtype="diabetic-foot-ulcer", site="left-lower-leg")))
    else:
        out.append(("assessment, diabetic foot ulcer on right foot", build_assess(46, v, wtype="diabetic-foot-ulcer", site="right-foot")))
    out.append(("assessment, diabetic foot ulcer on left foot", build_assess(47, v, wtype="diabetic-foot-ulcer", site="left-foot")))
    # dressings
    for i in range(41):
        out.append(("dressing", build_dress(i, v)))
    out.append(("dressing, compression on left lower leg", build_dress(50, v, site="left-lower-leg", used=["compression"])))
    out.append(("dressing, compression on right lower leg with foam", build_dress(51, v, site="right-lower-leg", used=["foam", "compression"])))
    out.append(("dressing, next due same day as performed", build_dress(52, v, due_days=0)))
    out.append(("dressing, three dressings, notes", build_dress(53, v, site="sacrum", used=[c for c in L["dressing-type"] if c != "compression"][-3:], note=True)))
    out.append(("dressing, no notes", build_dress(54, v, note=False)))
    if v >= 3:
        out.append(("dressing, negative pressure therapy (new code)", build_dress(55, v, site="sacrum", used=["negative-pressure"])))
        out.append(("dressing, silicone contact layer and foam (new code)", build_dress(56, v, site="left-foot", used=["contact-layer", "foam"])))
        out.append(("dressing, contact layer under compression (new code)", build_dress(57, v, site="right-lower-leg", used=["contact-layer", "compression"])))
        out.append(("dressing, negative pressure on abdomen (new code)", build_dress(58, v, site="abdomen", used=["negative-pressure", "silver"])))
    else:
        out.append(("dressing, hydrocolloid on sacrum", build_dress(55, v, site="sacrum", used=["hydrocolloid"])))
        out.append(("dressing, hydrocolloid and foam on foot", build_dress(56, v, site="left-foot", used=["hydrocolloid", "foam"])))
    if v >= 2:
        for k, t in enumerate(lists(v)["wound-bed-tissue"]):
            out.append((f"assessment, wound bed tissue {t}", build_assess(60 + k, v, tissue=t)))
    return out


# ---------------------------------------------------------------- faults

def faults(v):
    """(about, tag, resource) where tag is the one requirement the record breaks."""
    F = []

    def add(about, tag, base, fn):
        r = copy.deepcopy(base)
        fn(r)
        F.append((about, tag, r))

    def setk(k, val):
        return lambda r: r.__setitem__(k, val)

    def delk(k):
        return lambda r: r.pop(k)

    other_cs = lambda csid, code: {"coding": [{"system": CS(csid), "code": code}]}

    # ---- home visit
    V = lambda i, **kw: build_visit(200 + i, v, **kw)
    add("visit number identifier missing", "visit.visit-number.count", V(1),
        lambda r: r.__setitem__("identifier", [x for x in r["identifier"] if x["system"] != SID_VISIT]))
    add("visit number identifier given twice", "visit.visit-number.count", V(2),
        lambda r: r["identifier"].append({"system": SID_VISIT, "value": "V99999"}))
    add("visit number identifier without value", "visit.identifier.value", V(3),
        lambda r: r["identifier"][0].pop("value"))
    add("referral identifier given twice", "visit.referral.count", V(4, vtype="review", referral=True),
        lambda r: r["identifier"].append({"system": SID_REF, "value": "REF-0001"}))
    add("visit status not finished", "visit.status", V(5), setk("status", "in-progress"))
    add("visit class AMB instead of HH", "visit.class", V(6), setk("class", {"system": ACT, "code": "AMB"}))
    add("visit type missing", "visit.type.count", V(7, vtype="review"), delk("type"))
    add("visit type given twice", "visit.type.count", V(8, vtype="review"),
        lambda r: r["type"].append(cc("visit-type", "discharge", v)))
    add("visit type code not in visit-type", "visit.type.value", V(9, vtype="review"),
        lambda r: r.__setitem__("type", [other_cs("visit-type", "telephone")]))
    add("visit type code under wound-type system", "visit.type.value", V(10, vtype="review"),
        lambda r: r.__setitem__("type", [other_cs("wound-type", "review")]))
    add("visit type with two codings", "C2.one-coding", V(11, vtype="discharge"),
        lambda r: r["type"][0]["coding"].append({"system": SCT, "code": "185389009"}))
    add("visit subject missing", "visit.subject", V(12), delk("subject"))
    add("visit subject is a Group", "visit.subject", V(13), setk("subject", {"reference": "Group/household-3"}))
    add("visit participant missing", "visit.participant.count", V(14), delk("participant"))
    add("visit with three nurses", "visit.participant.count", V(15, nparts=2),
        lambda r: r["participant"].append({"individual": {"reference": "Practitioner/nurse-9"}}))
    add("visit participant is a RelatedPerson", "visit.participant.individual", V(16, nparts=1),
        lambda r: r["participant"][0].__setitem__("individual", {"reference": "RelatedPerson/carer-1"}))
    add("visit participant without individual", "visit.participant.individual", V(17, nparts=2),
        lambda r: r["participant"].__setitem__(1, {"type": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType", "code": "ATND"}]}]}))
    add("visit period missing", "visit.period", V(18), delk("period"))
    add("visit period without end", "visit.period", V(19), lambda r: r["period"].pop("end"))
    add("visit period given as dates only", "visit.period", V(20),
        lambda r: r.__setitem__("period", {"start": r["period"]["start"][:10], "end": r["period"]["start"][:10]}))
    add("visit length in hours", "visit.length.unit", V(21), setk("length", qty(1, "h")))
    add("visit length 300 min, above range", "R5", V(22), setk("length", qty(300, "min")))
    add("visit length 3 min, below range", "R5", V(23), setk("length", qty(3, "min")))
    add("photo consent extension missing", "visit.photo.count", V(24), delk("extension"))
    add("photo consent given twice", "visit.photo.count", V(25),
        lambda r: r["extension"].append({"url": EXT_PHOTO, "valueBoolean": False}))
    add("photo consent as valueString", "visit.photo.type", V(26),
        setk("extension", [{"url": EXT_PHOTO, "valueString": "yes"}]))
    add("first assessment without referral", "R1", V(27, vtype="first-assessment", referral=True),
        lambda r: r.__setitem__("identifier", [x for x in r["identifier"] if x["system"] != SID_REF]))
    add("first assessment, referral only as other system", "R1", V(28, vtype="first-assessment", referral=False, other_id=True),
        lambda r: None)

    # ---- wound assessment
    A = lambda i, **kw: build_assess(200 + i, v, **kw)

    def comp(r, code):
        return [c for c in r["component"] if c["code"]["coding"][0].get("code") == code]

    def drop_comp(code):
        return lambda r: r.__setitem__("component", [c for c in r["component"] if c["code"]["coding"][0]["code"] != code])

    add("assessment status preliminary", "obs.status", A(1), setk("status", "preliminary"))
    add("assessment code another SNOMED code", "obs.code", A(2),
        setk("code", {"coding": [{"system": SCT, "code": "225358003"}]}))
    add("assessment code under LOINC", "obs.code", A(3),
        setk("code", {"coding": [{"system": LOINC, "code": "225552003"}]}))
    add("assessment code with a second coding", "C2.one-coding", A(4),
        lambda r: r["code"]["coding"].append({"system": LOINC, "code": "72300-7"}))
    add("assessment subject missing", "obs.subject", A(5), delk("subject"))
    add("assessment subject is a Group", "obs.subject", A(6), setk("subject", {"reference": "Group/ward-2"}))
    add("assessment encounter missing", "obs.encounter", A(7), delk("encounter"))
    add("assessment encounter by display only", "obs.encounter", A(8), setk("encounter", {"display": "Home visit 2 March"}))
    add("assessment effective missing", "obs.effective", A(9), delk("effectiveDateTime"))
    add("assessment effectivePeriod instead of dateTime", "obs.effective", A(10),
        lambda r: r.__setitem__("effectivePeriod", {"start": r.pop("effectiveDateTime")}))
    add("assessment effectiveDateTime date only", "obs.effective.time", A(11),
        lambda r: r.__setitem__("effectiveDateTime", r["effectiveDateTime"][:10]))
    add("assessment body site missing", "obs.bodysite", A(12), delk("bodySite"))
    add("assessment body site code not in list", "obs.bodysite", A(13), setk("bodySite", other_cs("wound-site", "right-hand")))
    add("assessment body site under wound-type system", "obs.bodysite", A(14, wtype="pressure-injury", site="sacrum"),
        setk("bodySite", other_cs("wound-type", "sacrum")))
    add("assessment body site with two codings", "C2.one-coding", A(15),
        lambda r: r["bodySite"]["coding"].append({"system": SCT, "code": "30021000"}))
    add("assessment wound type missing", "obs.value", A(16), delk("valueCodeableConcept"))
    add("assessment wound type as valueString", "obs.value", A(17),
        lambda r: r.pop("valueCodeableConcept") and r.__setitem__("valueString", "venous leg ulcer"))
    add("assessment wound type code not in list", "obs.value.code", A(18), setk("valueCodeableConcept", other_cs("wound-type", "burn")))
    add("assessment wound type under wound-site system", "obs.value.code", A(19),
        setk("valueCodeableConcept", other_cs("wound-site", "pressure-injury")))
    add("assessment length component missing", "obs.length.count", A(20), drop_comp("length"))
    add("assessment width component missing", "obs.width.count", A(21), drop_comp("width"))
    add("assessment exudate component missing", "obs.exudate.count", A(22), drop_comp("exudate"))
    add("assessment length given twice", "obs.length.count", A(23, lw=(6.0, 3.0)),
        lambda r: r["component"].append(copy.deepcopy(comp(r, "length")[0])))
    add("assessment pain score given twice", "obs.pain.count", A(24, pain=4),
        lambda r: r["component"].append({"code": cc("assessment-item", "pain", v), "valueInteger": 5}))
    add("assessment component code not in list", "obs.component.code", A(25),
        lambda r: r["component"].append({"code": other_cs("assessment-item", "depth"), "valueQuantity": qty(0.5, "cm")}))
    add("assessment component code under another system", "obs.component.code", A(26),
        lambda r: r["component"].append({"code": {"coding": [{"system": CS("wound-type"), "code": "pain"}]}, "valueInteger": 3}))
    add("assessment length as valueString", "obs.measure.type", A(27),
        lambda r: comp(r, "length")[0].pop("valueQuantity") and comp(r, "length")[0].__setitem__("valueString", "5 cm"))
    add("assessment width in millimetres", "obs.measure.unit", A(28, lw=(5.0, 3.0)),
        lambda r: comp(r, "width")[0].__setitem__("valueQuantity", qty(30, "mm")))
    add("assessment length zero", "R6", A(29, lw=(5.0, 3.0)),
        lambda r: (comp(r, "length")[0].__setitem__("valueQuantity", qty(0, "cm"))))
    add("assessment length above 100 cm", "R6", A(30, lw=(120, 40)), lambda r: None)
    add("assessment width zero", "R6", A(31, lw=(2.0, 0)), lambda r: None)
    add("assessment exudate code not in list", "obs.exudate.value", A(32),
        lambda r: comp(r, "exudate")[0].__setitem__("valueCodeableConcept", other_cs("exudate-amount", "purulent")))
    add("assessment exudate under another system", "obs.exudate.value", A(33),
        lambda r: comp(r, "exudate")[0].__setitem__("valueCodeableConcept", other_cs("visit-type", "moderate")))
    add("assessment exudate as valueString", "obs.exudate.type", A(34),
        lambda r: comp(r, "exudate")[0].pop("valueCodeableConcept") and comp(r, "exudate")[0].__setitem__("valueString", "moderate"))
    add("assessment pain score 11", "R7", A(35, pain=11), lambda r: None)
    add("assessment pain score -1", "R7", A(36, pain=-1), lambda r: None)
    add("assessment pain as valueQuantity", "obs.pain.type", A(37, pain=6),
        lambda r: comp(r, "pain")[0].pop("valueInteger") is not None and comp(r, "pain")[0].__setitem__("valueQuantity", {"value": 6}))
    add("assessment width greater than length", "R2", A(38, lw=(3.0, 4.5)), lambda r: None)
    add("assessment width slightly greater than length", "R2", A(39, lw=(7.2, 7.3)), lambda r: None)
    if v >= 2:
        add("assessment wound bed tissue missing", "obs.tissue.count", A(40), drop_comp("tissue"))
        add("assessment wound bed tissue missing, pain given", "obs.tissue.count", A(41, pain=3), drop_comp("tissue"))
        add("assessment wound bed tissue missing, heavy exudate", "obs.tissue.count", A(42, exudate="heavy"), drop_comp("tissue"))
        add("assessment wound bed tissue code not in list", "obs.tissue.value", A(43),
            lambda r: comp(r, "tissue")[0].__setitem__("valueCodeableConcept", other_cs("wound-bed-tissue", "hypergranulation")))
        add("assessment wound bed tissue under exudate system", "obs.tissue.value", A(44),
            lambda r: comp(r, "tissue")[0].__setitem__("valueCodeableConcept", other_cs("exudate-amount", "slough")))
        add("assessment wound bed tissue as valueString", "obs.tissue.type", A(45),
            lambda r: comp(r, "tissue")[0].pop("valueCodeableConcept") and comp(r, "tissue")[0].__setitem__("valueString", "granulation"))
        add("assessment wound bed tissue given twice", "obs.tissue.count", A(46, tissue="slough"),
            lambda r: r["component"].append({"code": cc("assessment-item", "tissue", v),
                                             "valueCodeableConcept": cc("wound-bed-tissue", "granulation", v)}))
    if v >= 3:
        add("diabetic foot ulcer recorded on left lower leg", "R8", A(47, wtype="diabetic-foot-ulcer", site="left-lower-leg"), lambda r: None)
        add("diabetic foot ulcer recorded on right lower leg", "R8", A(48, wtype="diabetic-foot-ulcer", site="right-lower-leg"), lambda r: None)
        add("diabetic foot ulcer recorded on sacrum", "R8", A(49, wtype="diabetic-foot-ulcer", site="sacrum"), lambda r: None)

    # ---- dressing change
    D = lambda i, **kw: build_dress(200 + i, v, **kw)
    add("dressing status in-progress", "proc.status", D(1), setk("status", "in-progress"))
    add("dressing code another SNOMED code", "proc.code", D(2), setk("code", {"coding": [{"system": SCT, "code": "225358003"}]}))
    add("dressing subject is a Group", "proc.subject", D(3), setk("subject", {"reference": "Group/household-3"}))
    add("dressing encounter missing", "proc.encounter", D(4), delk("encounter"))
    add("dressing performed missing", "proc.performed", D(5), delk("performedDateTime"))
    add("dressing performedPeriod instead of dateTime", "proc.performed", D(6),
        lambda r: r.__setitem__("performedPeriod", {"start": r.pop("performedDateTime")}))
    add("dressing performedDateTime date only", "proc.performed.time", D(7),
        lambda r: r.__setitem__("performedDateTime", r["performedDateTime"][:10]))
    add("dressing body site missing", "proc.bodysite.count", D(8, site="sacrum", used=["foam"]), delk("bodySite"))
    add("dressing two body sites", "proc.bodysite.count", D(9, site="left-foot", used=["alginate"]),
        lambda r: r["bodySite"].append(cc("wound-site", "right-foot", v)))
    add("dressing body site code not in list", "proc.bodysite", D(10, site="abdomen", used=["foam"]),
        lambda r: r.__setitem__("bodySite", [other_cs("wound-site", "left-hip")]))
    add("dressing used code missing", "proc.usedcode.count", D(11), delk("usedCode"))
    add("dressing four dressings applied", "proc.usedcode.count", D(12, site="left-lower-leg", used=["foam", "silver", "compression"]),
        lambda r: r["usedCode"].append(cc("dressing-type", "alginate", v)))
    add("dressing used code not in list", "proc.usedcode", D(13, site="sacrum", used=["foam"]),
        lambda r: r["usedCode"].append(other_cs("dressing-type", "gauze")))
    add("dressing used code under SNOMED", "proc.usedcode", D(14, site="abdomen", used=["silver"]),
        lambda r: r.__setitem__("usedCode", [{"coding": [{"system": SCT, "code": "foam"}]}]))
    add("dressing used code with two codings", "C2.one-coding", D(15, site="abdomen", used=["foam"]),
        lambda r: r["usedCode"][0]["coding"].append({"system": SCT, "code": "771364005"}))
    add("dressing performer missing", "proc.performer.count", D(16), delk("performer"))
    add("dressing two performers", "proc.performer.count", D(17),
        lambda r: r["performer"].append({"actor": {"reference": "Practitioner/nurse-8"}}))
    add("dressing performer is an Organization", "proc.performer.actor", D(18),
        lambda r: r["performer"][0].__setitem__("actor", {"reference": "Organization/wound-team"}))
    add("next dressing due missing", "proc.nextdue.count", D(19), delk("extension"))
    add("next dressing due given twice", "proc.nextdue.count", D(20),
        lambda r: r["extension"].append(copy.deepcopy(r["extension"][0])))
    add("next dressing due as valueDateTime", "proc.nextdue.type", D(21),
        lambda r: r.__setitem__("extension", [{"url": EXT_NEXT, "valueDateTime": r["extension"][0]["valueDate"] + "T09:00:00+00:00"}]))
    add("next dressing due month only", "proc.nextdue.date", D(22, due_days=40),
        lambda r: r["extension"][0].__setitem__("valueDate", r["extension"][0]["valueDate"][:7]))
    add("next dressing due before performed", "R3", D(23, due_days=-1), lambda r: None)
    add("next dressing due a week before performed", "R3", D(24, due_days=-7), lambda r: None)
    add("compression on sacrum", "R4", D(25, site="sacrum", used=["foam", "compression"]), lambda r: None)
    add("compression on left foot", "R4", D(26, site="left-foot", used=["compression"]), lambda r: None)
    if v >= 3:
        add("hydrocolloid withdrawn, used alone", "proc.usedcode", D(27, site="sacrum", used=["foam"]),
            lambda r: r.__setitem__("usedCode", [cc("dressing-type", "hydrocolloid", 2)]))
        add("hydrocolloid withdrawn, with foam", "proc.usedcode", D(28, site="right-foot", used=["foam"]),
            lambda r: r["usedCode"].append(cc("dressing-type", "hydrocolloid", 2)))
        add("hydrocolloid withdrawn, on abdomen", "proc.usedcode", D(29, site="abdomen", used=["silver"]),
            lambda r: r["usedCode"].insert(0, cc("dressing-type", "hydrocolloid", 2, display=False)))
    return F


# ---------------------------------------------------------------- assemble and check

def main():
    v = VERSION
    cases = []
    for about, res in conforming(v):
        errs = check(res, v)
        assert not errs, (about, errs)
        cases.append({"about": about, "conforms": True, "why": "", "resource": res})
    for about, tag, res in faults(v):
        errs = check(res, v)
        assert errs == [tag], (about, tag, errs)
        cases.append({"about": about, "conforms": False, "why": WHY[tag], "resource": res})
    rnd = random.Random(1000 + v)
    rnd.shuffle(cases)
    out = []
    seen_res_ids = set()
    for n, c in enumerate(cases, 1):
        res = c["resource"]
        # keep resource ids unique within the file
        while res["id"] in seen_res_ids:
            res["id"] += "x"
        seen_res_ids.add(res["id"])
        change = False
        if v >= 2:
            change = (not check(res, v - 1)) != c["conforms"]
        out.append({"id": f"r{n:02d}", "about": c["about"],
                    "change": change, "conforms": c["conforms"], "why": c["why"], "resource": res})
    with open(os.path.join(HERE, "cases.json"), "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    verify(out, v)


def verify(out, v):
    # parse back, ids unique, profile under the canonical base, coverage summary
    with open(os.path.join(HERE, "cases.json")) as f:
        data = json.load(f)
    ids = [c["id"] for c in data]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for c in data:
        r = c["resource"]
        assert r.get("resourceType") and r.get("id"), c["id"]
        prof = r.get("meta", {}).get("profile", [])
        assert len(prof) == 1 and prof[0].startswith(BASE + "/StructureDefinition/"), c["id"]
        assert set(c) == {"id", "about", "change", "conforms", "why", "resource"}
        assert (c["why"] == "") == c["conforms"]
    n = len(data)
    nc = sum(c["conforms"] for c in data)
    nch = sum(c["change"] for c in data)
    # every code of every list used in a conforming record
    blob = json.dumps([c["resource"] for c in data if c["conforms"]])
    for csid, codes in lists(v).items():
        for code in codes:
            assert f'"system": "{CS(csid)}", "code": "{code}"' in blob, (csid, code)
    # every requirement broken at least once
    broken = {c["why"] for c in data if not c["conforms"]}
    missing = set(WHY_FOR(v).values()) - broken
    assert not missing, missing
    if v >= 2:
        assert nch >= 10, nch
    kinds = {}
    for c in data:
        k = c["resource"]["resourceType"]
        kinds.setdefault(k, [0, 0])[0 if c["conforms"] else 1] += 1
    print(f"v{v}: {n} cases, {nc} conform ({nc / n:.0%}), {n - nc} do not, {nch} change; by kind {kinds}")


WHY = {
    "C2.one-coding": "C2: a coded item has exactly one coding",
    "visit.visit-number.count": "home visit: exactly one visit-number identifier is required",
    "visit.referral.count": "home visit: at most one referral identifier",
    "visit.identifier.value": "home visit: visit-number and referral identifiers need a value",
    "visit.status": "home visit: status is fixed to finished",
    "visit.class": "home visit: class is fixed to v3-ActCode HH",
    "visit.type.count": "home visit: exactly one visit type is required",
    "visit.type.value": "home visit: visit type must be a code of visit-type",
    "visit.subject": "home visit: subject is required and references a Patient",
    "visit.participant.count": "home visit: 1 or 2 participants",
    "visit.participant.individual": "home visit: each participant's individual references a Practitioner",
    "visit.period": "home visit: period with start and end, each with time, is required",
    "visit.length.unit": "home visit: time with patient is in minutes (UCUM min)",
    "visit.photo.count": "home visit: exactly one photo-consent extension is required",
    "visit.photo.type": "home visit: photo-consent takes valueBoolean",
    "R1": "R1: a first-assessment visit requires the referral identifier",
    "R5": "R5: time with patient is 5 to 240 minutes",
    "obs.status": "wound assessment: status is fixed to final",
    "obs.code": "wound assessment: code is fixed to SNOMED CT 225552003",
    "obs.subject": "wound assessment: subject is required and references a Patient",
    "obs.encounter": "wound assessment: encounter is required as a reference Encounter/<id>",
    "obs.effective": "wound assessment: effectiveDateTime is required (no other effective[x] type)",
    "obs.effective.time": "wound assessment: effectiveDateTime is given with time (C4)",
    "obs.bodysite": "wound assessment: wound site is required, a code of wound-site",
    "obs.value": "wound assessment: wound type is required as valueCodeableConcept",
    "obs.value.code": "wound assessment: wound type must be a code of wound-type",
    "obs.component.code": "wound assessment: component code must be a code of assessment-item",
    "obs.length.count": "wound assessment: exactly one length component is required",
    "obs.width.count": "wound assessment: exactly one width component is required",
    "obs.exudate.count": "wound assessment: exactly one exudate component is required",
    "obs.pain.count": "wound assessment: at most one pain component",
    "obs.measure.type": "wound assessment: length and width take valueQuantity",
    "obs.measure.unit": "wound assessment: length and width are in cm (UCUM cm)",
    "obs.exudate.value": "wound assessment: exudate must be a code of exudate-amount",
    "obs.exudate.type": "wound assessment: exudate takes valueCodeableConcept",
    "obs.pain.type": "wound assessment: pain score takes valueInteger",
    "R2": "R2: width is not greater than length",
    "R6": "R6: length and width are greater than 0 and at most 100 cm",
    "R7": "R7: pain score is 0 to 10",
    "obs.tissue.count": "wound assessment: exactly one wound bed tissue component is required",
    "obs.tissue.value": "wound assessment: wound bed tissue must be a code of wound-bed-tissue",
    "obs.tissue.type": "wound assessment: wound bed tissue takes valueCodeableConcept",
    "R8": "R8: a diabetic foot ulcer is on the left or right foot",
    "proc.status": "dressing change: status is fixed to completed",
    "proc.code": "dressing change: code is fixed to SNOMED CT 182531007",
    "proc.subject": "dressing change: subject references a Patient",
    "proc.encounter": "dressing change: encounter is required as a reference Encounter/<id>",
    "proc.performed": "dressing change: performedDateTime is required (no other performed[x] type)",
    "proc.performed.time": "dressing change: performedDateTime is given with time (C4)",
    "proc.bodysite.count": "dressing change: exactly one wound site is required",
    "proc.bodysite": "dressing change: wound site must be a code of wound-site",
    "proc.usedcode.count": "dressing change: 1 to 3 dressings applied",
    "proc.usedcode": "dressing change: each dressing applied must be a code of dressing-type",
    "proc.performer.count": "dressing change: exactly one performer is required",
    "proc.performer.actor": "dressing change: performer.actor references a Practitioner",
    "proc.nextdue.count": "dressing change: exactly one next-dressing-due extension is required",
    "proc.nextdue.type": "dressing change: next-dressing-due takes valueDate",
    "proc.nextdue.date": "dressing change: next-dressing-due is a full date (C4)",
    "R3": "R3: next dressing due is not before the date performed",
    "R4": "R4: compression is applied only on a lower leg",
}


def WHY_FOR(v):
    skip = set()
    if v < 2:
        skip |= {"obs.tissue.count", "obs.tissue.value", "obs.tissue.type"}
    if v < 3:
        skip |= {"R8"}
    return {k: t for k, t in WHY.items() if k not in skip}


if __name__ == "__main__":
    main()
