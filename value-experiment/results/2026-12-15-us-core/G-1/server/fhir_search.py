"""Search parameter registry, value extraction and matching for the FHIR R4 server.

Everything here is pure Python (standard library only).
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

UTC = timezone.utc
DT_MIN = datetime(1, 1, 1, tzinfo=UTC)
DT_MAX = datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)

RESOURCE_TYPES = set("""
Account ActivityDefinition AdverseEvent AllergyIntolerance Appointment AppointmentResponse AuditEvent Basic
Binary BiologicallyDerivedProduct BodyStructure Bundle CapabilityStatement CarePlan CareTeam CatalogEntry
ChargeItem ChargeItemDefinition Claim ClaimResponse ClinicalImpression CodeSystem Communication
CommunicationRequest CompartmentDefinition Composition ConceptMap Condition Consent Contract Coverage
CoverageEligibilityRequest CoverageEligibilityResponse DetectedIssue Device DeviceDefinition DeviceMetric
DeviceRequest DeviceUseStatement DiagnosticReport DocumentManifest DocumentReference EffectEvidenceSynthesis
Encounter Endpoint EnrollmentRequest EnrollmentResponse EpisodeOfCare EventDefinition Evidence
EvidenceVariable ExampleScenario ExplanationOfBenefit FamilyMemberHistory Flag Goal GraphDefinition Group
GuidanceResponse HealthcareService ImagingStudy Immunization ImmunizationEvaluation ImmunizationRecommendation
ImplementationGuide InsurancePlan Invoice Library Linkage List Location Measure MeasureReport Media Medication
MedicationAdministration MedicationDispense MedicationKnowledge MedicationRequest MedicationStatement
MolecularSequence NamingSystem NutritionOrder Observation ObservationDefinition OperationDefinition
OperationOutcome Organization OrganizationAffiliation Parameters Patient PaymentNotice PaymentReconciliation
Person PlanDefinition Practitioner PractitionerRole Procedure Provenance Questionnaire QuestionnaireResponse
RelatedPerson RequestGroup ResearchDefinition ResearchElementDefinition ResearchStudy ResearchSubject
RiskAssessment RiskEvidenceSynthesis Schedule SearchParameter ServiceRequest Slot Specimen SpecimenDefinition
StructureDefinition StructureMap Subscription Substance SubstanceNucleicAcid SubstancePolymer SubstanceProtein
SubstanceReferenceInformation SubstanceSourceMaterial SubstanceSpecification SupplyDelivery SupplyRequest Task
TerminologyCapabilities TestReport TestScript ValueSet VerificationResult VisionPrescription
""".split())


class SearchError(Exception):
    def __init__(self, msg, status=400, code='invalid'):
        super().__init__(msg)
        self.msg = msg
        self.status = status
        self.code = code


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------
DATE_RE = re.compile(
    r'^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?)?)?$')


def _safe_add(dt, delta):
    try:
        return dt + delta
    except OverflowError:
        return DT_MAX


def parse_date(s):
    """Parse a FHIR date/dateTime/instant into a half-open [low, high) UTC interval."""
    if not isinstance(s, str):
        return None
    m = DATE_RE.match(s.strip())
    if not m:
        return None
    y, mo, d, hh, mi, ss, frac, tz = m.groups()
    try:
        y = int(y)
        if mo is None:
            lo = datetime(y, 1, 1, tzinfo=UTC)
            hi = datetime(y + 1, 1, 1, tzinfo=UTC) if y < 9999 else DT_MAX
        elif d is None:
            mo = int(mo)
            lo = datetime(y, mo, 1, tzinfo=UTC)
            if mo == 12:
                hi = datetime(y + 1, 1, 1, tzinfo=UTC) if y < 9999 else DT_MAX
            else:
                hi = datetime(y, mo + 1, 1, tzinfo=UTC)
        elif hh is None:
            lo = datetime(y, int(mo), int(d), tzinfo=UTC)
            hi = _safe_add(lo, timedelta(days=1))
        else:
            tzinfo = UTC
            if tz and tz != 'Z':
                sign = 1 if tz[0] == '+' else -1
                tzinfo = timezone(sign * timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6])))
            if ss is None:
                sec, us, step = 0, 0, timedelta(minutes=1)
            else:
                sec, us, step = int(ss), 0, timedelta(seconds=1)
                if frac:
                    digits = frac[1:]
                    us = int((digits + '000000')[:6])
                    step = timedelta(microseconds=10 ** (6 - min(len(digits), 6)))
            if int(hh) == 24:
                lo = datetime(y, int(mo), int(d), 0, int(mi), sec, us, tzinfo=tzinfo) + timedelta(days=1)
            else:
                lo = datetime(y, int(mo), int(d), int(hh), int(mi), sec, us, tzinfo=tzinfo)
            lo = lo.astimezone(UTC)
            hi = _safe_add(lo, step)
    except (ValueError, OverflowError):
        return None
    return (lo, hi)


def date_match(prefix, sv, rv):
    """sv = search interval, rv = resource interval (both half-open)."""
    slo, shi = sv
    rlo, rhi = rv
    if prefix == 'eq':
        return slo <= rlo and rhi <= shi
    if prefix == 'ne':
        return not (slo <= rlo and rhi <= shi)
    if prefix == 'gt':
        return rhi > shi
    if prefix == 'lt':
        return rlo < slo
    if prefix == 'ge':
        return rhi > slo
    if prefix == 'le':
        return rlo < shi
    if prefix == 'sa':
        return rlo >= shi
    if prefix == 'eb':
        return rhi <= slo
    if prefix == 'ap':
        span = max((shi - slo) * 0.1, timedelta(days=1))
        return rlo < _safe_add(shi, span) and rhi > (slo - span if slo > DT_MIN + span else DT_MIN)
    return False


# ---------------------------------------------------------------------------
# String normalisation / escaping
# ---------------------------------------------------------------------------
def norm(s):
    s = unicodedata.normalize('NFKD', str(s))
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return ' '.join(s.lower().split())


def split_esc(s, sep):
    parts, cur, i = [], [], 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        if c == sep:
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append(''.join(cur))
    return parts


def unesc(s):
    return re.sub(r'\\(.)', r'\1', s)


# ---------------------------------------------------------------------------
# Path evaluation
# ---------------------------------------------------------------------------
EXT_ALIASES = {
    'race': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-race',
    'ethnicity': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-ethnicity',
    'assertedDate': 'http://hl7.org/fhir/StructureDefinition/condition-assertedDate',
    'genderIdentity': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-genderIdentity',
    'birthsex': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-birthsex',
    'tribal': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-tribal-affiliation',
    'sex': 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-sex',
}


def _flat(out, v):
    if isinstance(v, list):
        for x in v:
            if x is not None:
                out.append(x)
    elif v is not None:
        out.append(v)


def eval_path(res, path):
    cur = [res]
    for seg in path.split('.'):
        nxt = []
        if seg.startswith('ext(') and seg.endswith(')'):
            url = seg[4:-1]
            url = EXT_ALIASES.get(url, url)
            for c in cur:
                if isinstance(c, dict):
                    for e in c.get('extension') or []:
                        if isinstance(e, dict) and e.get('url') == url:
                            nxt.append(e)
        elif seg.endswith('[x]'):
            pre = seg[:-3]
            n = len(pre)
            for c in cur:
                if isinstance(c, dict):
                    for k, v in c.items():
                        if k.startswith(pre) and len(k) > n and k[n].isupper():
                            _flat(nxt, v)
        else:
            for c in cur:
                if isinstance(c, dict) and seg in c:
                    _flat(nxt, c[seg])
        cur = nxt
        if not cur:
            break
    return cur


# ---------------------------------------------------------------------------
# Value conversion per search parameter type
# ---------------------------------------------------------------------------
def conv_token(v, sp):
    """-> list of (system, code, text, identifier_type_codings)"""
    out = []
    if isinstance(v, bool):
        out.append((None, 'true' if v else 'false', None, None))
    elif isinstance(v, str):
        out.append((None, v, None, None))
    elif isinstance(v, (int, float)):
        out.append((None, str(v), None, None))
    elif isinstance(v, dict):
        if 'coding' in v or ('text' in v and 'code' not in v and 'value' not in v):
            for c in v.get('coding') or []:
                if isinstance(c, dict):
                    out.append((c.get('system'), c.get('code'), c.get('display'), None))
            if isinstance(v.get('text'), str):
                out.append((None, None, v['text'], None))
        elif isinstance(v.get('code'), str):
            out.append((v.get('system'), v['code'], v.get('display') or v.get('unit'), None))
        elif 'value' in v:
            ty = v.get('type') if isinstance(v.get('type'), dict) else None
            tcodes = None
            ttext = None
            if ty:
                tcodes = tuple((c.get('system'), c.get('code')) for c in ty.get('coding') or []
                               if isinstance(c, dict))
                ttext = ty.get('text')
            out.append((v.get('system'), str(v['value']), ttext, tcodes))
    return out


def conv_string(v, sp):
    """-> list of (original, normalised)"""
    vals = []
    if isinstance(v, str):
        vals.append(v)
    elif isinstance(v, dict):
        for k in ('text', 'family', 'given', 'prefix', 'suffix', 'line', 'city', 'district', 'state',
                  'postalCode', 'country', 'value', 'display'):
            x = v.get(k)
            if isinstance(x, str):
                vals.append(x)
            elif isinstance(x, list):
                vals.extend(i for i in x if isinstance(i, str))
        if 'given' in v or 'family' in v:
            parts = [g for g in (v.get('given') or []) if isinstance(g, str)]
            if isinstance(v.get('family'), str):
                parts.append(v['family'])
            if len(parts) > 1:
                vals.append(' '.join(parts))
    return [(s, norm(s)) for s in vals]


def conv_date(v, sp):
    out = []
    if isinstance(v, str):
        iv = parse_date(v)
        if iv:
            out.append(iv)
    elif isinstance(v, dict):
        if 'start' in v or 'end' in v:
            s = parse_date(v.get('start')) if v.get('start') else None
            e = parse_date(v.get('end')) if v.get('end') else None
            if s or e:
                out.append((s[0] if s else DT_MIN, e[1] if e else DT_MAX))
        if 'event' in v:
            for ev in v.get('event') or []:
                iv = parse_date(ev)
                if iv:
                    out.append(iv)
        rep = v.get('repeat')
        if isinstance(rep, dict) and isinstance(rep.get('boundsPeriod'), dict):
            out.extend(conv_date(rep['boundsPeriod'], sp))
    return out


REF_RE = re.compile(r'^(?:[a-zA-Z][a-zA-Z0-9+.\-]*://[^?#]*?/)?([A-Z][A-Za-z]+)/([A-Za-z0-9\-\.]{1,64})'
                    r'(?:/_history/[^/?#]+)?$')


def parse_ref(raw):
    if not isinstance(raw, str):
        return (None, None)
    s = raw.split('|')[0]
    m = REF_RE.match(s)
    if m and m.group(1) in RESOURCE_TYPES:
        return (m.group(1), m.group(2))
    return (None, None)


def conv_ref(v, sp):
    """-> ('r', type, id, raw) and ('i', system, value)"""
    out = []
    targets = sp.targets
    if isinstance(v, dict):
        r = v.get('reference')
        if isinstance(r, str) and r and not r.startswith('#'):
            rt, rid = parse_ref(r)
            if rt is None and isinstance(v.get('type'), str) and '/' not in r and ':' not in r:
                rt, rid = v['type'], r
            if not targets or rt in targets:
                out.append(('r', rt, rid, r))
        ident = v.get('identifier')
        if isinstance(ident, dict) and ident.get('value') is not None:
            if not targets or v.get('type') in (None,) + tuple(targets):
                out.append(('i', ident.get('system'), str(ident['value'])))
    elif isinstance(v, str) and v:
        rt, rid = parse_ref(v)
        if not targets or rt in targets or rt is None:
            out.append(('r', rt, rid, v))
    return out


def conv_quantity(v, sp):
    out = []
    if isinstance(v, dict) and v.get('value') is not None:
        try:
            d = Decimal(str(v['value']))
        except InvalidOperation:
            return out
        out.append((d, v.get('system'), v.get('code'), v.get('unit')))
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        out.append((Decimal(str(v)), None, None, None))
    return out


def conv_number(v, sp):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return [Decimal(str(v))]
    if isinstance(v, dict) and v.get('value') is not None:
        try:
            return [Decimal(str(v['value']))]
        except InvalidOperation:
            return []
    return []


def conv_uri(v, sp):
    return [v] if isinstance(v, str) else []


CONVERT = {
    'token': conv_token, 'string': conv_string, 'date': conv_date, 'reference': conv_ref,
    'quantity': conv_quantity, 'number': conv_number, 'uri': conv_uri,
}


class SP:
    __slots__ = ('name', 'type', 'paths', 'targets')

    def __init__(self, type_, paths, targets=None):
        self.name = None
        self.type = type_
        self.paths = paths
        self.targets = targets


def extract(res, sp):
    conv = CONVERT[sp.type]
    out = []
    for p in sp.paths:
        raw = p(res) if callable(p) else eval_path(res, p)
        for v in raw:
            out.extend(conv(v, sp))
    return out


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
def T(*p): return SP('token', p)
def S(*p): return SP('string', p)
def D(*p): return SP('date', p)
def U(*p): return SP('uri', p)
def Q(*p): return SP('quantity', p)
def N(*p): return SP('number', p)
def R(*p, rt=None): return SP('reference', p, tuple(rt) if rt else None)


PAT = ('Patient',)


def _telecom(system):
    def f(r):
        return [t for t in (r.get('telecom') or []) if isinstance(t, dict) and t.get('system') == system]
    return f


def _deceased(r):
    if r.get('deceasedBoolean') is True or 'deceasedDateTime' in r:
        return [True]
    if r.get('deceasedBoolean') is False:
        return [False]
    return []


def _address(prefix=''):
    p = prefix + 'address'
    return {
        'address': S(p), 'address-city': S(p + '.city'), 'address-state': S(p + '.state'),
        'address-postalcode': S(p + '.postalCode'), 'address-country': S(p + '.country'),
        'address-use': T(p + '.use'),
    }


def _person():
    d = {'identifier': T('identifier'), 'name': S('name'), 'family': S('name.family'),
         'given': S('name.given'), 'telecom': T('telecom'), 'phone': T(_telecom('phone')),
         'email': T(_telecom('email')), 'active': T('active'), 'gender': T('gender'),
         'birthdate': D('birthDate')}
    d.update(_address())
    return d


COMMON = {
    '_id': T('id'),
    '_lastUpdated': D('meta.lastUpdated'),
    '_profile': U('meta.profile'),
    '_tag': T('meta.tag'),
    '_security': T('meta.security'),
    '_source': U('meta.source'),
}

_conformance = {'url': U('url'), 'name': S('name'), 'title': S('title'), 'status': T('status'),
                'version': T('version'), 'identifier': T('identifier'), 'date': D('date'),
                'publisher': S('publisher'), 'description': S('description'),
                'jurisdiction': T('jurisdiction'), 'context-type': T('useContext.code')}

PARAMS = {
    'Patient': dict(_person(), **{
        'death-date': D('deceasedDateTime'),
        'deceased': T(_deceased),
        'race': T('ext(race).ext(ombCategory).valueCoding', 'ext(race).ext(detailed).valueCoding'),
        'ethnicity': T('ext(ethnicity).ext(ombCategory).valueCoding',
                       'ext(ethnicity).ext(detailed).valueCoding'),
        'gender-identity': T('ext(genderIdentity).valueCodeableConcept'),
        'general-practitioner': R('generalPractitioner'),
        'organization': R('managingOrganization'),
        'language': T('communication.language'),
        'link': R('link.other'),
    }),
    'AllergyIntolerance': {
        'patient': R('patient', rt=PAT), 'clinical-status': T('clinicalStatus'),
        'verification-status': T('verificationStatus'), 'type': T('type'), 'category': T('category'),
        'criticality': T('criticality'), 'code': T('code', 'reaction.substance'),
        'date': D('recordedDate'), 'onset': D('reaction.onset'), 'recorder': R('recorder'),
        'asserter': R('asserter'), 'manifestation': T('reaction.manifestation'),
        'severity': T('reaction.severity'), 'route': T('reaction.exposureRoute'),
        'last-date': D('lastOccurrence'), 'identifier': T('identifier'),
    },
    'CarePlan': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'category': T('category'),
        'date': D('period'), 'status': T('status'), 'intent': T('intent'), 'encounter': R('encounter'),
        'identifier': T('identifier'), 'activity-code': T('activity.detail.code'),
        'activity-date': D('activity.detail.scheduled[x]'), 'care-team': R('careTeam'),
        'condition': R('addresses'), 'goal': R('goal'), 'based-on': R('basedOn'), 'part-of': R('partOf'),
        'replaces': R('replaces'), 'performer': R('activity.detail.performer'),
        'activity-reference': R('activity.reference'),
        'instantiates-canonical': U('instantiatesCanonical'), 'instantiates-uri': U('instantiatesUri'),
    },
    'CareTeam': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'status': T('status'),
        'category': T('category'), 'date': D('period'), 'encounter': R('encounter'),
        'identifier': T('identifier'), 'participant': R('participant.member'),
        'role': T('participant.role'),
    },
    'Condition': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'category': T('category'),
        'clinical-status': T('clinicalStatus'), 'verification-status': T('verificationStatus'),
        'code': T('code'), 'encounter': R('encounter'),
        'onset-date': D('onsetDateTime', 'onsetPeriod'),
        'abatement-date': D('abatementDateTime', 'abatementPeriod'),
        'recorded-date': D('recordedDate'), 'asserted-date': D('ext(assertedDate).value[x]'),
        'asserter': R('asserter'), 'body-site': T('bodySite'), 'evidence': T('evidence.code'),
        'evidence-detail': R('evidence.detail'), 'identifier': T('identifier'), 'severity': T('severity'),
        'stage': T('stage.summary'), 'onset-info': S('onsetString'), 'abatement-string': S('abatementString'),
        'onset-age': Q('onsetAge'), 'abatement-age': Q('abatementAge'),
    },
    'Coverage': {
        'patient': R('beneficiary', rt=PAT), 'beneficiary': R('beneficiary'), 'payor': R('payor'),
        'subscriber': R('subscriber'), 'policy-holder': R('policyHolder'), 'status': T('status'),
        'type': T('type'), 'identifier': T('identifier'), 'class-value': S('class.value'),
        'class-type': T('class.type'), 'dependent': S('dependent'),
    },
    'Device': {
        'patient': R('patient', rt=PAT), 'type': T('type'), 'status': T('status'),
        'identifier': T('identifier'), 'manufacturer': S('manufacturer'), 'model': S('modelNumber'),
        'udi-carrier': S('udiCarrier.carrierHRF'), 'udi-di': S('udiCarrier.deviceIdentifier'),
        'device-name': S('deviceName.name', 'type.text', 'type.coding.display'),
        'organization': R('owner'), 'location': R('location'), 'url': U('url'),
    },
    'DiagnosticReport': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'category': T('category'),
        'code': T('code'), 'date': D('effective[x]'), 'status': T('status'), 'encounter': R('encounter'),
        'issued': D('issued'), 'performer': R('performer'), 'result': R('result'),
        'specimen': R('specimen'), 'identifier': T('identifier'), 'based-on': R('basedOn'),
        'conclusion': T('conclusionCode'), 'results-interpreter': R('resultsInterpreter'),
        'media': R('media.link'),
    },
    'DocumentReference': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'category': T('category'),
        'date': D('date'), 'period': D('context.period'), 'status': T('status'), 'type': T('type'),
        'encounter': R('context.encounter'), 'author': R('author'), 'authenticator': R('authenticator'),
        'custodian': R('custodian'), 'identifier': T('masterIdentifier', 'identifier'),
        'contenttype': T('content.attachment.contentType'), 'format': T('content.format'),
        'location': U('content.attachment.url'), 'related': R('context.related'),
        'relatesto': R('relatesTo.target'), 'relation': T('relatesTo.code'),
        'setting': T('context.practiceSetting'), 'facility': T('context.facilityType'),
        'event': T('context.event'), 'language': T('content.attachment.language'),
        'description': S('description'), 'security-label': T('securityLabel'),
        'doc-status': T('docStatus'),
    },
    'Encounter': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'class': T('class'), 'date': D('period'),
        'discharge-disposition': T('hospitalization.dischargeDisposition'), 'identifier': T('identifier'),
        'location': R('location.location'), 'status': T('status'), 'type': T('type'),
        'participant': R('participant.individual'),
        'practitioner': R('participant.individual', rt=('Practitioner',)),
        'service-provider': R('serviceProvider'), 'account': R('account'), 'appointment': R('appointment'),
        'based-on': R('basedOn'), 'diagnosis': R('diagnosis.condition'), 'episode-of-care': R('episodeOfCare'),
        'location-period': D('location.period'), 'part-of': R('partOf'),
        'participant-type': T('participant.type'), 'reason-code': T('reasonCode'),
        'reason-reference': R('reasonReference'), 'special-arrangement': T('hospitalization.specialArrangement'),
        'length': Q('length'),
    },
    'Endpoint': {
        'identifier': T('identifier'), 'name': S('name'), 'status': T('status'),
        'organization': R('managingOrganization'), 'connection-type': T('connectionType'),
        'payload-type': T('payloadType'),
    },
    'Goal': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'lifecycle-status': T('lifecycleStatus'),
        'description': T('description'), 'target-date': D('target.dueDate'),
        'achievement-status': T('achievementStatus'), 'category': T('category'),
        'start-date': D('startDate'), 'identifier': T('identifier'),
    },
    'HealthcareService': {
        'identifier': T('identifier'), 'name': S('name'), 'organization': R('providedBy'),
        'location': R('location'), 'service-category': T('category'), 'service-type': T('type'),
        'specialty': T('specialty'), 'active': T('active'), 'endpoint': R('endpoint'),
        'coverage-area': R('coverageArea'), 'program': T('program'), 'characteristic': T('characteristic'),
    },
    'Immunization': {
        'patient': R('patient', rt=PAT), 'date': D('occurrence[x]'), 'status': T('status'),
        'vaccine-code': T('vaccineCode'), 'identifier': T('identifier'), 'location': R('location'),
        'lot-number': S('lotNumber'), 'manufacturer': R('manufacturer'), 'performer': R('performer.actor'),
        'reaction': R('reaction.detail'), 'reaction-date': D('reaction.date'),
        'reason-code': T('reasonCode'), 'reason-reference': R('reasonReference'),
        'series': S('protocolApplied.series'), 'status-reason': T('statusReason'),
        'target-disease': T('protocolApplied.targetDisease'),
    },
    'Location': dict(_address(), **{
        'name': S('name', 'alias'), 'identifier': T('identifier'), 'status': T('status'), 'type': T('type'),
        'operational-status': T('operationalStatus'), 'organization': R('managingOrganization'),
        'partof': R('partOf'), 'endpoint': R('endpoint'),
    }),
    'Media': {
        'identifier': T('identifier'), 'patient': R('subject', rt=PAT), 'subject': R('subject'),
        'status': T('status'), 'type': T('type'), 'modality': T('modality'), 'created': D('created[x]'),
        'encounter': R('encounter'), 'operator': R('operator'), 'site': T('bodySite'), 'view': T('view'),
        'based-on': R('basedOn'), 'device': R('device'),
    },
    'Medication': {
        'code': T('code'), 'status': T('status'), 'identifier': T('identifier'), 'form': T('form'),
        'ingredient': R('ingredient.itemReference'), 'ingredient-code': T('ingredient.itemCodeableConcept'),
        'manufacturer': R('manufacturer'), 'lot-number': T('batch.lotNumber'),
        'expiration-date': D('batch.expirationDate'),
    },
    'MedicationDispense': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'status': T('status'), 'type': T('type'),
        'medication': R('medicationReference'), 'code': T('medicationCodeableConcept'),
        'context': R('context'), 'identifier': T('identifier'), 'performer': R('performer.actor'),
        'prescription': R('authorizingPrescription'), 'receiver': R('receiver'),
        'destination': R('destination'), 'responsibleparty': R('substitution.responsibleParty'),
        'whenhandedover': D('whenHandedOver'), 'whenprepared': D('whenPrepared'),
    },
    'MedicationRequest': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'authoredon': D('authoredOn'),
        'encounter': R('encounter'), 'intent': T('intent'), 'status': T('status'),
        'medication': R('medicationReference'), 'code': T('medicationCodeableConcept'),
        'identifier': T('identifier'), 'requester': R('requester'),
        'intended-dispenser': R('dispenseRequest.performer'), 'intended-performer': R('performer'),
        'intended-performertype': T('performerType'), 'category': T('category'), 'priority': T('priority'),
        'date': D('dosageInstruction.timing.event'),
    },
    'MedicationStatement': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'status': T('status'),
        'code': T('medicationCodeableConcept'), 'medication': R('medicationReference'),
        'effective': D('effective[x]'), 'context': R('context'), 'category': T('category'),
        'identifier': T('identifier'), 'part-of': R('partOf'), 'source': R('informationSource'),
    },
    'Observation': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'category': T('category'),
        'code': T('code'), 'date': D('effective[x]'), 'status': T('status'), 'encounter': R('encounter'),
        'identifier': T('identifier'), 'value-quantity': Q('valueQuantity'),
        'value-concept': T('valueCodeableConcept'), 'value-string': S('valueString'),
        'value-date': D('valueDateTime', 'valuePeriod'), 'component-code': T('component.code'),
        'component-value-quantity': Q('component.valueQuantity'),
        'component-value-concept': T('component.valueCodeableConcept'),
        'combo-code': T('code', 'component.code'),
        'combo-value-quantity': Q('valueQuantity', 'component.valueQuantity'),
        'combo-value-concept': T('valueCodeableConcept', 'component.valueCodeableConcept'),
        'performer': R('performer'), 'specimen': R('specimen'), 'based-on': R('basedOn'),
        'derived-from': R('derivedFrom'), 'has-member': R('hasMember'), 'part-of': R('partOf'),
        'focus': R('focus'), 'device': R('device'), 'method': T('method'),
        'data-absent-reason': T('dataAbsentReason'),
        'component-data-absent-reason': T('component.dataAbsentReason'),
        'combo-data-absent-reason': T('dataAbsentReason', 'component.dataAbsentReason'),
    },
    'Organization': dict(_address(), **{
        'name': S('name', 'alias'), 'identifier': T('identifier'), 'active': T('active'), 'type': T('type'),
        'partof': R('partOf'), 'endpoint': R('endpoint'),
    }),
    'Practitioner': dict(_person(), **{'communication': T('communication')}),
    'PractitionerRole': {
        'practitioner': R('practitioner'), 'specialty': T('specialty'), 'role': T('code'),
        'organization': R('organization'), 'location': R('location'), 'service': R('healthcareService'),
        'endpoint': R('endpoint'), 'identifier': T('identifier'), 'active': T('active'), 'date': D('period'),
        'telecom': T('telecom'), 'phone': T(_telecom('phone')), 'email': T(_telecom('email')),
    },
    'Procedure': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'code': T('code'),
        'date': D('performed[x]'), 'status': T('status'), 'encounter': R('encounter'),
        'identifier': T('identifier'), 'performer': R('performer.actor'), 'location': R('location'),
        'reason-code': T('reasonCode'), 'reason-reference': R('reasonReference'), 'based-on': R('basedOn'),
        'part-of': R('partOf'), 'category': T('category'),
        'instantiates-canonical': U('instantiatesCanonical'),
    },
    'Provenance': {
        'target': R('target'), 'patient': R('target', rt=PAT), 'agent': R('agent.who'),
        'agent-type': T('agent.type'), 'agent-role': T('agent.role'), 'entity': R('entity.what'),
        'location': R('location'), 'recorded': D('recorded'), 'signature-type': T('signature.type'),
        'when': D('occurred[x]'),
    },
    'Questionnaire': dict(_conformance, **{
        'code': T('item.code'), 'effective': D('effectivePeriod'), 'subject-type': T('subjectType'),
        'definition': U('item.definition'),
    }),
    'QuestionnaireResponse': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'authored': D('authored'),
        'questionnaire': R('questionnaire'), 'status': T('status'), 'author': R('author'),
        'based-on': R('basedOn'), 'encounter': R('encounter'), 'identifier': T('identifier'),
        'part-of': R('partOf'), 'source': R('source'),
    },
    'RelatedPerson': dict(_person(), **{
        'patient': R('patient', rt=PAT), 'relationship': T('relationship'),
    }),
    'ServiceRequest': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'authored': D('authoredOn'),
        'category': T('category'), 'code': T('code'), 'status': T('status'), 'intent': T('intent'),
        'identifier': T('identifier'), 'encounter': R('encounter'), 'requester': R('requester'),
        'performer': R('performer'), 'performer-type': T('performerType'), 'priority': T('priority'),
        'occurrence': D('occurrence[x]'), 'based-on': R('basedOn'), 'replaces': R('replaces'),
        'requisition': T('requisition'), 'specimen': R('specimen'), 'body-site': T('bodySite'),
        'instantiates-canonical': U('instantiatesCanonical'),
    },
    'Specimen': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'identifier': T('identifier'),
        'accession': T('accessionIdentifier'), 'type': T('type'), 'status': T('status'),
        'collected': D('collection.collected[x]'), 'collector': R('collection.collector'),
        'bodysite': T('collection.bodySite'), 'container': T('container.type'),
        'container-id': T('container.identifier'), 'parent': R('parent'),
    },
    'Bundle': {
        'identifier': T('identifier'), 'type': T('type'), 'timestamp': D('timestamp'),
    },
    'Binary': {'contenttype': T('contentType')},
    'Composition': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'type': T('type'), 'date': D('date'),
        'status': T('status'), 'identifier': T('identifier'), 'author': R('author'),
        'encounter': R('encounter'), 'category': T('category'), 'title': S('title'),
    },
    'ValueSet': dict(_conformance, **{'code': T('expansion.contains.code', 'compose.include.concept.code'),
                                     'reference': U('compose.include.system')}),
    'CodeSystem': dict(_conformance, **{'code': T('concept.code'), 'system': U('url'),
                                       'content-mode': T('content')}),
    'StructureDefinition': dict(_conformance, **{'type': T('type'), 'kind': T('kind'),
                                                'base': U('baseDefinition'), 'derivation': T('derivation'),
                                                'abstract': T('abstract')}),
    'SearchParameter': dict(_conformance, **{'code': T('code'), 'base': T('base'), 'type': T('type'),
                                            'target': T('target'), 'derived-from': U('derivedFrom')}),
    'OperationDefinition': dict(_conformance, **{'code': T('code'), 'kind': T('kind'),
                                                'base': U('base'), 'instance': T('instance'),
                                                'system': T('system'), 'type': T('type')}),
    'CapabilityStatement': dict(_conformance, **{'fhirversion': T('version'), 'format': T('format'),
                                                'mode': T('rest.mode'), 'resource': T('rest.resource.type')}),
    'Library': dict(_conformance, **{'type': T('type')}),
    'FamilyMemberHistory': {
        'patient': R('patient', rt=PAT), 'status': T('status'), 'code': T('condition.code'),
        'date': D('date'), 'identifier': T('identifier'), 'relationship': T('relationship'),
    },
    'MedicationAdministration': {
        'patient': R('subject', rt=PAT), 'subject': R('subject'), 'status': T('status'),
        'code': T('medicationCodeableConcept'), 'medication': R('medicationReference'),
        'effective-time': D('effective[x]'), 'context': R('context'), 'identifier': T('identifier'),
        'performer': R('performer.actor'), 'request': R('request'),
    },
    'Group': {
        'identifier': T('identifier'), 'type': T('type'), 'actual': T('actual'), 'code': T('code'),
        'member': R('member.entity'), 'name': S('name'), 'managing-entity': R('managingEntity'),
    },
}

for _rt, _params in PARAMS.items():
    for _n, _sp in _params.items():
        _sp.name = _n
for _n, _sp in COMMON.items():
    _sp.name = _n


def get_sp(rtype, name):
    p = PARAMS.get(rtype)
    if p and name in p:
        return p[name]
    return COMMON.get(name)


def all_params(rtype):
    d = dict(COMMON)
    d.update(PARAMS.get(rtype, {}))
    return d


def ref_params(rtype):
    return [n for n, sp in PARAMS.get(rtype, {}).items() if sp.type == 'reference']


# ---------------------------------------------------------------------------
# Search value parsing helpers
# ---------------------------------------------------------------------------
PREFIX_RE = re.compile(r'^(eq|ne|gt|lt|ge|le|sa|eb|ap)?(.*)$', re.S)


def parse_token_value(v):
    parts = split_esc(v, '|')
    if len(parts) == 1:
        return (None, unesc(parts[0]))
    return (unesc(parts[0]), unesc('|'.join(parts[1:])))


def token_eq(vals, system, code):
    for s, c, _t, _ty in vals:
        if c is None:
            continue
        if system is None:
            if c == code:
                return True
        elif system == '':
            if not s and c == code:
                return True
        elif code == '':
            if s == system:
                return True
        elif s == system and c == code:
            return True
    return False


def parse_number_value(v, what='number'):
    m = PREFIX_RE.match(v)
    prefix = m.group(1) or 'eq'
    rest = m.group(2)
    parts = split_esc(rest, '|')
    try:
        num = Decimal(unesc(parts[0]))
    except InvalidOperation:
        raise SearchError("Invalid %s search value '%s'" % (what, v))
    system = unesc(parts[1]) if len(parts) > 1 and parts[1] != '' else None
    code = unesc(parts[2]) if len(parts) > 2 and parts[2] != '' else None
    return prefix, num, system, code


def number_match(prefix, num, val):
    exp = num.as_tuple().exponent
    half = Decimal(5) * (Decimal(10) ** (exp - 1)) if isinstance(exp, int) else Decimal(0)
    if prefix == 'eq':
        return num - half <= val < num + half if half else val == num
    if prefix == 'ne':
        return not (num - half <= val < num + half if half else val == num)
    if prefix in ('gt', 'sa'):
        return val > num
    if prefix in ('lt', 'eb'):
        return val < num
    if prefix == 'ge':
        return val >= num
    if prefix == 'le':
        return val <= num
    if prefix == 'ap':
        delta = abs(num) * Decimal('0.1')
        return num - delta <= val <= num + delta
    return False
