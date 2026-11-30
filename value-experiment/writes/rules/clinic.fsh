// The clinic's rules (../material/RULES.md) as one profile of Observation: what a profile can
// state of them, an invariant to a rule and one to each row of the rules' table. Both validating
// arms of experiment B are held to it; neither is shown it. Written by hand from RULES.md
// (PROTOCOL.md, "B and C are run": the rules as profiles) before any arm ran.
Alias: $loinc = http://loinc.org
Alias: $ucum = http://unitsofmeasure.org

Profile: ClinicObservation
Parent: Observation
Id: clinic-observation
Title: "A measurement the clinic records"
Description: "An Observation as the clinic's rules write it."
* category 1..*
* subject 1..1
* subject only Reference(Patient)
* effective[x] 1..1
* effective[x] only dateTime
* obeys clinic-status and clinic-systems and clinic-code and clinic-vital and clinic-laboratory and clinic-time
* obeys clinic-blood-pressure
* obeys clinic-weight
* obeys clinic-height
* obeys clinic-temperature
* obeys clinic-heart-rate
* obeys clinic-spo2
* obeys clinic-glucose
* obeys clinic-hba1c
* obeys clinic-cholesterol
* obeys clinic-creatinine
* obeys clinic-potassium

Invariant: clinic-status
Description: "A record's status is final, corrected or entered-in-error (rule 7)."
Severity: #error
Expression: "status = 'final' or status = 'corrected' or status = 'entered-in-error'"

Invariant: clinic-systems
Description: "Every code is written with its system (rule 2)."
Severity: #error
Expression: "(code.coding | category.coding | component.code.coding).all(system.exists() and code.exists())"

Invariant: clinic-code
Description: "The measurement is one of the eleven the clinic records, as its LOINC code with system http://loinc.org (rule 1)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org').count() = 1 and code.coding.where(system = 'http://loinc.org').code in ('29463-7' | '8302-2' | '8310-5' | '8867-4' | '59408-5' | '2345-7' | '4548-4' | '2093-3' | '2160-0' | '2823-3' | '85354-9')"

Invariant: clinic-vital
Description: "A vital sign carries the category vital-signs, system http://terminology.hl7.org/CodeSystem/observation-category (rule 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code in ('29463-7' | '8302-2' | '8310-5' | '8867-4' | '59408-5' | '85354-9')).exists() implies category.coding.where(system = 'http://terminology.hl7.org/CodeSystem/observation-category' and code = 'vital-signs').exists()"

Invariant: clinic-laboratory
Description: "A laboratory result carries the category laboratory, system http://terminology.hl7.org/CodeSystem/observation-category (rule 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code in ('2345-7' | '4548-4' | '2093-3' | '2160-0' | '2823-3')).exists() implies category.coding.where(system = 'http://terminology.hl7.org/CodeSystem/observation-category' and code = 'laboratory').exists()"

Invariant: clinic-time
Description: "A record's time is a date alone, or a clinic time with seconds :00 and offset -05:00 (rule 3)."
Severity: #error
Expression: "effective.ofType(dateTime).toString().matches('^[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}:00-05:00)?$')"

Invariant: clinic-blood-pressure
Description: "A blood pressure is one record with no value of its own and exactly two components, systolic 8480-6 and diastolic 8462-4, each a whole number in mm[Hg] with system http://unitsofmeasure.org (rule 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '85354-9').exists() implies (value.empty() and component.count() = 2 and component.where(code.coding.where(system = 'http://loinc.org' and code = '8480-6').exists()).count() = 1 and component.where(code.coding.where(system = 'http://loinc.org' and code = '8462-4').exists()).count() = 1 and component.all(value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'mm[Hg]' and unit.exists() and value.exists() and value = value.round(0)).exists()))"

Invariant: clinic-weight
Description: "Body weight (29463-7) is recorded in kg (UCUM code kg, system http://unitsofmeasure.org), with at most 1 decimal, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '29463-7').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'kg' and unit.exists() and value.exists() and value = value.round(1)).exists())"

Invariant: clinic-height
Description: "Body height (8302-2) is recorded in cm (UCUM code cm, system http://unitsofmeasure.org), a whole number, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '8302-2').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'cm' and unit.exists() and value.exists() and value = value.round(0)).exists())"

Invariant: clinic-temperature
Description: "Body temperature (8310-5) is recorded in Cel (UCUM code Cel, system http://unitsofmeasure.org), with at most 1 decimal, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '8310-5').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'Cel' and unit.exists() and value.exists() and value = value.round(1)).exists())"

Invariant: clinic-heart-rate
Description: "Heart rate (8867-4) is recorded in /min (UCUM code /min, system http://unitsofmeasure.org), a whole number, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '8867-4').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = '/min' and unit.exists() and value.exists() and value = value.round(0)).exists())"

Invariant: clinic-spo2
Description: "Oxygen saturation (59408-5) is recorded in % (UCUM code %, system http://unitsofmeasure.org), a whole number, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '59408-5').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = '%' and unit.exists() and value.exists() and value = value.round(0)).exists())"

Invariant: clinic-glucose
Description: "Glucose (2345-7) is recorded in mg/dL (UCUM code mg/dL, system http://unitsofmeasure.org), a whole number, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '2345-7').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'mg/dL' and unit.exists() and value.exists() and value = value.round(0)).exists())"

Invariant: clinic-hba1c
Description: "Hemoglobin A1c (4548-4) is recorded in % (UCUM code %, system http://unitsofmeasure.org), with at most 1 decimal, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '4548-4').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = '%' and unit.exists() and value.exists() and value = value.round(1)).exists())"

Invariant: clinic-cholesterol
Description: "Total cholesterol (2093-3) is recorded in mg/dL (UCUM code mg/dL, system http://unitsofmeasure.org), a whole number, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '2093-3').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'mg/dL' and unit.exists() and value.exists() and value = value.round(0)).exists())"

Invariant: clinic-creatinine
Description: "Creatinine (2160-0) is recorded in mg/dL (UCUM code mg/dL, system http://unitsofmeasure.org), with at most 2 decimals, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '2160-0').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'mg/dL' and unit.exists() and value.exists() and value = value.round(2)).exists())"

Invariant: clinic-potassium
Description: "Potassium (2823-3) is recorded in mmol/L (UCUM code mmol/L, system http://unitsofmeasure.org), with at most 1 decimal, with no components (rules 1 and 2)."
Severity: #error
Expression: "code.coding.where(system = 'http://loinc.org' and code = '2823-3').exists() implies (component.empty() and value.ofType(Quantity).where(system = 'http://unitsofmeasure.org' and code = 'mmol/L' and unit.exists() and value.exists() and value = value.round(1)).exists())"
