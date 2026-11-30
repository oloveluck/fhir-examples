// Clinic RuleSets: one line per new record. Parameters: patient id, effective (date or dateTime), value(s).
// Usage:  Instance: w1
//         InstanceOf: Observation
//         * insert Weight(<patient-id>, 2026-11-03T09:20:00-05:00, 77.1)

RuleSet: Obs(cat, loinc, pid, when)
* status = #final
* category = http://terminology.hl7.org/CodeSystem/observation-category#{cat}
* code = http://loinc.org#{loinc}
* subject = Reference(Patient/{pid})
* effectiveDateTime = "{when}"

RuleSet: Weight(pid, when, v)
* insert Obs(vital-signs, 29463-7, {pid}, {when})
* valueQuantity = {v} 'kg' "kg"

RuleSet: Height(pid, when, v)
* insert Obs(vital-signs, 8302-2, {pid}, {when})
* valueQuantity = {v} 'cm' "cm"

RuleSet: Temp(pid, when, v)
* insert Obs(vital-signs, 8310-5, {pid}, {when})
* valueQuantity = {v} 'Cel' "Cel"

RuleSet: HR(pid, when, v)
* insert Obs(vital-signs, 8867-4, {pid}, {when})
* valueQuantity = {v} '/min' "/min"

RuleSet: SpO2(pid, when, v)
* insert Obs(vital-signs, 59408-5, {pid}, {when})
* valueQuantity = {v} '%' "%"

RuleSet: BP(pid, when, sys, dia)
* insert Obs(vital-signs, 85354-9, {pid}, {when})
* component[0].code = http://loinc.org#8480-6
* component[0].valueQuantity = {sys} 'mm[Hg]' "mm[Hg]"
* component[1].code = http://loinc.org#8462-4
* component[1].valueQuantity = {dia} 'mm[Hg]' "mm[Hg]"

RuleSet: Glucose(pid, when, v)
* insert Obs(laboratory, 2345-7, {pid}, {when})
* valueQuantity = {v} 'mg/dL' "mg/dL"

RuleSet: A1c(pid, when, v)
* insert Obs(laboratory, 4548-4, {pid}, {when})
* valueQuantity = {v} '%' "%"

RuleSet: Chol(pid, when, v)
* insert Obs(laboratory, 2093-3, {pid}, {when})
* valueQuantity = {v} 'mg/dL' "mg/dL"

RuleSet: Creat(pid, when, v)
* insert Obs(laboratory, 2160-0, {pid}, {when})
* valueQuantity = {v} 'mg/dL' "mg/dL"

RuleSet: K(pid, when, v)
* insert Obs(laboratory, 2823-3, {pid}, {when})
* valueQuantity = {v} 'mmol/L' "mmol/L"
