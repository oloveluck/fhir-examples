"""FHIR R4 search: parameter parsing, value extraction and matching."""
import re
from decimal import Decimal, InvalidOperation

from . import searchparams as sp
from . import util
from .util import FHIRError

INF = float('inf')

# Control (result) parameters that are not search criteria.
CONTROL = {'_count', '_offset', '_sort', '_include', '_revinclude', '_summary', '_elements',
           '_total', '_format', '_pretty', '_contained', '_containedType', '_type'}

DATATYPES = ('Boolean', 'Integer', 'String', 'Decimal', 'Uri', 'Url', 'Canonical', 'Base64Binary',
             'Instant', 'Date', 'DateTime', 'Time', 'Code', 'Oid', 'Id', 'Markdown',
             'UnsignedInt', 'PositiveInt', 'Uuid', 'Address', 'Age', 'Annotation', 'Attachment',
             'CodeableConcept', 'Coding', 'ContactPoint', 'Count', 'Distance', 'Duration',
             'HumanName', 'Identifier', 'Money', 'Period', 'Quantity', 'Range', 'Ratio',
             'Reference', 'SampledData', 'Signature', 'Timing', 'ContactDetail', 'Contributor',
             'DataRequirement', 'Expression', 'ParameterDefinition', 'RelatedArtifact',
             'TriggerDefinition', 'UsageContext', 'Dosage', 'Meta')

PREFIXES = ('eq', 'ne', 'gt', 'lt', 'ge', 'le', 'sa', 'eb', 'ap')

MODIFIERS = {
    'string': {'exact', 'contains', 'missing'},
    'token': {'text', 'not', 'in', 'not-in', 'of-type', 'missing'},
    'reference': {'identifier', 'missing'},
    'date': {'missing'},
    'number': {'missing'},
    'quantity': {'missing'},
    'uri': {'above', 'below', 'missing'},
    'composite': {'missing'},
}

IMPLICIT = object()   # "system" marker for primitive codes: matches any system

_REF_RE = re.compile(r'^(?:(.*)/)?([A-Z][A-Za-z]+)/([A-Za-z0-9\-\.]{1,64})(?:/_history/([^/]+))?$')


# ====================================================================== helpers

def split_unescaped(s, sep):
    """Split on `sep`, honouring backslash escapes (\\, \\| \\$ \\,)."""
    parts, buf, i = [], [], 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            buf.append(s[i + 1])
            i += 2
            continue
        if c == sep:
            parts.append(''.join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append(''.join(buf))
    return parts


def split_raw(s, sep):
    """Split on unescaped `sep`, leaving escapes in place."""
    parts, buf, i = [], [], 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            buf.append(s[i:i + 2])
            i += 2
            continue
        if c == sep:
            parts.append(''.join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append(''.join(buf))
    return parts


def unescape(s):
    return split_unescaped(s, '\x00')[0]


def parse_reference(ref):
    """Parse a reference string -> dict(type, id, base, version, raw)."""
    if not isinstance(ref, str) or not ref:
        return None
    if ref.startswith('#'):
        return {'type': None, 'id': None, 'base': None, 'version': None, 'raw': ref, 'contained': True}
    raw = ref
    version = None
    if '|' in ref:       # canonical with version
        ref, version = ref.split('|', 1)
    m = _REF_RE.match(ref)
    if m and m.group(2) in util.R4_RESOURCE_TYPES:
        base = m.group(1) or ''
        return {'type': m.group(2), 'id': m.group(3), 'base': base,
                'version': m.group(4) or version, 'raw': ref, 'full': raw}
    return {'type': None, 'id': None, 'base': None, 'version': version, 'raw': ref, 'full': raw}


# ====================================================================== path evaluation

def _children(node, seg):
    if not isinstance(node, dict):
        return []
    if seg.startswith('ext(') and seg.endswith(')'):
        url = seg[4:-1]
        return [x for x in node.get('extension', []) if isinstance(x, dict) and x.get('url') == url]
    filt = None
    if ':' in seg:
        seg, filt = seg.split(':', 1)
    if seg.endswith('[x]'):
        prefix = seg[:-3]
        out = []
        for t in DATATYPES:
            v = node.get(prefix + t)
            if v is not None:
                out.extend(v if isinstance(v, list) else [v])
        return out
    v = node.get(seg)
    if v is None:
        return []
    vals = v if isinstance(v, list) else [v]
    if filt is not None:
        vals = [x for x in vals if isinstance(x, dict) and x.get('system') == filt]
    return vals


def eval_path(node, segs):
    nodes = [node]
    for seg in segs:
        nxt = []
        for n in nodes:
            nxt.extend(_children(n, seg))
        nodes = nxt
        if not nodes:
            break
    return nodes


def eval_paths(res, paths):
    out = []
    for p in paths:
        out.extend(eval_path(res, p))
    return out


# ====================================================================== extraction

def _tokens(nodes):
    codes, texts, idtypes = [], [], []
    for n in nodes:
        if isinstance(n, bool):
            codes.append((IMPLICIT, 'true' if n else 'false'))
        elif isinstance(n, str):
            codes.append((IMPLICIT, n))
            texts.append(util.normalize(n))
        elif isinstance(n, (int, Decimal)):
            codes.append((IMPLICIT, str(n)))
        elif isinstance(n, dict):
            if 'coding' in n or ('text' in n and 'code' not in n and 'value' not in n):
                for c in n.get('coding') or []:
                    if isinstance(c, dict):
                        codes.append((c.get('system'), c.get('code')))
                        if isinstance(c.get('display'), str):
                            texts.append(util.normalize(c['display']))
                if isinstance(n.get('text'), str):
                    texts.append(util.normalize(n['text']))
            elif 'value' in n and not isinstance(n.get('value'), (int, Decimal, bool)):
                # Identifier / ContactPoint
                codes.append((n.get('system'), n.get('value')))
                t = n.get('type')
                if isinstance(t, dict):
                    if isinstance(t.get('text'), str):
                        texts.append(util.normalize(t['text']))
                    for c in t.get('coding') or []:
                        if isinstance(c, dict):
                            idtypes.append((c.get('system'), c.get('code'), n.get('value')))
                            if isinstance(c.get('display'), str):
                                texts.append(util.normalize(c['display']))
            elif 'code' in n or 'system' in n:
                # Coding (or Quantity used as token: system|code)
                codes.append((n.get('system'), n.get('code')))
                if isinstance(n.get('display'), str):
                    texts.append(util.normalize(n['display']))
    return {'codes': codes, 'texts': texts, 'idtypes': idtypes}


def _strings(nodes):
    out = []

    def add(s):
        if isinstance(s, str) and s:
            out.append((util.normalize(s), s))

    for n in nodes:
        if isinstance(n, str):
            add(n)
        elif isinstance(n, dict):
            if any(k in n for k in ('family', 'given', 'prefix', 'suffix')) or \
                    ('text' in n and not any(k in n for k in ('line', 'city', 'state', 'postalCode'))):
                for k in ('family', 'text'):
                    add(n.get(k))
                for k in ('given', 'prefix', 'suffix'):
                    for g in n.get(k) or []:
                        add(g)
                given = ' '.join(g for g in (n.get('given') or []) if isinstance(g, str))
                if given and isinstance(n.get('family'), str):
                    add(given + ' ' + n['family'])
                    add(n['family'] + ' ' + given)
            if any(k in n for k in ('line', 'city', 'district', 'state', 'postalCode', 'country')):
                for l in n.get('line') or []:
                    add(l)
                for k in ('city', 'district', 'state', 'postalCode', 'country', 'text'):
                    add(n.get(k))
                full = ', '.join(x for x in (n.get('line') or []) + [n.get('city'), n.get('state'),
                                 n.get('postalCode'), n.get('country')] if isinstance(x, str))
                if full:
                    add(full)
            elif 'value' in n and isinstance(n.get('value'), str):
                add(n['value'])
    return out


def _dates(nodes):
    out = []
    for n in nodes:
        try:
            if isinstance(n, str):
                out.append(util.date_range(n))
            elif isinstance(n, dict):
                if 'start' in n or 'end' in n:
                    lo = util.date_range(n['start'])[0] if isinstance(n.get('start'), str) else -INF
                    hi = util.date_range(n['end'])[1] if isinstance(n.get('end'), str) else INF
                    out.append((lo, hi))
                else:
                    for ev in n.get('event') or []:
                        if isinstance(ev, str):
                            out.append(util.date_range(ev))
                    rep = n.get('repeat')
                    if isinstance(rep, dict) and isinstance(rep.get('boundsPeriod'), dict):
                        out.extend(_dates([rep['boundsPeriod']]))
        except ValueError:
            continue
    return out


def _refs(nodes):
    out = []
    for n in nodes:
        if isinstance(n, dict):
            r = parse_reference(n.get('reference')) if 'reference' in n else None
            if r is None:
                r = {'type': None, 'id': None, 'base': None, 'version': None, 'raw': None}
            ident = n.get('identifier')
            r['identifier'] = ident if isinstance(ident, dict) else None
            if r['raw'] is None and r['identifier'] is None:
                continue
            out.append(r)
        elif isinstance(n, str):
            r = parse_reference(n)
            if r:
                r['identifier'] = None
                r['canonical'] = True
                out.append(r)
    return out


def _numbers(nodes):
    out = []
    for n in nodes:
        if isinstance(n, bool):
            continue
        if isinstance(n, (int, Decimal)):
            out.append(Decimal(n))
        elif isinstance(n, dict) and isinstance(n.get('value'), (int, Decimal)) \
                and not isinstance(n.get('value'), bool):
            out.append(Decimal(n['value']))
    return out


def _quantities(nodes):
    out = []
    for n in nodes:
        if isinstance(n, dict):
            v = n.get('value')
            if isinstance(v, (int, Decimal)) and not isinstance(v, bool):
                out.append((Decimal(v), n.get('system'), n.get('code'), n.get('unit')))
            elif 'low' in n or 'high' in n:    # Range
                for k in ('low', 'high'):
                    out.extend(_quantities([n.get(k)]))
    return out


def _uris(nodes):
    return [n for n in nodes if isinstance(n, str)]


_EXTRACT = {
    'token': _tokens, 'string': _strings, 'date': _dates, 'reference': _refs,
    'number': _numbers, 'quantity': _quantities, 'uri': _uris,
}


def _special(entry, name):
    res = entry.res
    if name == 'deceased':
        dv = res.get('deceasedBoolean')
        flag = bool(dv) if dv is not None else ('deceasedDateTime' in res)
        return [flag]
    return []


def extract(entry, pdef):
    """Extracted, normalized values of a search parameter for an entry (cached)."""
    v = entry.idx.get(pdef.name)
    if v is None:
        if pdef.special:
            nodes = _special(entry, pdef.special)
        else:
            nodes = eval_paths(entry.res, pdef.paths)
        v = _EXTRACT[pdef.type](nodes)
        if pdef.type == 'reference' and pdef.target:
            v = [r for r in v if r.get('type') in (None, pdef.target) and
                 (r.get('type') == pdef.target or r.get('identifier'))]
        entry.idx[pdef.name] = v
    return v


def has_values(pdef, vals):
    if pdef.type == 'token':
        return bool(vals['codes']) or bool(vals['texts'])
    return bool(vals)


# ====================================================================== criteria

class Criterion(object):
    def __init__(self, name, pdef, modifier, chain, values, raw_name, raw_value):
        self.name = name
        self.pdef = pdef
        self.modifier = modifier
        self.chain = chain              # list of (raw param string) for chained search
        self.values = values            # parsed OR values
        self.raw_name = raw_name
        self.raw_value = raw_value
        self.cache = {}


class HasCriterion(object):
    def __init__(self, target_type, ref_param, inner_name, value, raw_name, raw_value):
        self.target_type = target_type
        self.ref_param = ref_param
        self.inner_name = inner_name
        self.value = value
        self.raw_name = raw_name
        self.raw_value = raw_value
        self.ids = None


class TextCriterion(object):
    def __init__(self, kind, values, raw_name, raw_value):
        self.kind = kind
        self.values = values
        self.raw_name = raw_name
        self.raw_value = raw_value


def _bad(msg):
    return FHIRError(400, msg, 'invalid')


def _parse_prefix(v, allowed=True):
    if len(v) > 2 and v[:2] in PREFIXES and (v[2].isdigit() or v[2] in '-+.'):
        return v[:2], v[2:]
    return 'eq', v


def _parse_value(pdef, modifier, raw, name):
    t = pdef.type
    if modifier == 'missing':
        if raw not in ('true', 'false'):
            raise _bad("Invalid value for %s:missing: '%s' (expected true or false)" % (name, raw))
        return raw == 'true'
    if t == 'date':
        # an unencoded '+' in a timezone offset arrives as a space
        prefix, v = _parse_prefix(raw.strip().replace(' ', '+'))
        try:
            lo, hi = util.date_range(v)
        except ValueError:
            raise _bad("Invalid date value for parameter '%s': '%s'" % (name, raw))
        return (prefix, lo, hi, v)
    if t == 'number':
        prefix, v = _parse_prefix(raw)
        try:
            d = Decimal(v)
            if not d.is_finite():
                raise InvalidOperation()
        except InvalidOperation:
            raise _bad("Invalid number value for parameter '%s': '%s'" % (name, raw))
        return (prefix, d)
    if t == 'quantity':
        parts = split_unescaped(raw, '|')
        prefix, v = _parse_prefix(parts[0])
        try:
            d = Decimal(v)
            if not d.is_finite():
                raise InvalidOperation()
        except InvalidOperation:
            raise _bad("Invalid quantity value for parameter '%s': '%s'" % (name, raw))
        system = parts[1] if len(parts) > 1 and parts[1] else None
        code = parts[2] if len(parts) > 2 and parts[2] else None
        if len(parts) == 2:
            code, system = parts[1] or None, None
        return (prefix, d, system, code)
    if t == 'token':
        if modifier in ('text', 'in', 'not-in'):
            return unescape(raw)
        if modifier == 'of-type':
            parts = split_unescaped(raw, '|')
            if len(parts) != 3:
                raise _bad("Invalid value for %s:of-type: '%s' (expected system|code|value)" % (name, raw))
            return tuple(parts)
        parts = split_unescaped(raw, '|')
        if len(parts) == 1:
            return (None, parts[0], False)
        if len(parts) == 2:
            return (parts[0], parts[1], True)
        raise _bad("Invalid token value for parameter '%s': '%s'" % (name, raw))
    if t == 'composite':
        parts = split_raw(raw, '$')
        comps = pdef.composite[1]
        if len(parts) != len(comps):
            raise _bad("Invalid composite value for parameter '%s': '%s'" % (name, raw))
        out = []
        for (ct, cpaths), part in zip(comps, parts):
            fake = sp.ParamDef(name, ct, cpaths)
            out.append(_parse_value(fake, None, part, name))
        return out
    return unescape(raw)


def parse_criteria(rtype, pairs, strict=True, ignored=None):
    """Parse (name, value) pairs into criteria + control parameters."""
    defs = sp.params_for(rtype)
    criteria, control = [], {}
    for name, value in pairs:
        base = name.split(':', 1)[0]
        if base in CONTROL:
            control.setdefault(base, []).append((name, value))
            continue
        if name.startswith('_has:'):
            parts = name.split(':', 3)
            if len(parts) < 4 or parts[1] not in util.R4_RESOURCE_TYPES:
                raise _bad("Invalid _has parameter: '%s'" % name)
            tdefs = sp.params_for(parts[1])
            rp = tdefs.get(parts[2])
            if rp is None or rp.type != 'reference':
                raise _bad("Unknown reference parameter '%s' for %s in _has" % (parts[2], parts[1]))
            # validate the inner criterion now
            parse_criteria(parts[1], [(parts[3], value)], strict=True)
            criteria.append(HasCriterion(parts[1], parts[2], parts[3], value, name, value))
            continue
        if base in ('_text', '_content'):
            criteria.append(TextCriterion(base, [util.normalize(unescape(v))
                                                 for v in split_raw(value, ',')], name, value))
            continue
        chain = None
        head = name
        if '.' in name:
            head, rest = name.split('.', 1)
            chain = rest
        pname, _, modifier = head.partition(':')
        modifier = modifier or None
        pdef = defs.get(pname)
        if pdef is None:
            if strict:
                raise _bad("Unknown search parameter '%s' for resource type %s" % (pname, rtype))
            if ignored is not None:
                ignored.append(name)
            continue
        if chain is not None:
            if pdef.type != 'reference':
                raise _bad("Parameter '%s' is not a reference and cannot be chained" % pname)
            if modifier and modifier not in util.R4_RESOURCE_TYPES:
                raise _bad("Invalid modifier '%s' on chained parameter '%s'" % (modifier, pname))
            # validate the chain against possible target types
            ttypes = [modifier] if modifier else ([pdef.target] if pdef.target else None)
            if ttypes:
                ok = False
                for tt in ttypes:
                    try:
                        parse_criteria(tt, [(chain, value)], strict=True)
                        ok = True
                    except FHIRError:
                        pass
                if not ok:
                    raise _bad("Invalid chained parameter '%s'" % name)
            criteria.append(Criterion(pname, pdef, modifier, chain, [value], name, value))
            continue
        if modifier is not None:
            allowed = MODIFIERS.get(pdef.type, set())
            if not (modifier in allowed or
                    (pdef.type == 'reference' and modifier in util.R4_RESOURCE_TYPES)):
                raise _bad("Unsupported modifier ':%s' for parameter '%s' (%s)" % (modifier, pname, pdef.type))
        if value == '' and modifier != 'missing':
            # empty values are ignored per the FHIR specification
            continue
        if modifier == 'missing':
            vals = [_parse_value(pdef, modifier, value, pname)]
        else:
            vals = [_parse_value(pdef, modifier, v, pname) for v in split_raw(value, ',')]
        criteria.append(Criterion(pname, pdef, modifier, None, vals, name, value))
    return criteria, control


# ====================================================================== matching

def _token_match(vals, q):
    system, code, has_sys = q
    for s, c in vals['codes']:
        if has_sys:
            if s is IMPLICIT:
                if code and c == code:
                    return True
                continue
            if system == '':
                if s is None and c == code:
                    return True
            elif code == '':
                if s == system:
                    return True
            elif s == system and c == code:
                return True
        elif c == code:
            return True
    return False


def _text_match(texts, q):
    q = util.normalize(q)
    for t in texts:
        if t.startswith(q) or (' ' + q) in t:
            return True
    return False


def _date_match(ranges, q):
    prefix, pl, ph, _ = q
    for rl, rh in ranges:
        if prefix == 'eq':
            ok = rl >= pl and rh <= ph
        elif prefix == 'ne':
            ok = not (rl >= pl and rh <= ph)
        elif prefix == 'gt':
            ok = rh > ph
        elif prefix == 'lt':
            ok = rl < pl
        elif prefix == 'ge':
            ok = rh > pl
        elif prefix == 'le':
            ok = rl < ph
        elif prefix == 'sa':
            ok = rl >= ph
        elif prefix == 'eb':
            ok = rh <= pl
        else:  # ap: overlap with +/- 10% of the distance from now (min 1 day)
            import time as _t
            now = _t.time()
            gap = max(abs(now - pl) * 0.1, 86400.0)
            ok = rl < ph + gap and rh > pl - gap
        if ok:
            return True
    return False


def _num_cmp(v, prefix, d):
    exp = d.as_tuple().exponent
    half = Decimal(5).scaleb(exp - 1) if isinstance(exp, int) else Decimal(0)
    lo, hi = d - half, d + half
    if prefix == 'eq':
        return lo <= v < hi
    if prefix == 'ne':
        return not (lo <= v < hi)
    if prefix in ('gt', 'sa'):
        return v > d
    if prefix in ('lt', 'eb'):
        return v < d
    if prefix == 'ge':
        return v >= d
    if prefix == 'le':
        return v <= d
    # ap: within 10%
    margin = abs(d) * Decimal('0.1')
    return d - margin <= v <= d + margin


def _quantity_match(vals, q):
    prefix, d, system, code = q
    for v, s, c, u in vals:
        if code is not None:
            if system is not None:
                if not (s == system and c == code):
                    continue
            elif not (c == code or u == code):
                continue
        if _num_cmp(v, prefix, d):
            return True
    return False


def _string_match(vals, q, modifier):
    if modifier == 'exact':
        return any(raw == q for _, raw in vals)
    nq = util.normalize(q)
    if modifier == 'contains':
        return any(nq in n for n, _ in vals)
    return any(n.startswith(nq) for n, _ in vals)


def _uri_match(vals, q, modifier):
    for v in vals:
        if modifier == 'below':
            if v.startswith(q):
                return True
        elif modifier == 'above':
            if q.startswith(v):
                return True
        else:
            if v == q or ('|' not in q and v.split('|', 1)[0] == q):
                return True
    return False


class Searcher(object):
    """Evaluates criteria against stored resources."""

    def __init__(self, store, base):
        self.store = store
        self.base = base.rstrip('/')

    # ---------------------------------------------------------- references

    def _local(self, r):
        """(type, id) if the parsed reference is local to this server."""
        if r is None or r.get('type') is None:
            return None
        b = r.get('base')
        if b in ('', None) or b.rstrip('/') == self.base:
            return (r['type'], r['id'])
        return None

    def resolve(self, r):
        loc = self._local(r)
        if loc:
            return self.store.live(loc[0], loc[1])
        if r and r.get('canonical') and r.get('raw'):
            return self.find_canonical(r['raw'], r.get('type'), r.get('version'))
        return None

    def find_canonical(self, url, rtype=None, version=None):
        types = ([rtype] if rtype else []) + [t for t in self.store.types() if t != rtype]
        for t in types:
            for e in self.store.all_live(t):
                if e.res.get('url') == url and (version is None or e.res.get('version') == version):
                    return e
        return None

    def _ref_match(self, crit, vals, q):
        mtype = crit.modifier if crit.modifier in util.R4_RESOURCE_TYPES else None
        if crit.modifier == 'identifier':
            parsed = _parse_value(sp.ParamDef('x', 'token', []), None, q, crit.name)
            for r in vals:
                if r.get('identifier') and _token_match(_tokens([r['identifier']]), parsed):
                    return True
            return False
        qr = parse_reference(q)
        q_is_url = '://' in q or q.startswith('urn:')
        for r in vals:
            if mtype and r.get('type') != mtype:
                continue
            if r.get('canonical'):
                # canonical reference: match by URL, or by local resource id
                if r['raw'] == q.split('|', 1)[0] and (
                        '|' not in q or q.split('|', 1)[1] == r.get('version')):
                    return True
                if not q_is_url:
                    tgt_type = (qr or {}).get('type') or mtype or r.get('type')
                    tgt_id = (qr or {}).get('id') or (q if '/' not in q else None)
                    if tgt_type and tgt_id:
                        e = self.store.live(tgt_type, tgt_id)
                        if e is not None and e.res.get('url') == r['raw']:
                            return True
                    if r.get('type') and tgt_id and r.get('id') == tgt_id and \
                            (tgt_type is None or tgt_type == r['type']):
                        return True
                continue
            loc = self._local(r)
            if q_is_url:
                if qr and qr.get('type') and (qr['base'] or '').rstrip('/') == self.base:
                    if loc == (qr['type'], qr['id']):
                        return True
                if r.get('raw') == q or (qr and r.get('raw') == qr.get('raw')):
                    return True
                continue
            if qr and qr.get('type'):
                if loc == (qr['type'], qr['id']):
                    return True
            elif '/' not in q:
                if loc and loc[1] == q:
                    return True
        return False

    def _chain_match(self, crit, vals):
        key = None
        chain = crit.chain
        mtype = crit.modifier if crit.modifier in util.R4_RESOURCE_TYPES else None
        for r in vals:
            if mtype and r.get('type') != mtype:
                continue
            tgt = self.resolve(r)
            if tgt is None:
                continue
            key = (tgt.type, tgt.id)
            ok = crit.cache.get(key)
            if ok is None:
                try:
                    sub, _ = parse_criteria(tgt.type, [(chain, crit.values[0])], strict=True)
                    ok = self.matches(tgt, sub)
                except FHIRError:
                    ok = False
                crit.cache[key] = ok
            if ok:
                return True
        return False

    # ---------------------------------------------------------- criteria

    def _composite_match(self, entry, crit, q):
        items_paths, comps = crit.pdef.composite
        items = []
        for p in items_paths:
            items.extend(eval_path(entry.res, p) if p else [entry.res])
        for item in items:
            ok = True
            for (ct, cpaths), qv in zip(comps, q):
                nodes = eval_paths(item, cpaths)
                vals = _EXTRACT[ct](nodes)
                if ct == 'token':
                    m = _token_match(vals, qv)
                elif ct == 'quantity':
                    m = _quantity_match(vals, qv)
                elif ct == 'date':
                    m = _date_match(vals, qv)
                elif ct == 'string':
                    m = _string_match(vals, qv, None)
                else:
                    m = False
                if not m:
                    ok = False
                    break
            if ok:
                return True
        return False

    def match_one(self, entry, crit):
        if isinstance(crit, HasCriterion):
            if crit.ids is None:
                inner, _ = parse_criteria(crit.target_type, [(crit.inner_name, crit.value)])
                rp = sp.params_for(crit.target_type)[crit.ref_param]
                ids = set()
                for e in self.run(crit.target_type, inner):
                    for r in extract(e, rp):
                        loc = self._local(r)
                        if loc:
                            ids.add(loc)
                crit.ids = ids
            return (entry.type, entry.id) in crit.ids
        if isinstance(crit, TextCriterion):
            if crit.kind == '_text':
                div = ((entry.res.get('text') or {}).get('div') or '')
                hay = util.normalize(re.sub(r'<[^>]+>', ' ', div))
            else:
                hay = util.normalize(entry.text or util.dumps(entry.res))
            return any(v in hay for v in crit.values)

        pdef = crit.pdef
        if pdef.type == 'composite':
            return any(self._composite_match(entry, crit, q) for q in crit.values)
        vals = extract(entry, pdef)
        mod = crit.modifier
        if mod == 'missing':
            return (not has_values(pdef, vals)) == crit.values[0]
        if crit.chain is not None:
            return self._chain_match(crit, vals)
        t = pdef.type
        if t == 'token':
            if mod == 'text':
                return any(_text_match(vals['texts'], q) for q in crit.values)
            if mod == 'not':
                return not any(_token_match(vals, q) for q in crit.values)
            if mod in ('in', 'not-in'):
                from . import terminology
                hit = False
                for q in crit.values:
                    vs = terminology.membership(q, self.store)
                    if vs is None:
                        raise _bad("Unknown value set '%s'" % q)
                    for s, c in vals['codes']:
                        if (None if s is IMPLICIT else s, c) in vs or ('*', c) in vs or \
                                (s, '*') in vs:
                            hit = True
                            break
                    if hit:
                        break
                return hit if mod == 'in' else not hit
            if mod == 'of-type':
                for ts, tc, v in crit.values:
                    for s, c, val in vals['idtypes']:
                        if s == ts and c == tc and val == v:
                            return True
                return False
            return any(_token_match(vals, q) for q in crit.values)
        if t == 'string':
            return any(_string_match(vals, q, mod) for q in crit.values)
        if t == 'date':
            return any(_date_match(vals, q) for q in crit.values)
        if t == 'reference':
            return any(self._ref_match(crit, vals, q) for q in crit.values)
        if t == 'number':
            return any(any(_num_cmp(v, q[0], q[1]) for v in vals) for q in crit.values)
        if t == 'quantity':
            return any(_quantity_match(vals, q) for q in crit.values)
        if t == 'uri':
            return any(_uri_match(vals, q, mod) for q in crit.values)
        return False

    def matches(self, entry, criteria):
        for c in criteria:
            if not self.match_one(entry, c):
                return False
        return True

    def run(self, rtype, criteria):
        """All live entries of rtype matching every criterion, in insertion order."""
        candidates = None
        for c in criteria:
            if isinstance(c, Criterion) and c.name == '_id' and c.modifier is None:
                ids = [q[1] for q in c.values]
                candidates = [e for e in (self.store.live(rtype, i) for i in ids) if e is not None]
                break
        if candidates is None:
            candidates = self.store.all_live(rtype)
        out = [e for e in candidates if self.matches(e, criteria)]
        out.sort(key=lambda e: e.seq)
        return out

    # ---------------------------------------------------------- sorting

    def sort(self, rtype, entries, sort_spec):
        defs = sp.params_for(rtype)
        keys = []
        for item in sort_spec.split(','):
            item = item.strip()
            if not item:
                continue
            desc = item.startswith('-')
            name = item[1:] if desc else item
            if name not in defs or defs[name].type == 'composite':
                raise _bad("Unknown or unsortable _sort parameter '%s'" % name)
            keys.append((defs[name], desc))
        for pdef, desc in reversed(keys):
            def key(e, pdef=pdef, desc=desc):
                v = self._sort_value(e, pdef, desc)
                if v is None:
                    return (0, '') if desc else (1, '')
                return (1, v) if desc else (0, v)
            entries.sort(key=key, reverse=desc)
        return entries

    def _sort_value(self, e, pdef, desc):
        if pdef.name == '_lastUpdated':
            return util.date_range(e.ts)[0]
        vals = extract(e, pdef)
        t = pdef.type
        try:
            if t == 'date':
                if not vals:
                    return None
                return max(h for _, h in vals) if desc else min(l for l, _ in vals)
            if t == 'token':
                codes = [c for _, c in vals['codes'] if c is not None]
                return (max(codes) if desc else min(codes)) if codes else None
            if t == 'string':
                s = [n for n, _ in vals]
                return (max(s) if desc else min(s)) if s else None
            if t == 'reference':
                s = [r.get('raw') or '' for r in vals]
                return min(s) if s else None
            if t in ('number',):
                return (max(vals) if desc else min(vals)) if vals else None
            if t == 'quantity':
                s = [q[0] for q in vals]
                return (max(s) if desc else min(s)) if s else None
            if t == 'uri':
                return min(vals) if vals else None
        except TypeError:
            return None
        return None

    # ---------------------------------------------------------- include

    def includes(self, matched, include_specs, revinclude_specs, primary_type):
        """Resolve _include / _revinclude for a page of matches."""
        seen = {(e.type, e.id) for e in matched}
        out = []
        frontier = list(matched)
        first = True
        while frontier:
            new = []
            for name, value in include_specs:
                iterate = name.endswith(':iterate') or name.endswith(':recurse')
                if not first and not iterate:
                    continue
                for e in self._include_targets(frontier, value, primary_type, iterate):
                    k = (e.type, e.id)
                    if k not in seen:
                        seen.add(k)
                        new.append(e)
            for name, value in revinclude_specs:
                iterate = name.endswith(':iterate') or name.endswith(':recurse')
                if not first and not iterate:
                    continue
                for e in self._revinclude_sources(frontier, value):
                    k = (e.type, e.id)
                    if k not in seen:
                        seen.add(k)
                        new.append(e)
            out.extend(new)
            frontier = new
            first = False
            if not any(n.endswith(':iterate') or n.endswith(':recurse')
                       for n, _ in list(include_specs) + list(revinclude_specs)):
                break
        return out

    @staticmethod
    def parse_include(value, check_type=None):
        if value == '*':
            return ('*', None, None)
        parts = value.split(':')
        if len(parts) not in (2, 3) or parts[0] not in util.R4_RESOURCE_TYPES:
            raise _bad("Invalid _include/_revinclude value '%s'" % value)
        src, pname = parts[0], parts[1]
        tgt = parts[2] if len(parts) == 3 else None
        if pname != '*':
            pdef = sp.params_for(src).get(pname)
            if pdef is None or pdef.type != 'reference':
                raise _bad("Unknown reference search parameter '%s' for %s in '%s'" % (pname, src, value))
        if tgt is not None and tgt not in util.R4_RESOURCE_TYPES:
            raise _bad("Invalid target type in '%s'" % value)
        return (src, pname, tgt)

    def _include_targets(self, sources, value, primary_type, iterate):
        src, pname, tgt = self.parse_include(value)
        out = []
        for e in sources:
            if src != '*' and e.type != src:
                continue
            defs = sp.params_for(e.type)
            if pname in (None, '*'):
                pdefs = [d for d in defs.values() if d.type == 'reference']
            else:
                pdefs = [defs[pname]] if pname in defs else []
            for pdef in pdefs:
                for r in extract(e, pdef):
                    t = self.resolve(r)
                    if t is not None and (tgt is None or t.type == tgt):
                        out.append(t)
        return out

    def _revinclude_sources(self, targets, value):
        src, pname, tgt = self.parse_include(value)
        if src == '*':
            return []
        keys = {(e.type, e.id) for e in targets}
        canon = {e.res.get('url') for e in targets if e.res.get('url')}
        defs = sp.params_for(src)
        pdefs = [d for d in defs.values() if d.type == 'reference'] if pname == '*' else [defs[pname]]
        out = []
        for e in self.store.all_live(src):
            hit = False
            for pdef in pdefs:
                for r in extract(e, pdef):
                    loc = self._local(r)
                    if loc and loc in keys and (tgt is None or loc[0] == tgt):
                        hit = True
                        break
                    if r.get('canonical') and r.get('raw') in canon:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                out.append(e)
        out.sort(key=lambda x: x.seq)
        return out
