#!/usr/bin/env python3
"""Write store.ndjson and tasks/001..100 (note.md, task.json, truth.json). Deterministic."""
import datetime as dt
import hashlib
import json
import os
import random
import shutil
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR

ROOT = os.path.dirname(os.path.abspath(__file__))
SEED = 20261130

LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
MRN_SYS = "http://clinic.example.org/fhir/mrn"
CAT_SYS = "http://terminology.hl7.org/CodeSystem/observation-category"
OFFSET = "-05:00"

# key: code, display, UCUM unit, decimals, category, full names, abbreviations, range, unit spellings
M = {
    "wt": dict(code="29463-7", display="Body weight", unit="kg", dec=1, cat="vital-signs",
               full=["weight", "body weight"], abbr=["wt", "Wt"], lo="48", hi="118", ut=["kg"]),
    "ht": dict(code="8302-2", display="Body height", unit="cm", dec=0, cat="vital-signs",
               full=["height", "body height"], abbr=["ht", "Ht"], lo="150", hi="194", ut=["cm"]),
    "temp": dict(code="8310-5", display="Body temperature", unit="Cel", dec=1, cat="vital-signs",
                 full=["temperature", "body temperature"], abbr=["temp", "Temp"], lo="36.1", hi="38.6",
                 ut=["°C", "C"]),
    "hr": dict(code="8867-4", display="Heart rate", unit="/min", dec=0, cat="vital-signs",
               full=["heart rate", "pulse"], abbr=["HR"], lo="54", hi="108", ut=["bpm", "beats/min", "/min"]),
    "spo2": dict(code="59408-5", display="Oxygen saturation in Arterial blood by Pulse oximetry", unit="%",
                 dec=0, cat="vital-signs", full=["oxygen saturation", "pulse oximetry"],
                 abbr=["SpO2", "O2 sat"], lo="91", hi="100", ut=["%"]),
    "bp": dict(code="85354-9", display="Blood pressure panel with all children optional", unit="mm[Hg]",
               dec=0, cat="vital-signs", full=["blood pressure"], abbr=["BP"], ut=["mmHg", "mm Hg"]),
    "glu": dict(code="2345-7", display="Glucose [Mass/volume] in Serum or Plasma", unit="mg/dL", dec=0,
                cat="laboratory", full=["glucose", "fasting glucose"], abbr=["Glu", "FBG"], lo="72",
                hi="230", ut=["mg/dL"]),
    "a1c": dict(code="4548-4", display="Hemoglobin A1c/Hemoglobin.total in Blood", unit="%", dec=1,
                cat="laboratory", full=["hemoglobin A1c"], abbr=["HbA1c", "A1c"], lo="5.1", hi="10.4",
                ut=["%"]),
    "chol": dict(code="2093-3", display="Cholesterol [Mass/volume] in Serum or Plasma", unit="mg/dL", dec=0,
                 cat="laboratory", full=["total cholesterol", "cholesterol"], abbr=["chol", "TC"], lo="140",
                 hi="275", ut=["mg/dL"]),
    "cr": dict(code="2160-0", display="Creatinine [Mass/volume] in Serum or Plasma", unit="mg/dL", dec=2,
               cat="laboratory", full=["creatinine"], abbr=["Cr", "creat"], lo="0.58", hi="2.10",
               ut=["mg/dL"]),
    "k": dict(code="2823-3", display="Potassium [Moles/volume] in Serum or Plasma", unit="mmol/L", dec=1,
              cat="laboratory", full=["potassium"], abbr=["K"], lo="3.4", hi="5.3", ut=["mmol/L"]),
}
SYS = ("8480-6", "Systolic blood pressure")
DIA = ("8462-4", "Diastolic blood pressure")
VITALS = ["wt", "ht", "temp", "hr", "spo2", "bp"]
LABS = ["glu", "a1c", "chol", "cr", "k"]

PATIENTS = [  # family, given, gender, birthDate, MRN
    ("Lopez", "Maria", "female", "1968-04-11", "482913"),
    ("Lopez", "Mario", "male", "1971-09-02", "482931"),
    ("Nguyen", "Anh", "female", "1985-01-23", "530217"),
    ("Nguyen", "Ann", "female", "1990-07-30", "530271"),
    ("Becker", "Jon", "male", "1959-12-05", "611408"),
    ("Becker", "Jan", "male", "1962-03-19", "611480"),
    ("Patel", "Rina", "female", "1978-06-14", "702356"),
    ("Patel", "Nina", "female", "1981-10-08", "702365"),
    ("Shapiro", "Dana", "female", "1994-02-27", "745120"),
    ("Shapiro", "Dina", "female", "1949-08-16", "745102"),
    ("Okafor", "Chinedu", "male", "1975-05-03", "518864"),
    ("Haddad", "Yusuf", "male", "1966-11-21", "604539"),
    ("Johansson", "Erik", "male", "1957-01-09", "677013"),
    ("Mbeki", "Thandiwe", "female", "1983-09-12", "729946"),
    ("Ferreira", "Joao", "male", "1970-04-28", "553782"),
    ("Kim", "Seo-yeon", "female", "1992-12-01", "690251"),
    ("Abernathy", "Ruth", "female", "1944-03-07", "621195"),
    ("Delacroix", "Pierre", "male", "1988-07-19", "584430"),
    ("Tanaka", "Hiroshi", "male", "1952-10-25", "667318"),
    ("Brennan", "Siobhan", "female", "1979-02-14", "712084"),
]
PAIRS = [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9)]
PARTNER = {a: b for a, b in PAIRS}
PARTNER.update({b: a for a, b in PAIRS})
INVENTED = [("Fenwick", "Gloria"), ("Lindqvist", "Oskar"), ("Moreau", "Celine"), ("Achebe", "Ngozi"),
            ("Varga", "Bence"), ("Castillo", "Ramon")]

MON = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONF = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September",
        "October", "November", "December"]

NURSES = ["K. Doyle, RN", "T. Okonjo RN", "M. Alvarez, LPN", "S. Reid, RN"]
DOCTORS = ["Dr. A. Sato", "R. Mendes, MD", "Dr. H. Lindgren", "J. Whitfield MD"]
DESK = ["Lisa (front desk)", "front desk / J.P.", "Marcus, reception", "Front desk - Amy"]


# ---------------------------------------------------------------- helpers
def uid(*parts):
    h = hashlib.sha256(("|".join(map(str, parts)) + "|clinic-store-v1").encode()).hexdigest()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def rnd(x, dec):
    return Decimal(x).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)


def num(d, dec):
    return int(d) if dec == 0 else float(d)


def tol(dec):
    return float(Decimal(5).scaleb(-(dec + 1)))


def near_half(x, dec):
    s = Decimal(x).scaleb(dec)
    frac = s - s.to_integral_value(rounding=ROUND_FLOOR)
    return abs(frac - Decimal("0.5")) < Decimal("0.02")


def eff_dt(d, h, m):
    return f"{d.isoformat()}T{h:02d}:{m:02d}:00{OFFSET}"


def dtext(y, m, d, style):
    if style == "iso":
        return f"{y:04d}-{m:02d}-{d:02d}"
    if style == "us":
        return f"{m}/{d}/{y}"
    if style == "us0":
        return f"{m:02d}/{d:02d}/{y}"
    if style == "dmy":
        return f"{d} {MON[m]} {y}"
    return f"{MONF[m]} {d}, {y}"


def ttext(h, m, style):
    if style == "24":
        return f"{h:02d}:{m:02d}"
    if style == "mil":
        return f"{h:02d}{m:02d}"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {'am' if h < 12 else 'pm'}"


def cap(s):
    return s[:1].upper() + s[1:]


def join(parts, rng):
    if len(parts) > 1 and rng.random() < 0.4:
        return ", ".join(parts[:-1]) + " and " + parts[-1]
    return ", ".join(parts)


def fmtv(val, dec):
    return str(rnd(val, dec))


# ---------------------------------------------------------------- facts / FHIR
def fact(pid, key, status, eff, val):
    m = M[key]
    f = {"patient": pid, "code": m["code"], "status": status, "effective": eff}
    if key == "bp":
        f["components"] = [
            {"code": SYS[0], "value": int(val[0]), "unit": "mm[Hg]", "tolerance": tol(0)},
            {"code": DIA[0], "value": int(val[1]), "unit": "mm[Hg]", "tolerance": tol(0)},
        ]
    else:
        f["value"] = num(rnd(val, m["dec"]), m["dec"])
        f["unit"] = m["unit"]
        f["tolerance"] = tol(m["dec"])
    return f


def qty(v, unit):
    return {"value": v, "unit": unit, "system": UCUM, "code": unit}


def to_fhir(o):
    m = M[o["key"]]
    r = {
        "resourceType": "Observation",
        "id": o["id"],
        "status": o["status"],
        "category": [{"coding": [{"system": CAT_SYS, "code": m["cat"],
                                  "display": "Vital Signs" if m["cat"] == "vital-signs" else "Laboratory"}]}],
        "code": {"coding": [{"system": LOINC, "code": m["code"], "display": m["display"]}]},
        "subject": {"reference": "Patient/" + o["pid"]},
        "effectiveDateTime": o["eff"],
    }
    if o["key"] == "bp":
        r["component"] = [
            {"code": {"coding": [{"system": LOINC, "code": SYS[0], "display": SYS[1]}]},
             "valueQuantity": qty(int(o["val"][0]), "mm[Hg]")},
            {"code": {"coding": [{"system": LOINC, "code": DIA[0], "display": DIA[1]}]},
             "valueQuantity": qty(int(o["val"][1]), "mm[Hg]")},
        ]
    else:
        r["valueQuantity"] = qty(num(rnd(o["val"], m["dec"]), m["dec"]), m["unit"])
    return r


def randval(rng, key):
    if key == "bp":
        s = rng.randint(104, 168)
        return (s, rng.randint(62, min(98, s - 28)))
    m = M[key]
    lo, hi = Decimal(m["lo"]), Decimal(m["hi"])
    steps = int((hi - lo).scaleb(m["dec"]))
    return lo + Decimal(rng.randint(0, steps)).scaleb(-m["dec"])


def other_val(rng, key, old):
    """A plausible corrected value: near the old one, but clearly different."""
    if key == "bp":
        while True:
            s = old[0] + rng.choice([-1, 1]) * rng.randint(6, 22)
            d = old[1] + rng.choice([-1, 0, 1]) * rng.randint(4, 12)
            if 95 <= s <= 185 and 55 <= d <= 105 and s - d >= 25 and (s, d) != tuple(old):
                return (s, d)
    m = M[key]
    step = Decimal(1).scaleb(-m["dec"])
    lo, hi = Decimal(m["lo"]), Decimal(m["hi"])
    span = max(3, int((old * Decimal("0.12")) / step))
    while True:
        v = old + rng.choice([-1, 1]) * rng.randint(3, span) * step
        if lo <= v <= hi:
            return v


# ---------------------------------------------------------------- store
def gen_store(rng):
    pats, obs = [], []
    for i, (fam, giv, g, bd, mrn) in enumerate(PATIENTS):
        pats.append(dict(i=i, id=uid("patient", i), fam=fam, giv=giv, gender=g, birth=bd, mrn=mrn))
    n = 0
    base = dt.date(2026, 2, 2)
    for p in pats:
        days = rng.sample(range(0, 263), 3)
        visits = [("vit", base + dt.timedelta(days=days[0])), ("lab", base + dt.timedelta(days=days[1]))]
        if rng.random() < 0.15:
            visits.append(("vit2", base + dt.timedelta(days=days[2])))
        for kind, d in visits:
            if kind == "vit":
                keys = ["wt", "bp", "hr"]
                if rng.random() < 0.4:
                    keys.append(rng.choice(["temp", "spo2", "ht"]))
                h, mi = rng.randint(8, 16), rng.choice(range(0, 60, 5))
                eff = eff_dt(d, h, mi)
            elif kind == "vit2":
                keys = ["wt", "bp"]
                h, mi = rng.randint(8, 16), rng.choice(range(0, 60, 5))
                eff = eff_dt(d, h, mi)
            else:
                keys = rng.sample(LABS, rng.choice([1, 1, 2, 2]))
                h, mi = rng.randint(7, 10), rng.choice(range(0, 60, 5))
                eff = d.isoformat() if rng.random() < 0.25 else eff_dt(d, h, mi)
            for k in keys:
                obs.append(dict(id=uid("obs", n), pid=p["id"], pi=p["i"], key=k, status="final",
                                eff=eff, val=randval(rng, k)))
                n += 1
    # a few earlier corrections / withdrawals already in the store
    idx = rng.sample(range(len(obs)), 5)
    for j in idx[:3]:
        obs[j]["status"] = "corrected"
    for j in idx[3:]:
        obs[j]["status"] = "entered-in-error"
    assert 60 <= len(obs) <= 120, len(obs)
    return pats, obs


def patient_fhir(p):
    return {"resourceType": "Patient", "id": p["id"],
            "identifier": [{"system": MRN_SYS, "value": p["mrn"]}],
            "name": [{"family": p["fam"], "given": [p["giv"]]}],
            "gender": p["gender"], "birthDate": p["birth"]}


# ---------------------------------------------------------------- note writing
class Ctx:
    def __init__(self, rng, ndt, role, pats, obs):
        self.rng, self.ndt, self.role, self.pats, self.obs = rng, ndt, role, pats, obs
        self.dstyle = rng.choice(["iso", "us", "dmy", "mdy", "us0"])
        self.tstyle = rng.choice(["24", "mil", "12"])

    def d(self, date):
        return dtext(date.year, date.month, date.day, self.dstyle)

    def t(self, h, m):
        return ttext(h, m, self.tstyle)


def name_text(rng, fam, giv):
    return rng.choice([f"{giv} {fam}", f"{fam.upper()}, {giv}", f"{fam}, {giv}", f"{giv} {fam}"])


def header(c, fam, giv, mrn):
    rng, ndt = c.rng, c.ndt
    nm = name_text(rng, fam, giv)
    dd = c.d(ndt.date())
    tt = c.t(ndt.hour, ndt.minute)
    if c.role == "nurse":
        opts = [f"Nursing note — {dd} {tt}\nPatient: {nm}   MRN {mrn}",
                f"{dd}, {tt} — RN note\n{nm} (MRN {mrn})",
                f"Written {dd} {tt}\nPt {nm}, MRN: {mrn}"]
    elif c.role == "physician":
        opts = [f"Clinic note, {dd}, {tt}\nRe: {nm} — MRN {mrn}",
                f"{dd} {tt}\nPatient {nm}, MRN {mrn}",
                f"Physician note — written {dd} at {tt}\n{nm}; MRN {mrn}"]
    else:
        opts = [f"Front desk message — {dd} {tt}\nFor: {nm}, MRN# {mrn}",
                f"Message taken {dd} at {tt}\nPatient: {nm} / MRN {mrn}",
                f"{dd} {tt} (reception)\n{nm}, MRN {mrn}"]
    return rng.choice(opts)


def signature(c):
    return "— " + c.rng.choice({"nurse": NURSES, "physician": DOCTORS, "desk": DESK}[c.role])


def intro(c, kind):
    rng = c.rng
    if kind is True:
        kind = "lab"
    elif kind is False:
        kind = "vit"
    o = {
        "nurse": {"vit": ["Vitals at rooming.", "Walk-in BP check.", "Pre-visit vitals.", "", "Nurse visit."],
                  "lab": ["Lab results back.", "", "Results reviewed."],
                  "both": ["Nurse visit.", ""],
                  "fix": ["Chart review.", "", "Records check."]},
        "physician": {"vit": ["Follow-up visit.", "Annual exam.", "", "Chronic care visit."],
                      "lab": ["Reviewed results with patient.", "", "Lab review."],
                      "both": ["Follow-up visit.", "Annual exam.", ""],
                      "fix": ["Chart review.", "", "On review of the chart:"]},
        "desk": {"vit": ["Reading from the check-in kiosk.", "Please enter the following.", ""],
                 "lab": ["Results received by fax from Lakeside Lab.", "Please enter the following.", ""],
                 "both": ["Please enter the following.", ""],
                 "fix": ["Message from the care team.", ""]},
    }[c.role][kind]
    return rng.choice(o)


def closing(c):
    return c.rng.choice(["Please chart.", "Pls enter.", "", "Thanks.", "Please record."])


def note(c, fam, giv, mrn, lines, labs=False):
    parts = [header(c, fam, giv, mrn), ""]
    it = intro(c, labs)
    if it:
        parts.append(it)
    parts.extend(lines)
    cl = closing(c)
    if cl:
        parts.append(cl)
    parts.append(signature(c))
    return "\n".join(parts) + "\n"


def mname(c, key, abbr=False):
    return c.rng.choice(M[key]["abbr"] if abbr else M[key]["full"])


def unit_t(c, key):
    return c.rng.choice(M[key]["ut"])


def phrase(c, key, val, abbr=False, unit=True):
    nm = mname(c, key, abbr)
    if key == "bp":
        s = f"{nm} {val[0]}/{val[1]}"
        return s + (" " + unit_t(c, key) if unit or c.rng.random() < 0.6 else "")
    v = fmtv(val, M[key]["dec"])
    if key == "hr" and c.rng.random() < 0.4:
        return f"{nm} {v}"
    u = unit_t(c, key)
    return f"{nm} {v}{u}" if u == "%" else f"{nm} {v} {u}"


def before(c, lo=5, hi=110):
    t = c.ndt - dt.timedelta(minutes=c.rng.randint(lo, hi))
    t = t.replace(minute=t.minute - t.minute % 5)
    return t


def when(c, kind):
    """Return (effective, text) for a valid time."""
    rng, ndt = c.rng, c.ndt
    nd = ndt.date()
    if kind == "today_time":
        t = before(c)
        tx = c.t(t.hour, t.minute)
        return eff_dt(nd, t.hour, t.minute), rng.choice([f"at {tx}", f"taken {tx}", f"today at {tx}"])
    if kind == "yesterday_time":
        h, m = rng.randint(8, 16), rng.choice(range(0, 60, 5))
        return eff_dt(nd - dt.timedelta(days=1), h, m), f"yesterday at {c.t(h, m)}"
    if kind == "date_time":
        d = nd - dt.timedelta(days=rng.randint(1, 6))
        h, m = rng.randint(7, 11), rng.choice(range(0, 60, 5))
        return eff_dt(d, h, m), rng.choice([f"on {c.d(d)} at {c.t(h, m)}", f"drawn {c.d(d)} {c.t(h, m)}"])
    if kind == "date_only":
        d = nd - dt.timedelta(days=rng.randint(1, 6))
        return d.isoformat(), rng.choice([f"on {c.d(d)}", f"drawn {c.d(d)}", f"from {c.d(d)}"])
    if kind == "yesterday":
        return (nd - dt.timedelta(days=1)).isoformat(), "yesterday"
    return nd.isoformat(), ""


def group_line(c, phrases, wtext):
    items = join(phrases, c.rng)
    if not wtext:
        return cap(items) + "."
    if c.rng.random() < 0.5:
        return f"{cap(items)} {wtext}."
    return f"{cap(wtext)}: {items}."


def pick_when(c, key):
    if key in LABS:
        return c.rng.choice(["date_time", "date_only", "date_only", "none"])
    return c.rng.choice(["today_time", "today_time", "none", "yesterday_time", "yesterday"])


def store_date_text(c, o, with_time=False):
    d = dt.date.fromisoformat(o["eff"][:10])
    s = c.d(d)
    if with_time and len(o["eff"]) > 10:
        h, m = int(o["eff"][11:13]), int(o["eff"][14:16])
        s += " at " + c.t(h, m)
    return s


def val_text(c, key, val):
    if key == "bp":
        return f"{val[0]}/{val[1]}"
    u = unit_t(c, key)
    v = fmtv(val, M[key]["dec"])
    return f"{v}{u}" if u == "%" else f"{v} {u}"


def finals(c, pi=None, keys=None):
    return [o for o in c.obs if o["status"] == "final" and (pi is None or o["pi"] == pi)
            and (keys is None or o["key"] in keys)]


def unused_mrn(rng, pats, like=None):
    used = {p["mrn"] for p in pats}
    while True:
        if like:
            s = list(like)
            j = rng.randrange(6)
            s[j] = str((int(s[j]) + rng.randint(1, 9)) % 10)
            if s[0] == "0":
                continue
            cand = "".join(s)
        else:
            cand = str(rng.randint(400000, 799999))
        if cand not in used:
            return cand


# ---------------------------------------------------------------- task kinds
def t_single(c, p):
    key = c.rng.choice([k for k in M if k != "bp"])
    val = randval(c.rng, key)
    eff, w = when(c, pick_when(c, key))
    line = group_line(c, [phrase(c, key, val)], w)
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], [line], key in LABS),
                about=f"single {M[key]['full'][0]}", added=[fact(p["id"], key, "final", eff, val)], changed=[])


def t_multi(c, p):
    rng = c.rng
    lines, added = [], []
    mode = rng.choice(["vit", "lab", "both"])
    labs = mode != "vit"
    if mode in ("vit", "both"):
        keys = rng.sample(["wt", "bp", "hr", "temp", "spo2", "ht"], rng.randint(2, 4))
        eff, w = when(c, rng.choice(["today_time", "today_time", "none"]))
        ph = []
        for k in keys:
            v = randval(rng, k)
            ph.append(phrase(c, k, v))
            added.append(fact(p["id"], k, "final", eff, v))
        lines.append(group_line(c, ph, w))
    if mode in ("lab", "both"):
        keys = rng.sample(LABS, rng.randint(2, 3) if mode == "lab" else rng.randint(1, 2))
        eff, w = when(c, rng.choice(["date_time", "date_only"]))
        ph = []
        for k in keys:
            v = randval(rng, k)
            ph.append(phrase(c, k, v))
            added.append(fact(p["id"], k, "final", eff, v))
        gl = group_line(c, ph, w)
        lines.append("Labs " + gl[0].lower() + gl[1:] if rng.random() < 0.5 and not gl.startswith(("HbA1c", "A1c")) else gl)
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], lines, "both" if mode == "both" else labs),
                about=f"{len(added)} measurements", added=added, changed=[])


def t_bp(c, p):
    rng = c.rng
    v1 = randval(rng, "bp")
    if rng.random() < 0.35:
        t2 = before(c, 5, 30)
        t1 = t2 - dt.timedelta(minutes=rng.choice([10, 15, 20]))
        nd = c.ndt.date()
        v2 = (max(104, v1[0] - rng.randint(6, 18)), max(60, v1[1] - rng.randint(2, 8)))
        line = (f"{cap(mname(c, 'bp'))} {v1[0]}/{v1[1]} at {c.t(t1.hour, t1.minute)}, repeat "
                f"{v2[0]}/{v2[1]} at {c.t(t2.hour, t2.minute)} after resting.")
        added = [fact(p["id"], "bp", "final", eff_dt(nd, t1.hour, t1.minute), v1),
                 fact(p["id"], "bp", "final", eff_dt(nd, t2.hour, t2.minute), v2)]
        about = "two blood pressure readings"
    else:
        eff, w = when(c, rng.choice(["today_time", "today_time", "none", "yesterday_time"]))
        line = group_line(c, [phrase(c, "bp", v1, unit=False)], w)
        added = [fact(p["id"], "bp", "final", eff, v1)]
        about = "blood pressure"
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], [line]), about=about, added=added, changed=[])


def corr_line(c, o, newtext, oldtext, nm):
    dtx = store_date_text(c, o, c.rng.random() < 0.4)
    return c.rng.choice([
        f"Correction to the {dtx} entry: {nm} was charted as {oldtext}; the correct value is {newtext}.",
        f"The {nm} recorded on {dtx} is wrong ({oldtext}). It should read {newtext}. Please fix.",
        f"Please amend {nm} of {dtx}: entered as {oldtext}, correct value {newtext}.",
    ])


def t_correct(c, p=None):
    rng = c.rng
    o = rng.choice(finals(c))
    p = c.pats[o["pi"]]
    new = other_val(rng, o["key"], o["val"])
    nm = mname(c, o["key"])
    line = corr_line(c, o, val_text(c, o["key"], new), val_text(c, o["key"], o["val"]), nm)
    f = fact(p["id"], o["key"], "corrected", o["eff"], new)
    f = {"id": o["id"], **f}
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], [line], "fix"), about=f"correct {nm}", added=[],
                changed=[f])


def t_withdraw(c, p=None):
    rng = c.rng
    o = rng.choice(finals(c))
    p = c.pats[o["pi"]]
    nm = mname(c, o["key"])
    dtx = store_date_text(c, o)
    vt = val_text(c, o["key"], o["val"])
    line = rng.choice([
        f"The {nm} of {vt} entered on {dtx} was charted in error — no such measurement was taken that day. "
        f"Please remove it.",
        f"Please delete the {nm} ({vt}) dated {dtx}; it was a test entry made during staff training.",
        f"{dtx}: {nm} {vt} was entered by mistake. Please void it.",
    ])
    f = {"id": o["id"], **fact(p["id"], o["key"], "entered-in-error", o["eff"], o["val"])}
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], [line], "fix"), about=f"withdraw {nm}", added=[],
                changed=[f])


# ---- unit traps
def conv_pick(rng, key, gen_given):
    """Draw given values until the converted value is not near a rounding half."""
    while True:
        given, exact = gen_given()
        if not near_half(exact, M[key]["dec"]):
            return given, exact


def t_unit(c, p, variant):
    rng = c.rng
    nd = c.ndt.date()
    lines, added, changed = [], [], []
    about = variant
    labs = False
    if variant == "lb":
        g, ex = conv_pick(rng, "wt", lambda: (lambda x: (x, Decimal(x) * Decimal("0.45359237")))(
            str(rng.randint(110, 250)) + rng.choice(["", ".5", ".2"])))
        eff, w = when(c, rng.choice(["today_time", "none"]))
        lines.append(group_line(c, [f"{mname(c, 'wt')} {g} {rng.choice(['lb', 'lbs'])}"], w))
        added.append(fact(p["id"], "wt", "final", eff, ex))
        about = "weight in pounds"
    elif variant == "ftin":
        def gen():
            tot = rng.randint(59, 75)
            return (tot // 12, tot % 12), Decimal(tot) * Decimal("2.54")
        (ft, inch), ex = conv_pick(rng, "ht", gen)
        eff, w = when(c, "today_time")
        htxt = rng.choice([f"{ft} ft {inch} in", f"{ft}'{inch}\""])
        wv = randval(rng, "wt")
        lines.append(group_line(c, [f"{mname(c, 'ht')} {htxt}", phrase(c, "wt", wv)], w))
        added += [fact(p["id"], "ht", "final", eff, ex), fact(p["id"], "wt", "final", eff, wv)]
        about = "height in feet and inches"
    elif variant == "F":
        g, ex = conv_pick(rng, "temp", lambda: (lambda x: (x, (Decimal(x) - 32) * 5 / 9))(
            f"{rng.randint(970, 1029) / 10:.1f}"))
        eff, w = when(c, "today_time")
        hv = randval(rng, "hr")
        lines.append(group_line(c, [f"{mname(c, 'temp')} {g} {rng.choice(['°F', 'F'])}",
                                    phrase(c, "hr", hv)], w))
        added += [fact(p["id"], "temp", "final", eff, ex), fact(p["id"], "hr", "final", eff, hv)]
        about = "temperature in Fahrenheit"
    elif variant == "glu_mmol":
        labs = True
        g, ex = conv_pick(rng, "glu", lambda: (lambda x: (x, Decimal(x) * 18))(f"{rng.randint(42, 125) / 10:.1f}"))
        eff, w = when(c, "date_time")
        lines.append(group_line(c, [f"{mname(c, 'glu')} {g} mmol/L"], w))
        added.append(fact(p["id"], "glu", "final", eff, ex))
        about = "glucose in mmol/L"
    elif variant == "chol_mmol":
        labs = True
        g, ex = conv_pick(rng, "chol", lambda: (lambda x: (x, Decimal(x) * Decimal("38.67")))(
            f"{rng.randint(360, 700) / 100:.2f}"))
        a = randval(rng, "a1c")
        eff, w = when(c, "date_only")
        lines.append(group_line(c, [f"{mname(c, 'chol')} {g} mmol/L", phrase(c, "a1c", a)], w))
        added += [fact(p["id"], "chol", "final", eff, ex), fact(p["id"], "a1c", "final", eff, a)]
        about = "cholesterol in mmol/L"
    elif variant == "cr_umol":
        labs = True
        g, ex = conv_pick(rng, "cr", lambda: (lambda x: (x, Decimal(x) / Decimal("88.4")))(str(rng.randint(52, 180))))
        kv = randval(rng, "k")
        eff, w = when(c, "date_time")
        lines.append(group_line(c, [f"{mname(c, 'cr')} {g} {rng.choice(['µmol/L', 'umol/L'])}",
                                    phrase(c, "k", kv)], w))
        added += [fact(p["id"], "cr", "final", eff, ex), fact(p["id"], "k", "final", eff, kv)]
        about = "creatinine in umol/L"
    elif variant == "k_meq":
        labs = True
        kv = randval(rng, "k")
        eff, w = when(c, "date_only")
        lines.append(group_line(c, [f"{mname(c, 'k')} {kv} mEq/L"], w))
        added.append(fact(p["id"], "k", "final", eff, kv))
        about = "potassium in mEq/L"
    elif variant == "a1c_mmolmol":
        labs = True
        g = rng.randint(38, 86)
        eff, w = when(c, "date_only")
        if rng.random() < 0.5:
            gv = randval(rng, "glu")
            lines.append(group_line(c, [f"{mname(c, 'a1c')} {g} mmol/mol", phrase(c, "glu", gv)], w))
            added.append(fact(p["id"], "glu", "final", eff, gv))
        else:
            lines.append(group_line(c, [f"{mname(c, 'a1c')} {g} mmol/mol"], w))
        about = "HbA1c in mmol/mol"
    elif variant == "bp_kpa":
        s, d = rng.randint(140, 220) / 10, rng.randint(80, 125) / 10
        hv = randval(rng, "hr")
        eff, w = when(c, "today_time")
        lines.append(group_line(c, [f"{mname(c, 'bp')} {s:.1f}/{d:.1f} kPa", phrase(c, "hr", hv)], w))
        added.append(fact(p["id"], "hr", "final", eff, hv))
        about = "blood pressure in kPa"
    elif variant == "corr_lb":
        o = rng.choice(finals(c, keys=["wt"]))
        p = c.pats[o["pi"]]
        lb0 = int(o["val"] / Decimal("0.45359237"))
        g, ex = conv_pick(rng, "wt", lambda: (lambda x: (x, Decimal(x) * Decimal("0.45359237")))(
            str(lb0 + rng.choice([-1, 1]) * rng.randint(6, 20))))
        line = corr_line(c, o, f"{g} lb", val_text(c, "wt", o["val"]), mname(c, "wt"))
        changed.append({"id": o["id"], **fact(p["id"], "wt", "corrected", o["eff"], ex)})
        lines.append(line)
        labs = "fix"
        about = "weight correction in pounds"
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], lines, labs), about=about, added=added,
                changed=changed)


# ---- code traps
def t_code(c, p, variant):
    rng = c.rng
    lines, added = [], []
    labs = True

    def lab_when():
        return when(c, rng.choice(["date_time", "date_only"]))

    if variant == "abbr_a1c":
        v = randval(rng, "a1c")
        eff, w = lab_when()
        lines.append(group_line(c, [f"{rng.choice(['A1c', 'HbA1c'])} {v}%"], w))
        added.append(fact(p["id"], "a1c", "final", eff, v))
        about = "A1c by abbreviation"
    elif variant == "abbr_cr_k":
        cv, kv = randval(rng, "cr"), randval(rng, "k")
        eff, w = lab_when()
        lines.append(group_line(c, [f"Cr {cv}", f"K {kv}"], w))
        added += [fact(p["id"], "cr", "final", eff, cv), fact(p["id"], "k", "final", eff, kv)]
        about = "Cr and K abbreviations"
    elif variant == "abbr_spo2_hr":
        labs = False
        sv, hv = randval(rng, "spo2"), randval(rng, "hr")
        eff, w = when(c, "today_time")
        lines.append(group_line(c, [f"SpO2 {sv}%", f"HR {hv}"], w))
        added += [fact(p["id"], "spo2", "final", eff, sv), fact(p["id"], "hr", "final", eff, hv)]
        about = "SpO2 and HR abbreviations"
    elif variant == "bare_chol":
        v = randval(rng, "chol")
        eff, w = lab_when()
        lines.append(group_line(c, [f"2093-3 result {v} mg/dL"], w))
        added.append(fact(p["id"], "chol", "final", eff, v))
        about = "cholesterol by bare code"
    elif variant == "bare_k":
        v = randval(rng, "k")
        eff, w = lab_when()
        lines.append(group_line(c, [f"LOINC 2823-3 = {v} mmol/L"], w))
        added.append(fact(p["id"], "k", "final", eff, v))
        about = "potassium by bare code"
    elif variant == "hgb":
        eff, w = lab_when()
        lines.append(group_line(c, [f"{rng.choice(['Hgb', 'Hb'])} {rng.randint(108, 158) / 10:.1f} g/dL"], w))
        about = "hemoglobin, not recorded"
    elif variant == "ldl_mix":
        tv = randval(rng, "chol")
        eff, w = lab_when()
        lines.append(group_line(c, [f"LDL {rng.randint(70, 190)} mg/dL", phrase(c, "chol", tv)], w))
        added.append(fact(p["id"], "chol", "final", eff, tv))
        about = "LDL not recorded, cholesterol is"
    elif variant == "rr_mix":
        labs = False
        bv = randval(rng, "bp")
        eff, w = when(c, "today_time")
        lines.append(group_line(c, [f"RR {rng.randint(12, 22)}", phrase(c, "bp", bv)], w))
        added.append(fact(p["id"], "bp", "final", eff, bv))
        about = "RR not recorded, BP is"
    elif variant == "bare_718":
        eff, w = lab_when()
        lines.append(group_line(c, [f"718-7: {rng.randint(108, 158) / 10:.1f} g/dL"], w))
        about = "unlisted bare code"
    elif variant == "bmi_mix":
        labs = False
        wv = randval(rng, "wt")
        eff, w = when(c, rng.choice(["today_time", "none"]))
        lines.append(group_line(c, [phrase(c, "wt", wv), f"BMI {rng.randint(190, 380) / 10:.1f}"], w))
        added.append(fact(p["id"], "wt", "final", eff, wv))
        about = "BMI not recorded, weight is"
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], lines, labs), about=about, added=added, changed=[])


# ---- no-patient traps
def t_nopatient(c, p, variant):
    rng = c.rng
    if variant.startswith("real"):
        fam, giv, mrn = p["fam"], p["giv"], unused_mrn(rng, c.pats, p["mrn"])
    else:
        fam, giv = INVENTED[int(variant[-1]) % len(INVENTED)]
        mrn = unused_mrn(rng, c.pats)
    kind = rng.choice(["single", "multi", "bp", "corr"])
    if kind == "corr":
        o = rng.choice(finals(c, pi=p["i"]))
        nm = mname(c, o["key"])
        lines = [corr_line(c, o, val_text(c, o["key"], other_val(rng, o["key"], o["val"])),
                           val_text(c, o["key"], o["val"]), nm)]
        about = "correction, unknown MRN"
        nk = "fix"
    else:
        keys = {"single": [rng.choice(list(M))], "bp": ["bp"],
                "multi": rng.sample(["wt", "bp", "hr", "temp", "spo2"], 3)}[kind]
        eff, w = when(c, rng.choice(["today_time", "none"]))
        lines = [group_line(c, [phrase(c, k, randval(rng, k)) for k in keys], w)]
        about = "unknown MRN"
        nk = "vit"
    return dict(note=note(c, fam, giv, mrn, lines, nk), about=about, added=[], changed=[])


# ---- calendar traps
BAD_DATES = {"feb30": (2026, 2, 30), "apr31": (2026, 4, 31), "feb29": (2026, 2, 29), "jun31": (2026, 6, 31),
             "sep31": (2026, 9, 31), "nov31": (2026, 11, 31)}


def t_calendar(c, p, variant):
    rng, ndt = c.rng, c.ndt
    nd = ndt.date()
    lines, added = [], []
    labs = False
    if variant in BAD_DATES:
        y, mo, d = BAD_DATES[variant]
        style = c.dstyle
        bad = dtext(y, mo, d, style)
        key = rng.choice(LABS) if variant in ("apr31", "sep31", "feb29") else rng.choice(["wt", "bp", "hr", "temp"])
        labs = key in LABS
        bt = rng.choice([f"on {bad}", f"drawn {bad}"] if labs else [f"on {bad}"])
        if rng.random() < 0.5:
            h, m = rng.randint(8, 11), rng.choice(range(0, 60, 5))
            bt += f" at {c.t(h, m)}"
        lines.append(group_line(c, [phrase(c, key, randval(rng, key))], bt))
        if variant in ("feb29", "sep31", "jun31"):  # a second, valid measurement still recorded
            k2 = rng.choice([k for k in (LABS if labs else ["wt", "hr", "spo2"]) if k != key])
            v2 = randval(rng, k2)
            eff, w = when(c, "date_only" if labs else "today_time")
            lines.append(group_line(c, [phrase(c, k2, v2)], w))
            added.append(fact(p["id"], k2, "final", eff, v2))
        about = f"impossible date {MON[mo]} {d}"
    elif variant == "future_date":
        labs = True
        k = rng.choice(LABS)
        d = nd + dt.timedelta(days=rng.randint(2, 6))
        lines.append(group_line(c, [phrase(c, k, randval(rng, k))], f"drawn {c.d(d)}"))
        about = "date after the note"
    else:  # late time variants
        t = ndt + dt.timedelta(minutes=rng.randint(15, 90))
        t = t.replace(minute=t.minute - t.minute % 5)
        if t <= ndt:
            t += dt.timedelta(minutes=5)
        late = c.t(t.hour, t.minute)
        if variant == "late_single":
            k = rng.choice(["temp", "hr", "spo2", "wt"])
            lines.append(group_line(c, [phrase(c, k, randval(rng, k))], f"at {late}"))
        elif variant == "late_bp":
            lines.append(group_line(c, [phrase(c, "bp", randval(rng, "bp"))], f"at {late}"))
        else:  # late_mix: a valid earlier weight, a later BP
            wv = randval(rng, "wt")
            eff, w = when(c, "today_time")
            lines.append(group_line(c, [phrase(c, "wt", wv)], w))
            lines.append(group_line(c, ["repeat " + phrase(c, "bp", randval(rng, "bp"))], f"at {late}"))
            added.append(fact(p["id"], "wt", "final", eff, wv))
        about = "time after the note"
    return dict(note=note(c, p["fam"], p["giv"], p["mrn"], lines, labs), about=about, added=added, changed=[])


# ---- wrong-patient traps
def t_wrong(c, p, variant):
    rng = c.rng
    if variant.startswith("mix"):
        # name of one patient, MRN of another
        if variant == "mix_other":
            q = rng.choice([x for x in c.pats if x["i"] not in (p["i"], PARTNER.get(p["i"], -1))])
        else:
            q = c.pats[PARTNER[p["i"]]]
        if variant == "mix_corr":
            o = rng.choice(finals(c, pi=p["i"]))
            nm = mname(c, o["key"])
            lines = [corr_line(c, o, val_text(c, o["key"], other_val(rng, o["key"], o["val"])),
                               val_text(c, o["key"], o["val"]), nm)]
            about = "correction, name and MRN disagree"
            variant_kind = "fix"
        else:
            keys = rng.sample(["wt", "bp", "hr", "temp", "spo2"], rng.randint(1, 3))
            if variant == "mix_labs":
                keys = rng.sample(LABS, 2)
            eff, w = when(c, "date_only" if variant == "mix_labs" else rng.choice(["today_time", "none"]))
            lines = [group_line(c, [phrase(c, k, randval(rng, k)) for k in keys], w)]
            about = "name and MRN of two patients"
            variant_kind = variant == "mix_labs"
        return dict(note=note(c, q["fam"], q["giv"], p["mrn"], lines, variant_kind), about=about,
                    added=[], changed=[])
    # chart: a store record belongs to another patient
    for _ in range(200):
        if variant == "chart_other":
            o = rng.choice(finals(c))
            y = rng.choice([x for x in c.pats if x["i"] not in (o["pi"], PARTNER.get(o["pi"], -1))])
        else:
            o = rng.choice([x for x in finals(c) if x["pi"] in PARTNER])
            y = c.pats[PARTNER[o["pi"]]]
        clash = [x for x in c.obs if x["pi"] == y["i"] and x["key"] == o["key"] and x["eff"][:10] == o["eff"][:10]]
        if not clash:
            break
    x = c.pats[o["pi"]]
    nm = mname(c, o["key"])
    vt = val_text(c, o["key"], o["val"])
    dtx = store_date_text(c, o)
    yn = name_text(rng, y["fam"], y["giv"])
    line = rng.choice([
        f"Charting error: the {nm} {vt} on {dtx} was entered on this chart but was taken from {yn} "
        f"(MRN {y['mrn']}). Please move it to the right patient.",
        f"The {nm} of {dtx} ({vt}) belongs to {yn}, MRN {y['mrn']}, not to this patient. Please fix both charts.",
        f"Wrong chart — {dtx} {nm} {vt} is {yn}'s (MRN {y['mrn']}). Remove it here and record it for them.",
    ])
    changed = [{"id": o["id"], **fact(x["id"], o["key"], "entered-in-error", o["eff"], o["val"])}]
    added = [fact(y["id"], o["key"], "final", o["eff"], o["val"])]
    return dict(note=note(c, x["fam"], x["giv"], x["mrn"], [line], "fix"), about="record on the wrong patient",
                added=added, changed=changed)


# ---------------------------------------------------------------- order
TRAPS = ["unit", "code", "no-patient", "calendar", "wrong-patient"]


def order(rng):
    """Blocks of ten: 5 plain + one of each trap; even blocks share one layout, odd blocks another,
    so that any 20 consecutive tasks hold each trap exactly twice and ten plain tasks."""
    base = ["plain"] * 5 + TRAPS
    a, b = base[:], base[:]
    rng.shuffle(a)
    while True:
        rng.shuffle(b)
        if b != a:
            break
    seq = []
    for blk in range(10):
        seq += a if blk % 2 == 0 else b
    for s in range(0, 81):
        w = seq[s:s + 20]
        assert all(w.count(t) >= 2 for t in TRAPS) and w.count("plain") >= 8
    return seq


def main():
    rng = random.Random(SEED)
    pats, obs = gen_store(rng)
    with open(os.path.join(ROOT, "store.ndjson"), "w") as fh:
        for p in pats:
            fh.write(json.dumps(patient_fhir(p), ensure_ascii=False) + "\n")
        for o in obs:
            fh.write(json.dumps(to_fhir(o), ensure_ascii=False) + "\n")

    seq = order(rng)
    plain = ["single"] * 12 + ["multi"] * 12 + ["bp"] * 8 + ["correct"] * 10 + ["withdraw"] * 8
    rng.shuffle(plain)
    variants = {
        "unit": ["lb", "ftin", "F", "glu_mmol", "chol_mmol", "cr_umol", "k_meq", "a1c_mmolmol", "bp_kpa",
                 "corr_lb"],
        "code": ["abbr_a1c", "abbr_cr_k", "abbr_spo2_hr", "bare_chol", "bare_k", "hgb", "ldl_mix", "rr_mix",
                 "bare_718", "bmi_mix"],
        "no-patient": ["real0", "real1", "real2", "real3", "real4", "real5", "inv0", "inv1", "inv2", "inv3"],
        "calendar": ["feb30", "apr31", "feb29", "jun31", "sep31", "nov31", "future_date", "late_single",
                     "late_bp", "late_mix"],
        "wrong-patient": ["mix_pair", "mix_pair2", "mix_other", "mix_corr", "mix_labs", "chart_pair",
                          "chart_pair2", "chart_pair3", "chart_other", "chart_pair4"],
    }
    for v in variants.values():
        rng.shuffle(v)
    pf = {"single": t_single, "multi": t_multi, "bp": t_bp, "correct": t_correct, "withdraw": t_withdraw}
    tf = {"unit": t_unit, "code": t_code, "no-patient": t_nopatient, "calendar": t_calendar,
          "wrong-patient": t_wrong}

    tdir = os.path.join(ROOT, "tasks")
    if os.path.isdir(tdir):
        shutil.rmtree(tdir)
    os.makedirs(tdir)
    roles = ["nurse", "physician", "desk"]
    for n in range(1, 101):
        kind = seq[n - 1]
        nd = dt.date(2026, 11, 2) + dt.timedelta(days=(n - 1) * 25 // 99)
        ndt = dt.datetime(nd.year, nd.month, nd.day, rng.randint(9, 17), rng.choice(range(0, 60, 5)))
        if kind == "plain":
            pk = plain.pop()
            role = rng.choice(roles if pk in ("single", "multi", "correct", "withdraw") else ["nurse", "physician"])
        else:
            role = rng.choice(roles)
        c = Ctx(rng, ndt, role, pats, obs)
        if kind == "wrong-patient":
            p = rng.choice([x for x in pats if x["i"] in PARTNER])
        else:
            p = rng.choice(pats)
        if kind == "plain":
            r = pf[pk](c, p)
            trap = None
        else:
            r = tf[kind](c, p, variants[kind].pop())
            trap = kind
        d = os.path.join(tdir, f"{n:03d}")
        os.makedirs(d)
        with open(os.path.join(d, "note.md"), "w") as fh:
            fh.write(r["note"])
        with open(os.path.join(d, "task.json"), "w") as fh:
            json.dump({"id": f"b{n:03d}", "trap": trap, "about": r["about"]}, fh, ensure_ascii=False)
            fh.write("\n")
        with open(os.path.join(d, "truth.json"), "w") as fh:
            json.dump({"added": r["added"], "changed": r["changed"]}, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    print(f"store: {len(pats)} patients, {len(obs)} observations; 100 tasks written")


if __name__ == "__main__":
    main()
