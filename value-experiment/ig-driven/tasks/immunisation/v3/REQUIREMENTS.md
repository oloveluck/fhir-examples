# School immunisation register — requirements, version 3

## 1. What the service is for

The school-age immunisation team vaccinates pupils at school sessions. The service is the team's register of:

- the **pupils** it may vaccinate, and the school each attends,
- the **consents** a parent or pupil has signed, giving or refusing consent to one or more vaccines,
- the **doses**: each vaccination given at a session, or planned and not given, and why not.

The clinic's other software (the consent-form system, the nurses' session app and the reporting tool) reads and writes the register over FHIR R4 REST, as CONTRACT.md describes. This document says which records the service keeps, what a record must meet to be accepted, which searches the clients run and how records live.

| Kind of record | FHIR R4 resource type |
|---|---|
| Pupil | Patient |
| Consent | Consent |
| Dose | Immunization |

## 2. General

1. Every record is a FHIR R4 resource of its type in JSON. The client chooses the id with `PUT /Type/id`; with `POST /Type` the service chooses it.
2. Each kind of record has the data items in its table below. "Required" items must be present; "optional" ones may be left out; "conditional" ones are required or forbidden as the rule named says. "How many" counts the repetitions of the element. A value outside what the table allows makes the record refused.
3. A record may also carry other elements FHIR R4 allows for its type. The service accepts and keeps them; no requirement reads them.
4. **A date** is a full calendar date written `YYYY-MM-DD`, with no time and no time zone (FHIR allows more precise and less precise values in these elements; this service does not). Dates are compared as calendar days. "Between A and B" includes A and B.
5. **A coding from list X** is a CodeableConcept holding exactly one `coding`, whose `system` is the url of list X and whose `code` is one of list X's codes. Its `display` may be given; it is not checked. `text` may be given and is not read.
6. **A reference to a pupil** is a Reference whose `reference` is `Patient/<id>`.
7. A write (PUT, POST, DELETE) that breaks any requirement of this document is refused with a 4xx answer and leaves the store exactly as it was. A write that meets them all is accepted.
8. Rules R are checked on the record being written alone. Rules X are checked against the records the service holds when the write arrives. A Patient that has been deleted is not held.

## 3. Pupil — Patient

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Pupil number | `identifier` | required | exactly 1 | `system` `http://example.org/fhir/immunisation/pupil-number`; `value` a string of exactly 8 digits 0–9 (R1) |
| Name | `name` | required | exactly 1 | a HumanName with `family` (a non-empty string) and `given` (one or more non-empty strings) |
| Gender | `gender` | required | 1 | `male`, `female`, `other` or `unknown` |
| Date of birth | `birthDate` | required | 1 | a date, between 2004-09-01 and 2022-08-31 (R2) |
| Parent phone | `telecom` | optional | 0 to 2 | each a ContactPoint with `system` `phone` and a non-empty `value` |
| Active | `active` | optional | 0 or 1 | `true` or `false` |
| School | `managingOrganization` | required | 1 | a Reference holding `identifier` (and, optionally, `display`) and nothing else: `identifier.system` `http://example.org/fhir/immunisation/school-urn`, `identifier.value` the school's URN, a string of exactly 6 digits 0–9 |

## 4. Consent — Consent

A consent form signed for one pupil: consent given (`permit`) or refused (`deny`) for the vaccines it names.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Consent status | `status` | required | 1 | `active` (in force), `inactive` (withdrawn or lapsed) or `entered-in-error`; FHIR's other codes (`draft`, `proposed`, `rejected`) are refused |
| Scope | `scope` | required | 1 | fixed: exactly one coding, with system `http://terminology.hl7.org/CodeSystem/consentscope`, code `treatment` |
| Category | `category` | required | exactly 1 | fixed: exactly one coding, with system `http://loinc.org`, code `59284-0` (Patient Consent) |
| Policy | `policyRule` | required | 1 | fixed: a coding from list Consent policy, code `school-immunisation` |
| Consent pupil | `patient` | required | 1 | a reference to a pupil (X1) |
| Date signed | `dateTime` | required | 1 | a date |
| Decision | `provision.type` | required | 1 | `permit` (consent given) or `deny` (consent refused) |
| Vaccines | `provision.code` | required | 1 to 4 | each a coding from list Vaccine; no vaccine twice (R4) |
| Valid period | `provision.period` | optional | 0 or 1 | a Period with `start` and `end`, both dates (R3, R9) |

`provision` is a single element holding the last three items; it has no nested `provision`.

## 5. Dose — Immunization

A dose given to a pupil at a session (`completed`), a dose planned and not given (`not-done`), or a record made in error (`entered-in-error`).

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Dose status | `status` | required | 1 | `completed`, `not-done` or `entered-in-error` |
| Reason not given | `statusReason` | conditional (R5) | 0 or 1 | a coding from list Not-done reason |
| Vaccine | `vaccineCode` | required | 1 | a coding from list Vaccine |
| Dose pupil | `patient` | required | 1 | a reference to a pupil (X1) |
| Date given | `occurrenceDateTime` | required | 1 | a date (the session day) |
| Dose number | `protocolApplied` with `doseNumberPositiveInt` | required | `protocolApplied` exactly 1, holding only `doseNumberPositiveInt` | an integer from 1 to 3 (R7) |
| Batch | `lotNumber` | conditional (R6) | 0 or 1 | a string of 1 to 20 characters |
| Dose volume | `doseQuantity` | optional, and forbidden by R6 when not given | 0 or 1 | a Quantity in millilitres (R8) |

## 6. Coded lists

### Vaccine — `http://example.org/fhir/immunisation/CodeSystem/vaccine`

| Code | Display |
|---|---|
| `hpv` | HPV vaccine |
| `td-ipv` | Td/IPV vaccine (teenage booster) |
| `menacwy` | MenACWY vaccine |
| `flu-inj` | Inactivated influenza vaccine (injection) |
| `mmr` | MMR vaccine |

### Not-done reason — `http://example.org/fhir/immunisation/CodeSystem/not-done-reason`

| Code | Display |
|---|---|
| `refused` | Pupil or parent refused on the day |
| `absent` | Pupil absent from school |
| `unwell` | Pupil unwell on the day |
| `contraindicated` | Medical contraindication |

### Consent policy — `http://example.org/fhir/immunisation/CodeSystem/consent-policy`

| Code | Display |
|---|---|
| `school-immunisation` | School-age immunisation programme consent policy |

No other code is allowed in these code systems. In particular the code `laiv` (Live attenuated influenza vaccine, nasal spray) is withdrawn from the Vaccine list: a Consent or a Dose carrying it is refused.

### Lists of FHIR's own codes used here

- Gender (`Patient.gender`): `male`, `female`, `other`, `unknown`.
- Consent status (`Consent.status`): `active`, `inactive`, `entered-in-error`.
- Decision (`Consent.provision.type`): `permit`, `deny`.
- Dose status (`Immunization.status`): `completed`, `not-done`, `entered-in-error`.

### Standard codes fixed here

- Consent category: LOINC — system `http://loinc.org`, code `59284-0` (Patient Consent).
- Consent scope: system `http://terminology.hl7.org/CodeSystem/consentscope`, code `treatment`.

## 7. Rules of one record

- **R1** (Pupil) A pupil has exactly one `identifier`; its `system` is `http://example.org/fhir/immunisation/pupil-number` and its `value` is exactly 8 digits (0–9).
- **R2** (Pupil) `birthDate` is between 2004-09-01 and 2022-08-31.
- **R3** (Consent) When `provision.period` is given, it has both `start` and `end`, both dates, and `end` is from 0 to 365 days after `start`.
- **R4** (Consent) No vaccine code appears twice in `provision.code`.
- **R5** (Dose) When `status` is `not-done`, `statusReason` is given; when `status` is `completed`, `statusReason` is absent. (When `status` is `entered-in-error`, it may be given or not.)
- **R6** (Dose) When `status` is `completed`, `lotNumber` is given; when `status` is `not-done`, neither `lotNumber` nor `doseQuantity` is given. (When `status` is `entered-in-error`, both may be given or not.)
- **R7** (Dose) The dose number (`protocolApplied[0].doseNumberPositiveInt`) is from 1 to 3.
- **R8** (Dose) When `doseQuantity` is given, its `system` is `http://unitsofmeasure.org`, its `code` is `mL`, and its `value` is from 0.1 to 1.0. (`unit` may be given and is not read.)
- **R9** (Consent) When `provision.period` is given, its `start` is not before `dateTime` (the date signed): a consent cannot cover days before it was signed.

## 8. Rules across records

- **X1** A Consent's `patient` and a Dose's `patient` refer to a Patient the service holds (created and not deleted). This holds for every create and update.
- **X2** A write that makes a Dose `completed` — creating it with status `completed`, or updating a held Dose whose status is not `completed` to `completed` — is accepted only if the service holds a Consent with all of: the same `patient`; `status` `active`; `provision.type` `permit`; the Dose's vaccine code among its `provision.code` codes; `dateTime` on or before the Dose's `occurrenceDateTime`. An update of a Dose that is already `completed` and stays `completed` is not checked against consents.
- **X3** The service never holds two Doses with status `completed` for the same pupil (`patient`), the same vaccine code and the same dose number. A write that would make it so is refused; the Dose being updated is not compared with its own earlier version. Doses `not-done` or `entered-in-error` do not count.
- **X4** No two pupils the service holds have the same pupil number (`identifier.value`). A create or update of a Patient whose pupil number is that of another held Patient is refused; the Patient being updated is not compared with its own earlier version, and deleted Patients do not count.

## 9. Queries

All searches answer a Bundle of type `searchset`. Its entries are the matching records of the searched type, followed, when `_include` is asked for, by the Patients they refer to (each once). It holds no other resources (no OperationOutcome). `total` is the number of matching records, whatever `_count` is. A deleted Patient matches no search and is never included.

Search parameters (all are FHIR R4 parameters of the type, used as FHIR R4 defines them):

| Resource | Parameter | Type | Element read |
|---|---|---|---|
| Patient | `identifier` | token | `Patient.identifier` (`system|value` or the value alone) |
| Patient | `birthdate` | date | `Patient.birthDate` |
| Patient | `family` | string | `Patient.name.family` — used here only in `_sort` |
| Consent | `patient` | reference | `Consent.patient` |
| Consent | `status` | token | `Consent.status` |
| Immunization | `patient` | reference | `Immunization.patient` |
| Immunization | `vaccine-code` | token | `Immunization.vaccineCode` (`system|code` or the code alone) |
| Immunization | `date` | date | `Immunization.occurrenceDateTime` |
| Immunization | `status` | token | `Immunization.status` |
| Immunization | `lot-number` | string | `Immunization.lotNumber` |

A reference is given as `Patient/<id>` or the id alone. A date value is a day `YYYY-MM-DD`, with or without one of the prefixes `eq` (the default), `ge`, `gt`, `le`, `lt`, compared with the record's date. A string value matches a record whose element starts with it, ignoring case (FHIR's default string search). Several values of one parameter separated by commas match any of them; a parameter given twice must match both; different parameters must all match.

Result parameters: `_sort=family` / `_sort=-family` on Patient and `_sort=date` / `_sort=-date` on Immunization (a leading `-` is descending; the order of records with equal sort values is not stated, and the clients do not rely on it); `_count=n` on Immunization (the Bundle holds the first `n` matches in sort order); `_summary=count` on Immunization (the Bundle holds no entries, only `total`); `_include=Immunization:patient`.

- **Q1** Find a pupil by pupil number: `GET /Patient?identifier=http://example.org/fhir/immunisation/pupil-number|20260001` (or `identifier=20260001`; several numbers may be given with commas).
- **Q2** Class list of a year group, by family name: `GET /Patient?birthdate=ge2012-09-01&birthdate=le2013-08-31&_sort=family` (any `birthdate` values and prefixes; `_sort=family` or `-family`).
- **Q3** A pupil's doses in date order: `GET /Immunization?patient=p1&_sort=date` (or `_sort=-date`, newest first). All statuses are returned.
- **Q4** Doses of a vaccine in a period (session report): `GET /Immunization?vaccine-code=http://example.org/fhir/immunisation/CodeSystem/vaccine|hpv&date=ge2026-03-01&date=le2026-03-31` (the code alone, several codes with commas, any date prefixes). All statuses are returned.
- **Q5** A pupil's consents of a status, e.g. those in force: `GET /Consent?patient=p1&status=active` (several statuses with commas).
- **Q6** How many doses of a vaccine have a status: `GET /Immunization?vaccine-code=hpv&status=completed&_summary=count` (several codes or statuses with commas). The answer's `total` is the number; it holds no entries.
- **Q7** A pupil's most recent doses, one page: `GET /Immunization?patient=p1&_sort=-date&_count=2` — the `n` newest doses; `total` counts all the pupil's doses.
- **Q8** A session day's doses with their pupils: `GET /Immunization?date=2026-05-12&_include=Immunization:patient` — the doses of that day and, as included resources, each pupil they refer to.
- **Q9** Batch recall — the doses given from a batch: `GET /Immunization?lot-number=AB12` — every dose whose `lotNumber` starts with the value given, ignoring case (several values with commas). Doses without a `lotNumber` never match.

## 10. The life of a record

- **L1** `GET /Type/id` answers the record as the last accepted write left it (the elements as written, with its id); it answers 404 (or 410) for an id the service never held.
- **L2** Pupils (Patient) may be created by PUT or by POST, updated by PUT, and deleted by `DELETE /Patient/id`, which is accepted. Afterwards, reading the pupil answers 404 or 410, no search finds it, and rules X1 and X4 treat it as not held. Consents and doses that refer to it are kept unchanged.
- **L3** Consents may be created and updated (a consent is withdrawn by updating its status to `inactive`). They are never deleted: `DELETE /Consent/id` is refused and the consent stays as it was.
- **L4** Doses may be created and updated, except that a Dose whose held status is `entered-in-error` can no longer be changed: every PUT to it is refused. Doses are never deleted: `DELETE /Immunization/id` is refused and the dose stays as it was.
- **L5** Every Patient, Consent and Immunization keeps its versions: `GET /Type/id/_history` answers a Bundle of type `history` with one entry per accepted create or update of that record, newest first. Refused writes add no version. (The history of a deleted Patient is not asked for.)
