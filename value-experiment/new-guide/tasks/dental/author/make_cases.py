#!/usr/bin/env python3
"""Generate v1/cases.json, v2/cases.json and v3/cases.json for the dental guide.

Every record is checked twice before it is written:
  * fhir_errors()  - a light check that the record is valid FHIR R4 on its own;
  * brief_errors() - the brief of a version, written out in Python.
A conforming case must give no brief error; a non-conforming case exactly one.
"change" is computed: the verdict under this version's brief differs from the
verdict under the previous version's brief.

Usage: python3 make_cases.py        (writes all three versions and checks them)
"""
import copy
import datetime
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

B = "http://example.org/fhir/dental"
SD = B + "/StructureDefinition/"
CSB = B + "/CodeSystem/"
PROF = {
    "exam": SD + "dental-examination",
    "bpe": SD + "bpe-record",
    "plan": SD + "planned-treatment",
}
EXT = {
    "recall": SD + "recall-interval",
    "furc": SD + "furcation",
    "tooth": SD + "tooth",
    "fee": SD + "estimated-fee",
}
SYS = {k: CSB + k for k in
       ["exam-type", "dental-observation", "bpe-sextant", "bpe-score", "treatment-type"]}
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"
SCT = "http://snomed.info/sct"
LOINC = "http://loinc.org"

EXAM_TYPES = {
    "comprehensive": "Comprehensive oral examination",
    "periodic": "Periodic oral examination",
    "limited": "Limited (problem-focused) examination",
}
OBS_CODES = {"bpe": "Basic periodontal examination"}
SEXTANTS = {
    "S1": "Upper right sextant (teeth 18-14)",
    "S2": "Upper anterior sextant (teeth 13-23)",
    "S3": "Upper left sextant (teeth 24-28)",
    "S4": "Lower left sextant (teeth 34-38)",
    "S5": "Lower anterior sextant (teeth 33-43)",
    "S6": "Lower right sextant (teeth 44-48)",
}
SCORES = {
    "0": "No pocket over 3.5 mm, no calculus, no bleeding on probing",
    "1": "No pocket over 3.5 mm, no calculus, bleeding on probing",
    "2": "No pocket over 3.5 mm, calculus or plaque-retentive factor present",
    "3": "Deepest pocket 3.5 mm to 5.5 mm",
    "4": "Deepest pocket over 5.5 mm",
    "X": "Sextant excluded (fewer than two teeth)",
}
TREAT_V1 = {
    "scale-polish": "Scale and polish",
    "composite-filling": "Composite filling",
    "amalgam-filling": "Amalgam filling",
    "extraction": "Extraction",
    "root-canal": "Root canal treatment",
    "crown": "Crown",
}
TREAT_V3 = {k: v for k, v in TREAT_V1.items() if k != "amalgam-filling"}
TREAT_V3.update({"implant": "Implant", "fissure-sealant": "Fissure sealant"})


def treatments(v):
    return TREAT_V3 if v >= 3 else TREAT_V1


FEES = {"scale-polish": 65, "composite-filling": 120, "amalgam-filling": 90,
        "extraction": 150, "root-canal": 450, "crown": 600, "implant": 2200,
        "fissure-sealant": 35}
FDI = [q * 10 + t for q in range(1, 5) for t in range(1, 9)]

PATIENTS = ["pat-%02d" % i for i in range(1, 15)]
DENTISTS = ["dr-okafor", "dr-lindqvist", "dr-mehta", "dr-novak"]
SURGERIES = ["surgery-1", "surgery-2", "surgery-3"]
COMPLAINTS = ["Pain lower left when chewing", "Chipped upper front tooth",
              "Bleeding gums when brushing", "Sensitivity to cold drinks",
              "Lost filling upper right", "Swelling near lower wisdom tooth"]
NOTES = ["Patient anxious; prefers morning appointments.",
         "Oral hygiene advice given.", "Radiographs taken: two bitewings.",
         "Patient asked for a written estimate.", "Medical history reviewed, no change."]

# ---------------------------------------------------------------- helpers


def coding(system, code, display=None):
    c = {"system": system, "code": code}
    if display:
        c["display"] = display
    return c


def cc(system, code, display=None):
    return {"coding": [coding(system, code, display)]}


def ref(t, i):
    return {"reference": "%s/%s" % (t, i)}


def disp(rng, table, code):
    return table[code] if rng.random() < 0.5 else None


def rand_dt(rng):
    d = datetime.date(2026, 1, 5) + datetime.timedelta(days=rng.randrange(0, 300))
    return "%sT%02d:%02d:00Z" % (d.isoformat(), rng.choice([8, 9, 10, 11, 14, 15, 16]),
                                rng.choice([0, 15, 30, 45]))


# ---------------------------------------------------------------- builders
# Each builder makes a record that meets the brief of version v.
# Keyword arguments force a choice; None leaves it to the random generator.


def gen_exam(rng, v, type=None, location=None, reason=None, note=None, recall=None,
             reason_coding=None, performed=None):
    typ = type or rng.choice(list(EXAM_TYPES))
    if reason is None:
        reason = True if typ == "limited" else rng.random() < 0.35
    if location is None:
        location = rng.random() < 0.6
    if note is None:
        note = rng.random() < 0.4
    if recall is None:
        recall = rng.choice([3, 6, 6, 9, 12, 12, 18, 24])
    r = {
        "resourceType": "Procedure", "id": "x", "meta": {"profile": [PROF["exam"]]},
        "extension": [{"url": EXT["recall"], "valueInteger": recall}],
        "status": "completed",
        "code": cc(SYS["exam-type"], typ, disp(rng, EXAM_TYPES, typ)),
        "subject": ref("Patient", rng.choice(PATIENTS)),
        "performedDateTime": performed or rand_dt(rng),
        "performer": [{"actor": ref("Practitioner", rng.choice(DENTISTS))}],
    }
    if location:
        r["location"] = ref("Location", rng.choice(SURGERIES))
    if reason:
        rc = {"text": rng.choice(COMPLAINTS)}
        if reason_coding or (reason_coding is None and rng.random() < 0.3):
            rc["coding"] = [coding(SCT, "22253000")]
        r["reasonCode"] = [rc]
    if note:
        r["note"] = [{"text": rng.choice(NOTES)}]
    return r


def gen_bpe(rng, v, scores=None, furc=None, note=None, shuffle=None):
    if scores is None:
        scores = [rng.choice(["0", "1", "1", "2", "2", "3", "4", "X"]) for _ in range(6)]
    if furc is None:
        furc = {}
        for i, s in enumerate(scores):
            if s != "X" and rng.random() < 0.15:
                furc[i] = rng.random() < 0.7
    if note is None:
        note = rng.random() < 0.4
    comps = []
    for i, (sx, s) in enumerate(zip(SEXTANTS, scores)):
        c = {}
        if i in furc:
            c["extension"] = [{"url": EXT["furc"], "valueBoolean": furc[i]}]
        c["code"] = cc(SYS["bpe-sextant"], sx, disp(rng, SEXTANTS, sx))
        c["valueCodeableConcept"] = cc(SYS["bpe-score"], s, disp(rng, SCORES, s))
        comps.append(c)
    if shuffle or (shuffle is None and rng.random() < 0.25):
        rng.shuffle(comps)
    r = {
        "resourceType": "Observation", "id": "x", "meta": {"profile": [PROF["bpe"]]},
        "status": "final",
        "category": [{"coding": [coding(OBSCAT, "exam")]}],
        "code": cc(SYS["dental-observation"], "bpe", disp(rng, OBS_CODES, "bpe")),
        "subject": ref("Patient", rng.choice(PATIENTS)),
        "partOf": [ref("Procedure", "exam-%03d" % rng.randrange(1, 400))],
        "effectiveDateTime": rand_dt(rng),
        "performer": [ref("Practitioner", rng.choice(DENTISTS))],
        "component": comps,
    }
    if note:
        r["note"] = [{"text": rng.choice(NOTES)}]
    return r


def gen_plan(rng, v, code=None, occ=None, tooth=None, reasons=None, note=None,
             status=None, fee=None):
    """occ: None random, False none, 'same' same day as authoredOn, 'later'."""
    tcode = code or rng.choice(list(treatments(v)))
    if status is None:
        status = rng.choice(["active", "active", "active", "completed", "on-hold",
                             "draft", "revoked"])
    if occ is None:
        occ = rng.choice([False, "same", "later", "later"])
    if v >= 3 and status == "completed" and not occ:
        occ = "later"
    if tooth is None:
        tooth = None if tcode == "scale-polish" else rng.choice(FDI)
    if reasons is None:
        reasons = rng.choice([0, 0, 1, 1, 2])
    if note is None:
        note = rng.random() < 0.35
    authored = datetime.date(2026, 1, 5) + datetime.timedelta(days=rng.randrange(0, 280))
    r = {"resourceType": "ServiceRequest", "id": "x", "meta": {"profile": [PROF["plan"]]}}
    exts = []
    if tooth is not None:
        exts.append({"url": EXT["tooth"], "valueInteger": tooth})
    if v >= 2:
        if fee is None:
            fee = 0 if rng.random() < 0.1 else FEES[tcode]
        exts.append({"url": EXT["fee"], "valueMoney": {"value": fee, "currency": "GBP"}})
    if exts:
        r["extension"] = exts
    r.update({
        "status": status,
        "intent": "plan",
        "code": cc(SYS["treatment-type"], tcode, disp(rng, treatments(v), tcode)),
        "subject": ref("Patient", rng.choice(PATIENTS)),
        "authoredOn": authored.isoformat(),
        "requester": ref("Practitioner", rng.choice(DENTISTS)),
    })
    if occ == "same":
        r["occurrenceDateTime"] = authored.isoformat()
    elif occ == "later":
        r["occurrenceDateTime"] = (authored + datetime.timedelta(
            days=rng.randrange(1, 60))).isoformat()
    if reasons:
        r["reasonReference"] = [ref("Observation", "bpe-%03d" % rng.randrange(1, 400))
                                for _ in range(reasons)]
    if note:
        r["note"] = [{"text": rng.choice(NOTES)}]
    return r


GEN = {"exam": gen_exam, "bpe": gen_bpe, "plan": gen_plan}

# ---------------------------------------------------------------- the brief in code

REF_RE = r"%s/[A-Za-z0-9\-.]{1,64}"
DATE_RE = r"\d{4}-\d{2}-\d{2}"


def ref_ok(x, t):
    return (isinstance(x, dict) and isinstance(x.get("reference"), str)
            and re.fullmatch(REF_RE % t, x["reference"]) is not None)


def coded(x, system, codes, item):
    """Errors of a coded item: exactly one coding, of `system`, code in `codes`."""
    if x is None:
        return [item + " missing"]
    cs = x.get("coding", [])
    if not cs:
        return [item + " missing coding"]
    if len(cs) != 1:
        return [item + " more than one coding"]
    if cs[0].get("system") != system or cs[0].get("code") not in codes:
        return [item + " code not in its list"]
    return []


def fixed(x, system, code, item):
    if x is None:
        return [item + " missing"]
    cs = x.get("coding", [])
    if len(cs) > 1:
        return [item + " more than one coding"]
    if len(cs) != 1 or cs[0].get("system") != system or cs[0].get("code") != code:
        return [item + " fixed value changed"]
    return []


def exts(node, url):
    return [e for e in node.get("extension", []) if e.get("url") == url]


def ext_value(e, key):
    vals = [k for k in e if k.startswith("value")]
    return e[key] if vals == [key] else None


def ext_positions(node, path=()):
    out = []
    if isinstance(node, dict):
        for e in node.get("extension", []):
            out.append((e.get("url"), path))
        for k, val in node.items():
            if k != "extension":
                out += ext_positions(val, path + (k,))
    elif isinstance(node, list):
        for x in node:
            out += ext_positions(x, path)
    return out


def known_ext(v):
    places = {EXT["recall"]: ("Procedure", ()), EXT["furc"]: ("Observation", ("component",)),
              EXT["tooth"]: ("ServiceRequest", ())}
    if v >= 2:
        places[EXT["fee"]] = ("ServiceRequest", ())
    return places


def brief_errors(r, v):
    E = []
    prof = r.get("meta", {}).get("profile", [])
    kind = {p: k for k, p in PROF.items()}.get(prof[0]) if len(prof) == 1 else None
    if kind is None:
        return ["C2 profile"]
    for url, path in ext_positions(r):
        where = known_ext(v).get(url)
        if where and where != (r["resourceType"], path):
            E.append("extension %s carried in the wrong place" % url)
    if kind == "exam":
        if r.get("status") != "completed":
            E.append("E1 status")
        E += coded(r.get("code"), SYS["exam-type"], EXAM_TYPES, "E2")
        if not ref_ok(r.get("subject"), "Patient"):
            E.append("E3 patient")
        if "performedDateTime" not in r:
            E.append("E4 performedDateTime")
        perf = r.get("performer", [])
        if len(perf) != 1:
            E.append("E5 count")
        elif not ref_ok(perf[0].get("actor"), "Practitioner"):
            E.append("E5 reference")
        if "location" in r and not ref_ok(r["location"], "Location"):
            E.append("E6 reference")
        rc = r.get("reasonCode", [])
        if len(rc) > 1:
            E.append("E7 count")
        elif rc and not rc[0].get("text"):
            E.append("E7 text")
        rec = exts(r, EXT["recall"])
        if len(rec) != 1:
            E.append("E8 count")
        else:
            val = ext_value(rec[0], "valueInteger")
            if not isinstance(val, int):
                E.append("E8 type")
            elif not 3 <= val <= 24:
                E.append("R2 range")
        if len(r.get("note", [])) > 1:
            E.append("E9 count")
        code = (r.get("code") or {}).get("coding", [{}])[0].get("code")
        if code == "limited" and not rc:
            E.append("R1 limited needs reason")
    elif kind == "bpe":
        if r.get("status") != "final":
            E.append("B1 status")
        cats = r.get("category", [])
        if len(cats) != 1:
            E.append("B2 count")
        else:
            E += fixed(cats[0], OBSCAT, "exam", "B2")
        E += fixed(r.get("code"), SYS["dental-observation"], "bpe", "B3")
        if not ref_ok(r.get("subject"), "Patient"):
            E.append("B4 patient")
        po = r.get("partOf", [])
        if len(po) != 1:
            E.append("B5 count")
        elif not ref_ok(po[0], "Procedure"):
            E.append("B5 reference")
        if "effectiveDateTime" not in r:
            E.append("B6 effectiveDateTime")
        perf = r.get("performer", [])
        if len(perf) != 1:
            E.append("B7 count")
        elif not ref_ok(perf[0], "Practitioner"):
            E.append("B7 reference")
        seen = {s: 0 for s in SEXTANTS}
        for c in r.get("component", []):
            cs = c.get("code", {}).get("coding", [])
            mine = [x.get("code") for x in cs
                    if x.get("system") == SYS["bpe-sextant"] and x.get("code") in SEXTANTS]
            if not mine:
                E.append("B8a component not of a listed sextant")
                continue
            if len(cs) != 1:
                E.append("B8a more than one coding")
            seen[mine[0]] += 1
            vcc = c.get("valueCodeableConcept")
            if vcc is None:
                E.append("B8b score missing")
                score = None
            else:
                errs = coded(vcc, SYS["bpe-score"], SCORES, "B8b")
                E += errs
                score = None if errs else vcc["coding"][0]["code"]
            fu = exts(c, EXT["furc"])
            if len(fu) > 1:
                E.append("B8c count")
            elif fu:
                if not isinstance(ext_value(fu[0], "valueBoolean"), bool):
                    E.append("B8c type")
                elif score == "X":
                    E.append("R3 excluded sextant with furcation")
        for s, n in seen.items():
            if n != 1:
                E.append("B8 sextant %s given %d times" % (s, n))
        if len(r.get("note", [])) > 1:
            E.append("B9 count")
    elif kind == "plan":
        if r.get("intent") != "plan":
            E.append("P2 intent")
        E += coded(r.get("code"), SYS["treatment-type"], treatments(v), "P3")
        if not ref_ok(r.get("subject"), "Patient"):
            E.append("P4 patient")
        if not ref_ok(r.get("requester"), "Practitioner"):
            E.append("P5 requester")
        au = r.get("authoredOn")
        if au is None:
            E.append("P6 missing")
        elif not re.fullmatch(DATE_RE, au):
            E.append("P6 not a date")
        oc = r.get("occurrenceDateTime")
        if "occurrencePeriod" in r:
            E.append("P7 type")
        if oc is not None and not re.fullmatch(DATE_RE, oc):
            E.append("P7 not a date")
        th = exts(r, EXT["tooth"])
        if len(th) > 1:
            E.append("P8 count")
        elif th:
            tv = ext_value(th[0], "valueInteger")
            if not isinstance(tv, int):
                E.append("P8 type")
            elif tv not in FDI:
                E.append("P8 not a permanent tooth")
        for rr in r.get("reasonReference", []):
            if not ref_ok(rr, "Observation"):
                E.append("P9 reference")
        if len(r.get("note", [])) > 1:
            E.append("P10 count")
        if v >= 2:
            fe = exts(r, EXT["fee"])
            if len(fe) != 1:
                E.append("P11 count")
            else:
                m = ext_value(fe[0], "valueMoney")
                if not isinstance(m, dict):
                    E.append("P11 type")
                elif "value" not in m:
                    E.append("P11 amount missing")
                elif m.get("currency") != "GBP":
                    E.append("P11 currency")
                elif m["value"] < 0:
                    E.append("P11 negative")
        if (au and oc and re.fullmatch(DATE_RE, au) and re.fullmatch(DATE_RE, oc)
                and oc < au):
            E.append("R4 planned date before authoredOn")
        tc = (r.get("code") or {}).get("coding", [{}])[0].get("code")
        if tc == "scale-polish" and th:
            E.append("R5 scale-polish with tooth")
        if tc is not None and tc != "scale-polish" and not th:
            E.append("R5 tooth missing")
        if v >= 3 and r.get("status") == "completed" and oc is None:
            E.append("R6 completed without planned date")
    return E


# ---------------------------------------------------------------- FHIR R4 sanity

ALLOWED = {
    "Procedure": {"resourceType", "id", "meta", "extension", "status", "code", "subject",
                  "performedDateTime", "performedString", "performer", "location",
                  "reasonCode", "note"},
    "Observation": {"resourceType", "id", "meta", "extension", "status", "category", "code",
                    "subject", "partOf", "effectiveDateTime", "effectivePeriod",
                    "performer", "component", "note"},
    "ServiceRequest": {"resourceType", "id", "meta", "extension", "status", "intent", "code",
                       "subject", "requester", "authoredOn", "occurrenceDateTime",
                       "occurrencePeriod", "reasonReference", "note"},
}
DT_RE = (r"\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2}))?)?)?")


def fhir_errors(r):
    E = []
    rt = r.get("resourceType")
    if rt not in ALLOWED:
        return ["resourceType"]
    if set(r) - ALLOWED[rt]:
        E.append("unknown elements %s" % (set(r) - ALLOWED[rt]))
    if not re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", r.get("id", "")):
        E.append("id")

    def walk(n, path):
        if isinstance(n, dict):
            if "extension" in n:
                for e in n["extension"]:
                    vals = [k for k in e if k.startswith("value")]
                    if not isinstance(e.get("url"), str) or len(vals) != 1 or set(e) - {"url", vals[0]}:
                        E.append("bad extension at %s" % path)
            if "coding" in n:
                for c in n["coding"]:
                    if not (isinstance(c.get("system"), str) and isinstance(c.get("code"), str)
                            and c["code"] == c["code"].strip() and c["code"]):
                        E.append("bad coding at %s" % path)
            for k, x in n.items():
                if (k.endswith("DateTime") or k in ("authoredOn", "start")) and isinstance(x, str):
                    if not re.fullmatch(DT_RE, x):
                        E.append("bad dateTime %s" % k)
                walk(x, path + "." + k)
        elif isinstance(n, list):
            if not n:
                E.append("empty array at %s" % path)
            for x in n:
                walk(x, path)
    walk(r, rt)
    for k in ("subject", "location", "requester"):
        if k in r and not (r[k].get("reference") or r[k].get("display")):
            E.append("empty reference")
    for n in r.get("note", []):
        if not isinstance(n.get("text"), str):
            E.append("note text")
    if rt == "Procedure":
        if r.get("status") not in {"preparation", "in-progress", "not-done", "on-hold",
                                   "stopped", "completed", "entered-in-error", "unknown"}:
            E.append("Procedure.status")
        if "subject" not in r:
            E.append("Procedure.subject")
        for p in r.get("performer", []):
            if "actor" not in p:
                E.append("performer.actor")
        if "performedDateTime" in r and "performedString" in r:
            E.append("two performed[x]")
    if rt == "Observation":
        if r.get("status") not in {"registered", "preliminary", "final", "amended",
                                   "corrected", "cancelled", "entered-in-error", "unknown"}:
            E.append("Observation.status")
        if "code" not in r:
            E.append("Observation.code")
        for c in r.get("component", []):
            if "code" not in c:
                E.append("component.code")
            if set(c) - {"extension", "code", "valueCodeableConcept", "valueString"}:
                E.append("component elements")
            if "valueCodeableConcept" in c and "valueString" in c:
                E.append("two component values")
        if "effectiveDateTime" in r and "effectivePeriod" in r:
            E.append("two effective[x]")
    if rt == "ServiceRequest":
        if r.get("status") not in {"draft", "active", "on-hold", "revoked", "completed",
                                   "entered-in-error", "unknown"}:
            E.append("ServiceRequest.status")
        if r.get("intent") not in {"proposal", "plan", "directive", "order", "original-order",
                                   "reflex-order", "filler-order", "instance-order", "option"}:
            E.append("ServiceRequest.intent")
        if "subject" not in r:
            E.append("ServiceRequest.subject")
        if "occurrenceDateTime" in r and "occurrencePeriod" in r:
            E.append("two occurrence[x]")
    if "extension" in r and r["extension"] == []:
        E.append("empty extension")
    return E


# ---------------------------------------------------------------- faults


def F(kind, about, why, mut, **base):
    return {"kind": kind, "about": about, "why": why, "mut": mut, "base": base}


def setk(k, val):
    def m(r):
        r[k] = val
    return m


def delk(*ks):
    def m(r):
        for k in ks:
            del r[k]
    return m


def ext_of(r, url):
    return [e for e in r["extension"] if e["url"] == url][0]


def drop_ext(r, url):
    r["extension"] = [e for e in r.get("extension", []) if e["url"] != url]
    if not r["extension"]:
        del r["extension"]


def m_recall(val_key, val):
    def m(r):
        e = ext_of(r, EXT["recall"])
        e.pop("valueInteger")
        e[val_key] = val
    return m


def m_comp(i, fn):
    def m(r):
        fn(r["component"][i])
    return m


def m_tooth(val_key, val):
    def m(r):
        e = ext_of(r, EXT["tooth"])
        e.pop("valueInteger")
        e[val_key] = val
    return m


def m_fee(fn):
    def m(r):
        fn(ext_of(r, EXT["fee"]))
    return m


def unordered(**kw):
    kw.setdefault("shuffle", False)
    return kw


def faults_exam():
    return [
        F("exam", "status not completed", "E1: an examination's status is fixed to completed",
          setk("status", "in-progress")),
        F("exam", "examination type missing", "E2: the examination type (code) is required",
          delk("code")),
        F("exam", "examination type not in list",
          "E2: 'emergency' is not a code of the examination type list",
          setk("code", cc(SYS["exam-type"], "emergency"))),
        F("exam", "examination type under SNOMED CT",
          "E2: the examination type must be coded in the exam-type code system",
          setk("code", cc(SCT, "periodic"))),
        F("exam", "examination type with two codings",
          "E2: the examination type holds exactly one coding",
          lambda r: r["code"]["coding"].append(coding(SCT, "71388002")), type="periodic"),
        F("exam", "patient is a Group", "E3: the patient must be a reference to a Patient",
          setk("subject", ref("Group", "family-07"))),
        F("exam", "patient as absolute url",
          "E3/C4: the patient reference must be the relative form Patient/<id>",
          setk("subject", {"reference": "http://example.org/fhir/Patient/pat-03"})),
        F("exam", "patient display only",
          "E3/C4: the patient must be given as reference text Patient/<id>",
          setk("subject", {"display": "Ana Silva"})),
        F("exam", "examination date missing", "E4: the examination date/time is required",
          delk("performedDateTime")),
        F("exam", "examination date as string",
          "E4: the examination date/time must be performedDateTime, not another type",
          lambda r: (r.pop("performedDateTime"), r.__setitem__("performedString", "2 March 2026, morning"))),
        F("exam", "dentist missing", "E5: the examining dentist (performer) is required",
          delk("performer")),
        F("exam", "two dentists", "E5: exactly one performer may be given",
          lambda r: r["performer"].append({"actor": ref("Practitioner", "dr-novak")})),
        F("exam", "dentist is an Organization",
          "E5: the performer's actor must reference a Practitioner",
          lambda r: r["performer"][0].__setitem__("actor", ref("Organization", "riverside-dental"))),
        F("exam", "dentist display only",
          "E5/C4: the performer's actor must be given as reference text Practitioner/<id>",
          lambda r: r["performer"][0].__setitem__("actor", {"display": "Dr Okafor"})),
        F("exam", "surgery display only",
          "E6/C4: the surgery, when given, must be reference text Location/<id>",
          setk("location", {"display": "Surgery 2"})),
        F("exam", "two reasons for attendance", "E7: at most one reasonCode may be given",
          lambda r: r["reasonCode"].append({"text": "Also wants whitening advice"}), reason=True),
        F("exam", "reason without text", "E7: a reason for attendance must carry text",
          setk("reasonCode", [{"coding": [coding(SCT, "22253000")]}]), type="periodic"),
        F("exam", "recall interval missing", "E8: the recall interval extension is required",
          lambda r: drop_ext(r, EXT["recall"])),
        F("exam", "recall interval as string",
          "E8: the recall interval must be valueInteger, not another type",
          m_recall("valueString", "6")),
        F("exam", "recall interval twice", "E8: exactly one recall interval may be given",
          lambda r: r["extension"].append({"url": EXT["recall"], "valueInteger": 12})),
        F("exam", "recall interval 2 months", "R2: the recall interval must be 3 to 24 months",
          m_recall("valueInteger", 2)),
        F("exam", "recall interval 30 months", "R2: the recall interval must be 3 to 24 months",
          m_recall("valueInteger", 30)),
        F("exam", "limited exam without reason",
          "R1: a limited examination requires a reason for attendance",
          delk("reasonCode"), type="limited"),
        F("exam", "two notes", "E9: at most one note may be given",
          lambda r: r.__setitem__("note", [{"text": NOTES[0]}, {"text": NOTES[1]}])),
    ]


def faults_bpe():
    other_comp = lambda code: (lambda r: r["component"].append(
        {"code": code, "valueCodeableConcept": cc(SYS["bpe-score"], "1")}))
    return [
        F("bpe", "status preliminary", "B1: a BPE record's status is fixed to final",
          setk("status", "preliminary")),
        F("bpe", "category missing", "B2: the category is required", delk("category")),
        F("bpe", "category vital-signs", "B2: the category is fixed to observation-category exam",
          setk("category", [{"coding": [coding(OBSCAT, "vital-signs")]}])),
        F("bpe", "two categories", "B2: exactly one category may be given",
          lambda r: r["category"].append({"coding": [coding(OBSCAT, "imaging")]})),
        F("bpe", "category with two codings", "B2: the category holds exactly one coding",
          lambda r: r["category"][0]["coding"].append(coding(SCT, "404684003"))),
        F("bpe", "code bpe under LOINC",
          "B3: the code is fixed to bpe in the dental-observation code system",
          setk("code", cc(LOINC, "bpe"))),
        F("bpe", "code not bpe",
          "B3: the code is fixed to bpe; 'pocket-chart' is not in the dental-observation list",
          setk("code", cc(SYS["dental-observation"], "pocket-chart"))),
        F("bpe", "code with two codings", "B3: the code holds exactly one coding",
          lambda r: r["code"]["coding"].append(coding(SCT, "404684003"))),
        F("bpe", "patient missing", "B4: the patient (subject) is required", delk("subject")),
        F("bpe", "patient is a Group", "B4: the patient must be a reference to a Patient",
          setk("subject", ref("Group", "family-02"))),
        F("bpe", "patient display only",
          "B4/C4: the patient must be given as reference text Patient/<id>",
          setk("subject", {"display": "Tom Becker"})),
        F("bpe", "examination missing", "B5: the examination (partOf) is required",
          delk("partOf")),
        F("bpe", "two examinations", "B5: exactly one partOf may be given",
          lambda r: r["partOf"].append(ref("Procedure", "exam-999"))),
        F("bpe", "partOf an ImagingStudy", "B5: partOf must reference a Procedure",
          setk("partOf", [ref("ImagingStudy", "opg-12")])),
        F("bpe", "partOf display only",
          "B5/C4: partOf must be given as reference text Procedure/<id>",
          setk("partOf", [{"display": "Examination of 2 March"}])),
        F("bpe", "date missing", "B6: the date/time of the BPE is required",
          delk("effectiveDateTime")),
        F("bpe", "date as period",
          "B6: the date/time must be effectiveDateTime, not another type",
          lambda r: r.__setitem__("effectivePeriod", {"start": r.pop("effectiveDateTime")})),
        F("bpe", "dentist missing", "B7: the dentist (performer) is required", delk("performer")),
        F("bpe", "two performers", "B7: exactly one performer may be given",
          lambda r: r["performer"].append(ref("Practitioner", "dr-novak"))),
        F("bpe", "performer is an Organization", "B7: the performer must reference a Practitioner",
          setk("performer", [ref("Organization", "riverside-dental")])),
        F("bpe", "performer display only",
          "B7/C4: the performer must be given as reference text Practitioner/<id>",
          setk("performer", [{"display": "Dr Mehta"}])),
        F("bpe", "sextant S4 missing", "B8: a score for each of the six sextants is required (S4 missing)",
          lambda r: r.__setitem__("component", [c for c in r["component"]
                                                if c["code"]["coding"][0]["code"] != "S4"])),
        F("bpe", "sextant S2 twice", "B8: each sextant is scored exactly once (S2 twice)",
          lambda r: r["component"].append(copy.deepcopy(
              [c for c in r["component"] if c["code"]["coding"][0]["code"] == "S2"][0]))),
        F("bpe", "component code S7 not in list",
          "B8a: 'S7' is not a code of the sextant list; no other component is allowed",
          other_comp(cc(SYS["bpe-sextant"], "S7")), **unordered()),
        F("bpe", "component code under SNOMED CT",
          "B8a: a component's code must be of the bpe-sextant code system",
          other_comp(cc(SCT, "S3"))),
        F("bpe", "sextant code with two codings", "B8a: a component's code holds exactly one coding",
          m_comp(0, lambda c: c["code"]["coding"].append(coding(SCT, "245772004")))),
        F("bpe", "sextant score missing", "B8b: each sextant's score is required",
          m_comp(1, lambda c: c.pop("valueCodeableConcept"))),
        F("bpe", "sextant score as string",
          "B8b: the score must be valueCodeableConcept, not another type",
          m_comp(2, lambda c: (c.pop("valueCodeableConcept"), c.__setitem__("valueString", "3")))),
        F("bpe", "score 5 not in list", "B8b: '5' is not a code of the BPE score list",
          m_comp(3, lambda c: c.__setitem__("valueCodeableConcept", cc(SYS["bpe-score"], "5")))),
        F("bpe", "score under SNOMED CT", "B8b: a score must be coded in the bpe-score code system",
          m_comp(4, lambda c: c.__setitem__("valueCodeableConcept", cc(SCT, "3")))),
        F("bpe", "score with two codings", "B8b: a score holds exactly one coding",
          m_comp(5, lambda c: c["valueCodeableConcept"]["coding"].append(coding(SCT, "404684003")))),
        F("bpe", "furcation as string", "B8c: the furcation flag must be valueBoolean",
          m_comp(0, lambda c: c.__setitem__("extension", [{"url": EXT["furc"], "valueString": "yes"}])),
          scores=["3", "2", "1", "2", "0", "2"], furc={}),
        F("bpe", "furcation twice", "B8c: at most one furcation flag per sextant",
          m_comp(5, lambda c: c.__setitem__("extension", [{"url": EXT["furc"], "valueBoolean": True},
                                                          {"url": EXT["furc"], "valueBoolean": False}])),
          scores=["2", "2", "1", "2", "3", "4"], furc={}, shuffle=False),
        F("bpe", "furcation on the record",
          "B8c: the furcation flag is carried on a component, not on the Observation",
          setk("extension", [{"url": EXT["furc"], "valueBoolean": True}])),
        F("bpe", "excluded sextant with furcation",
          "R3: a sextant scored X carries no furcation flag",
          m_comp(2, lambda c: c.__setitem__("extension", [{"url": EXT["furc"], "valueBoolean": False}])),
          scores=["1", "2", "X", "3", "1", "2"], furc={}, shuffle=False),
        F("bpe", "two notes", "B9: at most one note may be given",
          lambda r: r.__setitem__("note", [{"text": NOTES[2]}, {"text": NOTES[3]}])),
    ]


def faults_plan(v):
    return [
        F("plan", "intent proposal", "P2: a planned treatment's intent is fixed to plan",
          setk("intent", "proposal")),
        F("plan", "treatment missing", "P3: the treatment (code) is required", delk("code"),
          code="scale-polish"),
        F("plan", "treatment not in list", "P3: 'whitening' is not a code of the treatment list",
          setk("code", cc(SYS["treatment-type"], "whitening")), code="composite-filling"),
        F("plan", "treatment under SNOMED CT",
          "P3: the treatment must be coded in the treatment-type code system",
          setk("code", cc(SCT, "extraction")), code="extraction"),
        F("plan", "treatment with two codings", "P3: the treatment holds exactly one coding",
          lambda r: r["code"]["coding"].append(coding(SCT, "71388002")), code="crown"),
        F("plan", "patient is a Group", "P4: the patient must be a reference to a Patient",
          setk("subject", ref("Group", "family-11"))),
        F("plan", "patient display only",
          "P4/C4: the patient must be given as reference text Patient/<id>",
          setk("subject", {"display": "Leila Haddad"})),
        F("plan", "dentist missing", "P5: the planning dentist (requester) is required",
          delk("requester")),
        F("plan", "requester is an Organization", "P5: the requester must reference a Practitioner",
          setk("requester", ref("Organization", "riverside-dental"))),
        F("plan", "requester display only",
          "P5/C4: the requester must be given as reference text Practitioner/<id>",
          setk("requester", {"display": "Dr Lindqvist"})),
        F("plan", "date planned missing", "P6: the date the plan was made (authoredOn) is required",
          delk("authoredOn"), occ=False),
        F("plan", "authoredOn with a time", "P6: authoredOn must be a date (YYYY-MM-DD) without time",
          lambda r: r.__setitem__("authoredOn", r["authoredOn"] + "T10:00:00Z"), occ=False),
        F("plan", "planned date as period",
          "P7: the planned date must be occurrenceDateTime, not another type",
          lambda r: r.__setitem__("occurrencePeriod", {"start": r.pop("occurrenceDateTime")}),
          occ="later", status="active"),
        F("plan", "planned date with a time",
          "P7: occurrenceDateTime must be a date (YYYY-MM-DD) without time",
          lambda r: r.__setitem__("occurrenceDateTime", r["occurrenceDateTime"] + "T14:30:00Z"),
          occ="later"),
        F("plan", "tooth as string", "P8: the tooth must be valueInteger",
          m_tooth("valueString", "36"), code="root-canal"),
        F("plan", "tooth 19 not a tooth", "P8: 19 is not an FDI permanent tooth number",
          m_tooth("valueInteger", 19), code="composite-filling"),
        F("plan", "deciduous tooth 55", "P8: 55 is not an FDI permanent tooth number",
          m_tooth("valueInteger", 55), code="extraction"),
        F("plan", "tooth twice", "P8: at most one tooth may be given",
          lambda r: r["extension"].insert(0, {"url": EXT["tooth"], "valueInteger": 47}),
          code="crown", tooth=46),
        F("plan", "reason is a Condition", "P9: a reason must reference an Observation",
          setk("reasonReference", [ref("Condition", "perio-01")])),
        F("plan", "reason display only",
          "P9/C4: a reason must be given as reference text Observation/<id>",
          setk("reasonReference", [ref("Observation", "bpe-010"), {"display": "BPE of March"}])),
        F("plan", "two notes", "P10: at most one note may be given",
          lambda r: r.__setitem__("note", [{"text": NOTES[3]}, {"text": NOTES[4]}])),
        F("plan", "planned date before plan date",
          "R4: the planned date must not be before authoredOn",
          lambda r: r.__setitem__("occurrenceDateTime", (datetime.date.fromisoformat(
              r["authoredOn"]) - datetime.timedelta(days=3)).isoformat()), occ="later",
          status="active"),
        F("plan", "scale and polish with tooth",
          "R5: a scale and polish is for the whole mouth and carries no tooth",
          lambda r: r.setdefault("extension", []).insert(0, {"url": EXT["tooth"], "valueInteger": 16}),
          code="scale-polish"),
        F("plan", "filling without tooth", "R5: a treatment other than scale-polish requires the tooth",
          lambda r: drop_ext(r, EXT["tooth"]), code="composite-filling"),
        F("plan", "extraction without tooth", "R5: a treatment other than scale-polish requires the tooth",
          lambda r: drop_ext(r, EXT["tooth"]), code="extraction"),
    ]


def faults_v2():
    nofee = lambda r: drop_ext(r, EXT["fee"])
    out = [F("plan", "estimated fee missing (%s)" % c,
             "P11: the estimated fee is required", nofee, code=c)
           for c in ["scale-polish", "composite-filling", "root-canal", "crown", "amalgam-filling"]]
    out += [
        F("plan", "fee as decimal", "P11: the estimated fee must be valueMoney",
          m_fee(lambda e: (e.pop("valueMoney"), e.__setitem__("valueDecimal", 120)))),
        F("plan", "fee in euro", "P11: the fee's currency must be GBP",
          m_fee(lambda e: e["valueMoney"].__setitem__("currency", "EUR"))),
        F("plan", "fee without currency", "P11: the fee's currency (GBP) is required",
          m_fee(lambda e: e["valueMoney"].pop("currency"))),
        F("plan", "fee without amount", "P11: the fee's amount is required",
          m_fee(lambda e: e["valueMoney"].pop("value"))),
        F("plan", "negative fee", "P11: the fee's amount must not be negative",
          m_fee(lambda e: e["valueMoney"].__setitem__("value", -40))),
        F("plan", "fee twice", "P11: exactly one estimated fee may be given",
          lambda r: r["extension"].append({"url": EXT["fee"],
                                           "valueMoney": {"value": 99, "currency": "GBP"}})),
    ]
    return out


def faults_v3():
    amal = lambda r: r.__setitem__("code", cc(SYS["treatment-type"], "amalgam-filling", "Amalgam filling"))
    out = [F("plan", "amalgam filling withdrawn",
             "P3: amalgam-filling has been withdrawn from the treatment list", amal,
             code="composite-filling", occ=o, status="active") for o in ["later", False, "same"]]
    nocc = lambda r: r.pop("occurrenceDateTime")
    out += [F("plan", "completed without planned date (%s)" % c,
              "R6: a completed treatment requires the planned date", nocc,
              code=c, status="completed", occ="later")
            for c in ["extraction", "scale-polish", "crown"]]
    out.append(F("plan", "implant without tooth",
                 "R5: a treatment other than scale-polish requires the tooth",
                 lambda r: drop_ext(r, EXT["tooth"]), code="implant"))
    return out


# ---------------------------------------------------------------- conforming coverage


def forced_ok(v):
    """Conforming records chosen so that every option, code and rule branch is taken."""
    out = [
        ("exam", "comprehensive exam, minimal", dict(type="comprehensive", location=False,
                                                     reason=False, note=False, recall=12)),
        ("exam", "periodic exam, all optional items", dict(type="periodic", location=True,
                                                           reason=True, note=True, recall=6)),
        ("exam", "limited exam with reason", dict(type="limited", reason=True, location=True,
                                                  note=False, recall=3)),
        ("exam", "limited exam, reason coded and text", dict(type="limited", reason_coding=True,
                                                            recall=24, note=True)),
        ("exam", "comprehensive exam with reason", dict(type="comprehensive", reason=True,
                                                        location=False, recall=24)),
        ("exam", "periodic exam without reason", dict(type="periodic", reason=False, recall=3)),
        ("exam", "exam date given as a date", dict(performed="2026-04-14")),
        ("bpe", "BPE all scores 0", dict(scores=["0"] * 6, furc={}, note=False)),
        ("bpe", "BPE with every score", dict(scores=["0", "1", "2", "3", "4", "X"], furc={3: True},
                                             note=True)),
        ("bpe", "BPE with furcation false", dict(scores=["2", "4", "3", "1", "2", "4"],
                                                 furc={1: False, 5: True}, note=False)),
        ("bpe", "BPE with excluded sextants", dict(scores=["X", "2", "X", "X", "1", "3"],
                                                   furc={5: True})),
        ("bpe", "BPE components out of order", dict(shuffle=True, note=True)),
        ("plan", "scale and polish, no tooth", dict(code="scale-polish", occ=False, reasons=1,
                                                    note=False)),
        ("plan", "planned on the day of planning", dict(code="extraction", occ="same", reasons=0)),
        ("plan", "planned date later, two reasons", dict(code="crown", occ="later", reasons=2,
                                                         note=True)),
        ("plan", "no planned date, completed", dict(code="root-canal", occ=False,
                                                     status="completed")),
        ("plan", "draft plan with note", dict(code="composite-filling", status="draft", note=True)),
    ]
    for c in treatments(v):
        out.append(("plan", "treatment %s" % c, dict(code=c)))
    if v >= 2:
        out.append(("plan", "fee of zero (exempt)", dict(code="extraction", fee=0)))
    if v >= 3:
        out += [("plan", "completed with planned date", dict(code="crown", status="completed",
                                                             occ="same")),
                ("plan", "implant on tooth 36", dict(code="implant", tooth=36, status="active")),
                ("plan", "implant planned later", dict(code="implant", occ="later")),
                ("plan", "implant, completed", dict(code="implant", status="completed")),
                ("plan", "fissure sealant on 46", dict(code="fissure-sealant", tooth=46)),
                ("plan", "fissure sealant, no planned date",
                 dict(code="fissure-sealant", occ=False, status="active"))]
    return out


def coverage(ok, v):
    """Check that the conforming records use every code and every option."""
    miss = []
    ex = [r for r in ok if r["resourceType"] == "Procedure"]
    bp = [r for r in ok if r["resourceType"] == "Observation"]
    pl = [r for r in ok if r["resourceType"] == "ServiceRequest"]
    if {r["code"]["coding"][0]["code"] for r in ex} != set(EXAM_TYPES):
        miss.append("exam types")
    for k in ("location", "reasonCode", "note"):
        if not any(k in r for r in ex) or all(k in r for r in ex):
            miss.append("exam " + k)
    sc = {c["valueCodeableConcept"]["coding"][0]["code"] for r in bp for c in r["component"]}
    if sc != set(SCORES):
        miss.append("bpe scores")
    fl = [e["valueBoolean"] for r in bp for c in r["component"] for e in c.get("extension", [])]
    if set(fl) != {True, False}:
        miss.append("furcation values")
    if all(any("extension" in c for c in r["component"]) for r in bp):
        miss.append("bpe without furcation")
    if not any("note" in r for r in bp) or all("note" in r for r in bp):
        miss.append("bpe note")
    if {r["code"]["coding"][0]["code"] for r in pl} != set(treatments(v)):
        miss.append("treatments")
    for k in ("occurrenceDateTime", "reasonReference", "note"):
        if not any(k in r for r in pl) or all(k in r for r in pl):
            miss.append("plan " + k)
    if not any(r.get("occurrenceDateTime") == r["authoredOn"] for r in pl):
        miss.append("R4 equal")
    if not any(r["status"] == "completed" and "occurrenceDateTime" in r for r in pl):
        miss.append("completed with date")
    if v < 3 and not any(r["status"] == "completed" and "occurrenceDateTime" not in r for r in pl):
        miss.append("completed without date")
    return miss


# ---------------------------------------------------------------- assemble


def build(v):
    rng = random.Random(1000 + v)
    faults = faults_exam() + faults_bpe() + faults_plan(v)
    if v >= 2:
        faults += faults_v2()
    if v >= 3:
        faults += faults_v3()
        # in v3 amalgam is no longer a valid base for a v2 fee-missing case
        faults = [f for f in faults if f["base"].get("code") != "amalgam-filling"]
    cases = []
    for f in faults:
        r = GEN[f["kind"]](rng, v, **f["base"])
        f["mut"](r)
        cases.append({"kind": f["kind"], "about": f["about"], "conforms": False,
                      "why": f["why"], "resource": r})
    nf = {k: sum(1 for c in cases if c["kind"] == k) for k in GEN}
    ok = []
    for kind, about, kw in forced_ok(v):
        ok.append({"kind": kind, "about": about, "conforms": True, "why": "",
                   "resource": GEN[kind](rng, v, **kw)})
    for kind in GEN:
        target = round(1.5 * nf[kind])
        have = sum(1 for c in ok if c["kind"] == kind)
        labels = {"exam": "dental examination", "bpe": "BPE record", "plan": "planned treatment"}
        for _ in range(max(0, target - have)):
            ok.append({"kind": kind, "about": labels[kind] + ", conforming", "conforms": True,
                       "why": "", "resource": GEN[kind](rng, v)})
    miss = coverage([c["resource"] for c in ok], v)
    if miss:
        sys.exit("v%d coverage missing: %s" % (v, miss))
    cases += ok
    rng.shuffle(cases)
    out = []
    for i, c in enumerate(cases, 1):
        cid = "r%02d" % i
        r = c["resource"]
        r["id"] = cid
        fe = fhir_errors(r)
        if fe:
            sys.exit("v%d %s (%s) not valid FHIR: %s" % (v, cid, c["about"], fe))
        be = brief_errors(r, v)
        if c["conforms"] and be:
            sys.exit("v%d %s (%s) should conform: %s" % (v, cid, c["about"], be))
        if not c["conforms"] and len(be) != 1:
            sys.exit("v%d %s (%s) should have one fault: %s" % (v, cid, c["about"], be))
        change = False
        if v > 1:
            change = (not brief_errors(r, v - 1)) != c["conforms"]
        out.append({"id": cid, "about": c["about"], "change": change,
                    "conforms": c["conforms"], "why": c["why"], "resource": r})
    return out


def check_file(path):
    data = json.load(open(path))
    ids = [c["id"] for c in data]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for c in data:
        assert set(c) == {"id", "about", "change", "conforms", "why", "resource"}
        r = c["resource"]
        assert r["resourceType"] and r["id"]
        prof = r["meta"]["profile"]
        assert len(prof) == 1 and prof[0].startswith(B + "/StructureDefinition/"), c["id"]
        assert c["conforms"] == (c["why"] == "")
    n = len(data)
    nok = sum(c["conforms"] for c in data)
    nch = sum(c["change"] for c in data)
    return n, nok, nch


def main():
    for v in (1, 2, 3):
        d = os.path.join(HERE, "v%d" % v)
        os.makedirs(d, exist_ok=True)
        cases = build(v)
        p = os.path.join(d, "cases.json")
        with open(p, "w") as fh:
            json.dump(cases, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        n, nok, nch = check_file(p)
        kinds = {}
        for c in cases:
            kinds[c["resource"]["resourceType"]] = kinds.get(c["resource"]["resourceType"], 0) + 1
        print("v%d: %d cases, %d conform (%.0f%%), %d change, %s"
              % (v, n, nok, 100.0 * nok / n, nch, kinds))
        if v > 1 and nch < 10:
            sys.exit("v%d: fewer than 10 change cases" % v)


if __name__ == "__main__":
    main()
