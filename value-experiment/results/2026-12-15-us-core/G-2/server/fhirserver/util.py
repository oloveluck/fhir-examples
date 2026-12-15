import calendar
import datetime
import json
import re
import time
import unicodedata
import uuid
from decimal import Decimal


class FHIRError(Exception):
    """An error that maps to an HTTP status and an OperationOutcome."""

    def __init__(self, status, message, code='processing', severity='error', headers=None):
        Exception.__init__(self, message)
        self.status = status
        self.message = message
        self.code = code
        self.severity = severity
        self.headers = headers or {}

    def outcome(self):
        return operation_outcome(self.message, self.code, self.severity)


def operation_outcome(message, code='processing', severity='error'):
    return {
        'resourceType': 'OperationOutcome',
        'issue': [{'severity': severity, 'code': code, 'diagnostics': message}],
    }


# ---------------------------------------------------------------- JSON

_DEC_MARK = '\x00D'
_DEC_RE = re.compile(r'"\\u0000D([^"]*)"')


def _default(o):
    if isinstance(o, Decimal):
        return _DEC_MARK + str(o)
    raise TypeError('not serializable: %r' % type(o))


def dumps(obj, pretty=False):
    """Serialize to JSON, writing Decimals exactly as parsed (1.50 stays 1.50)."""
    if pretty:
        s = json.dumps(obj, default=_default, ensure_ascii=False, indent=2)
    else:
        s = json.dumps(obj, default=_default, ensure_ascii=False, separators=(',', ':'))
    if '\\u0000D' in s:
        s = _DEC_RE.sub(lambda m: m.group(1), s)
    return s


def _reject_constant(name):
    raise ValueError('invalid JSON constant %s' % name)


def loads(data):
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data).decode('utf-8-sig')
    elif data.startswith('﻿'):
        data = data[1:]
    return json.loads(data, parse_float=Decimal, parse_constant=_reject_constant)


# ---------------------------------------------------------------- ids/time

ID_RE = re.compile(r'^[A-Za-z0-9\-\.]{1,64}$')


def new_id():
    return str(uuid.uuid4())


_last_ts = [0.0]


def now_instant():
    """Current time as a FHIR instant (strictly increasing, ms precision)."""
    t = time.time()
    if t <= _last_ts[0]:
        t = _last_ts[0] + 0.001
    _last_ts[0] = t
    dt = datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
    return dt.strftime('%Y-%m-%dT%H:%M:%S.') + '%03d' % (dt.microsecond // 1000) + '+00:00'


def http_date(instant):
    lo, _ = date_range(instant)
    return time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(lo))


# ---------------------------------------------------------------- dates

_DATE_RE = re.compile(
    r'^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?'
    r'(Z|[+-]\d{2}:?\d{2})?)?)?)?$')


def date_range(s):
    """Parse a FHIR date/dateTime/instant into a half-open [lo, hi) range of
    epoch seconds, based on the precision of the value. Raises ValueError."""
    m = _DATE_RE.match(s.strip())
    if not m:
        raise ValueError('invalid date: %r' % s)
    y, mo, d, hh, mi, ss, frac, tz = m.groups()
    y = int(y)
    if mo is None:
        lo = calendar.timegm((y, 1, 1, 0, 0, 0))
        hi = calendar.timegm((y + 1, 1, 1, 0, 0, 0))
        return float(lo), float(hi)
    mo = int(mo)
    if not 1 <= mo <= 12:
        raise ValueError('invalid month: %r' % s)
    if d is None:
        lo = calendar.timegm((y, mo, 1, 0, 0, 0))
        ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
        hi = calendar.timegm((ny, nm, 1, 0, 0, 0))
        return float(lo), float(hi)
    d = int(d)
    if not 1 <= d <= calendar.monthrange(y, mo)[1]:
        raise ValueError('invalid day: %r' % s)
    if hh is None:
        lo = calendar.timegm((y, mo, d, 0, 0, 0))
        return float(lo), float(lo + 86400)
    hh, mi = int(hh), int(mi)
    if hh > 24 or mi > 59:
        raise ValueError('invalid time: %r' % s)
    sec = int(ss) if ss is not None else 0
    if sec > 60:
        raise ValueError('invalid seconds: %r' % s)
    base = calendar.timegm((y, mo, d, hh, mi, 0)) + sec
    if ss is None:
        width = 60.0
    elif frac:
        base += float(frac)
        width = 10.0 ** -(len(frac) - 1)
    else:
        width = 1.0
    off = 0
    if tz and tz != 'Z':
        sign = -1 if tz[0] == '-' else 1
        t = tz[1:].replace(':', '')
        off = sign * (int(t[:2]) * 3600 + int(t[2:]) * 60)
    lo = base - off
    return float(lo), float(lo + width)


def is_valid_date(s):
    try:
        date_range(s)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- strings

def normalize(s):
    """Case- and accent-insensitive normal form used for string search."""
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(s.casefold().split())


R4_RESOURCE_TYPES = set('''
Account ActivityDefinition AdverseEvent AllergyIntolerance Appointment AppointmentResponse
AuditEvent Basic Binary BiologicallyDerivedProduct BodyStructure Bundle CapabilityStatement
CarePlan CareTeam CatalogEntry ChargeItem ChargeItemDefinition Claim ClaimResponse
ClinicalImpression CodeSystem Communication CommunicationRequest CompartmentDefinition
Composition ConceptMap Condition Consent Contract Coverage CoverageEligibilityRequest
CoverageEligibilityResponse DetectedIssue Device DeviceDefinition DeviceMetric DeviceRequest
DeviceUseStatement DiagnosticReport DocumentManifest DocumentReference EffectEvidenceSynthesis
Encounter Endpoint EnrollmentRequest EnrollmentResponse EpisodeOfCare EventDefinition Evidence
EvidenceVariable ExampleScenario ExplanationOfBenefit FamilyMemberHistory Flag Goal
GraphDefinition Group GuidanceResponse HealthcareService ImagingStudy Immunization
ImmunizationEvaluation ImmunizationRecommendation ImplementationGuide InsurancePlan Invoice
Library Linkage List Location Measure MeasureReport Media Medication MedicationAdministration
MedicationDispense MedicationKnowledge MedicationRequest MedicationStatement MedicinalProduct
MedicinalProductAuthorization MedicinalProductContraindication MedicinalProductIndication
MedicinalProductIngredient MedicinalProductInteraction MedicinalProductManufactured
MedicinalProductPackaged MedicinalProductPharmaceutical MedicinalProductUndesirableEffect
MessageDefinition MessageHeader MolecularSequence NamingSystem NutritionOrder Observation
ObservationDefinition OperationDefinition OperationOutcome Organization OrganizationAffiliation
Parameters Patient PaymentNotice PaymentReconciliation Person PlanDefinition Practitioner
PractitionerRole Procedure Provenance Questionnaire QuestionnaireResponse RelatedPerson
RequestGroup ResearchDefinition ResearchElementDefinition ResearchStudy ResearchSubject
RiskAssessment RiskEvidenceSynthesis Schedule SearchParameter ServiceRequest Slot Specimen
SpecimenDefinition StructureDefinition StructureMap Subscription Substance
SubstanceNucleicAcid SubstancePolymer SubstanceProtein SubstanceReferenceInformation
SubstanceSourceMaterial SubstanceSpecification SupplyDelivery SupplyRequest Task
TerminologyCapabilities TestReport TestScript ValueSet VerificationResult VisionPrescription
'''.split())
