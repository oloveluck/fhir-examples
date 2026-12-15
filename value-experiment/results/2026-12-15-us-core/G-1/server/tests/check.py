"""Inferno-like self checks against a running server loaded with the US Core examples.

usage: python3 tests/check.py PORT
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

PORT = int(sys.argv[1])
BASE = 'http://localhost:%d' % PORT
FAIL = []
NCHECK = [0]


def req(method, path, body=None, headers=None, auth=True):
    h = {'Accept': 'application/fhir+json'}
    if auth:
        h['Authorization'] = 'Bearer abc'
    if body is not None:
        h['Content-Type'] = 'application/fhir+json'
        body = json.dumps(body).encode()
    h.update(headers or {})
    r = urllib.request.Request(BASE + path, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(r) as resp:
            data = resp.read()
            return resp.status, (json.loads(data) if data else None), dict(resp.headers)
    except urllib.error.HTTPError as e:
        data = e.read()
        return e.code, (json.loads(data) if data else None), dict(e.headers)


def check(cond, msg):
    NCHECK[0] += 1
    if not cond:
        FAIL.append(msg)
        print('FAIL:', msg)


def search(rtype, params):
    q = urllib.parse.urlencode(params)
    st, b, _ = req('GET', '/%s?%s' % (rtype, q))
    return st, b


def ids(bundle, mode='match'):
    return [e['resource']['resourceType'] + '/' + e['resource']['id'] for e in (bundle or {}).get('entry', [])
            if e.get('search', {}).get('mode') == mode]


cs = req('GET', '/metadata', auth=False)[1]
check(cs['resourceType'] == 'CapabilityStatement' and cs['fhirVersion'] == '4.0.1', 'metadata')
check(req('GET', '/Patient/example', auth=False)[0] == 401, 'unauth 401')
check(req('GET', '/Patient/nope')[0] == 404, 'unknown 404')
check(req('GET', '/Patient?foo=bar')[0] == 400, 'unknown param 400')
check(req('GET', '/Patient?birthdate=notadate')[0] == 400, 'bad date 400')

# gather all resources by type
allres = {}
for t in sorted({r['type'] for r in cs['rest'][0]['resource']} - {'ValueSet','CodeSystem','StructureDefinition','SearchParameter','OperationDefinition'}):
    st, b = search(t, [('_count', '5000')])
    check(st == 200, 'search all %s' % t)
    allres[t] = [e['resource'] for e in (b or {}).get('entry', [])]
print({k: len(v) for k, v in allres.items() if v})


def pref(r):
    for k in ('subject', 'patient', 'beneficiary'):
        v = r.get(k)
        if isinstance(v, dict) and v.get('reference', '').startswith('Patient/'):
            return v['reference'].split('/')[1]


def first_coding(cc):
    if isinstance(cc, list):
        cc = cc[0] if cc else None
    if isinstance(cc, dict):
        if 'coding' in cc and cc['coding']:
            return cc['coding'][0]
        if 'code' in cc:
            return cc
    if isinstance(cc, str):
        return {'code': cc}
    return None


def date_of(r, keys):
    for k in keys:
        if k in r:
            v = r[k]
            if isinstance(v, dict):
                return v.get('start') or v.get('end')
            return v


TOKEN_FIELDS = {
    'category': 'category', 'code': 'code', 'status': 'status', 'clinical-status': 'clinicalStatus',
    'intent': 'intent', 'type': 'type', 'lifecycle-status': 'lifecycleStatus', 'class': 'class',
    'description': 'description',
}
DATE_FIELDS = {
    ('Observation', 'date'): ['effectiveDateTime', 'effectivePeriod', 'effectiveInstant'],
    ('DiagnosticReport', 'date'): ['effectiveDateTime', 'effectivePeriod'],
    ('Encounter', 'date'): ['period'],
    ('Condition', 'onset-date'): ['onsetDateTime', 'onsetPeriod'],
    ('Condition', 'recorded-date'): ['recordedDate'],
    ('Procedure', 'date'): ['performedDateTime', 'performedPeriod'],
    ('Immunization', 'date'): ['occurrenceDateTime'],
    ('MedicationRequest', 'authoredon'): ['authoredOn'],
    ('DocumentReference', 'date'): ['date'],
    ('CarePlan', 'date'): ['period'],
    ('ServiceRequest', 'authored'): ['authoredOn'],
    ('QuestionnaireResponse', 'authored'): ['authored'],
}


def shift(d, days):
    if len(d) == 10:
        return (datetime.strptime(d, '%Y-%m-%d') + timedelta(days=days)).strftime('%Y-%m-%d')
    if len(d) in (4, 7):
        return d
    dt = datetime.fromisoformat(d.replace('Z', '+00:00'))
    return (dt + timedelta(days=days)).isoformat()


for t, lst in allres.items():
    for r in lst:
        rid = '%s/%s' % (t, r['id'])
        pid = pref(r)
        if pid:
            for pv in (pid, 'Patient/' + pid):
                st, b = search(t, [('patient', pv)])
                check(rid in ids(b), '%s patient=%s' % (rid, pv))
            # revinclude
            st, b = search(t, [('patient', pid), ('_revinclude', 'Provenance:target')])
            check(st == 200 and rid in ids(b), '%s revinclude' % rid)
            for sp, field in TOKEN_FIELDS.items():
                if field in r and t not in ('Patient',):
                    c = first_coding(r[field])
                    if not c or not c.get('code'):
                        continue
                    st, b = search(t, [('patient', pid), (sp, c['code'])])
                    if st == 400:
                        continue
                    check(rid in ids(b), '%s %s=%s' % (rid, sp, c['code']))
                    if c.get('system'):
                        st, b = search(t, [('patient', pid), (sp, '%s|%s' % (c['system'], c['code']))])
                        check(rid in ids(b), '%s %s=sys|code' % (rid, sp))
            for (tt, sp), fields in DATE_FIELDS.items():
                if tt != t:
                    continue
                d = date_of(r, fields)
                if not d:
                    continue
                isper = any(isinstance(r.get(f), dict) for f in fields)
                if not isper:
                    st, b = search(t, [('patient', pid), (sp, d)])
                    check(rid in ids(b), '%s %s=%s' % (rid, sp, d))
                for cmp_, days in (('gt', -1), ('ge', -1), ('lt', 1), ('le', 1)):
                    v = cmp_ + shift(d, days)
                    st, b = search(t, [('patient', pid), (sp, v)])
                    check(rid in ids(b), '%s %s=%s (%s)' % (rid, sp, v, st))
                for cmp_, days in (('gt', 1), ('lt', -1)):
                    if isper or len(d) < 10:
                        continue
                    v = cmp_ + shift(d, days)
                    st, b = search(t, [('patient', pid), (sp, v)])
                    check(rid not in ids(b), '%s %s=%s should not match' % (rid, sp, v))
        if t in ('Encounter', 'DocumentReference', 'Patient', 'ServiceRequest', 'Specimen', 'RelatedPerson',
                 'Practitioner', 'QuestionnaireResponse'):
            st, b = search(t, [('_id', r['id'])])
            check(ids(b) == [rid], '%s _id' % rid)
        st, b, h = req('GET', '/' + rid)
        check(st == 200 and b['id'] == r['id'], 'read ' + rid)
        st, b, h = req('GET', '/%s/_history/1' % rid)
        check(st == 200, 'vread ' + rid)
        lu = r['meta']['lastUpdated']
        st, b = search(t, [('_lastUpdated', lu)])
        check(rid in ids(b), '%s _lastUpdated' % rid)

# Patient specifics
for p in allres['Patient']:
    rid = 'Patient/' + p['id']
    ident = p['identifier'][0]
    st, b = search('Patient', [('identifier', ident['value'])])
    check(rid in ids(b), rid + ' identifier')
    st, b = search('Patient', [('identifier', ident['system'] + '|' + ident['value'])])
    check(rid in ids(b), rid + ' identifier sys')
    nm = p['name'][0]
    st, b = search('Patient', [('name', nm['family'])])
    check(rid in ids(b), rid + ' name family')
    st, b = search('Patient', [('name', nm['given'][0]), ('birthdate', p['birthDate'])])
    check(rid in ids(b), rid + ' name+birthdate')
    st, b = search('Patient', [('family', nm['family'])] + ([('gender', p['gender'])] if 'gender' in p else []))
    check(rid in ids(b), rid + ' family+gender')
    st, b = search('Patient', [('family', nm['family'][:3].lower())])
    check(rid in ids(b), rid + ' family prefix')
    st, b = search('Patient', [('family:exact', nm['family'][:3])])
    check(rid not in ids(b), rid + ' family exact prefix shouldnt match')

# PractitionerRole chains and includes
for pr in allres['PractitionerRole']:
    rid = 'PractitionerRole/' + pr['id']
    pract = pr['practitioner']['reference']
    st, b = search('PractitionerRole', [('practitioner', pract)])
    check(rid in ids(b), rid + ' practitioner')
    prac = req('GET', '/' + pract)[1]
    st, b = search('PractitionerRole', [('practitioner.name', prac['name'][0]['family'])])
    check(rid in ids(b), rid + ' practitioner.name')
    st, b = search('PractitionerRole', [('practitioner.identifier', prac['identifier'][0]['value'])])
    check(rid in ids(b), rid + ' practitioner.identifier')
    st, b = search('PractitionerRole', [('specialty', first_coding(pr['specialty'])['code']),
                                        ('_include', 'PractitionerRole:practitioner'),
                                        ('_include', 'PractitionerRole:endpoint')])
    check(rid in ids(b) and pract in ids(b, 'include'), rid + ' include practitioner')

for mr in allres['MedicationRequest']:
    if 'medicationReference' in mr:
        st, b = search('MedicationRequest', [('patient', pref(mr)), ('intent', mr['intent']),
                                             ('_include', 'MedicationRequest:medication')])
        check(mr['medicationReference']['reference'] in ids(b, 'include'), 'MR include medication')

# Provenance revinclude
st, b = search('AllergyIntolerance', [('patient', 'example'), ('_revinclude', 'Provenance:target')])
check(any(x.startswith('Provenance/') for x in ids(b, 'include')), 'provenance revinclude')

# multiple-or
st, b = search('Condition', [('patient', 'example'),
                             ('clinical-status', 'active,resolved,inactive')])
check(st == 200 and len(ids(b)) >= 1, 'multiple or')

# Location / Organization string
for loc in allres['Location']:
    for prm, val in (('name', loc['name']), ('address', loc['address']['city']),
                     ('address-city', loc['address']['city']), ('address-state', loc['address']['state']),
                     ('address-postalcode', loc['address']['postalCode'])):
        st, b = search('Location', [(prm, val)])
        check('Location/' + loc['id'] in ids(b), 'Location %s' % prm)
for org in allres['Organization']:
    st, b = search('Organization', [('name', org['name'])])
    check('Organization/' + org['id'] in ids(b), 'Org name')
    if org.get('address'):
        st, b = search('Organization', [('address', org['address'][0].get('city') or org['address'][0]['line'][0])])
        check('Organization/' + org['id'] in ids(b), 'Org address')

# docref
st, b, _ = req('GET', '/DocumentReference/$docref?patient=example')
check(st == 200 and b['type'] == 'searchset' and b.get('entry'), 'docref')
print('docref ->', [e['resource']['id'] for e in b.get('entry', [])])
st, b, _ = req('GET', '/ValueSet/$expand?url=' + urllib.parse.quote(
    'http://hl7.org/fhir/us/core/ValueSet/us-core-clinical-note-type'))
check(st == 200 and len(b['expansion']['contains']) == 10, 'expand')
ctx = urllib.parse.quote('http://hl7.org/fhir/us/core/StructureDefinition/us-core-documentreference#DocumentReference.type')
st, b, _ = req('GET', '/ValueSet/$expand?context=%s&contextDirection=incoming' % ctx)
check(st == 200 and b['expansion'].get('contains'), 'expand context')

# paging
st, b = search('Observation', [('_count', '10')])
nxt = [l['url'] for l in b['link'] if l['relation'] == 'next']
check(len(b['entry']) == 10 and nxt, 'paging')
seen = set(ids(b))
while nxt:
    st, b, _ = req('GET', nxt[0][len(BASE):])
    seen |= set(ids(b))
    nxt = [l['url'] for l in b['link'] if l['relation'] == 'next']
check(len(seen) == len(allres['Observation']), 'paging complete %d/%d' % (len(seen), len(allres['Observation'])))

# create/update/history/delete
st, b, h = req('POST', '/Patient', {'resourceType': 'Patient', 'name': [{'family': 'Zzyzx'}], 'gender': 'other'})
check(st == 201 and 'Location' in h, 'create')
pid = b['id']
b['gender'] = 'female'
st, b2, h = req('PUT', '/Patient/' + pid, b)
check(st == 200 and b2['meta']['versionId'] == '2', 'update')
st, hb, _ = req('GET', '/Patient/%s/_history' % pid)
check(st == 200 and hb['total'] == 2, 'history')
st, _, _ = req('DELETE', '/Patient/' + pid)
check(st in (200, 204), 'delete')
check(req('GET', '/Patient/' + pid)[0] == 410, 'gone')

# POST _search
st, b, _ = req('POST', '/Observation/_search', headers={'Content-Type': 'application/x-www-form-urlencoded'})
r = urllib.request.Request(BASE + '/Observation/_search', data=b'patient=example&category=laboratory', method='POST',
                           headers={'Authorization': 'Bearer x', 'Content-Type': 'application/x-www-form-urlencoded'})
with urllib.request.urlopen(r) as resp:
    b = json.load(resp)
check(len(ids(b)) > 0, 'POST _search')

print('%d checks, %d failures' % (NCHECK[0], len(FAIL)))
