// The diary's first entries written in FHIR Shorthand, beside diary.rkt (the same in the guide's
// own language). Each reading writes its two numbers and nothing the profile settles: the
// compiler gives the category, the code, each component's code and the unit of each pressure.
// Checked with: raco fsh check fsh-examples --context guide

Instance: ann
InstanceOf: DiaryPatient
Usage: #example
Title: "A patient who keeps a diary"
* identifier[clinicNumber].value = "A-17"
* name.family = "Chalmers"
* name.given = "Ann"
* birthDate = "1974-12-25"

Instance: ann-morning
InstanceOf: HomeReading
Usage: #example
Title: "A morning reading"
* subject = Reference(ann)
* effectiveDateTime = "2026-12-01T07:30:00Z"
* extension[arm].valueCode = #left
* component[systolic].valueQuantity.value = 128
* component[diastolic].valueQuantity.value = 82
