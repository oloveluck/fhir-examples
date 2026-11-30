# Community wound-care service: visit records (version 3)

## What the service does

We are a small community nursing team that cares for people with chronic wounds
in their own homes: leg ulcers, foot ulcers, pressure injuries and surgical
wounds that have not healed. Patients are referred to us; a nurse visits them at
home, usually once or twice a week, until the wound has healed or the patient is
discharged.

At every visit the nurse records three kinds of record, each a FHIR R4 resource:

| Kind of record | Resource type | Profile id |
|---|---|---|
| Home visit | Encounter | `wound-visit` |
| Wound assessment (one per wound looked at during the visit) | Observation | `wound-assessment` |
| Dressing change (one per wound dressed during the visit) | Procedure | `wound-dressing` |

The canonical base of the guide is `http://example.org/fhir/wound`. A profile with
id `x` has the url `http://example.org/fhir/wound/StructureDefinition/x`.

## Conventions that hold for every record

- **C1 Profile.** `meta.profile` holds the url of the profile the record is held to.
- **C2 Coded items.** Every coded item recorded in a CodeableConcept has exactly one
  `coding`, carrying `system` and `code` as the item's table gives them. `display`
  may be given (we use the displays listed below); `text` may be given.
  A CodeableConcept with two or more codings does not meet the brief, even if
  one of them is right.
- **C3 References.** A reference names what it points to in its `reference`
  element as a relative reference `<Type>/<id>`, where `<Type>` is the type the
  table gives (for example `Patient/pat-102`). A reference that has only a
  `display` or `identifier`, or that names another type, does not meet the brief.
- **C4 Times.** A dateTime the tables call "with time" is given to the second with
  a timezone, e.g. `2026-03-02T10:15:00+00:00`; a dateTime giving only a year,
  month or day does not meet the brief. A date the tables call "full date" is
  given as `YYYY-MM-DD`.
- **C5 Quantities.** A quantity is given with `system` `http://unitsofmeasure.org`
  and the UCUM `code` the table gives (`unit` text is optional).
- **C6 Choice elements.** Where an item is held in a choice element, the table
  names the one type it takes (e.g. `effectiveDateTime`); the element given with
  any other type (e.g. `effectivePeriod`) does not meet the brief.
- **C7 Everything else.** Elements and extensions not named in this brief may be
  present or absent and are not constrained.

## 1. Home visit: Encounter, profile `wound-visit`

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Visit number | `identifier` entry with `system` = `http://example.org/fhir/wound/sid/visit-number` | required | exactly 1 such entry | `value` required (any text) |
| Referral number | `identifier` entry with `system` = `http://example.org/fhir/wound/sid/referral` | optional (required by rule R1) | 0 or 1 such entry | `value` required (any text) |
| Other identifiers | `identifier` entries with any other system | optional | any number | not constrained |
| Visit status | `status` | required | 1 | fixed: `finished` |
| Visit setting | `class` (a Coding) | required | 1 | fixed: `system` `http://terminology.hl7.org/CodeSystem/v3-ActCode`, `code` `HH` (home health); display optional |
| Visit type | `type` | required | exactly 1 | a code of **visit-type** (C2) |
| Patient | `subject` | required | 1 | reference `Patient/<id>` |
| Nurse(s) | `participant` | required | 1 or 2 | each participant has `individual`, a reference `Practitioner/<id>`; `participant.type` is not constrained |
| Visit time | `period` | required | 1 | both `period.start` and `period.end` required, each a dateTime with time (C4) |
| Time with patient | `length` (a Duration) | optional | 0 or 1 | in minutes: UCUM code `min` (C5); value per rule R5 |
| Photo consent | extension `photo-consent` | required | exactly 1 | `valueBoolean`: whether the patient agreed to wound photographs at this visit |

The `identifier` element is told apart by `system`: exactly one visit-number
entry, at most one referral entry, and any number of entries of other systems
(or without a system).

## 2. Wound assessment: Observation, profile `wound-assessment`

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Assessment status | `status` | required | 1 | fixed: `final` |
| What is recorded | `code` | required | 1 | fixed: `system` `http://snomed.info/sct`, `code` `225552003` (Wound assessment); one coding (C2) |
| Patient | `subject` | required | 1 | reference `Patient/<id>` |
| Visit | `encounter` | required | 1 | reference `Encounter/<id>` (the home visit) |
| When assessed | `effectiveDateTime` | required | 1 | dateTime with time (C4); no other `effective[x]` type |
| Wound site | `bodySite` | required | 1 | a code of **wound-site** (C2); per rule R8 |
| Wound type | `valueCodeableConcept` | required | 1 | a code of **wound-type** (C2); no other `value[x]` type |
| Wound length | `component` with code `length` | required | exactly 1 | `valueQuantity` in centimetres, UCUM code `cm`; value per rule R6 |
| Wound width | `component` with code `width` | required | exactly 1 | `valueQuantity` in centimetres, UCUM code `cm`; value per rules R2 and R6 |
| Exudate amount | `component` with code `exudate` | required | exactly 1 | `valueCodeableConcept`, a code of **exudate-amount** (C2) |
| Pain score | `component` with code `pain` | optional | 0 or 1 | `valueInteger`; value per rule R7 |
| Wound bed tissue | `component` with code `tissue` | required | exactly 1 | `valueCodeableConcept`, a code of **wound-bed-tissue** (C2): the tissue covering most of the wound bed |

The `component` element is told apart by `component.code`, which is a
CodeableConcept with one coding (C2) of **assessment-item**; no component with
any other code is allowed. Each component carries its value in the one
`value[x]` type the table gives, and that value is required.

## 3. Dressing change: Procedure, profile `wound-dressing`

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Procedure status | `status` | required | 1 | fixed: `completed` |
| What was done | `code` | required | 1 | fixed: `system` `http://snomed.info/sct`, `code` `182531007` (Dressing of wound); one coding (C2) |
| Patient | `subject` | required | 1 | reference `Patient/<id>` |
| Visit | `encounter` | required | 1 | reference `Encounter/<id>` (the home visit) |
| When dressed | `performedDateTime` | required | 1 | dateTime with time (C4); no other `performed[x]` type |
| Wound site | `bodySite` | required | exactly 1 | a code of **wound-site** (C2) |
| Dressings applied | `usedCode` | required | 1 to 3 | each a code of **dressing-type** (C2) |
| Nurse | `performer` | required | exactly 1 | `performer.actor` is a reference `Practitioner/<id>` |
| Next dressing due | extension `next-dressing-due` | required | exactly 1 | `valueDate`, a full date (C4); per rule R3 |
| Notes | `note` | optional | any number | free text, not constrained |

## Coded lists

Each list is a code system of the guide. The element named takes codes of that
code system only, with exactly that `system`; no other code and no other system
is allowed there.

### visit-type: `http://example.org/fhir/wound/CodeSystem/visit-type`
Used in: home visit `type`.

| Code | Display |
|---|---|
| `first-assessment` | First assessment visit |
| `review` | Review visit |
| `discharge` | Discharge visit |

### wound-site: `http://example.org/fhir/wound/CodeSystem/wound-site`
Used in: wound assessment `bodySite`; dressing change `bodySite`.

| Code | Display |
|---|---|
| `left-lower-leg` | Left lower leg |
| `right-lower-leg` | Right lower leg |
| `left-foot` | Left foot |
| `right-foot` | Right foot |
| `sacrum` | Sacrum |
| `abdomen` | Abdomen |

### wound-type: `http://example.org/fhir/wound/CodeSystem/wound-type`
Used in: wound assessment `valueCodeableConcept`.

| Code | Display |
|---|---|
| `venous-leg-ulcer` | Venous leg ulcer |
| `arterial-ulcer` | Arterial ulcer |
| `diabetic-foot-ulcer` | Diabetic foot ulcer |
| `pressure-injury` | Pressure injury |
| `surgical-wound` | Non-healing surgical wound |

### assessment-item: `http://example.org/fhir/wound/CodeSystem/assessment-item`
Used in: wound assessment `component.code`.

| Code | Display |
|---|---|
| `length` | Wound length |
| `width` | Wound width |
| `exudate` | Exudate amount |
| `pain` | Pain score |
| `tissue` | Predominant wound bed tissue |

### exudate-amount: `http://example.org/fhir/wound/CodeSystem/exudate-amount`
Used in: wound assessment, `valueCodeableConcept` of the `exudate` component.

| Code | Display |
|---|---|
| `none` | None |
| `scant` | Scant |
| `moderate` | Moderate |
| `heavy` | Heavy |

### wound-bed-tissue: `http://example.org/fhir/wound/CodeSystem/wound-bed-tissue`
Used in: wound assessment, `valueCodeableConcept` of the `tissue` component.

| Code | Display |
|---|---|
| `epithelial` | Epithelial tissue |
| `granulation` | Granulation tissue |
| `slough` | Slough |
| `necrotic` | Necrotic tissue |

### dressing-type: `http://example.org/fhir/wound/CodeSystem/dressing-type`
Used in: dressing change `usedCode`.

| Code | Display |
|---|---|
| `foam` | Foam dressing |
| `alginate` | Alginate dressing |
| `hydrogel` | Hydrogel |
| `silver` | Silver antimicrobial dressing |
| `compression` | Compression bandage |
| `negative-pressure` | Negative pressure wound therapy dressing |
| `contact-layer` | Silicone wound contact layer |

The code `hydrocolloid` (Hydrocolloid dressing) has been withdrawn: it is no
longer in the list and is not allowed.

## Extensions

| Extension | url | Value | Carried on | How many |
|---|---|---|---|---|
| Photo consent | `http://example.org/fhir/wound/StructureDefinition/photo-consent` | `valueBoolean` | the Encounter itself (`Encounter.extension`), home visit | exactly 1, required |
| Next dressing due | `http://example.org/fhir/wound/StructureDefinition/next-dressing-due` | `valueDate` | the Procedure itself (`Procedure.extension`), dressing change | exactly 1, required |

Each extension carries its value in the one type given; a value of any other
type does not meet the brief.

## Rules between items

- **R1** Home visit: if the visit type is `first-assessment`, the referral-number
  identifier is required. For the other visit types it stays optional.
- **R2** Wound assessment: the wound width is not greater than the wound length
  (equal is allowed). We measure length as the longest dimension.
- **R3** Dressing change: the next-dressing-due date is not before the date of
  `performedDateTime` (its date part as written, `YYYY-MM-DD`). The same day is allowed.
- **R4** Dressing change: if any dressing applied is `compression`, the wound
  site is `left-lower-leg` or `right-lower-leg`.
- **R5** Home visit: time with patient, if given, is at least 5 and at most 240
  minutes.
- **R6** Wound assessment: wound length and wound width are each greater than 0
  and at most 100 cm.
- **R7** Wound assessment: the pain score, if given, is an integer from 0 to 10
  inclusive.
- **R8** Wound assessment: if the wound type is `diabetic-foot-ulcer`, the wound
  site is `left-foot` or `right-foot`.
