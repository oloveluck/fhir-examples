# Pass-through to HL7's validator service that sets validationContext.txServer = null
# (no terminology server: this sandbox cannot reach tx.fhir.org). Nothing else is changed.
import json, sys, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
UP = sys.argv[2]
class H(BaseHTTPRequestHandler):
    def _go(self, body=None):
        if body is not None and self.path.rstrip('/').endswith('/validate'):
            try:
                j = json.loads(body)
                for k in ('validationContext', 'cliContext'):
                    if isinstance(j.get(k), dict): j[k]['txServer'] = None
                body = json.dumps(j).encode()
            except Exception: pass
        req = urllib.request.Request(UP + self.path, data=body, method=self.command,
                                     headers={k: v for k, v in self.headers.items() if k.lower() not in ('host', 'content-length')})
        try: r = urllib.request.urlopen(req, timeout=1800); code, data, hdrs = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e: code, data, hdrs = e.code, e.read(), e.headers
        self.send_response(code)
        for k, v in hdrs.items():
            if k.lower() not in ('transfer-encoding', 'content-length', 'connection'): self.send_header(k, v)
        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self): self._go()
    def do_POST(self): self._go(self.rfile.read(int(self.headers.get('Content-Length', 0))))
    def log_message(self, *a): pass
ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
