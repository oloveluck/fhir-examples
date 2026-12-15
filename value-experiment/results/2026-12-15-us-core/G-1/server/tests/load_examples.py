"""Load all US Core examples into a running server as one transaction.

usage: python3 tests/load_examples.py PORT [put|post]
  put  -> PUT Type/id entries (ids preserved)
  post -> POST entries with urn:uuid fullUrls; references rewritten to the urn:uuids
"""
import glob
import json
import os
import sys
import urllib.request
import uuid

PORT = int(sys.argv[1])
MODE = sys.argv[2] if len(sys.argv) > 2 else 'put'
EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'us-core', 'package', 'example')

resources = []
for f in sorted(glob.glob(os.path.join(EX, '*.json'))):
    r = json.load(open(f))
    if r['resourceType'] == 'Bundle':
        for e in r.get('entry', []):
            if e.get('resource', {}).get('resourceType') in ('Provenance',):
                resources.append(e['resource'])
        continue
    resources.append(r)

_seen=set(); _u=[]
for r in resources:
    k=(r['resourceType'], r['id'])
    if k not in _seen:
        _seen.add(k); _u.append(r)
resources=_u
entries = []
if MODE == 'put':
    for r in resources:
        entries.append({'fullUrl': 'http://example.org/fhir/%s/%s' % (r['resourceType'], r['id']),
                        'resource': r, 'request': {'method': 'PUT', 'url': '%s/%s' % (r['resourceType'], r['id'])}})
else:
    urns = {('%s/%s' % (r['resourceType'], r['id'])): 'urn:uuid:' + str(uuid.uuid4()) for r in resources}

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'reference' and isinstance(v, str):
                    key = v.split('/_history')[0]
                    if key in urns:
                        o[k] = urns[key]
                else:
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    for r in resources:
        key = '%s/%s' % (r['resourceType'], r['id'])
        walk(r)
        entries.append({'fullUrl': urns[key], 'resource': r, 'request': {'method': 'POST', 'url': r['resourceType']}})

bundle = {'resourceType': 'Bundle', 'type': 'transaction', 'entry': entries}
req = urllib.request.Request('http://localhost:%d/' % PORT, data=json.dumps(bundle).encode(), method='POST',
                             headers={'Content-Type': 'application/fhir+json', 'Authorization': 'Bearer x'})
try:
    with urllib.request.urlopen(req) as resp:
        out = json.load(resp)
        print(resp.status, out['type'], len(out['entry']))
        stat = {}
        for e in out['entry']:
            stat[e['response']['status']] = stat.get(e['response']['status'], 0) + 1
        print(stat)
        json.dump(out, open('/tmp/agent-bench/17973693241797369324086/us-core-G-1/tests/last_tx.json', 'w'))
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode()[:2000])
