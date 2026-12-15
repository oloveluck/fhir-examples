Alias: $vac = http://example.org/fhir/immunisation/CodeSystem/vaccine
Alias: $nd = http://example.org/fhir/immunisation/CodeSystem/not-done-reason
Alias: $pol = http://example.org/fhir/immunisation/CodeSystem/consent-policy

CodeSystem: VaccineCS
Id: vaccine
* ^url = "http://example.org/fhir/immunisation/CodeSystem/vaccine"
* ^content = #complete
* #hpv "HPV vaccine"
* #td-ipv "Td/IPV vaccine (teenage booster)"
* #menacwy "MenACWY vaccine"
* #flu-inj "Inactivated influenza vaccine (injection)"
* #mmr "MMR vaccine"

CodeSystem: NotDoneCS
Id: not-done-reason
* ^url = "http://example.org/fhir/immunisation/CodeSystem/not-done-reason"
* ^content = #complete
* #refused "Pupil or parent refused on the day"
* #absent "Pupil absent from school"
* #unwell "Pupil unwell on the day"
* #contraindicated "Medical contraindication"

CodeSystem: PolicyCS
Id: consent-policy
* ^url = "http://example.org/fhir/immunisation/CodeSystem/consent-policy"
* ^content = #complete
* #school-immunisation "School-age immunisation programme consent policy"

ValueSet: VaccineVS
Id: vaccine-vs
* include codes from system $vac

ValueSet: NotDoneVS
Id: not-done-vs
* include codes from system $nd

ValueSet: PolicyVS
Id: policy-vs
* include codes from system $pol

ValueSet: ConsentStatusVS
Id: consent-status-vs
* http://hl7.org/fhir/consent-state-codes#active
* http://hl7.org/fhir/consent-state-codes#inactive
* http://hl7.org/fhir/consent-state-codes#entered-in-error

ValueSet: DoseStatusVS
Id: dose-status-vs
* http://hl7.org/fhir/event-status#completed
* http://hl7.org/fhir/event-status#not-done
* http://hl7.org/fhir/event-status#entered-in-error

Invariant: pupil-number
Description: "R1"
Severity: #error
Expression: "identifier.count() = 1 and identifier.all(system = 'http://example.org/fhir/immunisation/pupil-number' and value.matches('^[0-9]{8}$'))"

Invariant: pupil-birth
Description: "R2"
Severity: #error
Expression: "birthDate.exists() implies (birthDate.toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$') and birthDate >= @2004-09-01 and birthDate <= @2022-08-31)"

Invariant: pupil-name
Description: "name has family and given"
Severity: #error
Expression: "name.all(family.exists() and given.exists() and family.length() > 0 and given.all(length() > 0))"

Invariant: pupil-phone
Description: "phone contacts"
Severity: #error
Expression: "telecom.all(system = 'phone' and value.exists())"

Invariant: pupil-school
Description: "school URN"
Severity: #error
Expression: "managingOrganization.exists() and managingOrganization.reference.empty() and managingOrganization.type.empty() and managingOrganization.identifier.exists() and managingOrganization.identifier.system = 'http://example.org/fhir/immunisation/school-urn' and managingOrganization.identifier.value.matches('^[0-9]{6}$')"

Profile: Pupil
Parent: Patient
Id: pupil
* identifier 1..1
* identifier.system 1..1
* identifier.value 1..1
* name 1..1
* name.family 1..1
* name.given 1..*
* gender 1..1
* birthDate 1..1
* telecom 0..2
* telecom.system 1..1
* telecom.value 1..1
* obeys pupil-number
* obeys pupil-birth
* obeys pupil-name
* obeys pupil-phone
* managingOrganization 1..1
* managingOrganization.identifier 1..1
* obeys pupil-school

Invariant: consent-date
Description: "dateTime is a full date"
Severity: #error
Expression: "dateTime.exists() and dateTime.toString().matches('^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$')"

Invariant: consent-patient
Description: "patient is Patient/id"
Severity: #error
Expression: "patient.reference.exists() and patient.reference.startsWith('Patient/')"

Invariant: consent-period
Description: "R3"
Severity: #error
Expression: "provision.period.exists() implies (provision.period.start.exists() and provision.period.end.exists() and provision.period.start.toString().matches('^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$') and provision.period.end.toString().matches('^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$') and provision.period.end >= provision.period.start and provision.period.end <= (provision.period.start + 365 days))"

Invariant: consent-r9
Description: "R9"
Severity: #error
Expression: "(provision.period.start.exists() and dateTime.exists()) implies provision.period.start >= dateTime"

Invariant: consent-distinct
Description: "R4"
Severity: #error
Expression: "provision.code.coding.code.isDistinct()"

Invariant: consent-nosub
Description: "no nested provision"
Severity: #error
Expression: "provision.provision.empty()"

Profile: SchoolConsent
Parent: Consent
Id: school-consent
* status from ConsentStatusVS (required)
* scope = http://terminology.hl7.org/CodeSystem/consentscope#treatment
* scope.coding 1..1
* category 1..1
* category = http://loinc.org#59284-0
* category.coding 1..1
* policyRule 1..1
* policyRule from PolicyVS (required)
* policyRule = $pol#school-immunisation
* policyRule.coding 1..1
* patient 1..1
* dateTime 1..1
* provision 1..1
* provision.type 1..1
* provision.type from http://hl7.org/fhir/consent-provision-type (required)
* provision.code 1..4
* provision.code from VaccineVS (required)
* provision.code.coding 1..1
* provision.code.coding.system 1..1
* provision.code.coding.code 1..1
* provision.period.start 1..1
* provision.period.end 1..1
* provision.provision 0..0
* obeys consent-date
* obeys consent-patient
* obeys consent-period
* obeys consent-distinct
* obeys consent-r9

Invariant: dose-date
Description: "date given is a full date"
Severity: #error
Expression: "occurrence.toString().matches('^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$')"

Invariant: dose-patient
Description: "patient is Patient/id"
Severity: #error
Expression: "patient.reference.exists() and patient.reference.startsWith('Patient/')"

Invariant: dose-r5
Description: "R5"
Severity: #error
Expression: "(status = 'not-done' implies statusReason.exists()) and (status = 'completed' implies statusReason.empty())"

Invariant: dose-r6
Description: "R6"
Severity: #error
Expression: "(status = 'completed' implies lotNumber.exists()) and (status = 'not-done' implies (lotNumber.empty() and doseQuantity.empty()))"

Invariant: dose-lot
Description: "lot 1 to 20 chars"
Severity: #error
Expression: "lotNumber.exists() implies (lotNumber.length() >= 1 and lotNumber.length() <= 20)"

Invariant: dose-number
Description: "R7"
Severity: #error
Expression: "protocolApplied.count() = 1 and protocolApplied.doseNumber.exists() and protocolApplied.doseNumber >= 1 and protocolApplied.doseNumber <= 3"

Invariant: dose-qty
Description: "R8"
Severity: #error
Expression: "doseQuantity.exists() implies (doseQuantity.system = 'http://unitsofmeasure.org' and doseQuantity.code = 'mL' and doseQuantity.value >= 0.1 and doseQuantity.value <= 1.0)"

Profile: Dose
Parent: Immunization
Id: dose
* status from DoseStatusVS (required)
* statusReason from NotDoneVS (required)
* statusReason.coding 1..1
* statusReason.coding.system 1..1
* statusReason.coding.code 1..1
* vaccineCode from VaccineVS (required)
* vaccineCode.coding 1..1
* vaccineCode.coding.system 1..1
* vaccineCode.coding.code 1..1
* patient 1..1
* occurrence[x] 1..1
* occurrence[x] only dateTime
* lotNumber 0..1
* doseQuantity 0..1
* protocolApplied 1..1
* protocolApplied.doseNumber[x] 1..1
* protocolApplied.doseNumber[x] only positiveInt
* protocolApplied.series 0..0
* protocolApplied.authority 0..0
* protocolApplied.targetDisease 0..0
* obeys dose-date
* obeys dose-patient
* obeys dose-r5
* obeys dose-r6
* obeys dose-lot
* obeys dose-number
* obeys dose-qty
