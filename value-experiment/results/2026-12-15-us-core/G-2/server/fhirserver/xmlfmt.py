"""FHIR JSON -> FHIR XML serialization (output only)."""
from decimal import Decimal
from xml.sax.saxutils import escape, quoteattr

NS = 'http://hl7.org/fhir'
RESOURCE_FIRST = ('id', 'meta', 'implicitRules', 'language', 'text', 'contained',
                  'extension', 'modifierExtension')
ELEMENT_FIRST = ('extension', 'modifierExtension')


def _prim(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, Decimal, float)):
        return str(v)
    return str(v)


def _ordered_keys(obj, first):
    names = []
    for k in obj:
        n = k[1:] if k.startswith('_') else k
        if n == 'resourceType' or n in names:
            continue
        names.append(n)
    head = [k for k in first if k in names]
    return head + [k for k in names if k not in head]


def _element(name, value, ext, out, is_resource_ctx=False):
    """Emit one element (value may be primitive, dict, or None with ext)."""
    if isinstance(value, dict) and 'resourceType' in value:
        out.append('<%s>' % name)
        _resource(value, out, False)
        out.append('</%s>' % name)
        return
    if isinstance(value, dict):
        attrs = ''
        if 'id' in value and isinstance(value['id'], str):
            attrs += ' id=%s' % quoteattr(value['id'])
        if name in ('extension', 'modifierExtension') and 'url' in value:
            attrs += ' url=%s' % quoteattr(str(value['url']))
        children = []
        for k in _ordered_keys(value, ELEMENT_FIRST):
            if k == 'id' or (k == 'url' and name in ('extension', 'modifierExtension')):
                continue
            _property(value, k, children)
        if children:
            out.append('<%s%s>' % (name, attrs))
            out.extend(children)
            out.append('</%s>' % name)
        else:
            out.append('<%s%s/>' % (name, attrs))
        return
    # primitive
    attrs = ''
    children = []
    if isinstance(ext, dict):
        if isinstance(ext.get('id'), str):
            attrs += ' id=%s' % quoteattr(ext['id'])
        for e in ext.get('extension') or []:
            _element('extension', e, None, children)
    if value is not None:
        attrs += ' value=%s' % quoteattr(_prim(value))
    if children:
        out.append('<%s%s>' % (name, attrs))
        out.extend(children)
        out.append('</%s>' % name)
    else:
        out.append('<%s%s/>' % (name, attrs))


def _property(obj, k, out):
    v = obj.get(k)
    ext = obj.get('_' + k)
    if k == 'div' and isinstance(v, str):
        out.append(v)
        return
    if isinstance(v, list) or isinstance(ext, list):
        vl = v if isinstance(v, list) else []
        el = ext if isinstance(ext, list) else []
        for i in range(max(len(vl), len(el))):
            item = vl[i] if i < len(vl) else None
            e = el[i] if i < len(el) else None
            if item is None and e is None:
                continue
            _element(k, item, e, out)
    else:
        if v is None and ext is None:
            return
        _element(k, v, ext, out)


def _resource(res, out, root):
    rt = res.get('resourceType', 'Resource')
    out.append('<%s xmlns="%s">' % (rt, NS))
    for k in _ordered_keys(res, RESOURCE_FIRST):
        _property(res, k, out)
    out.append('</%s>' % rt)


def to_xml(res):
    out = ['<?xml version="1.0" encoding="UTF-8"?>\n']
    _resource(res, out, True)
    return ''.join(out)
