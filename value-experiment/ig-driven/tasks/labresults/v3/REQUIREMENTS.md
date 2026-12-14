# Laboratory results service — requirements, version 3

## 1. What the service is for

A small laboratory keeps its patients, the tests ordered for them and the results it reports for
those tests in this service. The clinic's other software (ordering, the patient chart, the laboratory
bench) talks to it over FHIR R4 (4.0.1) REST, JSON only. A doctor's software orders a test (a
ServiceRequest); the laboratory reports its result (an Observation) for that order, first perhaps as
preliminary, then final, and corrects it when a reported result turns out wrong.

The service keeps three kinds of record:

| Kind of record | FHIR R4 resource type | Refers to |
|---|---|---|
| Patient | `Patient` | — |
| Test order | `ServiceRequest` | the Patient |
| Test result | `Observation` | the Patient and the test order |

## 2. General

G1. The service answers at `http://localhost:PORT/` (`./serve PORT`), starts with an empty store, and
answers `GET /metadata` with 200 and a CapabilityStatement once it is ready.

G2. The service's own code systems are under `http://example.org/fhir/labresults/CodeSystem/`.

G3. Writes. `PUT /Type/id` creates the record when the service holds none with that id and updates it
otherwise; the body's `id` is the id in the path. `POST /Type` creates a record with an id the
service chooses; the body carries no `id`. A write is accepted (2xx) when the record meets every
requirement of this document: its data items (section 4), the rules of one record (section 5) and
the rules across records (section 6). Otherwise it is refused with a 4xx status and an
OperationOutcome, and the store is left exactly as it was (no record, no version is added or changed).

G4. Data items. Each kind of record has a table of data items. "Required" means the element must be
present; "optional" means it may be left out; "how many" is the number of repetitions allowed. A
value outside what the table allows is refused. Elements a table does not list may be present in a
body; the service does not check them and need not keep them, and the clients do not read them back.
Bodies carry no `meta`.

G5. Kinds of value used in the tables:
- full date: a FHIR date written in full, `YYYY-MM-DD` (a real calendar date). A partial date
  (`1980`, `1980-04`) or a date with a time is refused where a full date is required.
- coding of a list: a CodeableConcept with exactly one `coding`, whose `system` is the list's system
  and whose `code` is one of the list's codes. The coding's `display` may be given and is not
  checked; the CodeableConcept's `text` is not checked.
- reference to a kind: a Reference whose `reference` is the relative literal `Type/id`
  (`Patient/p1`, `ServiceRequest/sr1`).
- non-empty string: a JSON string with at least one character other than white space.

G6. Reads. `GET /Type/id` answers the record as last accepted, with every data item of its table as
the client wrote it, its `id`, and `meta.versionId` (see L4). A record the service does not hold
(never created, or deleted) answers 404 or 410.

G7. Comparing dates. All dates the rules and queries compare are full dates, compared as calendar
days; "not before" means the same day or later.

## 3. Coded lists

### 3.1 Laboratory tests — `http://example.org/fhir/labresults/CodeSystem/lab-test`

The tests the laboratory performs. No other code is allowed in this system. Each test has the one
unit (a UCUM code) its results are reported in.

| code | display | result unit (UCUM) |
|---|---|---|
| `GLU` | Glucose | `mmol/L` |
| `HGB` | Hemoglobin | `g/dL` |
| `K` | Potassium | `mmol/L` |
| `NA` | Sodium | `mmol/L` |
| `TSH` | Thyroid stimulating hormone | `m[IU]/L` |
| `HBA1C` | Hemoglobin A1c | `%` |

`CRP` (C-reactive protein) is withdrawn: the laboratory no longer performs it, and a ServiceRequest
or Observation with the code `CRP` is refused like any code not in the list.

### 3.2 Result flags — `http://example.org/fhir/labresults/CodeSystem/flag`

How a result stands against the reference range. No other code is allowed in this system.

| code | display |
|---|---|
| `L` | Below reference range |
| `N` | Within reference range |
| `H` | Above reference range |
| `C` | Critical value |

### 3.3 Standard codes the service uses

| Use | system | code(s) allowed |
|---|---|---|
| ServiceRequest category (fixed) | `http://snomed.info/sct` (SNOMED CT) | `108252007` Laboratory procedure |
| Observation category (fixed) | `http://terminology.hl7.org/CodeSystem/observation-category` | `laboratory` |
| Why a result has no value | `http://terminology.hl7.org/CodeSystem/data-absent-reason` | `not-performed` Not Performed, `error` Error (no other code of that system) |
| Result units | `http://unitsofmeasure.org` (UCUM) | the unit of the test, table 3.1 |
| Patient identifier (MRN) | identifier system `http://example.org/fhir/labresults/mrn` | any non-empty value |

### 3.4 FHIR codes allowed

Of FHIR's own value sets, only these codes are accepted (others are refused):

| Element | codes accepted |
|---|---|
| `Patient.gender` | `male`, `female`, `other`, `unknown` |
| `Patient.telecom.system` | `phone`, `email` |
| `ServiceRequest.status` | `active`, `completed`, `revoked` |
| `ServiceRequest.intent` | `order` |
| `ServiceRequest.priority` | `routine`, `urgent`, `stat` |
| `Observation.status` | `preliminary`, `final`, `corrected`, `cancelled` |

## 4. Records

### 4.1 Patient (`Patient`)

A person the laboratory reports results for.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Medical record number | `identifier` | required | exactly 1 | `system` = `http://example.org/fhir/labresults/mrn`; `value` a non-empty string |
| Active | `active` | optional | 0..1 | `true` or `false` |
| Name | `name` | required | exactly 1 | a HumanName; its `family` is required, a non-empty string |
| Given names | `name.given` (in the one `name`) | optional | 0..3 | strings |
| Gender | `gender` | required | 1 | `male`, `female`, `other`, `unknown` |
| Birth date | `birthDate` | required | 1 | full date |
| Date of death | `deceasedDateTime` | optional | 0..1 | full date (R1) |
| Contacts | `telecom` | optional | 0..2 | each: `system` `phone` or `email` (required), `value` a non-empty string (required) |

### 4.2 Test order (`ServiceRequest`)

One laboratory test ordered for one patient.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | `active` (ordered, not yet done), `completed` (done), `revoked` (withdrawn) |
| Intent | `intent` | required | 1 | `order` only |
| Category | `category` | required | exactly 1 | coding fixed to SNOMED CT: `system` `http://snomed.info/sct`, `code` `108252007` |
| Test | `code` | required | 1 | coding of the lab-test list (3.1) |
| Patient | `subject` | required | 1 | reference to a Patient (X1) |
| Ordered on | `authoredOn` | required | 1 | full date |
| Collect on | `occurrenceDateTime` | optional | 0..1 | full date (R2) |
| Priority | `priority` | optional | 0..1 | `routine`, `urgent`, `stat` (R3) |
| Note | `note` | optional | 0..1 | an Annotation with its `text` |

### 4.3 Test result (`Observation`)

The result of one ordered test.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | `preliminary`, `final`, `corrected`, `cancelled` (R5, X3) |
| Category | `category` | required | exactly 1 | coding fixed to `system` `http://terminology.hl7.org/CodeSystem/observation-category`, `code` `laboratory` |
| Test | `code` | required | 1 | coding of the lab-test list (3.1) |
| Patient | `subject` | required | 1 | reference to a Patient (X2) |
| Order | `basedOn` | required | exactly 1 | reference to a ServiceRequest (X2) |
| Result date | `effectiveDateTime` | required | 1 | full date: the day the specimen was taken |
| Value | `valueQuantity` | optional | 0..1 | a Quantity with `value` (a number, required), `system` `http://unitsofmeasure.org` (required), `code` (the UCUM unit, required); `unit` may be given and is not checked (R4–R7) |
| Reason for no value | `dataAbsentReason` | optional | 0..1 | coding with `system` `http://terminology.hl7.org/CodeSystem/data-absent-reason`, `code` `not-performed` or `error` (R4, R5) |
| Flag | `interpretation` | optional | 0..1 | coding of the flag list (3.2) (R9) |
| Released at | `issued` | required | 1 | an instant in UTC: `YYYY-MM-DDThh:mm:ssZ`, fractions of a second allowed (`…:ss.250Z`); an instant with any other offset (`+01:00`) is refused (R8) |

## 5. Rules of one record

- **R1** (Patient) When `deceasedDateTime` is given, it is not before `birthDate`.
- **R2** (ServiceRequest) When `occurrenceDateTime` is given, it is not before `authoredOn`.
- **R3** (ServiceRequest) When `priority` is `stat`, a `note` is given.
- **R4** (Observation) One of `valueQuantity` and `dataAbsentReason` is given. (FHIR itself does not
  allow both.)
- **R5** (Observation) When `status` is `cancelled`, `valueQuantity` is not given; when `status` is
  `final` or `corrected`, `dataAbsentReason` is not given. (A `preliminary` result may have either.)
- **R6** (Observation) `valueQuantity.value` is at least 0 and at most 1000.
- **R7** (Observation) `valueQuantity.code` is the result unit of the Observation's test (table 3.1),
  exactly as written there.
- **R8** (Observation) The day of `issued` (its first ten characters, `YYYY-MM-DD`, in UTC) is not
  before `effectiveDateTime`.
- **R9** (Observation) `interpretation` is given only when `valueQuantity` is given (a result with no
  value carries no flag).

## 6. Rules across records

A rule across records is checked when the record it names is written (created or updated), against
what the service holds at that moment.

- **X1** A ServiceRequest's `subject` refers to a Patient the service holds.
- **X2** An Observation's `basedOn` refers to a ServiceRequest the service holds, and that
  ServiceRequest
  - has the same `subject` as the Observation (the same Patient id),
  - has the same test `code` as the Observation, and
  - does not have the status `revoked`, and
  - has an `authoredOn` not after the Observation's `effectiveDateTime` (a result is not dated
    before its order).
- **X3** An update of an Observation is refused when the Observation the service holds has the status
  `cancelled`. When the held Observation has the status `final` or `corrected`, the update must have
  the status `corrected` or `cancelled`. (A held `preliminary` Observation may be updated to any
  status.) A result once reported is thus only corrected or cancelled, never sent back.
- **X4** An update of a ServiceRequest is refused when the ServiceRequest the service holds has the
  status `completed` or `revoked`.

## 7. Queries

### 7.1 How searches answer

- A search answers 200 with a Bundle of `type` `searchset`. Each matching record is an entry (its
  `search.mode` `match`). The Bundle's `total` is the number of all matching records (not only the
  ones on the page), not counting included records.
- Deleted records never match.
- Several different parameters are combined with AND; a parameter given twice is combined with AND;
  several values in one parameter, separated by commas, are combined with OR.
- Without `_sort` the order of the entries is not specified.
- `_sort=<param>` sorts the matches by that parameter ascending, `_sort=-<param>` descending. The
  clients sort only when no two matches have the same value.
- `_count=n` (n ≥ 1) makes the Bundle hold only the first n matches in the sorted order (`total`
  still counts all). The clients give `_count` only together with `_sort`.
- `_summary=count` answers a Bundle with `total` and no entries.
- `_include=Observation:based-on` adds to the Bundle the ServiceRequests the matching Observations of
  the Bundle refer to in `basedOn`, each once, with `search.mode` `include`.

### 7.2 Search parameters (all as FHIR R4 defines them)

| Resource | Parameter | Type | Element read | Written as |
|---|---|---|---|---|
| Patient | `identifier` | token | `Patient.identifier` | `system\|value` or `value` |
| ServiceRequest | `patient` | reference | `ServiceRequest.subject` | `Patient/id` or `id` |
| ServiceRequest | `status` | token | `ServiceRequest.status` | code |
| ServiceRequest | `authored` | date | `ServiceRequest.authoredOn` | full date with optional prefix |
| Observation | `patient` | reference | `Observation.subject` | `Patient/id` or `id` |
| Observation | `code` | token | `Observation.code` | `system\|code` or `code` |
| Observation | `date` | date | `Observation.effectiveDateTime` | full date with optional prefix |
| Observation | `status` | token | `Observation.status` | code |
| Observation | `based-on` | reference | `Observation.basedOn` | `ServiceRequest/id` or `id` |

A token given as `system|code` matches only a coding (or identifier) with that system and code; a
code alone matches any system. A date value is a full date with the prefix `eq` (the default when no
prefix is given), `ge`, `gt`, `le` or `lt`, compared with the record's full date. `_sort` takes
`authored` on ServiceRequest and `date` on Observation. `_count` is used on ServiceRequest and
Observation searches, `_summary=count` on all three, `_include=Observation:based-on` on Observation
searches. The parameters of a resource may be combined in any way.

### 7.3 The clients' questions

- **Q1** Find a patient by medical record number:
  `GET /Patient?identifier=http://example.org/fhir/labresults/mrn|MRN-001` (or `identifier=MRN-001`).
- **Q2** Results of a patient for one or more tests:
  `GET /Observation?patient=p1&code=GLU` (also `code=<system>|GLU`, `code=GLU,HGB`, or either
  parameter alone).
- **Q3** Results of a patient taken in a date range:
  `GET /Observation?patient=p1&date=ge2026-03-01&date=le2026-03-31` (any prefixes; `date` alone).
- **Q4** Results by status: `GET /Observation?status=final,corrected&patient=p1` (patient optional).
- **Q5** Orders of a patient by status, newest first:
  `GET /ServiceRequest?patient=p1&status=active&_sort=-authored` (also with `authored=` and with
  `_count`).
- **Q6** The newest results of a patient, a page at a time:
  `GET /Observation?patient=p1&_sort=-date&_count=10` (ascending with `_sort=date`).
- **Q7** How many results a patient has: `GET /Observation?patient=p1&_summary=count` (with other
  parameters such as `status`, and on Patient searches).
- **Q8** Results together with their orders:
  `GET /Observation?patient=p1&_include=Observation:based-on`.
- **Q9** The results reported for one order:
  `GET /Observation?based-on=ServiceRequest/sr1` (also `based-on=sr1`, `based-on=sr1,sr2`, and
  combined with the other parameters, `_sort`, `_summary=count` and `_include`).

## 8. Life of a record

- **L1** Patient: created by PUT or POST and updated by PUT. A Patient is never deleted:
  `DELETE /Patient/id` is refused and the Patient stays as it was.
- **L2** ServiceRequest: created by PUT or POST and updated by PUT (within X4). A ServiceRequest is
  never deleted (it is revoked instead): `DELETE /ServiceRequest/id` is refused and it stays as it was.
- **L3** Observation: created by PUT or POST and updated by PUT (within X3). An Observation the service
  holds may be deleted (a result entered in error): `DELETE /Observation/id` answers 2xx; afterwards
  `GET /Observation/id` answers 404 or 410 and the Observation matches no search. The clients do not
  use the id of a deleted Observation again, and do not ask for its history.
- **L4** Versions are kept for all three kinds. Every accepted create or update makes a new version;
  a refused write makes none. `meta.versionId` is `"1"` for the version a create makes and goes up by
  one with each update (`"2"`, `"3"`, …). `GET /Type/id/_history` answers a Bundle of `type` `history`
  with one entry per version, newest first.
