# Riverside Dental — examinations and treatment plans (brief, version 3)

## What the service does

Riverside Dental is a general dental practice with three surgeries and four dentists. At each
visit a dentist examines the patient and records the **dental examination**. At most
examinations the dentist also takes a **Basic Periodontal Examination (BPE)**: the mouth is
divided into six sextants and each sextant gets one score from a fixed scale, sometimes with a
flag that a furcation (bone loss between the roots of a molar) was found. After the
examination the dentist writes the patient's **treatment plan** as one **planned treatment**
record per treatment (for example a filling on tooth 36, or a scale and polish), each with the
fee the practice estimates for it, so that the patient can be given a written estimate.

The guide defines how these three kinds of record are exchanged with the practice's
records system. This brief states what each record holds and the rules it must meet. A record
that meets everything here conforms; a record that breaks any of it does not.

## Conventions that apply to every record

- **C1 — Canonical base.** The guide's canonical base is `http://example.org/fhir/dental`.
  A profile with id `x` has the url `http://example.org/fhir/dental/StructureDefinition/x`;
  code systems are at `http://example.org/fhir/dental/CodeSystem/<id>`, extensions at
  `http://example.org/fhir/dental/StructureDefinition/<id>`.
- **C2 — Profile.** Each record names the profile of its kind in `meta.profile`.
- **C3 — Coded items.** Where an item below takes a code of a list or a fixed code (a
  CodeableConcept), it holds exactly **one** coding, and that coding has the `system` and
  `code` the item requires. The coding's `display` is optional (the records use the displays
  listed here); the CodeableConcept's `text` may be given.
- **C4 — References.** Every item that is a reference is given as a relative literal
  reference in `reference`, of the form `<Type>/<id>`, where `<Type>` is the resource type the
  table names and `<id>` is a FHIR id (1 to 64 of `A–Z a–z 0–9 - .`). A reference with only a
  `display`, an absolute url, or another resource type does not meet this brief.
- **C5 — Dates.** Where an item is said to be a *date*, it is given as `YYYY-MM-DD`, with no
  time. Where it is a *date-time*, any precision FHIR allows for a dateTime is accepted.
- **C6 — What is left open.** Elements of a resource that the tables do not name, and
  extensions other than those of this brief, are not restricted by this brief. "How many"
  gives the least and the most number of times an item may appear; an optional item may be
  left out.

## Kind 1 — Dental examination

One examination of one patient by one dentist.
**Resource type:** Procedure. **Profile id:** `dental-examination`
(`http://example.org/fhir/dental/StructureDefinition/dental-examination`).

| # | Item | Element | Required | How many | Values |
|---|------|---------|----------|----------|--------|
| E1 | Record status | `status` | required | 1 | fixed: `completed` |
| E2 | Examination type | `code` | required | 1 (one coding) | a code of the **Examination type** list, system `http://example.org/fhir/dental/CodeSystem/exam-type` |
| E3 | Patient | `subject` | required | 1 | reference `Patient/<id>` |
| E4 | Date and time of the examination | `performedDateTime` | required | 1 | date-time. `performed[x]` takes only this type: `performedString`, `performedPeriod` etc. are not allowed |
| E5 | Examining dentist | `performer` | required | exactly 1 | `performer.actor` is a reference `Practitioner/<id>`; `performer.function` is not restricted |
| E6 | Surgery | `location` | optional | 0..1 | reference `Location/<id>` |
| E7 | Reason for attendance | `reasonCode` | optional (see R1) | 0..1 | the patient's complaint in words in `reasonCode.text`, which is required when the item is given; codings in it are not restricted |
| E8 | Recall interval | extension `recall-interval` | required | exactly 1 | `valueInteger`, months until the next examination (see R2) |
| E9 | Notes | `note` | optional | 0..1 | Annotation with `text` |

## Kind 2 — BPE record

The Basic Periodontal Examination taken at one examination.
**Resource type:** Observation. **Profile id:** `bpe-record`
(`http://example.org/fhir/dental/StructureDefinition/bpe-record`).

| # | Item | Element | Required | How many | Values |
|---|------|---------|----------|----------|--------|
| B1 | Record status | `status` | required | 1 | fixed: `final` |
| B2 | Category | `category` | required | exactly 1 | fixed: one coding, system `http://terminology.hl7.org/CodeSystem/observation-category`, code `exam` |
| B3 | What was observed | `code` | required | 1 (one coding) | fixed: system `http://example.org/fhir/dental/CodeSystem/dental-observation`, code `bpe` |
| B4 | Patient | `subject` | required | 1 | reference `Patient/<id>` |
| B5 | Examination it was taken at | `partOf` | required | exactly 1 | reference `Procedure/<id>` |
| B6 | Date and time of the BPE | `effectiveDateTime` | required | 1 | date-time. `effective[x]` takes only this type: `effectivePeriod` etc. are not allowed |
| B7 | Dentist | `performer` | required | exactly 1 | reference `Practitioner/<id>` |
| B8 | Sextant scores | `component` | required | exactly 6 | one component per sextant, see below |
| B9 | Notes | `note` | optional | 0..1 | Annotation with `text` |

**B8 — the sextant components.** The components are told apart by their `code`. There is
exactly one component for each of the six sextants `S1`, `S2`, `S3`, `S4`, `S5`, `S6`; all
six are required, none may appear twice, and no component with any other code is allowed.
The components may come in any order. Each component holds:

| # | Item | Element (in the component) | Required | How many | Values |
|---|------|----------------------------|----------|----------|--------|
| B8a | Sextant | `component.code` | required | 1 (one coding) | a code of the **BPE sextant** list, system `http://example.org/fhir/dental/CodeSystem/bpe-sextant` |
| B8b | Score | `component.valueCodeableConcept` | required | 1 (one coding) | a code of the **BPE score** list, system `http://example.org/fhir/dental/CodeSystem/bpe-score`. `component.value[x]` takes only this type |
| B8c | Furcation found | extension `furcation` on the component | optional (see R3) | 0..1 | `valueBoolean` |

## Kind 3 — Planned treatment

One treatment in a patient's treatment plan.
**Resource type:** ServiceRequest. **Profile id:** `planned-treatment`
(`http://example.org/fhir/dental/StructureDefinition/planned-treatment`).

| # | Item | Element | Required | How many | Values |
|---|------|---------|----------|----------|--------|
| P1 | Plan status | `status` | required | 1 | any code FHIR allows for a ServiceRequest status |
| P2 | Intent | `intent` | required | 1 | fixed: `plan` |
| P3 | Treatment | `code` | required | 1 (one coding) | a code of the **Treatment type** list, system `http://example.org/fhir/dental/CodeSystem/treatment-type` |
| P4 | Patient | `subject` | required | 1 | reference `Patient/<id>` |
| P5 | Planning dentist | `requester` | required | 1 | reference `Practitioner/<id>` |
| P6 | Date the plan was made | `authoredOn` | required | 1 | a date (`YYYY-MM-DD`, no time) |
| P7 | Planned date of the treatment | `occurrenceDateTime` | optional (see R6) | 0..1 | a date (`YYYY-MM-DD`, no time) (see R4). `occurrence[x]` takes only this type: `occurrencePeriod` etc. are not allowed |
| P8 | Tooth | extension `tooth` | optional (see R5) | 0..1 | `valueInteger`: an FDI permanent tooth number, one of 11–18, 21–28, 31–38, 41–48 |
| P9 | Findings the treatment is for | `reasonReference` | optional | 0..* | each a reference `Observation/<id>` |
| P10 | Notes | `note` | optional | 0..1 | Annotation with `text` |
| P11 | Estimated fee | extension `estimated-fee` | required | exactly 1 | `valueMoney`: `value` required, not negative (0 is allowed, for a patient exempt from charges); `currency` required, fixed `GBP` |

## Coded lists

Each list is a code system of the guide. An element that takes codes of a list takes only
the codes below, with that system; no other code and no other system is allowed there.

**Examination type** — `http://example.org/fhir/dental/CodeSystem/exam-type` — taken by
`Procedure.code` (E2).

| Code | Display |
|------|---------|
| `comprehensive` | Comprehensive oral examination |
| `periodic` | Periodic oral examination |
| `limited` | Limited (problem-focused) examination |

**Dental observation** — `http://example.org/fhir/dental/CodeSystem/dental-observation` —
taken by `Observation.code` (B3), which is fixed to `bpe`.

| Code | Display |
|------|---------|
| `bpe` | Basic periodontal examination |

**BPE sextant** — `http://example.org/fhir/dental/CodeSystem/bpe-sextant` — taken by
`Observation.component.code` (B8a).

| Code | Display |
|------|---------|
| `S1` | Upper right sextant (teeth 18-14) |
| `S2` | Upper anterior sextant (teeth 13-23) |
| `S3` | Upper left sextant (teeth 24-28) |
| `S4` | Lower left sextant (teeth 34-38) |
| `S5` | Lower anterior sextant (teeth 33-43) |
| `S6` | Lower right sextant (teeth 44-48) |

**BPE score** — `http://example.org/fhir/dental/CodeSystem/bpe-score` — taken by
`Observation.component.valueCodeableConcept` (B8b).

| Code | Display |
|------|---------|
| `0` | No pocket over 3.5 mm, no calculus, no bleeding on probing |
| `1` | No pocket over 3.5 mm, no calculus, bleeding on probing |
| `2` | No pocket over 3.5 mm, calculus or plaque-retentive factor present |
| `3` | Deepest pocket 3.5 mm to 5.5 mm |
| `4` | Deepest pocket over 5.5 mm |
| `X` | Sextant excluded (fewer than two teeth) |

**Treatment type** — `http://example.org/fhir/dental/CodeSystem/treatment-type` — taken by
`ServiceRequest.code` (P3).

| Code | Display |
|------|---------|
| `scale-polish` | Scale and polish |
| `composite-filling` | Composite filling |
| `extraction` | Extraction |
| `root-canal` | Root canal treatment |
| `crown` | Crown |
| `implant` | Implant |
| `fissure-sealant` | Fissure sealant |

The code `amalgam-filling` (Amalgam filling) has been withdrawn: the practice no longer places
amalgam. It is not in the list and is not allowed in any planned treatment, whatever its
status.

The category of a BPE record (B2) uses FHIR's own system
`http://terminology.hl7.org/CodeSystem/observation-category`, code `exam`; it is fixed, not
a list.

## Extensions

Each extension holds a single value of the type given and no nested extensions. It is carried
only where stated; the same extension anywhere else does not meet this brief.

| Extension | URL | Value type | Carried on | Used for |
|-----------|-----|------------|------------|----------|
| `recall-interval` | `http://example.org/fhir/dental/StructureDefinition/recall-interval` | `valueInteger` | the Procedure itself (`Procedure.extension`) of a dental examination | E8 |
| `furcation` | `http://example.org/fhir/dental/StructureDefinition/furcation` | `valueBoolean` | a component of a BPE record (`Observation.component.extension`) | B8c |
| `tooth` | `http://example.org/fhir/dental/StructureDefinition/tooth` | `valueInteger` | the ServiceRequest itself (`ServiceRequest.extension`) of a planned treatment | P8 |
| `estimated-fee` | `http://example.org/fhir/dental/StructureDefinition/estimated-fee` | `valueMoney` | the ServiceRequest itself (`ServiceRequest.extension`) of a planned treatment | P11 |

## Rules between items

- **R1** — In a dental examination, if the examination type (E2) is `limited`, the reason for
  attendance (E7) is required. For `comprehensive` and `periodic` it is optional.
- **R2** — In a dental examination, the recall interval (E8) is a whole number of months from
  3 to 24, both included.
- **R3** — In a BPE record, a sextant scored `X` (B8b) carries no furcation flag (B8c), whether
  true or false. A sextant with any other score may carry one or not.
- **R4** — In a planned treatment, when a planned date (P7) is given it is not before the date
  the plan was made (P6); the same day is allowed.
- **R5** — In a planned treatment, if the treatment (P3) is `scale-polish` no tooth (P8) is
  given, since it treats the whole mouth; if the treatment is any other code of the list, the
  tooth is required.
- **R6** — In a planned treatment, if the plan status (P1) is `completed`, the planned date
  (P7) is required. For any other status it is optional.
