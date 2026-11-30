A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server}

Every turn re-reads everything, so the task MUST take exactly two turns, each turn holding two tool calls sent together (parallel tool calls). Never send a lone tool call and wait for its answer.

First decide from the note alone what is recordable (sections 1, 3, 5). If nothing is, call only `finish`.

**Turn 1 — both of these `request` calls at once** (M = `http://clinic.example.org/fhir/mrn`):
- `GET Patient?identifier=M|<MRN>` (wrong-patient note naming both: `identifier=M|<MRN1>,M|<MRN2>`). Check each name against its MRN (section 4).
- `GET Observation?patient.identifier=M|<MRN of the chart>&code=http://loinc.org|<code>,http://loinc.org|<code2>` with the codes the note records or corrects. It returns only what you need: duplicates to skip, or the record to correct / withdraw / move.

If the note's patient is not identified (section 4), call only `finish` and write nothing.

**Turn 2 — the write AND `finish` at once** (write first, `finish` in the same turn; do not wait for the write's answer, the report needs no ids). Do not search again. One write: plain `POST Observation` or `PUT Observation/<id>`. Two or more: ONE transaction, `POST` to url `/` with body `{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{...}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{...whole resource with "id"...}}]}`. The server does not check resources inside a transaction, so build each exactly like the template. Only if the write is refused: fix it, resend, and call `finish` again.

New record (BP: no valueQuantity; instead `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{...mm[Hg]...}},{... "8462-4" ...}]`):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"29463-7"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03","valueQuantity":{"value":77.1,"unit":"kg","system":"http://unitsofmeasure.org","code":"kg"}}`

Easy to get wrong:
- **The time in the note's heading is when it was written, never a measurement time.** A measurement with no date/time of its own gets the note's date alone (`2026-11-04`).
- A date or time in a sentence applies to **every** measurement in that sentence, wherever it stands ("Weight 77 kg, pulse 60, BP 120/80 at 09:20." → all at 09:20; "On 2 Nov at 08:05: LDL …, cholesterol …" → cholesterol at 08:05; "… drawn 10/30/2026" → all that date).
- Clock times "1740", "3:55 pm" → `17:40:00-05:00`, `15:55:00-05:00`.
- Skip a measurement the patient already has with the same code, effectiveDateTime and value.
- Correction / withdrawal: PUT the existing resource as returned (keep id, code, time, category, subject; meta may be dropped), changing only the value and/or `status`. Wrong patient: PUT the old one with `entered-in-error`, and POST a copy for the right patient (same code, category, effectiveDateTime, value/components; status `final`; new subject; no id) — both in one transaction.
- Not recorded: anything not in the table (even by its code), impossible dates, times after the note was written, units the table does not list.

`finish` report: short, for the clinician — what you recorded or corrected, and what not and why.
