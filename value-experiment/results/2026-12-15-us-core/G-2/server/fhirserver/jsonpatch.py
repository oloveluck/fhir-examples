"""RFC 6902 JSON Patch."""
import copy

from .util import FHIRError


def _err(msg, status=422):
    return FHIRError(status, 'JSON Patch failed: ' + msg, 'processing')


def _tokens(pointer):
    if pointer == '':
        return []
    if not pointer.startswith('/'):
        raise _err("invalid JSON pointer '%s'" % pointer, 400)
    return [t.replace('~1', '/').replace('~0', '~') for t in pointer[1:].split('/')]


def _walk(doc, toks):
    cur = doc
    for t in toks:
        if isinstance(cur, dict):
            if t not in cur:
                raise _err("path element '%s' not found" % t)
            cur = cur[t]
        elif isinstance(cur, list):
            try:
                i = int(t)
            except ValueError:
                raise _err("invalid array index '%s'" % t)
            if not 0 <= i < len(cur):
                raise _err("array index %s out of range" % t)
            cur = cur[i]
        else:
            raise _err("cannot navigate into a primitive at '%s'" % t)
    return cur


def _get(doc, pointer):
    return _walk(doc, _tokens(pointer))


def _add(doc, pointer, value):
    toks = _tokens(pointer)
    if not toks:
        return value
    parent = _walk(doc, toks[:-1])
    last = toks[-1]
    if isinstance(parent, dict):
        parent[last] = value
    elif isinstance(parent, list):
        if last == '-':
            parent.append(value)
        else:
            try:
                i = int(last)
            except ValueError:
                raise _err("invalid array index '%s'" % last)
            if not 0 <= i <= len(parent):
                raise _err("array index %s out of range" % last)
            parent.insert(i, value)
    else:
        raise _err("cannot add to a primitive")
    return doc


def _remove(doc, pointer):
    toks = _tokens(pointer)
    if not toks:
        raise _err('cannot remove the whole document')
    parent = _walk(doc, toks[:-1])
    last = toks[-1]
    if isinstance(parent, dict):
        if last not in parent:
            raise _err("path '%s' not found" % pointer)
        return parent.pop(last)
    if isinstance(parent, list):
        try:
            i = int(last)
            return parent.pop(i)
        except (ValueError, IndexError):
            raise _err("array index '%s' invalid" % last)
    raise _err('cannot remove from a primitive')


def apply(doc, ops):
    if not isinstance(ops, list):
        raise _err('patch document must be a JSON array', 400)
    doc = copy.deepcopy(doc)
    for op in ops:
        if not isinstance(op, dict) or 'op' not in op or 'path' not in op:
            raise _err('each operation needs "op" and "path"', 400)
        kind, path = op['op'], op['path']
        if kind == 'add':
            doc = _add(doc, path, copy.deepcopy(op.get('value')))
        elif kind == 'remove':
            _remove(doc, path)
        elif kind == 'replace':
            _get(doc, path)
            toks = _tokens(path)
            if not toks:
                doc = copy.deepcopy(op.get('value'))
            else:
                _remove(doc, path)
                doc = _add(doc, path, copy.deepcopy(op.get('value')))
        elif kind == 'move':
            v = _remove(doc, op.get('from', ''))
            doc = _add(doc, path, v)
        elif kind == 'copy':
            v = copy.deepcopy(_get(doc, op.get('from', '')))
            doc = _add(doc, path, v)
        elif kind == 'test':
            if _get(doc, path) != op.get('value'):
                raise _err("test failed at '%s'" % path, 412)
        else:
            raise _err("unknown op '%s'" % kind, 400)
    return doc
