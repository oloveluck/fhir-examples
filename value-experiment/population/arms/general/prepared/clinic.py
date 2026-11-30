"""Helpers that apply the clinic's conventions. See the prompt for the API."""
import os, json, urllib.request, urllib.error
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

BASE = os.environ.get('FHIR_BASE', '').rstrip('/')
AZ = timezone(timedelta(hours=-7))
VOID = {'entered-in-error', 'cancelled'}

M = {  # name: (codes, {unit: factor or function to our unit})
 'hba1c': ({'4548-4', '17856-6', '4549-2'}, {'mmol/mol': lambda v: 0.09148 * v + 2.152}),
 'fasting glucose': ({'1558-6', '14771-0'}, {'mmol/l': 18.0}),
 'creatinine': ({'2160-0', '38483-4'}, {'umol/l': 1 / 88.4, 'µmol/l': 1 / 88.4, 'μmol/l': 1 / 88.4}),
 'egfr': ({'62238-1', '98979-8', '33914-3'}, {}),
 'uacr': ({'9318-7', '14959-1'}, {'mg/mmol': 8.84}),
 'ldl': ({'13457-7', '18262-6', '2089-1'}, {'mmol/l': 38.67}),
 'total cholesterol': ({'2093-3', '14647-2'}, {'mmol/l': 38.67}),
 'hdl': ({'2085-9', '14646-4'}, {'mmol/l': 38.67}),
 'triglycerides': ({'2571-8', '14927-8'}, {'mmol/l': 88.57}),
 'potassium': ({'2823-3', '6298-4'}, {}),
 'haemoglobin': ({'718-7', '20509-6'}, {'g/l': 0.1}),
 'weight': ({'29463-7', '3141-9'}, {'lb': 0.45359237, '[lb_av]': 0.45359237, 'lbs': 0.45359237, 'pound': 0.45359237, 'pounds': 0.45359237}),
 'bmi': ({'39156-5'}, {}),
 'heart rate': ({'8867-4'}, {}),
 'bp': ({'85354-9', '55284-4'}, {}),
}
OUR = {'hba1c': '%', 'fasting glucose': 'mg/dl', 'creatinine': 'mg/dl', 'egfr': 'ml/min', 'uacr': 'mg/g',
       'ldl': 'mg/dl', 'total cholesterol': 'mg/dl', 'hdl': 'mg/dl', 'triglycerides': 'mg/dl', 'potassium': 'mmol/l',
       'haemoglobin': 'g/dl', 'weight': 'kg', 'bmi': 'kg/m', 'heart rate': '', 'bp': 'mm'}
_warned = set()
ALIAS = {'hemoglobin': 'haemoglobin', 'fasting blood glucose': 'fasting glucose', 'serum creatinine': 'creatinine',
         'albumin/creatinine': 'uacr', 'acr': 'uacr', 'blood pressure': 'bp',
         'ldl cholesterol': 'ldl', 'hdl cholesterol': 'hdl', 'a1c': 'hba1c', 'hr': 'heart rate',
         'systolic': 'bp', 'diastolic': 'bp', 'egfr': 'egfr', 'glucose': 'fasting glucose',
         'fasting plasma glucose': 'fasting glucose', 'fpg': 'fasting glucose', 'cholesterol': 'total cholesterol',
         'tc': 'total cholesterol', 'urine albumin/creatinine ratio': 'uacr', 'albumin/creatinine ratio': 'uacr',
         'urine acr': 'uacr', 'body weight': 'weight', 'body mass index': 'bmi', 'pulse': 'heart rate',
         'blood pressure reading': 'bp', 'hb': 'haemoglobin', 'hgb': 'haemoglobin', 'tg': 'triglycerides',
         'k': 'potassium', 'scr': 'creatinine', 'glycated haemoglobin': 'hba1c',
         'systolic pressure': 'bp', 'diastolic pressure': 'bp', 'systolic blood pressure': 'bp',
         'diastolic blood pressure': 'bp', 'ldl-c': 'ldl', 'hdl-c': 'hdl', 'triglyceride': 'triglycerides'}
SYS, DIA = '8480-6', '8462-4'

_cache = {}


def fetch(path):
    """All resources of a search, following next links. A 404 (type not loaded) gives []."""
    if path in _cache:
        return _cache[path]
    out, url = [], (path if path.startswith('http') else BASE + '/' + path)
    while url:
        try:
            b = json.load(urllib.request.urlopen(url))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                break
            raise
        if b.get('resourceType') != 'Bundle':
            out.append(b); break
        out += [e['resource'] for e in b.get('entry', []) if 'resource' in e]
        url = next((l['url'] for l in b.get('link', []) if l.get('relation') == 'next'), None)
    _cache[path] = out
    return out


def all_of(rtype):
    return fetch(rtype + '?_count=1000')


def patients():
    """Every patient id (every one needs an answer)."""
    return [p['id'] for p in all_of('Patient')]


def pid(r):
    s = r.get('subject') or r.get('patient') or {}
    return (s.get('reference') or '').rstrip('/').split('/')[-1]


def when(s):
    """FHIR date/dateTime string -> aware datetime in Arizona time (None if missing)."""
    if not s:
        return None
    s = s.strip()
    if len(s) <= 10:  # date only: that day
        y, m, d = (s.split('-') + ['1', '1'])[:3]
        return datetime(int(y), int(m), int(d), tzinfo=AZ)
    t = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if t.tzinfo is None:
        t = t.replace(tzinfo=AZ)
    return t.astimezone(AZ)


def D(s):
    """'2025-06-30' -> date"""
    return date.fromisoformat(s) if isinstance(s, str) else s


def codes_of(cc):
    return {c.get('code') for c in (cc or {}).get('coding', [])}


class Rec:
    def __init__(self, **k):
        self.__dict__.update(k)

    def __repr__(self):
        return 'Rec(%s)' % ', '.join('%s=%r' % (k, v) for k, v in self.__dict__.items() if k != 'raw')


def _qty(q, conv, name):
    if not q or q.get('value') is None:
        return None
    v = float(q['value'])
    for u in (q.get('code'), q.get('unit')):
        if u is None:
            continue
        f = conv.get(u.strip().lower())
        if f is not None:
            return f(v) if callable(f) else v * f
    u = (q.get('code') or q.get('unit') or '').strip().lower()
    if name in OUR and not u.startswith(OUR[name]) and (name, u) not in _warned:
        _warned.add((name, u))
        print('WARNING: %s unit %r not converted; check it' % (name, u))
    return v


def _sorted(rs):
    rs.sort(key=lambda r: (r.t, r.issued or r.t))
    return rs


def results(name, codes=None):
    """{patient id: [Rec]} of one measurement, oldest first, void ones dropped, values in our unit.
    Rec: t (Arizona datetime taken), day (date), value (float in our unit or None), issued, status, id,
    sys/dia (for 'bp'), raw. name is a key of M (or alias); codes overrides the LOINC set."""
    n = ' '.join(name.lower().replace('_', ' ').split())
    for suf in (' results', ' result', ' measurements', ' measurement', ' readings', ' reading'):
        if n.endswith(suf) and n[:-len(suf)] in set(M) | set(ALIAS):
            n = n[:-len(suf)]
    key = ALIAS.get(n, n)
    if key not in M and not codes:
        raise KeyError('unknown measurement %r; names: %s (or pass codes=)' % (name, ', '.join(M)))
    cs, conv = M[key] if key in M else (set(), {})
    conv = {k.lower(): v for k, v in conv.items()}
    cs = set(codes) if codes else cs
    out = {p: [] for p in patients()}
    for o in all_of('Observation'):
        if o.get('status') in VOID or not (codes_of(o.get('code')) & cs):
            continue
        ep = o.get('effectivePeriod') or {}
        t = when(o.get('effectiveDateTime') or o.get('effectiveInstant') or ep.get('start') or ep.get('end'))
        if t is None:
            continue
        r = Rec(t=t, day=t.date(), value=_qty(o.get('valueQuantity'), conv, key),
                issued=when(o.get('issued')), status=o.get('status'), id=o['id'], raw=o)
        if key == 'bp':
            r.sys = r.dia = None
            for c in o.get('component', []):
                cc = codes_of(c.get('code'))
                v = _qty(c.get('valueQuantity'), {}, key)
                if SYS in cc: r.sys = v
                if DIA in cc: r.dia = v
            if r.value is None:
                r.value = r.dia if n.startswith('diastolic') else r.sys
        out.setdefault(pid(o), []).append(r)
    for p in out:
        _sorted(out[p])
    return out


def within(rs, start=None, end=None):
    """Records whose Arizona day is in [start, end] (dates or 'YYYY-MM-DD', both inclusive, None = open)."""
    s, e = D(start), D(end)
    return [r for r in rs if (s is None or r.day >= s) and (e is None or r.day <= e)]


def latest(rs, start=None, end=None):
    """Most recent record in the period (taken last; same moment -> reported later). None if none."""
    rs = within(rs, start, end)
    return max(rs, key=lambda r: (r.t, r.issued or r.t)) if rs else None


def earliest(rs, start=None, end=None):
    rs = within(rs, start, end)
    return min(rs, key=lambda r: (r.t, r.issued or r.t)) if rs else None


def prescriptions(codes):
    """{patient id: [Rec]} of MedicationRequests carrying any of codes (e.g. RxNorm), written (authoredOn),
    void/draft dropped; completed/stopped kept. Rec: t, day, status, id, raw."""
    codes = {str(c) for c in codes}
    meds = {m['id']: m for m in all_of('Medication')}
    out = {p: [] for p in patients()}
    for m in all_of('MedicationRequest'):
        if m.get('status') in VOID | {'draft'}:
            continue
        cc = codes_of(m.get('medicationCodeableConcept'))
        ref = (m.get('medicationReference') or {}).get('reference')
        if ref:
            cc |= codes_of(meds.get(ref.split('/')[-1], {}).get('code'))
        if not cc & codes:
            continue
        t = when(m.get('authoredOn'))
        if t is None:
            continue
        out.setdefault(pid(m), []).append(Rec(t=t, day=t.date(), status=m.get('status'), id=m['id'], issued=None, raw=m))
    for p in out:
        _sorted(out[p])
    return out


def diagnoses(codes):
    """{patient id: [Rec]} of confirmed Conditions carrying any of codes (SNOMED/ICD-10 ...), at recordedDate."""
    codes = {str(c) for c in codes}
    out = {p: [] for p in patients()}
    for c in all_of('Condition'):
        vs = codes_of(c.get('verificationStatus'))
        if 'confirmed' not in vs or not codes_of(c.get('code')) & codes:
            continue
        t = when(c.get('recordedDate') or c.get('onsetDateTime'))
        if t is None:
            continue
        out.setdefault(pid(c), []).append(Rec(t=t, day=t.date(), status=codes_of(c.get('clinicalStatus')), id=c['id'], issued=None, raw=c))
    for p in out:
        _sorted(out[p])
    return out


TOOK_PLACE = {'finished', 'in-progress', 'arrived', 'triaged', 'onleave'}


def visits(types=None):
    """{patient id: [Rec]} of Encounters that took place (any class: in person, phone, video), at period start.
    types: optional set of codes to match in Encounter.type / class / serviceType."""
    out = {p: [] for p in patients()}
    for e in all_of('Encounter'):
        if e.get('status') not in TOOK_PLACE:
            continue
        if types:
            cc = set()
            for t in e.get('type', []): cc |= codes_of(t)
            cc |= codes_of(e.get('serviceType'))
            cl = e.get('class')
            for x in (cl if isinstance(cl, list) else [cl]):
                if isinstance(x, dict): cc |= ({x.get('code')} | codes_of(x))
            if not cc & {str(t) for t in types}:
                continue
        t = when((e.get('period') or {}).get('start') or (e.get('actualPeriod') or {}).get('start'))
        if t is None:
            continue
        out.setdefault(pid(e), []).append(Rec(t=t, day=t.date(), status=e.get('status'), id=e['id'], issued=None, raw=e))
    for p in out:
        _sorted(out[p])
    return out


def rnd(x, nd=0):
    """Round half up; nd=0 gives an int. None stays None."""
    if x is None:
        return None
    q = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    return int(q) if nd == 0 else float(q)


def save(ans, file='answers.json'):
    """Write {patient id: answer} for every patient (missing ones get None) and print a short summary."""
    ps = patients()
    full = {p: ans.get(p) for p in ps}
    json.dump(full, open(file, 'w'))
    from collections import Counter
    vals = Counter(type(v).__name__ for v in full.values())
    print('wrote', file, len(full), 'patients', dict(vals), 'sample', list(full.items())[:3])
    return file
