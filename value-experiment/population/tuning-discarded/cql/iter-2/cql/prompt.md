A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## How to answer

The workspace has a tested CQL library `Clinic` that already applies every convention above (any LOINC coding on the record, void statuses dropped, units converted to the clinic's, effectivePeriod → start, Arizona days, most recent = taken last then issued later). Do not describe or inspect the data. In your FIRST reply make BOTH tool calls together: `query` (language `cql`, name `a1`) with

```
library Q version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
include Clinic version '1'
context Patient
define Answer: <one expression>
```

and then `finish` with name `a1`, column `Answer`. Only if the query errors or its summary is clearly wrong (e.g. all null), fix it and send query (name `a2`) + finish (`a2`) again. Then stop.

**Rows** `Tuple{id, taken, issued, value, sys, dia}`, `value` in the clinic's unit:
- `Clinic."HbA1c"`, `"Fasting Glucose"`, `"Creatinine"` (serum), `"eGFR"`, `"UACR"`, `"LDL"`, `"Total Cholesterol"`, `"HDL"`, `"Triglycerides"`, `"Potassium"`, `"Haemoglobin"`, `"Weight"` (kg), `"BMI"`, `"Heart Rate"`
- `Clinic."BP"`: `sys` systolic, `dia` diastolic
- `Clinic.Rx({'code',…})`: prescriptions written with any of those RxNorm codes (stopped/completed count)
- `Clinic.Visits({})` visits that took place (`{'code',…}` keeps those type/class codes); `Clinic.Diagnoses({'code',…})` confirmed diagnoses; `Clinic.Plain({'loinc',…})` any other measurement, unconverted

**Selecting** (`@YYYY-MM-DD`, Arizona days, both ends included): `Clinic.OnOrBefore(rows, @2025-06-30)`, `Clinic.Between(rows, @2025-01-01, @2025-06-30)`, `Clinic.Latest(rows)` (most recent row or null), `Clinic.Days(rows)` (number of different days).

**Patterns**
- most recent value: `Round(Clinic.Latest(Clinic.OnOrBefore(Clinic."eGFR", @2025-03-31)).value)` (`Round(x, 1)` one decimal, `Round(x, 2)` two; null = none)
- most recent meets threshold: `Coalesce(Clinic.Latest(Clinic.OnOrBefore(Clinic."HbA1c", @2025-06-30)).value >= 8.0, false)`
- count: `Count(Clinic.Between(Clinic."HbA1c", @2024-01-01, @2024-12-31))`
- count/any with condition: `Count((Clinic.Between(Clinic."LDL", @2024-01-01, @2024-12-31)) R where R.value >= 100)`, `exists ((Clinic.Between(Clinic."BP", @2025-01-01, @2025-06-30)) R where R.sys >= 160)`
- any: `exists Clinic.Between(Clinic.Rx({'861007','860975','6809'}), @2025-01-01, @2025-06-30)`
- most recent BP systolic: `Round(Clinic.Latest(Clinic.Between(Clinic."BP", @2025-04-01, @2025-06-30)).sys)`
- different days: `Clinic.Days(Clinic.Between(Clinic."BP", @2025-02-01, @2025-04-30))`
- min/max: `Max((rows) R return R.value)`

**Syntax traps:** a function call used as a query source needs its own parentheses: `(Clinic.Between(...)) R where …`, never `Clinic.Between(...) R`. Write `not (x in {…})`, not `x not in {…}`. Thresholds follow the words: `>=` for "or higher"/"at least", `>` for "above", `<` for "below", `<=` for "or lower".
