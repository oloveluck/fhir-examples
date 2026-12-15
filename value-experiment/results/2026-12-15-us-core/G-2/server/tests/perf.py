import sys, time, uuid, random
import fhirclient as fc
c = fc.Client(int(sys.argv[1]))
random.seed(1)
t0 = time.time()
for p in range(100):
    pu = 'urn:uuid:' + str(uuid.uuid4())
    entries = [{'fullUrl': pu, 'resource': {'resourceType': 'Patient', 'identifier': [{'system': 'urn:perf', 'value': 'p%d' % p}],
                'name': [{'family': 'Fam%d' % p, 'given': ['G']}], 'gender': 'male', 'birthDate': '1970-01-01'},
                'request': {'method': 'POST', 'url': 'Patient'}}]
    for o in range(200):
        entries.append({'fullUrl': 'urn:uuid:' + str(uuid.uuid4()), 'resource': {
            'resourceType': 'Observation', 'status': 'final',
            'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': random.choice(['laboratory', 'vital-signs'])}]}],
            'code': {'coding': [{'system': 'http://loinc.org', 'code': random.choice(['2339-0', '8867-4', '29463-7', '8310-5'])}]},
            'subject': {'reference': pu}, 'effectiveDateTime': '20%02d-0%d-1%dT10:00:00Z' % (random.randint(10, 24), random.randint(1, 9), random.randint(0, 9)),
            'valueQuantity': {'value': random.randint(50, 150), 'unit': 'mg/dL', 'system': 'http://unitsofmeasure.org', 'code': 'mg/dL'}},
            'request': {'method': 'POST', 'url': 'Observation'}})
    st, _, b = c.req('POST', '/', {'resourceType': 'Bundle', 'type': 'transaction', 'entry': entries}, headers={'Prefer': 'return=minimal'})
    assert st == 200, (st, b)
print('load 20100 resources: %.1fs' % (time.time() - t0))
st, _, b = c.get('/Patient?identifier=urn:perf|p42')
pid = b['entry'][0]['resource']['id']
for q in ['/Observation?patient=%s' % pid, '/Observation?patient=%s&category=laboratory' % pid,
          '/Observation?patient=%s&code=http://loinc.org|8867-4&date=ge2015-01-01' % pid,
          '/Observation?patient=%s&category=vital-signs&_revinclude=Provenance:target' % pid,
          '/Observation?code=8867-4&_count=10', '/Patient?name=Fam4']:
    t = time.time(); n = 0
    for _ in range(5):
        st, _, b = c.get(q)
    print('%6.1f ms  total=%s  %s' % ((time.time() - t) / 5 * 1000, b.get('total'), q))
