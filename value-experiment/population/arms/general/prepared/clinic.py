"""Helpers for clinic questions over the FHIR server. Implements the clinic conventions:
Arizona time (UTC-7, no DST), void statuses ignored, any-coding match, unit conversion,
period start, most recent = last taken then last issued."""
import os, json, urllib.request, urllib.error, re
from datetime import datetime, date, timedelta, timezone

AZ = timezone(timedelta(hours=-7))
BASE = os.environ.get('FHIR_BASE', '').rstrip('/')
VOID = {'entered-in-error', 'cancelled'}

# measurement -> (LOINC codes, {normalised unit: factor-or-function to our unit})
_mmol_chol = {'mmol/l': 38.67}
M = {
    'hba1c': ({'4548-4', '17856-6', '4549-2'}, {'%': 1, 'mmol/mol': lambda v: 0.09148 * v + 2.152}),
    'fasting glucose': ({'1558-6', '14771-0'}, {'mg/dl': 1, 'mmol/l': 18.0}),
    'creatinine': ({'2160-0', '38483-4'}, {'mg/dl': 1, 'umol/l': 1 / 88.4}),
    'egfr': ({'62238-1', '98979-8', '33914-3'}, {'*': 1}),
    'uacr': ({'9318-7', '14959-1'}, {'mg/g': 1, 'mg/mmol': 8.84}),
    'ldl': ({'13457-7', '18262-6', '2089-1'}, {'mg/dl': 1, **_mmol_chol}),
    'total cholesterol': ({'2093-3', '14647-2'}, {'mg/dl': 1, **_mmol_chol}),
    'hdl': ({'2085-9', '14646-4'}, {'mg/dl': 1, **_mmol_chol}),
    'triglycerides': ({'2571-8', '14927-8'}, {'mg/dl': 1, 'mmol/l': 88.57}),
    'potassium': ({'2823-3', '6298-4'}, {'*': 1}),
    'haemoglobin': ({'718-7', '20509-6'}, {'g/dl': 1, 'g/l': 0.1}),
    'weight': ({'29463-7', '3141-9'}, {'kg': 1, 'lb': 0.45359237, '[lb_av]': 0.45359237, 'lbs': 0.45359237,
                                        'g': 0.001}),
    'bmi': ({'39156-5'}, {'*': 1}),
    'heart rate': ({'8867-4'}, {'*': 1}),
    'bp': ({'85354-9', '55284-4'}, {'*': 1}),
}
ALIAS = {'a1c': 'hba1c', 'glucose': 'fasting glucose', 'serum creatinine': 'creatinine', 'ldl cholesterol': 'ldl',
         'hdl cholesterol': 'hdl', 'cholesterol': 'total cholesterol', 'urine albumin/creatinine ratio': 'uacr',
         'hemoglobin': 'haemoglobin', 'blood pressure': 'bp', 'tg': 'triglycerides', 'k': 'potassium'}
SYS, DIA = '8480-6', '8462-4'
WARN = []


def _get(url):
    try:
        return json.load(urllib.request.urlopen(url if url.startswith('http') else BASE + '/' + url))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise


def fetch(rtype, query=''):
    """All resources of a type (follows next links). 404 (type absent) -> []."""
    url = f"{rtype}?_count=1000" + ('&' + query if query else '')
    out = []
    while url:
        b = _get(url)
        out += [e['resource'] for e in b.get('entry', []) if e.get('resource', {}).get('resourceType') == rtype]
        url = next((l['url'] for l in b.get('link', []) if l.get('relation') == 'next'), None)
    return out


def patients():
    """List of all patient ids (every one must get an answer)."""
    return [p['id'] for p in fetch('Patient')]


def parse_time(s):
    """FHIR date/dateTime/instant -> aware datetime in Arizona time. Date-only / no offset = Arizona local."""
    if not s:
        return None
    s = s.strip()
    if re.fullmatch(r'\d{4}', s): s += '-01-01'
    if re.fullmatch(r'\d{4}-\d{2}', s): s += '-01'
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if d.tzinfo is None:
        d = d.replace(tzinfo=AZ)
    return d.astimezone(AZ)


def D(s):
    """'2025-06-30' -> date"""
    return s if isinstance(s, date) else date.fromisoformat(s)


def _codes(cc):
    return {c.get('code') for c in (cc or {}).get('coding', [])}


def _pid(r):
    ref = (r.get('subject') or r.get('patient') or {}).get('reference', '')
    return ref.split('/')[-1]


class Rec:
    """One record. t = Arizona datetime, day = Arizona date, value = in our unit (None if no value),
    sys/dia for BP readings, issued = Arizona datetime (tie-break), r = raw resource."""
    def __init__(self, r, t, value=None, issued=None, sys=None, dia=None):
        self.r, self.t, self.value, self.issued, self.sys, self.dia = r, t, value, issued, sys, dia
        self.day = t.date() if t else None
        self.id = r.get('id')

    def key(self):
        mn = datetime.min.replace(tzinfo=AZ)
        return (self.t or mn, self.issued or mn)

    def __repr__(self):
        return f"Rec({self.day} {self.t and self.t.time()} v={self.value} sys={self.sys} dia={self.dia} {self.r.get('status')})"


def _norm_unit(q):
    out = set()
    for k in ('code', 'unit'):
        u = (q.get(k) or '').strip().lower().replace('µ', 'u').replace('μ', 'u').replace(' ', '')
        if u: out.add(u)
    return out


def _convert(name, q):
    v = q.get('value')
    if v is None:
        return None
    table = M[name][1]
    if '*' in table:
        return v
    units = _norm_unit(q)
    for u in units:
        if u in table:
            f = table[u]
            return f(v) if callable(f) else v * f
    if not units:
        WARN.append(f"{name}: no unit on value {v}, taken as our unit")
        return v
    WARN.append(f"{name}: unknown unit {units} value {v}")
    return None


def _eff(r):
    return r.get('effectiveDateTime') or (r.get('effectivePeriod') or {}).get('start') or r.get('effectiveInstant')


def _comp(r, code):
    for c in r.get('component', []):
        if code in _codes(c.get('code')):
            vq = c.get('valueQuantity') or {}
            return vq.get('value')
    return None


_OBS = None


def observations(name, codes=None):
    """{patient id: [Rec, ...]} of non-void results of a measurement (name from M, e.g. 'hba1c', 'ldl', 'bp',
    'weight', 'creatinine', 'egfr', 'uacr', 'fasting glucose', 'total cholesterol'...).
    Matches any coding on the record. Values converted to our unit. Pass codes= for an unlisted measurement."""
    global _OBS
    name = ALIAS.get(name.lower(), name.lower())
    if codes is None:
        if name not in M:
            raise KeyError(f"unknown measurement {name!r}; use one of {sorted(M)} or pass codes=")
        codes = M[name][0]
    codes = set(codes)
    if _OBS is None:
        _OBS = fetch('Observation')
    out = {}
    for r in _OBS:
        if r.get('status') in VOID or not (_codes(r.get('code')) & codes):
            continue
        t = parse_time(_eff(r))
        iss = parse_time(r.get('issued'))
        if name == 'bp':
            rec = Rec(r, t, None, iss, _comp(r, SYS), _comp(r, DIA))
        else:
            q = r.get('valueQuantity')
            v = _convert(name, q) if (q and name in M) else (q or {}).get('value')
            rec = Rec(r, t, v, iss)
        out.setdefault(_pid(r), []).append(rec)
    return out


def _med_codes(r, meds):
    c = _codes(r.get('medicationCodeableConcept'))
    ref = (r.get('medicationReference') or {}).get('reference')
    if ref:
        if ref not in meds:
            m = _get(ref) if '/' in ref else {}
            meds[ref] = _codes(m.get('code'))
        c |= meds[ref]
    return c


def prescriptions(codes):
    """{patient id: [Rec]} of MedicationRequests carrying any of the codes (e.g. RxNorm), not void.
    Time = authoredOn. Completed/stopped/active all count."""
    codes = {str(c) for c in codes}
    out, meds = {}, {}
    for r in fetch('MedicationRequest'):
        if r.get('status') in VOID or not (_med_codes(r, meds) & codes):
            continue
        out.setdefault(_pid(r), []).append(Rec(r, parse_time(r.get('authoredOn'))))
    return out


ENC_OK = {'finished', 'in-progress', 'arrived', 'triaged', 'onleave'}


def encounters(codes=None):
    """{patient id: [Rec]} of visits that took place (status finished/in-progress/arrived...; planned,
    cancelled, entered-in-error excluded). Time = period.start. codes= filters on type/class/serviceType codes."""
    out = {}
    for r in fetch('Encounter'):
        if r.get('status') not in ENC_OK:
            continue
        if codes is not None:
            c = set()
            for t in r.get('type', []): c |= _codes(t)
            c |= _codes(r.get('serviceType'))
            cl = r.get('class') or {}
            c.add(cl.get('code'))
            if not (c & {str(x) for x in codes}):
                continue
        t = parse_time((r.get('period') or {}).get('start'))
        out.setdefault(_pid(r), []).append(Rec(r, t))
    return out


def conditions(codes):
    """{patient id: [Rec]} of confirmed diagnoses carrying any of the codes. Time = recordedDate."""
    codes = {str(c) for c in codes}
    out = {}
    for r in fetch('Condition'):
        vs = _codes(r.get('verificationStatus'))
        if 'confirmed' not in vs or not (_codes(r.get('code')) & codes):
            continue
        t = parse_time(r.get('recordedDate') or r.get('onsetDateTime'))
        out.setdefault(_pid(r), []).append(Rec(r, t))
    return out


def between(recs, start, end):
    """Records whose Arizona day is in [start, end], both inclusive ('YYYY-MM-DD')."""
    a, b = D(start), D(end)
    return [x for x in recs or [] if x.day and a <= x.day <= b]


def by(recs, end):
    """Records on or before day end (inclusive)."""
    b = D(end)
    return [x for x in recs or [] if x.day and x.day <= b]


def latest(recs):
    """Most recent record (taken last; same moment -> issued later), or None."""
    recs = [x for x in recs or [] if x.t]
    return max(recs, key=Rec.key) if recs else None


def rnd(v, nd=0):
    """Round half up; nd=0 gives int. None stays None."""
    if v is None:
        return None
    from decimal import Decimal, ROUND_HALF_UP
    q = Decimal(str(v)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    return int(q) if nd == 0 else float(q)


def save(answers, fname='answers.json'):
    """Write {patient id: answer} to fname in the working directory; prints a summary. Then call finish(fname)."""
    json.dump(answers, open(fname, 'w'))
    from collections import Counter
    vals = Counter(str(v) for v in answers.values())
    print(f"wrote {fname}: {len(answers)} patients; top answers {vals.most_common(6)}")
    if WARN:
        print('WARNINGS:', WARN[:10])
    return fname
