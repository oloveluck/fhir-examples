Profile: Pupil
Parent: Patient
Id: pupil
Description: "A pupil of the school. A pupil SHALL have a birth date."

Profile: Dose
Parent: Immunization
Id: dose
Description: "A vaccination given at school. A pupil SHALL NOT have two completed doses of one vaccine. A completed dose SHALL state when it was given."

Instance: dose-count
InstanceOf: OperationDefinition
Usage: #definition
* url = "http://example.org/school/OperationDefinition/dose-count"
* name = "DoseCount"
* status = #draft
* kind = #operation
* code = #dose-count
* description = "How many doses a pupil has had."
* resource = #Patient
* system = false
* type = false
* instance = true
* parameter[0].name = #count
* parameter[0].use = #out
* parameter[0].min = 1
* parameter[0].max = "1"
* parameter[0].type = #integer

Instance: ann
InstanceOf: Pupil
Usage: #example
* name.family = "Ng"
* birthDate = "2015-03-01"

Instance: d1
InstanceOf: Dose
Usage: #example
* status = #completed
* vaccineCode = http://hl7.org/fhir/sid/cvx#03
* patient = Reference(Patient/ann)
* occurrenceDateTime = "2021-09-01"
