// A small guide written new: a clinic follows patients who measure their blood pressure at home.
// Nothing below is in a published guide; the language `diary.rkt` is written in is derived from it.

Alias: $loinc = http://loinc.org
Alias: $ucum = http://unitsofmeasure.org
Alias: $category = http://terminology.hl7.org/CodeSystem/observation-category

CodeSystem: MeasuringArm
Id: measuring-arm
Title: "The arm a reading was taken on"
* #left "Left arm"
* #right "Right arm"

ValueSet: MeasuringArms
Id: measuring-arms
Title: "Arms"
* include codes from system MeasuringArm

Extension: Arm
Id: arm
Title: "Arm"
Description: "The arm the cuff was on."
* value[x] only code
* valueCode 1..1
* valueCode from MeasuringArms (required)

Profile: DiaryPatient
Parent: Patient
Id: diary-patient
Title: "A patient who keeps a diary"
Description: "A patient enrolled in home measurement: known by the clinic's number and by name."
* identifier 1..* MS
* identifier ^slicing.discriminator.type = #value
* identifier ^slicing.discriminator.path = "system"
* identifier ^slicing.rules = #open
* identifier contains clinicNumber 1..1 MS
* identifier[clinicNumber].system = "http://example.org/homebp/clinic-number" (exactly)
* identifier[clinicNumber].value 1..1
* name 1..* MS
* name.family 1..1
* birthDate 1..1 MS

Invariant: home-bp-1
Description: "The systolic pressure is above the diastolic."
Severity: #error
Expression: "component.where(code.coding.code = '8480-6').value.ofType(Quantity).value > component.where(code.coding.code = '8462-4').value.ofType(Quantity).value"

Profile: HomeReading
Parent: Observation
Id: home-reading
Title: "A blood pressure reading taken at home"
Description: "One reading from a patient's diary: both pressures in mm[Hg], when it was taken, and on which arm."
* obeys home-bp-1
* status = #final (exactly)
* category 1..1
* category = $category#vital-signs
* code = $loinc#85354-9
* subject 1..1 MS
* subject only Reference(DiaryPatient)
* effective[x] 1..1 MS
* effective[x] only dateTime
* extension contains Arm named arm 0..1 MS
* component 2..* MS
* component ^slicing.discriminator.type = #pattern
* component ^slicing.discriminator.path = "code"
* component ^slicing.rules = #closed
* component contains systolic 1..1 MS and diastolic 1..1 MS and pulse 0..1 MS
* component[systolic].code = $loinc#8480-6
* component[systolic].value[x] 1..1
* component[systolic].value[x] only Quantity
* component[systolic].valueQuantity.value 1..1
* component[systolic].valueQuantity.unit = "mmHg" (exactly)
* component[systolic].valueQuantity.unit 1..1
* component[systolic].valueQuantity.system = $ucum (exactly)
* component[systolic].valueQuantity.system 1..1
* component[systolic].valueQuantity.code = #mm[Hg] (exactly)
* component[systolic].valueQuantity.code 1..1
* component[diastolic].code = $loinc#8462-4
* component[diastolic].value[x] 1..1
* component[diastolic].value[x] only Quantity
* component[diastolic].valueQuantity.value 1..1
* component[diastolic].valueQuantity.unit = "mmHg" (exactly)
* component[diastolic].valueQuantity.unit 1..1
* component[diastolic].valueQuantity.system = $ucum (exactly)
* component[diastolic].valueQuantity.system 1..1
* component[diastolic].valueQuantity.code = #mm[Hg] (exactly)
* component[diastolic].valueQuantity.code 1..1
* component[pulse].code = $loinc#8867-4
* component[pulse].value[x] 1..1
* component[pulse].value[x] only Quantity
* component[pulse].valueQuantity.value 1..1
* component[pulse].valueQuantity.unit = "beats/minute" (exactly)
* component[pulse].valueQuantity.unit 1..1
* component[pulse].valueQuantity.system = $ucum (exactly)
* component[pulse].valueQuantity.system 1..1
* component[pulse].valueQuantity.code = #/min (exactly)
* component[pulse].valueQuantity.code 1..1
