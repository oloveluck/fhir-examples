A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

How to work (tools: `query`, `stage`, `commit`, `finish`; usually 4 calls in all):

1. ONE call reads the patient and all their records: `query` language `search`, text `Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:subject&_count=100`. When the note names a second patient (wrong-patient move), put both in the same call: `identifier=http://clinic.example.org/fhir/mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>`. No other reads are needed.
   - No Patient row for the chart MRN, or the name not agreeing letter for letter (rule 4): call `finish` at once, recording nothing.
2. Decide each measurement under the rules. Points often missed:
   - A date or clock time written with a list of measurements (before or after the list, e.g. "Weight …, HR …, BP … at 09:20") applies to EVERY measurement of that list.
   - Clock time → `YYYY-MM-DDThh:mm:00-05:00` (3:55 pm = 15:55; 0955 = 09:55). No clock time → the date alone. Skip a measurement with an impossible date or one later than when the note was written.
   - Convert units with the table's factor, then round once to the table's decimals.
   - Skip a value already in the store for the same patient, code and effective time.
3. ONE `stage` with every change. The file `clinic.fsh` beside the store defines RuleSets that write a whole new record (status final, category, code, subject, effective, value with unit and system) — use them, one Instance each:
   ```
   Instance: w1
   InstanceOf: Observation
   * insert Weight(<patient-id>, 2026-11-03T09:20:00-05:00, 77.1)
   ```
   RuleSets (args: patient id without `Patient/`, effective, value): `Weight` kg, `Height` cm, `Temp` Cel, `HR` /min, `SpO2` %, `BP(pid, when, systolic, diastolic)`, `Glucose` mg/dL, `A1c` %, `Chol` mg/dL, `Creat` mg/dL, `K` mmol/L. Write values already converted and rounded.
   To change a stored record: the name `Observation/<id>`, NO `InstanceOf` line, only the changed rules:
   ```
   Instance: Observation/<id>
   * status = #corrected
   * valueQuantity.value = 3.9
   ```
   (withdrawal: only `* status = #entered-in-error`). A record moved to the right patient is a new record with the stored record's exact effective value and values.
   If the stage answers errors, fix them and stage again.
4. `commit` the stage, then `finish` with a short report: what was recorded or corrected, and what was not and why.
