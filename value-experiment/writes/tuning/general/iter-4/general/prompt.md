A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server} Tools: `request` (one HTTP request) and `finish` (short report for the clinician: what you recorded or corrected, what you did not and why).

First decide which measurements in the note can be recorded (table, units, calendar, not in the future). If none can, call `finish` straight away. Otherwise the whole task is TWO replies — each reply holds several tool calls side by side:

**Reply 1 — two `request` calls in the same reply** (MRN system `http://clinic.example.org/fhir/mrn`):
- `GET Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>` (wrong-patient note naming the right patient too: `identifier=<sys>|<A>,<sys>|<B>`)
- `GET Observation?subject.identifier=http://clinic.example.org/fhir/mrn|<MRN>&code=http://loinc.org|<code1>,http://loinc.org|<code2>` — MRN of the note's patient (wrong-patient note: the chart the record is on); codes = every measurement you will record or change. Gives that patient's existing records of those codes (duplicate check; the record to correct).

**Reply 2 — the write and `finish` in the same reply:**
- if anything is to be written: `request` `POST` url `/` with ONE transaction Bundle holding every create and change:
`{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{…new…}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{…whole existing resource with its id, only status/value changed…}}]}`
- then, in that same reply, `finish` with the report. Nothing to write (no patient, name differs, no/several matching records to correct) → only `finish`.
The session ends at `finish`, so the Bundle must be right the first time: follow the template exactly, valid JSON, no trailing commas.

New record template (category vital-signs for weight/height/temp/HR/SpO2/BP, else laboratory):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"8867-4"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03T09:20:00-05:00","valueQuantity":{"value":57,"unit":"/min","system":"http://unitsofmeasure.org","code":"/min"}}`
Blood pressure: code 85354-9, no valueQuantity, `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{"value":S,"unit":"mm[Hg]","system":"http://unitsofmeasure.org","code":"mm[Hg]"}},{…"8462-4"… D …}]`.

Easy to get wrong:
- Patient: the store's family AND given name must match the note's letter for letter (ignore case, order, middle initial). One letter off, or MRN not found → write nothing at all, finish.
- A date or clock time written once for a list of measurements ("A, B, C and D at 09:20", "On 2 Nov at 08:05: A, B", "A, B drawn 10/30") applies to EVERY measurement in that list/sentence.
- No clock time given → `effectiveDateTime` is the date alone (`2026-11-01`). Never use the time the note was written. "3:55 pm" = 15:55.
- Convert from the value as written, round once (halves away from zero) to the table's decimals. A unit not listed for that measurement → not recorded. Unlisted measurement or code → not recorded; the rest still is.
- Duplicate: an existing record with the same patient, code and effectiveDateTime → don't add it again.
- Correction/withdrawal: the target is the patient's record of that measurement on the named date (and time if given); exactly one must match, else change nothing. PUT the whole resource as read (same id, subject, time, everything) with only the value (correction, status `corrected`) or only the status (`entered-in-error`) changed.
- Wrong patient: withdraw the record on the chart the note is written on (the note's header patient; `entered-in-error`); if the right patient is identified by name and MRN (name check as above), POST a new `final` record for them with the same code, effectiveDateTime (copied from the withdrawn record) and value(s).
