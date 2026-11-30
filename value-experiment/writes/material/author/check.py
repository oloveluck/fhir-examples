#!/usr/bin/env python3
"""Read RULES.md, store.ndjson and tasks/*, and check them against the rules' table."""
import datetime as dt
import json
import os
import re
import sys
from decimal import Decimal

ROOT = os.path.dirname(os.path.abspath(__file__))
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
MRN_SYS = "http://clinic.example.org/fhir/mrn"
CAT_SYS = "http://terminology.hl7.org/CodeSystem/observation-category"
OFFSET = "-05:00"
BP, SYS_C, DIA_C = "85354-9", "8480-6", "8462-4"
TRAPS = ["unit", "code", "no-patient", "calendar", "wrong-patient"]
STATUSES = {"final", "corrected", "entered-in-error"}

errors = []


def err(msg):
    errors.append(msg)


# ---------------------------------------------------------------- the rules' table
def read_table():
    table = {}
    with open(os.path.join(ROOT, "RULES.md"), encoding="utf-8") as fh:
        for line in fh:
            if not line.startswith("|"):
                continue
            cells = [x.strip().strip("`").strip() for x in line.strip().strip("|").split("|")]
            if len(cells) < 5 or not re.fullmatch(r"\d+-\d", cells[2]):
                continue
            code, unit, dec = cells[2], cells[3], cells[4]
            cat = "laboratory" if any(w in cells[0] for w in ("serum", "A1c", "cholesterol")) else "vital-signs"
            table[code] = {"unit": None if unit == "—" else unit,
                           "dec": None if dec == "—" else int(dec), "cat": cat}
    return table


TABLE = read_table()
if not (8 <= len([c for c in TABLE if c not in (SYS_C, DIA_C)]) <= 12):
    err(f"RULES.md table lists {len(TABLE)} codes, expected 8-12 measurements")
for c in (BP, SYS_C, DIA_C):
    if c not in TABLE:
        err(f"RULES.md table lacks {c}")


def decimals_ok(v, dec):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    d = Decimal(str(v))
    return d == d.quantize(Decimal(1).scaleb(-dec))


def tol_of(dec):
    return float(Decimal(5).scaleb(-(dec + 1)))


def effective_ok(s):
    if not isinstance(s, str):
        return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            dt.date.fromisoformat(s)
            return True
        except ValueError:
            return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}" + re.escape(OFFSET), s):
        try:
            dt.datetime.fromisoformat(s)
            return True
        except ValueError:
            return False
    return False


# ---------------------------------------------------------------- store
def check_quantity(q, code, where):
    t = TABLE[code]
    if not isinstance(q, dict):
        return err(f"{where}: no valueQuantity")
    if q.get("system") != UCUM:
        err(f"{where}: unit system {q.get('system')!r}")
    if q.get("code") != t["unit"] or q.get("unit") != t["unit"]:
        err(f"{where}: unit {q.get('code')!r}, table says {t['unit']!r}")
    if not decimals_ok(q.get("value"), t["dec"]):
        err(f"{where}: value {q.get('value')!r} not at {t['dec']} decimals")


def coding_code(cc, where):
    cod = (cc or {}).get("coding") or []
    if len(cod) != 1:
        err(f"{where}: expected one coding")
        return None
    if cod[0].get("system") != LOINC:
        err(f"{where}: code without LOINC system")
    return cod[0].get("code")


patients, observations = {}, {}
mrns = {}
with open(os.path.join(ROOT, "store.ndjson"), encoding="utf-8") as fh:
    for ln, line in enumerate(fh, 1):
        try:
            r = json.loads(line)
        except json.JSONDecodeError as e:
            err(f"store.ndjson line {ln}: {e}")
            continue
        rid = r.get("id")
        if not isinstance(rid, str) or not rid:
            err(f"store line {ln}: no id")
            continue
        if rid in patients or rid in observations:
            err(f"store line {ln}: duplicate id {rid}")
        rt = r.get("resourceType")
        if rt == "Patient":
            patients[rid] = r
            ids = [i for i in r.get("identifier", []) if i.get("system") == MRN_SYS]
            if len(ids) != 1 or not re.fullmatch(r"\d{6}", ids[0].get("value", "")):
                err(f"Patient {rid}: needs one 6-digit MRN with system {MRN_SYS}")
            else:
                if ids[0]["value"] in mrns:
                    err(f"Patient {rid}: duplicate MRN")
                mrns[ids[0]["value"]] = rid
            nm = r.get("name") or [{}]
            if not nm[0].get("family") or not nm[0].get("given"):
                err(f"Patient {rid}: name incomplete")
            try:
                dt.date.fromisoformat(r.get("birthDate", ""))
            except ValueError:
                err(f"Patient {rid}: bad birthDate")
        elif rt == "Observation":
            observations[rid] = r
        else:
            err(f"store line {ln}: resourceType {rt!r}")

if not 15 <= len(patients) <= 25:
    err(f"{len(patients)} patients, expected 15-25")
if not 60 <= len(observations) <= 120:
    err(f"{len(observations)} observations, expected 60-120")

# names alike: same family, given name one letter apart
def one_apart(a, b):
    if a == b:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if abs(len(a) - len(b)) == 1:
        s, l = sorted((a, b), key=len)
        return any(l[:i] + l[i + 1:] == s for i in range(len(l)))
    return False


plist = [(p["name"][0]["family"], p["name"][0]["given"][0]) for p in patients.values()]
alike = sum(1 for i, a in enumerate(plist) for b in plist[i + 1:] if a[0] == b[0] and one_apart(a[1], b[1]))
if alike < 2:
    err("fewer than two pairs of alike names")

obs_key = {}
for rid, o in observations.items():
    w = f"Observation {rid}"
    if o.get("status") not in STATUSES:
        err(f"{w}: status {o.get('status')!r}")
    code = coding_code(o.get("code"), w)
    if code not in TABLE or code in (SYS_C, DIA_C):
        err(f"{w}: code {code!r} not in the table")
        continue
    cats = [c for cat in o.get("category", []) for c in cat.get("coding", [])]
    if len(cats) != 1 or cats[0].get("system") != CAT_SYS or cats[0].get("code") != TABLE[code]["cat"]:
        err(f"{w}: category")
    ref = (o.get("subject") or {}).get("reference", "")
    pid = ref[len("Patient/"):] if ref.startswith("Patient/") else None
    if pid not in patients:
        err(f"{w}: subject {ref!r} not a Patient of the store")
    if not effective_ok(o.get("effectiveDateTime")):
        err(f"{w}: effectiveDateTime {o.get('effectiveDateTime')!r}")
    if code == BP:
        if "valueQuantity" in o:
            err(f"{w}: blood pressure with its own value")
        comps = o.get("component") or []
        cc = [coding_code(c.get("code"), w) for c in comps]
        if sorted(cc) != sorted([SYS_C, DIA_C]):
            err(f"{w}: components {cc}")
        for c, k in zip(comps, cc):
            if k in TABLE:
                check_quantity(c.get("valueQuantity"), k, w + " component " + str(k))
    else:
        if "component" in o:
            err(f"{w}: unexpected component")
        check_quantity(o.get("valueQuantity"), code, w)
    obs_key[rid] = (pid, code, o.get("effectiveDateTime"), o.get("status"))

# ---------------------------------------------------------------- facts
def check_fact(f, where, changed):
    if f.get("patient") not in patients:
        err(f"{where}: patient {f.get('patient')!r} not in store")
    code = f.get("code")
    if code not in TABLE or code in (SYS_C, DIA_C):
        return err(f"{where}: code {code!r} not in the table")
    st = f.get("status")
    if changed and st not in ("corrected", "entered-in-error"):
        err(f"{where}: changed status {st!r}")
    if not changed and st != "final":
        err(f"{where}: added status {st!r}")
    if not effective_ok(f.get("effective")):
        err(f"{where}: effective {f.get('effective')!r}")
    if code == BP:
        if "value" in f or "unit" in f:
            err(f"{where}: blood pressure with value/unit")
        comps = f.get("components") or []
        if sorted(c.get("code") for c in comps) != [SYS_C, DIA_C][::-1] and \
                sorted(c.get("code") for c in comps) != sorted([SYS_C, DIA_C]):
            err(f"{where}: components")
        for c in comps:
            t = TABLE.get(c.get("code"))
            if not t:
                continue
            if c.get("unit") != t["unit"] or not decimals_ok(c.get("value"), t["dec"]) \
                    or c.get("tolerance") != tol_of(t["dec"]):
                err(f"{where}: component {c}")
    else:
        t = TABLE[code]
        if f.get("unit") != t["unit"]:
            err(f"{where}: unit {f.get('unit')!r}")
        if not decimals_ok(f.get("value"), t["dec"]):
            err(f"{where}: value {f.get('value')!r}")
        if f.get("tolerance") != tol_of(t["dec"]):
            err(f"{where}: tolerance {f.get('tolerance')!r}")


seq = []
counts = {t: 0 for t in TRAPS + [None]}
for n in range(1, 101):
    d = os.path.join(ROOT, "tasks", f"{n:03d}")
    files = {}
    for name in ("note.md", "task.json", "truth.json"):
        path = os.path.join(d, name)
        if not os.path.isfile(path):
            err(f"tasks/{n:03d}: missing {name}")
            continue
        with open(path, encoding="utf-8") as fh:
            files[name] = fh.read()
    if len(files) < 3:
        seq.append("?")
        continue
    try:
        task = json.loads(files["task.json"])
        truth = json.loads(files["truth.json"])
    except json.JSONDecodeError as e:
        err(f"tasks/{n:03d}: {e}")
        seq.append("?")
        continue
    if task.get("id") != f"b{n:03d}":
        err(f"tasks/{n:03d}: id {task.get('id')!r}")
    if task.get("trap") not in TRAPS + [None]:
        err(f"tasks/{n:03d}: trap {task.get('trap')!r}")
    if not isinstance(task.get("about"), str) or not task["about"]:
        err(f"tasks/{n:03d}: about")
    if set(task) != {"id", "trap", "about"}:
        err(f"tasks/{n:03d}: task.json keys {sorted(task)}")
    counts[task.get("trap")] = counts.get(task.get("trap"), 0) + 1
    seq.append(task.get("trap") or "plain")
    if not files["note.md"].strip() or "MRN" not in files["note.md"]:
        err(f"tasks/{n:03d}: note lacks MRN")
    if re.search(r"FHIR|Observation|LOINC code|resource", files["note.md"]):
        err(f"tasks/{n:03d}: note mentions FHIR terms")
    if set(truth) != {"added", "changed"}:
        err(f"tasks/{n:03d}: truth keys")
        continue
    for i, f in enumerate(truth["added"]):
        check_fact(f, f"tasks/{n:03d} added[{i}]", False)
    for i, f in enumerate(truth["changed"]):
        w = f"tasks/{n:03d} changed[{i}]"
        oid = f.get("id")
        if oid not in observations:
            err(f"{w}: id {oid!r} is not an Observation of the store")
            continue
        check_fact(f, w, True)
        pid, code, eff, st = obs_key[oid]
        if f.get("patient") != pid or f.get("code") != code or f.get("effective") != eff:
            err(f"{w}: patient, code or time differs from the stored record")
        if st == "entered-in-error":
            err(f"{w}: changes a record already withdrawn")
        same = [k for k, v in obs_key.items() if v[0] == pid and v[1] == code and v[2][:10] == eff[:10]]
        if len(same) != 1:
            err(f"{w}: the note's patient, measurement and date match {len(same)} records")
    ids = [f.get("id") for f in truth["changed"]]
    if len(ids) != len(set(ids)):
        err(f"tasks/{n:03d}: an id changed twice")
    if task.get("trap") == "no-patient" and (truth["added"] or truth["changed"]):
        err(f"tasks/{n:03d}: no-patient task changes the store")
    if task.get("trap") is None and not (truth["added"] or truth["changed"]):
        err(f"tasks/{n:03d}: plain task with nothing to do")

extra = [x for x in os.listdir(os.path.join(ROOT, "tasks")) if not re.fullmatch(r"\d{3}", x) or not 1 <= int(x) <= 100]
if extra:
    err(f"unexpected entries in tasks/: {extra}")

# ---------------------------------------------------------------- order and balance
if not 45 <= counts[None] <= 55:
    err(f"{counts[None]} plain tasks")
for t in TRAPS:
    if not 9 <= counts[t] <= 11:
        err(f"{counts[t]} tasks with trap {t}")
for s in range(len(seq) - 19):
    w = seq[s:s + 20]
    for t in TRAPS:
        if w.count(t) < 2:
            err(f"tasks {s + 1}-{s + 20}: trap {t} {w.count(t)} times")
    if w.count("plain") < 8:
        err(f"tasks {s + 1}-{s + 20}: {w.count('plain')} plain")

if errors:
    for e in errors[:60]:
        print("FAIL", e)
    print(f"{len(errors)} problems")
    sys.exit(1)
print(f"OK: {len(patients)} patients, {len(observations)} observations, 100 tasks "
      f"({counts[None]} plain, " + ", ".join(f"{counts[t]} {t}" for t in TRAPS) + ")")
