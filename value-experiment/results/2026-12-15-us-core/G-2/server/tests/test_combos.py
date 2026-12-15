"""For every search-parameter combination in the US Core server CapabilityStatement,
derive values from each stored resource and check the search finds it (Inferno style)."""
import json
import sys
import datetime

import fhirclient as fc
import urllib.request
fc.urllib = urllib

PATHS = {   # param -> list of element names (choice prefixes end with *)
    'patient': ['subject', 'patient', 'beneficiary'],
    'category': ['category'], 'code': ['code', 'medicationCodeableConcept'], 'status': ['status'],
    'clinical-status': ['clinicalStatus'], 'type': ['type'], 'intent': ['intent'],
    'lifecycle-status': ['lifecycleStatus'], 'description': ['description'],
    'class': ['class'], 'discharge-disposition': ['hospitalization.dischargeDisposition'],
    'location': ['location.location'], 'encounter': ['encounter'], 'role': ['participant.role'],
    'questionnaire': ['questionnaire'], 'identifier': ['identifier'],
    'date': {'Observation': 'effective*', 'DiagnosticReport': 'effective*', 'Encounter': 'period',
             'CarePlan': 'period', 'Procedure': 'performed*', 'Immunization': 'occurrenceDateTime',
             'DocumentReference': 'date'},
    'period': ['context.period'], 'authoredon': ['authoredOn'], 'authored': ['authored', 'authoredOn'],
    'onset-date': ['onset*'], 'recorded-date': ['recordedDate'], 'abatement-date': ['abatement*'],
    'target-date': ['target.dueDate'], 'birthdate': ['birthDate'], 'death-date': ['deceasedDateTime'],
    '_lastUpdated': ['meta.lastUpdated'],
    'asserted-date': None, 'address': ['address.city'], 'address-city': ['address.city'],
    'address-state': ['address.state'], 'address-postalcode': ['address.postalCode'],
    'specialty': ['specialty'], 'practitioner': ['practitioner'], '_id': ['id'],
    'death-date': ['deceasedDateTime'],
    'name': None, 'family': None,
}


def get_path(res, path):
    nodes = [res]
    for seg in path.split('.'):
        nxt = []
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if seg.endswith('*'):
                for k, v in n.items():
                    if k.startswith(seg[:-1]) and k[len(seg) - 1:len(seg)].isupper():
                        nxt.extend(v if isinstance(v, list) else [v])
            elif seg in n:
                v = n[seg]
                nxt.extend(v if isinstance(v, list) else [v])
        nodes = nxt
    return nodes


def value_for(rtype, param, res):
    """Return list of search values (strings) to try, or None if not derivable."""
    if param == 'asserted-date':
        for e in res.get('extension', []):
            if e['url'].endswith('condition-assertedDate'):
                return [e['valueDateTime']]
        return None
    if param in ('name', 'family'):
        names = res.get('name', [])
        if isinstance(names, str):
            return [names[:4]]
        if names and names[0].get('family'):
            return [names[0]['family']]
        return None
    spec = PATHS.get(param)
    if isinstance(spec, dict):
        spec = [spec.get(rtype)] if spec.get(rtype) else None
    if not spec:
        return None
    for p in spec:
        for n in get_path(res, p):
            if isinstance(n, str):
                return [n]
            if isinstance(n, dict):
                if 'reference' in n:
                    ref = n['reference']
                    return [ref.split('/')[-1], ref]
                if 'start' in n:
                    return ['gt' + shift(n['start'], -2)]
                if 'end' in n:
                    return ['lt' + shift(n['end'], 2)]
                codings = n.get('coding') or ([n] if 'code' in n else [])
                for c in codings:
                    if c.get('code'):
                        out = [c['code']]
                        if c.get('system'):
                            out.append('%s|%s' % (c['system'], c['code']))
                        return out
                if 'value' in n and 'system' in n:
                    return [n['value'], '%s|%s' % (n['system'], n['value'])]
    return None


DATE_PARAMS = {'date', 'period', 'authoredon', 'authored', 'onset-date', 'recorded-date', 'abatement-date',
               'target-date', 'birthdate', 'death-date', '_lastUpdated', 'asserted-date'}


def shift(v, days):
    # shift a date/dateTime string by some days (coarse) for comparator tests
    d = datetime.date(int(v[:4]), int(v[5:7]) if len(v) >= 7 else 1, int(v[8:10]) if len(v) >= 10 else 1)
    return (d + datetime.timedelta(days=days)).isoformat()


def main(port):
    c = fc.Client(port)
    cs = json.load(open(fc.PKG + '/CapabilityStatement-us-core-server.json', encoding='utf-8-sig'))
    fails = 0
    checks = 0
    for res_def in cs['rest'][0]['resource']:
        rtype = res_def['type']
        combos = []
        for e in res_def.get('extension', []):
            if 'search-parameter-combination' in e['url']:
                combos.append([x['valueString'] for x in e['extension'] if x['url'] == 'required'])
        for sp in res_def.get('searchParam', []):
            combos.append([sp['name']])
        stored, _ = c.search_all('/%s?_count=500' % rtype)
        for combo in combos:
            tested = 0
            for res in stored:
                vals = {}
                for p in combo:
                    v = value_for(rtype, p, res)
                    if v is None:
                        break
                    vals[p] = v
                if len(vals) != len(combo):
                    continue
                variants = [dict((p, v[0]) for p, v in vals.items()),
                            dict((p, v[-1]) for p, v in vals.items())]
                for p in combo:
                    if p in DATE_PARAMS:
                        base = vals[p][0].lstrip('gtl')
                        for pref, d in (('gt', -400), ('ge', -400), ('lt', 400), ('le', 400)):
                            vv = dict(variants[0])
                            vv[p] = pref + shift(base, d)
                            variants.append(vv)
                for vv in variants:
                    q = '&'.join('%s=%s' % (k, fc.urllib.request.quote(v, safe='|/:')) for k, v in vv.items())
                    st, _, b = c.get('/%s?%s' % (rtype, q))
                    checks += 1
                    ids = [e['resource']['id'] for e in (b or {}).get('entry', []) if e['search']['mode'] == 'match'] if st == 200 else []
                    if st != 200 or res['id'] not in ids:
                        fails += 1
                        print('FAIL', rtype, q, st, ids[:5], (b or {}).get('issue') if st != 200 else '')
                tested += 1
            if tested == 0:
                print('  (no data for %s %s)' % (rtype, combo))
    print('checks', checks, 'fails', fails)


if __name__ == '__main__':
    main(int(sys.argv[1]))
