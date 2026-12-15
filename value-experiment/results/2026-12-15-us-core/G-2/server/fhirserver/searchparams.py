"""Search parameter definitions (FHIR R4 standard parameters + US Core additions).

Mini-DSL per parameter:  "<type> <path>[|<path>...] [@<TargetType>]"

Paths are relative to the resource root and use '.' navigation with:
  - name[x]    choice element (valueQuantity, effectivePeriod, ...)
  - ext(URL)   extensions with the given url
@Target restricts reference values to the given resource type
(equivalent of FHIRPath `.where(resolve() is Target)`).
"""

COMMON = {
    '_id': 'token id',
    '_lastUpdated': 'date meta.lastUpdated',
    '_tag': 'token meta.tag',
    '_profile': 'uri meta.profile',
    '_security': 'token meta.security',
    '_source': 'uri meta.source',
}

_ADDR = {
    'address': 'string address',
    'address-city': 'string address.city',
    'address-country': 'string address.country',
    'address-postalcode': 'string address.postalCode',
    'address-state': 'string address.state',
    'address-use': 'token address.use',
}
_TELECOM = {
    'telecom': 'token telecom',
    'email': 'token telecom:email',
    'phone': 'token telecom:phone',
}

RACE_URL = 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-race'
ETHNICITY_URL = 'http://hl7.org/fhir/us/core/StructureDefinition/us-core-ethnicity'
ASSERTED_URL = 'http://hl7.org/fhir/StructureDefinition/condition-assertedDate'

PARAMS = {
    'AllergyIntolerance': {
        'asserter': 'reference asserter',
        'category': 'token category',
        'clinical-status': 'token clinicalStatus',
        'code': 'token code|reaction.substance',
        'criticality': 'token criticality',
        'date': 'date recordedDate',
        'identifier': 'token identifier',
        'last-date': 'date lastOccurrence',
        'manifestation': 'token reaction.manifestation',
        'onset': 'date reaction.onset',
        'patient': 'reference patient @Patient',
        'recorder': 'reference recorder',
        'route': 'token reaction.exposureRoute',
        'severity': 'token reaction.severity',
        'type': 'token type',
        'verification-status': 'token verificationStatus',
    },
    'Binary': {},
    'Bundle': {
        'identifier': 'token identifier',
        'timestamp': 'date timestamp',
        'type': 'token type',
    },
    'CarePlan': {
        'activity-code': 'token activity.detail.code',
        'activity-date': 'date activity.detail.scheduled[x]',
        'activity-reference': 'reference activity.reference',
        'based-on': 'reference basedOn',
        'care-team': 'reference careTeam',
        'category': 'token category',
        'condition': 'reference addresses',
        'date': 'date period',
        'encounter': 'reference encounter',
        'goal': 'reference goal',
        'identifier': 'token identifier',
        'instantiates-canonical': 'reference instantiatesCanonical',
        'instantiates-uri': 'uri instantiatesUri',
        'intent': 'token intent',
        'part-of': 'reference partOf',
        'patient': 'reference subject @Patient',
        'performer': 'reference activity.detail.performer',
        'replaces': 'reference replaces',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'CareTeam': {
        'category': 'token category',
        'date': 'date period',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'participant': 'reference participant.member',
        'patient': 'reference subject @Patient',
        'role': 'token participant.role',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'Condition': {
        'abatement-age': 'quantity abatementAge|abatementRange',
        'abatement-date': 'date abatementDateTime|abatementPeriod',
        'abatement-string': 'string abatementString',
        'asserted-date': 'date ext(%s).value[x]' % ASSERTED_URL,
        'asserter': 'reference asserter',
        'body-site': 'token bodySite',
        'category': 'token category',
        'clinical-status': 'token clinicalStatus',
        'code': 'token code',
        'encounter': 'reference encounter',
        'evidence': 'token evidence.code',
        'evidence-detail': 'reference evidence.detail',
        'identifier': 'token identifier',
        'onset-age': 'quantity onsetAge|onsetRange',
        'onset-date': 'date onsetDateTime|onsetPeriod',
        'onset-info': 'string onsetString',
        'patient': 'reference subject @Patient',
        'recorded-date': 'date recordedDate',
        'severity': 'token severity',
        'stage': 'token stage.summary',
        'subject': 'reference subject',
        'verification-status': 'token verificationStatus',
    },
    'Coverage': {
        'beneficiary': 'reference beneficiary',
        'class-type': 'token class.type',
        'class-value': 'string class.value',
        'dependent': 'string dependent',
        'identifier': 'token identifier',
        'patient': 'reference beneficiary @Patient',
        'payor': 'reference payor',
        'policy-holder': 'reference policyHolder',
        'status': 'token status',
        'subscriber': 'reference subscriber',
        'type': 'token type',
    },
    'Device': {
        'device-name': 'string deviceName.name|type.coding.display|type.text',
        'identifier': 'token identifier',
        'location': 'reference location',
        'manufacturer': 'string manufacturer',
        'model': 'string modelNumber',
        'organization': 'reference owner',
        'patient': 'reference patient @Patient',
        'status': 'token status',
        'type': 'token type',
        'udi-carrier': 'string udiCarrier.carrierHRF',
        'udi-di': 'string udiCarrier.deviceIdentifier',
        'url': 'uri url',
    },
    'DiagnosticReport': {
        'based-on': 'reference basedOn',
        'category': 'token category',
        'code': 'token code',
        'conclusion': 'token conclusionCode',
        'date': 'date effective[x]',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'issued': 'date issued',
        'media': 'reference media.link',
        'patient': 'reference subject @Patient',
        'performer': 'reference performer',
        'result': 'reference result',
        'results-interpreter': 'reference resultsInterpreter',
        'specimen': 'reference specimen',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'DocumentReference': {
        'authenticator': 'reference authenticator',
        'author': 'reference author',
        'category': 'token category',
        'contenttype': 'token content.attachment.contentType',
        'custodian': 'reference custodian',
        'date': 'date date',
        'description': 'string description',
        'encounter': 'reference context.encounter',
        'event': 'token context.event',
        'facility': 'token context.facilityType',
        'format': 'token content.format',
        'identifier': 'token masterIdentifier|identifier',
        'language': 'token content.attachment.language',
        'location': 'uri content.attachment.url',
        'patient': 'reference subject @Patient',
        'period': 'date context.period',
        'related': 'reference context.related',
        'relatesto': 'reference relatesTo.target',
        'relation': 'token relatesTo.code',
        'security-label': 'token securityLabel',
        'setting': 'token context.practiceSetting',
        'status': 'token status',
        'subject': 'reference subject',
        'type': 'token type',
    },
    'Encounter': {
        'account': 'reference account',
        'appointment': 'reference appointment',
        'based-on': 'reference basedOn',
        'class': 'token class',
        'date': 'date period',
        'diagnosis': 'reference diagnosis.condition',
        'discharge-disposition': 'token hospitalization.dischargeDisposition',
        'episode-of-care': 'reference episodeOfCare',
        'identifier': 'token identifier',
        'length': 'quantity length',
        'location': 'reference location.location',
        'location-period': 'date location.period',
        'part-of': 'reference partOf',
        'participant': 'reference participant.individual',
        'participant-type': 'token participant.type',
        'patient': 'reference subject @Patient',
        'practitioner': 'reference participant.individual @Practitioner',
        'reason-code': 'token reasonCode',
        'reason-reference': 'reference reasonReference',
        'service-provider': 'reference serviceProvider',
        'special-arrangement': 'token hospitalization.specialArrangement',
        'status': 'token status',
        'subject': 'reference subject',
        'type': 'token type',
    },
    'Endpoint': {
        'connection-type': 'token connectionType',
        'identifier': 'token identifier',
        'name': 'string name',
        'organization': 'reference managingOrganization',
        'payload-type': 'token payloadType',
        'status': 'token status',
    },
    'Goal': {
        'achievement-status': 'token achievementStatus',
        'category': 'token category',
        'description': 'token description',
        'identifier': 'token identifier',
        'lifecycle-status': 'token lifecycleStatus',
        'patient': 'reference subject @Patient',
        'start-date': 'date startDate',
        'subject': 'reference subject',
        'target-date': 'date target.dueDate',
    },
    'HealthcareService': {
        'active': 'token active',
        'characteristic': 'token characteristic',
        'coverage-area': 'reference coverageArea',
        'endpoint': 'reference endpoint',
        'identifier': 'token identifier',
        'location': 'reference location',
        'name': 'string name',
        'organization': 'reference providedBy',
        'program': 'token program',
        'service-category': 'token category',
        'service-type': 'token type',
        'specialty': 'token specialty',
    },
    'Immunization': {
        'date': 'date occurrenceDateTime',
        'identifier': 'token identifier',
        'location': 'reference location',
        'lot-number': 'string lotNumber',
        'manufacturer': 'reference manufacturer',
        'patient': 'reference patient @Patient',
        'performer': 'reference performer.actor',
        'reaction': 'reference reaction.detail',
        'reaction-date': 'date reaction.date',
        'reason-code': 'token reasonCode',
        'reason-reference': 'reference reasonReference',
        'series': 'string protocolApplied.series',
        'status': 'token status',
        'status-reason': 'token statusReason',
        'target-disease': 'token protocolApplied.targetDisease',
        'vaccine-code': 'token vaccineCode',
    },
    'Location': dict({
        'endpoint': 'reference endpoint',
        'identifier': 'token identifier',
        'name': 'string name|alias',
        'operational-status': 'token operationalStatus',
        'organization': 'reference managingOrganization',
        'partof': 'reference partOf',
        'status': 'token status',
        'type': 'token type',
    }, **_ADDR),
    'Media': {
        'based-on': 'reference basedOn',
        'created': 'date created[x]',
        'device': 'reference device',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'modality': 'token modality',
        'operator': 'reference operator',
        'patient': 'reference subject @Patient',
        'site': 'token bodySite',
        'status': 'token status',
        'subject': 'reference subject',
        'type': 'token type',
        'view': 'token view',
    },
    'Medication': {
        'code': 'token code',
        'expiration-date': 'date batch.expirationDate',
        'form': 'token form',
        'identifier': 'token identifier',
        'ingredient': 'reference ingredient.itemReference',
        'ingredient-code': 'token ingredient.itemCodeableConcept',
        'lot-number': 'token batch.lotNumber',
        'manufacturer': 'reference manufacturer',
        'status': 'token status',
    },
    'MedicationDispense': {
        'code': 'token medicationCodeableConcept',
        'context': 'reference context',
        'destination': 'reference destination',
        'identifier': 'token identifier',
        'medication': 'reference medicationReference',
        'patient': 'reference subject @Patient',
        'performer': 'reference performer.actor',
        'prescription': 'reference authorizingPrescription',
        'receiver': 'reference receiver',
        'responsibleparty': 'reference substitution.responsibleParty',
        'status': 'token status',
        'subject': 'reference subject',
        'type': 'token type',
        'whenhandedover': 'date whenHandedOver',
        'whenprepared': 'date whenPrepared',
    },
    'MedicationRequest': {
        'authoredon': 'date authoredOn',
        'category': 'token category',
        'code': 'token medicationCodeableConcept',
        'date': 'date dosageInstruction.timing.event',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'intended-dispenser': 'reference dispenseRequest.performer',
        'intended-performer': 'reference performer',
        'intended-performertype': 'token performerType',
        'intent': 'token intent',
        'medication': 'reference medicationReference',
        'patient': 'reference subject @Patient',
        'priority': 'token priority',
        'requester': 'reference requester',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'Observation': {
        'based-on': 'reference basedOn',
        'category': 'token category',
        'code': 'token code',
        'combo-code': 'token code|component.code',
        'combo-data-absent-reason': 'token dataAbsentReason|component.dataAbsentReason',
        'combo-value-concept': 'token valueCodeableConcept|component.valueCodeableConcept',
        'combo-value-quantity': 'quantity valueQuantity|component.valueQuantity',
        'component-code': 'token component.code',
        'component-data-absent-reason': 'token component.dataAbsentReason',
        'component-value-concept': 'token component.valueCodeableConcept',
        'component-value-quantity': 'quantity component.valueQuantity',
        'data-absent-reason': 'token dataAbsentReason',
        'date': 'date effective[x]',
        'derived-from': 'reference derivedFrom',
        'device': 'reference device',
        'encounter': 'reference encounter',
        'focus': 'reference focus',
        'has-member': 'reference hasMember',
        'identifier': 'token identifier',
        'method': 'token method',
        'part-of': 'reference partOf',
        'patient': 'reference subject @Patient',
        'performer': 'reference performer',
        'specimen': 'reference specimen',
        'status': 'token status',
        'subject': 'reference subject',
        'value-concept': 'token valueCodeableConcept',
        'value-date': 'date valueDateTime|valuePeriod',
        'value-quantity': 'quantity valueQuantity',
        'value-string': 'string valueString',
    },
    'Organization': dict({
        'active': 'token active',
        'endpoint': 'reference endpoint',
        'identifier': 'token identifier',
        'name': 'string name|alias',
        'partof': 'reference partOf',
        'type': 'token type',
    }, **_ADDR),
    'Patient': dict({
        'active': 'token active',
        'birthdate': 'date birthDate',
        'death-date': 'date deceasedDateTime',
        'deceased': 'token @deceased',
        'ethnicity': 'token ext(%s).extension.value[x]' % ETHNICITY_URL,
        'family': 'string name.family',
        'gender': 'token gender',
        'general-practitioner': 'reference generalPractitioner',
        'given': 'string name.given',
        'identifier': 'token identifier',
        'language': 'token communication.language',
        'link': 'reference link.other',
        'name': 'string name',
        'organization': 'reference managingOrganization',
        'race': 'token ext(%s).extension.value[x]' % RACE_URL,
    }, **_ADDR, **_TELECOM),
    'Practitioner': dict({
        'active': 'token active',
        'communication': 'token communication',
        'family': 'string name.family',
        'gender': 'token gender',
        'given': 'string name.given',
        'identifier': 'token identifier',
        'name': 'string name',
    }, **_ADDR, **_TELECOM),
    'PractitionerRole': dict({
        'active': 'token active',
        'date': 'date period',
        'endpoint': 'reference endpoint',
        'identifier': 'token identifier',
        'location': 'reference location',
        'organization': 'reference organization',
        'practitioner': 'reference practitioner',
        'role': 'token code',
        'service': 'reference healthcareService',
        'specialty': 'token specialty',
    }, **_TELECOM),
    'Procedure': {
        'based-on': 'reference basedOn',
        'category': 'token category',
        'code': 'token code',
        'date': 'date performed[x]',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'instantiates-canonical': 'reference instantiatesCanonical',
        'instantiates-uri': 'uri instantiatesUri',
        'location': 'reference location',
        'part-of': 'reference partOf',
        'patient': 'reference subject @Patient',
        'performer': 'reference performer.actor',
        'reason-code': 'token reasonCode',
        'reason-reference': 'reference reasonReference',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'Provenance': {
        'agent': 'reference agent.who',
        'agent-role': 'token agent.role',
        'agent-type': 'token agent.type',
        'entity': 'reference entity.what',
        'location': 'reference location',
        'patient': 'reference target @Patient',
        'recorded': 'date recorded',
        'signature-type': 'token signature.type',
        'target': 'reference target',
        'when': 'date occurred[x]',
    },
    'Questionnaire': {
        'code': 'token item.code',
        'context-type': 'token useContext.code',
        'date': 'date date',
        'definition': 'uri item.definition',
        'description': 'string description',
        'effective': 'date effectivePeriod',
        'identifier': 'token identifier',
        'jurisdiction': 'token jurisdiction',
        'name': 'string name',
        'publisher': 'string publisher',
        'status': 'token status',
        'subject-type': 'token subjectType',
        'title': 'string title',
        'url': 'uri url',
        'version': 'token version',
    },
    'QuestionnaireResponse': {
        'author': 'reference author',
        'authored': 'date authored',
        'based-on': 'reference basedOn',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'part-of': 'reference partOf',
        'patient': 'reference subject @Patient',
        'questionnaire': 'reference questionnaire',
        'source': 'reference source',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'RelatedPerson': dict({
        'active': 'token active',
        'birthdate': 'date birthDate',
        'family': 'string name.family',
        'gender': 'token gender',
        'given': 'string name.given',
        'identifier': 'token identifier',
        'name': 'string name',
        'patient': 'reference patient',
        'relationship': 'token relationship',
    }, **_ADDR, **_TELECOM),
    'ServiceRequest': {
        'authored': 'date authoredOn',
        'based-on': 'reference basedOn',
        'body-site': 'token bodySite',
        'category': 'token category',
        'code': 'token code',
        'encounter': 'reference encounter',
        'identifier': 'token identifier',
        'instantiates-canonical': 'reference instantiatesCanonical',
        'instantiates-uri': 'uri instantiatesUri',
        'intent': 'token intent',
        'occurrence': 'date occurrence[x]',
        'patient': 'reference subject @Patient',
        'performer': 'reference performer',
        'performer-type': 'token performerType',
        'priority': 'token priority',
        'replaces': 'reference replaces',
        'requester': 'reference requester',
        'requisition': 'token requisition',
        'specimen': 'reference specimen',
        'status': 'token status',
        'subject': 'reference subject',
    },
    'Specimen': {
        'accession': 'token accessionIdentifier',
        'bodysite': 'token collection.bodySite',
        'collected': 'date collection.collected[x]',
        'collector': 'reference collection.collector',
        'container': 'token container.type',
        'container-id': 'token container.identifier',
        'identifier': 'token identifier',
        'parent': 'reference parent',
        'patient': 'reference subject @Patient',
        'status': 'token status',
        'subject': 'reference subject',
        'type': 'token type',
    },
    'ValueSet': {
        'code': 'token expansion.contains.code|compose.include.concept.code',
        'date': 'date date',
        'description': 'string description',
        'expansion': 'uri expansion.identifier',
        'identifier': 'token identifier',
        'name': 'string name',
        'publisher': 'string publisher',
        'reference': 'uri compose.include.system',
        'status': 'token status',
        'title': 'string title',
        'url': 'uri url',
        'version': 'token version',
    },
    'CodeSystem': {
        'code': 'token concept.code',
        'name': 'string name',
        'status': 'token status',
        'system': 'uri url',
        'title': 'string title',
        'url': 'uri url',
        'version': 'token version',
    },
}

# Composite parameters: name -> (item paths, [(type, relpath), (type, relpath)])
COMPOSITE = {
    'Observation': {
        'code-value-quantity': (['.'], [('token', 'code'), ('quantity', 'valueQuantity')]),
        'code-value-concept': (['.'], [('token', 'code'), ('token', 'valueCodeableConcept')]),
        'code-value-string': (['.'], [('token', 'code'), ('string', 'valueString')]),
        'code-value-date': (['.'], [('token', 'code'), ('date', 'valueDateTime|valuePeriod')]),
        'component-code-value-quantity': (['component'], [('token', 'code'), ('quantity', 'valueQuantity')]),
        'component-code-value-concept': (['component'], [('token', 'code'), ('token', 'valueCodeableConcept')]),
        'combo-code-value-quantity': (['.', 'component'], [('token', 'code'), ('quantity', 'valueQuantity')]),
        'combo-code-value-concept': (['.', 'component'], [('token', 'code'), ('token', 'valueCodeableConcept')]),
    },
}

# Patient compartment: which params link a resource type to a patient.
PATIENT_COMPARTMENT = {
    'AllergyIntolerance': ['patient', 'recorder', 'asserter'],
    'CarePlan': ['patient', 'performer'],
    'CareTeam': ['patient', 'participant'],
    'Condition': ['patient', 'asserter'],
    'Coverage': ['policy-holder', 'subscriber', 'beneficiary', 'payor'],
    'Device': ['patient'],
    'DiagnosticReport': ['subject'],
    'DocumentReference': ['subject', 'author'],
    'Encounter': ['patient'],
    'Goal': ['patient'],
    'Immunization': ['patient'],
    'Media': ['subject'],
    'MedicationDispense': ['subject', 'patient', 'receiver'],
    'MedicationRequest': ['subject'],
    'Observation': ['subject', 'performer'],
    'Patient': ['link'],
    'Procedure': ['patient', 'performer'],
    'Provenance': ['patient'],
    'QuestionnaireResponse': ['subject', 'author'],
    'RelatedPerson': ['patient'],
    'ServiceRequest': ['subject', 'performer'],
    'Specimen': ['subject'],
}


class ParamDef(object):
    __slots__ = ('name', 'type', 'paths', 'target', 'special', 'composite')

    def __init__(self, name, type_, paths, target=None, special=None, composite=None):
        self.name = name
        self.type = type_
        self.paths = paths
        self.target = target
        self.special = special
        self.composite = composite


def _tokenize_path(path):
    """Split a path on '.' but keep ext(...) segments intact."""
    segs, buf, depth = [], '', 0
    for ch in path:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == '.' and depth == 0:
            if buf:
                segs.append(buf)
            buf = ''
        else:
            buf += ch
    if buf:
        segs.append(buf)
    return segs


def _parse(name, spec):
    type_, rest = spec.split(' ', 1)
    target = None
    if ' @' in rest:
        rest, target = rest.split(' @', 1)
        target = target.strip()
    rest = rest.strip()
    if rest.startswith('@'):
        return ParamDef(name, type_, [], special=rest[1:])
    paths = [_tokenize_path(p) for p in rest.split('|')]
    return ParamDef(name, type_, paths, target)


_CACHE = {}


def params_for(rtype):
    """Return {name: ParamDef} for a resource type (including common params)."""
    d = _CACHE.get(rtype)
    if d is not None:
        return d
    d = {}
    for n, s in COMMON.items():
        d[n] = _parse(n, s)
    for n, s in PARAMS.get(rtype, {}).items():
        d[n] = _parse(n, s)
    for n, (items, comps) in COMPOSITE.get(rtype, {}).items():
        d[n] = ParamDef(n, 'composite', [], composite=(
            [_tokenize_path(i) if i != '.' else [] for i in items],
            [(t, [_tokenize_path(p) for p in rel.split('|')]) for t, rel in comps]))
    _CACHE[rtype] = d
    return d
