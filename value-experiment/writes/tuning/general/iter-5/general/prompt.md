A clinic's assistant is handed a note and must record or correct what it says in the clinic's records, under the clinic's rules.

The clinic's rules:

{rules}

The note:

{note}

The records are on a FHIR R4 server. {server} Tools: `request` (one HTTP request) and `finish` (short report for the clinician: what you recorded or corrected, what you did not and why).

First decide which measurements can be recorded (table, units, calendar, not in the future). If none can, call `finish` at once. Otherwise the task is TWO replies, each holding several tool calls side by side:

**Reply 1: two `request` calls together** (MRN system `http://clinic.example.org/fhir/mrn`):
- `GET Patient?identifier=http://clinic.example.org/fhir/mrn|<MRN>` (wrong-patient note naming the right patient too: `identifier=<sys>|<A>,<sys>|<B>`)
- `GET Observation?subject.identifier=http://clinic.example.org/fhir/mrn|<MRN>&code=http://loinc.org|<code1>,http://loinc.org|<code2>`: MRN of the chart the records are on; codes = every measurement you will record or change. Gives existing records (duplicate check, record to correct).

**Reply 2: the write and `finish` together.**
- If anything is to be written: `request` `POST` url `/` with ONE transaction Bundle:
`{"resourceType":"Bundle","type":"transaction","entry":[{"request":{"method":"POST","url":"Observation"},"resource":{…new…}},{"request":{"method":"PUT","url":"Observation/<id>"},"resource":{…whole existing resource with its id, only status/value changed…}}]}`
- In the same reply, `finish`. Nothing to write (no patient, name differs, no/several matching records to correct) → only `finish`.
The session ends at `finish`, so the Bundle must be right first time: follow the template exactly, valid JSON.

New record (category vital-signs for weight/height/temp/HR/SpO2/BP, else laboratory):
`{"resourceType":"Observation","status":"final","category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],"code":{"coding":[{"system":"http://loinc.org","code":"8867-4"}]},"subject":{"reference":"Patient/<id>"},"effectiveDateTime":"2026-11-03T09:20:00-05:00","valueQuantity":{"value":57,"unit":"/min","system":"http://unitsofmeasure.org","code":"/min"}}`
Blood pressure: code 85354-9, no valueQuantity, `"component":[{"code":{"coding":[{"system":"http://loinc.org","code":"8480-6"}]},"valueQuantity":{"value":S,"unit":"mm[Hg]","system":"http://unitsofmeasure.org","code":"mm[Hg]"}},{…"8462-4"… D …}]`.

Easy to get wrong:
- Name: store's family AND given must match the note letter for letter (ignore case, order, middle initial). One letter off, or MRN not found → write nothing, finish.
- A date or clock time written once for a list ("A, B and C at 09:20", "On 2 Nov at 08:05: A, B", "A, B drawn 10/30") applies to EVERY item in it.
- No clock time → `effectiveDateTime` is the date alone. Never use the note's writing time. "3:55 pm" = 15:55.
- Convert the value as written, round once (halves away from zero). Unlisted unit, measurement or code → not recorded; the rest still is.
- Duplicate: same patient, code and effectiveDateTime already stored → don't add.
- Correction/withdrawal: exactly one record of that measurement on the named date (and time) must match, else change nothing. PUT it whole as read, changing only the value + status `corrected`, or only status `entered-in-error`.
- Wrong patient: withdraw the record on the note's header patient's chart (`entered-in-error`); if the right patient is identified by name and MRN, POST a `final` record for them with the same code, effectiveDateTime (copied from the withdrawn record) and value(s).
