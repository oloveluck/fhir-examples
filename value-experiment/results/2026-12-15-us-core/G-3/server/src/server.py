#!/usr/bin/env python3
"""US Core 8.0.0 FHIR R4 server (Python standard library + sqlite3 only)."""
import base64
import copy
import json
import os
import re
import socket
import sys
import threading
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import searchparams as SP
from capability import build_capability_statement, smart_configuration
from search import (Ctx, find, search_bundle, split_or, norm_ref, parse_prefixed_date,
                    date_compare, DEFAULT_COUNT, MAX_COUNT)
from store import Store
from terminology import Terminology
from util import (FHIRError, ID_RE, RESOURCE_TYPES, operation_outcome, new_id, now_instant,
                  http_date, evaluate, token_values, value_date_ranges, parse_date_range)
from xmlout import to_xml

VERSION = "1.0.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE_DIR = os.path.join(ROOT, "us-core", "package")

STATUS_TEXT = {200: "OK", 201: "Created", 204: "No Content", 304: "Not Modified", 400: "Bad Request",
               401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
               406: "Not Acceptable", 409: "Conflict", 410: "Gone", 412: "Precondition Failed",
               415: "Unsupported Media Type", 422: "Unprocessable Entity", 500: "Internal Server Error",
               501: "Not Implemented"}

KNOWN_LIST_FIELDS = {"identifier", "name", "telecom", "address", "extension", "modifierExtension", "coding",
                     "given", "prefix", "suffix", "line", "category", "contained", "contact", "communication",
                     "generalPractitioner", "link", "performer", "note", "component", "interpretation",
                     "referenceRange", "hasMember", "derivedFrom", "basedOn", "partOf", "reasonCode",
                     "reasonReference", "result", "content", "author", "participant", "diagnosis", "location",
                     "type", "profile", "tag", "security", "item", "answer", "entry", "target", "agent",
                     "entity", "dosageInstruction", "specialty", "code", "endpoint", "alias", "qualification"}


class Response:
    def __init__(self, status, body=None, headers=None):
        self.status = status
        self.body = body
        self.headers = headers or {}


def etag(vid):
    return 'W/"%s"' % vid


def parse_etag(v):
    if v is None:
        return None
    m = re.match(r'^\s*(?:W/)?"?([^"]*)"?\s*$', v)
    return m.group(1) if m else v


def resource_headers(res, base):
    h = {}
    meta = res.get("meta") or {}
    if meta.get("versionId"):
        h["ETag"] = etag(meta["versionId"])
    if meta.get("lastUpdated"):
        d = http_date(meta["lastUpdated"])
        if d:
            h["Last-Modified"] = d
    h["Content-Location"] = "%s/%s/%s/_history/%s" % (base, res["resourceType"], res["id"],
                                                     meta.get("versionId", "1"))
    return h


def check_resource(res, rtype=None):
    if not isinstance(res, dict):
        raise FHIRError(400, "Request body must be a FHIR resource (JSON object)", "structure")
    rt = res.get("resourceType")
    if not rt:
        raise FHIRError(400, "Resource is missing resourceType", "structure")
    if rt not in RESOURCE_TYPES:
        raise FHIRError(400, "Unknown resource type '%s'" % rt, "structure")
    if rtype and rt != rtype:
        raise FHIRError(400, "Resource type '%s' does not match the URL type '%s'" % (rt, rtype), "invalid")
    if "id" in res and (not isinstance(res["id"], str) or not ID_RE.match(res["id"])):
        raise FHIRError(400, "Invalid resource id '%s'" % res.get("id"), "invalid")
    contained = res.get("contained")
    if contained is not None:
        if not isinstance(contained, list):
            raise FHIRError(400, "contained must be an array", "structure")
        for c in contained:
            if not isinstance(c, dict) or c.get("resourceType") not in RESOURCE_TYPES:
                raise FHIRError(400, "Invalid contained resource", "structure")


# ====================================================================== JSON patch

def _ptr(path):
    if path == "":
        return []
    if not path.startswith("/"):
        raise FHIRError(400, "Invalid JSON pointer '%s'" % path, "invalid")
    return [p.replace("~1", "/").replace("~0", "~") for p in path[1:].split("/")]


def _ptr_get(doc, parts):
    cur = doc
    for p in parts:
        if isinstance(cur, list):
            try:
                cur = cur[int(p)]
            except (ValueError, IndexError):
                raise FHIRError(400, "JSON patch path not found", "invalid")
        elif isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            raise FHIRError(400, "JSON patch path not found: /%s" % "/".join(parts), "invalid")
    return cur


def _ptr_add(doc, parts, value):
    if not parts:
        return value
    parent = _ptr_get(doc, parts[:-1])
    last = parts[-1]
    if isinstance(parent, list):
        if last == "-":
            parent.append(value)
        else:
            try:
                idx = int(last)
            except ValueError:
                raise FHIRError(400, "Invalid array index '%s'" % last, "invalid")
            if idx < 0 or idx > len(parent):
                raise FHIRError(400, "Array index out of range", "invalid")
            parent.insert(idx, value)
    elif isinstance(parent, dict):
        parent[last] = value
    else:
        raise FHIRError(400, "Invalid JSON patch target", "invalid")
    return doc


def _ptr_remove(doc, parts):
    if not parts:
        raise FHIRError(400, "Cannot remove the document root", "invalid")
    parent = _ptr_get(doc, parts[:-1])
    last = parts[-1]
    if isinstance(parent, list):
        try:
            return parent.pop(int(last))
        except (ValueError, IndexError):
            raise FHIRError(400, "JSON patch path not found", "invalid")
    if isinstance(parent, dict) and last in parent:
        return parent.pop(last)
    raise FHIRError(400, "JSON patch path not found: /%s" % "/".join(parts), "invalid")


def apply_json_patch(doc, ops):
    if not isinstance(ops, list):
        raise FHIRError(400, "JSON Patch body must be an array of operations", "invalid")
    doc = copy.deepcopy(doc)
    for op in ops:
        if not isinstance(op, dict) or "op" not in op or "path" not in op:
            raise FHIRError(400, "Invalid JSON Patch operation", "invalid")
        o, parts = op["op"], _ptr(op["path"])
        if o == "add":
            doc = _ptr_add(doc, parts, copy.deepcopy(op.get("value")))
        elif o == "remove":
            _ptr_remove(doc, parts)
        elif o == "replace":
            _ptr_get(doc, parts)
            if parts:
                parent = _ptr_get(doc, parts[:-1])
                if isinstance(parent, list):
                    parent[int(parts[-1])] = copy.deepcopy(op.get("value"))
                else:
                    parent[parts[-1]] = copy.deepcopy(op.get("value"))
            else:
                doc = copy.deepcopy(op.get("value"))
        elif o == "move":
            v = _ptr_remove(doc, _ptr(op.get("from", "")))
            doc = _ptr_add(doc, parts, v)
        elif o == "copy":
            v = copy.deepcopy(_ptr_get(doc, _ptr(op.get("from", ""))))
            doc = _ptr_add(doc, parts, v)
        elif o == "test":
            if _ptr_get(doc, parts) != op.get("value"):
                raise FHIRError(422, "JSON Patch test operation failed for %s" % op["path"], "processing")
        else:
            raise FHIRError(400, "Unknown JSON Patch op '%s'" % o, "invalid")
    return doc


# ====================================================================== FHIRPath patch (subset)

_FP_SEG = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\])?$")


def _fp_split(path):
    segs, depth, cur, quote = [], 0, "", False
    for ch in path:
        if ch == "'":
            quote = not quote
        if not quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
        if ch == "." and depth == 0 and not quote:
            segs.append(cur)
            cur = ""
        else:
            cur += ch
    segs.append(cur)
    return segs


def _fp_resolve(res, path):
    """Return list of (container, key, index) locations matching a simple FHIRPath path."""
    segs = _fp_split(path)
    if segs and segs[0] == res.get("resourceType"):
        segs = segs[1:]
    locs = [(None, None, None, res)]
    for seg in segs:
        nxt = []
        wm = re.match(r"^where\((\w+)\s*=\s*'([^']*)'\)$", seg)
        if wm:
            k, v = wm.groups()
            nxt = [l for l in locs if isinstance(l[3], dict) and str(l[3].get(k)) == v]
        elif seg == "first()":
            nxt = locs[:1]
        elif seg == "last()":
            nxt = locs[-1:]
        else:
            m = _FP_SEG.match(seg)
            if not m:
                raise FHIRError(400, "Unsupported FHIRPath in patch: %s" % path, "not-supported")
            name, idx = m.group(1), m.group(2)
            for _, _, _, node in locs:
                if not isinstance(node, dict) or name not in node:
                    continue
                val = node[name]
                if isinstance(val, list):
                    items = list(enumerate(val))
                    if idx is not None:
                        items = [items[int(idx)]] if int(idx) < len(items) else []
                    nxt.extend((node, name, i, v) for i, v in items)
                elif idx in (None, "0"):
                    nxt.append((node, name, None, val))
        locs = nxt
    return locs


def _fp_value(parts):
    for p in parts:
        if p.get("name") == "value":
            for k, v in p.items():
                if k.startswith("value"):
                    return v
            if "part" in p:
                return {sp["name"]: _fp_value([dict(sp, name="value")]) for sp in p["part"]}
            if "resource" in p:
                return p["resource"]
    return None


def apply_fhirpath_patch(res, params):
    if not isinstance(params, dict) or params.get("resourceType") != "Parameters":
        raise FHIRError(400, "FHIRPath Patch body must be a Parameters resource", "invalid")
    res = copy.deepcopy(res)
    for op in params.get("parameter") or []:
        if op.get("name") != "operation":
            continue
        parts = op.get("part") or []
        get = {p.get("name"): p for p in parts}

        def pv(n):
            p = get.get(n)
            if not p:
                return None
            for k, v in p.items():
                if k.startswith("value"):
                    return v
            return None
        typ, path = pv("type"), pv("path")
        if not typ or not path:
            raise FHIRError(400, "FHIRPath Patch operation needs type and path", "invalid")
        locs = _fp_resolve(res, path)
        if typ == "add":
            name, value = pv("name"), _fp_value(parts)
            if len(locs) != 1 or not isinstance(locs[0][3], dict):
                raise FHIRError(400, "FHIRPath Patch add: path must resolve to a single element", "invalid")
            target = locs[0][3]
            if isinstance(target.get(name), list):
                target[name].append(value)
            elif name in KNOWN_LIST_FIELDS and name not in target:
                target[name] = [value]
            else:
                target[name] = value
        elif typ == "insert":
            value, index = _fp_value(parts), pv("index")
            if not locs:
                raise FHIRError(400, "FHIRPath Patch insert: path not found", "invalid")
            container, key = locs[0][0], locs[0][1]
            lst = container[key] if isinstance(container[key], list) else [container[key]]
            lst.insert(int(index or 0), value)
            container[key] = lst
        elif typ == "delete":
            for container, key, idx, _ in sorted(locs, key=lambda l: -(l[2] or 0)):
                if container is None:
                    continue
                if idx is None:
                    container.pop(key, None)
                else:
                    container[key].pop(idx)
                    if not container[key]:
                        container.pop(key)
        elif typ == "replace":
            value = _fp_value(parts)
            if len(locs) != 1:
                raise FHIRError(400, "FHIRPath Patch replace: path must resolve to a single element", "invalid")
            container, key, idx, _ = locs[0]
            if idx is None:
                container[key] = value
            else:
                container[key][idx] = value
        elif typ == "move":
            src, dst = int(pv("source")), int(pv("destination"))
            container, key = locs[0][0], locs[0][1]
            lst = container[key]
            item = lst.pop(src)
            lst.insert(dst, item)
        else:
            raise FHIRError(400, "Unknown FHIRPath Patch type '%s'" % typ, "invalid")
    return res


# ====================================================================== the application

class App:
    def __init__(self):
        self.store = Store()
        self.term = Terminology(PACKAGE_DIR, self.store)
        self.cs_cache = {}

    # ------------------------------------------------------------------ dispatch
    def dispatch(self, method, path, query, headers, body, base):
        """path: list of segments; query: list of (name, value)."""
        prefer = headers.get("prefer", "")
        strict = "handling=lenient" not in prefer
        n = len(path)
        if n == 0:
            if method == "POST":
                return self.process_bundle(self.parse_body(headers, body), base, headers)
            if method in ("GET", "HEAD"):
                return self.system_search(query, base, strict)
            raise FHIRError(405, "Method %s not allowed on the base URL" % method, "not-supported")
        head = path[0]
        if head == "metadata" and n == 1:
            if method not in ("GET", "HEAD"):
                raise FHIRError(405, "Method not allowed", "not-supported")
            return Response(200, self.capability(base))
        if head == ".well-known" and n == 2 and path[1] == "smart-configuration":
            return Response(200, smart_configuration(base), {"Content-Type": "application/json"})
        if head == "_history" and n == 1:
            return self.history(None, None, query, base)
        if head == "_search" and n == 1:
            return self.system_search(query + self.form_params(headers, body), base, strict)
        if head.startswith("$"):
            raise FHIRError(404, "Unknown system operation '%s'" % head, "not-supported")
        rtype = head
        if rtype not in RESOURCE_TYPES:
            raise FHIRError(404, "Unknown resource type '%s'" % rtype, "not-supported")
        if n == 1:
            if method in ("GET", "HEAD"):
                return self.search(rtype, query, base, strict)
            if method == "POST":
                return self.create(rtype, self.parse_body(headers, body), headers, base)
            if method == "PUT":
                return self.conditional_update(rtype, query, self.parse_body(headers, body), headers, base)
            if method == "DELETE":
                return self.conditional_delete(rtype, query, strict)
            if method == "PATCH":
                return self.conditional_patch(rtype, query, headers, body, base, strict)
            raise FHIRError(405, "Method not allowed", "not-supported")
        second = path[1]
        if n == 2 and second == "_search":
            if method not in ("POST", "GET"):
                raise FHIRError(405, "Method not allowed", "not-supported")
            return self.search(rtype, query + self.form_params(headers, body), base, strict)
        if n == 2 and second == "_history":
            return self.history(rtype, None, query, base)
        if second.startswith("$"):
            if n != 2:
                raise FHIRError(404, "Unknown operation path", "not-supported")
            return self.type_operation(rtype, second[1:], method, query, headers, body, base)
        rid = second
        if not ID_RE.match(rid):
            raise FHIRError(404 if method in ("GET", "HEAD") else 400, "Invalid resource id '%s'" % rid,
                            "not-found" if method in ("GET", "HEAD") else "invalid")
        if n == 2:
            if method in ("GET", "HEAD"):
                return self.read(rtype, rid, headers, base)
            if method == "PUT":
                return self.update(rtype, rid, self.parse_body(headers, body), headers, base)
            if method == "DELETE":
                return self.delete(rtype, rid, headers)
            if method == "PATCH":
                return self.patch(rtype, rid, headers, body, base)
            raise FHIRError(405, "Method not allowed", "not-supported")
        third = path[2]
        if third == "_history":
            if method not in ("GET", "HEAD"):
                raise FHIRError(405, "Method not allowed", "not-supported")
            if n == 3:
                return self.history(rtype, rid, query, base)
            if n == 4:
                return self.vread(rtype, rid, path[3], base)
        if third.startswith("$") and n == 3:
            return self.instance_operation(rtype, rid, third[1:], method, query, headers, body, base)
        if n == 3 and third in RESOURCE_TYPES and method in ("GET", "HEAD"):
            return self.compartment_search(rtype, rid, third, query, base, strict)
        raise FHIRError(404, "Unknown path /%s" % "/".join(path), "not-found")

    # ------------------------------------------------------------------ helpers
    def parse_body(self, headers, body):
        if not body:
            raise FHIRError(400, "Request body is required", "required")
        ct = headers.get("content-type", "").split(";")[0].strip().lower()
        if "xml" in ct:
            raise FHIRError(415, "XML request bodies are not supported; send application/fhir+json",
                            "not-supported")
        try:
            return json.loads(body.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as e:
            raise FHIRError(400, "Unable to parse JSON body: %s" % e, "structure")

    def form_params(self, headers, body):
        ct = headers.get("content-type", "").split(";")[0].strip().lower()
        if body and ct == "application/x-www-form-urlencoded":
            return urllib.parse.parse_qsl(body.decode("utf-8"), keep_blank_values=True)
        return []

    def capability(self, base):
        cs = self.cs_cache.get(base)
        if cs is None:
            cs = build_capability_statement(PACKAGE_DIR, base, VERSION, now_instant())
            self.cs_cache[base] = cs
        return cs

    def ctx(self, strict=True):
        return Ctx(self.store, strict)

    # ------------------------------------------------------------------ read
    def read(self, rtype, rid, headers, base):
        info = self.store.latest_info(rtype, rid)
        if info is None:
            raise FHIRError(404, "Resource %s/%s not found" % (rtype, rid), "not-found")
        if info[1]:
            raise FHIRError(410, "Resource %s/%s has been deleted" % (rtype, rid), "deleted",
                            headers={"ETag": etag(info[0])})
        res = self.store.get(rtype, rid)
        h = resource_headers(res, base)
        inm = headers.get("if-none-match")
        if inm and parse_etag(inm) == res["meta"]["versionId"]:
            return Response(304, None, h)
        return Response(200, res, h)

    def vread(self, rtype, rid, vid, base):
        try:
            v = int(vid)
        except ValueError:
            raise FHIRError(404, "Version %s not found" % vid, "not-found")
        method, res = self.store.vread(rtype, rid, v)
        if method is None:
            if self.store.latest_info(rtype, rid) is None:
                raise FHIRError(404, "Resource %s/%s not found" % (rtype, rid), "not-found")
            raise FHIRError(404, "Version %s of %s/%s not found" % (vid, rtype, rid), "not-found")
        if method == "DELETE":
            raise FHIRError(410, "Version %s of %s/%s is a deletion" % (vid, rtype, rid), "deleted")
        return Response(200, res, resource_headers(res, base))

    # ------------------------------------------------------------------ write
    def _matches_for(self, rtype, query, strict=True):
        if isinstance(query, str):
            query = urllib.parse.parse_qsl(query.lstrip("?"), keep_blank_values=True)
        filters = [(k, v) for k, v in query if k not in ("_format", "_pretty")]
        if not filters:
            raise FHIRError(412, "Conditional operation requires search criteria", "invalid")
        return find(self.ctx(strict), rtype, filters)

    def create(self, rtype, res, headers, base, forced_id=None):
        check_resource(res, rtype)
        ine = headers.get("if-none-exist")
        if ine:
            matches = self._matches_for(rtype, ine)
            if len(matches) == 1:
                return Response(200, matches[0], resource_headers(matches[0], base))
            if len(matches) > 1:
                raise FHIRError(412, "Multiple matches for If-None-Exist criteria", "duplicate")
        res = dict(res)
        res.pop("id", None)
        saved = self.store.create(rtype, res, forced_id)
        h = resource_headers(saved, base)
        h["Location"] = "%s/%s/%s/_history/%s" % (base, rtype, saved["id"], saved["meta"]["versionId"])
        return Response(201, saved, h)

    def update(self, rtype, rid, res, headers, base):
        check_resource(res, rtype)
        if res.get("id") and res["id"] != rid:
            raise FHIRError(400, "Resource id '%s' does not match the URL id '%s'" % (res["id"], rid), "invalid")
        im = headers.get("if-match")
        if im:
            info = self.store.latest_info(rtype, rid)
            if info is None or info[1]:
                raise FHIRError(412, "If-Match supplied but resource does not exist", "conflict")
            if str(info[0]) != parse_etag(im):
                raise FHIRError(412, "Version conflict: current version is %s" % info[0], "conflict")
        saved, created = self.store.update(rtype, rid, res)
        h = resource_headers(saved, base)
        if created:
            h["Location"] = "%s/%s/%s/_history/%s" % (base, rtype, rid, saved["meta"]["versionId"])
        return Response(201 if created else 200, saved, h)

    def conditional_update(self, rtype, query, res, headers, base):
        matches = self._matches_for(rtype, query)
        if len(matches) > 1:
            raise FHIRError(412, "Multiple matches for conditional update", "duplicate")
        if len(matches) == 1:
            rid = matches[0]["id"]
            if isinstance(res, dict) and res.get("id") and res["id"] != rid:
                raise FHIRError(400, "Resource id does not match the matched resource", "invalid")
            return self.update(rtype, rid, res, headers, base)
        check_resource(res, rtype)
        rid = res.get("id") or new_id()
        return self.update(rtype, rid, res, headers, base)

    def delete(self, rtype, rid, headers):
        im = headers.get("if-match")
        info = self.store.latest_info(rtype, rid)
        if im and info and not info[1] and str(info[0]) != parse_etag(im):
            raise FHIRError(412, "Version conflict", "conflict")
        existed = self.store.delete(rtype, rid)
        msg = "Deleted %s/%s" % (rtype, rid) if existed else "Resource %s/%s did not exist" % (rtype, rid)
        h = {}
        new = self.store.latest_info(rtype, rid)
        if existed and new:
            h["ETag"] = etag(new[0])
        return Response(200, operation_outcome(msg, "informational", "information"), h)

    def conditional_delete(self, rtype, query, strict):
        matches = self._matches_for(rtype, query, strict)
        if len(matches) > 1:
            raise FHIRError(412, "Multiple matches for conditional delete", "duplicate")
        if not matches:
            return Response(200, operation_outcome("No resources matched", "informational", "information"))
        return self.delete(rtype, matches[0]["id"], {})

    def _patched(self, current, headers, body):
        ct = headers.get("content-type", "").split(";")[0].strip().lower()
        if not body:
            raise FHIRError(400, "Patch body required", "required")
        try:
            doc = json.loads(body.decode("utf-8-sig"))
        except ValueError:
            raise FHIRError(400, "Unable to parse patch body", "structure")
        if ct == "application/json-patch+json" or isinstance(doc, list):
            return apply_json_patch(current, doc)
        if isinstance(doc, dict) and doc.get("resourceType") == "Parameters":
            return apply_fhirpath_patch(current, doc)
        raise FHIRError(415, "Unsupported patch format '%s'" % ct, "not-supported")

    def patch(self, rtype, rid, headers, body, base):
        cur = self.store.get(rtype, rid)
        if cur is None:
            info = self.store.latest_info(rtype, rid)
            if info and info[1]:
                raise FHIRError(410, "Resource %s/%s has been deleted" % (rtype, rid), "deleted")
            raise FHIRError(404, "Resource %s/%s not found" % (rtype, rid), "not-found")
        im = headers.get("if-match")
        if im and cur["meta"]["versionId"] != parse_etag(im):
            raise FHIRError(412, "Version conflict", "conflict")
        new = self._patched(cur, headers, body)
        if not isinstance(new, dict) or new.get("resourceType") != rtype or new.get("id") != rid:
            raise FHIRError(422, "Patch must not change resourceType or id", "processing")
        check_resource(new, rtype)
        saved, _ = self.store.update(rtype, rid, new)
        return Response(200, saved, resource_headers(saved, base))

    def conditional_patch(self, rtype, query, headers, body, base, strict):
        matches = self._matches_for(rtype, query, strict)
        if len(matches) != 1:
            raise FHIRError(412 if matches else 404, "Conditional patch matched %d resources" % len(matches),
                            "not-found" if not matches else "duplicate")
        return self.patch(rtype, matches[0]["id"], headers, body, base)

    # ------------------------------------------------------------------ search
    def search(self, rtype, query, base, strict):
        b = search_bundle(self.store, [rtype], query, base, rtype, strict)
        return Response(200, b)

    def compartment_search(self, ctype, cid, rtype, query, base, strict):
        if ctype != "Patient":
            raise FHIRError(400, "Compartment searches are only supported for Patient", "not-supported")
        for code in ("patient", "subject", "beneficiary"):
            sp = SP.get_param(rtype, code)
            if sp and sp.type == "reference":
                q = list(query) + [(code, "Patient/%s" % cid)]
                return Response(200, search_bundle(self.store, [rtype], q, base, rtype, strict))
        raise FHIRError(400, "%s is not in the Patient compartment" % rtype, "not-supported")

    def system_search(self, query, base, strict):
        types = None
        for k, v in query:
            if k == "_type":
                types = [t.strip() for t in v.split(",") if t.strip()]
        if types:
            for t in types:
                if t not in RESOURCE_TYPES:
                    raise FHIRError(400, "Unknown resource type '%s' in _type" % t, "invalid")
        else:
            types = sorted(self.store.types())
        filters = [(k, v) for k, v in query if k not in ("_type",) and not k.startswith("_include")
                   and not k.startswith("_revinclude") and k not in ("_count", "_offset", "_sort", "_summary",
                                                                       "_elements", "_total", "_format",
                                                                       "_pretty")]
        matches = []
        ctx = self.ctx(False)
        for t in types:
            usable = True
            for name, _v in filters:
                code = name.split(":")[0].split(".")[0]
                if not name.startswith("_has") and SP.get_param(t, code) is None:
                    usable = False
            if usable:
                matches.extend(find(ctx, t, filters))
        if strict:
            for name, _v in filters:
                code = name.split(":")[0].split(".")[0]
                if not name.startswith("_has") and not any(SP.get_param(t, code) for t in types) \
                        and SP.get_param("Resource", code) is None:
                    raise FHIRError(400, "Unknown search parameter '%s'" % code, "not-supported")
        b = search_bundle(self.store, types, query, base, "", strict, matches=matches)
        return Response(200, b)

    # ------------------------------------------------------------------ history
    def history(self, rtype, rid, query, base):
        if rid is not None and self.store.latest_info(rtype, rid) is None:
            raise FHIRError(404, "Resource %s/%s not found" % (rtype, rid), "not-found")
        q = dict(query)
        try:
            count = min(int(q.get("_count") or DEFAULT_COUNT), MAX_COUNT)
            offset = int(q.get("_offset") or 0)
        except ValueError:
            raise FHIRError(400, "Invalid _count/_offset", "invalid")
        since = None
        if q.get("_since"):
            r = parse_date_range(q["_since"])
            if not r:
                raise FHIRError(400, "Invalid _since value", "invalid")
            since = r[0]
        at = None
        if q.get("_at"):
            at = parse_date_range(q["_at"])
            if not at:
                raise FHIRError(400, "Invalid _at value", "invalid")
        rows = self.store.history(rtype, rid)
        if since:
            rows = [r for r in rows if parse_date_range(r[3])[0] >= since]
        if at:
            rows = [r for r in rows if parse_date_range(r[3])[0] < at[1]]
        total = len(rows)
        page = rows[offset:offset + count]
        entries = []
        for rt, i, vid, ts, method, body in page:
            e = {"fullUrl": "%s/%s/%s" % (base, rt, i)}
            if body:
                e["resource"] = json.loads(body)
            if method == "POST":
                req = {"method": "POST", "url": rt}
                status = "201 Created"
            elif method == "DELETE":
                req = {"method": "DELETE", "url": "%s/%s" % (rt, i)}
                status = "204 No Content"
            else:
                req = {"method": "PUT", "url": "%s/%s" % (rt, i)}
                status = "201 Created" if vid == 1 else "200 OK"
            e["request"] = req
            e["response"] = {"status": status, "etag": etag(vid), "lastModified": ts}
            entries.append(e)
        path = "/".join(p for p in (rtype, rid, "_history") if p)
        self_url = "%s/%s" % (base, path)
        links = [{"relation": "self", "url": self_url + ("?" + urllib.parse.urlencode(query) if query else "")}]
        if offset + count < total:
            nq = [(k, v) for k, v in query if k not in ("_offset", "_count")] + \
                 [("_count", str(count)), ("_offset", str(offset + count))]
            links.append({"relation": "next", "url": self_url + "?" + urllib.parse.urlencode(nq)})
        b = {"resourceType": "Bundle", "id": new_id(), "meta": {"lastUpdated": now_instant()},
             "type": "history", "total": total, "link": links}
        if entries:
            b["entry"] = entries
        return Response(200, b)

    # ------------------------------------------------------------------ operations
    def _op_params(self, method, query, headers, body):
        """Collect operation parameters from the query string and/or a Parameters body."""
        params = {}
        for k, v in query:
            params.setdefault(k, []).append(v)
        if method == "POST" and body:
            ct = headers.get("content-type", "").split(";")[0].strip().lower()
            if ct == "application/x-www-form-urlencoded":
                for k, v in urllib.parse.parse_qsl(body.decode("utf-8"), keep_blank_values=True):
                    params.setdefault(k, []).append(v)
            else:
                doc = self.parse_body(headers, body)
                if not isinstance(doc, dict) or doc.get("resourceType") != "Parameters":
                    raise FHIRError(400, "Operation body must be a Parameters resource", "invalid")
                for p in doc.get("parameter") or []:
                    name = p.get("name")
                    val = None
                    if "resource" in p:
                        val = p["resource"]
                    else:
                        for k, v in p.items():
                            if k.startswith("value"):
                                val = v
                                if k == "valueCoding" and isinstance(v, dict):
                                    val = "%s|%s" % (v.get("system", ""), v.get("code", "")) \
                                        if v.get("system") else v.get("code")
                                elif k == "valueReference" and isinstance(v, dict):
                                    val = v.get("reference")
                    if name and val is not None:
                        params.setdefault(name, []).append(val)
        return params

    def type_operation(self, rtype, op, method, query, headers, body, base):
        if method not in ("GET", "POST", "HEAD"):
            raise FHIRError(405, "Method not allowed for operations", "not-supported")
        params = self._op_params(method, query, headers, body)
        if rtype == "DocumentReference" and op == "docref":
            return self.op_docref(params, base)
        if rtype == "ValueSet" and op == "expand":
            return self.op_expand(None, params)
        raise FHIRError(404, "Operation $%s is not supported on %s" % (op, rtype), "not-supported")

    def instance_operation(self, rtype, rid, op, method, query, headers, body, base):
        if method not in ("GET", "POST", "HEAD"):
            raise FHIRError(405, "Method not allowed for operations", "not-supported")
        params = self._op_params(method, query, headers, body)
        if rtype == "ValueSet" and op == "expand":
            vs = self.store.get("ValueSet", rid)
            if vs is None:
                raise FHIRError(404, "ValueSet/%s not found" % rid, "not-found")
            return self.op_expand(vs, params)
        raise FHIRError(404, "Operation $%s is not supported on %s/%s" % (op, rtype, rid), "not-supported")

    def op_docref(self, params, base):
        pats = params.get("patient")
        if not pats or not isinstance(pats[0], str) or not pats[0].strip():
            raise FHIRError(400, "$docref requires the 'patient' parameter", "required")
        pid = pats[0].strip()
        pref = norm_ref(pid) if "/" in pid else "Patient/" + pid

        def rng(name):
            v = params.get(name)
            if not v:
                return None
            r = parse_date_range(str(v[0]))
            if r is None:
                raise FHIRError(400, "Invalid %s date '%s'" % (name, v[0]), "invalid")
            return r
        start, end = rng("start"), rng("end")
        types = []
        for t in params.get("type") or []:
            if isinstance(t, dict):
                types.append((t.get("system"), t.get("code")))
            else:
                for v in split_or(str(t)):
                    if "|" in v:
                        s, c = v.split("|", 1)
                        types.append((s or None, c))
                    else:
                        types.append((None, v))
        lo = start[0] if start else None
        hi = end[1] if end else None
        out = []
        for doc in self.store.all_of("DocumentReference"):
            subj = doc.get("subject") or {}
            if norm_ref(subj.get("reference")) != pref:
                continue
            if types:
                tv = token_values(doc.get("type") or {})
                ok = any(any(c == tc and (ts is None or s == ts) for s, c, _ in tv) for ts, tc in types)
                if not ok:
                    continue
            if lo or hi:
                ranges = value_date_ranges((doc.get("context") or {}).get("period") or {})
                if not ranges and doc.get("date"):
                    ranges = value_date_ranges(doc["date"])
                if not ranges:
                    continue
                ok = False
                for tl, th in ranges:
                    if (lo is None or th > lo) and (hi is None or tl < hi):
                        ok = True
                if not ok:
                    continue
            out.append(doc)
        q = [("patient", pid)]
        b = search_bundle(self.store, ["DocumentReference"], q, base, "DocumentReference/$docref", False,
                          matches=out)
        return Response(200, b)

    def op_expand(self, vs, params):
        if vs is None:
            if params.get("valueSet"):
                vs = params["valueSet"][0]
                if not isinstance(vs, dict):
                    raise FHIRError(400, "valueSet parameter must be a ValueSet resource", "invalid")
            elif params.get("url"):
                vs = self.term.find_valueset(str(params["url"][0]))
                if vs is None:
                    raise FHIRError(404, "ValueSet %s not found" % params["url"][0], "not-found")
            else:
                raise FHIRError(400, "$expand requires url or valueSet", "required")
        try:
            count = int(params["count"][0]) if params.get("count") else None
            offset = int(params["offset"][0]) if params.get("offset") else 0
        except ValueError:
            raise FHIRError(400, "Invalid count/offset", "invalid")
        flt = params.get("filter", [None])[0]
        return Response(200, self.term.expand(vs, flt, offset, count))

    # ------------------------------------------------------------------ bundles
    def process_bundle(self, bundle, base, headers):
        if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
            raise FHIRError(400, "POST to the base URL requires a Bundle resource", "invalid")
        btype = bundle.get("type")
        if btype not in ("transaction", "batch"):
            raise FHIRError(400, "Bundle type must be 'transaction' or 'batch' (got '%s')" % btype, "invalid")
        tx = btype == "transaction"
        entries = bundle.get("entry") or []
        if not isinstance(entries, list):
            raise FHIRError(400, "Bundle.entry must be an array", "structure")
        minimal = "return=minimal" in headers.get("prefer", "")
        mark = self.store.mark()
        try:
            results = self._process_entries(entries, base, tx, minimal, headers)
        except FHIRError:
            if tx:
                self.store.rollback_to(mark)
            raise
        except Exception:
            if tx:
                self.store.rollback_to(mark)
            raise
        out = {"resourceType": "Bundle", "id": new_id(), "meta": {"lastUpdated": now_instant()},
               "type": btype + "-response",
               "link": [{"relation": "self", "url": base}],
               "entry": results}
        return Response(200, out)

    def _split_url(self, url, base):
        url = url.strip()
        for b in (base + "/", base):
            if url.startswith(b):
                url = url[len(b):]
                break
        else:
            m = re.match(r"^https?://[^/]+(/.*)?$", url)
            if m:
                rest = (m.group(1) or "/").lstrip("/")
                segs = rest.split("?")[0].split("/")
                # strip a base path until the first resource type
                for i, s in enumerate(segs):
                    if s in RESOURCE_TYPES or s.startswith("$") or s in ("metadata", "_history"):
                        url = "/".join(segs[i:]) + ("?" + rest.split("?", 1)[1] if "?" in rest else "")
                        break
        url = url.lstrip("/")
        path, _, qs = url.partition("?")
        segs = [urllib.parse.unquote(s) for s in path.split("/") if s]
        return segs, urllib.parse.parse_qsl(qs, keep_blank_values=True), qs

    def _rewrite(self, node, idmap, tx):
        if isinstance(node, dict):
            for k, v in list(node.items()):
                if isinstance(v, str):
                    if k == "reference":
                        if v in idmap:
                            node[k] = idmap[v]
                        elif "?" in v and v.split("?", 1)[0] in RESOURCE_TYPES:
                            rt, qs = v.split("?", 1)
                            matches = self._matches_for(rt, qs, False)
                            if len(matches) == 1:
                                node[k] = "%s/%s" % (rt, matches[0]["id"])
                            elif tx:
                                raise FHIRError(412 if matches else 404,
                                                "Conditional reference '%s' matched %d resources" % (v, len(matches)),
                                                "not-found" if not matches else "duplicate")
                    elif v.startswith("urn:") and v in idmap:
                        node[k] = idmap[v]
                elif isinstance(v, (dict, list)):
                    self._rewrite(v, idmap, tx)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                if isinstance(v, str):
                    if v.startswith("urn:") and v in idmap:
                        node[i] = idmap[v]
                else:
                    self._rewrite(v, idmap, tx)
        return node

    def _entry_error(self, e):
        return {"response": {"status": "%d %s" % (e.status, STATUS_TEXT.get(e.status, "")),
                             "outcome": e.outcome()}}

    def _process_entries(self, entries, base, tx, minimal, headers):
        prepared = []
        for i, e in enumerate(entries):
            p = {"i": i, "error": None, "existing": None, "rtype": None, "rid": None}
            prepared.append(p)
            try:
                if not isinstance(e, dict):
                    raise FHIRError(400, "Bundle entry %d is not an object" % i, "structure")
                req = e.get("request") or {}
                method = (req.get("method") or "").upper()
                url = req.get("url") or ""
                if not method or not url:
                    raise FHIRError(400, "Bundle entry %d is missing request.method or request.url" % i, "required")
                if method not in ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH"):
                    raise FHIRError(400, "Unsupported method '%s' in entry %d" % (method, i), "not-supported")
                p.update(method=method, url=url, req=req, fullUrl=e.get("fullUrl"),
                         resource=copy.deepcopy(e.get("resource")))
                segs, q, qs = self._split_url(url, base)
                p.update(segs=segs, query=q, qs=qs)
                if method == "POST":
                    if len(segs) != 1 or segs[0] not in RESOURCE_TYPES:
                        if len(segs) >= 1 and segs[-1].startswith("$"):
                            continue
                        raise FHIRError(400, "Invalid POST url '%s' in entry %d" % (url, i), "invalid")
                    rtype = segs[0]
                    check_resource(p["resource"], rtype)
                    ine = req.get("ifNoneExist")
                    rid = None
                    if ine:
                        matches = self._matches_for(rtype, ine, False)
                        if len(matches) > 1:
                            raise FHIRError(412, "Multiple matches for ifNoneExist in entry %d" % i, "duplicate")
                        if matches:
                            p["existing"] = matches[0]
                            rid = matches[0]["id"]
                    p["rtype"], p["rid"] = rtype, rid or new_id()
                elif method == "PUT":
                    if not segs or segs[0] not in RESOURCE_TYPES:
                        raise FHIRError(400, "Invalid PUT url '%s' in entry %d" % (url, i), "invalid")
                    rtype = segs[0]
                    check_resource(p["resource"], rtype)
                    if len(segs) == 2:
                        rid = segs[1]
                        if not ID_RE.match(rid):
                            raise FHIRError(400, "Invalid id '%s' in entry %d" % (rid, i), "invalid")
                        if p["resource"].get("id") and p["resource"]["id"] != rid:
                            raise FHIRError(400, "Resource id does not match request url in entry %d" % i,
                                            "invalid")
                    elif len(segs) == 1 and qs:
                        matches = self._matches_for(rtype, q, False)
                        if len(matches) > 1:
                            raise FHIRError(412, "Multiple matches for conditional update in entry %d" % i,
                                            "duplicate")
                        rid = matches[0]["id"] if matches else (p["resource"].get("id") or new_id())
                    else:
                        raise FHIRError(400, "Invalid PUT url '%s' in entry %d" % (url, i), "invalid")
                    p["rtype"], p["rid"] = rtype, rid
                elif method in ("DELETE", "PATCH", "GET", "HEAD"):
                    if not segs:
                        raise FHIRError(400, "Invalid url '%s' in entry %d" % (url, i), "invalid")
                if p["rid"] and p.get("fullUrl"):
                    pass
            except FHIRError as ex:
                if tx:
                    raise
                p["error"] = ex
        # ---- map fullUrls to assigned identities
        idmap = {}
        for p in prepared:
            if p["error"] or not p.get("rid") or not p.get("fullUrl"):
                continue
            target = "%s/%s" % (p["rtype"], p["rid"])
            fu = p["fullUrl"]
            idmap[fu] = target
            if fu.startswith("http://") or fu.startswith("https://"):
                tail = norm_ref(fu)
                if tail and tail != target and "/" in tail and "://" not in tail:
                    idmap.setdefault(tail, target)
        # ---- rewrite references
        for p in prepared:
            if p["error"] or p.get("resource") is None:
                continue
            try:
                self._rewrite(p["resource"], idmap, tx)
            except FHIRError as ex:
                if tx:
                    raise
                p["error"] = ex
        # ---- execute
        order = {"DELETE": 0, "POST": 1, "PUT": 2, "PATCH": 3, "GET": 4, "HEAD": 4}
        results = [None] * len(prepared)
        for p in sorted(prepared, key=lambda x: (order.get(x.get("method"), 5), x["i"])):
            if p["error"]:
                results[p["i"]] = self._entry_error(p["error"])
                continue
            mark = self.store.mark()
            try:
                results[p["i"]] = self._execute_entry(p, base, minimal, headers)
            except FHIRError as ex:
                if tx:
                    raise FHIRError(ex.status, "Transaction failed at entry %d: %s" % (p["i"], ex.diagnostics),
                                    ex.code)
                self.store.rollback_to(mark)
                results[p["i"]] = self._entry_error(ex)
        return results

    def _execute_entry(self, p, base, minimal, headers):
        method = p["method"]
        req = p["req"]

        def ok(status, res, location=True):
            entry = {}
            if res is not None and res.get("resourceType") and res.get("id"):
                entry["fullUrl"] = "%s/%s/%s" % (base, res["resourceType"], res["id"])
            meta = (res or {}).get("meta") or {}
            r = {"status": "%d %s" % (status, STATUS_TEXT.get(status, ""))}
            if location and res is not None and meta.get("versionId"):
                r["location"] = "%s/%s/_history/%s" % (res["resourceType"], res["id"], meta["versionId"])
                r["etag"] = etag(meta["versionId"])
            if meta.get("lastUpdated"):
                r["lastModified"] = meta["lastUpdated"]
            if res is not None and not minimal:
                entry["resource"] = res
            entry["response"] = r
            return entry

        if method == "POST":
            if p["segs"] and p["segs"][-1].startswith("$"):
                resp = self.dispatch("POST", p["segs"], p["query"], {"content-type": "application/fhir+json"},
                                     json.dumps(p["resource"]).encode() if p["resource"] else b"", base)
                return ok(resp.status, resp.body, False)
            if p["existing"] is not None:
                return ok(200, p["existing"])
            saved = self.store.create(p["rtype"], {k: v for k, v in p["resource"].items() if k != "id"}, p["rid"])
            return ok(201, saved)
        if method == "PUT":
            h = {}
            if req.get("ifMatch"):
                h["if-match"] = req["ifMatch"]
            resp = self.update(p["rtype"], p["rid"], p["resource"], h, base)
            return ok(resp.status, resp.body)
        if method == "DELETE":
            resp = self.dispatch("DELETE", p["segs"], p["query"], {"if-match": req.get("ifMatch", "")}
                                 if req.get("ifMatch") else {}, None, base)
            return {"response": {"status": "%d %s" % (resp.status, STATUS_TEXT.get(resp.status, ""))}}
        if method == "PATCH":
            res = p["resource"]
            if isinstance(res, dict) and res.get("resourceType") == "Binary":
                data = base64.b64decode(res.get("data") or "")
                ct = res.get("contentType") or "application/json-patch+json"
                h = {"content-type": ct}
            elif isinstance(res, dict) and res.get("resourceType") == "Parameters":
                data = json.dumps(res).encode()
                h = {"content-type": "application/fhir+json"}
            else:
                raise FHIRError(400, "PATCH entry must carry a Binary or Parameters resource", "invalid")
            if req.get("ifMatch"):
                h["if-match"] = req["ifMatch"]
            resp = self.dispatch("PATCH", p["segs"], p["query"], h, data, base)
            return ok(resp.status, resp.body)
        # GET / HEAD
        h = {}
        for src, dst in (("ifNoneMatch", "if-none-match"), ("ifModifiedSince", "if-modified-since")):
            if req.get(src):
                h[dst] = req[src]
        resp = self.dispatch("GET", p["segs"], p["query"], h, None, base)
        return ok(resp.status, resp.body, location=False)


# ====================================================================== HTTP layer

APP = None


def wants_xml(query, headers):
    fmt = None
    for k, v in query:
        if k == "_format":
            fmt = v.lower()
    if fmt:
        return "xml" in fmt
    accept = headers.get("accept", "").lower()
    if not accept or "json" in accept or "*/*" in accept:
        return False
    return "xml" in accept


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "USCoreFHIR/" + VERSION
    sys_version = ""

    def log_message(self, fmt, *args):
        if os.environ.get("FHIR_LOG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _read_body(self):
        te = self.headers.get("Transfer-Encoding", "")
        if "chunked" in te.lower():
            chunks = []
            while True:
                line = self.rfile.readline().strip()
                size = int(line.split(b";")[0], 16) if line else 0
                if size == 0:
                    while self.rfile.readline().strip():
                        pass
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            return b"".join(chunks)
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n > 0 else b""

    def _base(self, prefix):
        host = self.headers.get("Host") or "localhost:%d" % self.server.server_address[1]
        proto = self.headers.get("X-Forwarded-Proto") or "http"
        return "%s://%s%s" % (proto, host, prefix)

    def _send(self, resp, query, headers, head_only=False):
        status = resp.status
        hdrs = dict(resp.headers)
        body = b""
        if resp.body is not None and status not in (204, 304):
            if "Content-Type" in hdrs and "json" in hdrs["Content-Type"] and "fhir" not in hdrs["Content-Type"]:
                body = json.dumps(resp.body).encode("utf-8")
            elif wants_xml(query, headers):
                body = to_xml(resp.body).encode("utf-8")
                hdrs["Content-Type"] = "application/fhir+xml;charset=utf-8"
            else:
                pretty = any(k == "_pretty" and v == "true" for k, v in query)
                body = json.dumps(resp.body, indent=2 if pretty else None,
                                  separators=None if pretty else (",", ":"), ensure_ascii=False).encode("utf-8")
                hdrs["Content-Type"] = "application/fhir+json;charset=utf-8"
        self.send_response(status, STATUS_TEXT.get(status))
        hdrs.setdefault("Access-Control-Allow-Origin", "*")
        hdrs["Access-Control-Expose-Headers"] = "Location, ETag, Last-Modified, Content-Location"
        for k, v in hdrs.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and not head_only:
            self.wfile.write(body)

    def _handle(self, method):
        query = []
        headers = {}
        try:
            body = self._read_body() if method in ("POST", "PUT", "PATCH", "DELETE") else b""
            headers = {k.lower(): v for k, v in self.headers.items()}
            parsed = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
            segs = [urllib.parse.unquote(s) for s in parsed.path.split("/") if s]
            prefix = ""
            if segs and segs[0] in ("fhir", "r4", "baseR4") and (len(segs) == 1 or segs[1] not in ("",)):
                prefix = "/" + segs[0]
                segs = segs[1:]
            base = self._base(prefix)
            if method == "OPTIONS":
                self._send(Response(200, None, {
                    "Allow": "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS",
                    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS",
                    "Access-Control-Allow-Headers": "Authorization, Content-Type, Accept, Prefer, If-Match, "
                                                    "If-None-Match, If-None-Exist, If-Modified-Since"}),
                    query, headers)
                return
            public = (segs == ["metadata"]) or (segs[:1] == [".well-known"])
            if not public:
                auth = headers.get("authorization", "")
                parts = auth.split(None, 1)
                if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
                    raise FHIRError(401, "Missing or invalid Authorization header: a Bearer token is required",
                                    "login", headers={"WWW-Authenticate": 'Bearer realm="fhir"'})
            with APP.store.lock:
                APP.store.clear_undo()
                resp = APP.dispatch(method if method != "HEAD" else "HEAD", segs, query, headers, body, base)
                APP.store.clear_undo()
            resp = self._apply_prefer(method, resp, headers)
            self._send(resp, query, headers, head_only=(method == "HEAD"))
        except FHIRError as e:
            h = dict(e.headers)
            self._send(Response(e.status, e.outcome(), h), query, headers, head_only=(method == "HEAD"))
        except Exception as e:  # pragma: no cover
            traceback.print_exc()
            self._send(Response(500, operation_outcome("Internal server error: %s" % e, "exception")),
                       query, headers)

    def _apply_prefer(self, method, resp, headers):
        # only create / update / patch responses (which always carry an ETag) honour Prefer: return=
        if method not in ("POST", "PUT", "PATCH") or resp.body is None or "ETag" not in resp.headers:
            return resp
        prefer = headers.get("prefer", "")
        if "return=minimal" in prefer:
            resp.body = None
        elif "return=OperationOutcome" in prefer:
            resp.body = operation_outcome("Operation successful", "informational", "information")
        return resp

    def do_GET(self):
        self._handle("GET")

    def do_HEAD(self):
        self._handle("HEAD")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def do_PATCH(self):
        self._handle("PATCH")

    def do_OPTIONS(self):
        self._handle("OPTIONS")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


class Server6(Server):
    address_family = socket.AF_INET6


def main():
    global APP
    if len(sys.argv) < 2:
        sys.stderr.write("usage: serve PORT\n")
        sys.exit(2)
    port = int(sys.argv[1])
    APP = Application = App()
    httpd = Server(("127.0.0.1", port), Handler)
    try:
        httpd6 = Server6(("::1", port), Handler)
        threading.Thread(target=httpd6.serve_forever, daemon=True).start()
    except OSError:
        pass
    sys.stderr.write("US Core FHIR server listening on http://localhost:%d\n" % port)
    sys.stderr.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
