Alias: $lab = http://example.org/fhir/labresults/CodeSystem/lab-test
Alias: $flag = http://example.org/fhir/labresults/CodeSystem/flag
Alias: $mrn = http://example.org/fhir/labresults/mrn
Alias: $sct = http://snomed.info/sct
Alias: $obscat = http://terminology.hl7.org/CodeSystem/observation-category
Alias: $dar = http://terminology.hl7.org/CodeSystem/data-absent-reason
Alias: $ucum = http://unitsofmeasure.org

CodeSystem: LabTest
Id: lab-test
* ^caseSensitive = true
* ^content = #complete
* #GLU "Glucose"
* #HGB "Hemoglobin"
* #K "Potassium"
* #NA "Sodium"
* #TSH "Thyroid stimulating hormone"
* #HBA1C "Hemoglobin A1c"

CodeSystem: Flag
Id: flag
* ^caseSensitive = true
* ^content = #complete
* #L "Below reference range"
* #N "Within reference range"
* #H "Above reference range"
* #C "Critical value"

ValueSet: LabTestVS
Id: lab-test-vs
* include codes from system LabTest

ValueSet: FlagVS
Id: flag-vs
* include codes from system Flag

ValueSet: AbsentVS
Id: absent-vs
* $dar#not-performed
* $dar#error

ValueSet: GenderVS
Id: gender-vs
* http://hl7.org/fhir/administrative-gender#male
* http://hl7.org/fhir/administrative-gender#female
* http://hl7.org/fhir/administrative-gender#other
* http://hl7.org/fhir/administrative-gender#unknown

ValueSet: SrStatusVS
Id: sr-status-vs
* http://hl7.org/fhir/request-status#active
* http://hl7.org/fhir/request-status#completed
* http://hl7.org/fhir/request-status#revoked

ValueSet: PriorityVS
Id: priority-vs
* http://hl7.org/fhir/request-priority#routine
* http://hl7.org/fhir/request-priority#urgent
* http://hl7.org/fhir/request-priority#stat

ValueSet: ObsStatusVS
Id: obs-status-vs
* http://hl7.org/fhir/observation-status#preliminary
* http://hl7.org/fhir/observation-status#final
* http://hl7.org/fhir/observation-status#corrected
* http://hl7.org/fhir/observation-status#cancelled

// ---------- invariants
Invariant: lab-mrn-value
Description: "MRN is a non-empty string"
Severity: #error
Expression: "identifier.value.exists() and identifier.value.matches('.*[^ \\t\\r\\n].*')"

Invariant: lab-family
Description: "family is a non-empty string"
Severity: #error
Expression: "family.exists() and family.matches('.*[^ \\t\\r\\n].*')"

Invariant: lab-telecom-value
Description: "telecom value is non-empty, system is phone or email"
Severity: #error
Expression: "value.exists() and value.matches('.*[^ \\t\\r\\n].*') and system.exists() and (system = 'phone' or system = 'email')"

Invariant: lab-birth-full
Description: "birthDate is a full date"
Severity: #error
Expression: "birthDate.exists() and birthDate.toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$')"

Invariant: lab-death-full
Description: "deceasedDateTime is a full date"
Severity: #error
Expression: "deceased.exists() implies (deceased.ofType(dateTime).exists() and deceased.ofType(dateTime).toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$'))"

Invariant: lab-r1
Description: "R1: deceasedDateTime is not before birthDate"
Severity: #error
Expression: "deceased.ofType(dateTime).exists() implies (deceased.ofType(dateTime).toString() >= birthDate.toString())"

Invariant: lab-sr-code
Description: "ServiceRequest code is one coding of the lab-test list"
Severity: #error
Expression: "code.coding.count() = 1 and code.coding.system = 'http://example.org/fhir/labresults/CodeSystem/lab-test' and code.coding.code.matches('^(GLU|HGB|K|NA|TSH|HBA1C)$')"

Invariant: lab-sr-category
Description: "ServiceRequest category is exactly one coding SNOMED 108252007"
Severity: #error
Expression: "category.count() = 1 and category.coding.count() = 1 and category.coding.system = 'http://snomed.info/sct' and category.coding.code = '108252007'"

Invariant: lab-sr-subject
Description: "subject is Patient/id"
Severity: #error
Expression: "subject.reference.exists() and subject.reference.matches('^Patient/[A-Za-z0-9.-]+$')"

Invariant: lab-sr-dates
Description: "authoredOn and occurrence are full dates, R2"
Severity: #error
Expression: "authoredOn.exists() and authoredOn.toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$') and (occurrence.exists() implies (occurrence.ofType(dateTime).exists() and occurrence.ofType(dateTime).toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$') and occurrence.ofType(dateTime).toString() >= authoredOn.toString()))"

Invariant: lab-sr-r3
Description: "R3: stat priority needs a note"
Severity: #error
Expression: "priority.exists().not() or (priority != 'stat') or note.text.exists()"

Invariant: lab-sr-note
Description: "note has text"
Severity: #error
Expression: "note.count() <= 1 and (note.exists() implies note.text.exists())"

Invariant: lab-obs-code
Description: "Observation code is one coding of the lab-test list"
Severity: #error
Expression: "code.coding.count() = 1 and code.coding.system = 'http://example.org/fhir/labresults/CodeSystem/lab-test' and code.coding.code.matches('^(GLU|HGB|K|NA|TSH|HBA1C)$')"

Invariant: lab-obs-category
Description: "Observation category is exactly one coding laboratory"
Severity: #error
Expression: "category.count() = 1 and category.coding.count() = 1 and category.coding.system = 'http://terminology.hl7.org/CodeSystem/observation-category' and category.coding.code = 'laboratory'"

Invariant: lab-obs-refs
Description: "subject is Patient/id, basedOn is one ServiceRequest/id"
Severity: #error
Expression: "subject.reference.exists() and subject.reference.matches('^Patient/[A-Za-z0-9.-]+$') and basedOn.count() = 1 and basedOn.reference.matches('^ServiceRequest/[A-Za-z0-9.-]+$')"

Invariant: lab-obs-date
Description: "effectiveDateTime is a full date"
Severity: #error
Expression: "effective.ofType(dateTime).exists() and effective.ofType(dateTime).toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}$')"

Invariant: lab-r4
Description: "R4: exactly one of value and dataAbsentReason"
Severity: #error
Expression: "value.exists() xor dataAbsentReason.exists()"

Invariant: lab-r5
Description: "R5: cancelled has no value; final/corrected has no absent reason"
Severity: #error
Expression: "(status = 'cancelled' implies value.exists().not()) and ((status = 'final' or status = 'corrected') implies dataAbsentReason.exists().not())"

Invariant: lab-quantity
Description: "R6, R7: value 0..1000, UCUM system, unit of the test"
Severity: #error
Expression: "value.exists() implies (value.ofType(Quantity).exists() and value.ofType(Quantity).value.exists() and (value.ofType(Quantity).value >= 0) and (value.ofType(Quantity).value <= 1000) and value.ofType(Quantity).system = 'http://unitsofmeasure.org' and value.ofType(Quantity).code.exists() and ((code.coding.code = 'GLU' and value.ofType(Quantity).code = 'mmol/L') or (code.coding.code = 'K' and value.ofType(Quantity).code = 'mmol/L') or (code.coding.code = 'NA' and value.ofType(Quantity).code = 'mmol/L') or (code.coding.code = 'HGB' and value.ofType(Quantity).code = 'g/dL') or (code.coding.code = 'TSH' and value.ofType(Quantity).code = 'm[IU]/L') or (code.coding.code = 'HBA1C' and value.ofType(Quantity).code = '%')))"

Invariant: lab-absent
Description: "dataAbsentReason is one coding of not-performed or error"
Severity: #error
Expression: "dataAbsentReason.exists() implies (dataAbsentReason.coding.count() = 1 and dataAbsentReason.coding.system = 'http://terminology.hl7.org/CodeSystem/data-absent-reason' and dataAbsentReason.coding.code.matches('^(not-performed|error)$'))"

Invariant: lab-flag
Description: "interpretation is one coding of the flag list"
Severity: #error
Expression: "interpretation.exists() implies (interpretation.count() = 1 and interpretation.coding.count() = 1 and interpretation.coding.system = 'http://example.org/fhir/labresults/CodeSystem/flag' and interpretation.coding.code.matches('^(L|N|H|C)$'))"

Invariant: lab-issued
Description: "R8: issued is a UTC instant, its day not before effectiveDateTime"
Severity: #error
Expression: "issued.exists() and issued.toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]+)?Z$') and issued.toString().substring(0,10) >= effective.ofType(dateTime).toString()"

// ---------- profiles
Invariant: lab-r9
Description: "R9: interpretation only with a value"
Severity: #error
Expression: "interpretation.exists() implies value.exists()"

Profile: LabPatient
Parent: Patient
Id: lab-patient
Description: "A person the laboratory reports results for."
* identifier 1..1
* identifier.system 1..1
* identifier.system = $mrn
* identifier.value 1..1
* identifier obeys lab-mrn-value
* active 0..1
* name 1..1
* name.family 1..1
* name obeys lab-family
* name.given 0..3
* gender 1..1
* gender from GenderVS (required)
* birthDate 1..1
* deceased[x] only dateTime
* telecom 0..2
* telecom.system 1..1
* telecom.value 1..1
* telecom obeys lab-telecom-value
* obeys lab-birth-full
* obeys lab-death-full
* obeys lab-r1

Profile: LabServiceRequest
Parent: ServiceRequest
Id: lab-service-request
Description: "One laboratory test ordered for one patient."
* status from SrStatusVS (required)
* intent = #order
* category 1..1
* category obeys lab-sr-category
* code 1..1
* code obeys lab-sr-code
* subject 1..1
* subject only Reference(Patient)
* subject obeys lab-sr-subject
* authoredOn 1..1
* occurrence[x] only dateTime
* priority from PriorityVS (required)
* note 0..1
* obeys lab-sr-dates
* obeys lab-sr-r3
* obeys lab-sr-note

Profile: LabObservation
Parent: Observation
Id: lab-observation
Description: "The result of one ordered test."
* status from ObsStatusVS (required)
* category 1..1
* category obeys lab-obs-category
* code 1..1
* code obeys lab-obs-code
* subject 1..1
* subject only Reference(Patient)
* basedOn 1..1
* basedOn only Reference(ServiceRequest)
* obeys lab-obs-refs
* effective[x] 1..1
* effective[x] only dateTime
* obeys lab-obs-date
* value[x] 0..1
* value[x] only Quantity
* dataAbsentReason 0..1
* interpretation 0..1
* issued 1..1
* obeys lab-issued
* obeys lab-r4
* obeys lab-r5
* obeys lab-quantity
* obeys lab-absent
* obeys lab-flag
* obeys lab-r9
