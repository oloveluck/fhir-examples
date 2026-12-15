"""HTTP transport for the FHIR server."""
import re
import socket
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qsl, unquote, urlencode

from . import util
from . import xmlfmt
from .app import App, Response, _REASONS
from .util import FHIRError

JSON_CT = 'application/fhir+json'
XML_CT = 'application/fhir+xml'
_BEARER = re.compile(r'^\s*Bearer\s+\S+', re.I)
PUBLIC_PATHS = {('metadata',), ('.well-known', 'smart-configuration')}


def _wants_xml(pairs, accept):
    fmt = None
    for k, v in pairs:
        if k == '_format':
            fmt = v
    if fmt:
        f = fmt.lower()
        if 'xml' in f:
            return True
        if 'json' in f:
            return False
        raise FHIRError(406, "Unsupported _format '%s'" % fmt, 'not-supported')
    if accept:
        a = accept.lower()
        if 'json' in a or '*/*' in a or 'application/*' in a:
            return False
        if 'xml' in a:
            return True
    return False


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'USCoreFHIRServer/1.0'
    app = None  # set in serve()

    def log_message(self, fmt, *args):  # keep stdout/stderr quiet
        pass

    # ------------------------------------------------------------ verbs

    def do_GET(self):
        self._handle('GET')

    def do_HEAD(self):
        self._handle('HEAD')

    def do_POST(self):
        self._handle('POST')

    def do_PUT(self):
        self._handle('PUT')

    def do_DELETE(self):
        self._handle('DELETE')

    def do_PATCH(self):
        self._handle('PATCH')

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.send_header('Allow', 'GET, HEAD, POST, PUT, DELETE, PATCH, OPTIONS')
        self.send_header('Content-Length', '0')
        self.end_headers()

    # ------------------------------------------------------------ plumbing

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', self.headers.get('Origin') or '*')
        self.send_header('Access-Control-Allow-Headers',
                         'Authorization, Content-Type, Accept, Prefer, If-Match, If-None-Match, If-None-Exist')
        self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, POST, PUT, DELETE, PATCH, OPTIONS')
        self.send_header('Access-Control-Expose-Headers', 'Location, ETag, Last-Modified, Content-Location')

    def _read_body(self):
        te = (self.headers.get('Transfer-Encoding') or '').lower()
        if 'chunked' in te:
            chunks = []
            while True:
                line = self.rfile.readline().strip()
                size = int(line.split(b';')[0], 16) if line else 0
                if size == 0:
                    while True:
                        trailer = self.rfile.readline()
                        if trailer in (b'\r\n', b'\n', b''):
                            break
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            return b''.join(chunks)
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n > 0 else b''

    def _base(self):
        host = self.headers.get('Host') or ('localhost:%d' % self.server.server_address[1])
        return 'http://' + host

    def _prefer(self):
        out = {}
        for part in (self.headers.get('Prefer') or '').split(';'):
            for p in part.split(','):
                if '=' in p:
                    k, v = p.split('=', 1)
                    out[k.strip().lower()] = v.strip().strip('"').lower()
        return out

    def _parse_json_body(self, raw, required=True):
        if not raw:
            if required:
                raise FHIRError(400, 'Request body is required', 'required')
            return None
        ct = (self.headers.get('Content-Type') or '').lower()
        if 'xml' in ct:
            raise FHIRError(415, 'XML request bodies are not supported; send application/fhir+json',
                            'not-supported')
        try:
            return util.loads(raw)
        except (ValueError, UnicodeDecodeError) as e:
            raise FHIRError(400, 'Request body is not valid JSON: %s' % e, 'structure')

    def _handle(self, method):
        xml = False
        pretty = False
        resp = None
        try:
            raw = self._read_body()
            url = urlsplit(self.path)
            segs = [unquote(s) for s in url.path.split('/') if s]
            pairs = parse_qsl(url.query, keep_blank_values=True)
            pretty = any(k == '_pretty' and v == 'true' for k, v in pairs)
            xml = _wants_xml(pairs, self.headers.get('Accept'))
            if tuple(segs) not in PUBLIC_PATHS:
                auth = self.headers.get('Authorization')
                if not auth or not _BEARER.match(auth):
                    raise FHIRError(401, 'Missing or invalid Authorization header '
                                         '(expected "Authorization: Bearer <token>")', 'login',
                                    headers={'WWW-Authenticate': 'Bearer realm="fhir"'})
            with self.app.store.lock:
                resp = self._route(method, segs, pairs, raw)
                body = self._serialize(resp, xml, pretty)
        except FHIRError as e:
            resp = Response(e.status, e.outcome(), e.headers)
            body = self._serialize(resp, xml, pretty)
        except Exception as e:  # pragma: no cover - defensive
            traceback.print_exc(file=sys.stderr)
            resp = Response(500, util.operation_outcome('Internal server error: %s' % e, 'exception'))
            body = self._serialize(resp, False, pretty)
            xml = False
        self._send(method, resp, body, xml)

    def _serialize(self, resp, xml, pretty):
        if resp.body is None:
            return b''
        if xml:
            obj = util.loads(resp.body) if isinstance(resp.body, str) else resp.body
            return xmlfmt.to_xml(obj).encode('utf-8')
        if isinstance(resp.body, str):
            if pretty:
                return util.dumps(util.loads(resp.body), pretty=True).encode('utf-8')
            return resp.body.encode('utf-8')
        return util.dumps(resp.body, pretty=pretty).encode('utf-8')

    def _send(self, method, resp, body, xml):
        try:
            self.send_response(resp.status, _REASONS.get(resp.status))
            self._cors()
            if body or resp.status not in (204, 304):
                self.send_header('Content-Type', (XML_CT if xml else JSON_CT) + '; charset=utf-8')
            for k, v in resp.headers.items():
                self.send_header(k, v)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            if method != 'HEAD' and body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ------------------------------------------------------------ routing

    def _route(self, method, segs, pairs, raw):
        app = self.app
        base = self._base()
        prefer = self._prefer()
        lenient = prefer.get('handling') == 'lenient'
        ret = prefer.get('return', 'representation')
        n = len(segs)

        if method in ('GET', 'HEAD'):
            if n == 2 and not segs[1].startswith(('$', '_')) and segs[0] != '.well-known':
                inm = self.headers.get('If-None-Match')
                if inm and segs[0] in util.R4_RESOURCE_TYPES:
                    e = app.store.live(segs[0], segs[1])
                    if e is not None and inm.strip() in ('W/"%s"' % e.vid, '"%s"' % e.vid):
                        return Response(304, None, {'ETag': 'W/"%s"' % e.vid})
            if segs and segs[0] == '.well-known':
                raise FHIRError(404, 'Not found', 'not-found')
            return app.dispatch_get(segs, pairs, base, lenient)

        if method == 'POST':
            if n == 0:
                bundle = self._parse_json_body(raw)
                return app.bundle(bundle, base, ret)
            if n == 1 and segs[0] == '_search':
                form = self._form(raw)
                return app.system_search(pairs + form, base, lenient)
            app.check_type(segs[0])
            rtype = segs[0]
            if n == 2 and segs[1] == '_search':
                form = self._form(raw)
                return app.search(rtype, pairs + form, base, lenient)
            if (n == 2 and segs[1].startswith('$')) or (n == 3 and segs[2].startswith('$')):
                body = self._parse_json_body(raw, required=False)
                rid = segs[1] if n == 3 else None
                op = segs[-1]
                return app.operation(rtype, rid, op, pairs, body, base)
            if n == 1:
                res = self._parse_json_body(raw)
                e, created = app.create(rtype, res, base, self.headers.get('If-None-Exist'))
                return self._write_response(e, 201 if created else 200, base, ret)
            raise FHIRError(405, 'POST is not allowed on /%s' % '/'.join(segs), 'not-supported')

        if method == 'PUT':
            if n == 2 and segs[0] in util.R4_RESOURCE_TYPES:
                res = self._parse_json_body(raw)
                e, created = app.update(segs[0], segs[1], res, base, self.headers.get('If-Match'))
                return self._write_response(e, 201 if created else 200, base, ret)
            if n == 1:
                app.check_type(segs[0])
                if not pairs:
                    raise FHIRError(400, 'PUT on a resource type requires search criteria '
                                         '(conditional update) or an id', 'invalid')
                res = self._parse_json_body(raw)
                e, created = app.conditional_update(segs[0], urlencode(pairs), res, base)
                return self._write_response(e, 201 if created else 200, base, ret)
            if segs:
                app.check_type(segs[0])
            raise FHIRError(405, 'PUT is not allowed on /%s' % '/'.join(segs), 'not-supported')

        if method == 'DELETE':
            if n == 2:
                app.check_type(segs[0])
                app.delete(segs[0], segs[1])
                return Response(200, util.operation_outcome(
                    'Successfully deleted %s/%s' % (segs[0], segs[1]), 'informational', 'information'))
            if n == 1 and pairs:
                app.check_type(segs[0])
                count = app.conditional_delete(segs[0], urlencode(pairs), base)
                return Response(200, util.operation_outcome(
                    'Deleted %d resource(s)' % count, 'informational', 'information'))
            raise FHIRError(405, 'DELETE is not allowed on /%s' % '/'.join(segs), 'not-supported')

        if method == 'PATCH':
            ops = self._parse_json_body(raw)
            if n == 2:
                app.check_type(segs[0])
                e, _ = app.patch(segs[0], segs[1], ops, base, self.headers.get('If-Match'))
                return self._write_response(e, 200, base, ret)
            if n == 1 and pairs:
                app.check_type(segs[0])
                found = app.conditional_matches(segs[0], urlencode(pairs), base)
                if len(found) != 1:
                    raise FHIRError(412 if found else 404, 'Conditional patch matched %d resources'
                                    % len(found), 'multiple-matches' if found else 'not-found')
                e, _ = app.patch(segs[0], found[0].id, ops, base, self.headers.get('If-Match'))
                return self._write_response(e, 200, base, ret)
            raise FHIRError(405, 'PATCH is not allowed on /%s' % '/'.join(segs), 'not-supported')

        raise FHIRError(405, 'Method %s not allowed' % method, 'not-supported')

    def _form(self, raw):
        if not raw:
            return []
        ct = (self.headers.get('Content-Type') or '').lower()
        if 'json' in ct or 'xml' in ct:
            raise FHIRError(415, '_search via POST requires application/x-www-form-urlencoded', 'not-supported')
        return parse_qsl(raw.decode('utf-8'), keep_blank_values=True)

    def _write_response(self, e, status, base, ret):
        hdrs = self.app.entry_headers(e, base)
        if ret == 'minimal':
            return Response(status, None, hdrs)
        if ret == 'operationoutcome':
            return Response(status, util.operation_outcome(
                '%s %s/%s' % ('Created' if status == 201 else 'Updated', e.type, e.id),
                'informational', 'information'), hdrs)
        return Response(status, e.text, hdrs)


class _V6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def serve(port):
    Handler.app = App()
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.allow_reuse_address = True
    servers = [ThreadingHTTPServer(('127.0.0.1', port), Handler)]
    if socket.has_ipv6:
        try:
            _V6Server.daemon_threads = True
            _V6Server.allow_reuse_address = True
            servers.append(_V6Server(('::1', port), Handler))
        except OSError:
            pass
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    sys.stderr.write('US Core FHIR server listening on http://localhost:%d\n' % port)
    sys.stderr.flush()
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for s in servers:
            s.server_close()
