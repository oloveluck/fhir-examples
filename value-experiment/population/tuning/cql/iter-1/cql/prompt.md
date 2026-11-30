A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## How to answer (aim: one `query`, then `finish`)

The records are a FHIR R4 store. A library `Clinic` is installed that already applies every convention above: Arizona days, void statuses (entered-in-error, cancelled), every LOINC code of a measurement on any coding, `effectivePeriod` start, latest-by-time with later `issued` on ties, unit conversions. Use it; do not re-implement these, and do not `describe` the data first — just write the query:

```
library Q version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
include Clinic version '1' called C
context Patient
define L: C.Latest(C.ObsUpTo(C.HbA1c, @2025-06-30))
define A: Coalesce(C.HbA1cPct(L) >= 8.0, false)
```
Call `query` with `language: "cql"`, `name: "a"` (a name must not be `r` plus digits), then `finish` with `name: "a"`, `column: "A"`. Days are `Date` literals (`@2025-06-30`); both ends of a range are included.

Clinic API (`C.` prefix):
- Code lists: `HbA1c FastingGlucose Creatinine EGFR UACR LDL TotalChol HDL Trig Potassium Haemoglobin Weight BMI HeartRate BP`; `Systolic` ('8480-6'), `Diastolic` ('8462-4'). Codes the question gives are a list literal: `{'861007','6809'}`.
- Observations: `Obs(codes)` all valid; `ObsIn(codes, fromDay, toDay)`; `ObsUpTo(codes, lastDay)` (on or before). `Latest(list)`, `Earliest(list)` → one Observation or null. `Moment(O)` DateTime taken; `AZDate(dt)` its Arizona Date.
- Values in the clinic's unit (Decimal): `HbA1cPct GlucoseMgdl CreatMgdl UACRMgg CholMgdl` (LDL, total, HDL) `TrigMgdl HbGdl WeightKg`; `Num(O)` the number as recorded, for measures with one unit (eGFR, potassium, BMI, heart rate). Blood pressure: `Comp(O, C.Systolic)` / `Comp(O, C.Diastolic)` on a `BP` reading.
- Prescriptions (MedicationRequest, by authoredOn): `Rx(codes)`, `RxIn(codes, fromDay, toDay)`, `RxWritten(M)`.
- Visits (Encounter that took place, by period start): `Visits()`, `VisitsIn(fromDay, toDay)`, `VisitStart(E)`.
- Diagnoses (confirmed Condition, by recordedDate): `Dx(codes)`, `DxIn(codes, fromDay, toDay)`, `DxUpTo(codes, lastDay)`, `DxRecorded(C)`.
- `AgeOn(day)` age in whole years.

Patterns (a function call used as a query source MUST be in parentheses: `(C.ObsIn(...)) O where …`):
- latest value: `define A: Round(C.CholMgdl(C.Latest(C.ObsUpTo(C.LDL, @2025-09-30))))` — `Round(x, 1)` / `Round(x, 2)` for decimals; no result gives null = "none".
- any in period: `define A: exists ((C.ObsIn(C.BP, @2025-01-01, @2025-06-30)) O where C.Comp(O, C.Systolic) >= 160)`
- count: `define A: Count((C.ObsIn(C.FastingGlucose, @2024-07-01, @2025-06-30)) O where C.GlucoseMgdl(O) >= 126)`
- distinct days: `define A: Count(distinct ((C.ObsIn(C.BP, @2025-02-01, @2025-04-30)) O return C.AZDate(C.Moment(O))))`
- prescriptions: `define A: exists C.RxIn({'861007','860975','6809'}, @2025-01-01, @2025-06-30)`

Answer types: yes/no → Boolean, never null (wrap a threshold on a latest value in `Coalesce(…, false)`); number → Decimal/Integer, null for "none"; counts → `Count(...)` (0 when none). Check the result's `summary` (no errors, sensible counts), then `finish` at once. Only if something is unclear (e.g. a code list not given and not in the API) use `describe` (`data/<Type>`) or `find`.
