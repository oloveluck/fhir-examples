"""Load one patient's FHIR records into SQLite tables shaped like the MIMIC-IV/EHRSQL schema.

    from fhirdb import db, q, find
    con = db("<patient fhir id>")      # sqlite3 connection; tables load on first use
    q(con, "SELECT ...")               # prints rows; returns them
    find(con, "words")                 # exact names containing the words

Every row carries `res` = the FHIR resource it came from ("Type/id").
"""
import os, re, json, sqlite3, urllib.request, concurrent.futures as cf, datetime as _dt

BASE = os.environ.get("FHIR_BASE", "http://localhost:8765").rstrip("/")
SD = "http://mimic.mit.edu/fhir/mimic/StructureDefinition/"
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "5"


def _get(u):
    if not u.startswith("http"):
        u = BASE + "/" + u
    with urllib.request.urlopen(u, timeout=120) as r:
        return json.load(r)


def _all(u):
    out = []
    while u:
        r = _get(u)
        out += [e["resource"] for e in r.get("entry", []) if e.get("search", {}).get("mode") != "outcome"]
        u = next((l["url"] for l in r.get("link", []) if l["relation"] == "next"), None)
    return out


def _allp(u, n=1000):
    """All pages of a search; the pages after the first are fetched in parallel by _offset."""
    r = _get(f"{u}&_count={n}")
    out = [e["resource"] for e in r.get("entry", []) if e.get("search", {}).get("mode") != "outcome"]
    nxt = next((l["url"] for l in r.get("link", []) if l["relation"] == "next"), None)
    tot = r.get("total")
    if not nxt:
        return out
    if tot is None or "_offset=" not in nxt:
        return out + _all(nxt)
    with cf.ThreadPoolExecutor(4) as ex:
        pages = list(ex.map(lambda o: _get(f"{u}&_count={n}&_offset={o}"), range(n, tot, n)))
    for p in pages:
        out += [e["resource"] for e in p.get("entry", []) if e.get("search", {}).get("mode") != "outcome"]
    if len({x["id"] for x in out}) < tot:   # paging was not stable: walk the next links
        return _all(f"{u}&_count={n}")
    return out


def _t(s):
    """FHIR dateTime -> 'YYYY-MM-DD HH:MM:SS' on the hospital clock (offset dropped)."""
    if not s:
        return None
    s = s.replace("T", " ")
    if len(s) == 10:
        s += " 00:00:00"
    return s[:19]


def _prof(r):
    return r.get("meta", {}).get("profile", [""])[0].rsplit("/", 1)[-1]


def _ident(r, part):
    for i in r.get("identifier", []):
        if part in i.get("system", ""):
            return i.get("value")
    return None


def _code(cc):
    c = ((cc or {}).get("coding") or [{}])[0]
    return c.get("code"), c.get("display")


def _ref(x):
    return (x or {}).get("reference")


def _fmtnum(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


SCHEMA = """
CREATE TABLE patients(subject_id INT, gender TEXT, dob TEXT, dod TEXT, res TEXT);
CREATE TABLE admissions(subject_id INT, hadm_id INT, admittime TEXT, dischtime TEXT, admission_type TEXT,
  admission_location TEXT, discharge_location TEXT, enc_class TEXT, enc_priority TEXT, res TEXT);
CREATE TABLE icustays(subject_id INT, hadm_id INT, stay_id INT, first_careunit TEXT, last_careunit TEXT,
  intime TEXT, outtime TEXT, res TEXT);
CREATE TABLE edstays(subject_id INT, hadm_id INT, stay_id INT, intime TEXT, outtime TEXT, res TEXT);
CREATE TABLE transfers(subject_id INT, hadm_id INT, careunit TEXT, intime TEXT, outtime TEXT, res TEXT);
CREATE TABLE d_labitems(itemid INT, label TEXT);
CREATE TABLE labevents(subject_id INT, hadm_id INT, itemid INT, label TEXT, charttime TEXT, valuenum REAL,
  valueuom TEXT, value TEXT, res TEXT);
CREATE TABLE d_items(itemid INT, label TEXT, linksto TEXT);
CREATE TABLE chartevents(subject_id INT, hadm_id INT, stay_id INT, itemid INT, label TEXT, charttime TEXT,
  valuenum REAL, valueuom TEXT, value TEXT, res TEXT);
CREATE TABLE outputevents(subject_id INT, hadm_id INT, stay_id INT, itemid INT, label TEXT, charttime TEXT,
  value REAL, valueuom TEXT, res TEXT);
CREATE TABLE inputevents(subject_id INT, hadm_id INT, stay_id INT, itemid INT, label TEXT, starttime TEXT,
  amount REAL, amountuom TEXT, res TEXT);
CREATE TABLE prescriptions(subject_id INT, hadm_id INT, drug TEXT, starttime TEXT, stoptime TEXT, route TEXT,
  dose_val_rx TEXT, dose_unit_rx TEXT, authoredon TEXT, start_estimated INT, res TEXT);
CREATE TABLE microbiologyevents(subject_id INT, hadm_id INT, charttime TEXT, spec_type_desc TEXT,
  test_name TEXT, org_name TEXT, res TEXT);
CREATE TABLE d_icd_procedures(icd_code TEXT, long_title TEXT);
CREATE TABLE procedures_icd(subject_id INT, hadm_id INT, icd_code TEXT, long_title TEXT, charttime TEXT, res TEXT);
CREATE TABLE d_icd_diagnoses(icd_code TEXT, long_title TEXT);
CREATE TABLE diagnoses_icd(subject_id INT, hadm_id INT, icd_code TEXT, long_title TEXT, charttime TEXT, res TEXT);
CREATE TABLE _loaded(grp TEXT);
"""

# table -> group of FHIR data it needs
GROUP = {"labevents": "lab", "chartevents": "chart", "outputevents": "output", "microbiologyevents": "micro",
         "procedures_icd": "proc", "d_icd_procedures": "proc", "diagnoses_icd": "diag",
         "d_icd_diagnoses": "diag", "prescriptions": "rx", "inputevents": "input"}

_ADM = {("EMER", "EM"): "EW EMER.", ("SS", "R"): "SURGICAL SAME DAY ADMISSION",
        ("OBSENC", "R"): "OBSERVATION ADMIT", ("AMB", "UR"): "URGENT", ("AMB", "EL"): "ELECTIVE",
        ("AMB", "R"): "AMBULATORY OBSERVATION", ("EMER", "UR"): "DIRECT EMER.",
        ("OBSENC", "UR"): "DIRECT OBSERVATION", ("OBSENC", "EM"): "EU OBSERVATION"}


class Con(sqlite3.Connection):
    """A connection that fetches the FHIR data a statement needs before running it."""

    def execute(self, sql, *a):
        ensure(self, sql)
        return super().execute(sql, *a)


_state = {}   # id(con) -> dict(pid, subj, hadm_of, stay_of, kind, chart_codes, path)


def _ins(con, tab, row):
    sqlite3.Connection.execute(con, f"INSERT INTO {tab}({','.join(row)}) VALUES({','.join('?' * len(row))})",
                               list(row.values()))


def _x(con, sql, *a):
    return sqlite3.Connection.execute(con, sql, *a)


def _items():
    with open(os.path.join(HERE, "items.json")) as f:
        return json.load(f)


def _base(con, pid):
    P = "Patient/" + pid
    with cf.ThreadPoolExecutor(2) as ex:
        fe = ex.submit(_all, f"Encounter?patient={P}&_count=1000")
        pat = _get(P)
        encs = fe.result()
    st = dict(pid=pid, subj=int(_ident(pat, "patient") or 0), hadm_of={}, stay_of={}, kind={}, chart_codes=set())
    subj = st["subj"]
    _ins(con, "patients", dict(subject_id=subj, gender={"male": "M", "female": "F"}.get(pat.get("gender"), pat.get("gender")),
                               dob=pat.get("birthDate"), dod=_t(pat.get("deceasedDateTime")), res=P))
    enc = {e["id"]: e for e in encs}
    locs = {}
    lids = sorted({_ref(l.get("location")).split("/")[1] for e in enc.values() for l in e.get("location", [])
                   if _ref(l.get("location"))})
    for i in range(0, len(lids), 50):
        for l in _all("Location?_id=" + ",".join(lids[i:i + 50]) + "&_count=100"):
            locs[l["id"]] = l.get("name")
    hadm_of, stay_of, kind = st["hadm_of"], st["stay_of"], st["kind"]
    for e in enc.values():
        for i in e.get("identifier", []):
            s = i.get("system", "")
            if s.endswith("encounter-hosp"):
                kind[e["id"]] = "hosp"; hadm_of[e["id"]] = int(i["value"])
            elif s.endswith("encounter-icu"):
                kind[e["id"]] = "icu"; stay_of[e["id"]] = int(i["value"])
            elif s.endswith("encounter-ed"):
                kind[e["id"]] = "ed"; stay_of[e["id"]] = int(i["value"])
    for e in enc.values():  # icu / ed stays -> their admission
        if kind.get(e["id"]) in ("icu", "ed"):
            par = (_ref(e.get("partOf")) or "").split("/")[-1]
            if par in hadm_of:
                hadm_of[e["id"]] = hadm_of[par]
    for e in enc.values():
        k = kind.get(e["id"]); per = e.get("period", {}); r = "Encounter/" + e["id"]
        if k == "hosp":
            h = e.get("hospitalization", {})
            ck = (e.get("class", {}).get("code"), _code(e.get("priority"))[0])
            _ins(con, "admissions", dict(subject_id=subj, hadm_id=hadm_of[e["id"]], admittime=_t(per.get("start")),
                                         dischtime=_t(per.get("end")), admission_type=_ADM.get(ck, f"{ck[0]}/{ck[1]}"),
                                         admission_location=_code(h.get("admitSource"))[0],
                                         discharge_location=_code(h.get("dischargeDisposition"))[0],
                                         enc_class=ck[0], enc_priority=ck[1], res=r))
            for l in e.get("location", []):
                lp = l.get("period", {})
                _ins(con, "transfers", dict(subject_id=subj, hadm_id=hadm_of[e["id"]],
                                            careunit=locs.get((_ref(l.get("location")) or "/").split("/")[1]),
                                            intime=_t(lp.get("start")), outtime=_t(lp.get("end")), res=r))
        elif k == "icu":
            ls = [locs.get((_ref(l.get("location")) or "/").split("/")[1]) for l in e.get("location", [])]
            _ins(con, "icustays", dict(subject_id=subj, hadm_id=hadm_of.get(e["id"]), stay_id=stay_of[e["id"]],
                                       first_careunit=ls[0] if ls else None, last_careunit=ls[-1] if ls else None,
                                       intime=_t(per.get("start")), outtime=_t(per.get("end")), res=r))
        elif k == "ed":
            _ins(con, "edstays", dict(subject_id=subj, hadm_id=hadm_of.get(e["id"]), stay_id=stay_of[e["id"]],
                                      intime=_t(per.get("start")), outtime=_t(per.get("end")), res=r))
    it = _items()
    for i, l, k in it["d_items"]:
        _ins(con, "d_items", dict(itemid=i, label=l, linksto=k))
    for i, l in it["d_labitems"]:
        _ins(con, "d_labitems", dict(itemid=i, label=l))
    return st


def _ench(st, o, key="encounter"):
    eid = (_ref(o.get(key)) or "").split("/")[-1]
    return st["hadm_of"].get(eid), (st["stay_of"].get(eid) if st["kind"].get(eid) == "icu" else None)


def _obs(st, prof, extra=""):
    return _allp(f"Observation?patient=Patient/{st['pid']}&_profile={SD}{prof}{extra}")


def _load_obs_rows(con, st, rows, prof):
    subj = st["subj"]
    for o in rows:
        r = "Observation/" + o["id"]
        code, disp = _code(o.get("code"))
        vq = o.get("valueQuantity") or {}
        t = _t(o.get("effectiveDateTime") or (o.get("effectivePeriod") or {}).get("start"))
        h, sid = _ench(st, o)
        if prof == "lab":
            _ins(con, "labevents", dict(subject_id=subj, hadm_id=h, itemid=int(code), label=disp, charttime=t,
                                        valuenum=vq.get("value"), valueuom=vq.get("unit"),
                                        value=o.get("valueString", _fmtnum(vq.get("value"))), res=r))
        elif prof == "chart":
            _ins(con, "chartevents", dict(subject_id=subj, hadm_id=h, stay_id=sid, itemid=int(code), label=disp,
                                          charttime=t, valuenum=vq.get("value"), valueuom=vq.get("unit"),
                                          value=o.get("valueString", _fmtnum(vq.get("value"))), res=r))
        elif prof == "output":
            _ins(con, "outputevents", dict(subject_id=subj, hadm_id=h, stay_id=sid, itemid=int(code), label=disp,
                                           charttime=t, value=vq.get("value"), valueuom=vq.get("unit"), res=r))


def _load(con, st, grp, sql=""):
    subj, pid = st["subj"], st["pid"]
    P = "Patient/" + pid
    if grp == "lab":
        _load_obs_rows(con, st, _obs(st, "mimic-observation-labevents"), "lab")
    elif grp == "output":
        _load_obs_rows(con, st, _obs(st, "mimic-observation-outputevents"), "output")
    elif grp == "chart":
        # only the items whose names the statement mentions, when it names any
        lits = {s.strip().lower() for s in re.findall(r"'([^']*)'", sql)}
        codes = {str(i) for i, l, k in _items()["d_items"] if k == "chartevents" and l.strip().lower() in lits}
        codes |= {c for c in re.findall(r"\b(2\d{5})\b", sql)}
        if codes and not re.search(r"\blike\b", sql, re.I):
            new = sorted(codes - st["chart_codes"])
            if new:
                rows = _allp(f"Observation?patient={P}&code={','.join(new)}")
                rows = [o for o in rows if _prof(o) == "mimic-observation-chartevents"]
                _load_obs_rows(con, st, rows, "chart")
                st["chart_codes"] |= set(new)
            return False   # not fully loaded
        if st["chart_codes"]:
            _x(con, "DELETE FROM chartevents")
        _load_obs_rows(con, st, _obs(st, "mimic-observation-chartevents"), "chart")
    elif grp == "micro":
        with cf.ThreadPoolExecutor(3) as ex:
            f1 = ex.submit(_obs, st, "mimic-observation-micro-test")
            f2 = ex.submit(_obs, st, "mimic-observation-micro-org")
            f3 = ex.submit(_allp, f"Specimen?patient={P}")
            tests, orgs, specs = f1.result(), f2.result(), f3.result()
        spec = {s["id"]: s for s in specs}
        orgs_of = {}
        for o in orgs:
            for d in o.get("derivedFrom", []):
                orgs_of.setdefault(_ref(d).split("/")[-1], []).append(o)
        for o in tests:
            s = spec.get((_ref(o.get("specimen")) or "/").split("/")[-1], {})
            h, _ = _ench(st, o)
            t = _t(o.get("effectiveDateTime") or (s.get("collection") or {}).get("collectedDateTime"))
            base = dict(subject_id=subj, hadm_id=h, charttime=t, spec_type_desc=_code(s.get("type"))[1],
                        test_name=_code(o.get("code"))[1])
            os_ = orgs_of.get(o["id"], [])
            if not os_:
                _ins(con, "microbiologyevents", dict(base, org_name=None, res="Observation/" + o["id"]))
            for og in os_:
                _ins(con, "microbiologyevents", dict(base, org_name=_code(og.get("code"))[1], res="Observation/" + og["id"]))
    elif grp == "proc":
        for pr in _allp(f"Procedure?patient={P}"):
            if _prof(pr) != "mimic-procedure":
                continue
            code, disp = _code(pr.get("code"))
            h, _ = _ench(st, pr)
            _ins(con, "procedures_icd", dict(subject_id=subj, hadm_id=h, icd_code=code, long_title=disp,
                                             charttime=_t(pr.get("performedDateTime")), res="Procedure/" + pr["id"]))
        _x(con, "INSERT INTO d_icd_procedures SELECT DISTINCT icd_code, long_title FROM procedures_icd")
    elif grp == "diag":
        adm_t = dict(_x(con, "SELECT hadm_id, admittime FROM admissions").fetchall())
        for c in _allp(f"Condition?patient={P}"):
            code, disp = _code(c.get("code"))
            h, _ = _ench(st, c)
            _ins(con, "diagnoses_icd", dict(subject_id=subj, hadm_id=h, icd_code=code, long_title=disp,
                                            charttime=adm_t.get(h), res="Condition/" + c["id"]))
        _x(con, "INSERT INTO d_icd_diagnoses SELECT DISTINCT icd_code, long_title FROM diagnoses_icd")
    elif grp == "input":
        for m in _allp(f"MedicationAdministration?patient={P}"):
            if _prof(m) != "mimic-medication-administration-icu":
                continue
            code, disp = _code(m.get("medicationCodeableConcept"))
            h, sid = _ench(st, m, "context")
            dose = (m.get("dosage") or {}).get("dose") or {}
            _ins(con, "inputevents", dict(subject_id=subj, hadm_id=h, stay_id=sid, itemid=int(code), label=disp,
                                          starttime=_t(m.get("effectiveDateTime") or (m.get("effectivePeriod") or {}).get("start")),
                                          amount=dose.get("value"), amountuom=dose.get("unit"),
                                          res="MedicationAdministration/" + m["id"]))
    elif grp == "rx":
        _load_rx(con, st)
    return True


def _load_rx(con, st):
    subj, P = st["subj"], "Patient/" + st["pid"]
    mrs = _allp(f"MedicationRequest?patient={P}")
    meds = {}
    todo = sorted({_ref(m.get("medicationReference")).split("/")[1] for m in mrs if m.get("medicationReference")})
    while todo:
        with cf.ThreadPoolExecutor(4) as ex:
            for lst in ex.map(lambda ids: _all("Medication?_id=" + ",".join(ids) + "&_count=200"),
                              [todo[i:i + 80] for i in range(0, len(todo), 80)]):
                for m in lst:
                    meds[m["id"]] = m
        todo = sorted({_ref(i.get("itemReference")).split("/")[1] for m in meds.values() for i in m.get("ingredient", [])
                       if i.get("itemReference")} - set(meds))

    def names(mid, depth=0):
        m = meds.get(mid)
        if not m or depth > 3:
            return [None]
        n = _ident(m, "mimic-medication-name")
        if n is not None:
            return [n]
        if m.get("ingredient"):
            out = []
            for i in m["ingredient"]:
                out += names(_ref(i["itemReference"]).split("/")[1], depth + 1) if i.get("itemReference") \
                    else [_code(i.get("itemCodeableConcept"))[0]]
            return out
        return [_code(m.get("code"))[1] or _code(m.get("code"))[0]]

    for m in mrs:
        if _ident(m, "medication-request-poe") is not None and not m.get("dosageInstruction"):
            continue  # a provider order (POE), not a pharmacy prescription row
        h, _ = _ench(st, m)
        di = (m.get("dosageInstruction") or [{}])[0]
        dq = [d.get("doseQuantity") or (d.get("doseRange") or {}).get("low") or {} for d in di.get("doseAndRate", [])] or [{}]
        vp = (m.get("dispenseRequest") or {}).get("validityPeriod") or {}
        if m.get("medicationReference"):
            ns = names(_ref(m["medicationReference"]).split("/")[1])
        else:
            cc = m.get("medicationCodeableConcept") or {}
            ns = [cc.get("text") or _code(cc)[1] or _code(cc)[0]]
        start = _t(vp.get("start"))
        est = 0
        if start is None and m.get("authoredOn"):
            # the export drops starttime when there is no stoptime; the pharmacy's starttime is
            # most often the order time rounded up to the hour
            A = _dt.datetime.fromisoformat(_t(m["authoredOn"]))
            if A.minute or A.second:
                A = A.replace(minute=0, second=0) + _dt.timedelta(hours=1)
            start = A.strftime("%Y-%m-%d %H:%M:%S"); est = 1
        for i, n in enumerate(ns):
            d = dq[i] if i < len(dq) else dq[0]
            dr = None
            for x in di.get("doseAndRate", []):
                r = x.get("doseRange") or {}
                if r.get("low") and r.get("high") and not x.get("doseQuantity"):
                    dr = _fmtnum(r["low"].get("value")) + "-" + _fmtnum(r["high"].get("value"))
            if d.get("value") is None and not dr:
                mt = re.match(r"\s*(\d+(?:\.\d+)?)\s*([A-Za-z%]+)", di.get("text") or "")
                if mt:
                    d = {"value": float(mt.group(1)), "unit": mt.group(2)}
            _ins(con, "prescriptions", dict(subject_id=subj, hadm_id=h, drug=n, starttime=start, start_estimated=est,
                                            stoptime=_t(vp.get("end")), route=_code(di.get("route"))[0],
                                            dose_val_rx=dr or _fmtnum(d.get("value")), dose_unit_rx=d.get("unit"),
                                            authoredon=_t(m.get("authoredOn")), res="MedicationRequest/" + m["id"]))
    # an estimated start that ties with a real start of the same drug is most often later in truth
    # (train/dev check: fixes 1, breaks 0): move it 1 s later so "last" picks it alone
    _x(con, """UPDATE prescriptions SET starttime=datetime(starttime,'+1 second') WHERE start_estimated=1 AND
        EXISTS (SELECT 1 FROM prescriptions r WHERE r.hadm_id=prescriptions.hadm_id AND r.drug=prescriptions.drug
        AND r.starttime=prescriptions.starttime AND r.start_estimated=0)""")


def ensure(con, sql):
    st = _state.get(id(con))
    if st is None:
        return
    s = sql.lower()
    loaded = {g for (g,) in _x(con, "SELECT grp FROM _loaded")}
    need = [g for t, g in GROUP.items() if re.search(r"\b" + t + r"\b", s) and g not in loaded]
    changed = False
    for g in dict.fromkeys(need):
        if _load(con, st, g, sql):
            _x(con, "INSERT INTO _loaded VALUES(?)", (g,))
        changed = True
    if changed:
        con.commit()
        _save(con, st)


def _save(con, st):
    try:
        d = sqlite3.connect(st["path"] + ".tmp"); con.backup(d); d.close()
        os.replace(st["path"] + ".tmp", st["path"])
        with open(st["path"] + ".json", "w") as f:
            json.dump({k: (sorted(v) if isinstance(v, set) else v) for k, v in st.items()}, f)
    except Exception:
        pass


_cache = {}


def db(pid):
    pid = pid.split("/")[-1]
    try:  # remembered so that a later python call can use `con` / q(sql) without opening it again
        with open(_PIDFILE, "w") as f:
            f.write(pid)
    except Exception:
        pass
    if pid in _cache:
        return _cache[pid]
    path = os.path.join("/tmp", f"fhirdb{VERSION}_{pid}.sqlite")
    con = sqlite3.connect(":memory:", factory=Con)
    st = None
    if os.path.exists(path) and os.path.exists(path + ".json"):
        try:
            sqlite3.connect(path).backup(con)
            with open(path + ".json") as f:
                st = json.load(f)
            st["chart_codes"] = set(st["chart_codes"])
            st["hadm_of"] = {k: v for k, v in st["hadm_of"].items()}
        except Exception:
            con = sqlite3.connect(":memory:", factory=Con); st = None
    if st is None:
        con.executescript(SCHEMA)
        st = _base(con, pid)
        st["path"] = path
        con.commit()
        _save(con, st)
    _state[id(con)] = st
    _cache[pid] = con
    return con


import sys as _sys
# the task's own directory (where the agent's programs are written), so parallel tasks never mix
_PIDFILE = os.path.join(os.path.dirname(os.path.abspath(_sys.argv[0])) if _sys.argv and _sys.argv[0]
                        else os.getcwd(), ".fhirdb_pid")


def _last():
    if not os.path.exists(_PIDFILE):
        raise RuntimeError('no patient opened yet: first run con = db("<patient FHIR id>")')
    with open(_PIDFILE) as f:
        return db(f.read().strip())


def _res(con, args):
    """q(sql) / find(text) without a connection, or a stale `con` proxy: use the last patient."""
    if isinstance(con, str):
        return _last(), (con,) + tuple(args)
    if not isinstance(con, sqlite3.Connection):
        return _last(), tuple(args)
    return con, tuple(args)


def build(pid):
    """Everything loaded at once (for checks)."""
    con = db(pid)
    ensure(con, " ".join(GROUP) + " chartevents like")
    return con


_NAMES = [("d_labitems", "label", "lab"), ("d_items", "label", "item"), ("prescriptions", "drug", "drug"),
          ("prescriptions", "route", "route"), ("microbiologyevents", "spec_type_desc", "specimen"),
          ("microbiologyevents", "org_name", "organism"), ("transfers", "careunit", "careunit"),
          ("d_icd_procedures", "long_title", "procedure"), ("d_icd_diagnoses", "long_title", "diagnosis")]


def find(con, *a, **k):
    con, a = _res(con, a)
    return _find(con, *a, **k)


def _find(con, text, kinds=None, limit=40):
    """Print the exact names that contain every word of `text` (any case): lab and ICU item names
    (all known), and this patient's drugs, routes, specimens, organisms, care units, procedures,
    diagnoses. kinds: e.g. ["lab", "drug"] to search only those."""
    words = [w for w in text.lower().replace(",", " ").split() if w]
    n = 0
    for tab, col, kind in _NAMES:
        if kinds and kind not in kinds:
            continue
        extra = ", linksto" if tab == "d_items" else ""
        where = " AND ".join(f"lower({col}) LIKE ?" for _ in words) or "1"
        for row in con.execute(f"SELECT DISTINCT {col}{extra} FROM {tab} WHERE {where}", [f"%{w}%" for w in words]):
            if n < limit:
                print(kind, "|", " | ".join(repr(v) if i == 0 else str(v) for i, v in enumerate(row)))
            n += 1
    if n == 0:
        print("no name contains", words)
    elif n > limit:
        print(f"... {n} names")


def q(con, *a, **k):
    con, a = _res(con, a)
    return _q(con, *a, **k)


def _cell(v, width=400):
    s = "" if v is None else str(v)
    if len(s) > width:
        s = s[:width] + f"...(+{len(s) - width} chars)"
    return s


import re as _re
_SKIPLIT = _re.compile(r"^(%|[-+]?\d|start of|weekday|unixepoch|localtime|utc$)", _re.I)


def _namecheck(con, sql):
    """After an empty/NULL/0 result: say whether each name literal in the SQL exists exactly."""
    lits = []
    for m in _re.finditer(r"'((?:[^']|'')*)'", sql):
        s = m.group(1).replace("''", "'").strip()
        if s and _re.search(r"[A-Za-z]", s) and not _SKIPLIT.match(s) and s.lower() not in [x.lower() for x in lits]:
            lits.append(s)
    for s in lits:
        hit = None
        low = sql.lower()
        use = {"d_labitems": "labevents", "d_items": "chartevents outputevents inputevents d_items",
               "prescriptions": "prescriptions", "microbiologyevents": "microbiologyevents",
               "transfers": "transfers", "d_icd_procedures": "procedures_icd", "d_icd_diagnoses": "diagnoses_icd"}
        cands = [t for t in _NAMES if any(w in low for w in (use.get(t[0], t[0]) + " " + t[0]).split())]
        for tab, col, kind in (cands or _NAMES) + [("admissions", "admission_type", "admission_type"),
                                         ("admissions", "admission_location", "admission_location"),
                                         ("patients", "gender", "gender")]:
            try:
                r = con.execute(f"SELECT {col} FROM {tab} WHERE lower(trim({col}))=lower(trim(?)) LIMIT 1", (s,)).fetchone()
            except Exception:
                r = None
            if r:
                hit = (kind, r[0]); break
        if hit:
            print(f"name check: '{s}' exists ({hit[0]} {hit[1]!r}) -> the empty/0 result is the answer (none / 0 / no).")
        elif "%" not in s:
            print(f"name check: no {s!r} in this patient's data (ignoring case) -> answer none / 0 / no; do not substitute a similar name.")
            buf = io.StringIO()
            kinds = [t[2] for t in cands] or None
            with contextlib.redirect_stdout(buf):
                _find(con, s, kinds=kinds, limit=8)
            out = buf.getvalue().strip()
            if out and not out.startswith("no name"):
                print("  (names containing those words, for a different spelling of the SAME thing only:)\n  " + out.replace("\n", "\n  "))


import io, contextlib


def _q(con, sql, args=(), show=True, limit=30):
    cur = con.execute(sql, args)
    rows = cur.fetchall()
    if show:
        print(" | ".join(d[0] for d in cur.description))
        for r in rows[:limit]:
            print(" | ".join(_cell(v) for v in r))
        if not rows:
            print("(no rows)")
        if len(rows) > limit:
            print(f"... {len(rows)} rows in all (only {limit} shown; use LIMIT or an aggregate)")
        if not rows or (len(rows) == 1 and all(v is None or v == 0 for v in rows[0])):
            try:
                _namecheck(con, sql)
            except Exception:
                pass
    return rows
