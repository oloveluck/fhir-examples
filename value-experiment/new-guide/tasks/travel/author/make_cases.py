#!/usr/bin/env python3
"""Generate cases.json for v1, v2 and v3 of the travel clinic guide, and check them.

Usage:  python3 make_cases.py            (all versions)
        python3 make_cases.py 2          (one version)

Each record is built from a conforming base; a non-conforming record changes the
base in ONE way.  Every record is then re-judged by `violations()`, a plain Python
reading of the brief of its version: a conforming case must have no violation, a
non-conforming one exactly one.  The "change" flag is computed by judging the
record against the brief of the version before.
"""
import copy
import datetime as dt
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

BASE = "http://example.org/fhir/travel"


def CS(x):
    return f"{BASE}/CodeSystem/{x}"


def SD(x):
    return f"{BASE}/StructureDefinition/{x}"


SID_VISIT = f"{BASE}/sid/visit-number"
SID_BOOK = f"{BASE}/sid/booking"
SID_OTHER = f"{BASE}/sid/legacy-chart"
ACT = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
OBSCAT = "http://terminology.hl7.org/CodeSystem/observation-category"
LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"

P_CONS = SD("travel-consultation")
P_VACC = SD("travel-vaccination")
P_TRIP = SD("travel-trip")
EXT_DAYS = SD("days-before-departure")
EXT_CERT = SD("certificate-issued")

CS_TYPE = CS("consultation-type")
CS_VACC = CS("travel-vaccine")
CS_ROUTE = CS("administration-route")
CS_COMP = CS("trip-component")
CS_REGION = CS("destination-region")
CS_PURPOSE = CS("travel-purpose")

CONSULT_TYPES = {
    "initial": "Initial pre-travel consultation",
    "follow-up": "Follow-up consultation",
    "telehealth": "Telehealth consultation",
}
VACC_V1 = {
    "yellow-fever": "Yellow fever",
    "typhoid-inj": "Typhoid, injectable",
    "typhoid-oral": "Typhoid, oral",
    "hepatitis-a": "Hepatitis A",
    "rabies": "Rabies",
    "japanese-encephalitis": "Japanese encephalitis",
    "cholera-oral": "Cholera, oral",
    "men-acwy": "Meningococcal ACWY",
}
VACC_V3 = {k: v for k, v in VACC_V1.items() if k != "typhoid-oral"}
VACC_V3["dengue"] = "Dengue"
VACC_V3["chikungunya"] = "Chikungunya"
VACC_ALL = dict(VACC_V1, **VACC_V3)


def vaccines(ver):
    return VACC_V3 if ver >= 3 else VACC_V1


def oral(ver):
    return {"cholera-oral"} if ver >= 3 else {"typhoid-oral", "cholera-oral"}


ROUTES = {"IM": "Intramuscular", "SC": "Subcutaneous", "PO": "Oral"}
TRIP_COMP = {
    "destination": "Destination region",
    "departure": "Departure date",
    "return": "Return date",
    "purpose": "Purpose of travel",
}
REGIONS = {
    "sub-saharan-africa": "Sub-Saharan Africa",
    "north-africa-middle-east": "North Africa and the Middle East",
    "south-asia": "South Asia",
    "southeast-asia": "South-East Asia",
    "east-asia-pacific": "East Asia and the Pacific",
    "latin-america-caribbean": "Latin America and the Caribbean",
}
PURPOSES = {
    "tourism": "Tourism",
    "business": "Business",
    "vfr": "Visiting friends and relatives",
    "aid-work": "Humanitarian or aid work",
    "study": "Study",
}
ACT_DISPLAY = {"AMB": "ambulatory", "VR": "virtual", "EMER": "emergency"}

SERIES = {"yellow-fever": 1, "typhoid-inj": 1, "typhoid-oral": 3, "hepatitis-a": 2,
          "rabies": 3, "japanese-encephalitis": 2, "cholera-oral": 2, "men-acwy": 1,
          "dengue": 2, "chikungunya": 1}
ROUTE_OF = {"yellow-fever": "SC", "typhoid-inj": "IM", "typhoid-oral": "PO", "hepatitis-a": "IM",
            "rabies": "IM", "japanese-encephalitis": "IM", "cholera-oral": "PO", "men-acwy": "IM",
            "dengue": "SC", "chikungunya": "IM"}
PRACS = ["nurse-okafor", "nurse-lindqvist", "dr-haddad", "dr-moreau"]
D0 = dt.date(2026, 1, 5)
UTC = dt.timezone.utc


def cc(system, code, display=None):
    c = {"system": system, "code": code}
    if display:
        c["display"] = display
    return {"coding": [c]}


# --------------------------------------------------------------------------- builders

def consultation(i, ctype="initial", booking=None, end=True, days=None, nparts=1,
                 other_id=False, cls=None, text=False):
    d = D0 + dt.timedelta(days=(i * 5) % 280)
    start = dt.datetime(d.year, d.month, d.day, 9 + i % 8, (i * 13) % 60, tzinfo=UTC)
    r = {"resourceType": "Encounter", "id": f"consult-{i:03d}", "meta": {"profile": [P_CONS]}}
    if days is not None:
        r["extension"] = [{"url": EXT_DAYS, "valueInteger": days}]
    ids = [{"system": SID_VISIT, "value": f"V{104000 + i * 37:06d}"}]
    if booking:
        ids.append({"system": SID_BOOK, "value": booking})
    if other_id:
        ids.append({"system": SID_OTHER, "value": f"LC-{5000 + i}"})
    r["identifier"] = ids
    r["status"] = "finished"
    if cls is None:
        cls = "VR" if ctype == "telehealth" else "AMB"
    r["class"] = {"system": ACT, "code": cls, "display": ACT_DISPLAY[cls]}
    t = cc(CS_TYPE, ctype, CONSULT_TYPES.get(ctype))
    if text:
        t["text"] = "Pre-travel advice"
    r["type"] = [t]
    r["subject"] = {"reference": f"Patient/traveller-{i % 23 + 1:02d}"}
    r["participant"] = [{"individual": {"reference": f"Practitioner/{PRACS[(i + j) % 4]}"}}
                        for j in range(nparts)]
    per = {"start": start.isoformat()}
    if end:
        per["end"] = (start + dt.timedelta(minutes=20 + (i % 4) * 10)).isoformat()
    r["period"] = per
    return r


def vaccination(i, ver, vac, dose=1, series=None, performer=False, cert=True, route="auto",
                date_only=False, expiry="auto", note=False):
    d = D0 + dt.timedelta(days=(i * 3) % 300)
    occ = d.isoformat() if date_only else \
        dt.datetime(d.year, d.month, d.day, 10 + i % 7, (i * 11) % 60, tzinfo=UTC).isoformat()
    r = {"resourceType": "Immunization", "id": f"vacc-{i:03d}", "meta": {"profile": [P_VACC]},
         "extension": [{"url": EXT_CERT, "valueBoolean": cert}],
         "status": "completed",
         "vaccineCode": cc(CS_VACC, vac, VACC_ALL.get(vac)),
         "patient": {"reference": f"Patient/traveller-{i % 23 + 1:02d}"},
         "encounter": {"reference": f"Encounter/consult-{i:03d}"},
         "occurrenceDateTime": occ}
    if expiry == "auto":
        if ver >= 2 or i % 3 == 0:
            r["expirationDate"] = (d + dt.timedelta(days=120 + (i * 17) % 500)).isoformat()
    elif expiry is not None:
        r["expirationDate"] = expiry
    r["lotNumber"] = f"{vac[:3].upper()}{2600 + i * 7}"
    rc = ROUTE_OF[vac] if route == "auto" else route
    if rc:
        r["route"] = cc(CS_ROUTE, rc, ROUTES.get(rc))
    if performer:
        r["performer"] = [{"actor": {"reference": f"Practitioner/{PRACS[i % 4]}"}}]
    if note:
        r["note"] = [{"text": "Patient observed for 15 minutes; no reaction."}]
    pa = {"doseNumberPositiveInt": dose}
    if series:
        pa["seriesDosesPositiveInt"] = series
    r["protocolApplied"] = [pa]
    return r


def comp(code, value):
    c = {"code": cc(CS_COMP, code, TRIP_COMP.get(code))}
    c.update(value)
    return c


def dest(code):
    return comp("destination", {"valueCodeableConcept": cc(CS_REGION, code, REGIONS.get(code))})


def trip(i, dests=("south-asia",), dep="auto", ret="auto", purpose="tourism", effective=True,
         extra_cat=False):
    d = D0 + dt.timedelta(days=(i * 4) % 280)
    depd = d + dt.timedelta(days=14 + (i * 9) % 90)
    if dep == "auto":
        dep = depd.isoformat()
    if ret == "auto":
        ret = (depd + dt.timedelta(days=7 + (i * 5) % 40)).isoformat()
    r = {"resourceType": "Observation", "id": f"trip-{i:03d}", "meta": {"profile": [P_TRIP]},
         "status": "final",
         "category": [cc(OBSCAT, "social-history", "Social History")],
         "code": cc(LOINC, "8691-8", "History of Travel"),
         "subject": {"reference": f"Patient/traveller-{i % 23 + 1:02d}"},
         "encounter": {"reference": f"Encounter/consult-{i:03d}"}}
    if extra_cat:
        r["category"].append(cc(OBSCAT, "survey", "Survey"))
    if effective:
        r["effectiveDateTime"] = dt.datetime(d.year, d.month, d.day, 11, 0, tzinfo=UTC).isoformat()
    comps = [dest(x) for x in dests]
    if dep is not None:
        comps.append(comp("departure", {"valueDateTime": dep}))
    if ret is not None:
        comps.append(comp("return", {"valueDateTime": ret}))
    if purpose is not None:
        comps.append(comp("purpose", {"valueCodeableConcept": cc(CS_PURPOSE, purpose, PURPOSES.get(purpose))}))
    r["component"] = comps
    return r


# --------------------------------------------------------------------------- conforming records

def conforming(ver, n_cons, n_vacc, n_trip):
    out = []
    days_opts = [None, 0, 14, None, 30, 365, 90]
    types = list(CONSULT_TYPES)
    for k in range(n_cons):
        ct = types[k % 3]
        r = consultation(100 + k, ct, booking=f"BK-{7700 + k}" if k % 2 == 0 else None,
                         end=(k % 5 != 3), days=days_opts[k % 7], nparts=2 if k % 4 == 1 else 1,
                         other_id=(k % 5 == 2), text=(k % 6 == 4))
        bits = [ct, "booking ref" if k % 2 == 0 else "no booking ref",
                "with end" if k % 5 != 3 else "no end"]
        if days_opts[k % 7] is not None:
            bits.append(f"{days_opts[k % 7]} days before departure")
        if k % 4 == 1:
            bits.append("two clinicians")
        if k % 5 == 2:
            bits.append("extra identifier")
        out.append(("consultation", "consultation: " + ", ".join(bits), r))

    vl = list(vaccines(ver))
    for k in range(n_vacc):
        vac = vl[k % len(vl)]
        j = k // len(vl)
        s = SERIES[vac]
        if j % 3 == 0:
            dose, series = 1, s
        elif j % 3 == 1:
            dose, series = s, s
        else:
            dose, series = min(2, s), None
        route = "auto"
        if vac == "yellow-fever" and j % 2 == 1:
            route = "IM"
        cert = True if vac == "yellow-fever" else (k % 3 != 0)
        r = vaccination(200 + k, ver, vac, dose=dose, series=series, performer=(k % 2 == 0),
                        cert=cert, route=route, date_only=(k % 11 == 5), note=(k % 7 == 3))
        bits = [vac, f"dose {dose}" + (f" of {series}" if series else ", no series"),
                "performer" if k % 2 == 0 else "no performer", f"certificate {str(cert).lower()}"]
        if k % 11 == 5:
            bits.append("date-only occurrence")
        if k % 13 == 6:
            r["expirationDate"] = r["occurrenceDateTime"][:10]
            bits.append("expires on the day of vaccination")
        out.append(("vaccination", "vaccination: " + ", ".join(bits), r))

    rl = list(REGIONS)
    pl = list(PURPOSES)
    for k in range(n_trip):
        nd = 1 + k % 4
        ds = [rl[(k + m) % 6] for m in range(nd)]
        i = 300 + k
        if k % 3 == 0:
            ret = None
        elif k % 6 == 2:
            ret = "same"
        else:
            ret = "auto"
        r = trip(i, ds, ret=ret if ret != "same" else "auto", purpose=pl[k % 5],
                 effective=(k % 2 == 0), extra_cat=(k % 4 == 3))
        if ret is None:
            r["component"] = [c for c in r["component"] if c["code"]["coding"][0]["code"] != "return"]
        if ret == "same":
            depv = [c for c in r["component"] if c["code"]["coding"][0]["code"] == "departure"][0]["valueDateTime"]
            for c in r["component"]:
                if c["code"]["coding"][0]["code"] == "return":
                    c["valueDateTime"] = depv
        bits = [f"{nd} destination(s)", pl[k % 5],
                {None: "no return", "same": "return same day", "auto": "return later"}[ret],
                "effective" if k % 2 == 0 else "no effective"]
        if k % 4 == 3:
            bits.append("extra category")
        out.append(("trip", "trip: " + ", ".join(bits), r))
    return out


# --------------------------------------------------------------------------- faults

def faults(ver):
    F = []
    vl = vaccines(ver)

    def add(kind, about, why, r):
        F.append((kind, about, why, r))

    # ---- consultation
    n = [500]

    def C(**kw):
        n[0] += 1
        return consultation(n[0], **kw)

    r = C(booking="BK-9001"); r["identifier"] = [x for x in r["identifier"] if x["system"] != SID_VISIT]
    add("consultation", "visit number missing", "visit number identifier is required", r)
    r = C(); r["identifier"].append({"system": SID_VISIT, "value": "V998877"})
    add("consultation", "two visit numbers", "exactly one visit number identifier", r)
    r = C(); r["identifier"][0]["value"] = "V12345"
    add("consultation", "visit number of five digits", "visit number is V followed by six digits", r)
    r = C(); r["identifier"][0]["value"] = "104999"
    add("consultation", "visit number without V", "visit number is V followed by six digits", r)
    r = C(); del r["identifier"][0]["value"]
    add("consultation", "visit number without value", "visit number value is required", r)
    r = C(booking="BK-1"); r["identifier"].append({"system": SID_BOOK, "value": "BK-2"})
    add("consultation", "two booking references", "at most one booking reference", r)
    r = C(); r["identifier"].append({"system": SID_BOOK})
    add("consultation", "booking reference without value", "booking reference value is required", r)
    r = C(); r["status"] = "in-progress"
    add("consultation", "status in-progress", "status is fixed to finished", r)
    r = C(ctype="telehealth", cls="AMB")
    add("consultation", "telehealth held as AMB", "rule 1: telehealth consultation has class VR", r)
    r = C(ctype="initial", cls="VR")
    add("consultation", "initial consultation as VR", "rule 1: non-telehealth consultation has class AMB", r)
    r = C(ctype="follow-up", cls="EMER")
    add("consultation", "class EMER", "rule 1: class is AMB or VR", r)
    r = C(); del r["type"]
    add("consultation", "type missing", "consultation type is required", r)
    r = C(); r["type"].append(cc(CS_TYPE, "follow-up", CONSULT_TYPES["follow-up"]))
    add("consultation", "two types", "exactly one consultation type", r)
    r = C(); r["type"][0]["coding"].append({"system": CS_TYPE, "code": "follow-up", "display": CONSULT_TYPES["follow-up"]})
    add("consultation", "type with two codings", "consultation type has exactly one coding", r)
    r = C(); r["type"] = [cc(CS_TYPE, "pre-employment", "Pre-employment check")]
    add("consultation", "type code not in list", "consultation type code from the consultation-type list", r)
    r = C(); r["type"] = [cc(CS_PURPOSE, "initial")]
    add("consultation", "type code under travel-purpose system", "consultation type code system is consultation-type", r)
    r = C(); r["subject"] = {"reference": "Group/family-12"}
    add("consultation", "subject is a Group", "subject references a Patient", r)
    r = C(); del r["subject"]
    add("consultation", "subject missing", "subject is required", r)
    r = C(); del r["participant"]
    add("consultation", "no clinician", "at least one participant is required", r)
    r = C(nparts=3)
    add("consultation", "three clinicians", "at most two participants", r)
    r = C(); r["participant"][0]["individual"] = {"reference": "RelatedPerson/escort-3"}
    add("consultation", "participant is a RelatedPerson", "participant individual references a Practitioner", r)
    r = C(); r["participant"][0] = {"type": [cc("http://terminology.hl7.org/CodeSystem/v3-ParticipationType", "PPRF", "primary performer")]}
    add("consultation", "participant without individual", "participant individual is required", r)
    r = C(); del r["period"]["start"]
    add("consultation", "period start missing", "period.start is required", r)
    r = C(); del r["period"]
    add("consultation", "period missing", "period.start is required", r)
    r = C(); r["extension"] = [{"url": EXT_DAYS, "valueString": "21"}]
    add("consultation", "days before departure as string", "days-before-departure is valueInteger", r)
    r = C(days=400)
    add("consultation", "400 days before departure", "rule 2: days-before-departure is 0 to 365", r)
    r = C(days=-2)
    add("consultation", "negative days before departure", "rule 2: days-before-departure is 0 to 365", r)
    r = C(days=10); r["extension"].append({"url": EXT_DAYS, "valueInteger": 12})
    add("consultation", "days before departure twice", "at most one days-before-departure", r)

    # ---- vaccination
    m = [600]

    def V(vac="hepatitis-a", **kw):
        m[0] += 1
        return vaccination(m[0], ver, vac, **kw)

    r = V(); r["status"] = "not-done"
    add("vaccination", "status not-done", "status is fixed to completed", r)
    r = V(); r["vaccineCode"] = {"text": "Hepatitis A vaccine"}
    add("vaccination", "vaccine as text only", "vaccine has exactly one coding from travel-vaccine", r)
    r = V(); r["vaccineCode"]["coding"].append({"system": CS_VACC, "code": "typhoid-inj", "display": VACC_ALL["typhoid-inj"]})
    add("vaccination", "two vaccine codings", "vaccine has exactly one coding", r)
    r = V(); r["vaccineCode"] = cc(CS_VACC, "smallpox", "Smallpox")
    add("vaccination", "vaccine code not in list", "vaccine code from the travel-vaccine list", r)
    r = V(vac="rabies"); r["vaccineCode"] = cc(CS_REGION, "rabies")
    add("vaccination", "vaccine code under destination-region system", "vaccine code system is travel-vaccine", r)
    r = V(vac="rabies"); r["vaccineCode"] = cc(SNOMED, "rabies")
    add("vaccination", "vaccine code under SNOMED CT system", "vaccine code system is travel-vaccine", r)
    r = V(); r["patient"] = {"display": "M. Achterberg"}
    add("vaccination", "patient without reference", "patient reference Patient/<id> is required", r)
    r = V(); del r["encounter"]
    add("vaccination", "encounter missing", "encounter is required", r)
    r = V(); del r["occurrenceDateTime"]; r["occurrenceString"] = "Tuesday morning"
    add("vaccination", "occurrence as string", "occurrence is occurrenceDateTime", r)
    r = V(); del r["lotNumber"]
    add("vaccination", "lot number missing", "lot number is required", r)
    r = V(); del r["route"]
    add("vaccination", "route missing", "route is required", r)
    r = V(vac="rabies", route="ID"); r["route"] = cc(CS_ROUTE, "ID", "Intradermal")
    add("vaccination", "route ID not in list", "route code from the administration-route list", r)
    r = V(); r["route"] = cc(CS_PURPOSE, "IM")
    add("vaccination", "route code under travel-purpose system", "route code system is administration-route", r)
    r = V(performer=True); r["performer"].append({"actor": {"reference": "Practitioner/dr-haddad"}})
    add("vaccination", "two performers", "at most one performer", r)
    r = V(performer=True); r["performer"][0]["actor"] = {"reference": "Organization/travel-clinic"}
    add("vaccination", "performer is an Organization", "performer actor references a Practitioner", r)
    r = V(); del r["protocolApplied"]
    add("vaccination", "protocolApplied missing", "protocolApplied is required", r)
    r = V(vac="rabies", series=3); r["protocolApplied"].append({"doseNumberPositiveInt": 2, "seriesDosesPositiveInt": 3})
    add("vaccination", "two protocolApplied", "exactly one protocolApplied", r)
    r = V(); r["protocolApplied"] = [{"doseNumberString": "first"}]
    add("vaccination", "dose number as string", "dose number is doseNumberPositiveInt", r)
    r = V(); r["protocolApplied"] = [{"doseNumberPositiveInt": 1, "seriesDosesString": "two"}]
    add("vaccination", "series doses as string", "series doses is seriesDosesPositiveInt", r)
    r = V(vac="japanese-encephalitis", dose=3, series=2)
    add("vaccination", "dose 3 of 2", "rule 4: dose number not above series doses", r)
    r = V(); del r["extension"]
    add("vaccination", "certificate-issued missing", "certificate-issued is required", r)
    r = V(); r["extension"] = [{"url": EXT_CERT, "valueString": "yes"}]
    add("vaccination", "certificate-issued as string", "certificate-issued is valueBoolean", r)
    r = V(); r["extension"].append({"url": EXT_CERT, "valueBoolean": True})
    add("vaccination", "certificate-issued twice", "exactly one certificate-issued", r)
    r = V(vac="yellow-fever", cert=False)
    add("vaccination", "yellow fever without certificate", "rule 5: yellow fever has certificate-issued true", r)
    r = V(vac="cholera-oral", route="IM")
    add("vaccination", "oral cholera given IM", "rule 3: oral vaccine has route PO", r)
    r = V(vac="hepatitis-a", route="PO")
    add("vaccination", "hepatitis A given PO", "rule 3: only oral vaccines have route PO", r)
    if ver < 3:
        r = V(vac="typhoid-oral", route="SC")
        add("vaccination", "oral typhoid given SC", "rule 3: oral vaccine has route PO", r)

    # v2: expiry date
    if ver >= 2:
        for k, vac in enumerate(["hepatitis-a", "rabies", "yellow-fever", "cholera-oral",
                                 "men-acwy", "japanese-encephalitis", "typhoid-inj", "rabies"]):
            r = V(vac=vac, expiry=None, performer=(k % 2 == 0), series=SERIES[vac] if k % 3 else None)
            add("vaccination", f"{vac}, expiry date missing", "expiry date is required", r)
        r = V(vac="men-acwy", expiry="2027-05")
        add("vaccination", "expiry date of month only", "expiry date is a full date", r)
        r = V(vac="typhoid-inj", expiry="2028")
        add("vaccination", "expiry date of year only", "expiry date is a full date", r)
    # v3: withdrawn code, expiry rule
    if ver >= 3:
        r = V(vac="typhoid-oral", series=3)
        add("vaccination", "withdrawn typhoid-oral", "vaccine code from the travel-vaccine list (typhoid-oral withdrawn)", r)
        r = V(vac="typhoid-oral", dose=2, performer=True)
        add("vaccination", "withdrawn typhoid-oral, dose 2", "vaccine code from the travel-vaccine list (typhoid-oral withdrawn)", r)
        for vac, back in [("hepatitis-a", 1), ("dengue", 30), ("yellow-fever", 200)]:
            r = V(vac=vac)
            occ = dt.date.fromisoformat(r["occurrenceDateTime"][:10])
            r["expirationDate"] = (occ - dt.timedelta(days=back)).isoformat()
            add("vaccination", f"{vac} expired {back} day(s) before", "rule 7: expiry date not before date of vaccination", r)
        r = V(vac="chikungunya", route="PO")
        add("vaccination", "chikungunya given PO", "rule 3: only oral vaccines have route PO", r)
        r = V(vac="dengue", dose=3, series=2)
        add("vaccination", "dengue dose 3 of 2", "rule 4: dose number not above series doses", r)

    # ---- trip
    t = [700]
    rl = list(REGIONS)

    def T(**kw):
        t[0] += 1
        return trip(t[0], **kw)

    def drop(r, code):
        r["component"] = [c for c in r["component"] if c["code"]["coding"][0]["code"] != code]

    def find(r, code):
        return [c for c in r["component"] if c["code"]["coding"][0]["code"] == code][0]

    r = T(); r["status"] = "preliminary"
    add("trip", "status preliminary", "status is fixed to final", r)
    r = T(); del r["category"]
    add("trip", "category missing", "social-history category is required", r)
    r = T(); r["category"] = [cc(OBSCAT, "survey", "Survey")]
    add("trip", "only survey category", "social-history category is required", r)
    r = T(); r["code"] = cc(LOINC, "29762-2", "Social history Narrative")
    add("trip", "other LOINC code", "code is fixed to LOINC 8691-8", r)
    r = T(); r["code"] = cc(SNOMED, "8691-8")
    add("trip", "code 8691-8 under SNOMED CT", "code is fixed to LOINC 8691-8", r)
    r = T(); r["code"]["coding"].append({"system": LOINC, "code": "29762-2"})
    add("trip", "code with two codings", "code has exactly one coding", r)
    r = T(); r["subject"] = {"reference": "Group/family-3"}
    add("trip", "subject is a Group", "subject references a Patient", r)
    r = T(); del r["subject"]
    add("trip", "subject missing", "subject is required", r)
    r = T(); del r["encounter"]
    add("trip", "encounter missing", "encounter is required", r)
    r = T(); del r["effectiveDateTime"]; r["effectivePeriod"] = {"start": "2026-02-01T11:00:00+00:00"}
    add("trip", "effective as Period", "effective is effectiveDateTime", r)
    r = T(dests=())
    add("trip", "no destination", "at least one destination component", r)
    r = T(dests=rl[:5])
    add("trip", "five destinations", "at most four destination components", r)
    r = T(dests=("antarctica",)); find(r, "destination")["valueCodeableConcept"]["coding"][0]["display"] = "Antarctica"
    add("trip", "destination not in list", "destination code from the destination-region list", r)
    r = T(); find(r, "destination")["valueCodeableConcept"] = cc(CS_PURPOSE, "south-asia")
    add("trip", "destination under travel-purpose system", "destination code system is destination-region", r)
    r = T(); c = find(r, "destination"); del c["valueCodeableConcept"]; c["valueString"] = "Kenya"
    add("trip", "destination as string", "destination is valueCodeableConcept", r)
    r = T(); c = find(r, "destination"); del c["valueCodeableConcept"]
    add("trip", "destination without value", "destination value is required", r)
    r = T(dep=None, ret=None)
    add("trip", "departure missing", "departure component is required", r)
    r = T(ret=None)
    d2 = copy.deepcopy(find(r, "departure")); d2["valueDateTime"] = "2027-01-02"
    r["component"].insert(-1, d2)
    add("trip", "two departures", "exactly one departure component", r)
    r = T(ret=None); c = find(r, "departure"); del c["valueDateTime"]; c["valueString"] = "early March"
    add("trip", "departure as string", "departure is valueDateTime", r)
    r = T(ret=None); find(r, "departure")["valueDateTime"] = "2026-09"
    add("trip", "departure month only", "departure is a full date", r)
    r = T(ret=None); c = find(r, "departure"); c["valueDateTime"] = c["valueDateTime"] + "T07:45:00+00:00"
    add("trip", "departure with time", "departure is a date without time", r)
    r = T(); c = find(r, "return"); c["valueDateTime"] = c["valueDateTime"] + "T18:00:00+00:00"
    add("trip", "return with time", "return is a date without time", r)
    r = T(); c = find(r, "return"); del c["valueDateTime"]; c["valueString"] = "late June"
    add("trip", "return as string", "return is valueDateTime", r)
    r = T(); r["component"].insert(-1, copy.deepcopy(find(r, "return")))
    add("trip", "two returns", "at most one return component", r)
    r = T(); dep = dt.date.fromisoformat(find(r, "departure")["valueDateTime"])
    find(r, "return")["valueDateTime"] = (dep - dt.timedelta(days=1)).isoformat()
    add("trip", "return the day before departure", "rule 6: return not before departure", r)
    r = T(purpose=None)
    add("trip", "purpose missing", "purpose component is required", r)
    r = T(); r["component"].append(comp("purpose", {"valueCodeableConcept": cc(CS_PURPOSE, "business", "Business")}))
    add("trip", "two purposes", "exactly one purpose component", r)
    r = T(); find(r, "purpose")["valueCodeableConcept"] = cc(CS_PURPOSE, "pilgrimage", "Pilgrimage")
    add("trip", "purpose not in list", "purpose code from the travel-purpose list", r)
    r = T(); find(r, "purpose")["valueCodeableConcept"] = cc(CS_REGION, "tourism")
    add("trip", "purpose under destination-region system", "purpose code system is travel-purpose", r)
    r = T(); r["component"].append(comp("duration", {"valueQuantity": {"value": 21, "unit": "days", "system": "http://unitsofmeasure.org", "code": "d"}}))
    add("trip", "component of unknown code", "no component other than the four of the list", r)
    r = T(); find(r, "return")["code"]["coding"][0]["system"] = CS_REGION
    add("trip", "return code under destination-region system", "component code system is trip-component", r)
    return F


# --------------------------------------------------------------------------- judge (the brief in Python)

def coded(c, system, codes):
    if not isinstance(c, dict):
        return False
    cod = c.get("coding", [])
    return len(cod) == 1 and cod[0].get("system") == system and cod[0].get("code") in codes


def ref(rf, typ):
    return isinstance(rf, dict) and isinstance(rf.get("reference"), str) and \
        re.fullmatch(typ + r"/[A-Za-z0-9\-.]{1,64}", rf["reference"]) is not None


def value_keys(d):
    return [k for k in d if k.startswith("value")]


DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def check_consultation(r, ver):
    v = []
    ids = r.get("identifier", [])
    visit = [x for x in ids if x.get("system") == SID_VISIT]
    if len(visit) == 0:
        v.append("visit number missing")
    if len(visit) > 1:
        v.append("visit number count")
    for x in visit:
        if "value" not in x:
            v.append("visit number value missing")
        elif not re.fullmatch(r"V\d{6}", x["value"]):
            v.append("visit number pattern")
    book = [x for x in ids if x.get("system") == SID_BOOK]
    if len(book) > 1:
        v.append("booking count")
    for x in book:
        if "value" not in x:
            v.append("booking value missing")
    if r.get("status") != "finished":
        v.append("status")
    types = r.get("type", [])
    if not types:
        v.append("type missing")
    elif len(types) > 1:
        v.append("type count")
    elif not coded(types[0], CS_TYPE, CONSULT_TYPES):
        v.append("type coding")
    cl = r.get("class", {})
    if cl.get("system") != ACT or cl.get("code") not in ("AMB", "VR"):
        v.append("rule 1 (class)")
    elif len(types) == 1 and coded(types[0], CS_TYPE, CONSULT_TYPES):
        want = "VR" if types[0]["coding"][0]["code"] == "telehealth" else "AMB"
        if cl["code"] != want:
            v.append("rule 1")
    if "subject" not in r:
        v.append("subject missing")
    elif not ref(r["subject"], "Patient"):
        v.append("subject type")
    parts = r.get("participant", [])
    if not parts:
        v.append("participant missing")
    if len(parts) > 2:
        v.append("participant count")
    for p in parts:
        if "individual" not in p:
            v.append("participant individual missing")
        elif not ref(p["individual"], "Practitioner"):
            v.append("participant type")
    if "start" not in r.get("period", {}):
        v.append("period.start missing")
    ext = [e for e in r.get("extension", []) if e.get("url") == EXT_DAYS]
    if len(ext) > 1:
        v.append("days count")
    for e in ext:
        if value_keys(e) != ["valueInteger"]:
            v.append("days type")
        elif not 0 <= e["valueInteger"] <= 365:
            v.append("rule 2")
    return v


def check_vaccination(r, ver):
    v = []
    if r.get("status") != "completed":
        v.append("status")
    vac_ok = coded(r.get("vaccineCode"), CS_VACC, vaccines(ver))
    if not vac_ok:
        v.append("vaccine code")
    vac = r["vaccineCode"]["coding"][0]["code"] if vac_ok else None
    if not ref(r.get("patient"), "Patient"):
        v.append("patient")
    if "encounter" not in r:
        v.append("encounter missing")
    elif not ref(r["encounter"], "Encounter"):
        v.append("encounter type")
    if "occurrenceDateTime" not in r:
        v.append("occurrence type")
    if "lotNumber" not in r:
        v.append("lot number")
    route = None
    if "route" not in r:
        v.append("route missing")
    elif not coded(r["route"], CS_ROUTE, ROUTES):
        v.append("route code")
    else:
        route = r["route"]["coding"][0]["code"]
    perf = r.get("performer", [])
    if len(perf) > 1:
        v.append("performer count")
    for p in perf:
        if not ref(p.get("actor"), "Practitioner"):
            v.append("performer type")
    pas = r.get("protocolApplied", [])
    if not pas:
        v.append("protocolApplied missing")
    if len(pas) > 1:
        v.append("protocolApplied count")
    for pa in pas:
        if "doseNumberPositiveInt" not in pa:
            v.append("dose number type")
        if any(k.startswith("seriesDoses") and k != "seriesDosesPositiveInt" for k in pa):
            v.append("series type")
        if "doseNumberPositiveInt" in pa and "seriesDosesPositiveInt" in pa and \
                pa["doseNumberPositiveInt"] > pa["seriesDosesPositiveInt"]:
            v.append("rule 4")
    ext = [e for e in r.get("extension", []) if e.get("url") == EXT_CERT]
    if not ext:
        v.append("certificate missing")
    if len(ext) > 1:
        v.append("certificate count")
    for e in ext:
        if value_keys(e) != ["valueBoolean"]:
            v.append("certificate type")
        elif vac == "yellow-fever" and e["valueBoolean"] is not True:
            v.append("rule 5")
    if vac and route:
        if vac in oral(ver) and route != "PO":
            v.append("rule 3 (oral)")
        if vac not in oral(ver) and route == "PO":
            v.append("rule 3 (not oral)")
    if vac in oral(ver) and "route" not in r:
        v.append("rule 3 (oral, no route)")
    if ver >= 2:
        if "expirationDate" not in r:
            v.append("expiry missing")
        elif not DATE.fullmatch(r["expirationDate"]):
            v.append("expiry precision")
        elif ver >= 3 and "occurrenceDateTime" in r and r["expirationDate"] < r["occurrenceDateTime"][:10]:
            v.append("rule 7")
    return v


def check_trip(r, ver):
    v = []
    if r.get("status") != "final":
        v.append("status")
    if not any(any(c.get("system") == OBSCAT and c.get("code") == "social-history" for c in cat.get("coding", []))
               for cat in r.get("category", [])):
        v.append("category")
    if not coded(r.get("code"), LOINC, {"8691-8"}):
        v.append("code")
    if "subject" not in r:
        v.append("subject missing")
    elif not ref(r["subject"], "Patient"):
        v.append("subject type")
    if "encounter" not in r:
        v.append("encounter missing")
    elif not ref(r["encounter"], "Encounter"):
        v.append("encounter type")
    if any(k.startswith("effective") and k != "effectiveDateTime" for k in r):
        v.append("effective type")
    groups = {k: [] for k in TRIP_COMP}
    for c in r.get("component", []):
        if not coded(c.get("code"), CS_COMP, TRIP_COMP):
            v.append("component code")
            continue
        groups[c["code"]["coding"][0]["code"]].append(c)
    if not groups["destination"]:
        v.append("destination missing")
    if len(groups["destination"]) > 4:
        v.append("destination count")
    for c in groups["destination"]:
        if value_keys(c) != ["valueCodeableConcept"]:
            v.append("destination type/missing")
        elif not coded(c["valueCodeableConcept"], CS_REGION, REGIONS):
            v.append("destination code")
    dates = {}
    for k, lo, hi in (("departure", 1, 1), ("return", 0, 1)):
        g = groups[k]
        if len(g) < lo:
            v.append(f"{k} missing")
        if len(g) > hi:
            v.append(f"{k} count")
        for c in g:
            if value_keys(c) != ["valueDateTime"]:
                v.append(f"{k} type")
            elif not DATE.fullmatch(c["valueDateTime"]):
                v.append(f"{k} precision")
            elif len(g) == 1:
                dates[k] = c["valueDateTime"]
    if "departure" in dates and "return" in dates and dates["return"] < dates["departure"]:
        v.append("rule 6")
    g = groups["purpose"]
    if not g:
        v.append("purpose missing")
    if len(g) > 1:
        v.append("purpose count")
    for c in g:
        if value_keys(c) != ["valueCodeableConcept"]:
            v.append("purpose type")
        elif not coded(c["valueCodeableConcept"], CS_PURPOSE, PURPOSES):
            v.append("purpose code")
    return v


def violations(r, ver):
    prof = r["meta"]["profile"][0]
    return {P_CONS: check_consultation, P_VACC: check_vaccination, P_TRIP: check_trip}[prof](r, ver)


# --------------------------------------------------------------------------- assemble

def build(ver):
    F = faults(ver)
    nf = len(F)
    target = round(nf * 1.5)                # about three fifths conform
    n_vacc = max(3 * len(vaccines(ver)), round(target * 0.42))
    n_cons = round((target - n_vacc) / 2)
    n_trip = target - n_vacc - n_cons
    C = conforming(ver, n_cons, n_vacc, n_trip)
    items = [(k, a, True, "", r) for k, a, r in C] + [(k, a, False, w, r) for k, a, w, r in F]
    rng = random.Random(1000 + ver)
    rng.shuffle(items)
    cases = []
    for n, (kind, about, ok, why, r) in enumerate(items, 1):
        viol = violations(r, ver)
        if ok:
            assert not viol, (ver, about, viol)
        else:
            assert len(viol) == 1, (ver, about, viol)
        change = False
        if ver > 1:
            change = (not violations(r, ver - 1)) != ok
        cases.append({"id": f"r{n:02d}", "about": about,
                      "change": change, "conforms": ok, "why": why, "resource": r})
    return cases


def coverage(cases, ver):
    """Every code of every list and every optional item is used by a conforming case."""
    conf = [c["resource"] for c in cases if c["conforms"]]
    blob = json.dumps(conf)
    lists = [(CS_TYPE, CONSULT_TYPES), (CS_VACC, vaccines(ver)), (CS_ROUTE, ROUTES),
             (CS_COMP, TRIP_COMP), (CS_REGION, REGIONS), (CS_PURPOSE, PURPOSES)]
    for system, codes in lists:
        for code in codes:
            assert f'"system": "{system}", "code": "{code}"' in blob, (ver, system, code)
    for needle in [SID_BOOK, EXT_DAYS, '"end"', '"performer"', '"seriesDosesPositiveInt"',
                   '"effectiveDateTime"', '"code": "return"', '"code": "survey"', SID_OTHER,
                   '"code": "VR"', '"code": "AMB"', '"valueBoolean": false', '"valueInteger": 0',
                   '"valueInteger": 365']:
        assert needle in blob, (ver, needle)


def check_file(path):
    with open(path) as f:
        cases = json.load(f)
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for c in cases:
        r = c["resource"]
        assert r.get("resourceType") and r.get("id"), c["id"]
        prof = r["meta"]["profile"]
        assert len(prof) == 1 and prof[0].startswith(BASE + "/StructureDefinition/"), c["id"]
        assert set(c) == {"id", "about", "change", "conforms", "why", "resource"}, c["id"]
        assert c["conforms"] == (c["why"] == ""), c["id"]
    return cases


def main(argv):
    vers = [int(a) for a in argv] or [1, 2, 3]
    for ver in vers:
        cases = build(ver)
        coverage(cases, ver)
        d = os.path.join(HERE, f"v{ver}")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "cases.json")
        with open(path, "w") as f:
            json.dump(cases, f, indent=2)
            f.write("\n")
        cases = check_file(path)
        nconf = sum(c["conforms"] for c in cases)
        nchg = sum(c["change"] for c in cases)
        if ver > 1:
            assert nchg >= 10, nchg
        kinds = {}
        for c in cases:
            kinds[c["resource"]["resourceType"]] = kinds.get(c["resource"]["resourceType"], 0) + 1
        print(f"v{ver}: {len(cases)} cases, {nconf} conform ({nconf / len(cases):.0%}), "
              f"{nchg} change, {kinds}")


if __name__ == "__main__":
    main(sys.argv[1:])
