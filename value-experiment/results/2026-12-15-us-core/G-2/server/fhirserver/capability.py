"""Builds this server's CapabilityStatement from the US Core server
CapabilityStatement and the search parameters actually implemented."""
import glob
import os

from . import searchparams as sp
from . import util

_PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'us-core', 'package')
US_CORE_CS_URL = 'http://hl7.org/fhir/us/core/CapabilityStatement/us-core-server'
SOFTWARE_VERSION = '1.0.0'

INTERACTIONS = ['read', 'vread', 'update', 'patch', 'delete', 'history-instance',
                'history-type', 'create', 'search-type']

COMMON_DEFS = {
    '_id': 'http://hl7.org/fhir/SearchParameter/Resource-id',
    '_lastUpdated': 'http://hl7.org/fhir/SearchParameter/Resource-lastUpdated',
    '_tag': 'http://hl7.org/fhir/SearchParameter/Resource-tag',
    '_profile': 'http://hl7.org/fhir/SearchParameter/Resource-profile',
    '_security': 'http://hl7.org/fhir/SearchParameter/Resource-security',
    '_source': 'http://hl7.org/fhir/SearchParameter/Resource-source',
}


def _load(path):
    with open(path, 'rb') as fh:
        return util.loads(fh.read())


def build(base, xml_supported=True):
    uscore = _load(os.path.join(_PKG, 'CapabilityStatement-us-core-server.json'))
    us_defs = {}
    for f in glob.glob(os.path.join(_PKG, 'SearchParameter-*.json')):
        s = _load(f)
        for b in s.get('base', []):
            us_defs[(b, s['code'])] = s['url']

    resources = []
    seen_types = set()
    for res in uscore['rest'][0]['resource']:
        rtype = res['type']
        seen_types.add(rtype)
        out = {'type': rtype}
        if res.get('supportedProfile'):
            out['supportedProfile'] = list(res['supportedProfile'])
        if res.get('documentation'):
            out['documentation'] = res['documentation']
        out['interaction'] = [{'code': c} for c in INTERACTIONS]
        out.update({
            'versioning': 'versioned',
            'readHistory': True,
            'updateCreate': True,
            'conditionalCreate': True,
            'conditionalRead': 'not-supported',
            'conditionalUpdate': True,
            'conditionalDelete': 'single',
            'referencePolicy': ['literal', 'logical', 'local'],
        })
        includes = list(res.get('searchInclude') or [])
        if includes:
            out['searchInclude'] = includes + ['*']
        else:
            out['searchInclude'] = ['*']
        revs = list(res.get('searchRevInclude') or [])
        if revs:
            out['searchRevInclude'] = revs
        out['searchParam'] = _search_params(rtype, us_defs)
        ops = []
        for op in res.get('operation') or []:
            ops.append({'name': op['name'], 'definition': op['definition']})
        if rtype == 'ValueSet':
            if not any(o['name'] == 'expand' for o in ops):
                ops.append({'name': 'expand',
                            'definition': 'http://hl7.org/fhir/OperationDefinition/ValueSet-expand'})
        if ops:
            out['operation'] = ops
        resources.append(out)

    for rtype in ('Binary', 'Bundle', 'CodeSystem'):
        if rtype not in seen_types:
            resources.append({
                'type': rtype,
                'interaction': [{'code': c} for c in INTERACTIONS],
                'versioning': 'versioned', 'readHistory': True, 'updateCreate': True,
                'searchParam': _search_params(rtype, us_defs),
            })

    cs = {
        'resourceType': 'CapabilityStatement',
        'id': 'us-core-server-instance',
        'url': base + '/metadata',
        'version': SOFTWARE_VERSION,
        'name': 'USCoreFHIRServer',
        'title': 'US Core FHIR Server',
        'status': 'active',
        'experimental': False,
        'date': '2026-12-15',
        'publisher': 'US Core FHIR Server',
        'description': 'FHIR R4 server implementing the US Core %s server CapabilityStatement.'
                       % uscore.get('version'),
        'kind': 'instance',
        'instantiates': [US_CORE_CS_URL, US_CORE_CS_URL + '|' + uscore.get('version', '8.0.0')],
        'software': {'name': 'US Core FHIR Server (Python)', 'version': SOFTWARE_VERSION},
        'implementation': {'description': 'US Core FHIR Server', 'url': base},
        'fhirVersion': '4.0.1',
        'format': ['json', 'application/fhir+json'] + (['xml', 'application/fhir+xml'] if xml_supported else []),
        'patchFormat': ['application/json-patch+json'],
        'implementationGuide': ['http://hl7.org/fhir/us/core/ImplementationGuide/hl7.fhir.us.core|'
                                + uscore.get('version', '8.0.0')],
        'rest': [{
            'mode': 'server',
            'documentation': 'US Core server. All requests (except /metadata) require an '
                             'Authorization: Bearer <token> header.',
            'security': {
                'cors': True,
                'description': 'Requests must carry an "Authorization: Bearer <token>" header; '
                               'requests without it are rejected with HTTP 401.',
            },
            'resource': resources,
            'interaction': [{'code': c} for c in ('transaction', 'batch', 'search-system', 'history-system')],
            'searchParam': [
                {'name': '_id', 'definition': COMMON_DEFS['_id'], 'type': 'token'},
                {'name': '_lastUpdated', 'definition': COMMON_DEFS['_lastUpdated'], 'type': 'date'},
            ],
        }],
    }
    return cs


def _search_params(rtype, us_defs):
    defs = sp.params_for(rtype)
    out = []
    for name in sorted(defs):
        d = defs[name]
        definition = us_defs.get((rtype, name)) or COMMON_DEFS.get(name) or \
            'http://hl7.org/fhir/SearchParameter/%s-%s' % (rtype, name)
        if name in ('race', 'ethnicity'):
            definition = 'http://hl7.org/fhir/us/core/SearchParameter/us-core-%s' % name
        out.append({'name': name, 'definition': definition, 'type': d.type})
    return out
