"""Feature tests (run against a server already loaded with the IG examples)."""
import base64
import json
import sys

import fhirclient as fc

FAILS = []


def check(cond, msg, extra=None):
    if not cond:
        FAILS.append(msg)
        print('FAIL', msg, extra if extra is not None else '')
    else:
        print('ok  ', msg)


def ids(bundle, mode='match'):
    return sorted(e['resource']['resourceType'] + '/' + e['resource']['id']
                  for e in bundle.get('entry', []) if e.get('search', {}).get('mode') == mode)


def main(port):
    c = fc.Client(port)

    # ---- metadata
    st, h, cs = c.get('/metadata')
    check(st == 200 and cs['resourceType'] == 'CapabilityStatement' and cs['fhirVersion'] == '4.0.1', 'metadata')
    check('json' in cs['format'], 'metadata json format')
    types = {r['type'] for r in cs['rest'][0]['resource']}
    check({'Patient', 'Observation', 'DocumentReference', 'Provenance'} <= types, 'metadata resource types')
    check(h.get('Content-Type', '').startswith('application/fhir+json'), 'content type', h.get('Content-Type'))

    # ---- auth
    st, _, b = fc.Client(port, token=None).get('/Patient/example')
    check(st == 401 and b['resourceType'] == 'OperationOutcome', 'no token -> 401', st)
    st, _, _ = c.req('GET', '/Patient/example', headers={'Authorization': 'Basic abc'})
    check(st == 401, 'basic auth -> 401', st)

    # ---- read / vread / 404
    st, h, p = c.get('/Patient/example')
    check(st == 200 and p['id'] == 'example' and h.get('ETag') == 'W/"1"', 'read Patient')
    st, _, b = c.get('/Patient/does-not-exist')
    check(st == 404 and b['resourceType'] == 'OperationOutcome', 'unknown id -> 404')
    st, _, b = c.get('/Patient/example/_history/1')
    check(st == 200 and b['meta']['versionId'] == '1', 'vread')
    st, _, b = c.get('/Patient/example/_history/99')
    check(st == 404, 'vread missing version -> 404')
    st, _, _ = c.get('/NotAType/1')
    check(st == 404, 'unknown type -> 404', st)

    # ---- search errors
    st, _, b = c.get('/Patient?foo=bar')
    check(st == 400 and b['resourceType'] == 'OperationOutcome', 'unknown param -> 400', st)
    st, _, b = c.get('/Patient?foo=bar', headers={'Prefer': 'handling=lenient'})
    check(st == 200, 'unknown param lenient -> 200', st)
    st, _, b = c.get('/Observation?date=notadate')
    check(st == 400, 'bad date -> 400', st)
    st, _, b = c.get('/Observation?patient=example&_count=abc')
    check(st == 400, 'bad _count -> 400', st)
    st, _, b = c.get('/Observation?status:foo=final')
    check(st == 400, 'bad modifier -> 400', st)

    # ---- reference forms
    a = ids(c.get('/Observation?patient=example')[2])
    b2 = ids(c.get('/Observation?patient=Patient/example')[2])
    b3 = ids(c.get('/Observation?patient=%s/Patient/example' % c.base)[2])
    b4 = ids(c.get('/Observation?subject:Patient=example')[2])
    check(a and a == b2 == b3 == b4, 'patient reference forms equal (%d)' % len(a))

    # ---- POST _search equals GET
    st, _, pb = c.req('POST', '/Observation/_search', body='patient=example&category=laboratory',
                      headers={'Content-Type': 'application/x-www-form-urlencoded'})
    gb = c.get('/Observation?patient=example&category=laboratory')[2]
    check(st == 200 and ids(pb) == ids(gb) and ids(gb), 'POST _search == GET search')

    # ---- multipleOr / multipleAnd
    one = ids(c.get('/Observation?patient=example&status=final')[2])
    both = ids(c.get('/Observation?patient=example&status=final,amended')[2])
    check(set(one) <= set(both), 'status OR')
    rng = ids(c.get('/Observation?patient=example&date=ge2005-01-01&date=lt2030-01-01')[2])
    check(len(rng) > 0, 'date AND range (%d)' % len(rng))
    st, _, b = c.get('/Observation?patient=example&code=http://loinc.org|85354-9')
    check(st == 200 and ids(b) == ['Observation/blood-pressure', 'Observation/bp-data-absent'], 'code system|code', ids(b))

    # ---- string search
    st, _, b = c.get('/Patient?name=shaw')
    check('Patient/example' in ids(b), 'name prefix case-insensitive', ids(b))
    st, _, b = c.get('/Patient?family:exact=Shaw')
    check('Patient/example' in ids(b), 'family:exact')
    st, _, b = c.get('/Patient?family:exact=shaw')
    check('Patient/example' not in ids(b), 'family:exact case-sensitive')
    st, _, b = c.get('/Patient?name=Amy&birthdate=1987-02-20')
    check(ids(b) == ['Patient/example'], 'name+birthdate', ids(b))
    st, _, b = c.get('/Patient?identifier=http://example.org/patient/identifiers|1032702')
    check(ids(b) == ['Patient/example'], 'identifier system|value', ids(b))

    # ---- _revinclude Provenance
    prov = {'resourceType': 'Provenance', 'id': 'prov-test',
            'target': [{'reference': 'Patient/example'}, {'reference': 'Observation/blood-pressure/_history/1'}],
            'recorded': '2024-01-01T00:00:00Z',
            'agent': [{'who': {'reference': 'Organization/acme-lab'}}]}
    st, _, _ = c.req('PUT', '/Provenance/prov-test', prov)
    check(st == 201, 'PUT Provenance creates (201)', st)
    st, _, b = c.get('/Patient?_id=example&_revinclude=Provenance:target')
    check(ids(b) == ['Patient/example'] and 'Provenance/prov-test' in ids(b, 'include'), '_revinclude Provenance', ids(b, 'include'))
    st, _, b = c.get('/Observation?_id=blood-pressure&_revinclude=Provenance:target')
    check('Provenance/prov-test' in ids(b, 'include'), '_revinclude versioned target')

    # ---- _include
    st, _, b = c.get('/MedicationRequest?patient=example&intent=order&_include=MedicationRequest:medication')
    check(any(x.startswith('Medication/') for x in ids(b, 'include')), 'MedicationRequest _include medication', ids(b, 'include'))
    st, _, b = c.get('/CareTeam?patient=example&status=active&_include=CareTeam:participant:Practitioner')
    check(st == 200 and all(x.startswith('Practitioner/') for x in ids(b, 'include')) and ids(b, 'include'),
          'CareTeam include participant:Practitioner', (st, ids(b), ids(b, 'include')))
    st, _, b = c.get('/CareTeam?patient=example&status=active&_include=CareTeam:participant:Patient')
    check(ids(b, 'include') == ['Patient/example'], 'CareTeam include participant:Patient', ids(b, 'include'))

    # ---- PractitionerRole chained searches
    pr = {'resourceType': 'PractitionerRole', 'id': 'pr-test',
          'practitioner': {'reference': 'Practitioner/practitioner-1'},
          'specialty': [{'coding': [{'system': 'http://nucc.org/provider-taxonomy', 'code': '208D00000X'}]}],
          'endpoint': [{'reference': 'Endpoint/ep-test'}]}
    ep = {'resourceType': 'Endpoint', 'id': 'ep-test', 'status': 'active',
          'connectionType': {'system': 'http://terminology.hl7.org/CodeSystem/endpoint-connection-type', 'code': 'direct-project'},
          'payloadType': [{'text': 'any'}], 'address': 'mailto:x@example.org'}
    c.req('PUT', '/PractitionerRole/pr-test', pr)
    c.req('PUT', '/Endpoint/ep-test', ep)
    st, _, prac = c.get('/Practitioner/practitioner-1')
    fam = prac['name'][0]['family']
    npi = [i for i in prac['identifier'] if 'npi' in i.get('system', '')][0]
    st, _, b = c.get('/PractitionerRole?practitioner.name=%s' % fam)
    check('PractitionerRole/pr-test' in ids(b), 'chain practitioner.name')
    st, _, b = c.get('/PractitionerRole?practitioner.identifier=%s|%s' % (npi['system'], npi['value']))
    check('PractitionerRole/pr-test' in ids(b), 'chain practitioner.identifier')
    st, _, b = c.get('/PractitionerRole?specialty=208D00000X&_include=PractitionerRole:practitioner&_include=PractitionerRole:endpoint')
    check(ids(b) == ['PractitionerRole/pr-test'] and ids(b, 'include') == ['Endpoint/ep-test', 'Practitioner/practitioner-1'],
          'PractitionerRole includes', ids(b, 'include'))
    st, _, b = c.get('/PractitionerRole?practitioner.name=zzzz')
    check(st == 200 and not ids(b), 'chain no match')

    # ---- _has
    st, _, b = c.get('/Patient?_has:Observation:patient:code=85354-9')
    check(ids(b) == ['Patient/example'], '_has reverse chain', ids(b))

    # ---- paging
    st, _, b = c.get('/Observation?patient=example&_count=5')
    total = b['total']
    got, _ = c.search_all('/Observation?patient=example&_count=5')
    check(len(got) == total and len({r['id'] for r in got}) == total and total > 5, 'paging (%d)' % total)

    # ---- sort
    got, _ = c.search_all('/Observation?patient=example&category=vital-signs&_sort=-date')
    dates = [r.get('effectiveDateTime') or (r.get('effectivePeriod') or {}).get('start') for r in got]
    check(dates == sorted(dates, reverse=True), '_sort=-date')

    # ---- _summary / _elements
    st, _, b = c.get('/Observation?patient=example&_summary=count')
    check(st == 200 and 'entry' not in b and b['total'] > 0, '_summary=count')
    st, _, b = c.get('/Patient/example?_elements=name')
    check(set(b.keys()) <= {'resourceType', 'id', 'meta', 'name'} and 'name' in b, '_elements', list(b.keys()))
    st, _, b = c.get('/Patient?_id=example&_summary=true')
    r = b['entry'][0]['resource']
    check('text' not in r and 'name' in r and any(t['code'] == 'SUBSETTED' for t in r['meta']['tag']), '_summary=true')

    # ---- create / update / history / delete
    st, h, dr = c.req('POST', '/DiagnosticReport', {
        'resourceType': 'DiagnosticReport', 'status': 'final',
        'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/v2-0074', 'code': 'LAB'}]}],
        'code': {'coding': [{'system': 'http://loinc.org', 'code': '24323-8'}]},
        'subject': {'reference': 'Patient/example'}, 'effectiveDateTime': '2024-05-01T10:00:00Z',
        'issued': '2024-05-01T12:00:00.000Z', 'result': [{'reference': 'Observation/serum-sodium'}]})
    check(st == 201 and h.get('Location', '').startswith(c.base + '/DiagnosticReport/'), 'create DiagnosticReport', (st, h.get('Location')))
    did = dr['id']
    dr['status'] = 'amended'
    st, h, dr2 = c.req('PUT', '/DiagnosticReport/' + did, dr)
    check(st == 200 and dr2['meta']['versionId'] == '2', 'update -> v2')
    st, _, b = c.req('PUT', '/DiagnosticReport/' + did, dr, headers={'If-Match': 'W/"1"'})
    check(st == 412, 'If-Match stale -> 412', st)
    st, _, b = c.get('/DiagnosticReport/%s/_history' % did)
    check(st == 200 and b['type'] == 'history' and b['total'] == 2, 'history-instance')
    st, _, b = c.get('/DiagnosticReport?patient=example&category=LAB&date=2024-05-01')
    check('DiagnosticReport/' + did in ids(b), 'search new DR by category+date')
    st, _, b = c.req('PATCH', '/DiagnosticReport/' + did, [{'op': 'replace', 'path': '/status', 'value': 'corrected'}],
                     headers={'Content-Type': 'application/json-patch+json'})
    check(st == 200 and b['status'] == 'corrected' and b['meta']['versionId'] == '3', 'JSON patch', (st, b))
    st, _, b = c.req('DELETE', '/DiagnosticReport/' + did)
    check(st in (200, 204), 'delete')
    st, _, b = c.get('/DiagnosticReport/' + did)
    check(st == 410, 'read deleted -> 410', st)
    st, _, b = c.get('/DiagnosticReport/%s/_history' % did)
    check(b['total'] == 4, 'history after delete', b.get('total'))
    st, _, b = c.get('/DiagnosticReport/_history')
    check(st == 200 and b['total'] >= 4, 'history-type')

    st, h, docr = c.req('POST', '/DocumentReference', {
        'resourceType': 'DocumentReference', 'status': 'current',
        'type': {'coding': [{'system': 'http://loinc.org', 'code': '34133-9'}]},
        'category': [{'coding': [{'system': 'http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category', 'code': 'clinical-note'}]}],
        'subject': {'reference': 'Patient/example'}, 'date': '2024-06-01T00:00:00Z',
        'content': [{'attachment': {'contentType': 'text/plain', 'data': base64.b64encode(b'hello').decode()}}],
        'context': {'period': {'start': '2024-05-01T00:00:00Z', 'end': '2024-05-02T00:00:00Z'}}})
    check(st == 201, 'create DocumentReference')

    # ---- $docref
    st, _, b = c.get('/DocumentReference/$docref?patient=example')
    check(st == 200 and b['type'] == 'searchset' and 'DocumentReference/' + docr['id'] in ids(b), '$docref patient', ids(b))
    st, _, b = c.get('/DocumentReference/$docref?patient=example&start=2024-04-01&end=2024-05-15')
    check(ids(b) == ['DocumentReference/' + docr['id']], '$docref start/end', ids(b))
    st, _, b = c.get('/DocumentReference/$docref?patient=example&type=http://loinc.org|18842-5')
    check('DocumentReference/' + docr['id'] not in ids(b), '$docref type filter')
    st, _, b = c.req('POST', '/DocumentReference/$docref', {'resourceType': 'Parameters', 'parameter': [
        {'name': 'patient', 'valueId': 'example'}, {'name': 'type', 'valueCoding': {'system': 'http://loinc.org', 'code': '34133-9'}}]})
    check(st == 200 and 'DocumentReference/' + docr['id'] in ids(b), '$docref POST Parameters', (st, ids(b)))
    st, _, b = c.get('/DocumentReference/$docref')
    check(st == 400, '$docref without patient -> 400')

    # ---- $expand
    st, _, b = c.get('/ValueSet/$expand?url=http://hl7.org/fhir/us/core/ValueSet/us-core-clinical-note-type')
    check(st == 200 and b['expansion']['total'] == 10, '$expand clinical note types', (st, b.get('expansion', {}).get('total')))
    st, _, b = c.get('/ValueSet/$expand?url=http://hl7.org/fhir/us/core/ValueSet/us-core-documentreference-category')
    check(st == 200 and b['expansion']['contains'][0]['code'] == 'clinical-note', '$expand from local CodeSystem')

    # ---- transaction with urn:uuid
    tx = {'resourceType': 'Bundle', 'type': 'transaction', 'entry': [
        {'fullUrl': 'urn:uuid:11111111-1111-1111-1111-111111111111',
         'resource': {'resourceType': 'Patient', 'identifier': [{'system': 'urn:test', 'value': 'tx1'}],
                      'name': [{'family': 'Txfamily', 'given': ['Tx']}], 'gender': 'female', 'birthDate': '1990-01-01'},
         'request': {'method': 'POST', 'url': 'Patient'}},
        {'fullUrl': 'urn:uuid:22222222-2222-2222-2222-222222222222',
         'resource': {'resourceType': 'Condition', 'subject': {'reference': 'urn:uuid:11111111-1111-1111-1111-111111111111'},
                      'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-category', 'code': 'problem-list-item'}]}],
                      'code': {'text': 'x'}},
         'request': {'method': 'POST', 'url': 'Condition'}},
        {'resource': {'resourceType': 'Observation', 'status': 'final', 'code': {'text': 'y'},
                      'subject': {'reference': 'Patient?identifier=urn:test|tx1'}},
         'request': {'method': 'POST', 'url': 'Observation'}},
    ]}
    st, _, b = c.req('POST', '/', tx)
    check(st == 200 and b['type'] == 'transaction-response', 'transaction urn:uuid', st)
    pid = b['entry'][0]['response']['location'].split('/')[1]
    cond = b['entry'][1]['resource']
    check(cond['subject']['reference'] == 'Patient/' + pid, 'urn:uuid reference rewritten', cond['subject'])
    obs = b['entry'][2]['resource']
    check(obs['subject']['reference'] == 'Patient/' + pid, 'conditional reference resolved in-bundle', obs['subject'])
    st, _, b = c.get('/Condition?patient=%s&category=problem-list-item' % pid)
    check(len(ids(b)) == 1, 'search by tx-created patient')

    # failed transaction rolls back
    tx2 = {'resourceType': 'Bundle', 'type': 'transaction', 'entry': [
        {'resource': {'resourceType': 'Patient', 'id': 'rollback-me'}, 'request': {'method': 'PUT', 'url': 'Patient/rollback-me'}},
        {'resource': {'resourceType': 'Patient', 'id': 'other'}, 'request': {'method': 'PUT', 'url': 'Patient/mismatch'}},
    ]}
    st, _, b = c.req('POST', '/', tx2)
    check(st == 400, 'bad transaction -> 400', st)
    st, _, _ = c.get('/Patient/rollback-me')
    check(st == 404, 'transaction rolled back', st)

    # batch: independent entries
    batch = {'resourceType': 'Bundle', 'type': 'batch', 'entry': [
        {'resource': {'resourceType': 'Patient', 'id': 'batch-ok'}, 'request': {'method': 'PUT', 'url': 'Patient/batch-ok'}},
        {'resource': {'resourceType': 'Patient', 'id': 'other'}, 'request': {'method': 'PUT', 'url': 'Patient/mismatch'}},
        {'request': {'method': 'GET', 'url': 'Patient/batch-ok'}},
    ]}
    st, _, b = c.req('POST', '/', batch)
    sts = [e['response']['status'] for e in b['entry']]
    check(st == 200 and sts[0].startswith('201') and sts[1].startswith('400') and sts[2].startswith('200'), 'batch', sts)

    # ---- XML
    st, h, body = c.req('GET', '/Patient/example', headers={'Accept': 'application/fhir+xml'}, raw=True)
    check(st == 200 and body.startswith(b'<?xml') and b'<Patient xmlns="http://hl7.org/fhir">' in body, 'XML output')
    import xml.dom.minidom
    try:
        xml.dom.minidom.parseString(body)
        check(True, 'XML well-formed')
    except Exception as e:
        check(False, 'XML well-formed', e)

    # ---- decimals preserved
    st, _, raw = c.req('GET', '/Observation/serum-sodium', raw=True)
    check(st == 200, 'read decimal observation')
    print('\n%d failures' % len(FAILS))
    return len(FAILS)


if __name__ == '__main__':
    sys.exit(1 if main(int(sys.argv[1])) else 0)
