"""Minimal terminology support: ValueSet expansion from enumerated concepts and
locally known CodeSystems (US Core package + any stored CodeSystem/ValueSet)."""
import glob
import os

from . import util
from .util import FHIRError

_PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'us-core', 'package')
_pkg_cache = None


def _package():
    global _pkg_cache
    if _pkg_cache is None:
        vs, cs = {}, {}
        for f in glob.glob(os.path.join(_PKG, 'ValueSet-*.json')) + glob.glob(os.path.join(_PKG, 'CodeSystem-*.json')):
            try:
                with open(f, 'rb') as fh:
                    r = util.loads(fh.read())
            except (OSError, ValueError):
                continue
            (vs if r.get('resourceType') == 'ValueSet' else cs)[r.get('url')] = r
        _pkg_cache = (vs, cs)
    return _pkg_cache


def _strip_version(url):
    return url.split('|', 1)[0] if url else url


def find_valueset(url, store):
    url = _strip_version(url)
    for e in store.all_live('ValueSet'):
        if e.res.get('url') == url:
            return e.res
    return _package()[0].get(url)


def find_codesystem(url, store):
    url = _strip_version(url)
    for e in store.all_live('CodeSystem'):
        if e.res.get('url') == url:
            return e.res
    return _package()[1].get(url)


class CannotExpand(Exception):
    pass


def _flatten(concepts, system, version, out, parent_chain=()):
    for c in concepts or []:
        out.append({'system': system, 'version': version, 'code': c.get('code'),
                    'display': c.get('display'), 'ancestors': parent_chain})
        _flatten(c.get('concept'), system, version, out, parent_chain + (c.get('code'),))


def _codesystem_concepts(system, store):
    cs = find_codesystem(system, store)
    if cs is None or cs.get('content') not in (None, 'complete'):
        raise CannotExpand('Code system %s is not available on this server' % system)
    out = []
    _flatten(cs.get('concept'), system, cs.get('version'), out)
    return out


def _apply_filters(concepts, filters):
    for f in filters:
        prop, op, value = f.get('property'), f.get('op'), f.get('value')
        if prop in ('concept', 'code') and op in ('is-a', 'descendent-of'):
            concepts = [c for c in concepts if value in c['ancestors'] or
                        (op == 'is-a' and c['code'] == value)]
        elif prop in ('concept', 'code') and op == '=':
            concepts = [c for c in concepts if c['code'] == value]
        else:
            raise CannotExpand('Unsupported filter %s %s %s' % (prop, op, value))
    return concepts


def _include_set(inc, store, depth):
    system = inc.get('system')
    result = None
    if system:
        if inc.get('concept'):
            result = [{'system': system, 'version': inc.get('version'), 'code': c.get('code'),
                       'display': c.get('display')} for c in inc['concept']]
            if not all(c.get('display') for c in result):
                try:
                    known = {c['code']: c for c in _codesystem_concepts(system, store)}
                    for c in result:
                        if not c.get('display') and c['code'] in known:
                            c['display'] = known[c['code']].get('display')
                except CannotExpand:
                    pass
        else:
            result = _codesystem_concepts(system, store)
            if inc.get('filter'):
                result = _apply_filters(result, inc['filter'])
    for vsurl in inc.get('valueSet') or []:
        vs = find_valueset(vsurl, store)
        if vs is None:
            raise CannotExpand('Value set %s is not available on this server' % vsurl)
        sub = expand_concepts(vs, store, depth + 1)
        if result is None:
            result = sub
        else:
            keys = {(c['system'], c['code']) for c in sub}
            result = [c for c in result if (c['system'], c['code']) in keys]
    return result or []


def expand_concepts(vs, store, depth=0):
    if depth > 10:
        raise CannotExpand('Value set nesting too deep')
    if vs.get('expansion', {}).get('contains') and not vs.get('compose'):
        out = []

        def walk(items):
            for c in items:
                if c.get('code'):
                    out.append({'system': c.get('system'), 'version': c.get('version'),
                                'code': c['code'], 'display': c.get('display')})
                walk(c.get('contains') or [])
        walk(vs['expansion']['contains'])
        return out
    compose = vs.get('compose') or {}
    seen, out = set(), []
    for inc in compose.get('include') or []:
        for c in _include_set(inc, store, depth):
            k = (c['system'], c['code'])
            if k not in seen:
                seen.add(k)
                out.append(c)
    excl = set()
    for exc in compose.get('exclude') or []:
        for c in _include_set(exc, store, depth):
            excl.add((c['system'], c['code']))
    return [c for c in out if (c['system'], c['code']) not in excl]


def expand(vs, store, text_filter=None, offset=0, count=None):
    try:
        concepts = expand_concepts(vs, store)
    except CannotExpand as e:
        raise FHIRError(422, 'Unable to expand value set %s: %s' % (vs.get('url'), e), 'too-costly')
    if text_filter:
        f = util.normalize(text_filter)
        concepts = [c for c in concepts if f in util.normalize(c.get('display') or '') or
                    f in util.normalize(c.get('code') or '')]
    total = len(concepts)
    page = concepts[offset:offset + count] if count is not None else concepts[offset:]
    out = {k: v for k, v in vs.items() if k not in ('compose', 'expansion', 'text', 'meta')}
    out['resourceType'] = 'ValueSet'
    params = []
    if text_filter:
        params.append({'name': 'filter', 'valueString': text_filter})
    if offset:
        params.append({'name': 'offset', 'valueInteger': offset})
    if count is not None:
        params.append({'name': 'count', 'valueInteger': count})
    exp = {'identifier': 'urn:uuid:' + util.new_id(), 'timestamp': util.now_instant(), 'total': total}
    if offset:
        exp['offset'] = offset
    if params:
        exp['parameter'] = params
    contains = []
    for c in page:
        item = {'system': c['system']}
        if c.get('version'):
            item['version'] = c['version']
        item['code'] = c['code']
        if c.get('display'):
            item['display'] = c['display']
        contains.append(item)
    exp['contains'] = contains
    out['expansion'] = exp
    return out


def membership(url, store):
    """Set of (system, code) pairs in a value set. Whole-system includes that
    cannot be enumerated are represented as (system, '*')."""
    vs = find_valueset(url, store)
    if vs is None:
        return None
    try:
        return {(c['system'], c['code']) for c in expand_concepts(vs, store)}
    except CannotExpand:
        out = set()
        for inc in (vs.get('compose') or {}).get('include') or []:
            if inc.get('system'):
                if inc.get('concept'):
                    out.update((inc['system'], c.get('code')) for c in inc['concept'])
                else:
                    out.add((inc['system'], '*'))
        return out
