A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server}

Every turn re-reads everything, so the task takes exactly two turns, each holding two tool calls sent together (parallel). Never send a lone call and wait.

First decide from the note alone what is recordable (sections 1, 3, 5). If nothing is, call only `finish`.

**Turn 1 — both `request` calls at once** (M = `http://clinic.example.org/fhir/mrn`):
- `GET Patient?identifier=M|<MRN>` (wrong-patient note naming both: `identifier=M|<MRN1>,M|<MRN2>`). Check each name (section 4); if the note's patient is not identified, call only `finish`.
- `GET Observation?patient.identifier=M|<MRN of the chart>&code=http://loinc.org|<code>,http://loinc.org|<code2>` with the note's codes: duplicates to skip, or the record to correct / withdraw / move.

**Turn 2 — the write AND `finish` at once** (do not wait for the write's answer; the report needs no ids; do not search again). One write: plain `POST Observation` or `PUT Observation/<id>`. Two or more: ONE transaction, `POST` to url `/` with body `{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{...}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{...with "id"...}}]}`. The server does not validate inside a transaction, so build each exactly like the template. Write `body` as a JSON object on one line (no line breaks, no string-escaped JSON). Only if a write is refused: fix, resend, finish again.

New record (BP: no valueQuantity but `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{...mm[Hg]...}},{... "8462-4" ...}]`):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"29463-7"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03","valueQuantity":{"value":77.1,"unit":"kg","system":"http://unitsofmeasure.org","code":"kg"}}`

Easy to get wrong:
- **The time in the note's heading is when it was written, never a measurement time.** A measurement with no date/time of its own gets the note's date alone (`2026-11-04`).
- A date or time in a sentence applies to **every** measurement in that sentence, wherever it stands ("Weight 77 kg, pulse 60, BP 120/80 at 09:20." → all at 09:20; "On 2 Nov at 08:05: LDL …, cholesterol …" → cholesterol at 08:05; "… drawn 10/30/2026" → all that date). "1740", "3:55 pm" → `17:40:00-05:00`, `15:55:00-05:00`.
- Correction / withdrawal: PUT the existing resource as returned (keep id, code, time, category, subject; meta may be dropped), changing only value and/or `status`. Wrong patient: in one transaction, PUT the old one `entered-in-error` and POST a copy for the right patient (same code, category, time, value/components; `final`; new subject; no id).

`finish` report: short, for the clinician — what you recorded or corrected, and what not and why.
