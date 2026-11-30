# School vision and hearing screening — brief, version 3

## What the service does

The school nursing team checks the sight and hearing of pupils in the schools it covers. A school nurse sees one pupil at a time at a **screening session**. If the pupil is screened, the nurse records:

- a **vision reading**: the pupil reads a letter or picture chart with each eye in turn. The nurse records each eye's visual acuity in logMAR (smaller is better: 0.0 is normal adult sight, 0.2 is the pass line, 1.0 is very poor) and an outcome;
  The nurse also records whether the pupil wore their glasses for the test;
- a **hearing reading** for each ear: a sweep test, where the audiometer plays a tone at a fixed screening level at 1000, 2000 and 4000 Hz (and, if the nurse chooses, at 500 Hz). The nurse records for each tone whether the pupil heard it, and an outcome.

If the pupil is not screened (absent, parent declined, …), the nurse still records the session as not done, with the reason. Readings point to their session. The service does not check one record against another. Each record is checked on its own.

The canonical base of the guide is `http://example.org/fhir/screening`.

| Kind of record | FHIR resource | Profile id |
|---|---|---|
| Screening session | Procedure | `screening-session` |
| Vision reading | Observation | `vision-screening-reading` |
| Hearing reading | Observation | `hearing-screening-reading` |

## General requirements (all kinds of record)

- **G1.** A record names exactly one profile in `meta.profile`: the profile of its kind.
- **G2.** A coded item (a CodeableConcept this brief gives values for) holds **exactly one** `coding`. That coding has the `system` and `code` the brief gives. `display` is optional. If it is given for a code of one of the guide's own code systems, it is the display listed in this brief. `text` is optional.
- **G3.** A reference item has its `reference` text, in the form `<ResourceType>/<id>` with the resource type the brief names (for example `Patient/pupil-001`). The reference's other parts (`display`, `type`, `identifier`) are not constrained.
- **G4.** "Required" means at least one must be given. "How many" gives the least and most number of entries (repetitions) allowed for the element. Elements and extensions this brief does not mention are not constrained by the service: they may be present or absent as FHIR R4 allows.
- **G5.** Codes of the code systems below are case-sensitive and are exactly as listed. No other code of those systems exists.

## 1. Screening session — Procedure, profile `screening-session`

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Session number | `identifier` | required | exactly 1 | `system` fixed to `http://example.org/fhir/screening/sid/session-number`; `value` required (any string) |
| Pupil's school year | extension `school-year-group` (see Extensions) | required | exactly 1 | `valueInteger`, 0 to 13 (rule 3) |
| Status | `status` | required | 1 | `completed` or `not-done` only |
| Why not screened | `statusReason` | given exactly when the status is `not-done` (rule 1) | 0..1 | a code of **not-screened-reason** |
| Kind of procedure | `category` | required | 1 | fixed: system `http://snomed.info/sct`, code `103693007` (Diagnostic procedure) |
| What was screened | `code` | required | 1 | a code of **screening-type** |
| Pupil | `subject` | required | 1 | reference to a Patient (`Patient/<id>`) |
| Time of the session | `performedPeriod` (performed[x] as a Period; no other type) | required | 1 | `start` required, `end` required; same date (rule 2). For a session not done, this is the slot that was booked |
| Nurse | `performer` | required | exactly 1 | `performer.actor` is a reference to a Practitioner (`Practitioner/<id>`); the entry's other parts are not constrained |
| School | `location` | optional | 0..1 | reference to a Location (`Location/<id>`) |

## 2. Vision reading — Observation, profile `vision-screening-reading`

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | fixed: `final` |
| Category | `category` | required | exactly 1 | fixed: system `http://terminology.hl7.org/CodeSystem/observation-category`, code `exam` |
| Test | `code` | required | 1 | fixed: system `http://snomed.info/sct`, code `363983007` (Visual acuity) |
| Pupil | `subject` | required | 1 | reference to a Patient (`Patient/<id>`) |
| Session | `partOf` | required | exactly 1 | reference to a Procedure (`Procedure/<id>`) |
| When tested | `effectiveDateTime` (effective[x] as a dateTime; no other type) | required | 1 | a dateTime |
| Nurse | `performer` | optional | 0..1 | reference to a Practitioner (`Practitioner/<id>`) |
| Chart used | `method` | optional; required when the outcome is `refer` (rule 7) | 0..1 | a code of **acuity-chart** |
| Outcome | `valueCodeableConcept` (value[x] as a CodeableConcept; no other type) | required | 1 | a code of **screening-outcome**; rule 5 |
| Eye results | `component` | required | exactly 2 | the two entries below, nothing else |
| Glasses worn | extension `spectacles-worn` (see Extensions) | required | exactly 1 | `valueBoolean`: `true` if the pupil wore their glasses or contact lenses for the test, else `false` |

Entries of `component`, told apart by `component.code`:

| Entry | `component.code` (fixed, one coding) | Required | How many | Value |
|---|---|---|---|---|
| Right eye | system `http://snomed.info/sct`, code `386708005` (Visual acuity - right eye) | required | exactly 1 | `valueQuantity` (no other type), required |
| Left eye | system `http://snomed.info/sct`, code `386709002` (Visual acuity - left eye) | required | exactly 1 | `valueQuantity` (no other type), required |

No component with any other code is allowed. In each eye's `valueQuantity`:
- `value` is required, between -0.3 and 1.0 (rule 4);
- `system` is fixed to `http://unitsofmeasure.org` and `code` is fixed to `{logMAR}`;
- `unit` is optional and not constrained.

## 3. Hearing reading — Observation, profile `hearing-screening-reading`

One record for each ear tested.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | `final` or `amended` only |
| Category | `category` | required | exactly 1 | fixed: system `http://terminology.hl7.org/CodeSystem/observation-category`, code `exam` |
| Test | `code` | required | 1 | fixed: system `http://loinc.org`, code `28615-3` (Audiology study) |
| Pupil | `subject` | required | 1 | reference to a Patient (`Patient/<id>`) |
| Session | `partOf` | required | exactly 1 | reference to a Procedure (`Procedure/<id>`) |
| When tested | `effectiveDateTime` (effective[x] as a dateTime; no other type) | required | 1 | a dateTime |
| Nurse | `performer` | optional | 0..1 | reference to a Practitioner (`Practitioner/<id>`) |
| Ear tested | `bodySite` | required | 1 | a code of **ear** |
| Outcome | `valueCodeableConcept` (value[x] as a CodeableConcept; no other type) | required | 1 | a code of **screening-outcome**; rule 6 |
| Tone responses | `component` | required | 3 or 4 | the entries below, nothing else |
| Nurse's note | `note` | optional | 0..1 | an Annotation with its `text` |

Entries of `component`, told apart by `component.code`. Its one coding has system `http://example.org/fhir/screening/CodeSystem/sweep-frequency`:

| Entry | `component.code` code | Required | How many | Value |
|---|---|---|---|---|
| 500 Hz tone | `500` | optional | 0..1 | `valueBoolean` (no other type), required: `true` = heard |
| 1000 Hz tone | `1000` | required | exactly 1 | `valueBoolean` (no other type), required |
| 2000 Hz tone | `2000` | required | exactly 1 | `valueBoolean` (no other type), required |
| 4000 Hz tone | `4000` | required | exactly 1 | `valueBoolean` (no other type), required |

No component with any other code, or any other system, is allowed.

## Coded lists

Each code system belongs to the guide. It holds exactly the codes listed. The element that takes a list takes **only** codes of that list, under that list's system. No other code and no other system is allowed there.

**screening-type**: `http://example.org/fhir/screening/CodeSystem/screening-type`. Taken by the session's `code`.

| Code | Display |
|---|---|
| `vision-and-hearing` | Vision and hearing screening |
| `vision` | Vision screening only |
| `hearing` | Hearing screening only |

**not-screened-reason**: `http://example.org/fhir/screening/CodeSystem/not-screened-reason`. Taken by the session's `statusReason`.

| Code | Display |
|---|---|
| `absent` | Pupil absent on the day |
| `declined` | Parent or carer declined screening |
| `unable-to-cooperate` | Pupil unable to cooperate with the test |
| `under-specialist-care` | Already under the care of an eye or hearing service |

**screening-outcome**: `http://example.org/fhir/screening/CodeSystem/screening-outcome`. Taken by `valueCodeableConcept` of the vision reading and of the hearing reading.

| Code | Display |
|---|---|
| `pass` | Pass |
| `refer` | Refer to a specialist service |
| `rescreen` | Screen again at a later session |

**acuity-chart**: `http://example.org/fhir/screening/CodeSystem/acuity-chart`. Taken by the vision reading's `method`.

| Code | Display |
|---|---|
| `crowded-logmar` | Crowded logMAR letter chart |
| `single-logmar` | Single-letter logMAR chart |
| `kay-pictures` | Kay picture test |
| `lea-symbols` | LEA symbols chart |

The code `snellen` (Snellen chart) has been withdrawn. It is no longer a code of acuity-chart, and a record that gives it does not meet the brief.

**ear**: `http://example.org/fhir/screening/CodeSystem/ear`. Taken by the hearing reading's `bodySite`.

| Code | Display |
|---|---|
| `right` | Right ear |
| `left` | Left ear |

**sweep-frequency**: `http://example.org/fhir/screening/CodeSystem/sweep-frequency`. Taken by the hearing reading's `component.code`.

| Code | Display |
|---|---|
| `500` | 500 Hz |
| `1000` | 1000 Hz |
| `2000` | 2000 Hz |
| `4000` | 4000 Hz |

## Extensions

**school-year-group**: url `http://example.org/fhir/screening/StructureDefinition/school-year-group`.
- Gives the pupil's school year group at the time of the session. 0 means Reception; 1 to 13 mean Year 1 to Year 13.
- Value type: `valueInteger` only.
- Carried in the `extension` of the Procedure (the screening session) itself, at its root.
- Required there, exactly once.
- No other element of the guide takes it.

**spectacles-worn**: url `http://example.org/fhir/screening/StructureDefinition/spectacles-worn`.
- Records whether the pupil wore their own glasses or contact lenses while their sight was tested.
- Value type: `valueBoolean` only.
- Carried in the `extension` of the Observation (the vision reading) itself, at its root.
- Required there, exactly once.
- No other element of the guide takes it.

## Rules between items

1. **Reason exactly when not done** (session). If `status` is `not-done`, `statusReason` is required. If `status` is `completed`, `statusReason` is not given.
2. **One day** (session). `performedPeriod.start` and `performedPeriod.end` fall on the same date. Compare the first ten characters (`YYYY-MM-DD`) of the two values as they are written.
3. **Year group range** (session). The value of `school-year-group` is between 0 and 13 inclusive.
4. **Acuity range** (vision reading). Each eye's `valueQuantity.value` is between -0.3 and 1.0 inclusive.
5. **Pass line for sight** (vision reading). If the outcome is `pass`, each eye's `valueQuantity.value` is 0.2 or less. An eye above 0.2 allows only `refer` or `rescreen`. `refer` or `rescreen` is allowed whatever the values.
6. **Pass exactly when every tone is heard** (hearing reading). The outcome is `pass` if and only if every tone component has `valueBoolean` `true`. When any tone has `false`, the outcome is `refer` or `rescreen`, never `pass`. When every tone has `true`, the outcome is `pass`.
7. **Chart named on a referral** (vision reading). If the outcome is `refer`, `method` is required. For `pass` and `rescreen`, `method` stays optional.
