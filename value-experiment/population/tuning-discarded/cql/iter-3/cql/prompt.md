A clinic asks one question of every patient.

{conventions}

Question: {question}

{answer}

Library `Clinic` already applies every convention (any LOINC coding, void records dropped, clinic units, period start, Arizona days, most recent = taken last then issued later). Don't inspect the data. In your FIRST response make both calls together: `query` (language `cql`, name "a1") with

```
library Q version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
include Clinic version '1'
context Patient
define Answer: <one expression>
```

then `finish` (name "a1", column "Answer"). Nothing else; only if the query errors, fix and redo both as "a2".

Row lists (rows have `taken`, `value` in clinic unit; BP rows `sys`, `dia`): `Clinic."HbA1c"`, `"Fasting Glucose"`, `"Creatinine"`, `"eGFR"`, `"UACR"`, `"LDL"`, `"Total Cholesterol"`, `"HDL"`, `"Triglycerides"`, `"Potassium"`, `"Haemoglobin"`, `"Weight"`, `"BMI"`, `"Heart Rate"`, `"BP"`; `Clinic.Rx({'rxnorm',…})` prescriptions written; `Clinic.Visits({})` visits that took place (or `{'code',…}` of type/class); `Clinic.Diagnoses({'code',…})` confirmed; `Clinic.Plain({'loinc',…})` other, unconverted.
Selectors (dates `@YYYY-MM-DD`, both ends included): `Clinic.OnOrBefore(rows, d)`, `Clinic.Between(rows, a, b)`, `Clinic.Latest(rows)` (row or null), `Clinic.Days(rows)` (different days).

```
Round(Clinic.Latest(Clinic.OnOrBefore(Clinic."eGFR", @2025-03-31)).value)   // null = none; Round(x, 1) / Round(x, 2) for decimals
Coalesce(Clinic.Latest(Clinic.OnOrBefore(Clinic."HbA1c", @2025-06-30)).value >= 8.0, false)
Count(Clinic.Between(Clinic."HbA1c", @2024-01-01, @2024-12-31))
Count((Clinic.Between(Clinic."LDL", @2024-01-01, @2024-12-31)) R where R.value >= 100)
exists ((Clinic.Between(Clinic."BP", @2025-01-01, @2025-06-30)) R where R.sys >= 160)
exists Clinic.Between(Clinic.Rx({'861007','6809'}), @2025-01-01, @2025-06-30)
Round(Clinic.Latest(Clinic.Between(Clinic."BP", @2025-04-01, @2025-06-30)).sys)
Clinic.Days(Clinic.Between(Clinic."BP", @2025-02-01, @2025-04-30))
Max((rows) R return R.value)
```
A function call as a query source needs its own parentheses: `(Clinic.Between(…)) R where …`. Write `not (x in {…})`. Threshold side: "or higher"/"at least" `>=`, "above" `>`, "below" `<`, "or lower" `<=`.
