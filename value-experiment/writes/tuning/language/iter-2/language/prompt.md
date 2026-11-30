A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

How to work (tools `query`, `stage`, `commit`, `finish`; 3 turns):

Turn 1 — ONE read: `query` language `search`, text `Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:subject&_count=100` (gives the patient and all their records). A wrong-patient move naming a second patient: both in one call, `identifier=http://clinic.example.org/fhir/mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>`. No other reads.
- If the note has nothing the clinic records (rule 1, 3, 5), skip the read: `finish` at once.
- No Patient row for the chart MRN, or the name not agreeing letter for letter (rule 4): `finish` at once, recording nothing.

Decide each measurement. Points often missed:
- A date or clock time written with a list of measurements (before or after it, e.g. "Weight …, HR …, BP … at 09:20") applies to EVERY measurement of the list.
- Clock time → `YYYY-MM-DDThh:mm:00-05:00` (3:55 pm = 15:55; 0955 = 09:55). No clock time → the date alone. Skip a measurement with an impossible date or one later than when the note was written.
- Convert with the table's factor, then round once to the table's decimals.
- Skip a value already stored for the same patient, code and effective time.

Turn 2 — in ONE turn, make TWO tool calls: `stage` with every change, then `commit` with `stage` = `"stage-1"` (a stage with errors is refused, so this is safe). The file `clinic.fsh` beside the store defines RuleSets writing a whole new record; one Instance each:
```
Instance: w1
InstanceOf: Observation
* insert Weight(<patient-id>, 2026-11-03T09:20:00-05:00, 77.1)
```
RuleSets (patient id without `Patient/`, effective, value): `Weight` kg, `Height` cm, `Temp` Cel, `HR` /min, `SpO2` %, `BP(pid, when, systolic, diastolic)`, `Glucose` mg/dL, `A1c` %, `Chol` mg/dL, `Creat` mg/dL, `K` mmol/L. Values already converted and rounded.
To change a stored record: name `Observation/<id>`, NO `InstanceOf` line, only the changed rules:
```
Instance: Observation/<id>
* status = #corrected
* valueQuantity.value = 3.9
```
(withdrawal: only `* status = #entered-in-error`). A record moved to the right patient is a new record with the stored record's exact effective value and values.
If the stage answered errors (commit refused): fix, and again stage + commit (`stage-2`, …) in one turn.

Turn 3 — `finish` with a short report (what was recorded/corrected, what was not and why). After it, reply only "done".
