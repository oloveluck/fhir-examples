# Donor screening and donations — brief, version 3

## The service

We are a regional blood donation service. Donors come to our donation centre or to one of our mobile
units. Every visit starts with a **health screening** by a nurse: hemoglobin from a finger-prick,
blood pressure, body weight and, when needed, temperature. The nurse decides whether the donor is
eligible today or deferred (for a while or for good) and why. An eligible donor then gives a
**donation** — whole blood, plasma or platelets — in a session run by one phlebotomist. We also keep
a **donor record** for every registered donor.

This brief says what our staff record and the rules those records must meet. A guide for it is a set
of FHIR R4 (4.0.1) conformance resources under the canonical base `http://example.org/fhir/donation`.

There are three kinds of record:

| Kind of record | FHIR resource | Profile id | Profile url |
|---|---|---|---|
| Donor | Patient | `donor` | `http://example.org/fhir/donation/StructureDefinition/donor` |
| Health screening | Observation | `donor-screening` | `http://example.org/fhir/donation/StructureDefinition/donor-screening` |
| Donation session | Procedure | `donation-session` | `http://example.org/fhir/donation/StructureDefinition/donation-session` |

Each record names the one profile it is held to in `meta.profile`.

## How to read the tables

- **Element** is the element as FHIR JSON names it. For a choice element we give the one type it
  takes (`effectiveDateTime`); the other types of that choice element are not allowed.
- **How many** gives the least and most number of times the item may be given. An item that is
  "required" must be given at least once.
- A coded item "from list X" holds a CodeableConcept (or Coding) whose code comes from our code
  system X (see *Coded lists*). A CodeableConcept holds **exactly one** coding; that coding has the
  list's code system url as `system` and one of the list's codes as `code`. No other code and no other
  system is allowed there. A `display`, when given, is the display shown in the list.
- A reference "to a Patient" (Practitioner, Observation, Location) has a `reference` of the form
  `Patient/<id>`; a reference given only by display or to another resource type does not do.
- A quantity in a stated unit has a numeric `value`, `system` `http://unitsofmeasure.org` and `code`
  equal to the UCUM code given; `unit` is free text and may be left out.
- Elements of the resource that the tables do not name are not ours to rule on: a record may hold them
  or not. Where a table says "no other entries", that element allows nothing beyond what it lists.
- Everything the FHIR R4 specification itself requires still holds.

## Donor — Patient, profile `donor`

The donor's registration. 8 items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Donor number | `identifier` entry with `system` = `http://example.org/fhir/donation/donor-number` | required | 1..1 | `value` required; the letter `D` and 7 digits (rule 1) |
| National id number | `identifier` entry with `system` = `http://example.org/fhir/donation/national-id` | optional | 0..1 | `value` required (any text) |
| Record in use | `active` | required | 1..1 | fixed: `true` |
| Name | `name` | required | 1..1 | `family` required; `given` optional, any number |
| Gender | `gender` | required | 1..1 | any FHIR administrative gender: `male`, `female`, `other`, `unknown` |
| Date of birth | `birthDate` | required | 1..1 | a date |
| Phone and email | `telecom` | optional | 0..* | any contact point |
| Blood group | extension `blood-group` | optional | 0..1 | `valueCoding` from list *Blood group* |

`identifier` is told apart by `system`: the donor number entry is required (exactly one), the national
id entry is optional (at most one), and there are **no other entries** — an identifier with any other
system, or with no system, is not allowed. Every identifier entry has a `value`.

The blood group is left out until our laboratory has typed the donor's first donation.

## Health screening — Observation, profile `donor-screening`

One record per screening, made by the nurse before a donation. 12 items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Record status | `status` | required | 1..1 | fixed: `final` |
| Category | `category` | required | 1..1 | fixed: exactly one coding, `system` `http://terminology.hl7.org/CodeSystem/observation-category`, `code` `exam` |
| Screening type | `code` | required | 1..1 | from list *Screening type* |
| Donor | `subject` | required | 1..1 | reference to a Patient |
| Screened at | `effectiveDateTime` | required | 1..1 | a dateTime |
| Outcome | `valueCodeableConcept` | required | 1..1 | from list *Screening outcome* |
| Deferral reason | extension `deferral-reason` | optional (rule 2) | 0..* | `valueCoding` from list *Deferral reason* |
| Hemoglobin | `component` entry, code LOINC `718-7` | required | 1..1 | `valueQuantity` in g/dL (UCUM `g/dL`) |
| Systolic blood pressure | `component` entry, code LOINC `8480-6` | required | 1..1 | `valueQuantity` in mm Hg (UCUM `mm[Hg]`) |
| Diastolic blood pressure | `component` entry, code LOINC `8462-4` | required | 1..1 | `valueQuantity` in mm Hg (UCUM `mm[Hg]`) |
| Body weight | `component` entry, code LOINC `29463-7` | required | 1..1 | `valueQuantity` in kg (UCUM `kg`) |
| Body temperature | `component` entry, code LOINC `8310-5` | optional | 0..1 | `valueQuantity` in degrees Celsius (UCUM `Cel`) |

`component` is told apart by its `code`: each entry's `code` holds exactly one coding with `system`
`http://loinc.org` and the LOINC code of the table. Hemoglobin, systolic, diastolic and body weight
are each required exactly once; body temperature at most once; there are **no other entries**. Each
entry's value is a `valueQuantity` (no other value type) with a numeric `value`, UCUM as `system` and
the UCUM code of the table as `code`.

## Donation session — Procedure, profile `donation-session`

One record per donation attempt, made by the phlebotomist. 11 items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Donation number | `identifier` | required | 1..1 | `system` fixed: `http://example.org/fhir/donation/donation-number`; `value` required (any text) |
| Session status | `status` | required | 1..1 | `completed` or `stopped` only |
| Why stopped | `statusReason` | optional (rule 5) | 0..1 | `text` required (free text) |
| Donation type | `code` | required | 1..1 | from list *Donation type* |
| Donor | `subject` | required | 1..1 | reference to a Patient |
| Session time | `performedPeriod` | required | 1..1 | `start` and `end` both required |
| Phlebotomist | `performer` | required | 1..1 | `performer.actor` is a reference to a Practitioner |
| Collection site | `location` | required | 1..1 | `location.reference` is required and has the form `Location/<id>` (the donation centre or mobile unit) |
| Screening | `reasonReference` | required | 1..1 | reference to an Observation (the screening that cleared the donor) |
| Donor reactions | `complication` | optional | 0..* | each from list *Donor reaction* |
| Collected volume | extension `collected-volume` | required | 1..1 | `valueQuantity` in mL (UCUM `mL`) |

The session time is the needle-in to needle-out time. A session that was started but ended early is
`stopped`; its collected volume is what reached the bag (possibly 0 mL).

## Coded lists

Each list is a code system of ours, with the url given. Each takes exactly the codes listed; no other
code is allowed where the list is used, and the list's codes are not allowed under any other system.

### Blood group — `http://example.org/fhir/donation/CodeSystem/blood-group`

Used in: Donor, extension `blood-group`, `valueCoding`.

| Code | Display |
|---|---|
| `O-POS` | Group O, RhD positive |
| `O-NEG` | Group O, RhD negative |
| `A-POS` | Group A, RhD positive |
| `A-NEG` | Group A, RhD negative |
| `B-POS` | Group B, RhD positive |
| `B-NEG` | Group B, RhD negative |
| `AB-POS` | Group AB, RhD positive |
| `AB-NEG` | Group AB, RhD negative |

### Screening type — `http://example.org/fhir/donation/CodeSystem/screening-type`

Used in: Health screening, `code`.

| Code | Display |
|---|---|
| `first-time` | First-time donor screening |
| `repeat` | Repeat donor screening |

### Screening outcome — `http://example.org/fhir/donation/CodeSystem/screening-outcome`

Used in: Health screening, `valueCodeableConcept`.

| Code | Display |
|---|---|
| `eligible` | Eligible to donate |
| `temporarily-deferred` | Temporarily deferred |
| `permanently-deferred` | Permanently deferred |

### Deferral reason — `http://example.org/fhir/donation/CodeSystem/deferral-reason`

Used in: Health screening, extension `deferral-reason`, `valueCoding`.

| Code | Display |
|---|---|
| `low-hemoglobin` | Hemoglobin below the donation threshold |
| `blood-pressure` | Blood pressure outside donation limits |
| `low-weight` | Body weight below the donation minimum |
| `fever` | Fever or current infection |
| `medication` | Medication that defers donation |
| `malaria-risk-travel` | Stay in a malaria risk area in the last 12 months |
| `recent-tattoo` | Tattoo or piercing in the last 4 months |

The code `recent-travel` ("Recent travel to a risk area") has been withdrawn: it is no longer in the code system and a record that uses it does not conform.

### Donation type — `http://example.org/fhir/donation/CodeSystem/donation-type`

Used in: Donation session, `code`.

| Code | Display |
|---|---|
| `whole-blood` | Whole blood donation |
| `plasma` | Plasma donation by apheresis |
| `platelets` | Platelet donation by apheresis |

### Donor reaction — `http://example.org/fhir/donation/CodeSystem/donor-reaction`

Used in: Donation session, each `complication`.

| Code | Display |
|---|---|
| `vasovagal` | Vasovagal reaction |
| `hematoma` | Hematoma at the venipuncture site |
| `citrate-reaction` | Citrate reaction |
| `arterial-puncture` | Arterial puncture |

## Extensions

FHIR has no element for these items, so they are carried as extensions in the resource's top-level
`extension` array.

| Extension | Url | Value type | Carried on | How many |
|---|---|---|---|---|
| Blood group | `http://example.org/fhir/donation/StructureDefinition/blood-group` | `valueCoding` (list *Blood group*) | Patient (Donor) | 0..1 |
| Deferral reason | `http://example.org/fhir/donation/StructureDefinition/deferral-reason` | `valueCoding` (list *Deferral reason*) | Observation (Health screening) | 0..* |
| Collected volume | `http://example.org/fhir/donation/StructureDefinition/collected-volume` | `valueQuantity` (mL, UCUM `mL`, numeric `value`) | Procedure (Donation session) | 1..1 |

Each extension has a value of the type given and no other.

## Rules between items

1. **Donor number format.** The donor number's `value` is the capital letter `D` followed by exactly
   seven digits 0–9 and nothing else (for example `D1048213`).
2. **Deferral reason exactly when deferred.** A health screening has at least one `deferral-reason`
   extension when its outcome is `temporarily-deferred` or `permanently-deferred`, and has none when
   the outcome is `eligible`.
3. **Eligible donors have enough hemoglobin.** When the outcome is `eligible` and the hemoglobin
   component has a value, that value is at least 12.5 (g/dL). 12.5 is allowed.
4. **Systolic above diastolic.** When both blood pressure components have a value, the systolic value
   is greater than the diastolic value (equal is not allowed).
5. **A reason exactly when stopped.** A donation session has a `statusReason` when its status is
   `stopped`, and has none when its status is `completed`.
6. **Volume within range.** The collected volume's value is from 0 to 800 (mL), both included.
7. **Whole blood volume.** When the donation type is `whole-blood`, the collected volume's value is at
   most 500 (mL). Plasma and platelet donations may be up to 800 mL (rule 6).
8. **Eligible donors weigh at least 50 kg.** When the outcome is `eligible` and the body weight component has a value, that value is at least 50 (kg). 50 is allowed.
