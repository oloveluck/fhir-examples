#!/usr/bin/env python3
# ./serve PORT : arm P of experiment J. A FHIR write gate around pyfhircheck (PyPI), its native
# backend: PUT /<Type>/<id> is accepted when the library's report on the resource holds no
# error. The guide's package, its dependencies and FHIR R4's core are given as local packages;
# terminology is checked against them only. Nothing here decides a verdict but `report.errors`.
import json, os, sys, tempfile
sys.path.insert(0, "@LIBRARY@")
from http.server import BaseHTTPRequestHandler, HTTPServer
from pyfhircheck import Validator
from pyfhircheck.config import ValidatorConfig

scratch = tempfile.mkdtemp()
config = ValidatorConfig.load_dict({"fhirVersion": "4.0.1", "backend": "native", "localPackagePaths": @PACKAGES@,
                                    "packageCacheDir": os.path.join(scratch, "cache"),
                                    "evidenceOutputDir": os.path.join(scratch, "evidence"), "terminology": {"mode": "local"}})
validator = Validator(config)

class Gate(BaseHTTPRequestHandler):
    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", "application/fhir+json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        self.answer(200, {"resourceType": "CapabilityStatement", "status": "active", "kind": "instance", "fhirVersion": "4.0.1", "format": ["json"]})
    def do_PUT(self):
        resource = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        report = validator.validate_resource(resource, input_source="request")
        errors = list(report.errors)
        if errors:
            self.answer(422, {"resourceType": "OperationOutcome",
                              "issue": [{"severity": "error", "code": "invalid", "diagnostics": f"{e.code} {e.path}: {e.message}"} for e in errors]})
        else:
            self.answer(200, resource)
    def log_message(self, *a):
        pass

HTTPServer(("127.0.0.1", int(sys.argv[1])), Gate).serve_forever()
