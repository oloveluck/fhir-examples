# Home blood-pressure monitoring service — requirements, version 3

## 1. What the service is for

The clinic runs a home blood-pressure monitoring programme. Patients are enrolled in it, each
is lent one or more blood-pressure monitors, and readings taken at home are sent to the clinic.
This service keeps those three kinds of record and answers the questions the clinic's other
software asks of them, over FHIR R4 (4.0.1) REST as CONTRACT.md describes.

| Kind of record | FHIR R4 resource type |
|---|---|
| Enrolled patient | `Patient` |
| Monitor lent to a patient | `Device` |
| Blood-pressure reading | `Observation` |

The service's own code systems are under `http://example.org/fhir/homebp/CodeSystem/`.

## 2. General

- G1. A request body holds `resourceType`, `id` (in a `PUT`; a `POST` body has none) and the
  elements named in the tables of section 3 — nothing else is sent. Elements of FHIR datatypes
  that the tables do not name (for example `display` in a Coding or `unit` in a Quantity) may be
  present and are not checked.
- G2. A write (`PUT` or `POST`) is accepted only when the record meets every data item of its
  table, every rule R of section 5 and every rule X of section 6. Otherwise it is refused (4xx)
  and the store is left exactly as it was. Every requirement is checked on every create and every
  update alike.
- G3. A reference is written as a relative literal reference `"<Type>/<id>"` in `reference`, for
  example `{"reference": "Patient/p1"}`. A reference to a record of any other type, or in any
  other form, does not meet its data item.
- G4. "Exactly one coding from L" means: the CodeableConcept has a `coding` array of exactly one
  Coding, whose `system` is the system of L and whose `code` is one of the codes of L. `display`
  is optional and not checked; `text` is not checked (a CodeableConcept with `text` and no
  `coding` does not meet it).
- G5. A string required by a table must be non-empty.
- G6. The service keeps every element of an accepted record as it was sent (keys and the order
  of array entries) and answers a read with it, `id` included.
- G7. `POST /Type` creates a record exactly as a `PUT` of a new id would, the service choosing
  the id.

## 3. Records and their data items

### 3.1 Patient — an enrolled patient

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Enrolment number | `identifier` | required | exactly 1 | an Identifier with `system` `http://example.org/fhir/homebp/enrolment-number` and a `value` as R1 says |
| Name | `name` | required | exactly 1 | a HumanName |
| Family name | `name.family` | required | 1 | string |
| Given names | `name.given` | optional | 0..* | strings |
| Gender | `gender` | required | 1 | `male`, `female`, `other` or `unknown` |
| Birth date | `birthDate` | required | 1 | a date, as R2 says |
| Phone | `telecom` | optional | 0..1 | a ContactPoint with `system` `phone` and a `value` (string); any other `system` is refused |
| Active | `active` | optional | 0..1 | `true` or `false` |

### 3.2 Device — a monitor lent to a patient

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Serial number | `serialNumber` | required | 1 | string |
| Kind of monitor | `type` | required | 1 | exactly one coding from the list *device-kind* (section 4.1) |
| Status | `status` | required | 1 | `active` (with the patient) or `inactive` (returned); `entered-in-error` and `unknown` are refused |
| Patient lent to | `patient` | required | 1 | a reference to a Patient (`"Patient/<id>"`), see X1 |
| Manufacturer | `manufacturer` | optional | 0..1 | string |
| Manufacture date | `manufactureDate` | optional | 0..1 | a full date, as R3 says |
| Expiry date | `expirationDate` | optional | 0..1 | a full date, as R3 and R4 say |

### 3.3 Observation — a blood-pressure reading

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | `final`, `amended` or `entered-in-error`; every other status is refused |
| Category | `category` | required | exactly 1 | a CodeableConcept with exactly one coding: system `http://terminology.hl7.org/CodeSystem/observation-category`, code `vital-signs` |
| Code | `code` | required | 1 | exactly one coding: system `http://loinc.org`, code `85354-9` (Blood pressure panel with all children optional) |
| Patient | `subject` | required | 1 | a reference to a Patient (`"Patient/<id>"`), see X1 and X4 |
| Time taken | `effectiveDateTime` | required | 1 | a dateTime, as R7 says; see X4 |
| Monitor | `device` | optional | 0..1 | a reference to a Device (`"Device/<id>"`), see X2 and R8; absent when the reading was not taken with a lent monitor |
| Position | `method` | required | 1 | exactly one coding from the list *reading-position* (section 4.2) |
| Arm | `bodySite` | required | 1 | exactly one coding from the list *arm* (section 4.3): the arm the cuff was on |
| Systolic pressure | `component` whose `code` is LOINC `8480-6`: its `valueQuantity` | required | exactly 1 such component | a Quantity with a numeric `value`, `system` `http://unitsofmeasure.org`, `code` `mm[Hg]`; see R5, R6 |
| Diastolic pressure | `component` whose `code` is LOINC `8462-4`: its `valueQuantity` | required | exactly 1 such component | as systolic: numeric `value`, UCUM `mm[Hg]`; see R5, R6 |
| Heart rate | `component` whose `code` is LOINC `8867-4`: its `valueQuantity` | optional (required when `device` is given, R8) | 0 or 1 such component | numeric `value`, `system` `http://unitsofmeasure.org`, `code` `/min`; see R5 |

A component's `code` holds exactly one coding with system `http://loinc.org` and one of the three
codes above; a component with any other code is refused. Each component carries its value in
`valueQuantity`.

## 4. Coded lists

### 4.1 device-kind — `http://example.org/fhir/homebp/CodeSystem/device-kind`

| Code | Display |
|---|---|
| `upper-arm` | Upper-arm cuff monitor |
| `wrist` | Wrist cuff monitor |

No other code is allowed in this system.

### 4.2 reading-position — `http://example.org/fhir/homebp/CodeSystem/reading-position`

The position the patient was in when the reading was taken.

| Code | Display |
|---|---|
| `seated` | Seated |
| `supine` | Lying on the back |
| `standing-1min` | Standing, 1 minute after rising |
| `standing-3min` | Standing, 3 minutes after rising |

No other code is allowed in this system. The code `standing` (Standing) is withdrawn: a write
carrying it — a create or an update — is refused.

### 4.3 arm — SNOMED CT codes, system `http://snomed.info/sct`

| Code | Display |
|---|---|
| `368208006` | Left upper arm structure |
| `368209003` | Right upper arm structure |

No other code, and no other system, is allowed in `Observation.bodySite`.

### 4.4 Standard codes fixed by the service

| Where | System | Code | Meaning |
|---|---|---|---|
| `Observation.category` | `http://terminology.hl7.org/CodeSystem/observation-category` | `vital-signs` | Vital Signs |
| `Observation.code` | `http://loinc.org` | `85354-9` | Blood pressure panel with all children optional |
| systolic component `code` | `http://loinc.org` | `8480-6` | Systolic blood pressure |
| diastolic component `code` | `http://loinc.org` | `8462-4` | Diastolic blood pressure |
| heart-rate component `code` | `http://loinc.org` | `8867-4` | Heart rate |
| pressure units | `http://unitsofmeasure.org` | `mm[Hg]` | millimetre of mercury |
| heart-rate unit | `http://unitsofmeasure.org` | `/min` | per minute |

## 5. Rules of one record

- **R1** (Patient) The enrolment number's `value` is `BP-` followed by exactly six digits 0–9
  (`BP-100001`); upper case, nothing before or after.
- **R2** (Patient) `birthDate` is a full date `YYYY-MM-DD`; a year alone (`1958`) or a year and
  month (`1958-04`) is refused.
- **R3** (Device) `manufactureDate` and `expirationDate`, when given, are each a full date
  `YYYY-MM-DD` with no time; a partial date (`2024-05`, `2029`) or a date with a time is refused.
- **R4** (Device) When both `manufactureDate` and `expirationDate` are given, `expirationDate` is
  not before `manufactureDate` (the same day is accepted).
- **R5** (Observation) Values are within these ranges, bounds included: systolic 50–300 mm[Hg];
  diastolic 30–200 mm[Hg]; heart rate, when given, 20–250 /min.
- **R6** (Observation) The systolic value is greater than the diastolic value (equal is refused).
- **R7** (Observation) `effectiveDateTime` is given to the second in UTC, in exactly the form
  `YYYY-MM-DDThh:mm:ssZ` (`2026-03-15T07:30:00Z`). A date alone, a time with an offset other than
  `Z` (`+01:00`), or fractional seconds is refused.
- **R8** (Observation) When `device` is given, the heart-rate component is given too (every lent
  monitor reports the heart rate). A reading without `device` may give it or leave it out.

## 6. Rules across records

- **X1** A Device's `patient` and an Observation's `subject` refer to a Patient the service holds.
  A write that refers to a Patient it does not hold is refused.
- **X2** When an Observation gives `device`, the service holds that Device (not deleted) and the
  Device's `patient` refers to the same Patient as the Observation's `subject`, as the Device is
  held at the moment of the write. Readings already held are not re-checked when a Device is
  later updated or deleted.
- **X3** An Observation the service holds with status `entered-in-error` cannot be changed: every
  update (`PUT`) of it is refused, whatever it sends. (A reading may be created with status
  `entered-in-error`; it is then held that way for good.)
- **X4** A patient has no two readings taken at the same moment: a write of an Observation whose
  status is not `entered-in-error` is refused when the service holds another Observation (another
  id) whose status is not `entered-in-error`, with the same `subject` and the same
  `effectiveDateTime`. Readings with status `entered-in-error` take no part in this rule, and an
  update of a reading does not conflict with its own earlier version.

## 7. Queries

The service answers these searches with a Bundle of type `searchset`. Its `entry` holds the
matching resources (with `search.mode` `match`) and, for `_include`, the included resources
(`search.mode` `include`). `total` is always given: the number of all matching resources of the
searched type, not counting included ones and not limited by `_count`. A search that matches
nothing answers 200 with `total` 0.

Search parameters:

| Type | Parameter | Type of parameter | Element read | Defined by |
|---|---|---|---|---|
| Patient | `identifier` | token | `Patient.identifier` | FHIR R4 |
| Device | `patient` | reference | `Device.patient` | FHIR R4 |
| Device | `status` | token | `Device.status` | FHIR R4 |
| Observation | `patient` | reference | `Observation.subject` (a Patient) | FHIR R4 |
| Observation | `date` | date | `Observation.effectiveDateTime` | FHIR R4 |
| Observation | `method` | token | `Observation.method` | FHIR R4 |
| Observation | `body-site` | token | `Observation.bodySite` | this service |

How they match:
- A reference is given as `Patient/<id>` or as the id alone; it matches records referring to that
  Patient.
- A token is given as `system|code` (matches a coding, or identifier, with that system and that
  code or value exactly) or as the code alone (matches that code or value in any system). Device
  `status` is given as the code alone. Matching is exact and case-sensitive.
- A date is given as `YYYY-MM-DD` or `YYYY-MM-DDThh:mm:ssZ`, optionally after a prefix `eq`, `ge`,
  `gt`, `le` or `lt` (no prefix means `eq`). All times are UTC. A day stands for the range from
  `T00:00:00Z` to `T23:59:59Z` of that day (a dateTime, for itself alone). With that range
  [start, end] a reading taken at instant t matches: `eq` start ≤ t ≤ end; `ge` t ≥ start;
  `gt` t > end; `le` t ≤ end; `lt` t < start.
- Several values separated by a comma match any of them (OR). Different parameters, and a
  parameter given twice (`date=ge…&date=le…`), must all match (AND).
- The parameters may be combined freely with each other and with the result parameters below.

Result parameters on Observation searches:
- `_sort=date` sorts the matches by `effectiveDateTime`, earliest first; `_sort=-date` latest
  first. (Clients sort only results that hold no two readings with the same time.)
- `_count=n` returns only the first n matches (the first page) in the order `_sort` gives; it is
  sent only together with `_sort`. `total` still counts all matches.
- `_summary=count` answers a Bundle with `total` and no entries.
- `_include=Observation:device` adds, once each, the Devices the matching readings refer to in
  `device`, among those the service holds (a deleted Device is not included).

The clinic's questions:

- **Q1** All readings of a patient: `GET /Observation?patient=<id>`.
- **Q2** A patient's readings within dates, optionally in time order:
  `GET /Observation?patient=<id>&date=ge2026-03-01&date=le2026-03-31&_sort=date` (any of the date
  prefixes; one or two `date` values; `_sort=date` or `-date` or none).
- **Q3** A patient's readings taken in a position:
  `GET /Observation?patient=<id>&method=standing-1min` (a token, one or several codes).
- **Q4** A patient's monitors, or the monitors with a status:
  `GET /Device?patient=<id>&status=active` (either parameter alone or both).
- **Q5** How many readings a patient has (optionally within dates):
  `GET /Observation?patient=<id>&_summary=count`.
- **Q6** A patient's latest (or earliest) readings, one page:
  `GET /Observation?patient=<id>&_sort=-date&_count=3`.
- **Q7** A patient's readings with the monitors that took them:
  `GET /Observation?patient=<id>&_include=Observation:device` (may be combined with `date` or
  `method`).
- **Q8** The patient with an enrolment number:
  `GET /Patient?identifier=http://example.org/fhir/homebp/enrolment-number|BP-100001` (or the
  value alone; several values with commas).
- **Q9** Readings taken on an arm, of a patient or of all patients:
  `GET /Observation?patient=<id>&body-site=368209003` (a token: `http://snomed.info/sct|368209003`
  or the code alone; several codes with commas; may be combined with `date`, `_sort` and
  `_summary=count`).

## 8. Life of the records

- **L1** Patient: created and updated with `PUT` (create also with `POST`). A Patient is never
  deleted: `DELETE /Patient/<id>` is refused and the Patient stays as it was.
- **L2** Device: created and updated with `PUT` (also `POST`); an update may change any item,
  the patient lent to included (the monitor is re-lent). `DELETE /Device/<id>` of a Device held
  removes it: afterwards a read answers 410 Gone, it matches no search, it is not included by
  `_include`, and no new or updated reading may refer to it (X2). Readings that already refer to
  it keep their `device` reference as it was. A deleted Device's id is not written again, and its
  history is not asked for.
- **L3** Observation: created and updated with `PUT` (also `POST`) — an update may change any
  item, subject to X3 and X4. A reading is never deleted: `DELETE /Observation/<id>` is refused
  and the reading stays as it was; a reading recorded wrongly is updated to status
  `entered-in-error`. Readings with status `entered-in-error` still match searches.
- **L4** Patient and Observation keep their versions: `GET /Patient/<id>/_history` and
  `GET /Observation/<id>/_history` answer a Bundle of type `history` holding every version of the
  record, newest first — one version for the create and one for each accepted update (even an
  update that changes nothing). A refused write adds no version.
- **L5** Reading a record of a kind the service keeps that has never been created answers 404.
