#!/usr/bin/env python3
"""Work every patient's answer out from the records alone, by the question
and CONVENTIONS.md, and compare it with truth.json.  Also checks the
material's structural requirements."""
import json
import math
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
AZ = timezone(timedelta(hours=-7))
UTC = timezone.utc
LOINC = 'http://loinc.org'
UCUM = 'http://unitsofmeasure.org'
SCT = 'http://snomed.info/sct'
RXN = 'http://www.nlm.nih.gov/research/umls/rxnorm'
ICD = 'http://hl7.org/fhir/sid/icd-10-cm'
VOID = {'entered-in-error', 'cancelled'}

# Our unit (UCUM) for each measurement of the conventions table, and the
# conversions written there.
OUR_UNIT = {'HbA1c': '%', 'fasting glucose': 'mg/dL', 'serum creatinine': 'mg/dL',
            'eGFR': 'mL/min/{1.73_m2}', 'urine albumin/creatinine ratio': 'mg/g',
            'LDL cholesterol': 'mg/dL', 'total cholesterol': 'mg/dL', 'HDL cholesterol': 'mg/dL',
            'triglycerides': 'mg/dL', 'potassium': 'mmol/L', 'haemoglobin': 'g/dL', 'weight': 'kg',
            'BMI': 'kg/m2', 'heart rate': '/min', 'blood pressure reading': 'mm[Hg]'}
CONVERT = {('HbA1c', 'mmol/mol'): lambda x: 0.09148 * x + 2.152,
           ('fasting glucose', 'mmol/L'): lambda x: x * 18.0,
           ('serum creatinine', 'umol/L'): lambda x: x / 88.4,
           ('urine albumin/creatinine ratio', 'mg/mmol'): lambda x: x * 8.84,
           ('LDL cholesterol', 'mmol/L'): lambda x: x * 38.67,
           ('total cholesterol', 'mmol/L'): lambda x: x * 38.67,
           ('HDL cholesterol', 'mmol/L'): lambda x: x * 38.67,
           ('triglycerides', 'mmol/L'): lambda x: x * 88.57,
           ('haemoglobin', 'g/L'): lambda x: x / 10.0,
           ('weight', '[lb_av]'): lambda x: x * 0.45359237}
MONTHS = {m: i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July',
                                      'August', 'September', 'October', 'November', 'December'], 1)}
CARELESS = {1: ['period-ignored', 'period-end'], 2: ['unit-ignored', 'unit-raw'], 3: ['void-counted'],
            4: ['first-coding-only'], 5: ['literal-clock', 'utc-clock']}


def read_conventions():
    text = open(os.path.join(ROOT, 'CONVENTIONS.md'), encoding='utf-8').read()
    words = len(text.split())
    table = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) >= 3 and re.search(r'\d+-\d', cells[1]):
            codes = re.findall(r'\b\d{1,6}-\d\b', cells[1].split('(')[0])
            table[cells[0]] = codes
    return text, words, table


CONV_TEXT, CONV_WORDS, TABLE = read_conventions()


def pdate(s):
    d, mon, y = s.split()
    return date(int(y), MONTHS[mon], int(d))


def ptime(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError('time without offset: ' + s)
    return t


def az_date(t, how=None):
    """The day a written time falls on: properly, or as a careless reader sees it."""
    if how == 'literal-clock':
        return t.replace(tzinfo=None).date()
    if how == 'utc-clock':
        return t.astimezone(UTC).date()
    return t.astimezone(AZ).date()


def order_key(t, how=None):
    if how == 'literal-clock':
        return t.replace(tzinfo=None)
    if how == 'utc-clock':
        return t.astimezone(UTC).replace(tzinfo=None)
    return t.astimezone(UTC).replace(tzinfo=None)


# --------------------------------------------------------------------------
# Reading a question
# --------------------------------------------------------------------------

class Q:
    pass


def parse_question(text):
    q = Q()
    q.text = text
    m = re.search(r'between (\d+ \w+ \d{4}) and (\d+ \w+ \d{4})', text)
    if m:
        q.start, q.end = pdate(m.group(1)), pdate(m.group(2))
    else:
        m = re.search(r'on or before (\d+ \w+ \d{4})', text)
        q.start, q.end = None, pdate(m.group(1))
    q.thr = q.op = None
    m = re.search(r'\b(below|above) (\d+(?:\.\d+)?)', text)
    if m:
        q.op, q.thr = ('lt' if m.group(1) == 'below' else 'gt'), float(m.group(2))
    else:
        m = re.search(r'(\d+(?:\.\d+)?)\D{0,20}? or higher', text)
        if m:
            q.op, q.thr = 'ge', float(m.group(1))
    if 'visit' in text:
        q.res = 'enc'
    elif 'prescri' in text:
        q.res = 'med'
        q.codes = re.findall(r'\d+', re.search(r'RxNorm codes ([\d, or]+)', text).group(1))
    elif 'diagnosis' in text:
        q.res = 'cond'
        sct = re.search(r'SNOMED CT codes? (.*?), or the ICD-10-CM', text).group(1)
        icd = re.search(r'ICD-10-CM codes? (.*?)\.(\s|$)', text).group(1)
        q.sct = re.findall(r'\d{6,}', sct)
        q.icd = re.findall(r'[A-Z]\d{2}(?:\.\d+)?', icd)
    else:
        q.res = 'obs'
        names = sorted((n for n in TABLE if n in text), key=len, reverse=True)
        q.meas = names[0]
        q.codes = TABLE[q.meas]
        q.comp = 'dia' if 'diastolic pressure' in text else 'sys'
    if q.res == 'obs':
        if text.startswith('What was'):
            q.op_kind = 'latest'
        elif text.startswith("Which patients' most recent"):
            q.op_kind = 'latest_cmp'
        elif text.startswith('Which patients had at least one'):
            q.op_kind = 'any_cmp' if q.thr is not None else 'any'
        elif text.startswith('On how many different days'):
            q.op_kind = 'days'
        elif text.startswith('How many'):
            q.op_kind = 'count_cmp' if q.thr is not None else 'count'
        else:
            raise ValueError(text)
    else:
        q.op_kind = 'count' if text.startswith('How many') else 'any'
    return q


# --------------------------------------------------------------------------
# Reading the records
# --------------------------------------------------------------------------

def codings(r, field):
    cc = r.get(field) or {}
    return cc.get('coding', [])


def record_items(q, recs, how=None):
    """(time, value, issued) for every record of the patient that the
    question counts, read properly (how=None) or carelessly."""
    out = []
    for r in recs:
        rt = r['resourceType']
        if q.res == 'obs' and rt == 'Observation':
            if r['status'] in VOID and how != 'void-counted':
                continue
            cs = codings(r, 'code')
            if how == 'first-coding-only':
                if not cs or cs[0].get('system') != LOINC or cs[0].get('code') != q.codes[0]:
                    continue
            elif not any(c.get('system') == LOINC and c.get('code') in q.codes for c in cs):
                continue
            if 'effectiveDateTime' in r:
                t = ptime(r['effectiveDateTime'])
            else:
                if how == 'period-ignored':
                    continue
                p = r['effectivePeriod']
                t = ptime(p['end'] if how == 'period-end' else p['start'])
            if q.meas == 'blood pressure reading':
                want = '8462-4' if q.comp == 'dia' else '8480-6'
                vq = None
                for c in r.get('component', []):
                    if any(x.get('code') == want for x in c['code']['coding']):
                        vq = c['valueQuantity']
                if vq is None:
                    continue
            else:
                vq = r['valueQuantity']
            unit = vq['code']
            v = vq['value']
            if unit != OUR_UNIT[q.meas]:
                if how == 'unit-ignored':
                    continue
                if how != 'unit-raw':
                    v = CONVERT[(q.meas, unit)](v)
            out.append((t, v, ptime(r['issued']) if 'issued' in r else None))
        elif q.res == 'enc' and rt == 'Encounter':
            if r['status'] != 'finished' and not (how == 'void-counted' and r['status'] in VOID):
                continue
            out.append((ptime(r['period']['start']), None, None))
        elif q.res == 'med' and rt == 'MedicationRequest':
            if r['status'] in VOID and how != 'void-counted':
                continue
            cs = codings(r, 'medicationCodeableConcept')
            if how == 'first-coding-only':
                if not cs or cs[0].get('system') != RXN or cs[0].get('code') != q.codes[0]:
                    continue
            elif not any(c.get('system') == RXN and c.get('code') in q.codes for c in cs):
                continue
            out.append((ptime(r['authoredOn']), None, None))
        elif q.res == 'cond' and rt == 'Condition':
            vs = [c['code'] for c in codings(r, 'verificationStatus')]
            if 'confirmed' not in vs and not (how == 'void-counted' and 'entered-in-error' in vs):
                continue
            cs = codings(r, 'code')
            if how == 'first-coding-only':
                if not cs or cs[0].get('system') != SCT or cs[0].get('code') != q.sct[0]:
                    continue
            elif not any((c.get('system') == SCT and c.get('code') in q.sct) or
                         (c.get('system') == ICD and c.get('code') in q.icd) for c in cs):
                continue
            out.append((ptime(r['recordedDate']), None, None))
    return out


def answer(q, recs, how=None):
    clock = how if how in ('literal-clock', 'utc-clock') else None
    items = [it for it in record_items(q, recs, how)
             if (q.start is None or az_date(it[0], clock) >= q.start) and az_date(it[0], clock) <= q.end]
    k = q.op_kind

    def meets(v):
        return {'ge': v >= q.thr, 'gt': v > q.thr, 'lt': v < q.thr}[q.op]

    if k in ('latest', 'latest_cmp'):
        if not items:
            return None if k == 'latest' else False
        items.sort(key=lambda it: (order_key(it[0], clock), order_key(it[2]) if it[2] else datetime.min))
        if len(items) > 1 and order_key(items[-1][0], clock) == order_key(items[-2][0], clock) and how:
            return 'ambiguous'
        v = items[-1][1]
        return v if k == 'latest' else meets(v)
    if k == 'any':
        return bool(items)
    if k == 'any_cmp':
        return any(meets(v) for _, v, _ in items)
    if k == 'count':
        return len(items)
    if k == 'count_cmp':
        return sum(1 for _, v, _ in items if meets(v))
    if k == 'days':
        return len({az_date(t, clock) for t, _, _ in items})
    raise ValueError(k)


def agrees(kind, got, want, tol):
    if kind == 'quantity':
        if got is None or want is None:
            return got is None and want is None
        if got == 'ambiguous':
            return True
        return abs(got - want) <= tol + 1e-9
    if got == 'ambiguous':
        return True
    return got == want


# --------------------------------------------------------------------------
# Mess seen in the records
# --------------------------------------------------------------------------

PRIMARY_LOINC = {codes[0] for codes in TABLE.values()}


def taken_times(r):
    rt = r['resourceType']
    if rt == 'Observation':
        return [r['effectiveDateTime']] if 'effectiveDateTime' in r else [r['effectivePeriod']['start']]
    if rt == 'Encounter':
        return [r['period']['start']]
    if rt == 'MedicationRequest':
        return [r['authoredOn']]
    if rt == 'Condition':
        return [r['recordedDate']]
    return []


def mess_features(q, r):
    f = set()
    rt = r['resourceType']
    if rt == 'Patient':
        return f
    if rt == 'Observation':
        if 'effectivePeriod' in r:
            f.add(1)
        cs = r['code']['coding']
        if len(cs) > 1 or cs[0]['code'] not in PRIMARY_LOINC:
            f.add(4)
        if 'valueQuantity' in r:
            name = [n for n, codes in TABLE.items() if any(c['code'] in codes for c in cs)][0]
            if r['valueQuantity']['code'] != OUR_UNIT[name]:
                f.add(2)
    if rt == 'MedicationRequest':
        cs = r['medicationCodeableConcept']['coding']
        if len(cs) > 1 or (q.res == 'med' and cs[0]['code'] in q.codes and cs[0]['code'] != q.codes[0]):
            f.add(4)
    if rt == 'Condition':
        cs = r['code']['coding']
        accepted = q.sct + q.icd if q.res == 'cond' else []
        if len(cs) > 1 or (cs[0]['code'] in accepted and cs[0]['code'] != q.sct[0]):
            f.add(4)
        if any(c['code'] == 'entered-in-error' for c in codings(r, 'verificationStatus')):
            f.add(3)
    if r.get('status') in VOID:
        f.add(3)
    for s in taken_times(r):
        t = ptime(s)
        if not (az_date(t) == az_date(t, 'literal-clock') == az_date(t, 'utc-clock')):
            f.add(5)
    return f


# --------------------------------------------------------------------------
# Minimal FHIR R4 shape checks
# --------------------------------------------------------------------------

UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
DT = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$')
STATUS = {'Observation': {'registered', 'preliminary', 'final', 'amended', 'corrected', 'cancelled',
                          'entered-in-error', 'unknown'},
          'Encounter': {'planned', 'arrived', 'triaged', 'in-progress', 'onleave', 'finished', 'cancelled',
                        'entered-in-error', 'unknown'},
          'MedicationRequest': {'active', 'on-hold', 'cancelled', 'completed', 'entered-in-error', 'stopped',
                                'draft', 'unknown'}}


def shape_errors(r, pids):
    e = []
    rt = r.get('resourceType')
    if not UUID.match(r.get('id', '')):
        e.append('id')
    if rt == 'Patient':
        return e
    if r.get('subject', {}).get('reference', '')[8:] not in pids:
        e.append('subject')
    if rt in STATUS and r.get('status') not in STATUS[rt]:
        e.append('status')
    for s in taken_times(r):
        if not DT.match(s):
            e.append('dateTime')
    if rt == 'Observation':
        if 'code' not in r or ('effectiveDateTime' in r) == ('effectivePeriod' in r):
            e.append('obs shape')
        if 'issued' in r and not DT.match(r['issued']):
            e.append('issued')
        for vq in [r.get('valueQuantity')] + [c.get('valueQuantity') for c in r.get('component', [])]:
            if vq is not None and (vq.get('system') != UCUM or not isinstance(vq.get('value'), (int, float))):
                e.append('quantity')
    if rt == 'Encounter' and ('class' not in r or 'code' not in r['class']):
        e.append('class')
    if rt == 'MedicationRequest' and (r.get('intent') != 'order' or 'medicationCodeableConcept' not in r):
        e.append('medreq')
    if rt == 'Condition':
        vs = [c['code'] for c in codings(r, 'verificationStatus')]
        if 'entered-in-error' in vs and 'clinicalStatus' in r:
            e.append('con-5')
        if 'entered-in-error' not in vs and 'clinicalStatus' not in r:
            e.append('con-3')
    return e


FORBIDDEN_WORDS = ['effective', 'valueQuantity', 'status', 'coding', 'Observation', 'Encounter', 'authoredOn',
                   'recordedDate', 'issued', 'resourceType', 'Period']


# --------------------------------------------------------------------------

def main():
    failures = []
    summary = []
    if CONV_WORDS > 700:
        failures.append('CONVENTIONS.md is %d words' % CONV_WORDS)
    for w in FORBIDDEN_WORDS:
        if re.search(r'\b%s\b' % w, CONV_TEXT):
            failures.append('CONVENTIONS.md names %s' % w)
    for i in range(1, 76):
        d = os.path.join(ROOT, 'tasks', '%02d' % i)
        task = json.load(open(os.path.join(d, 'task.json')))
        truth = json.load(open(os.path.join(d, 'truth.json')))
        text = open(os.path.join(d, 'question.md'), encoding='utf-8').read().strip()
        recs = [json.loads(l) for l in open(os.path.join(d, 'data.ndjson'), encoding='utf-8') if l.strip()]
        q = parse_question(text)
        bad = []
        for w in FORBIDDEN_WORDS:
            if re.search(r'\b%s\b' % w, text):
                bad.append('question names ' + w)
        if re.search(r'\b(today|now)\b', text, re.I):
            bad.append('question says today/now')
        if task['id'] != 'c%02d' % i:
            bad.append('id')
        pats = [r['id'] for r in recs if r['resourceType'] == 'Patient']
        pidset = set(pats)
        by = {p: [] for p in pats}
        for r in recs:
            for err in shape_errors(r, pidset):
                bad.append('%s %s: %s' % (r['resourceType'], r.get('id'), err))
            if r['resourceType'] != 'Patient':
                by[r['subject']['reference'][8:]].append(r)
        if not 20 <= len(pats) <= 40:
            bad.append('population %d' % len(pats))
        if len(recs) > 800:
            bad.append('%d resources' % len(recs))
        if set(truth) != pidset:
            bad.append('truth patients differ from records')
        tol = task['tolerance']
        if task['kind'] == 'quantity':
            want_tol = {'as a whole number': 0.5, 'to one decimal place': 0.05,
                        'to two decimal places': 0.005}
            phr = [v for k, v in want_tol.items() if k in text]
            if len(phr) != 1 or abs(phr[0] - tol) > 1e-12 or not task['unit']:
                bad.append('tolerance/unit')
        elif tol != 0 or task['unit'] is not None:
            bad.append('tolerance/unit')
        # every answer from the records
        for p in pats:
            got = answer(q, by[p])
            if got == 'ambiguous' or not agrees(task['kind'], got, truth[p], tol):
                bad.append('patient %s: records give %r, truth %r' % (p, got, truth[p]))
            t = truth[p]
            if task['kind'] == 'boolean' and not isinstance(t, bool):
                bad.append('truth type')
            if task['kind'] == 'count' and (isinstance(t, bool) or not isinstance(t, int)):
                bad.append('truth type')
            if task['kind'] == 'quantity' and t is not None and (isinstance(t, bool) or not isinstance(t, (int, float))):
                bad.append('truth type')
        if task['kind'] == 'boolean':
            y = sum(1 for p in pats if truth[p])
            if not len(pats) / 3 <= y <= 2 * len(pats) / 3:
                bad.append('yes share %d/%d' % (y, len(pats)))
        # mess: present exactly as declared, deciding for two or more patients
        feats = {p: set().union(*[mess_features(q, r) for r in by[p]]) if by[p] else set() for p in pats}
        seen = set().union(*feats.values())
        if seen != set(task['mess']):
            bad.append('mess in records %s, declared %s' % (sorted(seen), task['mess']))
        plain = sum(1 for p in pats if not feats[p])
        if plain < len(pats) / 3:
            bad.append('only %d plain patients' % plain)
        deciders = {}
        for k in task['mess']:
            n = 0
            for p in pats:
                if k not in feats[p]:
                    continue
                for how in CARELESS[k]:
                    g = answer(q, by[p], how)
                    if g != 'ambiguous' and not agrees(task['kind'], g, truth[p], tol):
                        n += 1
                        break
            deciders[k] = n
            if n < 2:
                bad.append('mess %d decides only %d patients' % (k, n))
        # values near a threshold
        if q.thr is not None and q.res == 'obs':
            for p in pats:
                for t, v, _ in record_items(q, by[p], 'void-counted'):
                    if abs(v - q.thr) < 1e-9:
                        bad.append('value on threshold')
        summary.append((i, task['kind'], task['mess'], len(pats), len(recs), plain, deciders))
        if bad:
            failures.append('task %02d: %s' % (i, '; '.join(bad[:6])))
    # across tasks
    kinds = [s[1] for s in summary]
    messes = [set(s[2]) for s in summary]
    for k in range(1, 6):
        c = sum(1 for m in messes if k in m)
        if c < 20:
            failures.append('mess %d in only %d tasks' % (k, c))
    none = sum(1 for m in messes if not m)
    if not 6 <= none <= 10:
        failures.append('%d tasks without mess' % none)
    for s in range(0, 75 - 14):
        win = range(s, s + 15)
        if {kinds[j] for j in win} != {'boolean', 'quantity', 'count'}:
            failures.append('tasks %d-%d miss a kind of question' % (s + 1, s + 15))
        if set().union(*[messes[j] for j in win]) != {1, 2, 3, 4, 5}:
            failures.append('tasks %d-%d miss a kind of mess' % (s + 1, s + 15))
    for s in summary:
        print('task %02d %-8s mess=%-9s patients=%2d resources=%3d plain=%2d deciders=%s'
              % (s[0], s[1], ','.join(map(str, s[2])) or '-', s[3], s[4], s[5],
                 ' '.join('%d:%d' % kv for kv in sorted(s[6].items())) or '-'))
    print('mess counts:', {k: sum(1 for m in messes if k in m) for k in range(1, 6)}, 'none:', none)
    if failures:
        print('\nFAILURES')
        for f in failures:
            print(' ', f)
        sys.exit(1)
    print('\nall 75 tasks pass')


if __name__ == '__main__':
    main()
