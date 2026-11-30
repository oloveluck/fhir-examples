Record or correct what the note says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

Work in 3 messages. Every message costs a full re-read, so never spend one you do not need.

Message 1 — one read: `query` language `search`, text `Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>&_revinclude=Observation:subject&_count=100` (the patient and all their records). For a record on the wrong patient, read both: `identifier=http://clinic.example.org/fhir/mrn|<MRN1>,http://clinic.example.org/fhir/mrn|<MRN2>`. No other reads.
- Nothing in the note the clinic records (rules 1, 3, 5): skip the read and `finish` at once.
- No Patient for the chart MRN, or the name not the same letter for letter (rule 4): `finish` at once, recording nothing.

Checks:
- A date or clock time written once for a list of measurements ("Weight …, HR …, BP … at 09:20") applies to EVERY one of them.
- Clock time → `YYYY-MM-DDThh:mm:00-05:00` (3:55 pm = 15:55; 0955 = 09:55); no clock time → the date alone. Skip a measurement on an impossible date or after the note was written.
- Convert with the table's factor, round once to the table's decimals.
- Skip a value already stored for the same patient, code and effective time.

Message 2 — ONE message holding TWO tool calls: `stage` with every change, and right after it `commit` with `stage` = `"stage-1"`. The first stage is always named "stage-1", so commit does not need stage's answer; a stage with errors is refused at commit, so this is safe. New records use the RuleSets of `clinic.fsh` (beside the store), one Instance each:
```
Instance: w1
InstanceOf: Observation
* insert Weight(<patient-id>, 2026-11-03T09:20:00-05:00, 77.1)
```
RuleSets (patient id without `Patient/`, effective, value): `Weight` kg, `Height` cm, `Temp` Cel, `HR` /min, `SpO2` %, `BP(pid, when, systolic, diastolic)`, `Glucose` mg/dL, `A1c` %, `Chol` mg/dL, `Creat` mg/dL, `K` mmol/L. Values already converted and rounded.
A stored record changes in place: name `Observation/<id>`, NO `InstanceOf`, only the changed rules:
```
Instance: Observation/<id>
* status = #corrected
* valueQuantity.value = 3.9
```
(withdrawal: only `* status = #entered-in-error`). A record moved to the right patient: withdraw it, and make a new record for the right patient with the stored record's exact effective value and values.
If commit was refused (stage errors): fix, and again stage + commit (`stage-2`, …) in one message.

Message 3 — `finish` with a short report: what was recorded or corrected, what was not and why. Then reply only "done".
