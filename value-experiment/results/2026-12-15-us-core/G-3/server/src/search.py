import copy
import re
import urllib.parse
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta

import searchparams as SP
from util import (FHIRError, RESOURCE_TYPES, UTC, DT_MIN, DT_MAX, evaluate, norm_str,
                  string_values, token_values, value_date_ranges, parse_date_range,
                  split_unescaped, unescape, new_id, now_instant, norm_ref)

CONTROL_PARAMS = {"_count", "_offset", "_sort", "_include", "_revinclude", "_summary", "_elements",
                  "_total", "_format", "_pretty", "_contained", "_containedType", "_getpages",
                  "_type", "_since", "_at", "_list"}
DATE_PREFIXES = ("eq", "ne", "gt", "lt", "ge", "le", "sa", "eb", "ap")
DEFAULT_COUNT = 1000
MAX_COUNT = 5000

def ref_strings(elem):
    """Normalised reference strings for a Reference element or canonical string."""
    if isinstance(elem, dict):
        r = norm_ref(elem.get("reference"))
        return [r] if r else []
    if isinstance(elem, str):
        out = [elem.split("|")[0], elem]
        r = norm_ref(elem.split("|")[0])
        if r and r not in out:
            out.append(r)
        return out
    return []


def _ref_type(r):
    if r and "/" in r and not r.startswith("urn:") and "://" not in r:
        return r.split("/", 1)[0]
    return None


def split_or(value):
    return [unescape(v) for v in split_unescaped(value, ",")]


# ====================================================================== predicates

class Ctx:
    def __init__(self, store, strict=True):
        self.store = store
        self.strict = strict


def _unknown(ctx, msg):
    if ctx.strict:
        raise FHIRError(400, msg, "not-supported")
    return None


def build_predicate(ctx, rtype, name, value):
    """Return a predicate(resource)->bool, or None if the parameter is to be ignored."""
    if name.startswith("_has:"):
        return _has_predicate(ctx, rtype, name, value)
    chain = None
    head = name
    if "." in name:
        head, chain = name.split(".", 1)
    code, _, modifier = head.partition(":")
    sp = SP.get_param(rtype, code)
    if sp is None:
        return _unknown(ctx, "Unknown search parameter '%s' for resource type '%s'" % (code, rtype))
    if chain is not None:
        if sp.type != "reference":
            raise FHIRError(400, "Chained parameter '%s' is not a reference parameter" % code, "invalid")
        return _chain_predicate(ctx, sp, modifier, chain, value)
    if modifier == "missing":
        want = value.strip().lower()
        if want not in ("true", "false"):
            raise FHIRError(400, "Invalid :missing value '%s'" % value, "invalid")
        missing = want == "true"

        def pred(res):
            vals = evaluate(res, sp.expr)
            if sp.type == "reference" and sp.targets:
                vals = [v for v in vals if any(_ref_type(r) in sp.targets or _ref_type(r) is None
                                               for r in ref_strings(v))]
            return (len(vals) == 0) == missing
        return pred
    builder = {
        "token": _token_predicate, "string": _string_predicate, "date": _date_predicate,
        "reference": _reference_predicate, "uri": _uri_predicate, "quantity": _quantity_predicate,
        "number": _number_predicate,
    }.get(sp.type)
    if builder is None:
        return _unknown(ctx, "Search parameter type %s not supported" % sp.type)
    return builder(ctx, sp, modifier, value)


# ---------------------------------------------------------------- token

def _token_predicate(ctx, sp, modifier, value):
    if modifier not in ("", "not", "text", "of-type", "exact"):
        raise FHIRError(400, "Unsupported modifier ':%s' on token parameter '%s'" % (modifier, sp.code),
                        "not-supported")
    raw = split_unescaped(value, ",")
    tests = []
    for v in raw:
        if modifier == "text":
            tests.append(("text", norm_str(unescape(v)), None))
            continue
        if modifier == "of-type":
            parts = [unescape(p) for p in split_unescaped(v, "|")]
            if len(parts) != 3:
                raise FHIRError(400, "Invalid :of-type value '%s'" % v, "invalid")
            tests.append(("oftype", parts, None))
            continue
        parts = split_unescaped(v, "|")
        if len(parts) == 1:
            tests.append(("code", None, unescape(parts[0])))
        else:
            tests.append(("sc", unescape(parts[0]), unescape("|".join(parts[1:]))))
    is_id = sp.code == "_id"
    deceased = sp.code == "deceased"

    def elem_match(elem):
        if is_id:
            return any(t[0] == "code" and t[2] == elem or t[0] == "sc" and t[2] == elem for t in tests)
        if deceased and isinstance(elem, str):
            elem = True
        primitive = not isinstance(elem, dict)
        tvs = token_values(elem)
        for kind, a, b in tests:
            if kind == "text":
                for _, _, texts in tvs:
                    if any(a in norm_str(t) for t in texts):
                        return True
            elif kind == "oftype":
                if not isinstance(elem, dict):
                    continue
                tsys, tcode, val = a
                if elem.get("value") != val:
                    continue
                for c in (elem.get("type") or {}).get("coding") or []:
                    if c.get("system") == tsys and c.get("code") == tcode:
                        return True
            elif kind == "code":
                for s, c, _ in tvs:
                    if c is not None and c == b:
                        return True
            else:  # system|code
                for s, c, _ in tvs:
                    if primitive:
                        if c == b:
                            return True
                        continue
                    if a == "":
                        if not s and c == b:
                            return True
                    elif b == "":
                        if s == a:
                            return True
                    elif s == a and c == b:
                        return True
        return False

    neg = modifier == "not"

    def pred(res):
        hit = any(elem_match(e) for e in evaluate(res, sp.expr))
        return (not hit) if neg else hit
    return pred


# ---------------------------------------------------------------- string

def _string_predicate(ctx, sp, modifier, value):
    if modifier not in ("", "exact", "contains", "text"):
        raise FHIRError(400, "Unsupported modifier ':%s' on string parameter '%s'" % (modifier, sp.code),
                        "not-supported")
    vals = split_or(value)
    if modifier == "exact":
        def m(s):
            return any(s == v for v in vals)
    elif modifier in ("contains", "text"):
        nv = [norm_str(v) for v in vals]

        def m(s):
            ns = norm_str(s)
            return any(v in ns for v in nv)
    else:
        nv = [norm_str(v) for v in vals]

        def m(s):
            ns = norm_str(s)
            return any(ns.startswith(v) for v in nv)

    def pred(res):
        for e in evaluate(res, sp.expr):
            for s in string_values(e):
                if m(s):
                    return True
        return False
    return pred


# ---------------------------------------------------------------- date

def parse_prefixed_date(v):
    prefix = "eq"
    if len(v) >= 2 and v[:2] in DATE_PREFIXES and not v[:2].isdigit():
        prefix, v = v[:2], v[2:]
    r = parse_date_range(v)
    if r is None:
        raise FHIRError(400, "Invalid date search value '%s'" % v, "invalid")
    return prefix, r


def date_compare(prefix, p, t):
    pl, ph = p
    tl, th = t
    if prefix == "eq":
        return tl >= pl and th <= ph
    if prefix == "ne":
        return not (tl >= pl and th <= ph)
    if prefix == "gt":
        return th > ph
    if prefix == "lt":
        return tl < pl
    # ge / le: some part of the target lies at or after / at or before the search value
    if prefix == "ge":
        return th > pl
    if prefix == "le":
        return tl < ph
    if prefix == "sa":
        return tl >= ph
    if prefix == "eb":
        return th <= pl
    if prefix == "ap":
        now = datetime.now(UTC)
        gap = abs((now - pl).total_seconds()) * 0.1
        gap = max(gap, 86400)
        lo = pl - timedelta(seconds=gap) if pl > DT_MIN + timedelta(seconds=gap) else DT_MIN
        hi = ph + timedelta(seconds=gap) if ph < DT_MAX - timedelta(seconds=gap) else DT_MAX
        return tl < hi and th > lo
    return False


def _date_predicate(ctx, sp, modifier, value):
    if modifier:
        raise FHIRError(400, "Unsupported modifier ':%s' on date parameter '%s'" % (modifier, sp.code),
                        "not-supported")
    tests = [parse_prefixed_date(v) for v in split_or(value)]

    def pred(res):
        ranges = []
        for e in evaluate(res, sp.expr):
            ranges.extend(value_date_ranges(e))
        if not ranges:
            return False
        for prefix, p in tests:
            if prefix == "ne":
                if all(date_compare("ne", p, t) for t in ranges):
                    return True
            elif any(date_compare(prefix, p, t) for t in ranges):
                return True
        return False
    return pred


# ---------------------------------------------------------------- number / quantity

def _parse_number(v):
    prefix = "eq"
    if len(v) >= 2 and v[:2] in DATE_PREFIXES:
        prefix, v = v[:2], v[2:]
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise FHIRError(400, "Invalid number '%s'" % v, "invalid")
    exp = d.as_tuple().exponent
    half = Decimal(5) * (Decimal(10) ** (exp - 1)) if isinstance(exp, int) else Decimal(0)
    return prefix, d, half


def _num_compare(prefix, d, half, x):
    if prefix == "eq":
        return d - half <= x < d + half
    if prefix == "ne":
        return not (d - half <= x < d + half)
    if prefix == "gt":
        return x > d
    if prefix == "lt":
        return x < d
    if prefix == "ge":
        return x >= d
    if prefix == "le":
        return x <= d
    if prefix == "sa":
        return x > d
    if prefix == "eb":
        return x < d
    if prefix == "ap":
        tol = abs(d) * Decimal("0.1")
        return d - tol <= x <= d + tol
    return False


def _number_predicate(ctx, sp, modifier, value):
    tests = [_parse_number(v) for v in split_or(value)]

    def pred(res):
        for e in evaluate(res, sp.expr):
            try:
                x = Decimal(str(e))
            except InvalidOperation:
                continue
            if any(_num_compare(p, d, h, x) for p, d, h in tests):
                return True
        return False
    return pred


def _quantity_predicate(ctx, sp, modifier, value):
    tests = []
    for v in split_or(value):
        parts = v.split("|")
        prefix, d, half = _parse_number(parts[0])
        system = parts[1] if len(parts) > 1 and parts[1] else None
        code = parts[2] if len(parts) > 2 and parts[2] else None
        tests.append((prefix, d, half, system, code))

    def pred(res):
        for e in evaluate(res, sp.expr):
            if not isinstance(e, dict) or e.get("value") is None:
                continue
            try:
                x = Decimal(str(e["value"]))
            except InvalidOperation:
                continue
            for prefix, d, half, system, code in tests:
                if system and e.get("system") != system:
                    continue
                if code and code not in (e.get("code"), e.get("unit")):
                    continue
                if _num_compare(prefix, d, half, x):
                    return True
        return False
    return pred


# ---------------------------------------------------------------- uri

def _uri_predicate(ctx, sp, modifier, value):
    if modifier not in ("", "below", "above"):
        raise FHIRError(400, "Unsupported modifier ':%s' on uri parameter '%s'" % (modifier, sp.code),
                        "not-supported")
    vals = split_or(value)

    def m(s):
        for v in vals:
            if modifier == "below" and s.startswith(v):
                return True
            if modifier == "above" and v.startswith(s):
                return True
            if s == v or s.split("|")[0] == v:
                return True
        return False

    def pred(res):
        return any(isinstance(e, str) and m(e) for e in evaluate(res, sp.expr))
    return pred


# ---------------------------------------------------------------- reference

def _reference_predicate(ctx, sp, modifier, value):
    type_mod = None
    if modifier == "identifier":
        tok = _token_predicate(ctx, SP.SearchParam(sp.base, sp.code, "token", sp.expr + ".identifier", None),
                               "", value)
        return tok
    if modifier:
        if modifier not in RESOURCE_TYPES:
            raise FHIRError(400, "Unsupported modifier ':%s' on reference parameter '%s'" % (modifier, sp.code),
                            "not-supported")
        type_mod = modifier
    allowed = [type_mod] if type_mod else sp.targets
    full, ids = set(), set()
    for v in split_or(value):
        v = v.strip()
        if not v:
            continue
        if "/" not in v and ":" not in v:
            if type_mod:
                full.add("%s/%s" % (type_mod, v))
            else:
                ids.add(v)
            continue
        r = norm_ref(v)
        if r:
            full.add(r)
        full.add(v)
        full.add(v.split("|")[0])
        # a Questionnaire/xyz style value can also match a canonical url
        t = _ref_type(r)
        if t and ctx is not None:
            target = ctx.store.get(t, r.split("/", 1)[1])
            if target and isinstance(target.get("url"), str):
                full.add(target["url"])

    def pred(res):
        for e in evaluate(res, sp.expr):
            for r in ref_strings(e):
                rt = _ref_type(r)
                if allowed and rt is not None and rt not in allowed:
                    continue
                if r in full:
                    return True
                if ids and rt is not None and r.split("/", 1)[1] in ids:
                    return True
        return False
    return pred


def _chain_predicate(ctx, sp, modifier, chain, value):
    if modifier and modifier not in RESOURCE_TYPES:
        raise FHIRError(400, "Invalid chain modifier ':%s'" % modifier, "invalid")
    first = chain.split(".", 1)[0].split(":", 1)[0]
    if modifier:
        targets = [modifier]
    elif sp.targets:
        targets = sp.targets
    else:
        targets = [t for t in SP.all_registered_types() if SP.get_param(t, first)] if not first.startswith("_") \
            else SP.all_registered_types()
    if not targets:
        raise FHIRError(400, "Chained parameter '%s' not supported on any target of '%s'" % (first, sp.code),
                        "not-supported")
    if ctx.strict and not first.startswith("_has") and not any(SP.get_param(t, first) for t in targets):
        raise FHIRError(400, "Unknown chained parameter '%s' for target(s) %s" % (first, ",".join(targets)),
                        "not-supported")
    keys = set()
    sub = Ctx(ctx.store, strict=ctx.strict)
    for t in targets:
        if not SP.get_param(t, first) and not first.startswith("_has"):
            continue
        for res in find(sub, t, [(chain, value)]):
            keys.add("%s/%s" % (t, res["id"]))
    allowed = sp.targets

    def pred(res):
        for e in evaluate(res, sp.expr):
            for r in ref_strings(e):
                if allowed and _ref_type(r) not in allowed:
                    continue
                if r in keys:
                    return True
        return False
    return pred


def _has_predicate(ctx, rtype, name, value):
    # _has:Observation:patient:code=1234   (may nest: _has:A:p:_has:B:q:param)
    parts = name.split(":", 3)
    if len(parts) < 4:
        raise FHIRError(400, "Invalid _has parameter '%s'" % name, "invalid")
    _, other, refparam, rest = parts
    if other not in RESOURCE_TYPES:
        raise FHIRError(400, "Unknown resource type '%s' in _has" % other, "invalid")
    sp = SP.get_param(other, refparam)
    if sp is None or sp.type != "reference":
        raise FHIRError(400, "Unknown reference parameter '%s' on %s" % (refparam, other), "invalid")
    keys = set()
    for res in find(Ctx(ctx.store, ctx.strict), other, [(rest, value)]):
        for e in evaluate(res, sp.expr):
            for r in ref_strings(e):
                keys.add(r)

    def pred(res):
        return "%s/%s" % (rtype, res["id"]) in keys
    return pred


# ====================================================================== find / sort

_UNINDEXED_REF_PARAMS = {"questionnaire", "instantiates-canonical"}


def _indexed_ids(ctx, rtype, name, value):
    """Candidate ids for a plain reference filter using the store's reference index (or None)."""
    if "." in name or name.startswith("_"):
        return None
    code, _, modifier = name.partition(":")
    if code in _UNINDEXED_REF_PARAMS:
        return None
    sp = SP.get_param(rtype, code)
    if sp is None or sp.type != "reference" or (modifier and modifier not in RESOURCE_TYPES):
        return None
    out = set()
    for v in split_or(value):
        v = v.strip()
        if "/" in v or ":" in v:
            r = norm_ref(v)
            if not r or "/" not in r or "://" in r:
                return None
        elif modifier:
            r = "%s/%s" % (modifier, v)
        elif sp.targets and len(sp.targets) == 1:
            r = "%s/%s" % (sp.targets[0], v)
        else:
            return None
        out |= ctx.store.ids_referencing(rtype, r)
    return out


def find(ctx, rtype, filters):
    preds = []
    index_sets = []
    candidates = None
    for name, value in filters:
        if value is None or value == "":
            continue
        if name == "_id" and candidates is None:
            ids = split_or(value)
            candidates = [r for r in (ctx.store.get(rtype, i) for i in ids) if r is not None]
            continue
        p = build_predicate(ctx, rtype, name, value)
        if p is not None:
            preds.append(p)
            ids = _indexed_ids(ctx, rtype, name, value)
            if ids is not None:
                index_sets.append(ids)
    if candidates is None:
        if index_sets:
            keep = set.intersection(*index_sets)
            bucket = ctx.store.current.get(rtype, {})
            if len(keep) * 8 < len(bucket):
                found = [bucket[i] for i in keep if i in bucket]
                order = ctx.store.order
                candidates = sorted(found, key=lambda r: order.get((rtype, r["id"]), 0))
            else:
                candidates = [r for r in bucket.values() if r["id"] in keep]
        else:
            candidates = ctx.store.all_of(rtype)
    if not preds:
        return list(candidates)
    return [r for r in candidates if all(p(r) for p in preds)]


def _sort_key_for(sp, res):
    vals = evaluate(res, sp.expr)
    if sp.type == "date":
        rs = []
        for v in vals:
            rs.extend(value_date_ranges(v))
        return min(r[0] for r in rs) if rs else None
    if sp.type == "string":
        ss = []
        for v in vals:
            ss.extend(string_values(v))
        return min(norm_str(s) for s in ss) if ss else None
    if sp.type == "token":
        ts = []
        for v in vals:
            ts.extend(c for _, c, _ in token_values(v) if c is not None)
        return min(ts) if ts else None
    if sp.type in ("number", "quantity"):
        ns = []
        for v in vals:
            x = v.get("value") if isinstance(v, dict) else v
            try:
                ns.append(Decimal(str(x)))
            except InvalidOperation:
                pass
        return min(ns) if ns else None
    if sp.type == "reference":
        rs = []
        for v in vals:
            rs.extend(ref_strings(v))
        return min(rs) if rs else None
    ss = [v for v in vals if isinstance(v, str)]
    return min(ss) if ss else None


def sort_resources(ctx, rtype, resources, sort_spec, strict=True):
    for item in reversed([s.strip() for s in sort_spec.split(",") if s.strip()]):
        desc = item.startswith("-")
        code = item.lstrip("-")
        sp = SP.get_param(rtype, code)
        if sp is None:
            if strict:
                raise FHIRError(400, "Unknown sort parameter '%s'" % code, "not-supported")
            continue
        keyed = [(_sort_key_for(sp, r), r) for r in resources]
        present = [k for k in keyed if k[0] is not None]
        missing = [k for k in keyed if k[0] is None]
        present.sort(key=lambda kr: kr[0], reverse=desc)
        resources = [r for _, r in present] + [r for _, r in missing]
    return resources


# ====================================================================== includes

def _parse_include(spec, strict):
    parts = spec.split(":")
    if spec == "*":
        return ("*", None, None)
    if len(parts) < 2 or parts[0] not in RESOURCE_TYPES:
        raise FHIRError(400, "Invalid include '%s'" % spec, "invalid")
    target = parts[2] if len(parts) > 2 else None
    if parts[1] != "*" and SP.get_param(parts[0], parts[1]) is None:
        if strict:
            raise FHIRError(400, "Unknown include parameter '%s'" % spec, "not-supported")
        return None
    if parts[1] != "*" and SP.get_param(parts[0], parts[1]).type != "reference":
        raise FHIRError(400, "Include parameter '%s' is not a reference" % spec, "invalid")
    return (parts[0], parts[1], target)


def _refs_of(res, param_code, target):
    rtype = res["resourceType"]
    if param_code == "*" or param_code is None:
        sps = [sp for sp in SP.params_for(rtype).values() if sp.type == "reference"]
    else:
        sp = SP.get_param(rtype, param_code)
        sps = [sp] if sp else []
    out = []
    for sp in sps:
        for e in evaluate(res, sp.expr):
            for r in ref_strings(e):
                t = _ref_type(r)
                if t is None:
                    continue
                if target and t != target:
                    continue
                if sp.targets and t not in sp.targets:
                    continue
                out.append(r)
    return out


def resolve_includes(ctx, matches, includes, revincludes, strict=True):
    seen = set("%s/%s" % (r["resourceType"], r["id"]) for r in matches)
    included = []
    inc_specs = [(_parse_include(s, strict), it) for s, it in includes]
    rev_specs = [(_parse_include(s, strict), it) for s, it in revincludes]
    frontier = list(matches)
    first = True
    for _round in range(4):
        new = []
        for spec, iterate in inc_specs:
            if spec is None or (not first and not iterate):
                continue
            src, pcode, target = spec
            for res in frontier:
                if src != "*" and res["resourceType"] != src:
                    continue
                for r in _refs_of(res, pcode if src != "*" else "*", target):
                    if r in seen:
                        continue
                    t, i = r.split("/", 1)
                    found = ctx.store.get(t, i)
                    if found is not None:
                        seen.add(r)
                        new.append(found)
        for spec, iterate in rev_specs:
            if spec is None or (not first and not iterate):
                continue
            src, pcode, target = spec
            if src == "*":
                continue
            keys = set("%s/%s" % (r["resourceType"], r["id"]) for r in frontier)
            if not keys:
                continue
            for cand in ctx.store.all_of(src):
                k = "%s/%s" % (src, cand["id"])
                if k in seen:
                    continue
                if any(r in keys for r in _refs_of(cand, pcode, target)):
                    seen.add(k)
                    new.append(cand)
        included.extend(new)
        if not new or not any(it for _, it in inc_specs + rev_specs):
            break
        frontier = new
        first = False
    return included


# ====================================================================== bundle

def apply_elements(res, elements):
    keep = {"resourceType", "id", "meta"} | set(elements)
    out = {k: v for k, v in res.items() if k in keep}
    _tag_subsetted(out)
    return out


def apply_summary(res, mode):
    if mode == "text":
        out = {k: v for k, v in res.items() if k in ("resourceType", "id", "meta", "text")}
    elif mode in ("data", "true"):
        out = {k: v for k, v in res.items() if k != "text"}
    else:
        return res
    _tag_subsetted(out)
    return out


def _tag_subsetted(out):
    meta = copy.deepcopy(out.get("meta") or {})
    tags = meta.setdefault("tag", [])
    if not any(t.get("code") == "SUBSETTED" for t in tags):
        tags.append({"system": "http://terminology.hl7.org/CodeSystem/v3-ObservationValue",
                     "code": "SUBSETTED", "display": "Resource encoded in summary mode"})
    out["meta"] = meta


def split_params(params):
    """Split [(name, value)] into control dict and filter list."""
    control = {"_include": [], "_revinclude": []}
    filters = []
    for name, value in params:
        base = name.split(":", 1)[0]
        if base in ("_include", "_revinclude"):
            iterate = name.endswith(":iterate") or name.endswith(":recurse")
            for v in value.split(","):
                if v:
                    control[base].append((v, iterate))
        elif base in CONTROL_PARAMS:
            control[base] = value
        else:
            filters.append((name, value))
    return control, filters


def _int_param(control, name, default):
    v = control.get(name)
    if v is None or v == "":
        return default
    try:
        n = int(v)
        if n < 0:
            raise ValueError
        return n
    except ValueError:
        raise FHIRError(400, "Invalid value for %s: '%s'" % (name, v), "invalid")


def search_bundle(store, rtypes, params, base, path, strict=True, matches=None):
    """Run a search and build a searchset Bundle.

    rtypes: list of resource types searched (usually one).
    path: URL path (relative to base) used for links, e.g. 'Patient'.
    matches: precomputed match list (used by operations); filters then ignored.
    """
    control, filters = split_params(params)
    ctx = Ctx(store, strict)
    count = min(_int_param(control, "_count", DEFAULT_COUNT), MAX_COUNT)
    offset = _int_param(control, "_offset", 0)
    if matches is None:
        matches = []
        for rt in rtypes:
            if len(rtypes) > 1:
                # system-level search: only common params
                fl = [(n, v) for n, v in filters]
                matches.extend(find(ctx, rt, fl))
            else:
                matches.extend(find(ctx, rt, filters))
    if control.get("_sort"):
        if len(rtypes) == 1:
            matches = sort_resources(ctx, rtypes[0], matches, control["_sort"], strict)
    total = len(matches)
    summary = control.get("_summary")
    bundle = {"resourceType": "Bundle", "id": new_id(), "meta": {"lastUpdated": now_instant()},
              "type": "searchset", "total": total}

    def link(off, cnt=count):
        q = [(n, v) for n, v in filters]
        for k in ("_sort", "_summary", "_elements", "_total", "_format"):
            if control.get(k):
                q.append((k, control[k]))
        for v, it in control["_include"]:
            q.append(("_include:iterate" if it else "_include", v))
        for v, it in control["_revinclude"]:
            q.append(("_revinclude:iterate" if it else "_revinclude", v))
        if len(rtypes) > 1 or control.get("_type"):
            if control.get("_type"):
                q.append(("_type", control["_type"]))
        q.append(("_count", str(cnt)))
        if off:
            q.append(("_offset", str(off)))
        return "%s/%s?%s" % (base, path, urllib.parse.urlencode(q, safe=":|/,"))  if path else \
            "%s?%s" % (base, urllib.parse.urlencode(q, safe=":|/,"))

    links = [{"relation": "self", "url": link(offset)}]
    if summary == "count" or count == 0:
        bundle["link"] = links
        return bundle
    page = matches[offset:offset + count]
    if offset + count < total:
        links.append({"relation": "next", "url": link(offset + count)})
    if offset > 0:
        links.append({"relation": "previous", "url": link(max(0, offset - count))})
    links.append({"relation": "first", "url": link(0)})
    if total > 0:
        last = ((total - 1) // count) * count if count else 0
        links.append({"relation": "last", "url": link(last)})
    bundle["link"] = links
    included = []
    if control["_include"] or control["_revinclude"]:
        included = resolve_includes(ctx, page, control["_include"], control["_revinclude"], strict)
    elements = [e.strip() for e in control.get("_elements", "").split(",") if e.strip()] \
        if control.get("_elements") else None
    entries = []
    for r in page:
        out = r
        if elements:
            out = apply_elements(r, elements)
        elif summary in ("true", "text", "data"):
            out = apply_summary(r, summary)
        entries.append({"fullUrl": "%s/%s/%s" % (base, r["resourceType"], r["id"]), "resource": out,
                        "search": {"mode": "match"}})
    for r in included:
        entries.append({"fullUrl": "%s/%s/%s" % (base, r["resourceType"], r["id"]), "resource": r,
                        "search": {"mode": "include"}})
    if entries:
        bundle["entry"] = entries
    return bundle
