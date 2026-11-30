A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## How to answer (usually 2 tool calls: one `query`, then `finish`)

The workspace has a tested CQL library `Clinic` that already applies every convention above: LOINC codes (any coding on the record), void statuses dropped, unit conversion to the clinic's unit, effectivePeriod → its start, Arizona days, "most recent" = taken last, then issued later. Do not call `describe` or inspect data first; write the query directly:

```
library Q version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
include Clinic version '1'
context Patient
define Answer: <one expression>
```

then `finish` with the query's `name` and column `Answer`. Keep to the one `Answer` define (every define becomes a column in the output).

**Rows.** Every list below is a list of rows `Tuple{id, taken, issued, value, sys, dia}`; `value` is in the clinic's unit.
- Measurements: `Clinic."HbA1c"`, `Clinic."Fasting Glucose"`, `Clinic."Creatinine"` (serum creatinine), `Clinic."eGFR"`, `Clinic."UACR"`, `Clinic."LDL"`, `Clinic."Total Cholesterol"`, `Clinic."HDL"`, `Clinic."Triglycerides"`, `Clinic."Potassium"`, `Clinic."Haemoglobin"`, `Clinic."Weight"` (kg), `Clinic."BMI"`, `Clinic."Heart Rate"`.
- `Clinic."BP"`: blood pressure readings; `sys` systolic, `dia` diastolic (`value` = systolic).
- `Clinic.Rx({'code1','code2'})`: prescriptions written with any of those RxNorm codes (taken = authoredOn; stopped/completed count).
- `Clinic.Visits({})`: visits that took place (taken = start); `Clinic.Visits({'code',…})` keeps only those Encounter type/class codes.
- `Clinic.Diagnoses({'code',…})`: confirmed diagnoses (taken = recordedDate).
- Another LOINC code with no conversion: `Clinic.Plain({'code',…})`.

**Selecting** (dates are `@YYYY-MM-DD`, Arizona days, both ends included):
- `Clinic.OnOrBefore(rows, @2025-06-30)`, `Clinic.Between(rows, @2025-01-01, @2025-06-30)`
- `Clinic.Latest(rows)` → the most recent row (null if none)
- `Clinic.Days(rows)` → number of different days

**Patterns**
- most recent value: `Round(Clinic.Latest(Clinic.OnOrBefore(Clinic."eGFR", @2025-03-31)).value)` (`Round(x, 1)` for one decimal; null → "none")
- most recent meets a threshold: `Coalesce(Clinic.Latest(Clinic.OnOrBefore(Clinic."HbA1c", @2025-06-30)).value >= 8.0, false)`
- count: `Count(Clinic.Between(Clinic."HbA1c", @2024-01-01, @2024-12-31))` (0 when none)
- count/any with a condition: `Count((Clinic.Between(Clinic."LDL", @2024-01-01, @2024-12-31)) R where R.value >= 100)`, `exists ((Clinic.Between(Clinic."BP", @2025-01-01, @2025-06-30)) R where R.sys >= 160)`
- any at all: `exists Clinic.Between(Clinic.Rx({'861007','860975','6809'}), @2025-01-01, @2025-06-30)`
- most recent BP's systolic: `Round(Clinic.Latest(Clinic.Between(Clinic."BP", @2025-04-01, @2025-06-30)).sys)`
- different days: `Clinic.Days(Clinic.Between(Clinic."BP", @2025-02-01, @2025-04-30))`
- min/max/mean: `Max((rows) R return R.value)`; earliest: `First((rows) R sort by taken)`

**Syntax traps of this engine:** a function call used as a query source must be wrapped in its own parentheses before the alias: `(Clinic.Between(...)) R where …`, never `Clinic.Between(...) R`. Write `not (x in {…})`, not `x not in {…}`. Thresholds follow the question's words (`>=` for "or higher", `<` for "below").

Check the query's `summary` (counts over all patients) looks plausible, then `finish`.
