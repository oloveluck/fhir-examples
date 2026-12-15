"""Search parameter registry.

Each line in a block is:  code  type  expression  [target types, comma separated]

Expressions are a small FHIRPath-like dialect understood by fhirpath.evaluate():
  a.b.c            - navigate (lists are flattened)
  name[x]          - choice element (all keys starting with `name` + Uppercase)
  name(k=v)        - navigate then keep only items whose key k equals v
  e1|e2            - union

When target types are given for a reference parameter, only references to those
types match (this implements FHIRPath `.where(resolve() is Patient)`).
"""

COMMON = """
_id token id
_lastUpdated date meta.lastUpdated
_tag token meta.tag
_profile uri meta.profile
_security token meta.security
_source uri meta.source
"""

_ADDRESS = """
address string address
address-city string address.city
address-state string address.state
address-postalcode string address.postalCode
address-country string address.country
address-use token address.use
"""

_TELECOM = """
telecom token telecom
phone token telecom(system=phone)
email token telecom(system=email)
"""

RESOURCES = {
    "AllergyIntolerance": """
patient reference patient Patient
clinical-status token clinicalStatus
verification-status token verificationStatus
code token code|reaction.substance
category token category
criticality token criticality
type token type
date date recordedDate
identifier token identifier
recorder reference recorder
asserter reference asserter
onset date reaction.onset
severity token reaction.severity
route token reaction.exposureRoute
manifestation token reaction.manifestation
last-date date lastOccurrence
encounter reference encounter Encounter
""",
    "CarePlan": """
patient reference subject Patient
subject reference subject
category token category
date date period
status token status
intent token intent
encounter reference encounter Encounter
identifier token identifier
care-team reference careTeam CareTeam
goal reference goal Goal
based-on reference basedOn CarePlan
part-of reference partOf CarePlan
replaces reference replaces CarePlan
instantiates-canonical reference instantiatesCanonical
instantiates-uri uri instantiatesUri
activity-code token activity.detail.code
activity-date date activity.detail.scheduled[x]
activity-reference reference activity.reference
performer reference activity.detail.performer
condition reference addresses Condition
""",
    "CareTeam": """
patient reference subject Patient
subject reference subject
status token status
role token participant.role
category token category
date date period
encounter reference encounter Encounter
identifier token identifier
participant reference participant.member
""",
    "Condition": """
patient reference subject Patient
subject reference subject
code token code
category token category
clinical-status token clinicalStatus
verification-status token verificationStatus
encounter reference encounter Encounter
onset-date date onset[x]
abatement-date date abatement[x]
recorded-date date recordedDate
asserted-date date extension(url=http://hl7.org/fhir/StructureDefinition/condition-assertedDate).value[x]
identifier token identifier
severity token severity
body-site token bodySite
evidence token evidence.code
evidence-detail reference evidence.detail
asserter reference asserter
stage token stage.summary
onset-info string onsetString
abatement-string string abatementString
""",
    "Coverage": """
patient reference beneficiary Patient
beneficiary reference beneficiary Patient
identifier token identifier
payor reference payor
policy-holder reference policyHolder
subscriber reference subscriber
status token status
type token type
class-type token class.type
class-value string class.value
dependent string dependent
""",
    "Device": """
patient reference patient Patient
status token status
type token type
identifier token identifier
udi-carrier string udiCarrier.carrierHRF
udi-di string udiCarrier.deviceIdentifier
manufacturer string manufacturer
model string modelNumber
organization reference owner Organization
location reference location Location
device-name string deviceName.name|type.coding.display|type.text
url uri url
""",
    "DiagnosticReport": """
patient reference subject Patient
subject reference subject
category token category
code token code
date date effective[x]
status token status
encounter reference encounter Encounter
identifier token identifier
issued date issued
performer reference performer
result reference result Observation
results-interpreter reference resultsInterpreter
specimen reference specimen Specimen
based-on reference basedOn
conclusion token conclusionCode
media reference media.link Media
""",
    "DocumentReference": """
patient reference subject Patient
subject reference subject
category token category
date date date
period date context.period
status token status
type token type
identifier token identifier|masterIdentifier
encounter reference context.encounter
author reference author
authenticator reference authenticator
custodian reference custodian
contenttype token content.attachment.contentType
format token content.format
language token content.attachment.language
location uri content.attachment.url
description string description
relatesto reference relatesTo.target DocumentReference
relation token relatesTo.code
related reference context.related
facility token context.facilityType
event token context.event
setting token context.practiceSetting
security-label token securityLabel
""",
    "Encounter": """
patient reference subject Patient
subject reference subject
class token class
date date period
discharge-disposition token hospitalization.dischargeDisposition
identifier token identifier
location reference location.location Location
location-period date location.period
status token status
type token type
participant reference participant.individual
practitioner reference participant.individual Practitioner
participant-type token participant.type
service-provider reference serviceProvider Organization
reason-code token reasonCode
reason-reference reference reasonReference
episode-of-care reference episodeOfCare EpisodeOfCare
based-on reference basedOn ServiceRequest
diagnosis reference diagnosis.condition
part-of reference partOf Encounter
account reference account Account
appointment reference appointment Appointment
special-arrangement token hospitalization.specialArrangement
length quantity length
""",
    "Endpoint": """
identifier token identifier
name string name
organization reference managingOrganization Organization
status token status
connection-type token connectionType
payload-type token payloadType
""",
    "Goal": """
patient reference subject Patient
subject reference subject
lifecycle-status token lifecycleStatus
achievement-status token achievementStatus
description token description
target-date date target.dueDate
category token category
identifier token identifier
start-date date startDate
""",
    "HealthcareService": """
identifier token identifier
name string name
active token active
organization reference providedBy Organization
location reference location Location
service-category token category
service-type token type
specialty token specialty
endpoint reference endpoint Endpoint
characteristic token characteristic
program token program
coverage-area reference coverageArea Location
""",
    "Immunization": """
patient reference patient Patient
date date occurrence[x]
status token status
vaccine-code token vaccineCode
identifier token identifier
location reference location Location
lot-number string lotNumber
manufacturer reference manufacturer Organization
performer reference performer.actor
reaction reference reaction.detail Observation
reaction-date date reaction.date
reason-code token reasonCode
reason-reference reference reasonReference
series string protocolApplied.series
status-reason token statusReason
target-disease token protocolApplied.targetDisease
""",
    "Location": """
name string name|alias
""" + _ADDRESS + """
identifier token identifier
status token status
operational-status token operationalStatus
type token type
organization reference managingOrganization Organization
partof reference partOf Location
endpoint reference endpoint Endpoint
""",
    "Media": """
patient reference subject Patient
subject reference subject
identifier token identifier
status token status
type token type
modality token modality
created date created[x]
encounter reference encounter Encounter
operator reference operator
site token bodySite
view token view
device reference device
based-on reference basedOn
""",
    "Medication": """
code token code
identifier token identifier
status token status
form token form
ingredient reference ingredient.itemReference
ingredient-code token ingredient.itemCodeableConcept
manufacturer reference manufacturer Organization
lot-number token batch.lotNumber
expiration-date date batch.expirationDate
""",
    "MedicationDispense": """
patient reference subject Patient
subject reference subject
status token status
type token type
identifier token identifier
medication reference medicationReference Medication
code token medicationCodeableConcept
performer reference performer.actor
prescription reference authorizingPrescription MedicationRequest
receiver reference receiver
destination reference destination Location
responsibleparty reference substitution.responsibleParty
whenhandedover date whenHandedOver
whenprepared date whenPrepared
context reference context
""",
    "MedicationRequest": """
patient reference subject Patient
subject reference subject
status token status
intent token intent
authoredon date authoredOn
encounter reference encounter Encounter
medication reference medicationReference Medication
code token medicationCodeableConcept
identifier token identifier
requester reference requester
priority token priority
category token category
date date dosageInstruction.timing.event
intended-dispenser reference dispenseRequest.performer
intended-performer reference performer
intended-performertype token performerType
""",
    "MedicationStatement": """
patient reference subject Patient
subject reference subject
status token status
code token medicationCodeableConcept
medication reference medicationReference Medication
effective date effective[x]
category token category
context reference context
identifier token identifier
part-of reference partOf
source reference informationSource
""",
    "Observation": """
patient reference subject Patient
subject reference subject
code token code
category token category
status token status
date date effective[x]
encounter reference encounter Encounter
performer reference performer
identifier token identifier
based-on reference basedOn
derived-from reference derivedFrom
has-member reference hasMember
part-of reference partOf
specimen reference specimen Specimen
device reference device
focus reference focus
method token method
data-absent-reason token dataAbsentReason
value-concept token valueCodeableConcept
value-string string valueString
value-date date valueDateTime|valuePeriod
value-quantity quantity valueQuantity
component-code token component.code
component-value-concept token component.valueCodeableConcept
component-value-quantity quantity component.valueQuantity
component-data-absent-reason token component.dataAbsentReason
combo-code token code|component.code
combo-value-concept token valueCodeableConcept|component.valueCodeableConcept
combo-value-quantity quantity valueQuantity|component.valueQuantity
combo-data-absent-reason token dataAbsentReason|component.dataAbsentReason
""",
    "Organization": """
name string name|alias
""" + _ADDRESS + """
identifier token identifier
active token active
type token type
partof reference partOf Organization
endpoint reference endpoint Endpoint
""",
    "Patient": """
identifier token identifier
name string name
family string name.family
given string name.given
birthdate date birthDate
death-date date deceasedDateTime
deceased token deceased[x]
gender token gender
""" + _ADDRESS + _TELECOM + """
general-practitioner reference generalPractitioner
organization reference managingOrganization Organization
link reference link.other
active token active
language token communication.language
race token extension(url=http://hl7.org/fhir/us/core/StructureDefinition/us-core-race).extension.value[x]
ethnicity token extension(url=http://hl7.org/fhir/us/core/StructureDefinition/us-core-ethnicity).extension.value[x]
""",
    "Practitioner": """
identifier token identifier
name string name
family string name.family
given string name.given
""" + _ADDRESS + _TELECOM + """
gender token gender
active token active
communication token communication
""",
    "PractitionerRole": """
practitioner reference practitioner Practitioner
organization reference organization Organization
specialty token specialty
role token code
location reference location Location
service reference healthcareService HealthcareService
endpoint reference endpoint Endpoint
identifier token identifier
active token active
date date period
""" + _TELECOM,
    "Procedure": """
patient reference subject Patient
subject reference subject
code token code
date date performed[x]
status token status
encounter reference encounter Encounter
identifier token identifier
category token category
performer reference performer.actor
location reference location Location
reason-code token reasonCode
reason-reference reference reasonReference
based-on reference basedOn
part-of reference partOf
instantiates-canonical reference instantiatesCanonical
instantiates-uri uri instantiatesUri
""",
    "Provenance": """
target reference target
patient reference target Patient
agent reference agent.who
agent-role token agent.role
agent-type token agent.type
entity reference entity.what
location reference location Location
recorded date recorded
signature-type token signature.type
when date occurred[x]
""",
    "Questionnaire": """
url uri url
name string name
title string title
status token status
version token version
identifier token identifier
code token item.code
date date date
publisher string publisher
subject-type token subjectType
description string description
definition uri item.definition
""",
    "QuestionnaireResponse": """
patient reference subject Patient
subject reference subject
authored date authored
questionnaire reference questionnaire Questionnaire
status token status
identifier token identifier
author reference author
based-on reference basedOn
encounter reference encounter Encounter
part-of reference partOf
source reference source
""",
    "RelatedPerson": """
patient reference patient Patient
name string name
identifier token identifier
gender token gender
birthdate date birthDate
""" + _ADDRESS + _TELECOM + """
active token active
relationship token relationship
""",
    "ServiceRequest": """
patient reference subject Patient
subject reference subject
authored date authoredOn
category token category
code token code
status token status
identifier token identifier
intent token intent
encounter reference encounter Encounter
requester reference requester
performer reference performer
priority token priority
based-on reference basedOn
replaces reference replaces ServiceRequest
requisition token requisition
specimen reference specimen Specimen
occurrence date occurrence[x]
body-site token bodySite
performer-type token performerType
instantiates-canonical reference instantiatesCanonical
instantiates-uri uri instantiatesUri
""",
    "Specimen": """
patient reference subject Patient
subject reference subject
identifier token identifier
accession token accessionIdentifier
type token type
status token status
collected date collection.collected[x]
collector reference collection.collector
bodysite token collection.bodySite
parent reference parent Specimen
container token container.type
container-id token container.identifier
""",
    "ValueSet": """
url uri url
name string name
title string title
status token status
version token version
identifier token identifier
publisher string publisher
date date date
description string description
code token expansion.contains.code|compose.include.concept.code
reference uri compose.include.system
""",
    "CodeSystem": """
url uri url
name string name
title string title
status token status
version token version
identifier token identifier
publisher string publisher
date date date
description string description
code token concept.code
system uri url
content-mode token content
""",
    "Binary": "",
    "Composition": """
patient reference subject Patient
subject reference subject
type token type
category token category
date date date
status token status
identifier token identifier
author reference author
encounter reference encounter Encounter
""",
    "List": """
patient reference subject Patient
subject reference subject
code token code
status token status
item reference entry.item
date date date
identifier token identifier
""",
    "Group": """
identifier token identifier
type token type
code token code
member reference member.entity
actual token actual
""",
    "FamilyMemberHistory": """
patient reference patient Patient
code token condition.code
date date date
status token status
relationship token relationship
identifier token identifier
""",
    "Consent": """
patient reference patient Patient
status token status
category token category
date date dateTime
identifier token identifier
""",
    "Task": """
patient reference for Patient
subject reference for
status token status
intent token intent
code token code
identifier token identifier
owner reference owner
requester reference requester
focus reference focus
based-on reference basedOn
authored-on date authoredOn
modified date lastModified
""",
}


class SearchParam:
    __slots__ = ("code", "type", "expr", "targets", "base")

    def __init__(self, base, code, ptype, expr, targets):
        self.base = base
        self.code = code
        self.type = ptype
        self.expr = expr
        self.targets = targets

    def __repr__(self):
        return "SP(%s.%s %s %s)" % (self.base, self.code, self.type, self.expr)


def _parse_block(base, text):
    out = {}
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        code, ptype, expr = parts[0], parts[1], parts[2]
        targets = parts[3].split(",") if len(parts) > 3 else None
        out[code] = SearchParam(base, code, ptype, expr, targets)
    return out


_COMMON = _parse_block("Resource", COMMON)
_REGISTRY = {rt: _parse_block(rt, txt) for rt, txt in RESOURCES.items()}


def params_for(rtype):
    d = dict(_COMMON)
    d.update(_REGISTRY.get(rtype, {}))
    return d


def get_param(rtype, code):
    p = _REGISTRY.get(rtype, {}).get(code)
    if p is None:
        p = _COMMON.get(code)
    return p


def types_with_param(code):
    return [rt for rt, d in _REGISTRY.items() if code in d]


def all_registered_types():
    return list(_REGISTRY.keys())
