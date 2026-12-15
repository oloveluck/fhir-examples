import copy
import json
import os

import searchparams as SP

EXPECTATION = "http://hl7.org/fhir/StructureDefinition/capabilitystatement-expectation"
US_CORE_CS = "http://hl7.org/fhir/us/core/CapabilityStatement/us-core-server"
ALL_INTERACTIONS = ["create", "search-type", "read", "vread", "update", "patch", "delete",
                    "history-instance", "history-type"]

# resource types we list in addition to those of the US Core server statement
EXTRA_TYPES = ["Binary", "Bundle", "CodeSystem", "Composition", "List", "Group", "FamilyMemberHistory",
               "Consent", "Task", "MedicationStatement"]


def _strip_expectations(node):
    if isinstance(node, dict):
        if "extension" in node:
            node["extension"] = [e for e in node["extension"] if e.get("url") != EXPECTATION]
            if not node["extension"]:
                del node["extension"]
        for k in list(node.keys()):
            if k.startswith("_") and k[1:] in node:
                v = node[k]
                _strip_expectations(v)
                if not v or (isinstance(v, list) and all(not x for x in v)):
                    del node[k]
            else:
                _strip_expectations(node[k])
    elif isinstance(node, list):
        for x in node:
            _strip_expectations(x)


def _sp_definition(rtype, code, existing):
    if code in existing:
        return existing[code]
    if code.startswith("_"):
        return "http://hl7.org/fhir/SearchParameter/Resource-%s" % code[1:]
    return "http://hl7.org/fhir/SearchParameter/%s-%s" % (rtype, code)


def build_capability_statement(package_dir, base, software_version, now):
    path = os.path.join(package_dir, "CapabilityStatement-us-core-server.json")
    try:
        src = json.load(open(path, encoding="utf-8"))
    except Exception:
        src = {"rest": [{"mode": "server", "resource": []}]}
    cs = copy.deepcopy(src)
    for k in ("text", "url", "version", "name", "title", "contact", "copyright", "jurisdiction", "_format",
              "_patchFormat", "_implementationGuide", "extension", "description", "publisher"):
        cs.pop(k, None)
    rest = cs["rest"][0]
    _strip_expectations(rest)
    out = {
        "resourceType": "CapabilityStatement",
        "id": "us-core-server-instance",
        "url": base + "/metadata",
        "version": software_version,
        "name": "USCoreFHIRServer",
        "title": "US Core FHIR Server",
        "status": "active",
        "experimental": False,
        "date": now,
        "publisher": "US Core FHIR Server",
        "description": "FHIR R4 server implementing the US Core Server CapabilityStatement (US Core 8.0.0).",
        "kind": "instance",
        "instantiates": [US_CORE_CS + "|8.0.0"],
        "software": {"name": "US Core FHIR Server (Python)", "version": software_version},
        "implementation": {"description": "US Core FHIR Server", "url": base},
        "fhirVersion": "4.0.1",
        "format": ["json", "application/fhir+json", "xml", "application/fhir+xml"],
        "patchFormat": ["application/json-patch+json"],
        "implementationGuide": ["http://hl7.org/fhir/us/core/ImplementationGuide/hl7.fhir.us.core|8.0.0"]
                               + [g for g in src.get("implementationGuide", [])],
    }
    rest["mode"] = "server"
    rest["documentation"] = ("US Core Server. All requests must carry an 'Authorization: Bearer <token>' "
                             "header; requests without one are rejected with HTTP 401.")
    rest["security"] = {
        "extension": [{
            "url": "http://fhir-registry.smarthealthit.org/StructureDefinition/oauth-uris",
            "extension": [
                {"url": "authorize", "valueUri": base + "/auth/authorize"},
                {"url": "token", "valueUri": base + "/auth/token"},
            ],
        }],
        "cors": True,
        "service": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/restful-security-service",
                                 "code": "SMART-on-FHIR"}],
                     "text": "OAuth2 using SMART-on-FHIR profile (see http://docs.smarthealthit.org)"}],
        "description": "Bearer token authorization; unauthorized requests are rejected with HTTP 401.",
    }
    resources = rest.get("resource", [])
    listed = set()
    for r in resources:
        rtype = r["type"]
        listed.add(rtype)
        existing = {sp["name"]: sp.get("definition") for sp in r.get("searchParam", [])}
        docs = {sp["name"]: sp.get("documentation") for sp in r.get("searchParam", [])}
        types = {sp["name"]: sp.get("type") for sp in r.get("searchParam", [])}
        if rtype != "ValueSet" or True:
            r["interaction"] = [{"code": c} for c in ALL_INTERACTIONS]
        r["versioning"] = "versioned"
        r["readHistory"] = True
        r["updateCreate"] = True
        r["conditionalCreate"] = True
        r["conditionalRead"] = "not-match"
        r["conditionalUpdate"] = True
        r["conditionalDelete"] = "single"
        r["referencePolicy"] = ["literal", "logical"]
        sps = []
        seen = set()
        for code, sp in SP.params_for(rtype).items():
            entry = {"name": code, "definition": _sp_definition(rtype, code, existing),
                     "type": types.get(code) or sp.type}
            if docs.get(code):
                entry["documentation"] = docs[code]
            sps.append(entry)
            seen.add(code)
        for code, d in existing.items():
            if code not in seen:
                sps.append({"name": code, "definition": d, "type": types.get(code)})
        r["searchParam"] = sps
        if rtype == "ValueSet":
            r["operation"] = [{"name": "expand",
                               "definition": "http://hl7.org/fhir/OperationDefinition/ValueSet-expand"}]
        if not r.get("searchRevInclude"):
            r["searchRevInclude"] = ["Provenance:target"]
        includes = [("%s:%s" % (rtype, code)) for code, sp in SP.params_for(rtype).items()
                    if sp.type == "reference"]
        r["searchInclude"] = list(dict.fromkeys((r.get("searchInclude") or []) + includes))
    for rtype in EXTRA_TYPES:
        if rtype in listed:
            continue
        resources.append({
            "type": rtype,
            "profile": "http://hl7.org/fhir/StructureDefinition/" + rtype,
            "interaction": [{"code": c} for c in ALL_INTERACTIONS],
            "versioning": "versioned", "readHistory": True, "updateCreate": True,
            "conditionalCreate": True, "conditionalUpdate": True, "conditionalDelete": "single",
            "searchParam": [{"name": code, "definition": _sp_definition(rtype, code, {}), "type": sp.type}
                            for code, sp in SP.params_for(rtype).items()],
        })
    rest["resource"] = resources
    rest["interaction"] = [{"code": c} for c in ("transaction", "batch", "search-system", "history-system")]
    rest["searchParam"] = [{"name": c, "definition": _sp_definition("Resource", c, {}), "type": sp.type}
                           for c, sp in SP.params_for("Resource").items()]
    out["rest"] = [rest]
    return out


def smart_configuration(base):
    return {
        "issuer": base,
        "authorization_endpoint": base + "/auth/authorize",
        "token_endpoint": base + "/auth/token",
        "token_endpoint_auth_methods_supported": ["client_secret_basic", "private_key_jwt"],
        "grant_types_supported": ["authorization_code", "client_credentials"],
        "scopes_supported": ["openid", "fhirUser", "launch", "launch/patient", "offline_access",
                             "patient/*.rs", "user/*.rs", "system/*.rs"],
        "response_types_supported": ["code"],
        "capabilities": ["launch-ehr", "launch-standalone", "client-public", "client-confidential-symmetric",
                         "client-confidential-asymmetric", "context-ehr-patient", "context-standalone-patient",
                         "permission-patient", "permission-user", "permission-v2", "sso-openid-connect"],
        "code_challenge_methods_supported": ["S256"],
    }
