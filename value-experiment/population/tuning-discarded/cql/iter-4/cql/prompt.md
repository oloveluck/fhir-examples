A clinic asks one question of every patient.

{conventions}

Question: {question}

{answer}

Library `Clinic` already applies all these conventions. Don't inspect the data. In your FIRST reply make both calls at once: `query` (language `cql`, name "a1") with text

```
library Q
using FHIR version '4.0.1'
include Clinic
context Patient
define Answer: <one expression>
```

and `finish` (name "a1", column "Answer"). Nothing else; only if the query errors, fix and redo both as "a2".

Row lists (row `.value` in clinic unit, `.taken`; BP rows `.sys`, `.dia`): `Clinic."HbA1c"`, `"Fasting Glucose"`, `"Creatinine"`, `"eGFR"`, `"UACR"`, `"LDL"`, `"Total Cholesterol"`, `"HDL"`, `"Triglycerides"`, `"Potassium"`, `"Haemoglobin"`, `"Weight"`, `"BMI"`, `"Heart Rate"`, `"BP"`; `Clinic.Rx({'rxnorm',…})` prescriptions written; `Clinic.Visits({})` visits held (or `{'code',…}` of type/class); `Clinic.Diagnoses({'code',…})` confirmed.
Selectors (both ends included): `Clinic.OnOrBefore(rows, @2025-03-31)`, `Clinic.Between(rows, a, b)`, `Clinic.Latest(rows)` (row or null), `Clinic.Days(rows)` (count of different days).

```
Round(Clinic.Latest(Clinic.OnOrBefore(Clinic."eGFR", @2025-03-31)).value)   // null = none; Round(x, 1) for 1 decimal
Coalesce(Clinic.Latest(Clinic.OnOrBefore(Clinic."HbA1c", @2025-06-30)).value >= 8.0, false)
Count((Clinic.Between(Clinic."LDL", @2024-01-01, @2024-12-31)) R where R.value >= 100)
exists ((Clinic.Between(Clinic."BP", @2025-01-01, @2025-06-30)) R where R.sys >= 160)
exists Clinic.Between(Clinic.Rx({'861007','6809'}), @2025-01-01, @2025-06-30)
Clinic.Days(Clinic.Between(Clinic."BP", @2025-02-01, @2025-04-30))
Max((rows) R return R.value)
```
A function call as a query source needs its own parentheses: `(Clinic.Between(…)) R where …`. "or higher"/"at least" `>=`, "above" `>`, "below" `<`, "or lower" `<=`.
