"""Minimal ValueSet $expand support: enumerated concepts and locally known code systems."""
import copy
import glob
import json
import os

from util import FHIRError, new_id, now_instant, norm_str

BUILTIN_CODESYSTEMS = {
    "http://terminology.hl7.org/CodeSystem/observation-category": [
        ("social-history", "Social History"), ("vital-signs", "Vital Signs"), ("imaging", "Imaging"),
        ("laboratory", "Laboratory"), ("procedure", "Procedure"), ("survey", "Survey"),
        ("exam", "Exam"), ("therapy", "Therapy"), ("activity", "Activity")],
    "http://terminology.hl7.org/CodeSystem/condition-category": [
        ("problem-list-item", "Problem List Item"), ("encounter-diagnosis", "Encounter Diagnosis")],
    "http://terminology.hl7.org/CodeSystem/condition-clinical": [
        ("active", "Active"), ("recurrence", "Recurrence"), ("relapse", "Relapse"),
        ("inactive", "Inactive"), ("remission", "Remission"), ("resolved", "Resolved")],
    "http://terminology.hl7.org/CodeSystem/condition-ver-status": [
        ("unconfirmed", "Unconfirmed"), ("provisional", "Provisional"), ("differential", "Differential"),
        ("confirmed", "Confirmed"), ("refuted", "Refuted"), ("entered-in-error", "Entered in Error")],
    "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical": [
        ("active", "Active"), ("inactive", "Inactive"), ("resolved", "Resolved")],
    "http://hl7.org/fhir/administrative-gender": [
        ("male", "Male"), ("female", "Female"), ("other", "Other"), ("unknown", "Unknown")],
    "http://hl7.org/fhir/observation-status": [
        ("registered", "Registered"), ("preliminary", "Preliminary"), ("final", "Final"),
        ("amended", "Amended"), ("corrected", "Corrected"), ("cancelled", "Cancelled"),
        ("entered-in-error", "Entered in Error"), ("unknown", "Unknown")],
    "http://hl7.org/fhir/narrative-status": [
        ("generated", "Generated"), ("extensions", "Extensions"), ("additional", "Additional"),
        ("empty", "Empty")],
}


class Terminology:
    def __init__(self, package_dir, store):
        self.store = store
        self.pkg_vs = {}
        self.pkg_cs = {}
        if os.path.isdir(package_dir):
            for f in glob.glob(os.path.join(package_dir, "ValueSet-*.json")):
                try:
                    vs = json.load(open(f, encoding="utf-8"))
                    self.pkg_vs[vs["url"]] = vs
                except Exception:
                    pass
            for f in glob.glob(os.path.join(package_dir, "CodeSystem-*.json")):
                try:
                    cs = json.load(open(f, encoding="utf-8"))
                    self.pkg_cs[cs["url"]] = cs
                except Exception:
                    pass

    def find_valueset(self, url):
        url0 = url.split("|")[0]
        for vs in self.store.all_of("ValueSet"):
            if vs.get("url") == url0:
                return vs
        return self.pkg_vs.get(url0)

    def _codesystem_concepts(self, system):
        cs = None
        for c in self.store.all_of("CodeSystem"):
            if c.get("url") == system:
                cs = c
                break
        if cs is None:
            cs = self.pkg_cs.get(system)
        if cs is not None and cs.get("content") in (None, "complete", "fragment") and cs.get("concept"):
            out = []

            def walk(concepts, ancestors):
                for c in concepts:
                    out.append((c.get("code"), c.get("display"), ancestors, c))
                    walk(c.get("concept") or [], ancestors + [c.get("code")])
            walk(cs["concept"], [])
            return out
        if system in BUILTIN_CODESYSTEMS:
            return [(c, d, [], {"code": c, "display": d}) for c, d in BUILTIN_CODESYSTEMS[system]]
        return None

    def _include(self, inc, depth):
        out = []
        if inc.get("valueSet"):
            sets = []
            for url in inc["valueSet"]:
                vs = self.find_valueset(url)
                if vs is None:
                    raise FHIRError(422, "Unable to resolve value set %s" % url, "not-found")
                sets.append({(c.get("system"), c.get("code")): c for c in self._expand_all(vs, depth + 1)})
            if not inc.get("system"):
                if not sets:
                    return []
                keys = set(sets[0])
                for s in sets[1:]:
                    keys &= set(s)
                return [sets[0][k] for k in sets[0] if k in keys]
        system = inc.get("system")
        if not system:
            return out
        if inc.get("concept"):
            known = {c[0]: c[1] for c in (self._codesystem_concepts(system) or [])}
            for c in inc["concept"]:
                item = {"system": system, "code": c.get("code")}
                if inc.get("version"):
                    item["version"] = inc["version"]
                disp = c.get("display") or known.get(c.get("code"))
                if disp:
                    item["display"] = disp
                out.append(item)
            return out
        concepts = self._codesystem_concepts(system)
        if concepts is None:
            raise FHIRError(422, "Unable to expand: code system %s is not available on this server" % system,
                            "too-costly")
        for code, display, ancestors, raw in concepts:
            ok = True
            for flt in inc.get("filter") or []:
                prop, op, val = flt.get("property"), flt.get("op"), flt.get("value")
                if prop == "concept" and op == "is-a":
                    ok = code == val or val in ancestors
                elif prop == "concept" and op == "descendent-of":
                    ok = val in ancestors
                elif prop == "concept" and op == "is-not-a":
                    ok = not (code == val or val in ancestors)
                elif op == "=":
                    props = {p.get("code"): next((v for k, v in p.items() if k.startswith("value")), None)
                             for p in raw.get("property") or []}
                    ok = str(props.get(prop)) == val
                elif prop == "concept" and op == "in":
                    ok = code in val.split(",")
                else:
                    raise FHIRError(422, "Unsupported filter %s %s" % (prop, op), "not-supported")
                if not ok:
                    break
            if ok:
                item = {"system": system, "code": code}
                if display:
                    item["display"] = display
                out.append(item)
        return out

    def _expand_all(self, vs, depth=0):
        if depth > 10:
            raise FHIRError(422, "Value set nesting too deep", "too-costly")
        if not vs.get("compose") and vs.get("expansion"):
            return list(vs["expansion"].get("contains") or [])
        compose = vs.get("compose") or {}
        result, seen = [], set()
        for inc in compose.get("include") or []:
            for c in self._include(inc, depth):
                k = (c.get("system"), c.get("code"))
                if k not in seen:
                    seen.add(k)
                    result.append(c)
        for exc in compose.get("exclude") or []:
            try:
                ex = set((c.get("system"), c.get("code")) for c in self._include(exc, depth))
            except FHIRError:
                ex = set()
            result = [c for c in result if (c.get("system"), c.get("code")) not in ex]
        return result

    def expand(self, vs, text_filter=None, offset=0, count=None):
        contains = self._expand_all(vs)
        if text_filter:
            f = norm_str(text_filter)
            contains = [c for c in contains
                        if f in norm_str(c.get("display") or "") or f in norm_str(c.get("code") or "")]
        total = len(contains)
        if offset:
            contains = contains[offset:]
        if count is not None:
            contains = contains[:count]
        out = copy.deepcopy(vs)
        out.pop("text", None)
        exp = {"identifier": "urn:uuid:" + new_id(), "timestamp": now_instant(), "total": total}
        if offset:
            exp["offset"] = offset
        params = []
        if text_filter:
            params.append({"name": "filter", "valueString": text_filter})
        if count is not None:
            params.append({"name": "count", "valueInteger": count})
        if offset:
            params.append({"name": "offset", "valueInteger": offset})
        if params:
            exp["parameter"] = params
        if contains:
            exp["contains"] = contains
        out["expansion"] = exp
        return out
