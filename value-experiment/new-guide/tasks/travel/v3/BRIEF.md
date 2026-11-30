# Travel clinic: pre-travel consultations and vaccinations (version 3)

## What the service does

We are a small travel clinic. A traveller books a consultation with us before a trip, in person
or by video. In the consultation a nurse or doctor takes down the trip (where the traveller is
going, when they leave and come back, and why they are going), advises on risks, and gives
whatever travel vaccines are needed. Some vaccines are given at a later follow-up visit.

Staff keep three kinds of record:

| Kind of record | FHIR R4 resource | Profile id | Profile url |
|---|---|---|---|
| Consultation | Encounter | `travel-consultation` | http://example.org/fhir/travel/StructureDefinition/travel-consultation |
| Trip | Observation | `travel-trip` | http://example.org/fhir/travel/StructureDefinition/travel-trip |
| Vaccination (one dose of one vaccine) | Immunization | `travel-vaccination` | http://example.org/fhir/travel/StructureDefinition/travel-vaccination |

The guide's canonical base is http://example.org/fhir/travel. Each record names exactly one of
these profiles in `meta.profile`.

## How to read the tables

- **Required** means the item must be given at least once; **optional** means it may be left out.
  **How many** is the number of times it may be given.
- An element that no table names is not constrained by this brief: it may be given or left out,
  with any value FHIR allows. Extensions other than the two defined below are not constrained either.
- **Coded from list X** means: a CodeableConcept that holds exactly one `coding`; that coding's
  `system` is the url of code system X and its `code` is one of the codes of list X. No other code
  and no other system is allowed there. A `display`, if given, is the display shown in the list;
  `text` may be given.
- **Reference to T** means: a Reference whose `reference` text is given and has the form
  `T/<id>` (for example `Patient/traveller-07`). A reference with only a `display` or an
  `identifier` does not meet this.
- **Fixed** means the element must hold exactly that value.
- Where the element is a choice (`value[x]`, `occurrence[x]`, …) the element named is the only
  type allowed: another type of the same choice does not meet the brief.

## 1. Consultation — Encounter, profile `travel-consultation`

One record per consultation, in person or by video.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Visit number | `identifier` entry whose `system` is `http://example.org/fhir/travel/sid/visit-number` | required | exactly 1 | `value` is required: the letter `V` followed by exactly six digits, e.g. `V104233` |
| Booking reference | `identifier` entry whose `system` is `http://example.org/fhir/travel/sid/booking` | optional | 0 or 1 | `value` is required: any text |
| Status | `status` | required | 1 | fixed `finished` |
| Setting | `class` | required | 1 | `system` `http://terminology.hl7.org/CodeSystem/v3-ActCode` and `code` `AMB` (in person) or `VR` (video); which one is given by rule 1. `display` optional |
| Consultation type | `type` | required | exactly 1 | coded from list **consultation-type** |
| Traveller | `subject` | required | 1 | reference to Patient |
| Clinician | `participant` | required | 1 to 2 | each entry has `individual`, a reference to Practitioner |
| Start of consultation | `period.start` | required | 1 | dateTime |
| End of consultation | `period.end` | optional | 0 or 1 | dateTime |
| Days before departure | extension `days-before-departure`, `valueInteger` | optional | 0 or 1 | integer from 0 to 365 (rule 2) |

`identifier` entries are told apart by their `system`. Identifiers of other systems may also be
given (for example the clinic's old chart number) and are not constrained.

## 2. Trip — Observation, profile `travel-trip`

One record per trip discussed in a consultation. The parts of the trip are held as components.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | 1 | fixed `final` |
| Category | `category` | required | 1 or more | one of the categories holds the coding `system` `http://terminology.hl7.org/CodeSystem/observation-category`, `code` `social-history`. Other categories may be given as well |
| What is observed | `code` | required | 1 | exactly one coding, fixed: `system` `http://loinc.org`, `code` `8691-8` (History of Travel) |
| Traveller | `subject` | required | 1 | reference to Patient |
| Consultation | `encounter` | required | 1 | reference to Encounter |
| When recorded | `effectiveDateTime` | optional | 0 or 1 | dateTime |
| Destination | `component` whose `code` is `destination` | required | 1 to 4 | `valueCodeableConcept`, coded from list **destination-region** |
| Departure date | `component` whose `code` is `departure` | required | exactly 1 | `valueDateTime` holding a date only, written `YYYY-MM-DD` (no time, no partial date) |
| Return date | `component` whose `code` is `return` | optional | 0 or 1 | `valueDateTime` holding a date only, written `YYYY-MM-DD` |
| Purpose of travel | `component` whose `code` is `purpose` | required | exactly 1 | `valueCodeableConcept`, coded from list **travel-purpose** |

Components are told apart by `component.code`, which is coded from list **trip-component**
(exactly one coding, system `http://example.org/fhir/travel/CodeSystem/trip-component`). There
are no other components: a component whose code is not one of the four codes of that list does
not meet the brief. Each component carries a value of the type named above.

## 3. Vaccination — Immunization, profile `travel-vaccination`

One record per dose of one vaccine given at the clinic. The expiry date of the vaccine batch
is recorded with every dose.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Certificate issued | extension `certificate-issued`, `valueBoolean` | required | exactly 1 | `true` if the dose was entered on an International Certificate of Vaccination or Prophylaxis given to the traveller, else `false` (rule 5) |
| Status | `status` | required | 1 | fixed `completed` |
| Vaccine | `vaccineCode` | required | 1 | coded from list **travel-vaccine** |
| Traveller | `patient` | required | 1 | reference to Patient |
| Consultation | `encounter` | required | 1 | reference to Encounter |
| Date of vaccination | `occurrenceDateTime` | required | 1 | dateTime |
| Batch (lot) number | `lotNumber` | required | 1 | any text |
| Batch expiry date | `expirationDate` | required | 1 | a full date written `YYYY-MM-DD` (a year alone or a year and month does not meet this) |
| Route | `route` | required | 1 | coded from list **administration-route** (rule 3) |
| Vaccinator | `performer` | optional | 0 or 1 | the entry's `actor` is a reference to Practitioner |
| Dose | `protocolApplied` | required | exactly 1 | holds the two items below |
| Dose number | `protocolApplied.doseNumberPositiveInt` | required | 1 | positive integer |
| Doses in the series | `protocolApplied.seriesDosesPositiveInt` | optional | 0 or 1 | positive integer (rule 4) |

## Coded lists

In every list below the codes are case-sensitive. Each list is a code system of the guide,
holding exactly these codes; the element named takes these codes and no other.

### consultation-type — http://example.org/fhir/travel/CodeSystem/consultation-type
Used by Consultation `type`.

| Code | Display |
|---|---|
| `initial` | Initial pre-travel consultation |
| `follow-up` | Follow-up consultation |
| `telehealth` | Telehealth consultation |

### trip-component — http://example.org/fhir/travel/CodeSystem/trip-component
Used by Trip `component.code`.

| Code | Display |
|---|---|
| `destination` | Destination region |
| `departure` | Departure date |
| `return` | Return date |
| `purpose` | Purpose of travel |

### destination-region — http://example.org/fhir/travel/CodeSystem/destination-region
Used by Trip `component.valueCodeableConcept` of the destination component.

| Code | Display |
|---|---|
| `sub-saharan-africa` | Sub-Saharan Africa |
| `north-africa-middle-east` | North Africa and the Middle East |
| `south-asia` | South Asia |
| `southeast-asia` | South-East Asia |
| `east-asia-pacific` | East Asia and the Pacific |
| `latin-america-caribbean` | Latin America and the Caribbean |

### travel-purpose — http://example.org/fhir/travel/CodeSystem/travel-purpose
Used by Trip `component.valueCodeableConcept` of the purpose component.

| Code | Display |
|---|---|
| `tourism` | Tourism |
| `business` | Business |
| `vfr` | Visiting friends and relatives |
| `aid-work` | Humanitarian or aid work |
| `study` | Study |

### travel-vaccine — http://example.org/fhir/travel/CodeSystem/travel-vaccine
Used by Vaccination `vaccineCode`.

| Code | Display |
|---|---|
| `yellow-fever` | Yellow fever |
| `typhoid-inj` | Typhoid, injectable |
| `hepatitis-a` | Hepatitis A |
| `rabies` | Rabies |
| `japanese-encephalitis` | Japanese encephalitis |
| `cholera-oral` | Cholera, oral |
| `men-acwy` | Meningococcal ACWY |
| `dengue` | Dengue |
| `chikungunya` | Chikungunya |

The only **oral vaccine** is `cholera-oral`. The code `typhoid-oral` (Typhoid, oral) has been
withdrawn: it is no longer in the code system and no record may use it.

### administration-route — http://example.org/fhir/travel/CodeSystem/administration-route
Used by Vaccination `route`.

| Code | Display |
|---|---|
| `IM` | Intramuscular |
| `SC` | Subcutaneous |
| `PO` | Oral |

## Extensions

| Extension | Url | Value | Carried on | In which record |
|---|---|---|---|---|
| Days before departure: whole days from the consultation to the traveller's departure | http://example.org/fhir/travel/StructureDefinition/days-before-departure | `valueInteger` (no other type) | the Encounter itself (`Encounter.extension`) | Consultation: optional, at most 1 |
| Certificate issued: whether the dose was entered on an International Certificate of Vaccination or Prophylaxis | http://example.org/fhir/travel/StructureDefinition/certificate-issued | `valueBoolean` (no other type) | the Immunization itself (`Immunization.extension`) | Vaccination: required, exactly 1 |

## Rules between items

1. Consultation: if the consultation type is `telehealth`, `class` is `VR`; for any other
   consultation type `class` is `AMB`. (`class` is always system
   `http://terminology.hl7.org/CodeSystem/v3-ActCode`.)
2. Consultation: days before departure, when given, is at least 0 and at most 365.
3. Vaccination: the oral vaccine (`cholera-oral`) has route `PO`; no other vaccine of the list
   has route `PO`.
4. Vaccination: when the doses in the series are given, the dose number is not greater than the
   doses in the series (equal is allowed).
5. Vaccination: if the vaccine is `yellow-fever`, certificate issued is `true`. For other vaccines
   it may be `true` or `false`.
6. Trip: when a return date is given, it is not before the departure date (the same day is
   allowed).
7. Vaccination: the batch expiry date is not before the date of vaccination, that is the date
   part (`YYYY-MM-DD`) of `occurrenceDateTime` as written; expiry on the day of vaccination is
   allowed.
