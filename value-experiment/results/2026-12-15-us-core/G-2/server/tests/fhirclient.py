"""Tiny test client for the server (stdlib only)."""
import glob
import json
import os
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(os.path.dirname(HERE), 'us-core', 'package')


class Client(object):
    def __init__(self, port, token='test-token'):
        self.base = 'http://localhost:%d' % port
        self.token = token

    def req(self, method, path, body=None, headers=None, raw=False):
        url = path if path.startswith('http') else self.base + path
        data = None
        hdrs = {'Accept': 'application/fhir+json'}
        if self.token:
            hdrs['Authorization'] = 'Bearer ' + self.token
        if body is not None:
            if isinstance(body, (bytes, str)):
                data = body.encode() if isinstance(body, str) else body
            else:
                data = json.dumps(body).encode()
                hdrs['Content-Type'] = 'application/fhir+json'
        hdrs.update(headers or {})
        r = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(r) as resp:
                status, h, text = resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            status, h, text = e.code, dict(e.headers), e.read()
        if raw:
            return status, h, text
        try:
            js = json.loads(text) if text else None
        except ValueError:
            js = text
        return status, h, js

    def get(self, path, **kw):
        return self.req('GET', path, **kw)

    def search_all(self, path):
        """Follow next links; return (list of match resources, list of include resources)."""
        matches, includes = [], []
        url = path
        while url:
            st, _, b = self.get(url)
            assert st == 200, (st, url, b)
            for e in b.get('entry', []):
                mode = e.get('search', {}).get('mode')
                (matches if mode == 'match' else includes).append(e['resource'])
            url = next((l['url'] for l in b.get('link', []) if l['relation'] == 'next'), None)
        return matches, includes


def load_examples():
    out = []
    for f in sorted(glob.glob(os.path.join(PKG, 'example', '*.json'))):
        with open(f, encoding='utf-8-sig') as fh:
            out.append(json.load(fh))
    return out


def example_transaction():
    entries = []
    for r in load_examples():
        entries.append({'fullUrl': 'http://example.org/fhir/%s/%s' % (r['resourceType'], r['id']),
                        'resource': r,
                        'request': {'method': 'PUT', 'url': '%s/%s' % (r['resourceType'], r['id'])}})
    return {'resourceType': 'Bundle', 'type': 'transaction', 'entry': entries}
