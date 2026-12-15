import re
import uuid
import calendar
import unicodedata
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
DT_MIN = datetime(1, 1, 1, tzinfo=UTC)
DT_MAX = datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)

RESOURCE_TYPES = set("""Account ActivityDefinition AdverseEvent AllergyIntolerance Appointment
AppointmentResponse AuditEvent Basic Binary BiologicallyDerivedProduct BodyStructure Bundle
CapabilityStatement CarePlan CareTeam CatalogEntry ChargeItem ChargeItemDefinition Claim
ClaimResponse ClinicalImpression CodeSystem Communication CommunicationRequest
CompartmentDefinition Composition ConceptMap Condition Consent Contract Coverage
CoverageEligibilityRequest CoverageEligibilityResponse DetectedIssue Device DeviceDefinition
DeviceMetric DeviceRequest DeviceUseStatement DiagnosticReport DocumentManifest
DocumentReference EffectEvidenceSynthesis Encounter Endpoint EnrollmentRequest
EnrollmentResponse EpisodeOfCare EventDefinition Evidence EvidenceVariable ExampleScenario
ExplanationOfBenefit FamilyMemberHistory Flag Goal GraphDefinition Group GuidanceResponse
HealthcareService ImagingStudy Immunization ImmunizationEvaluation ImmunizationRecommendation
ImplementationGuide InsurancePlan Invoice Library Linkage List Location Measure MeasureReport
Media Medication MedicationAdministration MedicationDispense MedicationKnowledge
MedicationRequest MedicationStatement MedicinalProduct MedicinalProductAuthorization
MedicinalProductContraindication MedicinalProductIndication MedicinalProductIngredient
MedicinalProductInteraction MedicinalProductManufactured MedicinalProductPackaged
MedicinalProductPharmaceutical MedicinalProductUndesirableEffect MessageDefinition
MessageHeader MolecularSequence NamingSystem NutritionOrder Observation ObservationDefinition
OperationDefinition OperationOutcome Organization OrganizationAffiliation Parameters Patient
PaymentNotice PaymentReconciliation Person PlanDefinition Practitioner PractitionerRole
Procedure Provenance Questionnaire QuestionnaireResponse RelatedPerson RequestGroup
ResearchDefinition ResearchElementDefinition ResearchStudy ResearchSubject RiskAssessment
RiskEvidenceSynthesis Schedule SearchParameter ServiceRequest Slot Specimen SpecimenDefinition
StructureDefinition StructureMap Subscription Substance SubstanceNucleicAcid SubstancePolymer
SubstanceProtein SubstanceReferenceInformation SubstanceSourceMaterial
SubstanceSpecification SupplyDelivery SupplyRequest Task TerminologyCapabilities TestReport
TestScript ValueSet VerificationResult VisionPrescription""".split())

ID_RE = re.compile(r"^[A-Za-z0-9\-\.]{1,64}$")


class FHIRError(Exception):
    def __init__(self, status, diagnostics, code="processing", severity="error", headers=None):
        super().__init__(diagnostics)
        self.status = status
        self.diagnostics = diagnostics
        self.code = code
        self.severity = severity
        self.headers = headers or {}

    def outcome(self):
        return operation_outcome(self.diagnostics, self.code, self.severity)


def operation_outcome(diagnostics, code="processing", severity="error"):
    return {
        "resourceType": "OperationOutcome",
        "issue": [{"severity": severity, "code": code, "diagnostics": diagnostics}],
    }


def new_id():
    return str(uuid.uuid4())


def now_instant():
    n = datetime.now(UTC)
    return n.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (n.microsecond // 1000)


def http_date(instant):
    r = parse_date_range(instant)
    if not r:
        return None
    t = r[0]
    return t.strftime("%a, %d %b %Y %H:%M:%S GMT")


# ---------------------------------------------------------------- references

_REF_TAIL = re.compile(r"(?:^|/)([A-Z][A-Za-z]+)/([A-Za-z0-9\-\.]{1,64})(?:/_history/[A-Za-z0-9\-\.]+)?/?$")


def norm_ref(ref):
    """Normalise a literal reference to 'Type/id' when possible."""
    if not isinstance(ref, str) or not ref or ref.startswith("#"):
        return None
    if ref.startswith("urn:"):
        return ref
    m = _REF_TAIL.search(ref)
    if m and m.group(1) in RESOURCE_TYPES:
        return "%s/%s" % (m.group(1), m.group(2))
    return ref



def collect_refs(node, out):
    """Collect normalised literal references found anywhere in a resource."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "reference" and isinstance(v, str):
                r = norm_ref(v)
                if r:
                    out.add(r)
            elif isinstance(v, (dict, list)):
                collect_refs(v, out)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, (dict, list)):
                collect_refs(v, out)
    return out


# ---------------------------------------------------------------- dates

DATE_RE = re.compile(
    r"^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?"
    r"\s*(Z|[+\-]\d{2}(?::?\d{2})?)?)?)?)?$"
)


def parse_date_range(s):
    """Return (low, high) aware UTC datetimes, high exclusive; None if unparseable."""
    if not isinstance(s, str):
        return None
    s = s.strip()
    # a '+' in a query string may have been decoded to a space
    s = re.sub(r"(T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?) (\d{2}(?::?\d{2})?)$", r"\1+\2", s)
    m = DATE_RE.match(s)
    if not m:
        return None
    y, mo, d, hh, mi, ss, frac, tz = m.groups()
    try:
        y = int(y)
        if mo is None:
            low = datetime(y, 1, 1, tzinfo=UTC)
            high = datetime(y + 1, 1, 1, tzinfo=UTC) if y < 9999 else DT_MAX
            return low, high
        mo = int(mo)
        if d is None:
            low = datetime(y, mo, 1, tzinfo=UTC)
            last = calendar.monthrange(y, mo)[1]
            high = low + timedelta(days=last)
            return low, high
        d = int(d)
        if hh is None:
            low = datetime(y, mo, d, tzinfo=UTC)
            return low, low + timedelta(days=1)
        tzinfo = UTC
        if tz and tz != "Z":
            sign = -1 if tz[0] == "-" else 1
            body = tz[1:].replace(":", "")
            th = int(body[:2])
            tm = int(body[2:4]) if len(body) >= 4 else 0
            tzinfo = timezone(sign * timedelta(hours=th, minutes=tm))
        micro = 0
        if frac:
            micro = int((frac + "000000")[:6])
        low = datetime(y, mo, d, int(hh), int(mi), int(ss or 0), micro, tzinfo=tzinfo).astimezone(UTC)
        if ss is None:
            step = timedelta(minutes=1)
        elif not frac:
            step = timedelta(seconds=1)
        else:
            step = timedelta(microseconds=max(1, 10 ** max(0, 6 - len(frac))))
        return low, low + step
    except (ValueError, OverflowError):
        return None


def value_date_ranges(v):
    """Ranges for a resource element: date/dateTime/instant string, Period, Timing."""
    if isinstance(v, str):
        r = parse_date_range(v)
        return [r] if r else []
    if isinstance(v, dict):
        if "start" in v or "end" in v:
            lo = parse_date_range(v.get("start")) if v.get("start") else None
            hi = parse_date_range(v.get("end")) if v.get("end") else None
            if lo is None and hi is None:
                return []
            return [(lo[0] if lo else DT_MIN, hi[1] if hi else DT_MAX)]
        if "event" in v:
            out = []
            for e in v.get("event") or []:
                r = parse_date_range(e)
                if r:
                    out.append(r)
            return out
    return []


# ---------------------------------------------------------------- path evaluation

_SEG_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\[x\])?(?:\(([^=]+)=(.*)\))?$")
_path_cache = {}


def _split_path(expr):
    segs, depth, cur = [], 0, ""
    for ch in expr:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "." and depth == 0:
            segs.append(cur)
            cur = ""
        else:
            cur += ch
    segs.append(cur)
    return segs


def _compile(expr):
    c = _path_cache.get(expr)
    if c is None:
        c = []
        for alt in expr.split("|") if "(" not in expr else _split_union(expr):
            segs = []
            for s in _split_path(alt):
                m = _SEG_RE.match(s)
                if not m:
                    raise ValueError("bad path segment %r" % s)
                segs.append((m.group(1), bool(m.group(2)), m.group(3), m.group(4)))
            c.append(segs)
        _path_cache[expr] = c
    return c


def _split_union(expr):
    out, depth, cur = [], 0, ""
    for ch in expr:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "|" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def evaluate(resource, expr):
    out = []
    for segs in _compile(expr):
        cur = [resource]
        for name, choice, fk, fv in segs:
            nxt = []
            for node in cur:
                if not isinstance(node, dict):
                    continue
                if choice:
                    for k, val in node.items():
                        if k.startswith(name) and len(k) > len(name) and k[len(name)].isupper():
                            _extend(nxt, val)
                else:
                    if name in node:
                        _extend(nxt, node[name])
            if fk is not None:
                nxt = [n for n in nxt if isinstance(n, dict) and str(n.get(fk)) == fv]
            cur = nxt
            if not cur:
                break
        out.extend(cur)
    return out


def _extend(lst, val):
    if isinstance(val, list):
        lst.extend(x for x in val if x is not None)
    elif val is not None:
        lst.append(val)


# ---------------------------------------------------------------- strings

def norm_str(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return s.casefold()


def string_values(v):
    """All searchable strings within an element (HumanName, Address, string, ...)."""
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        out = []
        if "family" in v or "given" in v or ("text" in v and ("prefix" in v or "suffix" in v)):
            for k in ("family", "text"):
                if isinstance(v.get(k), str):
                    out.append(v[k])
            for k in ("given", "prefix", "suffix"):
                out.extend(x for x in v.get(k) or [] if isinstance(x, str))
            full = " ".join([x for x in (v.get("given") or []) if isinstance(x, str)] +
                            ([v["family"]] if isinstance(v.get("family"), str) else []))
            if full:
                out.append(full)
            return out
        if any(k in v for k in ("line", "city", "state", "postalCode", "country", "district")):
            for k in ("city", "district", "state", "postalCode", "country", "text"):
                if isinstance(v.get(k), str):
                    out.append(v[k])
            out.extend(x for x in v.get("line") or [] if isinstance(x, str))
            return out
        for k, x in v.items():
            if k in ("extension", "id", "use", "system", "url"):
                continue
            if isinstance(x, list):
                for y in x:
                    out.extend(string_values(y))
            else:
                out.extend(string_values(x))
        return out
    return []


# ---------------------------------------------------------------- tokens

def token_values(v):
    """Return list of (system, code, display_texts) for an element."""
    if isinstance(v, bool):
        return [(None, "true" if v else "false", [])]
    if isinstance(v, (str, int, float)):
        return [(None, str(v), [])]
    if isinstance(v, dict):
        if "coding" in v or ("text" in v and "code" not in v and "value" not in v):
            out = []
            texts = [v["text"]] if isinstance(v.get("text"), str) else []
            for c in v.get("coding") or []:
                if isinstance(c, dict):
                    out.append((c.get("system"), c.get("code"),
                                texts + ([c["display"]] if isinstance(c.get("display"), str) else [])))
            if not out and texts:
                out.append((None, None, texts))
            return out
        if "code" in v:
            return [(v.get("system"), v.get("code"),
                     [v["display"]] if isinstance(v.get("display"), str) else [])]
        if "value" in v:
            texts = []
            t = v.get("type")
            if isinstance(t, dict) and isinstance(t.get("text"), str):
                texts.append(t["text"])
            return [(v.get("system"), None if v.get("value") is None else str(v.get("value")), texts)]
    return []


def split_unescaped(s, sep):
    out, cur, i = [], "", 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            cur += s[i:i + 2]
            i += 2
            continue
        if ch == sep:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


def unescape(s):
    return re.sub(r"\\([\\,|$])", r"\1", s)
