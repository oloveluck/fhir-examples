"""FHIR REST semantics, independent of the HTTP transport."""
import base64
import copy
import glob
import os
import re
from urllib.parse import quote, urlsplit, parse_qsl, unquote

from . import capability
from . import jsonpatch
from . import searchparams as sp
from . import terminology
from . import util
from .search import Searcher, parse_criteria, parse_reference, extract, Criterion
from .store import Store, adhoc_entry
from .util import FHIRError

_PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'us-core', 'package')
SUBSETTED = {'system': 'http://terminology.hl7.org/CodeSystem/v3-ObservationValue', 'code': 'SUBSETTED',
             'display': 'subsetted'}
DEFAULT_COUNT = 1000
MAX_COUNT = 10000


class Response(object):
    def __init__(self, status=200, body=None, headers=None):
        self.status = status
        self.body = body          # dict, pre-serialized JSON str, or None
        self.headers = headers or {}


def _load_summary_info():
    summary, mandatory = {}, {}
    for f in glob.glob(os.path.join(_PKG, 'StructureDefinition-*.json')):
        try:
            with open(f, 'rb') as fh:
                sd = util.loads(fh.read())
        except (OSError, ValueError):
            continue
        if sd.get('kind') != 'resource':
            continue
        t = sd.get('type')
        s = summary.setdefault(t, set())
        m = mandatory.setdefault(t, set())
        for el in (sd.get('snapshot') or {}).get('element', []):
            path = el.get('path', '')
            if path.count('.') != 1:
                continue
            name = path.split('.', 1)[1]
            if el.get('isSummary'):
                s.add(name)
            base = el.get('base') or {}
            if base.get('min', 0) >= 1:
                m.add(name)
    return summary, mandatory


def _matches_name(key, names):
    if key in names:
        return True
    for n in names:
        if n.endswith('[x]') and key.startswith(n[:-3]) and key[len(n) - 3:len(n) - 2].isupper():
            return True
    return False


class App(object):
    def __init__(self):
        self.store = Store()
        self.summary_elements, self.mandatory_elements = _load_summary_info()
        self._cs_cache = {}

    # ================================================================== helpers

    @staticmethod
    def check_type(rtype):
        if rtype not in util.R4_RESOURCE_TYPES:
            raise FHIRError(404, "Unknown resource type '%s'" % rtype, 'not-supported')

    @staticmethod
    def check_id(rid):
        if not util.ID_RE.match(rid or ''):
            raise FHIRError(400, "Invalid resource id '%s'" % rid, 'invalid')

    def capability_statement(self, base):
        cs = self._cs_cache.get(base)
        if cs is None:
            cs = capability.build(base)
            self._cs_cache[base] = cs
        return cs

    @staticmethod
    def entry_headers(e, base):
        return {
            'ETag': 'W/"%s"' % e.vid,
            'Last-Modified': util.http_date(e.ts),
            'Location': '%s/%s/%s/_history/%s' % (base, e.type, e.id, e.vid),
        }

    def render(self, e, summary=None, elements=None):
        """Serialized JSON text of an entry's resource, honouring _summary/_elements."""
        if not summary and not elements:
            return e.text
        return util.dumps(self.subset(e.res, summary, elements))

    def subset(self, res, summary=None, elements=None):
        if summary in (None, 'false') and not elements:
            return res
        rtype = res.get('resourceType')
        keep_always = {'resourceType', 'id', 'meta'}
        mand = self.mandatory_elements.get(rtype, set())
        if summary == 'true':
            names = self.summary_elements.get(rtype)
            if names is None:
                out = {k: v for k, v in res.items() if k not in ('text', 'contained')}
            else:
                out = {k: v for k, v in res.items()
                       if k in keep_always or k == 'implicitRules' or
                       _matches_name(k.lstrip('_'), names) or _matches_name(k.lstrip('_'), mand)}
        elif summary == 'text':
            out = {k: v for k, v in res.items()
                   if k in keep_always or k == 'text' or _matches_name(k.lstrip('_'), mand)}
        elif summary == 'data':
            out = {k: v for k, v in res.items() if k != 'text'}
        else:
            out = dict(res)
        if elements:
            names = set(elements) | keep_always
            out = {k: v for k, v in out.items() if k in names or k.lstrip('_') in names}
        meta = copy.deepcopy(out.get('meta') or {})
        tags = meta.get('tag') or []
        if not any(t.get('code') == 'SUBSETTED' for t in tags):
            tags.append(dict(SUBSETTED))
        meta['tag'] = tags
        out['meta'] = meta
        return out

    # ================================================================== read

    def read(self, rtype, rid):
        self.check_type(rtype)
        e = self.store.get(rtype, rid)
        if e is None:
            raise FHIRError(404, 'Resource %s/%s not found' % (rtype, rid), 'not-found')
        if e.deleted:
            raise FHIRError(410, 'Resource %s/%s has been deleted' % (rtype, rid), 'deleted')
        return e

    def vread(self, rtype, rid, vid):
        self.check_type(rtype)
        row = self.store.vread(rtype, rid, int(vid)) if vid.isdigit() else None
        if row is None:
            raise FHIRError(404, 'Version %s of %s/%s not found' % (vid, rtype, rid), 'not-found')
        v, ts, deleted, text = row
        if deleted:
            raise FHIRError(410, 'Version %s of %s/%s is a deletion' % (vid, rtype, rid), 'deleted')
        return v, ts, text

    # ================================================================== write

    def _validate_body(self, rtype, res):
        if not isinstance(res, dict):
            raise FHIRError(400, 'Request body must be a FHIR resource (JSON object)', 'structure')
        if res.get('resourceType') != rtype:
            raise FHIRError(400, "Resource type in body ('%s') does not match the URL ('%s')"
                            % (res.get('resourceType'), rtype), 'invalid')
        if 'id' in res and not (isinstance(res['id'], str) and util.ID_RE.match(res['id'])):
            raise FHIRError(400, 'Invalid resource id %r' % (res.get('id'),), 'invalid')
        meta = res.get('meta')
        if meta is not None and not isinstance(meta, dict):
            raise FHIRError(400, 'Resource.meta must be an object', 'structure')

    def conditional_matches(self, rtype, query, base):
        pairs = parse_qsl(query, keep_blank_values=True)
        criteria, _ = parse_criteria(rtype, pairs, strict=True)
        if not criteria:
            raise FHIRError(400, 'Conditional request has no search criteria', 'invalid')
        return Searcher(self.store, base).run(rtype, criteria)

    def create(self, rtype, res, base, if_none_exist=None, rid=None):
        """Returns (entry, created)."""
        self.check_type(rtype)
        if isinstance(res, dict):
            res = {k: v for k, v in res.items() if k != 'id'}   # POST ignores any client id
        self._validate_body(rtype, res)
        if if_none_exist:
            q = if_none_exist.split('?', 1)[1] if '?' in if_none_exist else if_none_exist
            found = self.conditional_matches(rtype, q, base)
            if len(found) == 1:
                return found[0], False
            if len(found) > 1:
                raise FHIRError(412, 'Conditional create matched %d resources' % len(found), 'duplicate')
        res = copy.deepcopy(res)
        rid = rid or util.new_id()
        res['id'] = rid
        return self.store.write(rtype, rid, res, 'POST'), True

    def update(self, rtype, rid, res, base, if_match=None, lenient_id=True):
        self.check_type(rtype)
        self.check_id(rid)
        self._validate_body(rtype, res)
        if 'id' not in res:
            if not lenient_id:
                raise FHIRError(400, 'Resource in body has no id', 'invalid')
        elif res['id'] != rid:
            raise FHIRError(400, "Resource id in body ('%s') does not match the URL ('%s')"
                            % (res['id'], rid), 'invalid')
        prev = self.store.get(rtype, rid)
        if if_match:
            m = re.match(r'^(?:W/)?"?([^"]*)"?$', if_match.strip())
            want = m.group(1) if m else if_match
            if prev is None or prev.deleted or str(prev.vid) != want:
                raise FHIRError(412, 'Version conflict: If-Match %s does not match current version %s'
                                % (if_match, prev.vid if prev else 'none'), 'conflict')
        res = copy.deepcopy(res)
        res['id'] = rid
        created = prev is None or prev.deleted
        return self.store.write(rtype, rid, res, 'PUT'), created

    def conditional_update(self, rtype, query, res, base):
        found = self.conditional_matches(rtype, query, base)
        if len(found) > 1:
            raise FHIRError(412, 'Conditional update matched %d resources' % len(found), 'multiple-matches')
        if len(found) == 1:
            tgt = found[0]
            if res.get('id') and res['id'] != tgt.id:
                raise FHIRError(400, 'Resource id in body does not match the matched resource', 'invalid')
            return self.update(rtype, tgt.id, res, base)
        if res.get('id'):
            existing = self.store.get(rtype, res['id'])
            if existing is not None and not existing.deleted:
                raise FHIRError(409, 'Resource %s/%s exists but does not match the condition'
                                % (rtype, res['id']), 'conflict')
            return self.update(rtype, res['id'], res, base)
        return self.create(rtype, res, base)

    def patch(self, rtype, rid, ops, base, if_match=None):
        e = self.read(rtype, rid)
        if isinstance(ops, dict) and ops.get('resourceType') == 'Parameters':
            raise FHIRError(415, 'FHIRPath Patch is not supported; use JSON Patch', 'not-supported')
        newres = jsonpatch.apply(e.res, ops)
        if not isinstance(newres, dict) or newres.get('resourceType') != rtype or newres.get('id') != rid:
            raise FHIRError(422, 'Patch may not change resourceType or id', 'processing')
        return self.update(rtype, rid, newres, base, if_match)

    def delete(self, rtype, rid):
        self.check_type(rtype)
        e = self.store.get(rtype, rid)
        if e is None:
            raise FHIRError(404, 'Resource %s/%s not found' % (rtype, rid), 'not-found')
        return self.store.delete(rtype, rid)

    def conditional_delete(self, rtype, query, base):
        found = self.conditional_matches(rtype, query, base)
        if len(found) > 1:
            raise FHIRError(412, 'Conditional delete matched %d resources' % len(found), 'multiple-matches')
        for e in found:
            self.store.delete(rtype, e.id)
        return len(found)

    # ================================================================== search

    def _query_string(self, pairs):
        return '&'.join('%s=%s' % (quote(k, safe=':._-'), quote(v, safe=':|,/._-$')) for k, v in pairs)

    def search(self, rtype, pairs, base, lenient=False, compartment=None, path=None):
        """Type-level (or compartment) search. Returns Response with a searchset Bundle."""
        self.check_type(rtype)
        ignored = []
        criteria, control = parse_criteria(rtype, pairs, strict=not lenient, ignored=ignored)
        searcher = Searcher(self.store, base)

        def ctl(name, default=None):
            v = control.get(name)
            return v[-1][1] if v else default

        count = ctl('_count')
        if count is not None:
            if not re.match(r'^\d+$', count):
                raise FHIRError(400, "Invalid _count value '%s'" % count, 'invalid')
            count = min(int(count), MAX_COUNT)
        else:
            count = DEFAULT_COUNT
        offset = ctl('_offset', '0')
        if not re.match(r'^\d+$', offset):
            raise FHIRError(400, "Invalid _offset value '%s'" % offset, 'invalid')
        offset = int(offset)
        summary = ctl('_summary')
        if summary is not None and summary not in ('true', 'false', 'text', 'data', 'count'):
            raise FHIRError(400, "Invalid _summary value '%s'" % summary, 'invalid')
        elements = None
        if ctl('_elements'):
            elements = [x.strip() for x in ctl('_elements').split(',') if x.strip()]
        total_mode = ctl('_total', 'accurate')
        if total_mode not in ('none', 'estimate', 'accurate'):
            raise FHIRError(400, "Invalid _total value '%s'" % total_mode, 'invalid')
        includes = [(n, v) for n, v in control.get('_include', [])]
        revincludes = [(n, v) for n, v in control.get('_revinclude', [])]
        for n, v in includes + revincludes:
            mod = n.split(':', 1)[1] if ':' in n else None
            if mod not in (None, 'iterate', 'recurse'):
                raise FHIRError(400, "Invalid modifier on %s" % n, 'invalid')
            for one in v.split(','):
                Searcher.parse_include(one)
        includes = [(n, one) for n, v in includes for one in v.split(',')]
        revincludes = [(n, one) for n, v in revincludes for one in v.split(',')]

        matches = searcher.run(rtype, criteria)
        if compartment is not None:
            ctype, cid = compartment
            allowed = self._compartment_ids(rtype, ctype, cid, searcher)
            matches = [e for e in matches if e.id in allowed]
        if ctl('_sort'):
            matches = searcher.sort(rtype, matches, ctl('_sort'))
        total = len(matches)

        if summary == 'count':
            page = []
        else:
            page = matches[offset:offset + count]
        included = searcher.includes(page, includes, revincludes, rtype) if page else []

        # links
        used = [(k, v) for k, v in pairs if k.split(':', 1)[0] not in ('_offset', '_format', '_pretty')
                and k not in ignored]
        self_path = path or ('%s/%s' % (base, rtype))
        links = [{'relation': 'self', 'url': self_path + ('?' + self._query_string(used) if used else '')}]
        if summary != 'count' and count > 0:
            nocount = [(k, v) for k, v in used if k != '_count']

            def link(rel, off):
                q = nocount + [('_count', str(count))] + ([('_offset', str(off))] if off else [])
                links.append({'relation': rel, 'url': self_path + '?' + self._query_string(q)})
            link('first', 0)
            if offset > 0:
                link('previous', max(0, offset - count))
            if offset + count < total:
                link('next', offset + count)
            last = ((total - 1) // count) * count if total else 0
            link('last', last)

        bundle = {
            'resourceType': 'Bundle',
            'id': util.new_id(),
            'meta': {'lastUpdated': util.now_instant()},
            'type': 'searchset',
        }
        if total_mode != 'none':
            bundle['total'] = total
        bundle['link'] = links
        parts = []
        for e in page:
            parts.append('{"fullUrl":%s,"resource":%s,"search":{"mode":"match"}}' % (
                util.dumps('%s/%s/%s' % (base, e.type, e.id)), self.render(e, summary, elements)))
        for e in included:
            parts.append('{"fullUrl":%s,"resource":%s,"search":{"mode":"include"}}' % (
                util.dumps('%s/%s/%s' % (base, e.type, e.id)), self.render(e, summary, elements)))
        if ignored:
            oo = util.operation_outcome('Unknown search parameters were ignored: ' + ', '.join(ignored),
                                        'not-supported', 'warning')
            parts.append('{"resource":%s,"search":{"mode":"outcome"}}' % util.dumps(oo))
        text = util.dumps(bundle)
        if parts:
            text = text[:-1] + ',"entry":[' + ','.join(parts) + ']}'
        return Response(200, text)

    def _compartment_ids(self, rtype, ctype, cid, searcher):
        if ctype != 'Patient':
            raise FHIRError(400, 'Only the Patient compartment is supported', 'not-supported')
        params = sp.PATIENT_COMPARTMENT.get(rtype)
        if rtype == 'Patient':
            ids = {cid}
        else:
            ids = set()
        if not params:
            if rtype == 'Patient':
                return ids
            raise FHIRError(400, '%s is not in the Patient compartment' % rtype, 'invalid')
        for p in params:
            crit, _ = parse_criteria(rtype, [(p, 'Patient/' + cid)])
            for e in searcher.run(rtype, crit):
                ids.add(e.id)
        return ids

    def system_search(self, pairs, base, lenient=False):
        types = None
        rest = []
        for k, v in pairs:
            if k == '_type':
                types = (types or []) + [t for t in v.split(',') if t]
            else:
                rest.append((k, v))
        if not types:
            raise FHIRError(400, 'System-level search requires the _type parameter', 'invalid')
        for t in types:
            self.check_type(t)
        all_parts = []
        total = 0
        for t in types:
            r = self.search(t, rest, base, lenient=True)
            b = util.loads(r.body)
            total += b.get('total', 0)
            all_parts.extend(x for x in b.get('entry', []) if x.get('search', {}).get('mode') != 'outcome')
        bundle = {'resourceType': 'Bundle', 'id': util.new_id(), 'meta': {'lastUpdated': util.now_instant()},
                  'type': 'searchset', 'total': total,
                  'link': [{'relation': 'self', 'url': base + '/?' + self._query_string(pairs)}],
                  'entry': all_parts}
        return Response(200, bundle)

    # ================================================================== history

    def history(self, base, rtype=None, rid=None, pairs=()):
        if rtype:
            self.check_type(rtype)
        if rid and self.store.get(rtype, rid) is None:
            raise FHIRError(404, 'Resource %s/%s not found' % (rtype, rid), 'not-found')
        q = dict(pairs)
        since = at = None
        try:
            if q.get('_since'):
                since = util.date_range(q['_since'].replace(' ', '+'))[0]
            if q.get('_at'):
                at = util.date_range(q['_at'].replace(' ', '+'))[1]
        except ValueError:
            raise FHIRError(400, 'Invalid _since/_at value', 'invalid')
        count = q.get('_count')
        if count is not None and not count.isdigit():
            raise FHIRError(400, "Invalid _count value '%s'" % count, 'invalid')
        count = int(count) if count is not None else DEFAULT_COUNT
        offset = q.get('_offset', '0')
        offset = int(offset) if offset.isdigit() else 0
        rows = self.store.history(rtype, rid, since, at)
        total = len(rows)
        page = rows[offset:offset + count]
        path = base + ('/' + rtype if rtype else '') + ('/' + rid if rid else '') + '/_history'
        links = [{'relation': 'self', 'url': path + ('?' + self._query_string(list(pairs)) if pairs else '')}]
        if offset + count < total:
            nxt = [(k, v) for k, v in pairs if k not in ('_offset', '_count')]
            nxt += [('_count', str(count)), ('_offset', str(offset + count))]
            links.append({'relation': 'next', 'url': path + '?' + self._query_string(nxt)})
        bundle = {'resourceType': 'Bundle', 'id': util.new_id(), 'meta': {'lastUpdated': util.now_instant()},
                  'type': 'history', 'total': total, 'link': links}
        parts = []
        for t, i, vid, ts, method, deleted, text in page:
            full = util.dumps('%s/%s/%s' % (base, t, i))
            if deleted:
                req = {'method': 'DELETE', 'url': '%s/%s' % (t, i)}
                resp = {'status': '204 No Content', 'lastModified': ts}
                parts.append('{"fullUrl":%s,"request":%s,"response":%s}' % (full, util.dumps(req), util.dumps(resp)))
            else:
                if method == 'POST':
                    req = {'method': 'POST', 'url': t}
                    status = '201 Created'
                else:
                    req = {'method': 'PUT', 'url': '%s/%s' % (t, i)}
                    status = '201 Created' if vid == 1 else '200 OK'
                resp = {'status': status, 'etag': 'W/"%s"' % vid, 'lastModified': ts}
                parts.append('{"fullUrl":%s,"resource":%s,"request":%s,"response":%s}' % (
                    full, text, util.dumps(req), util.dumps(resp)))
        text = util.dumps(bundle)
        if parts:
            text = text[:-1] + ',"entry":[' + ','.join(parts) + ']}'
        return Response(200, text)

    # ================================================================== operations

    def op_params(self, pairs, body):
        """Merge query parameters and a Parameters body into {name: [values]}."""
        out = {}
        for k, v in pairs:
            out.setdefault(k, []).append(v)
        if isinstance(body, dict) and body.get('resourceType') == 'Parameters':
            for p in body.get('parameter') or []:
                name = p.get('name')
                for k, v in p.items():
                    if k.startswith('value'):
                        if k == 'valueCoding' and isinstance(v, dict):
                            v = '%s|%s' % (v.get('system', ''), v.get('code', ''))
                        elif isinstance(v, bool):
                            v = 'true' if v else 'false'
                        out.setdefault(name, []).append(v if isinstance(v, str) else str(v))
                    elif k == 'resource':
                        out.setdefault(name, []).append(v)
        elif body is not None:
            raise FHIRError(400, 'Operation body must be a Parameters resource', 'invalid')
        return out

    def op_docref(self, params, base):
        pats = params.get('patient')
        if not pats or not pats[0]:
            raise FHIRError(400, "The 'patient' parameter is required for $docref", 'required')
        pid = pats[0]
        if pid.startswith(base + '/'):
            pid = pid[len(base) + 1:]
        if pid.startswith('Patient/'):
            pid = pid[len('Patient/'):]
        start = end = None
        try:
            if params.get('start'):
                start = util.date_range(params['start'][0].replace(' ', '+'))[0]
            if params.get('end'):
                end = util.date_range(params['end'][0].replace(' ', '+'))[1]
        except ValueError:
            raise FHIRError(400, 'Invalid start/end date for $docref', 'invalid')
        on_demand = (params.get('on-demand') or ['false'])[0]
        if on_demand not in ('true', 'false'):
            raise FHIRError(400, "Invalid on-demand value '%s'" % on_demand, 'invalid')
        types = params.get('type') or []
        profiles = params.get('profile') or []
        searcher = Searcher(self.store, base)
        crit, _ = parse_criteria('DocumentReference', [('patient', 'Patient/' + pid)])
        docs = searcher.run('DocumentReference', crit)
        if types:
            tcrit, _ = parse_criteria('DocumentReference', [('type', ','.join(types))])
            docs = [d for d in docs if searcher.matches(d, tcrit)]
        if profiles:
            docs = [d for d in docs if any(p.split('|')[0] in [x.split('|')[0] for x in
                                                              (d.res.get('meta') or {}).get('profile', [])]
                                           for p in profiles)]
        docs = [d for d in docs if d.res.get('status') != 'entered-in-error']
        if start is not None or end is not None:
            lo = start if start is not None else float('-inf')
            hi = end if end is not None else float('inf')
            pdef = sp.params_for('DocumentReference')['period']
            ddef = sp.params_for('DocumentReference')['date']
            kept = []
            for d in docs:
                ranges = extract(d, pdef) or extract(d, ddef)
                if any(rl < hi and rh > lo for rl, rh in ranges):
                    kept.append(d)
            docs = kept
        if on_demand == 'true':
            docs = []   # this server does not generate on-demand documents
        bundle = {'resourceType': 'Bundle', 'id': util.new_id(), 'meta': {'lastUpdated': util.now_instant()},
                  'type': 'searchset', 'total': len(docs),
                  'link': [{'relation': 'self', 'url': base + '/DocumentReference/$docref?patient=' + quote(pid)}]}
        parts = ['{"fullUrl":%s,"resource":%s,"search":{"mode":"match"}}' % (
            util.dumps('%s/DocumentReference/%s' % (base, d.id)), d.text) for d in docs]
        text = util.dumps(bundle)
        if parts:
            text = text[:-1] + ',"entry":[' + ','.join(parts) + ']}'
        return Response(200, text)

    def op_expand(self, params, base, rid=None):
        vs = None
        if rid:
            vs = self.read('ValueSet', rid).res
        elif params.get('valueSet') and isinstance(params['valueSet'][0], dict):
            vs = params['valueSet'][0]
        elif params.get('url'):
            vs = terminology.find_valueset(params['url'][0], self.store)
            if vs is None:
                raise FHIRError(404, "Value set '%s' is not known to this server" % params['url'][0], 'not-found')
        else:
            raise FHIRError(400, "$expand requires 'url', 'valueSet' or an instance id", 'required')
        try:
            offset = int((params.get('offset') or ['0'])[0])
            count = params.get('count')
            count = int(count[0]) if count else None
        except ValueError:
            raise FHIRError(400, 'Invalid offset/count', 'invalid')
        flt = (params.get('filter') or [None])[0]
        return Response(200, terminology.expand(vs, self.store, flt, offset, count))

    def op_everything(self, pid, base):
        pat = self.read('Patient', pid)
        searcher = Searcher(self.store, base)
        seen = {('Patient', pid)}
        out = [pat]
        for rtype in sorted(sp.PATIENT_COMPARTMENT):
            if rtype == 'Patient':
                continue
            for i in sorted(self._compartment_ids(rtype, 'Patient', pid, searcher)):
                e = self.store.live(rtype, i)
                if e is not None and (rtype, i) not in seen:
                    seen.add((rtype, i))
                    out.append(e)
        # referenced resources (one level)
        extra = searcher.includes(out, [('_include', '*')], [], 'Patient')
        for e in extra:
            if (e.type, e.id) not in seen:
                seen.add((e.type, e.id))
                out.append(e)
        bundle = {'resourceType': 'Bundle', 'id': util.new_id(), 'meta': {'lastUpdated': util.now_instant()},
                  'type': 'searchset', 'total': len(out),
                  'link': [{'relation': 'self', 'url': '%s/Patient/%s/$everything' % (base, pid)}]}
        parts = ['{"fullUrl":%s,"resource":%s,"search":{"mode":"match"}}' % (
            util.dumps('%s/%s/%s' % (base, e.type, e.id)), e.text) for e in out]
        text = util.dumps(bundle)
        text = text[:-1] + ',"entry":[' + ','.join(parts) + ']}'
        return Response(200, text)

    # ================================================================== transaction / batch

    def bundle(self, bundle, base, prefer_return='representation'):
        if not isinstance(bundle, dict) or bundle.get('resourceType') != 'Bundle':
            raise FHIRError(400, 'POST to the base URL requires a Bundle', 'invalid')
        btype = bundle.get('type')
        if btype not in ('transaction', 'batch'):
            raise FHIRError(400, "Bundle type must be 'transaction' or 'batch' (got '%s')" % btype, 'invalid')
        entries = bundle.get('entry') or []
        if not isinstance(entries, list):
            raise FHIRError(400, 'Bundle.entry must be an array', 'structure')
        is_tx = btype == 'transaction'
        if is_tx:
            self.store.begin()
            try:
                results = self._process_entries(entries, base, True, prefer_return)
            except Exception:
                self.store.rollback()
                raise
            self.store.commit()
        else:
            results = self._process_entries(entries, base, False, prefer_return)
        out = {'resourceType': 'Bundle', 'id': util.new_id(), 'meta': {'lastUpdated': util.now_instant()},
               'type': 'transaction-response' if is_tx else 'batch-response',
               'link': [{'relation': 'self', 'url': base}], 'entry': results}
        return Response(200, out)

    def _parse_entry_url(self, url, base):
        if url is None:
            raise FHIRError(400, 'Bundle entry is missing request.url', 'required')
        if url.startswith(base + '/'):
            url = url[len(base) + 1:]
        elif '://' in url:
            # absolute URL on another base: keep the part starting at the resource type
            parts = urlsplit(url)
            psegs = [s for s in parts.path.split('/') if s]
            for k, s in enumerate(psegs):
                if s in util.R4_RESOURCE_TYPES:
                    psegs = psegs[k:]
                    break
            url = '/'.join(psegs) + ('?' + parts.query if parts.query else '')
        url = url.lstrip('/')
        path, _, query = url.partition('?')
        segs = [unquote(s) for s in path.split('/') if s]
        return segs, query

    def _process_entries(self, entries, base, is_tx, prefer_return):
        n = len(entries)
        results = [None] * n
        mapping = {}          # fullUrl -> "Type/id"
        plans = [None] * n    # per entry: dict(method, type, id, query, resource, ...)
        errors = [None] * n

        # ---- pass 1: work out the identity of every entry
        for i, ent in enumerate(entries):
            try:
                if not isinstance(ent, dict):
                    raise FHIRError(400, 'Bundle entry %d is not an object' % i, 'structure')
                req = ent.get('request') or {}
                method = (req.get('method') or '').upper()
                if method not in ('GET', 'HEAD', 'POST', 'PUT', 'DELETE', 'PATCH'):
                    raise FHIRError(400, 'Bundle entry %d has an invalid request.method %r'
                                    % (i, req.get('method')), 'invalid')
                segs, query = self._parse_entry_url(req.get('url'), base)
                res = ent.get('resource')
                full = ent.get('fullUrl')
                plan = {'method': method, 'segs': segs, 'query': query, 'res': res, 'full': full,
                        'req': req}
                if method == 'POST' and len(segs) == 1 and segs[0] != '_search':
                    rtype = segs[0]
                    self.check_type(rtype)
                    if not isinstance(res, dict):
                        raise FHIRError(400, 'Bundle entry %d (POST) has no resource' % i, 'required')
                    plan['type'] = rtype
                    existing = None
                    if req.get('ifNoneExist'):
                        q = req['ifNoneExist']
                        q = q.split('?', 1)[1] if '?' in q else q
                        found = self.conditional_matches(rtype, q, base)
                        if len(found) > 1:
                            raise FHIRError(412, 'Conditional create in entry %d matched %d resources'
                                            % (i, len(found)), 'duplicate')
                        if found:
                            existing = found[0]
                    if existing is not None:
                        plan['existing'] = existing
                        plan['id'] = existing.id
                    else:
                        plan['id'] = util.new_id()
                elif method in ('PUT', 'PATCH') and len(segs) == 2:
                    plan['type'], plan['id'] = segs
                    self.check_type(segs[0])
                    self.check_id(segs[1])
                elif method in ('PUT', 'PATCH') and len(segs) == 1 and query:
                    rtype = segs[0]
                    self.check_type(rtype)
                    plan['type'] = rtype
                    found = self.conditional_matches(rtype, query, base)
                    if len(found) > 1:
                        raise FHIRError(412, 'Conditional update in entry %d matched %d resources'
                                        % (i, len(found)), 'multiple-matches')
                    if found:
                        plan['id'] = found[0].id
                    elif method == 'PATCH':
                        raise FHIRError(404, 'Conditional patch in entry %d matched no resource' % i, 'not-found')
                    elif isinstance(res, dict) and res.get('id'):
                        plan['id'] = res['id']
                    else:
                        plan['id'] = util.new_id()
                        plan['created_by_condition'] = True
                elif method == 'DELETE':
                    if len(segs) == 2:
                        plan['type'], plan['id'] = segs
                    elif len(segs) == 1 and query:
                        plan['type'] = segs[0]
                    else:
                        raise FHIRError(400, 'Invalid DELETE url in entry %d' % i, 'invalid')
                    self.check_type(plan['type'])
                elif method in ('GET', 'HEAD') or (method == 'POST'):
                    pass
                else:
                    raise FHIRError(400, 'Unsupported request in entry %d: %s %s'
                                    % (i, method, req.get('url')), 'not-supported')
                if plan.get('type') and plan.get('id') and method in ('POST', 'PUT', 'PATCH'):
                    target = '%s/%s' % (plan['type'], plan['id'])
                    if full:
                        mapping[full] = target
                    if isinstance(res, dict) and res.get('id') and method == 'POST' and full is None:
                        pass
                plans[i] = plan
            except FHIRError as e:
                if is_tx:
                    raise
                errors[i] = e

        # ---- pass 2: rewrite references to bundle entries
        for i, plan in enumerate(plans):
            if plan is None or not isinstance(plan.get('res'), dict):
                continue
            try:
                full = plan.get('full') or ''
                entry_base = None
                m = re.match(r'^(.*)/[A-Z][A-Za-z]+/[A-Za-z0-9\-\.]{1,64}$', full)
                if m and '://' in full:
                    entry_base = m.group(1)
                plan['res'] = self._rewrite(copy.deepcopy(plan['res']), mapping, entry_base, base, plans)
            except FHIRError as e:
                if is_tx:
                    raise
                errors[i] = e
                plans[i] = None

        # ---- pass 3: execute DELETE, POST, PUT/PATCH, GET
        order = {'DELETE': 0, 'POST': 1, 'PUT': 2, 'PATCH': 2, 'GET': 3, 'HEAD': 3}
        idxs = sorted(range(n), key=lambda k: (order.get((plans[k] or {}).get('method'), 4), k))
        for i in idxs:
            plan = plans[i]
            if errors[i] is not None:
                results[i] = self._error_entry(errors[i])
                continue
            try:
                results[i] = self._execute(plan, base, prefer_return)
            except FHIRError as e:
                if is_tx:
                    e.message = 'Transaction failed on entry %d: %s' % (i, e.message)
                    raise
                results[i] = self._error_entry(e)
        return results

    @staticmethod
    def _error_entry(e):
        return {'response': {'status': '%d %s' % (e.status, _REASONS.get(e.status, '')),
                             'outcome': e.outcome()}}

    def _rewrite(self, obj, mapping, entry_base, base, plans):
        def fix(ref):
            if not isinstance(ref, str):
                return ref
            if ref in mapping:
                return mapping[ref]
            if '?' in ref and not ref.startswith('#') and re.match(r'^[A-Z][A-Za-z]+\?', ref):
                return self._resolve_conditional_ref(ref, base, plans)
            hist = ''
            core = ref
            mh = re.match(r'^(.*?)(/_history/[^/]+)$', ref)
            if mh:
                core, hist = mh.group(1), mh.group(2)
                if core in mapping:
                    return mapping[core]
            if entry_base and re.match(r'^[A-Z][A-Za-z]+/[A-Za-z0-9\-\.]{1,64}$', core):
                absu = entry_base + '/' + core
                if absu in mapping:
                    return mapping[absu]
            if core.startswith(base + '/'):
                return core[len(base) + 1:] + hist
            return ref

        def walk(o):
            if isinstance(o, dict):
                for k, v in list(o.items()):
                    if k == 'reference' and isinstance(v, str):
                        o[k] = fix(v)
                    elif k == 'div' and isinstance(v, str):
                        for key, val in mapping.items():
                            if key.startswith('urn:') and key in v:
                                v = v.replace(key, val)
                        o[k] = v
                    elif isinstance(v, str):
                        if v.startswith('urn:') and v in mapping:
                            o[k] = mapping[v]
                    else:
                        walk(v)
            elif isinstance(o, list):
                for j, v in enumerate(o):
                    if isinstance(v, str):
                        if v.startswith('urn:') and v in mapping:
                            o[j] = mapping[v]
                    else:
                        walk(v)
        walk(obj)
        return obj

    def _resolve_conditional_ref(self, ref, base, plans):
        rtype, query = ref.split('?', 1)
        self.check_type(rtype)
        found = {e.id for e in self.conditional_matches(rtype, query, base)}
        # also consider resources being created/updated in this bundle
        pairs = parse_qsl(query, keep_blank_values=True)
        crit, _ = parse_criteria(rtype, pairs)
        searcher = Searcher(self.store, base)
        for p in plans:
            if p and p.get('type') == rtype and isinstance(p.get('res'), dict) and p.get('id') \
                    and p['method'] in ('POST', 'PUT'):
                tmp = copy.deepcopy(p['res'])
                tmp['id'] = p['id']
                if searcher.matches(adhoc_entry(tmp), crit):
                    found.add(p['id'])
        if len(found) == 1:
            return '%s/%s' % (rtype, found.pop())
        if not found:
            raise FHIRError(400, "Conditional reference '%s' did not match any resource" % ref, 'not-found')
        raise FHIRError(412, "Conditional reference '%s' matched %d resources" % (ref, len(found)),
                        'multiple-matches')

    def _entry_result(self, e, status, base, prefer_return):
        out = {}
        if e is not None:
            out['fullUrl'] = '%s/%s/%s' % (base, e.type, e.id)
            if prefer_return != 'minimal' and not e.deleted:
                out['resource'] = e.res
        resp = {'status': status}
        if e is not None:
            resp['location'] = '%s/%s/_history/%s' % (e.type, e.id, e.vid)
            resp['etag'] = 'W/"%s"' % e.vid
            resp['lastModified'] = e.ts
        out['response'] = resp
        return out

    def _execute(self, plan, base, prefer_return):
        method = plan['method']
        req = plan['req']
        if method == 'POST':
            segs = plan['segs']
            if plan.get('type'):
                if plan.get('existing') is not None:
                    return self._entry_result(plan['existing'], '200 OK', base, prefer_return)
                e, _ = self.create(plan['type'], plan['res'], base, rid=plan['id'])
                return self._entry_result(e, '201 Created', base, prefer_return)
            if len(segs) == 2 and segs[1] == '_search':
                r = self.search(segs[0], parse_qsl(plan['query'], keep_blank_values=True), base)
                return {'resource': util.loads(r.body), 'response': {'status': '200 OK'}}
            raise FHIRError(400, 'Unsupported POST url in bundle: %s' % req.get('url'), 'not-supported')
        if method == 'PUT':
            if not isinstance(plan.get('res'), dict):
                raise FHIRError(400, 'PUT entry has no resource', 'required')
            res = plan['res']
            if res.get('id') and res['id'] != plan['id'] and not plan['query']:
                raise FHIRError(400, "Resource id '%s' does not match request url id '%s'"
                                % (res['id'], plan['id']), 'invalid')
            res = dict(res)
            res['id'] = plan['id']
            e, created = self.update(plan['type'], plan['id'], res, base, req.get('ifMatch'))
            return self._entry_result(e, '201 Created' if created else '200 OK', base, prefer_return)
        if method == 'PATCH':
            ops = plan.get('res')
            if isinstance(ops, dict) and ops.get('resourceType') == 'Binary':
                try:
                    ops = util.loads(base64.b64decode(ops.get('data', '')))
                except (ValueError, TypeError):
                    raise FHIRError(400, 'Invalid JSON Patch in Binary', 'invalid')
            e, _ = self.patch(plan['type'], plan['id'], ops, base, req.get('ifMatch'))
            return self._entry_result(e, '200 OK', base, prefer_return)
        if method == 'DELETE':
            if plan.get('id'):
                e = self.store.get(plan['type'], plan['id'])
                if e is not None and not e.deleted:
                    self.store.delete(plan['type'], plan['id'])
                return {'response': {'status': '204 No Content'}}
            self.conditional_delete(plan['type'], plan['query'], base)
            return {'response': {'status': '204 No Content'}}
        # GET / HEAD
        segs, query = plan['segs'], plan['query']
        r = self.dispatch_get(segs, parse_qsl(query, keep_blank_values=True), base)
        body = r.body
        if isinstance(body, str):
            body = util.loads(body)
        out = {'response': {'status': '%d %s' % (r.status, _REASONS.get(r.status, ''))}}
        if r.headers.get('ETag'):
            out['response']['etag'] = r.headers['ETag']
        if method == 'GET':
            out['resource'] = body
        return out

    # ================================================================== GET dispatch (shared)

    def dispatch_get(self, segs, pairs, base, lenient=False, full_path=None):
        n = len(segs)
        if n == 0:
            return self.system_search(pairs, base, lenient)
        if segs[0] == 'metadata' and n == 1:
            return Response(200, self.capability_statement(base))
        if segs[0] == '_history' and n == 1:
            return self.history(base, pairs=pairs)
        rtype = segs[0]
        self.check_type(rtype)
        summary = dict(pairs).get('_summary')
        elements = dict(pairs).get('_elements')
        elements = [x.strip() for x in elements.split(',')] if elements else None
        if n == 1 or (n == 2 and segs[1] == '_search'):
            return self.search(rtype, pairs, base, lenient)
        if n == 2 and segs[1] == '_history':
            return self.history(base, rtype, pairs=pairs)
        if n == 2 and segs[1].startswith('$'):
            return self.operation(rtype, None, segs[1], pairs, None, base)
        if n == 2:
            self.check_id(segs[1])
            e = self.read(rtype, segs[1])
            hdrs = self.entry_headers(e, base)
            del hdrs['Location']
            if summary or elements:
                return Response(200, self.subset(e.res, summary, elements), hdrs)
            return Response(200, e.text, hdrs)
        if n == 3 and segs[2] == '_history':
            return self.history(base, rtype, segs[1], pairs=pairs)
        if n == 3 and segs[2].startswith('$'):
            return self.operation(rtype, segs[1], segs[2], pairs, None, base)
        if n == 3 and rtype == 'Patient':
            self.check_type(segs[2])
            return self.search(segs[2], pairs, base, lenient, compartment=('Patient', segs[1]),
                               path='%s/Patient/%s/%s' % (base, segs[1], segs[2]))
        if n == 4 and segs[2] == '_history':
            vid, ts, text = self.vread(rtype, segs[1], segs[3])
            hdrs = {'ETag': 'W/"%s"' % vid, 'Last-Modified': util.http_date(ts)}
            return Response(200, text, hdrs)
        raise FHIRError(404, 'Unknown path /%s' % '/'.join(segs), 'not-found')

    def operation(self, rtype, rid, op, pairs, body, base):
        params = self.op_params(pairs, body)
        if rtype == 'DocumentReference' and op == '$docref' and rid is None:
            return self.op_docref(params, base)
        if rtype == 'ValueSet' and op == '$expand':
            return self.op_expand(params, base, rid)
        if rtype == 'Patient' and op == '$everything' and rid:
            return self.op_everything(rid, base)
        raise FHIRError(400, "Operation %s is not supported on %s%s" % (op, rtype, '/[id]' if rid else ''),
                        'not-supported')


_REASONS = {200: 'OK', 201: 'Created', 204: 'No Content', 304: 'Not Modified', 400: 'Bad Request',
            401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 405: 'Method Not Allowed',
            406: 'Not Acceptable', 409: 'Conflict', 410: 'Gone', 412: 'Precondition Failed',
            415: 'Unsupported Media Type', 422: 'Unprocessable Entity', 500: 'Internal Server Error'}
