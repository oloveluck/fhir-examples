A clinic asks one question of every patient in its records.

The clinic's conventions:

{conventions}

The question:

{question}

{answer}

## How to answer

An installed CQL library `Clinic` already applies every convention above (Arizona days, void statuses, every LOINC code on any coding, `effectivePeriod` start, latest by time then later `issued`, unit conversions). Use it; don't re-implement them, and don't `describe` the data.

In ONE message make TWO tool calls: `query` (`language: "cql"`, `name: "a"`) with your library, then `finish` (`name: "a"`, `column: "A"`). Example:

```
library Q version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
include Clinic version '1' called C
context Patient
define A: Coalesce(C.HbA1cPct(C.Latest(C.ObsUpTo(C.HbA1c, @2025-06-30))) >= 8.0, false)
```
If `finish` reports an error, fix the query and send both calls again.

Clinic API (`C.` prefix). Days are `Date` literals (`@2025-06-30`); both ends of a range are included.
- Code lists: `HbA1c FastingGlucose Creatinine EGFR UACR LDL TotalChol HDL Trig Potassium Haemoglobin Weight BMI HeartRate BP`. Codes the question gives: a list literal `{'861007','6809'}`.
- Observations: `Obs(codes)` all valid; `ObsIn(codes, fromDay, toDay)`; `ObsUpTo(codes, lastDay)`. `Latest(list)` / `Earliest(list)` → one Observation or null. `AZDate(C.Moment(O))` its Arizona day.
- Value in the clinic's unit: `HbA1cPct GlucoseMgdl CreatMgdl UACRMgg CholMgdl` (LDL, total, HDL) `TrigMgdl HbGdl WeightKg`; `Num(O)` for one-unit measures (eGFR, potassium, BMI, heart rate). Blood pressure: `Comp(O, C.Systolic)` / `Comp(O, C.Diastolic)` on a `BP` reading.
- Prescriptions (by authoredOn): `Rx(codes)`, `RxIn(codes, fromDay, toDay)`.
- Visits (Encounters that took place, by start): `Visits()`, `VisitsIn(fromDay, toDay)`.
- Diagnoses (confirmed, by recordedDate): `Dx(codes)`, `DxIn(codes, fromDay, toDay)`, `DxUpTo(codes, lastDay)`.
- `AgeOn(day)` whole years.

Patterns (a function call used as a query source MUST be in parentheses: `(C.ObsIn(...)) O where …`):
- latest value: `Round(C.CholMgdl(C.Latest(C.ObsUpTo(C.LDL, @2025-09-30))))`; `Round(x, 1)` / `Round(x, 2)` for decimals. Null = "none".
- latest in a period: `Round(C.Comp(C.Latest(C.ObsIn(C.BP, @2025-04-01, @2025-06-30)), C.Systolic))`
- any: `exists ((C.ObsIn(C.BP, @2025-01-01, @2025-06-30)) O where C.Comp(O, C.Systolic) >= 160)`
- count: `Count((C.ObsIn(C.FastingGlucose, @2024-07-01, @2025-06-30)) O where C.GlucoseMgdl(O) >= 126)`
- distinct days: `Count(distinct ((C.ObsIn(C.BP, @2025-02-01, @2025-04-30)) O return C.AZDate(C.Moment(O))))`
- highest/lowest/average: `Max((C.ObsIn(C.HbA1c, @2024-01-01, @2024-12-31)) O return C.HbA1cPct(O))` (`Min`, `Avg`); round only the result.
- prescriptions: `exists C.RxIn({'861007','860975','6809'}, @2025-01-01, @2025-06-30)`; `Count(C.RxIn(...))`.

Answers: yes/no → Boolean, never null (wrap a threshold on a latest value in `Coalesce(…, false)`); number → null for "none"; counts → `Count(...)` (0 when none). Thresholds: "X or higher" `>=`, "below X" `<`.
