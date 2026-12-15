#!/usr/bin/env python3
"""FHIR R4 server implementing the US Core 8.0.0 server CapabilityStatement.

Usage: ./serve PORT      (python3 server.py PORT)

Standard library only. Data lives in memory and the store starts empty.
"""
import base64
import copy
import json
import os
import re
import socket
import sys
import threading
import traceback
import uuid
from datetime import datetime, timezone
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fhir_search import (  # noqa: E402
    DT_MAX, DT_MIN, PREFIX_RE, RESOURCE_TYPES, SearchError, all_params, date_match, extract, get_sp,
    norm, number_match, parse_date, parse_number_value, parse_ref, parse_token_value, ref_params,
    split_esc, token_eq, unesc,
)

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, 'us-core', 'package')
FHIR_JSON = 'application/fhir+json; charset=utf-8'
ID_RE = re.compile(r'^[A-Za-z0-9\-\.]{1,64}$')
DEFAULT_COUNT = 1000
MAX_COUNT = 5000
US_CORE_CS = 'http://hl7.org/fhir/us/core/CapabilityStatement/us-core-server'
LOINC = 'http://loinc.org'
CCD_CODE = '34133-9'

CONTROL_PARAMS = {'_count', '_offset', '_getpagesoffset', '_sort', '_include', '_revinclude', '_summary',
                  '_elements', '_total', '_format', '_pretty', '_contained', '_containedType',
                  '_include:iterate', '_revinclude:iterate', '_include:recurse', '_revinclude:recurse'}


def now_instant():
    t = datetime.now(timezone.utc)
    return t.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (t.microsecond // 1000)


def http_date(instant):
    iv = parse_date(instant)
    if not iv:
        return formatdate(usegmt=True)
    return formatdate(iv[0].timestamp(), usegmt=True)


class FhirError(Exception):
    def __init__(self, status, msg, code='processing', severity='error'):
        super().__init__(msg)
        self.status = status
        self.msg = msg
        self.code = code
        self.severity = severity

    def outcome(self):
        return operation_outcome(self.msg, self.code, self.severity)


def operation_outcome(msg, code='processing', severity='error'):
    return {'resourceType': 'OperationOutcome',
            'issue': [{'severity': severity, 'code': code, 'diagnostics': msg}]}


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status = status
        self.body = body
        self.headers = headers or {}


STATUS_TEXT = {200: 'OK', 201: 'Created', 204: 'No Content', 304: 'Not Modified', 400: 'Bad Request',
               401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 405: 'Method Not Allowed',
               406: 'Not Acceptable', 409: 'Conflict', 410: 'Gone', 412: 'Precondition Failed',
               415: 'Unsupported Media Type', 422: 'Unprocessable Entity', 500: 'Internal Server Error'}


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
class Rec:
    __slots__ = ('rtype', 'id', 'res', 'vid', 'lu', 'deleted', 'idx', 'order')

    def __init__(self, rtype, rid, res, vid, lu, deleted, order):
        self.rtype = rtype
        self.id = rid
        self.res = res
        self.vid = vid
        self.lu = lu
        self.deleted = deleted
        self.order = order
        self.idx = {}

    def vals(self, name):
        v = self.idx.get(name)
        if v is None:
            sp = get_sp(self.rtype, name)
            v = extract(self.res, sp) if (sp is not None and self.res is not None) else []
            self.idx[name] = v
        return v


def ref_keys(vals):
    keys = set()
    for t in vals:
        if t[0] == 'r':
            if t[1] and t[2]:
                keys.add('%s/%s' % (t[1], t[2]))
                keys.add('#' + t[2])
            keys.add('raw:' + t[3])
    return keys


class Store:
    def __init__(self):
        self.lock = threading.RLock()
        self.recs = {}      # rtype -> {id: Rec}
        self.hist = {}      # rtype -> {id: [ (vid, lu, method, res_or_None) ]}
        self.refidx = {}    # (rtype, param) -> key -> set(ids)
        self.seq = 0
        self.journal = None

    # -- index maintenance --------------------------------------------------
    def _index(self, rec):
        if rec.deleted:
            return
        for p in ref_params(rec.rtype):
            for k in ref_keys(rec.vals(p)):
                self.refidx.setdefault((rec.rtype, p), {}).setdefault(k, set()).add(rec.id)

    def _unindex(self, rec):
        if rec is None or rec.deleted:
            return
        for p in ref_params(rec.rtype):
            m = self.refidx.get((rec.rtype, p))
            if not m:
                continue
            for k in ref_keys(rec.vals(p)):
                s = m.get(k)
                if s:
                    s.discard(rec.id)
                    if not s:
                        del m[k]

    # -- journal (transactions) -------------------------------------------
    def begin(self):
        self.journal = []

    def commit(self):
        self.journal = None

    def rollback(self):
        if self.journal is None:
            return
        for rtype, rid, prev, hlen in reversed(self.journal):
            cur = self.recs.get(rtype, {}).get(rid)
            self._unindex(cur)
            if prev is None:
                self.recs.get(rtype, {}).pop(rid, None)
            else:
                self.recs[rtype][rid] = prev
                self._index(prev)
            h = self.hist.get(rtype, {}).get(rid)
            if h is not None:
                del h[hlen:]
                if not h:
                    del self.hist[rtype][rid]
        self.journal = None

    # -- access -------------------------------------------------------------
    def get(self, rtype, rid):
        return self.recs.get(rtype, {}).get(rid)

    def live(self, rtype, rid):
        r = self.get(rtype, rid)
        return r if (r is not None and not r.deleted) else None

    def all(self, rtype):
        return [r for r in self.recs.get(rtype, {}).values() if not r.deleted]

    def put(self, rtype, rid, res, method):
        with self.lock:
            prev = self.get(rtype, rid)
            vid = (prev.vid + 1) if prev else 1
            lu = now_instant()
            res['resourceType'] = rtype
            res['id'] = rid
            meta = res.get('meta')
            if not isinstance(meta, dict):
                meta = {}
            meta = dict(meta)
            meta['versionId'] = str(vid)
            meta['lastUpdated'] = lu
            # keep 'meta' right after id for readability
            rest = {k: v for k, v in res.items() if k not in ('resourceType', 'id', 'meta')}
            res.clear()
            res['resourceType'] = rtype
            res['id'] = rid
            res['meta'] = meta
            res.update(rest)
            self.seq += 1
            rec = Rec(rtype, rid, res, vid, lu, False, prev.order if prev else self.seq)
            h = self.hist.setdefault(rtype, {}).setdefault(rid, [])
            if self.journal is not None:
                self.journal.append((rtype, rid, prev, len(h)))
            self._unindex(prev)
            self.recs.setdefault(rtype, {})[rid] = rec
            self._index(rec)
            h.append((vid, lu, method, res))
            return rec, prev is None or prev.deleted

    def delete(self, rtype, rid):
        with self.lock:
            prev = self.get(rtype, rid)
            if prev is None or prev.deleted:
                return None
            vid = prev.vid + 1
            lu = now_instant()
            rec = Rec(rtype, rid, None, vid, lu, True, prev.order)
            h = self.hist.setdefault(rtype, {}).setdefault(rid, [])
            if self.journal is not None:
                self.journal.append((rtype, rid, prev, len(h)))
            self._unindex(prev)
            self.recs[rtype][rid] = rec
            h.append((vid, lu, 'DELETE', None))
            return rec


# ---------------------------------------------------------------------------
# Conformance resources from the US Core package (read-only)
# ---------------------------------------------------------------------------
class Package:
    TYPES = ('ValueSet', 'CodeSystem', 'StructureDefinition', 'SearchParameter', 'OperationDefinition',
             'CapabilityStatement', 'ImplementationGuide')

    def __init__(self, path):
        self.path = path
        self.files = {}   # (type, id) -> filename
        self.cache = {}
        self.by_url = None
        self.lock = threading.Lock()
        try:
            names = os.listdir(path)
        except OSError:
            names = []
        for fn in names:
            if not fn.endswith('.json'):
                continue
            t, _, rest = fn[:-5].partition('-')
            if t in self.TYPES and rest:
                self.files[(t, rest)] = fn

    def get(self, rtype, rid):
        key = (rtype, rid)
        if key not in self.files:
            return None
        with self.lock:
            if key not in self.cache:
                try:
                    with open(os.path.join(self.path, self.files[key]), encoding='utf-8') as f:
                        self.cache[key] = json.load(f)
                except (OSError, ValueError):
                    self.cache[key] = None
            return self.cache[key]

    def all(self, rtype):
        return [r for (t, i) in sorted(self.files) if t == rtype for r in [self.get(t, i)] if r]

    def by_canonical(self, url):
        if not url:
            return None
        base, _, version = url.partition('|')
        if self.by_url is None:
            m = {}
            for (t, i) in self.files:
                if t in ('ValueSet', 'CodeSystem', 'StructureDefinition', 'OperationDefinition',
                         'SearchParameter'):
                    r = self.get(t, i)
                    if r and r.get('url'):
                        m[r['url']] = r
            self.by_url = m
        return self.by_url.get(base)


# Small, well known code systems used by US Core value sets (for $expand).
KNOWN_CODESYSTEMS = {
    'http://terminology.hl7.org/CodeSystem/observation-category': [
        ('social-history', 'Social History'), ('vital-signs', 'Vital Signs'), ('imaging', 'Imaging'),
        ('laboratory', 'Laboratory'), ('procedure', 'Procedure'), ('survey', 'Survey'), ('exam', 'Exam'),
        ('therapy', 'Therapy'), ('activity', 'Activity')],
    'http://terminology.hl7.org/CodeSystem/condition-category': [
        ('problem-list-item', 'Problem List Item'), ('encounter-diagnosis', 'Encounter Diagnosis')],
    'http://terminology.hl7.org/CodeSystem/provenance-participant-type': [
        ('enterer', 'Enterer'), ('performer', 'Performer'), ('author', 'Author'), ('verifier', 'Verifier'),
        ('legal', 'Legal Authenticator'), ('attester', 'Attester'), ('informant', 'Informant'),
        ('custodian', 'Custodian'), ('assembler', 'Assembler'), ('composer', 'Composer')],
    'http://hl7.org/fhir/narrative-status': [
        ('generated', 'Generated'), ('extensions', 'Extensions'), ('additional', 'Additional'),
        ('empty', 'Empty')],
    'http://hl7.org/fhir/observation-status': [
        ('registered', 'Registered'), ('preliminary', 'Preliminary'), ('final', 'Final'),
        ('amended', 'Amended'), ('corrected', 'Corrected'), ('cancelled', 'Cancelled'),
        ('entered-in-error', 'Entered in Error'), ('unknown', 'Unknown')],
}


# ---------------------------------------------------------------------------
# The application
# ---------------------------------------------------------------------------
class App:
    def __init__(self):
        self.store = Store()
        self.pkg = Package(PKG)
        self._cs_template = None

    # =====================================================================
    # Search compilation
    # =====================================================================
    def compile_criteria(self, rtype, crit, base, strict=True):
        preds = []
        hints = []
        for name, value in crit:
            if value == '' and not name.endswith(':missing'):
                continue
            try:
                r = self.compile_one(rtype, name, value, base)
            except SearchError as e:
                if strict or e.code != 'not-supported':
                    raise FhirError(e.status, e.msg, 'invalid' if e.code == 'not-supported' else e.code)
                continue
            if r is None:
                continue
            pred, hint = r
            preds.append(pred)
            if hint is not None:
                hints.append(hint)
        return preds, hints

    def compile_one(self, rtype, name, value, base):
        if name.startswith('_has:'):
            return self.compile_has(rtype, name, value, base)
        head, dot, rest = name.partition('.')
        pname, _, mod = head.partition(':')
        sp = get_sp(rtype, pname)
        if sp is None:
            raise SearchError("Unknown search parameter '%s' for resource type '%s'" % (pname, rtype),
                              code='not-supported')
        if dot:
            if sp.type != 'reference':
                raise SearchError("Chained search requires a reference parameter: '%s'" % name)
            return self.compile_chain(rtype, pname, sp, mod, rest, value, base)
        if mod == 'missing':
            if value not in ('true', 'false'):
                raise SearchError("Invalid :missing value '%s'" % value)
            want_missing = value == 'true'
            return (lambda rec: (len(rec.vals(pname)) == 0) == want_missing), None
        values = split_esc(value, ',')
        t = sp.type
        if t == 'token':
            return self.compile_token(pname, mod, values, rtype), (
                self._id_hint(values) if pname == '_id' and not mod else None)
        if t == 'string':
            return self.compile_string(pname, mod, values), None
        if t == 'date':
            return self.compile_date(pname, mod, values), None
        if t == 'reference':
            return self.compile_reference(rtype, pname, sp, mod, values, base)
        if t in ('quantity', 'number'):
            return self.compile_quantity(pname, mod, values, t), None
        if t == 'uri':
            return self.compile_uri(pname, mod, values), None
        raise SearchError("Unsupported parameter type for '%s'" % pname)

    @staticmethod
    def _id_hint(values):
        return ('_id', set(unesc(v) for v in values))

    def compile_token(self, pname, mod, values, rtype):
        if mod in ('', 'above', 'below'):
            parsed = [parse_token_value(v) for v in values]
            return lambda rec: any(token_eq(rec.vals(pname), s, c) for s, c in parsed)
        if mod == 'not':
            parsed = [parse_token_value(v) for v in values]
            return lambda rec: not any(token_eq(rec.vals(pname), s, c) for s, c in parsed)
        if mod == 'text':
            nv = [norm(unesc(v)) for v in values]

            def text_pred(rec):
                for _s, _c, t, _ty in rec.vals(pname):
                    if t:
                        nt = norm(t)
                        if any(nt.startswith(x) or (' ' + x) in nt for x in nv):
                            return True
                return False
            return text_pred
        if mod == 'of-type':
            parsed = []
            for v in values:
                parts = [unesc(p) for p in split_esc(v, '|')]
                if len(parts) != 3:
                    raise SearchError("Invalid :of-type value '%s' (expected system|code|value)" % v)
                parsed.append(parts)

            def oftype_pred(rec):
                for _s, c, _t, ty in rec.vals(pname):
                    if not ty or c is None:
                        continue
                    for tsys, tcode, val in parsed:
                        if c == val and any((not tsys or a == tsys) and b == tcode for a, b in ty):
                            return True
                return False
            return oftype_pred
        if mod in ('in', 'not-in'):
            codes = set()
            for v in values:
                vs = self.find_valueset(unesc(v))
                if vs is None:
                    raise SearchError("Unknown value set '%s'" % v)
                for c in self.expand_concepts(vs):
                    codes.add((c.get('system'), c.get('code')))
            neg = mod == 'not-in'

            def in_pred(rec):
                hit = any(c is not None and (s, c) in codes for s, c, _t, _ty in rec.vals(pname))
                return hit != neg
            return in_pred
        raise SearchError("Unsupported modifier ':%s' for token parameter '%s'" % (mod, pname))

    def compile_string(self, pname, mod, values):
        if mod == '':
            nv = [norm(unesc(v)) for v in values]
            return lambda rec: any(n.startswith(x) for _o, n in rec.vals(pname) for x in nv)
        if mod == 'exact':
            ev = [unesc(v) for v in values]
            return lambda rec: any(o == x for o, _n in rec.vals(pname) for x in ev)
        if mod == 'contains':
            nv = [norm(unesc(v)) for v in values]
            return lambda rec: any(x in n for _o, n in rec.vals(pname) for x in nv)
        if mod == 'text':
            nv = [norm(unesc(v)) for v in values]
            return lambda rec: any(x in n for _o, n in rec.vals(pname) for x in nv)
        raise SearchError("Unsupported modifier ':%s' for string parameter '%s'" % (mod, pname))

    def compile_date(self, pname, mod, values):
        if mod:
            raise SearchError("Unsupported modifier ':%s' for date parameter '%s'" % (mod, pname))
        parsed = []
        for v in values:
            m = PREFIX_RE.match(v.strip())
            prefix = m.group(1) or 'eq'
            iv = parse_date(m.group(2).replace(' ', '+'))
            if iv is None:
                raise SearchError("Invalid date search value '%s' for parameter '%s'" % (v, pname))
            parsed.append((prefix, iv))

        def pred(rec):
            vals = rec.vals(pname)
            for prefix, iv in parsed:
                for rv in vals:
                    if date_match(prefix, iv, rv):
                        return True
            return False
        return pred

    def compile_quantity(self, pname, mod, values, t):
        if mod:
            raise SearchError("Unsupported modifier ':%s' for parameter '%s'" % (mod, pname))
        parsed = [parse_number_value(v, t) for v in values]

        def pred(rec):
            for val in rec.vals(pname):
                if t == 'number':
                    num_v, sys_v, code_v, unit_v = val, None, None, None
                else:
                    num_v, sys_v, code_v, unit_v = val
                for prefix, num, system, code in parsed:
                    if system is not None and sys_v != system:
                        continue
                    if code is not None and code_v != code and unit_v != code:
                        continue
                    if number_match(prefix, num, num_v):
                        return True
            return False
        return pred

    def compile_uri(self, pname, mod, values):
        vs = [unesc(v) for v in values]
        if mod == '':
            return lambda rec: any(u == x or u.split('|')[0] == x for u in rec.vals(pname) for x in vs)
        if mod == 'below':
            return lambda rec: any(u.startswith(x) for u in rec.vals(pname) for x in vs)
        if mod == 'above':
            return lambda rec: any(x.startswith(u) for u in rec.vals(pname) for x in vs)
        raise SearchError("Unsupported modifier ':%s' for uri parameter '%s'" % (mod, pname))

    @staticmethod
    def parse_ref_value(v, base):
        v = unesc(v.strip())
        if base and v.startswith(base + '/'):
            v = v[len(base) + 1:]
        if '://' in v or v.startswith('urn:'):
            return ('abs', v)
        m = re.match(r'^([A-Z][A-Za-z]+)/([^/]+)(?:/_history/.*)?$', v)
        if m:
            return ('tid', m.group(1), m.group(2))
        return ('id', v)

    def compile_reference(self, rtype, pname, sp, mod, values, base):
        if mod == 'identifier':
            parsed = [parse_token_value(v) for v in values]

            def ident_pred(rec):
                for t in rec.vals(pname):
                    if t[0] != 'i':
                        continue
                    for s, c in parsed:
                        if t[2] == c and (s is None or (s == '' and not t[1]) or s == t[1]):
                            return True
                return False
            return ident_pred, None
        typemod = None
        if mod:
            if mod in RESOURCE_TYPES:
                typemod = mod
            elif mod in ('above', 'below'):
                pass
            else:
                raise SearchError("Unsupported modifier ':%s' for reference parameter '%s'" % (mod, pname))
        matchers = [self.parse_ref_value(v, base) for v in values]
        if typemod:
            matchers = [('tid', typemod, m[1]) if m[0] == 'id' else m for m in matchers]

        def pred(rec):
            for t in rec.vals(pname):
                if t[0] != 'r':
                    continue
                _, rt, rid, raw = t
                if typemod and rt != typemod:
                    continue
                for m in matchers:
                    k = m[0]
                    if k == 'id':
                        if rid == m[1]:
                            return True
                    elif k == 'tid':
                        if rt == m[1] and rid == m[2]:
                            return True
                    else:
                        if raw == m[1] or raw.split('|')[0] == m[1].split('|')[0]:
                            return True
            return False

        keys = set()
        for m in matchers:
            if m[0] == 'id':
                keys.add('#' + m[1])
            elif m[0] == 'tid':
                keys.add('%s/%s' % (m[1], m[2]))
            else:
                keys.add('raw:' + m[1])
                bare = m[1].split('|')[0]
                if bare != m[1]:
                    keys = None
                    break
        hint = ('ref', pname, keys) if keys is not None else None
        return pred, hint

    def _ref_targets(self, sp, mod):
        if mod and mod in RESOURCE_TYPES:
            return [mod]
        if sp.targets:
            return list(sp.targets)
        return None

    def compile_chain(self, rtype, pname, sp, mod, rest, value, base):
        targets = self._ref_targets(sp, mod)
        if mod and mod not in RESOURCE_TYPES:
            raise SearchError("Invalid chained modifier ':%s'" % mod)
        sub_preds = {}

        def sub_pred(tt):
            if tt not in sub_preds:
                try:
                    p, _ = self.compile_criteria(tt, [(rest, value)], base, strict=True)
                    sub_preds[tt] = p
                except FhirError:
                    sub_preds[tt] = None
            return sub_preds[tt]

        if targets and len(targets) == 1:
            # validate eagerly so that unknown chained parameters produce a 400
            self.compile_criteria(targets[0], [(rest, value)], base, strict=True)
        cache = {}

        def pred(rec):
            for t in rec.vals(pname):
                if t[0] != 'r' or not t[1] or not t[2]:
                    continue
                rt, rid = t[1], t[2]
                if targets and rt not in targets:
                    continue
                key = (rt, rid)
                if key not in cache:
                    target = self.store.live(rt, rid)
                    ps = sub_pred(rt)
                    cache[key] = bool(target is not None and ps is not None and all(p(target) for p in ps))
                if cache[key]:
                    return True
            return False
        return pred, None

    def compile_has(self, rtype, name, value, base):
        parts = name.split(':')
        if len(parts) < 4:
            raise SearchError("Invalid _has parameter '%s'" % name)
        src, refp = parts[1], parts[2]
        rest = ':'.join(parts[3:])
        if src not in RESOURCE_TYPES:
            raise SearchError("Unknown resource type '%s' in _has" % src)
        rsp = get_sp(src, refp)
        if rsp is None or rsp.type != 'reference':
            raise SearchError("Unknown reference parameter '%s' for '%s' in _has" % (refp, src))
        preds, _ = self.compile_criteria(src, [(rest, value)], base, strict=True)
        state = {}

        def pred(rec):
            if 'ids' not in state:
                ids = set()
                for r in self.store.all(src):
                    if all(p(r) for p in preds):
                        for t in r.vals(refp):
                            if t[0] == 'r' and t[1] == rtype and t[2]:
                                ids.add(t[2])
                state['ids'] = ids
            return rec.id in state['ids']
        return pred, None

    # =====================================================================
    # Search execution
    # =====================================================================
    def candidates(self, rtype, hints):
        ids = None
        for h in hints:
            if h[0] == '_id':
                s = set(h[1])
            else:
                _, pname, keys = h
                m = self.store.refidx.get((rtype, pname), {})
                s = set()
                for k in keys:
                    s |= m.get(k, set())
            ids = s if ids is None else (ids & s)
        if ids is None:
            return self.store.all(rtype)
        out = []
        for i in ids:
            r = self.store.live(rtype, i)
            if r is not None:
                out.append(r)
        out.sort(key=lambda r: r.order)
        return out

    def run_search(self, rtype, crit, base, strict=True, extra_recs=None):
        preds, hints = self.compile_criteria(rtype, crit, base, strict)
        with self.store.lock:
            cands = self.candidates(rtype, hints)
            out = [r for r in cands if all(p(r) for p in preds)]
            if extra_recs:
                out.extend(r for r in extra_recs if all(p(r) for p in preds))
        return out

    def package_recs(self, rtype):
        """Read-only conformance resources from the US Core package not shadowed by stored ones."""
        out = []
        for r in self.pkg.all(rtype):
            rid = r.get('id')
            if rid and self.store.get(rtype, rid) is None:
                out.append(Rec(rtype, rid, r, 1, (r.get('meta') or {}).get('lastUpdated') or '', False, 0))
        return out

    def sort_recs(self, rtype, recs, sort_spec):
        keys = []
        for item in sort_spec.split(','):
            item = item.strip()
            if not item:
                continue
            desc = item.startswith('-')
            pname = item[1:] if desc else item
            sp = get_sp(rtype, pname)
            if sp is None:
                raise FhirError(400, "Unknown sort parameter '%s'" % pname, 'invalid')
            keys.append((pname, sp, desc))
        for pname, sp, desc in reversed(keys):
            def keyf(rec, pname=pname, sp=sp, desc=desc):
                vals = rec.vals(pname)
                if not vals:
                    return None
                if sp.type == 'date':
                    return max(v[1] for v in vals) if desc else min(v[0] for v in vals)
                if sp.type == 'string':
                    return min(v[1] for v in vals)
                if sp.type == 'token':
                    cs = [v[1] for v in vals if v[1] is not None]
                    return min(cs) if cs else None
                if sp.type == 'reference':
                    return min(v[3] if v[0] == 'r' else v[2] for v in vals)
                if sp.type == 'quantity':
                    return min(v[0] for v in vals)
                return min(vals)
            present = [r for r in recs if keyf(r) is not None]
            missing = [r for r in recs if keyf(r) is None]
            present.sort(key=keyf, reverse=desc)
            recs = present + missing
        return recs

    def resolve_includes(self, matches, ctrl, base):
        seen = {(r.rtype, r.id) for r in matches}
        included = []
        inc = [(v, False) for v in ctrl.get('_include', [])]
        inc += [(v, True) for v in ctrl.get('_include:iterate', []) + ctrl.get('_include:recurse', [])]
        rev = [(v, False) for v in ctrl.get('_revinclude', [])]
        rev += [(v, True) for v in ctrl.get('_revinclude:iterate', []) + ctrl.get('_revinclude:recurse', [])]
        if not inc and not rev:
            return included

        def parse_spec(spec):
            parts = spec.split(':')
            if spec.strip() == '*':
                return ('*', '*', None)
            if len(parts) < 2 or parts[0] not in RESOURCE_TYPES:
                raise FhirError(400, "Invalid include specification '%s'" % spec, 'invalid')
            src, p = parts[0], parts[1]
            tgt = parts[2] if len(parts) > 2 else None
            if p != '*':
                sp = get_sp(src, p)
                if sp is None or sp.type != 'reference':
                    raise FhirError(400, "Unknown reference parameter '%s' in '%s'" % (p, spec), 'invalid')
            return (src, p, tgt)

        inc = [(parse_spec(s), it) for s, it in inc]
        rev = [(parse_spec(s), it) for s, it in rev]
        frontier = list(matches)
        first = True
        for _depth in range(6):
            new = []
            for (src, p, tgt), iterate in inc:
                if not first and not iterate:
                    continue
                for rec in frontier:
                    if src != '*' and rec.rtype != src:
                        continue
                    params = ref_params(rec.rtype) if p == '*' else [p]
                    for pn in params:
                        for t in rec.vals(pn):
                            if t[0] != 'r' or not t[1] or not t[2]:
                                continue
                            if tgt and t[1] != tgt:
                                continue
                            key = (t[1], t[2])
                            if key in seen:
                                continue
                            target = self.store.live(t[1], t[2])
                            if target is not None:
                                seen.add(key)
                                new.append(target)
            for (src, p, tgt), iterate in rev:
                if not first and not iterate:
                    continue
                if src == '*':
                    continue
                params = ref_params(src) if p == '*' else [p]
                for rec in frontier:
                    if tgt and rec.rtype != tgt:
                        continue
                    key = '%s/%s' % (rec.rtype, rec.id)
                    for pn in params:
                        for rid in sorted(self.store.refidx.get((src, pn), {}).get(key, ())):
                            if (src, rid) in seen:
                                continue
                            r = self.store.live(src, rid)
                            if r is not None:
                                seen.add((src, rid))
                                new.append(r)
            included.extend(new)
            first = False
            if not new:
                break
            frontier = new
        return included

    def search_bundle(self, rtype, params, base, path, headers, extra_crit=None):
        ctrl = {}
        crit = list(extra_crit or [])
        for k, v in params:
            if k in CONTROL_PARAMS:
                ctrl.setdefault(k, []).append(v)
            else:
                crit.append((k, v))
        strict = 'handling=lenient' not in (headers.get('Prefer') or '').replace(' ', '')
        if rtype is None:
            types = []
            for v in [x for k, x in params if k == '_type']:
                types += [t.strip() for t in v.split(',') if t.strip()]
            crit = [(k, v) for k, v in crit if k != '_type']
            if not types:
                types = sorted(self.store.recs.keys())
            for t in types:
                if t not in RESOURCE_TYPES:
                    raise FhirError(400, "Unknown resource type '%s'" % t, 'invalid')
            matches = []
            for t in types:
                matches += self.run_search(t, crit, base, strict)
        else:
            extra = None
            if rtype in Package.TYPES:
                extra = self.package_recs(rtype)
            matches = self.run_search(rtype, crit, base, strict, extra_recs=extra)
        if '_sort' in ctrl and rtype:
            matches = self.sort_recs(rtype, matches, ','.join(ctrl['_sort']))
        try:
            count = int(ctrl.get('_count', [DEFAULT_COUNT])[0])
            offset = int((ctrl.get('_offset') or ctrl.get('_getpagesoffset') or ['0'])[0])
        except ValueError:
            raise FhirError(400, 'Invalid _count or _offset value', 'invalid')
        if count < 0 or offset < 0:
            raise FhirError(400, 'Invalid _count or _offset value', 'invalid')
        count = min(count, MAX_COUNT)
        summary = (ctrl.get('_summary') or [None])[0]
        total = len(matches)
        if summary == 'count':
            count = 0
        page = matches[offset:offset + count]
        included = self.resolve_includes(page, ctrl, base) if page else []
        elements = None
        if ctrl.get('_elements'):
            elements = set()
            for v in ctrl['_elements']:
                elements |= {e.strip() for e in v.split(',') if e.strip()}

        keep = [(k, v) for k, v in params if k not in ('_offset', '_getpagesoffset')]
        if extra_crit:
            keep = [kv for kv in keep]

        def link(off):
            q = keep + [('_offset', str(off))] if off else list(keep)
            if off and not any(k == '_count' for k, _ in keep):
                q.append(('_count', str(count)))
            qs = urlencode(q)
            return base + path + ('?' + qs if qs else '')

        links = [{'relation': 'self', 'url': link(offset)}]
        if count > 0:
            links.append({'relation': 'first', 'url': link(0)})
            if offset + count < total:
                links.append({'relation': 'next', 'url': link(offset + count)})
            if offset > 0:
                links.append({'relation': 'previous', 'url': link(max(0, offset - count))})
            last = ((total - 1) // count) * count if total else 0
            links.append({'relation': 'last', 'url': link(last)})
        bundle = {'resourceType': 'Bundle', 'id': str(uuid.uuid4()), 'meta': {'lastUpdated': now_instant()},
                  'type': 'searchset', 'total': total, 'link': links}
        entries = []
        for r in page:
            entries.append({'fullUrl': '%s/%s/%s' % (base, r.rtype, r.id),
                            'resource': self.shape(r.res, summary, elements),
                            'search': {'mode': 'match'}})
        for r in included:
            entries.append({'fullUrl': '%s/%s/%s' % (base, r.rtype, r.id),
                            'resource': self.shape(r.res, summary, elements),
                            'search': {'mode': 'include'}})
        if entries:
            bundle['entry'] = entries
        return Resp(200, bundle)

    @staticmethod
    def shape(res, summary=None, elements=None):
        if elements:
            out = {k: v for k, v in res.items() if k in ('resourceType', 'id', 'meta') or k in elements}
            meta = dict(out.get('meta') or {})
            meta['tag'] = list(meta.get('tag') or []) + [{
                'system': 'http://terminology.hl7.org/CodeSystem/v3-ObservationValue', 'code': 'SUBSETTED'}]
            out['meta'] = meta
            return out
        if summary == 'text':
            return {k: v for k, v in res.items() if k in ('resourceType', 'id', 'meta', 'text')}
        if summary == 'data':
            return {k: v for k, v in res.items() if k != 'text'}
        return res

    # =====================================================================
    # Request dispatch
    # =====================================================================
    def dispatch(self, method, segs, params, body, headers, base):
        if method == 'HEAD':
            method = 'GET'
        fmt = ''.join(v for k, v in params if k == '_format').lower()
        accept = (headers.get('Accept') or '').lower()
        if (fmt and 'xml' in fmt) or ('xml' in accept and 'json' not in accept and '*/*' not in accept):
            raise FhirError(406, 'This server only supports JSON (application/fhir+json)', 'not-supported')
        if not segs:
            if method == 'POST':
                return self.process_bundle(self.parse_body(body, headers), base, headers)
            if method == 'GET':
                return self.search_bundle(None, params, base, '/', headers)
            raise FhirError(405, 'Method not allowed', 'not-supported')
        s0 = segs[0]
        if s0 == 'metadata':
            if method != 'GET':
                raise FhirError(405, 'Method not allowed', 'not-supported')
            return Resp(200, self.capability_statement(base))
        if s0 == '_history':
            return self.history(None, None, params, base)
        if s0 == '_search' and method == 'POST':
            return self.search_bundle(None, params + self.form_params(body, headers), base, '/', headers)
        if s0.startswith('$'):
            raise FhirError(404, "Unknown operation '%s'" % s0, 'not-supported')
        if s0 not in RESOURCE_TYPES:
            raise FhirError(404, "Unknown resource type '%s'" % s0, 'not-supported')
        rtype = s0
        n = len(segs)
        if n == 1:
            if method == 'GET':
                return self.search_bundle(rtype, params, base, '/' + rtype, headers)
            if method == 'POST':
                ctype = (headers.get('Content-Type') or '').lower()
                if 'x-www-form-urlencoded' in ctype:
                    return self.search_bundle(rtype, params + self.form_params(body, headers), base,
                                              '/' + rtype, headers)
                return self.create(rtype, self.parse_body(body, headers), headers, base)
            if method == 'PUT':
                return self.conditional_update(rtype, params, self.parse_body(body, headers), headers, base)
            if method == 'DELETE':
                return self.conditional_delete(rtype, params, base)
            if method == 'PATCH':
                ids = self.conditional_ids(rtype, params, base)
                if len(ids) != 1:
                    raise FhirError(404 if not ids else 412, 'Conditional patch matched %d resources' % len(ids))
                return self.patch(rtype, ids[0], body, headers, base)
            raise FhirError(405, 'Method not allowed', 'not-supported')
        s1 = segs[1]
        if n == 2:
            if s1 == '_search':
                if method not in ('GET', 'POST'):
                    raise FhirError(405, 'Method not allowed', 'not-supported')
                return self.search_bundle(rtype, params + self.form_params(body, headers), base,
                                          '/' + rtype, headers)
            if s1 == '_history':
                return self.history(rtype, None, params, base)
            if s1.startswith('$'):
                return self.operation(rtype, None, s1[1:], method, params, body, headers, base)
            rid = s1
            if method == 'GET':
                return self.read(rtype, rid, headers, base)
            if method == 'PUT':
                return self.update(rtype, rid, self.parse_body(body, headers), headers, base)
            if method == 'DELETE':
                return self.delete(rtype, rid)
            if method == 'PATCH':
                return self.patch(rtype, rid, body, headers, base)
            raise FhirError(405, 'Method not allowed', 'not-supported')
        rid = s1
        if n == 3:
            s2 = segs[2]
            if s2 == '_history':
                return self.history(rtype, rid, params, base)
            if s2.startswith('$'):
                return self.operation(rtype, rid, s2[1:], method, params, body, headers, base)
            if s2 in RESOURCE_TYPES and method == 'GET':
                return self.compartment_search(rtype, rid, s2, params, base, headers)
            if s2 == '*' and method == 'GET':
                raise FhirError(400, 'Wildcard compartment search is not supported', 'not-supported')
        if n == 4 and segs[2] == '_history':
            if method != 'GET':
                raise FhirError(405, 'Method not allowed', 'not-supported')
            return self.vread(rtype, rid, segs[3], base)
        raise FhirError(404, 'Unknown path', 'not-found')

    # -- bodies ---------------------------------------------------------------
    @staticmethod
    def parse_body(body, headers):
        if not body:
            raise FhirError(400, 'Request body is required', 'required')
        try:
            data = json.loads(body.decode('utf-8-sig') if isinstance(body, bytes) else body)
        except (ValueError, UnicodeDecodeError) as e:
            raise FhirError(400, 'Invalid JSON: %s' % e, 'structure')
        if not isinstance(data, dict) or not isinstance(data.get('resourceType'), str):
            raise FhirError(400, 'Body must be a FHIR resource with a resourceType', 'structure')
        return data

    @staticmethod
    def form_params(body, headers):
        ctype = (headers.get('Content-Type') or '').lower()
        if body and 'x-www-form-urlencoded' in ctype:
            return parse_qsl(body.decode('utf-8'), keep_blank_values=True)
        return []

    def validate_resource(self, rtype, res):
        if res.get('resourceType') != rtype:
            raise FhirError(400, "Resource type '%s' does not match endpoint '%s'"
                            % (res.get('resourceType'), rtype), 'invalid')
        if rtype not in RESOURCE_TYPES:
            raise FhirError(400, "Unknown resource type '%s'" % rtype, 'invalid')
        if 'id' in res and (not isinstance(res['id'], str) or not ID_RE.match(res['id'])):
            raise FhirError(400, "Invalid resource id '%s'" % res.get('id'), 'invalid')
        if rtype in ('Bundle',) and res.get('type') not in (
                'document', 'message', 'transaction', 'transaction-response', 'batch', 'batch-response',
                'history', 'searchset', 'collection'):
            raise FhirError(400, 'Invalid Bundle.type', 'invalid')
        self._check_shape(res, rtype)

    def _check_shape(self, res, path, depth=0):
        """Cheap structural sanity check: no nulls, no empty objects/arrays/strings."""
        if depth > 60:
            return
        if isinstance(res, dict):
            if not res:
                raise FhirError(400, 'Empty object at %s' % path, 'structure')
            for k, v in res.items():
                if v is None:
                    raise FhirError(400, 'Null value at %s.%s' % (path, k), 'structure')
                if isinstance(v, list) and not v:
                    raise FhirError(400, 'Empty array at %s.%s' % (path, k), 'structure')
                if isinstance(v, (dict, list)):
                    self._check_shape(v, '%s.%s' % (path, k), depth + 1)
        elif isinstance(res, list):
            for i, v in enumerate(res):
                if isinstance(v, (dict, list)):
                    self._check_shape(v, '%s[%d]' % (path, i), depth + 1)

    @staticmethod
    def prefer_return(headers):
        p = (headers.get('Prefer') or '').replace(' ', '')
        if 'return=minimal' in p:
            return 'minimal'
        if 'return=OperationOutcome' in p:
            return 'oo'
        return 'representation'

    def write_resp(self, rec, status, headers, base, msg=None):
        h = {'ETag': 'W/"%s"' % rec.vid, 'Last-Modified': http_date(rec.lu),
             'Location': '%s/%s/%s/_history/%s' % (base, rec.rtype, rec.id, rec.vid)}
        pr = self.prefer_return(headers)
        if pr == 'minimal':
            return Resp(status, None, h)
        if pr == 'oo':
            return Resp(status, operation_outcome(msg or 'OK', 'informational', 'information'), h)
        return Resp(status, rec.res, h)

    # -- interactions ---------------------------------------------------------
    def read(self, rtype, rid, headers, base):
        with self.store.lock:
            rec = self.store.get(rtype, rid)
        if rec is None:
            virt = self.virtual_resource(rtype, rid, base)
            if virt is not None:
                return Resp(200, virt)
            if rtype in Package.TYPES:
                r = self.pkg.get(rtype, rid)
                if r is not None:
                    return Resp(200, r)
            raise FhirError(404, 'Resource %s/%s is not known' % (rtype, rid), 'not-found')
        if rec.deleted:
            raise FhirError(410, 'Resource %s/%s has been deleted' % (rtype, rid), 'deleted')
        etag = 'W/"%s"' % rec.vid
        h = {'ETag': etag, 'Last-Modified': http_date(rec.lu)}
        inm = headers.get('If-None-Match')
        if inm and inm.strip() in (etag, '"%s"' % rec.vid):
            return Resp(304, None, h)
        return Resp(200, rec.res, h)

    def vread(self, rtype, rid, vid, base):
        with self.store.lock:
            h = self.store.hist.get(rtype, {}).get(rid)
            if not h:
                if self.store.get(rtype, rid) is None and rtype in Package.TYPES:
                    r = self.pkg.get(rtype, rid)
                    if r is not None:
                        return Resp(200, r)
                raise FhirError(404, 'Resource %s/%s is not known' % (rtype, rid), 'not-found')
            for v, lu, method, res in h:
                if str(v) == vid:
                    if res is None:
                        raise FhirError(410, 'Version %s of %s/%s is a deletion' % (vid, rtype, rid), 'deleted')
                    return Resp(200, res, {'ETag': 'W/"%s"' % v, 'Last-Modified': http_date(lu)})
        raise FhirError(404, 'Version %s of %s/%s is not known' % (vid, rtype, rid), 'not-found')

    def create(self, rtype, res, headers, base):
        self.validate_resource(rtype, res)
        with self.store.lock:
            ine = headers.get('If-None-Exist')
            if ine:
                ids = self.conditional_ids(rtype, parse_qsl(ine.lstrip('?'), keep_blank_values=True), base)
                if len(ids) == 1:
                    rec = self.store.live(rtype, ids[0])
                    return self.write_resp(rec, 200, headers, base, 'Resource already exists')
                if len(ids) > 1:
                    raise FhirError(412, 'If-None-Exist criteria matched multiple resources', 'duplicate')
            rid = str(uuid.uuid4())
            rec, _ = self.store.put(rtype, rid, res, 'POST')
        return self.write_resp(rec, 201, headers, base, 'Created')

    def update(self, rtype, rid, res, headers, base):
        if not ID_RE.match(rid):
            raise FhirError(400, "Invalid id '%s'" % rid, 'invalid')
        if 'id' not in res:
            res['id'] = rid
        if res.get('id') != rid:
            raise FhirError(400, "Resource id '%s' does not match URL id '%s'" % (res.get('id'), rid), 'invalid')
        self.validate_resource(rtype, res)
        with self.store.lock:
            cur = self.store.get(rtype, rid)
            im = headers.get('If-Match')
            if im:
                if cur is None or cur.deleted or im.strip() not in ('W/"%s"' % cur.vid, '"%s"' % cur.vid):
                    raise FhirError(412, 'Version conflict (If-Match)', 'conflict')
            rec, created = self.store.put(rtype, rid, res, 'PUT')
        return self.write_resp(rec, 201 if created else 200, headers, base, 'Updated')

    def conditional_ids(self, rtype, params, base):
        crit = [(k, v) for k, v in params if k not in CONTROL_PARAMS]
        if not crit:
            raise FhirError(412, 'Conditional operation requires search criteria', 'invalid')
        return [r.id for r in self.run_search(rtype, crit, base, True)]

    def conditional_update(self, rtype, params, res, headers, base):
        with self.store.lock:
            ids = self.conditional_ids(rtype, params, base)
            if len(ids) > 1:
                raise FhirError(412, 'Conditional update matched multiple resources', 'duplicate')
            if ids:
                rid = ids[0]
                if res.get('id') and res['id'] != rid:
                    raise FhirError(400, 'Resource id does not match the matched resource', 'invalid')
            else:
                rid = res.get('id') or str(uuid.uuid4())
            res['id'] = rid
            return self.update(rtype, rid, res, headers, base)

    def delete(self, rtype, rid):
        with self.store.lock:
            self.store.delete(rtype, rid)
        return Resp(204, None)

    def conditional_delete(self, rtype, params, base):
        with self.store.lock:
            ids = self.conditional_ids(rtype, params, base)
            if len(ids) > 1:
                raise FhirError(412, 'Conditional delete matched multiple resources', 'multiple-matches')
            for i in ids:
                self.store.delete(rtype, i)
        return Resp(204, None)

    def patch(self, rtype, rid, body, headers, base):
        ctype = (headers.get('Content-Type') or '').lower()
        try:
            ops = json.loads(body.decode('utf-8') if isinstance(body, bytes) else body)
        except (ValueError, UnicodeDecodeError, AttributeError):
            raise FhirError(400, 'Invalid patch body', 'structure')
        if isinstance(ops, dict) and ops.get('resourceType') == 'Parameters':
            raise FhirError(415, 'FHIRPath Patch is not supported; use JSON Patch', 'not-supported')
        if not isinstance(ops, list):
            raise FhirError(400, 'JSON Patch body must be an array (%s)' % ctype, 'structure')
        with self.store.lock:
            cur = self.store.get(rtype, rid)
            if cur is None:
                raise FhirError(404, 'Resource %s/%s is not known' % (rtype, rid), 'not-found')
            if cur.deleted:
                raise FhirError(410, 'Resource %s/%s has been deleted' % (rtype, rid), 'deleted')
            im = headers.get('If-Match')
            if im and im.strip() not in ('W/"%s"' % cur.vid, '"%s"' % cur.vid):
                raise FhirError(412, 'Version conflict (If-Match)', 'conflict')
            doc = json_patch(copy.deepcopy(cur.res), ops)
            if not isinstance(doc, dict) or doc.get('id') != rid or doc.get('resourceType') != rtype:
                raise FhirError(422, 'Patch may not change resourceType or id', 'processing')
            self.validate_resource(rtype, doc)
            rec, _ = self.store.put(rtype, rid, doc, 'PATCH')
        return self.write_resp(rec, 200, headers, base, 'Patched')

    def history(self, rtype, rid, params, base):
        items = []
        with self.store.lock:
            if rtype and rid:
                h = self.store.hist.get(rtype, {}).get(rid)
                if not h:
                    raise FhirError(404, 'Resource %s/%s is not known' % (rtype, rid), 'not-found')
                items = [(rtype, rid) + v for v in h]
            else:
                types = [rtype] if rtype else list(self.store.hist.keys())
                for t in types:
                    for i, h in self.store.hist.get(t, {}).items():
                        items.extend((t, i) + v for v in h)
        since = None
        for k, v in params:
            if k == '_since':
                since = parse_date(v.replace(' ', '+'))
                if since is None:
                    raise FhirError(400, "Invalid _since value '%s'" % v, 'invalid')
        if since:
            items = [it for it in items if parse_date(it[3])[0] >= since[0]]
        items.sort(key=lambda it: (it[3], it[2]), reverse=True)
        try:
            count = min(int(dict(params).get('_count', DEFAULT_COUNT)), MAX_COUNT)
        except ValueError:
            raise FhirError(400, 'Invalid _count', 'invalid')
        total = len(items)
        items = items[:count]
        entries = []
        for t, i, vid, lu, method, res in items:
            e = {'fullUrl': '%s/%s/%s' % (base, t, i)}
            if res is not None:
                e['resource'] = res
            e['request'] = {'method': 'DELETE' if res is None else ('POST' if vid == 1 else 'PUT'),
                            'url': t if (vid == 1 and res is not None) else '%s/%s' % (t, i)}
            e['response'] = {'status': '204' if res is None else ('201' if vid == 1 else '200'),
                             'etag': 'W/"%s"' % vid, 'lastModified': lu}
            entries.append(e)
        path = '/' + '/'.join(x for x in (rtype, rid) if x) + ('/_history' if rtype else '_history')
        b = {'resourceType': 'Bundle', 'id': str(uuid.uuid4()), 'meta': {'lastUpdated': now_instant()},
             'type': 'history', 'total': total, 'link': [{'relation': 'self', 'url': base + path}]}
        if entries:
            b['entry'] = entries
        return Resp(200, b)

    def compartment_search(self, ctype, cid, rtype, params, base, headers):
        if ctype != 'Patient':
            raise FhirError(400, 'Only the Patient compartment is supported', 'not-supported')
        for p in ('patient', 'subject', 'beneficiary', 'target'):
            sp = get_sp(rtype, p)
            if sp is not None and sp.type == 'reference':
                return self.search_bundle(rtype, params, base, '/Patient/%s/%s' % (cid, rtype), headers,
                                          extra_crit=[(p, 'Patient/' + cid)])
        if rtype == 'Patient':
            return self.search_bundle(rtype, params, base, '/Patient/%s/Patient' % cid, headers,
                                      extra_crit=[('_id', cid)])
        raise FhirError(400, "Resource type '%s' is not in the Patient compartment" % rtype, 'not-supported')

    # =====================================================================
    # Batch / transaction
    # =====================================================================
    METHOD_ORDER = {'DELETE': 0, 'POST': 1, 'PUT': 2, 'PATCH': 2, 'GET': 3, 'HEAD': 3}

    def _local_url(self, url, base):
        url = url.strip()
        if base and url.startswith(base + '/'):
            return url[len(base) + 1:]
        if re.match(r'^https?://', url):
            sp = urlsplit(url)
            segs = [s for s in sp.path.split('/') if s]
            for i, s in enumerate(segs):
                if s in RESOURCE_TYPES or s.startswith('$') or s in ('metadata', '_history'):
                    return '/'.join(segs[i:]) + ('?' + sp.query if sp.query else '')
            return ('?' + sp.query) if sp.query else ''
        return url.lstrip('/')

    def process_bundle(self, bundle, base, headers):
        if bundle.get('resourceType') != 'Bundle':
            raise FhirError(400, 'Expected a Bundle resource', 'invalid')
        btype = bundle.get('type')
        if btype not in ('transaction', 'batch'):
            raise FhirError(400, "Bundle type '%s' cannot be processed; use transaction or batch" % btype,
                            'invalid')
        is_tx = btype == 'transaction'
        entries = bundle.get('entry') or []
        if not isinstance(entries, list):
            raise FhirError(400, 'Bundle.entry must be an array', 'structure')
        n = len(entries)
        plans = [None] * n
        results = [None] * n
        idmap = {}
        with self.store.lock:
            if is_tx:
                self.store.begin()
            try:
                seen_targets = set()
                for i, e in enumerate(entries):
                    try:
                        plans[i] = self._plan_entry(e, idmap, base, is_tx)
                        p = plans[i]
                        if is_tx and p['kind'] in ('create', 'update', 'patch', 'delete') and p.get('rid'):
                            key = (p['rtype'], p['rid'])
                            if key in seen_targets:
                                raise FhirError(400, 'Transaction contains multiple entries for %s/%s' % key,
                                                'duplicate')
                            seen_targets.add(key)
                    except FhirError as err:
                        if is_tx:
                            raise FhirError(err.status, 'Entry %d: %s' % (i, err.msg), err.code)
                        results[i] = self._error_entry(err)
                # resolve references between entries
                pending = []
                for p in plans:
                    if p and p.get('resource') is not None and p['kind'] in ('create', 'update'):
                        rewrite_refs(p['resource'], idmap)
                        pending.append(p)
                for i, p in enumerate(plans):
                    if p and p.get('resource') is not None and p['kind'] in ('create', 'update'):
                        try:
                            self._resolve_conditional_refs(p['resource'], pending, base, is_tx)
                        except FhirError as err:
                            if is_tx:
                                raise FhirError(err.status, 'Entry %d: %s' % (i, err.msg), err.code)
                            results[i] = self._error_entry(err)
                order = sorted(range(n), key=lambda i: self.METHOD_ORDER.get(
                    plans[i]['method'] if plans[i] else 'GET', 9))
                for i in order:
                    if plans[i] is None or results[i] is not None:
                        continue
                    try:
                        results[i] = self._exec_entry(plans[i], base, headers)
                    except FhirError as err:
                        if is_tx:
                            raise FhirError(err.status, 'Entry %d: %s' % (i, err.msg), err.code)
                        results[i] = self._error_entry(err)
            except FhirError:
                if is_tx:
                    self.store.rollback()
                raise
            except Exception:
                if is_tx:
                    self.store.rollback()
                raise
            if is_tx:
                self.store.commit()
        out = {'resourceType': 'Bundle', 'id': str(uuid.uuid4()), 'meta': {'lastUpdated': now_instant()},
               'type': 'transaction-response' if is_tx else 'batch-response',
               'link': [{'relation': 'self', 'url': base}], 'entry': results}
        return Resp(200, out)

    @staticmethod
    def _error_entry(err):
        return {'response': {'status': '%d %s' % (err.status, STATUS_TEXT.get(err.status, '')),
                             'outcome': err.outcome()}}

    def _plan_entry(self, e, idmap, base, is_tx):
        if not isinstance(e, dict):
            raise FhirError(400, 'Invalid entry', 'structure')
        req = e.get('request') or {}
        method = (req.get('method') or '').upper()
        url = req.get('url') or ''
        res = e.get('resource')
        full = e.get('fullUrl')
        if not method:
            raise FhirError(400, 'Entry is missing request.method', 'required')
        if res is not None and (not isinstance(res, dict) or not isinstance(res.get('resourceType'), str)):
            raise FhirError(400, 'Entry resource is invalid', 'structure')
        local = self._local_url(url, base)
        path, _, query = local.partition('?')
        segs = [unquote(s) for s in path.split('/') if s]
        plan = {'method': method, 'url': local, 'resource': res, 'full': full, 'req': req}
        if method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            if not segs and not (method == 'POST' and res is None):
                if res is None:
                    raise FhirError(400, 'Entry request.url is missing', 'required')
                segs = [res['resourceType']]
            rtype = segs[0] if segs else None
            if rtype not in RESOURCE_TYPES:
                raise FhirError(400, "Unknown resource type in request.url '%s'" % url, 'invalid')
            plan['rtype'] = rtype
        if method == 'POST':
            if len(segs) > 1:
                plan['kind'] = 'other'
                return plan
            if res is None:
                raise FhirError(400, 'POST entry requires a resource', 'required')
            if res.get('resourceType') != plan['rtype']:
                raise FhirError(400, 'Resource type does not match request.url', 'invalid')
            plan['kind'] = 'create'
            ine = req.get('ifNoneExist')
            if ine:
                ids = self.conditional_ids(plan['rtype'], parse_qsl(ine.lstrip('?'), keep_blank_values=True), base)
                if len(ids) > 1:
                    raise FhirError(412, 'ifNoneExist matched multiple resources', 'duplicate')
                if ids:
                    plan['kind'] = 'exists'
                    plan['rid'] = ids[0]
            if 'rid' not in plan:
                plan['rid'] = str(uuid.uuid4())
            self._map_full(full, plan['rtype'], plan['rid'], idmap)
        elif method == 'PUT':
            if res is None:
                raise FhirError(400, 'PUT entry requires a resource', 'required')
            if res.get('resourceType') != plan['rtype']:
                raise FhirError(400, 'Resource type does not match request.url', 'invalid')
            plan['kind'] = 'update'
            if len(segs) >= 2:
                plan['rid'] = segs[1]
                if not ID_RE.match(segs[1]):
                    raise FhirError(400, "Invalid id '%s'" % segs[1], 'invalid')
                if res.get('id') and res['id'] != segs[1]:
                    raise FhirError(400, "Resource id '%s' does not match request.url" % res['id'], 'invalid')
            else:
                ids = self.conditional_ids(plan['rtype'], parse_qsl(query, keep_blank_values=True), base)
                if len(ids) > 1:
                    raise FhirError(412, 'Conditional update matched multiple resources', 'duplicate')
                plan['rid'] = ids[0] if ids else (res.get('id') or str(uuid.uuid4()))
            self._map_full(full, plan['rtype'], plan['rid'], idmap)
        elif method == 'PATCH':
            plan['kind'] = 'patch'
            if len(segs) >= 2:
                plan['rid'] = segs[1]
            else:
                ids = self.conditional_ids(plan['rtype'], parse_qsl(query, keep_blank_values=True), base)
                if len(ids) != 1:
                    raise FhirError(412, 'Conditional patch must match exactly one resource', 'duplicate')
                plan['rid'] = ids[0]
        elif method == 'DELETE':
            plan['kind'] = 'delete'
            if len(segs) >= 2:
                plan['rid'] = segs[1]
            else:
                ids = self.conditional_ids(plan['rtype'], parse_qsl(query, keep_blank_values=True), base)
                if len(ids) > 1:
                    raise FhirError(412, 'Conditional delete matched multiple resources', 'multiple-matches')
                plan['rid'] = ids[0] if ids else None
        elif method in ('GET', 'HEAD'):
            plan['kind'] = 'get'
        else:
            raise FhirError(400, "Unsupported request.method '%s'" % method, 'not-supported')
        return plan

    @staticmethod
    def _map_full(full, rtype, rid, idmap):
        if not full or not isinstance(full, str):
            return
        target = '%s/%s' % (rtype, rid)
        idmap[full] = target
        ft, fid = parse_ref(full)
        if ft and fid and re.match(r'^https?://', full):
            if (ft, fid) != (rtype, rid):
                idmap.setdefault('%s/%s' % (ft, fid), target)

    def _resolve_conditional_refs(self, res, pending, base, is_tx):
        refs = []
        collect_refs(res, refs)
        for holder in refs:
            ref = holder['reference']
            m = re.match(r'^([A-Z][A-Za-z]+)\?(.*)$', ref)
            if not m:
                continue
            rtype, query = m.group(1), m.group(2)
            if rtype not in RESOURCE_TYPES:
                continue
            crit = parse_qsl(query, keep_blank_values=True)
            extra = []
            for p in pending:
                if p['rtype'] == rtype and p['kind'] in ('create', 'update'):
                    if self.store.live(rtype, p['rid']) is None:
                        rr = Rec(rtype, p['rid'], dict(p['resource'], id=p['rid']), 0, '', False, 0)
                        extra.append(rr)
            try:
                found = self.run_search(rtype, crit, base, True, extra_recs=extra)
            except FhirError as err:
                raise FhirError(400, 'Invalid conditional reference %s: %s' % (ref, err.msg), 'invalid')
            keys = sorted({(r.rtype, r.id) for r in found})
            if len(keys) == 1:
                holder['reference'] = '%s/%s' % keys[0]
            else:
                raise FhirError(400 if not keys else 412, 'Conditional reference %s matched %d resources'
                                % (ref, len(keys)), 'not-found' if not keys else 'multiple-matches')

    def _exec_entry(self, plan, base, headers):
        kind = plan['kind']
        rtype = plan.get('rtype')
        rid = plan.get('rid')
        full = plan.get('full')
        if kind == 'exists':
            rec = self.store.live(rtype, rid)
            return self._ok_entry(rec, '200 OK', base, full)
        if kind == 'create':
            res = plan['resource']
            self.validate_resource(rtype, res)
            rec, _ = self.store.put(rtype, rid, res, 'POST')
            return self._ok_entry(rec, '201 Created', base, full)
        if kind == 'update':
            res = plan['resource']
            res['id'] = rid
            self.validate_resource(rtype, res)
            cur = self.store.get(rtype, rid)
            im = plan['req'].get('ifMatch')
            if im and (cur is None or im.strip() not in ('W/"%s"' % cur.vid, '"%s"' % cur.vid)):
                raise FhirError(412, 'Version conflict (ifMatch)', 'conflict')
            rec, created = self.store.put(rtype, rid, res, 'PUT')
            return self._ok_entry(rec, '201 Created' if created else '200 OK', base, full)
        if kind == 'patch':
            res = plan['resource']
            body = None
            if isinstance(res, dict) and res.get('resourceType') == 'Binary' and res.get('data'):
                body = base64.b64decode(res['data'])
            elif isinstance(res, dict) and res.get('resourceType') == 'Parameters':
                body = json.dumps(res).encode()
            if body is None:
                raise FhirError(400, 'PATCH entry requires a Binary containing a JSON Patch', 'required')
            r = self.patch(rtype, rid, body, {'Content-Type': 'application/json-patch+json'}, base)
            rec = self.store.live(rtype, rid)
            return self._ok_entry(rec, '200 OK', base, full)
        if kind == 'delete':
            if rid:
                self.store.delete(rtype, rid)
            return {'response': {'status': '204 No Content'}}
        if kind in ('get', 'other'):
            local = plan['url']
            path, _, query = local.partition('?')
            segs = [unquote(s) for s in path.split('/') if s]
            params = parse_qsl(query, keep_blank_values=True)
            body = json.dumps(plan['resource']).encode() if plan.get('resource') is not None else b''
            h = {'Content-Type': 'application/fhir+json'}
            r = self.dispatch(plan['method'], segs, params, body, h, base)
            e = {'response': {'status': '%d %s' % (r.status, STATUS_TEXT.get(r.status, ''))}}
            if r.body is not None:
                e['resource'] = r.body
            if 'ETag' in r.headers:
                e['response']['etag'] = r.headers['ETag']
            return e
        raise FhirError(400, 'Unsupported entry', 'not-supported')

    @staticmethod
    def _ok_entry(rec, status, base, full=None):
        e = {}
        e['fullUrl'] = '%s/%s/%s' % (base, rec.rtype, rec.id)
        e['resource'] = rec.res
        e['response'] = {'status': status,
                         'location': '%s/%s/_history/%s' % (rec.rtype, rec.id, rec.vid),
                         'etag': 'W/"%s"' % rec.vid, 'lastModified': rec.lu}
        return e

    # =====================================================================
    # Operations
    # =====================================================================
    def operation(self, rtype, rid, op, method, params, body, headers, base):
        if method == 'POST' and body:
            ctype = (headers.get('Content-Type') or '').lower()
            if 'x-www-form-urlencoded' in ctype:
                params = params + self.form_params(body, headers)
            else:
                p = self.parse_body(body, headers)
                if p.get('resourceType') != 'Parameters':
                    raise FhirError(400, 'Operation body must be a Parameters resource', 'invalid')
                params = params + parameters_to_list(p)
        elif method not in ('GET', 'POST'):
            raise FhirError(405, 'Method not allowed', 'not-supported')
        if rtype == 'DocumentReference' and op == 'docref' and rid is None:
            return self.op_docref(params, base)
        if rtype == 'ValueSet' and op == 'expand':
            return self.op_expand(rid, params, base)
        if rtype == 'Patient' and op == 'everything' and rid:
            return self.op_everything(rid, base)
        raise FhirError(404, "Operation $%s is not supported on %s" % (op, rtype), 'not-supported')

    # -- $docref ---------------------------------------------------------------
    def op_docref(self, params, base):
        pv = [v for k, v in params if k == 'patient']
        if not pv or not pv[0]:
            raise FhirError(400, "The 'patient' parameter is required", 'required')
        pid = pv[0].split('/')[-1]
        start = end = None
        for k, v in params:
            if k == 'start':
                start = parse_date(v.replace(' ', '+'))
                if start is None:
                    raise FhirError(400, "Invalid start '%s'" % v, 'invalid')
            elif k == 'end':
                end = parse_date(v.replace(' ', '+'))
                if end is None:
                    raise FhirError(400, "Invalid end '%s'" % v, 'invalid')
        types = []
        for k, v in params:
            if k == 'type' and v:
                s, c = parse_token_value(v) if isinstance(v, str) else (v.get('system'), v.get('code'))
                types.append((s, c))
        profiles = [v for k, v in params if k == 'profile' and v]
        on_demand = any(k == 'on-demand' and str(v).lower() == 'true' for k, v in params)
        bundle = {'resourceType': 'Bundle', 'id': str(uuid.uuid4()), 'meta': {'lastUpdated': now_instant()},
                  'type': 'searchset', 'total': 0,
                  'link': [{'relation': 'self', 'url': base + '/DocumentReference/$docref?' + urlencode(
                      [(k, v if isinstance(v, str) else json.dumps(v)) for k, v in params])}]}
        with self.store.lock:
            patient = self.store.live('Patient', pid)
            if patient is None:
                return Resp(200, bundle)
            docs = []
            if not on_demand:
                docs = self.run_search('DocumentReference', [('patient', 'Patient/' + pid)], base)
            want_types = types or ([] if (start or end) else [(LOINC, CCD_CODE)])

            def type_ok(rec):
                if not want_types:
                    return True
                return any(token_eq(rec.vals('type'), s, c) for s, c in want_types)

            def date_ok(rec):
                if not (start or end):
                    return True
                lo = start[0] if start else DT_MIN
                hi = end[1] if end else DT_MAX
                ivs = rec.vals('period') or rec.vals('date')
                if not ivs:
                    return False
                return any(a < hi and b > lo for a, b in ivs)

            def profile_ok(rec):
                if not profiles:
                    return True
                return any(p.split('|')[0] in [x.split('|')[0] for x in rec.vals('_profile')] for p in profiles)

            sel = [r for r in docs if type_ok(r) and date_ok(r) and profile_ok(r)]
            if not (start or end):
                cur = [r for r in sel if r.res.get('status') == 'current']
                sel = cur or sel
            sel.sort(key=lambda r: max((iv[0] for iv in r.vals('date')), default=DT_MIN), reverse=True)
            resources = [r.res for r in sel]
            wants_ccd = (not types) or any(c == CCD_CODE and (s in (None, LOINC)) for s, c in types)
            has_ccd = any(token_eq(r.vals('type'), LOINC, CCD_CODE) for r in sel)
            if wants_ccd and not has_ccd and (not profiles or any(
                    'us-core-documentreference' in p for p in profiles)):
                resources.append(self.generate_ccd_docref(pid, base))
        bundle['total'] = len(resources)
        if resources:
            bundle['entry'] = [{'fullUrl': '%s/DocumentReference/%s' % (base, r['id']), 'resource': r,
                                'search': {'mode': 'match'}} for r in resources]
        return Resp(200, bundle)

    def virtual_resource(self, rtype, rid, base):
        if rid.startswith('ccd-') and rtype in ('DocumentReference', 'Bundle'):
            pid = rid[4:]
            with self.store.lock:
                if self.store.live('Patient', pid) is None:
                    return None
                if rtype == 'DocumentReference':
                    return self.generate_ccd_docref(pid, base)
                return self.generate_ccd_bundle(pid, base)
        return None

    def generate_ccd_docref(self, pid, base):
        patient = self.store.live('Patient', pid).res
        now = now_instant()
        doc = {
            'resourceType': 'DocumentReference', 'id': 'ccd-' + pid,
            'meta': {'lastUpdated': now,
                     'profile': ['http://hl7.org/fhir/us/core/StructureDefinition/us-core-documentreference']},
            'identifier': [{'system': 'urn:ietf:rfc:3986', 'value': 'urn:uuid:' + str(uuid.uuid5(
                uuid.NAMESPACE_URL, base + '/ccd/' + pid))}],
            'status': 'current', 'docStatus': 'final',
            'type': {'coding': [{'system': LOINC, 'code': CCD_CODE, 'display': 'Summary of episode note'}],
                     'text': 'Continuity of Care Document'},
            'category': [{'coding': [{
                'system': 'http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category',
                'code': 'clinical-note', 'display': 'Clinical Note'}]}],
            'subject': {'reference': 'Patient/' + pid},
            'date': now,
            'content': [{'attachment': {'contentType': 'application/fhir+json',
                                        'url': '%s/Bundle/ccd-%s' % (base, pid),
                                        'title': 'Continuity of Care Document (on-demand)'},
                         'format': {'system': 'http://terminology.hl7.org/CodeSystem/v3-HL7DocumentFormatCodes',
                                    'code': 'urn:hl7-org:sdwg:ccda-structuredBody:2.1',
                                    'display': 'For documents following C-CDA 2.1 constraints using a '
                                               'structured body.'}}],
        }
        org = (patient.get('managingOrganization') or {}).get('reference')
        if org:
            doc['custodian'] = {'reference': org}
            doc['author'] = [{'reference': org}]
        return doc

    def generate_ccd_bundle(self, pid, base):
        patient = self.store.live('Patient', pid).res
        sections = [
            ('Allergies and Intolerances', '48765-2', 'AllergyIntolerance', None),
            ('Medications', '10160-0', 'MedicationRequest', None),
            ('Problems', '11450-4', 'Condition', None),
            ('Results', '30954-2', 'Observation', 'laboratory'),
            ('Vital Signs', '8716-3', 'Observation', 'vital-signs'),
            ('Procedures', '47519-4', 'Procedure', None),
            ('Immunizations', '11369-6', 'Immunization', None),
            ('Social History', '29762-2', 'Observation', 'social-history'),
        ]
        now = now_instant()
        comp_id = 'ccd-composition-' + pid
        entries = []
        comp_sections = []
        seen = set()
        for title, code, rt, cat in sections:
            crit = [('patient', 'Patient/' + pid)]
            if cat:
                crit.append(('category', cat))
            recs = self.run_search(rt, crit, base)
            sec = {'title': title, 'code': {'coding': [{'system': LOINC, 'code': code}]},
                   'text': {'status': 'generated',
                            'div': '<div xmlns="http://www.w3.org/1999/xhtml">%d %s entries</div>'
                                   % (len(recs), html_escape(title))}}
            if recs:
                sec['entry'] = [{'reference': '%s/%s' % (r.rtype, r.id)} for r in recs]
                for r in recs:
                    if (r.rtype, r.id) not in seen:
                        seen.add((r.rtype, r.id))
                        entries.append({'fullUrl': '%s/%s/%s' % (base, r.rtype, r.id), 'resource': r.res})
            else:
                sec['emptyReason'] = {'coding': [{
                    'system': 'http://terminology.hl7.org/CodeSystem/list-empty-reason', 'code': 'unavailable'}]}
            comp_sections.append(sec)
        author = (patient.get('managingOrganization') or {}).get('reference')
        composition = {
            'resourceType': 'Composition', 'id': comp_id, 'status': 'final',
            'type': {'coding': [{'system': LOINC, 'code': CCD_CODE, 'display': 'Summary of episode note'}]},
            'subject': {'reference': 'Patient/' + pid}, 'date': now,
            'author': [{'reference': author}] if author else [{'display': 'US Core FHIR Server'}],
            'title': 'Continuity of Care Document', 'section': comp_sections,
        }
        return {
            'resourceType': 'Bundle', 'id': 'ccd-' + pid, 'meta': {'lastUpdated': now},
            'identifier': {'system': 'urn:ietf:rfc:3986',
                           'value': 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL, base + '/ccdb/' + pid))},
            'type': 'document', 'timestamp': now,
            'entry': [{'fullUrl': '%s/Composition/%s' % (base, comp_id), 'resource': composition},
                      {'fullUrl': '%s/Patient/%s' % (base, pid), 'resource': patient}] + entries,
        }

    def op_everything(self, pid, base):
        with self.store.lock:
            p = self.store.live('Patient', pid)
            if p is None:
                raise FhirError(404, 'Patient/%s is not known' % pid, 'not-found')
            out = [p]
            for t in sorted(self.store.recs):
                for pn in ('patient', 'subject', 'beneficiary'):
                    sp = get_sp(t, pn)
                    if sp is not None and sp.type == 'reference':
                        out += self.run_search(t, [(pn, 'Patient/' + pid)], base)
                        break
            seen, uniq = set(), []
            for r in out:
                if (r.rtype, r.id) not in seen:
                    seen.add((r.rtype, r.id))
                    uniq.append(r)
        b = {'resourceType': 'Bundle', 'id': str(uuid.uuid4()), 'meta': {'lastUpdated': now_instant()},
             'type': 'searchset', 'total': len(uniq),
             'entry': [{'fullUrl': '%s/%s/%s' % (base, r.rtype, r.id), 'resource': r.res,
                        'search': {'mode': 'match'}} for r in uniq]}
        return Resp(200, b)

    # -- $expand ---------------------------------------------------------------
    def find_valueset(self, url):
        if not url:
            return None
        base_url = url.split('|')[0]
        for r in self.store.all('ValueSet'):
            if r.res.get('url') == base_url:
                return r.res
        vs = self.pkg.by_canonical(base_url)
        if vs and vs.get('resourceType') == 'ValueSet':
            return vs
        return None

    def find_codesystem(self, url):
        for r in self.store.all('CodeSystem'):
            if r.res.get('url') == url:
                return r.res
        cs = self.pkg.by_canonical(url)
        if cs and cs.get('resourceType') == 'CodeSystem':
            return cs
        if url in KNOWN_CODESYSTEMS:
            return {'resourceType': 'CodeSystem', 'url': url, 'content': 'complete',
                    'concept': [{'code': c, 'display': d} for c, d in KNOWN_CODESYSTEMS[url]]}
        return None

    def expand_concepts(self, vs, depth=0):
        """Best effort expansion -> list of {'system','code','display'}; returns (list, complete)."""
        out, _complete = self._expand(vs, depth)
        return out

    def _expand(self, vs, depth=0):
        if depth > 8:
            return [], False
        if vs.get('expansion', {}).get('contains'):
            return [dict(system=c.get('system'), code=c.get('code'), display=c.get('display'))
                    for c in flatten_contains(vs['expansion']['contains'])], True
        out = []
        complete = True
        compose = vs.get('compose') or {}
        for inc in compose.get('include') or []:
            part = None
            system = inc.get('system')
            if inc.get('concept'):
                part = [dict(system=system, code=c.get('code'), display=c.get('display'))
                        for c in inc['concept']]
            elif system and not inc.get('filter'):
                cs = self.find_codesystem(system)
                if cs:
                    part = [dict(system=system, code=c.get('code'), display=c.get('display'))
                            for c in flatten_concepts(cs.get('concept') or [])]
                else:
                    complete = False
            elif system and inc.get('filter'):
                cs = self.find_codesystem(system)
                if cs:
                    part = self._filter_cs(cs, inc['filter'])
                if part is None:
                    complete = False
            for vurl in inc.get('valueSet') or []:
                sub = self.find_valueset(vurl)
                if sub is None:
                    complete = False
                    continue
                sc, scomp = self._expand(sub, depth + 1)
                complete = complete and scomp
                keys = {(c['system'], c['code']) for c in sc}
                part = sc if part is None else [c for c in part if (c['system'], c['code']) in keys]
            if part:
                out.extend(part)
        excl = set()
        for exc in compose.get('exclude') or []:
            for c in exc.get('concept') or []:
                excl.add((exc.get('system'), c.get('code')))
        seen = set()
        res = []
        for c in out:
            k = (c['system'], c['code'])
            if k in excl or k in seen:
                continue
            seen.add(k)
            res.append(c)
        return res, complete

    def _filter_cs(self, cs, filters):
        concepts = flatten_concepts(cs.get('concept') or [], with_parents=True)
        result = None
        for f in filters:
            op, val, prop = f.get('op'), f.get('value'), f.get('property')
            if prop == 'concept' and op in ('is-a', 'descendent-of'):
                sel = {c['code'] for c in concepts if (op == 'is-a' and c['code'] == val) or val in c['_parents']}
            elif prop == 'concept' and op == '=':
                sel = {val}
            else:
                return None
            result = sel if result is None else result & sel
        return [dict(system=cs.get('url'), code=c['code'], display=c.get('display'))
                for c in concepts if c['code'] in (result or set())]

    def op_expand(self, rid, params, base):
        p = {}
        for k, v in params:
            p.setdefault(k, v)
        vs = None
        if rid:
            rec = self.store.live('ValueSet', rid)
            vs = rec.res if rec else self.pkg.get('ValueSet', rid)
            if vs is None:
                raise FhirError(404, 'ValueSet/%s is not known' % rid, 'not-found')
        elif isinstance(p.get('valueSet'), dict):
            vs = p['valueSet']
        elif p.get('url'):
            vs = self.find_valueset(p['url'])
            if vs is None:
                raise FhirError(404, "ValueSet '%s' is not known to this server" % p['url'], 'not-found')
        extra = []
        if vs is None and p.get('context'):
            vs, extra = self.context_valueset(p['context'], p.get('contextDirection'))
        if vs is None:
            raise FhirError(400, "One of 'url', 'valueSet' or 'context' is required", 'required')
        concepts, complete = self._expand(vs)
        keys = {(c['system'], c['code']) for c in concepts}
        for c in extra:
            if (c['system'], c['code']) not in keys:
                keys.add((c['system'], c['code']))
                concepts.append(c)
        filt = p.get('filter')
        if filt:
            nf = norm(filt)
            concepts = [c for c in concepts if nf in norm(c.get('display') or '') or nf in norm(c.get('code') or '')]
        total = len(concepts)
        try:
            offset = int(p.get('offset', 0))
            count = int(p.get('count', total))
        except ValueError:
            raise FhirError(400, 'Invalid offset/count', 'invalid')
        page = concepts[offset:offset + count]
        out = {k: v for k, v in vs.items() if k not in ('text', 'expansion', 'compose')}
        out['resourceType'] = 'ValueSet'
        out['expansion'] = {'identifier': 'urn:uuid:' + str(uuid.uuid4()), 'timestamp': now_instant(),
                            'total': total, 'offset': offset}
        params_out = []
        if p.get('context'):
            params_out.append({'name': 'context', 'valueUri': p['context']})
        if p.get('contextDirection'):
            params_out.append({'name': 'contextDirection', 'valueCode': p['contextDirection']})
        if not complete:
            params_out.append({'name': 'incomplete', 'valueBoolean': True})
        if params_out:
            out['expansion']['parameter'] = params_out
        if page:
            out['expansion']['contains'] = [{k: v for k, v in c.items() if v is not None} for c in page]
        return Resp(200, out)

    def context_valueset(self, context, direction):
        sd_url, _, path = context.partition('#')
        sd = self.pkg.by_canonical(sd_url)
        if sd is None or sd.get('resourceType') != 'StructureDefinition':
            raise FhirError(404, "Unknown context '%s'" % context, 'not-found')
        binding_vs = None
        for el in (sd.get('snapshot') or {}).get('element', []) + (sd.get('differential') or {}).get('element', []):
            if el.get('path') == path or el.get('id') == path:
                b = el.get('binding') or {}
                if b.get('valueSet'):
                    binding_vs = b['valueSet']
                    break
        if binding_vs is None:
            raise FhirError(404, "No terminology binding for context '%s'" % context, 'not-found')
        vs = self.find_valueset(binding_vs)
        if vs is None:
            vs = {'resourceType': 'ValueSet', 'url': binding_vs.split('|')[0], 'status': 'active'}
        extra = []
        rtype, _, elem = path.partition('.')
        if path == 'DocumentReference.type':
            note = self.find_valueset('http://hl7.org/fhir/us/core/ValueSet/us-core-clinical-note-type')
            if note:
                extra += self.expand_concepts(note)
        if rtype in RESOURCE_TYPES and elem:
            seen = set()
            with self.store.lock:
                for rec in self.store.all(rtype):
                    for v in eval_elem(rec.res, elem):
                        for c in (v.get('coding') or []) if isinstance(v, dict) else []:
                            k = (c.get('system'), c.get('code'))
                            if c.get('code') and k not in seen:
                                seen.add(k)
                                extra.append(dict(system=c.get('system'), code=c.get('code'),
                                                  display=c.get('display')))
        return vs, extra

    # =====================================================================
    # CapabilityStatement
    # =====================================================================
    def capability_statement(self, base):
        if self._cs_template is None:
            try:
                with open(os.path.join(PKG, 'CapabilityStatement-us-core-server.json'), encoding='utf-8') as f:
                    src = json.load(f)
            except (OSError, ValueError):
                src = {'rest': [{'mode': 'server', 'resource': []}]}
            self._cs_template = self._build_cs(src)
        cs = copy.deepcopy(self._cs_template)
        cs['date'] = now_instant()
        cs['implementation'] = {'description': 'US Core 8.0.0 FHIR R4 server', 'url': base}
        return cs

    def _build_cs(self, src):
        def strip_exp(obj):
            if isinstance(obj, dict):
                if 'extension' in obj:
                    exts = [e for e in obj['extension'] if not str(e.get('url', '')).endswith(
                        'capabilitystatement-expectation')]
                    if exts:
                        obj['extension'] = exts
                    else:
                        del obj['extension']
                for k in list(obj.keys()):
                    if k.startswith('_'):
                        v = obj[k]
                        strip_exp(v)
                        if not v or (isinstance(v, list) and all(not x for x in v)) or (
                                isinstance(v, dict) and not v):
                            del obj[k]
                    else:
                        strip_exp(obj[k])
            elif isinstance(obj, list):
                for x in obj:
                    strip_exp(x)

        rest_src = (src.get('rest') or [{}])[0]
        resources = copy.deepcopy(rest_src.get('resource') or [])
        strip_exp(resources)
        listed = set()
        for r in resources:
            listed.add(r['type'])
            known = {sp['name'] for sp in r.get('searchParam', [])}
            extra = []
            for name, sp in sorted(all_params(r['type']).items()):
                if name not in known and name in ('_id', '_lastUpdated') or (
                        name not in known and r['type'] in ('Patient', 'Observation', 'Encounter') and name in (
                            'gender', 'race', 'ethnicity', 'subject', 'encounter', 'identifier')):
                    extra.append({'name': name, 'type': sp.type})
            if extra:
                r['searchParam'] = r.get('searchParam', []) + extra
            for it in r.get('interaction', []):
                pass
            r['versioning'] = 'versioned'
            r['readHistory'] = True
            r['updateCreate'] = True
            r['conditionalCreate'] = True
            r['conditionalUpdate'] = True
            r['conditionalDelete'] = 'single'
            r['referencePolicy'] = ['literal', 'local']
            if r['type'] == 'Provenance' and not r.get('searchParam'):
                r['searchParam'] = [{'name': n, 'type': all_params('Provenance')[n].type}
                                    for n in ('target', 'patient', 'agent', 'recorded')]
                r['interaction'] = r.get('interaction', [])
        for extra_type in ('Binary', 'Bundle', 'CodeSystem', 'StructureDefinition', 'OperationDefinition',
                           'SearchParameter'):
            if extra_type not in listed:
                resources.append({'type': extra_type, 'interaction': [
                    {'code': c} for c in ('read', 'vread', 'search-type', 'create', 'update', 'delete',
                                          'history-instance')]})
        for r in resources:
            if r['type'] == 'ValueSet':
                r['interaction'] = [{'code': c} for c in ('read', 'search-type')]
                r['searchParam'] = [{'name': 'url', 'type': 'uri'}, {'name': 'name', 'type': 'string'}]
                r['operation'] = [{'name': 'expand', 'definition': 'http://hl7.org/fhir/OperationDefinition/ValueSet-expand',
                                   'documentation': 'Supports url, valueSet, context, contextDirection, filter, '
                                                    'count and offset.'}]
        resources.sort(key=lambda r: r['type'])
        security = {
            'cors': True,
            'service': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/restful-security-service',
                                     'code': 'SMART-on-FHIR'}]}],
            'description': 'Every request (except /metadata) requires an Authorization: Bearer <token> header; '
                           'requests without one receive HTTP 401.',
        }
        rest = {
            'mode': 'server',
            'documentation': 'US Core 8.0.0 server. Searches support the US Core search parameters and their '
                             'combinations, standard FHIR R4 modifiers and comparators, chaining, _include, '
                             '_revinclude=Provenance:target, _sort, _count paging and _lastUpdated (which '
                             'detects any create, update or patch of a resource).',
            'security': security,
            'resource': resources,
            'interaction': [{'code': 'transaction'}, {'code': 'batch'}, {'code': 'history-system'},
                            {'code': 'search-system'}],
            'searchParam': [{'name': n, 'type': t} for n, t in (
                ('_id', 'token'), ('_lastUpdated', 'date'), ('_profile', 'uri'), ('_tag', 'token'),
                ('_security', 'token'), ('_source', 'uri'))],
        }
        return {
            'resourceType': 'CapabilityStatement',
            'id': 'us-core-server-instance',
            'url': 'urn:uuid:%s' % uuid.uuid5(uuid.NAMESPACE_URL, 'us-core-server-instance'),
            'version': '1.0.0',
            'name': 'USCoreFHIRServer',
            'title': 'US Core 8.0.0 FHIR Server',
            'status': 'active',
            'experimental': False,
            'date': now_instant(),
            'publisher': 'US Core FHIR Server',
            'description': 'Instance CapabilityStatement for a FHIR R4 server implementing the US Core 8.0.0 '
                           'server CapabilityStatement.',
            'kind': 'instance',
            'instantiates': ['%s|%s' % (US_CORE_CS, src.get('version', '8.0.0'))],
            'software': {'name': 'US Core FHIR Server (Python)', 'version': '1.0.0'},
            'fhirVersion': '4.0.1',
            'format': ['json', 'application/fhir+json'],
            'patchFormat': ['application/json-patch+json'],
            'implementationGuide': ['http://hl7.org/fhir/us/core/ImplementationGuide/hl7.fhir.us.core|8.0.0'],
            'rest': [rest],
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def html_escape(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def flatten_contains(items):
    out = []
    for c in items or []:
        if c.get('code'):
            out.append(c)
        out.extend(flatten_contains(c.get('contains')))
    return out


def flatten_concepts(items, parents=(), with_parents=False):
    out = []
    for c in items or []:
        d = {'code': c.get('code'), 'display': c.get('display')}
        if with_parents:
            d['_parents'] = set(parents)
        out.append(d)
        out.extend(flatten_concepts(c.get('concept'), parents + (c.get('code'),), with_parents))
    return out


def eval_elem(res, elem):
    cur = [res]
    for seg in elem.split('.'):
        nxt = []
        for c in cur:
            if isinstance(c, dict) and seg in c:
                v = c[seg]
                nxt.extend(v if isinstance(v, list) else [v])
        cur = nxt
    return cur


def parameters_to_list(p):
    out = []
    for prm in p.get('parameter') or []:
        name = prm.get('name')
        if not name:
            continue
        if 'resource' in prm:
            out.append((name, prm['resource']))
            continue
        for k, v in prm.items():
            if k.startswith('value'):
                if isinstance(v, bool):
                    v = 'true' if v else 'false'
                elif isinstance(v, dict) and k == 'valueCoding':
                    v = '%s|%s' % (v.get('system') or '', v.get('code') or '') if v.get('system') else v.get('code', '')
                elif not isinstance(v, str):
                    v = str(v)
                out.append((name, v))
                break
    return out


def collect_refs(obj, out):
    if isinstance(obj, dict):
        if isinstance(obj.get('reference'), str):
            out.append(obj)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                collect_refs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_refs(v, out)


def rewrite_refs(obj, idmap):
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if isinstance(v, str):
                if k == 'reference':
                    if v in idmap:
                        obj[k] = idmap[v]
                    else:
                        base, sep, frag = v.partition('#')
                        hist = re.match(r'^(.*)/_history/([^/]+)$', base)
                        if sep and base in idmap:
                            obj[k] = idmap[base] + '#' + frag
                        elif hist and hist.group(1) in idmap:
                            obj[k] = idmap[hist.group(1)]
                elif v.startswith('urn:') and v in idmap:
                    obj[k] = idmap[v]
                elif k == 'div' and 'urn:' in v:
                    def sub(m):
                        return idmap.get(m.group(0), m.group(0))
                    obj[k] = re.sub(r'urn:(?:uuid|oid):[A-Za-z0-9\-\.]+', sub, v)
            elif isinstance(v, (dict, list)):
                rewrite_refs(v, idmap)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, str) and v.startswith('urn:') and v in idmap:
                obj[i] = idmap[v]
            elif isinstance(v, (dict, list)):
                rewrite_refs(v, idmap)


def _ptr_parts(path):
    if path == '':
        return []
    if not path.startswith('/'):
        raise FhirError(400, "Invalid JSON pointer '%s'" % path, 'invalid')
    return [p.replace('~1', '/').replace('~0', '~') for p in path[1:].split('/')]


def _ptr_get(doc, parts):
    cur = doc
    for p in parts:
        if isinstance(cur, list):
            try:
                cur = cur[int(p)]
            except (ValueError, IndexError):
                raise FhirError(422, 'Patch path not found', 'processing')
        elif isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            raise FhirError(422, 'Patch path not found', 'processing')
    return cur


def json_patch(doc, ops):
    for op in ops:
        if not isinstance(op, dict) or 'op' not in op or 'path' not in op:
            raise FhirError(400, 'Invalid JSON Patch operation', 'invalid')
        kind = op['op']
        parts = _ptr_parts(op['path'])
        if kind == 'test':
            if _ptr_get(doc, parts) != op.get('value'):
                raise FhirError(422, 'JSON Patch test failed', 'processing')
            continue
        if kind in ('copy', 'move'):
            src = _ptr_parts(op.get('from', ''))
            val = copy.deepcopy(_ptr_get(doc, src))
            if kind == 'move':
                parent = _ptr_get(doc, src[:-1])
                if isinstance(parent, list):
                    parent.pop(int(src[-1]))
                else:
                    del parent[src[-1]]
            kind, op = 'add', {'value': val}
        if not parts:
            if kind in ('add', 'replace'):
                doc = op.get('value')
                continue
            raise FhirError(422, 'Cannot remove the document root', 'processing')
        parent = _ptr_get(doc, parts[:-1])
        last = parts[-1]
        if kind == 'add':
            if isinstance(parent, list):
                if last == '-':
                    parent.append(op.get('value'))
                else:
                    try:
                        parent.insert(int(last), op.get('value'))
                    except ValueError:
                        raise FhirError(422, 'Invalid array index', 'processing')
            elif isinstance(parent, dict):
                parent[last] = op.get('value')
            else:
                raise FhirError(422, 'Patch path not found', 'processing')
        elif kind == 'remove':
            try:
                if isinstance(parent, list):
                    parent.pop(int(last))
                else:
                    del parent[last]
            except (ValueError, IndexError, KeyError, TypeError):
                raise FhirError(422, 'Patch path not found', 'processing')
        elif kind == 'replace':
            try:
                if isinstance(parent, list):
                    parent[int(last)] = op.get('value')
                elif isinstance(parent, dict) and last in parent:
                    parent[last] = op.get('value')
                else:
                    raise KeyError(last)
            except (ValueError, IndexError, KeyError):
                raise FhirError(422, 'Patch path not found', 'processing')
        else:
            raise FhirError(400, "Unsupported JSON Patch op '%s'" % kind, 'not-supported')
    return doc


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------
APP = App()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'USCoreFHIR/1.0'

    def log_message(self, fmt, *args):
        if os.environ.get('FHIR_DEBUG'):
            sys.stderr.write('%s - %s\n' % (self.address_string(), fmt % args))

    def do_GET(self):
        self.handle_any('GET')

    def do_HEAD(self):
        self.handle_any('HEAD')

    def do_POST(self):
        self.handle_any('POST')

    def do_PUT(self):
        self.handle_any('PUT')

    def do_DELETE(self):
        self.handle_any('DELETE')

    def do_PATCH(self):
        self.handle_any('PATCH')

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, Accept, Prefer, '
                                                         'If-Match, If-None-Match, If-None-Exist')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def read_body(self):
        te = (self.headers.get('Transfer-Encoding') or '').lower()
        if 'chunked' in te:
            chunks = []
            while True:
                line = self.rfile.readline()
                if not line:
                    break
                size = int(line.split(b';')[0].strip() or b'0', 16)
                if size == 0:
                    self.rfile.readline()
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            return b''.join(chunks)
        length = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(length) if length > 0 else b''

    def base_url(self):
        host = self.headers.get('Host') or ('localhost:%d' % self.server.server_address[1])
        proto = self.headers.get('X-Forwarded-Proto') or 'http'
        return '%s://%s' % (proto, host)

    def handle_any(self, method):
        pretty = False
        try:
            body = self.read_body()
            url = urlsplit(self.path)
            params = parse_qsl(url.query, keep_blank_values=True)
            pretty = any(k == '_pretty' and v == 'true' for k, v in params)
            segs = [unquote(s) for s in url.path.split('/') if s]
            if segs and segs[0] == 'fhir' and (len(segs) == 1 or segs[1] in RESOURCE_TYPES or segs[1] in (
                    'metadata', '_history', '.well-known')):
                segs = segs[1:]
            if segs[:2] == ['.well-known', 'smart-configuration']:
                resp = Resp(200, self.smart_config())
            elif not self.authorized(segs):
                resp = Resp(401, operation_outcome('Missing or invalid bearer token', 'login'),
                            {'WWW-Authenticate': 'Bearer realm="fhir"'})
            else:
                resp = APP.dispatch(method, segs, params, body, self.headers, self.base_url())
        except FhirError as e:
            resp = Resp(e.status, e.outcome())
        except SearchError as e:
            resp = Resp(e.status, operation_outcome(e.msg, e.code))
        except Exception as e:  # pragma: no cover
            traceback.print_exc()
            resp = Resp(500, operation_outcome('Internal error: %s' % e, 'exception'))
        self.send(resp, method, pretty)

    def authorized(self, segs):
        if segs[:1] == ['metadata']:
            return True
        auth = self.headers.get('Authorization') or ''
        parts = auth.split(None, 1)
        return len(parts) == 2 and parts[0].lower() == 'bearer' and parts[1].strip() != ''

    def smart_config(self):
        b = self.base_url()
        return {'authorization_endpoint': b + '/auth/authorize', 'token_endpoint': b + '/auth/token',
                'capabilities': ['launch-standalone', 'client-public', 'client-confidential-symmetric',
                                 'context-standalone-patient', 'permission-patient', 'permission-v2'],
                'scopes_supported': ['openid', 'fhirUser', 'launch/patient', 'patient/*.rs', 'user/*.rs',
                                     'offline_access'],
                'response_types_supported': ['code'], 'code_challenge_methods_supported': ['S256'],
                'grant_types_supported': ['authorization_code']}

    def send(self, resp, method, pretty=False):
        data = b''
        if resp.body is not None and resp.status != 304:
            if pretty:
                data = json.dumps(resp.body, ensure_ascii=False, indent=2).encode('utf-8')
            else:
                data = json.dumps(resp.body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        try:
            self.send_response(resp.status, STATUS_TEXT.get(resp.status))
            if data:
                self.send_header('Content-Type', FHIR_JSON)
            self.send_header('Access-Control-Allow-Origin', '*')
            for k, v in resp.headers.items():
                self.send_header(k, v)
            self.send_header('Content-Length', str(0 if method == 'HEAD' else len(data)))
            self.end_headers()
            if method != 'HEAD' and data:
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


class Server6(Server):
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        except (AttributeError, OSError):
            pass
        super().server_bind()


def main(argv):
    if len(argv) < 2:
        sys.stderr.write('usage: serve PORT\n')
        return 2
    try:
        port = int(argv[1])
    except ValueError:
        sys.stderr.write('PORT must be an integer\n')
        return 2
    httpd = Server(('127.0.0.1', port), Handler)
    try:
        httpd6 = Server6(('::1', port), Handler)
        threading.Thread(target=httpd6.serve_forever, daemon=True).start()
    except OSError:
        httpd6 = None
    sys.stderr.write('US Core FHIR server listening on http://localhost:%d\n' % port)
    sys.stderr.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
