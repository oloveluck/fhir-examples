"""Serialise FHIR JSON resources as FHIR XML (output only)."""
from xml.sax.saxutils import escape, quoteattr

RESOURCE_HEAD = ["id", "meta", "implicitRules", "language", "text", "contained", "extension",
                 "modifierExtension"]


def _fmt_primitive(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        r = repr(v)
        return r[:-2] if r.endswith(".0") and abs(v) < 1e15 else r
    return str(v)


def _ordered_keys(obj, is_resource):
    keys = [k for k in obj.keys() if not k.startswith("_") and k != "resourceType"]
    # primitives that only have an extension (_key without key)
    for k in obj.keys():
        if k.startswith("_") and k[1:] not in obj:
            keys.append(k[1:])
    head = RESOURCE_HEAD if is_resource else ["extension", "modifierExtension"]
    first = [k for k in head if k in keys]
    return first + [k for k in keys if k not in first]


def _element(out, name, value, ext, indent):
    pad = "  " * indent
    if isinstance(value, dict) and "resourceType" in value:
        out.append("%s<%s>" % (pad, name))
        _resource(out, value, indent + 1, False)
        out.append("%s</%s>" % (pad, name))
        return
    if name == "div" and isinstance(value, str):
        div = value
        if "xmlns" not in div[:60]:
            div = div.replace("<div", '<div xmlns="http://www.w3.org/1999/xhtml"', 1)
        out.append(pad + div)
        return
    if isinstance(value, dict) or (value is None and isinstance(ext, dict)):
        obj = value if isinstance(value, dict) else {}
        attrs = ""
        if "id" in obj and isinstance(obj["id"], str):
            attrs += " id=%s" % quoteattr(obj["id"])
        if name in ("extension", "modifierExtension") and "url" in obj:
            attrs += " url=%s" % quoteattr(str(obj["url"]))
        if value is None and isinstance(ext, dict):
            obj = ext
            if "id" in ext:
                attrs += " id=%s" % quoteattr(str(ext["id"]))
        children = [k for k in _ordered_keys(obj, False)
                    if not (k == "id") and not (k == "url" and name in ("extension", "modifierExtension"))]
        if not children:
            out.append("%s<%s%s/>" % (pad, name, attrs))
            return
        out.append("%s<%s%s>" % (pad, name, attrs))
        _children(out, obj, children, indent + 1)
        out.append("%s</%s>" % (pad, name))
        return
    # primitive
    attrs = ""
    if isinstance(ext, dict) and "id" in ext:
        attrs += " id=%s" % quoteattr(str(ext["id"]))
    if value is not None:
        attrs += " value=%s" % quoteattr(_fmt_primitive(value))
    if isinstance(ext, dict) and ext.get("extension"):
        out.append("%s<%s%s>" % (pad, name, attrs))
        for e in ext["extension"]:
            _element(out, "extension", e, None, indent + 1)
        out.append("%s</%s>" % (pad, name))
    else:
        out.append("%s<%s%s/>" % (pad, name, attrs))


def _children(out, obj, keys, indent):
    for k in keys:
        v = obj.get(k)
        ext = obj.get("_" + k)
        if isinstance(v, list) or isinstance(ext, list):
            vl = v if isinstance(v, list) else []
            el = ext if isinstance(ext, list) else []
            for i in range(max(len(vl), len(el))):
                item = vl[i] if i < len(vl) else None
                e = el[i] if i < len(el) else None
                if item is None and e is None:
                    continue
                _element(out, k, item, e, indent)
        else:
            if v is None and ext is None:
                continue
            _element(out, k, v, ext, indent)


def _resource(out, res, indent, root):
    pad = "  " * indent
    rtype = res.get("resourceType", "Resource")
    ns = ' xmlns="http://hl7.org/fhir"' if root else ""
    out.append("%s<%s%s>" % (pad, rtype, ns))
    keys = _ordered_keys(res, True)
    _children(out, res, keys, indent + 1)
    out.append("%s</%s>" % (pad, rtype))


def to_xml(resource):
    out = ['<?xml version="1.0" encoding="UTF-8"?>']
    _resource(out, resource, 0, True)
    return "\n".join(out) + "\n"
