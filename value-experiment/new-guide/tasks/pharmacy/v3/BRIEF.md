# Medication reviews at a community pharmacy (version 3)

## The service

Riverside Pharmacy is a community pharmacy. Its pharmacists hold structured
medication reviews with patients. A review is booked in advance. It is one of three
kinds: a review of a medicine the patient has just started, an annual review of
everything the patient takes, or a review after the patient leaves hospital. It is held
in the pharmacy, by telephone or by video call. Some booked reviews do not happen, and
the pharmacy records those too, with the reason. The NHS pays for many reviews; a paid
review carries the NHS claim reference; the NHS pays only for reviews that were held,
so a review that did not happen never carries one.

During a review the pharmacist asks a short set of adherence questions: how many doses
the patient missed in the last 7 days, the main reason, whether the patient uses a
compliance aid (a dosette box or blister pack), and, if the patient answers, how
confident they are about taking their medicines. The pharmacist also records how
adherence was assessed: from what the patient says, by counting the doses left, or from
the pharmacy's refill record. Finally, the pharmacist records each
medication problem they find (for example a side effect or an interaction), the
medicines involved, and what was done about it.

Staff make three kinds of record:

| Kind of record | FHIR R4 resource type | Profile id |
|---|---|---|
| Review session | Procedure | `medication-review` |
| Adherence check | Observation | `adherence-check` |
| Medication problem | DetectedIssue | `medication-problem` |

The canonical base is `http://example.org/fhir/pharmacy`. For example, the review
session profile is `http://example.org/fhir/pharmacy/StructureDefinition/medication-review`.

## Conventions for every record

1. A record names its profile in `meta.profile`. It gives exactly one entry: the url of
   the profile for its kind.
2. **Coded items.** A coded item is a CodeableConcept holding **exactly one** `coding`
   that has both `system` and `code`. `display` and `text` are optional (the service's
   systems copy the display from the list when they give one). When an item takes codes from one of
   the service's lists (below), the coding's `system` is that list's code system url and
   its `code` is one of that list's codes. No other code and no other system is allowed
   there.
3. **References.** Each reference gives `reference` as a relative reference
   `<ResourceType>/<id>`, and the resource type is the one the table names for the item.
   `display` may be added. A reference without `reference` (for example, a display only)
   does not meet the brief.
4. **"How many"** gives the least and greatest number of times an item may appear.
   "Required" means at least once.
5. Elements of the resource that this brief does not name may be given or left out.
   The brief requires nothing of them.
6. The service's systems record every date-time to the second, with a time zone
   offset (for example `2026-03-08T10:00:00+00:00`). The rules below compare such
   times as points in time.

## Review session — Procedure, profile `medication-review`

One record for each booked review, whether or not it was held.

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Consultation mode | extension `consultation-mode` (see Extensions) | required | exactly 1 | `valueCode` from the **consultation-mode** list |
| Booking number | `identifier`, the entry whose `system` is `http://example.org/fhir/pharmacy/sid/booking` | required | exactly 1 | `value` is required and is `BK-` followed by exactly six digits, e.g. `BK-004213` |
| NHS claim reference | `identifier`, the entry whose `system` is `http://example.org/fhir/pharmacy/sid/claim` | optional; see rule 10 | 0 to 1 | `value` is required (any text), e.g. `NMS-2026-0142` |
| Session status | `status` | required | exactly 1 | `completed` or `not-done`; no other status |
| Reason not held | `statusReason` | see rule 1 | 0 to 1 | code from the **not-done-reason** list |
| Type of review | `category` | required | exactly 1 | code from the **review-type** list |
| What was done | `code` | required | exactly 1 | fixed: one coding, `system` `http://snomed.info/sct`, `code` `182836005` (Review of medication) |
| Patient | `subject` | required | exactly 1 | reference to a Patient |
| Session time | `performedPeriod` (the only allowed type of `performed[x]`) | required | exactly 1 | a Period with both `start` and `end` given (for a session not held: the booked slot) |
| Pharmacist | `performer` | required | exactly 1 | `performer.actor` is a reference to a Practitioner |
| Outcome | `outcome` | see rule 2 | 0 to 1 | code from the **review-outcome** list |
| Note | `note` | optional | 0 to 1 | an Annotation with its `text` |

`identifier` is a repeating element whose entries are told apart by `system`. Only the
two entries above are allowed: an identifier with any other system (or no system) does
not meet the brief. The booking number entry is required; the claim reference entry is
optional.

## Adherence check — Observation, profile `adherence-check`

One record for the adherence questions asked in a review session.

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | exactly 1 | fixed: `final` |
| Category | `category` | required | exactly 1 | fixed: one coding, `system` `http://terminology.hl7.org/CodeSystem/observation-category`, `code` `survey` |
| What is checked | `code` | required | exactly 1 | fixed: one coding, `system` `http://example.org/fhir/pharmacy/CodeSystem/adherence-item`, `code` `adherence-check` |
| Patient | `subject` | required | exactly 1 | reference to a Patient |
| When checked | `effectiveDateTime` (the only allowed type of `effective[x]`) | required | exactly 1 | a dateTime |
| Review session | `partOf` | required | exactly 1 | reference to a Procedure (the review session) |
| Checked by | `performer` | optional | 0 to 1 | reference to a Practitioner |
| How adherence was assessed | `method` | required | exactly 1 | code from the **assessment-method** list |
| Doses missed in the last 7 days | `component` with code `missed-doses` | required | exactly 1 | `valueInteger`; see rule 3 |
| Main reason doses were missed | `component` with code `reason-missed` | see rule 4 | 0 to 1 | `valueCodeableConcept` with a code from the **missed-dose-reason** list |
| Uses a compliance aid | `component` with code `uses-aid` | required | exactly 1 | `valueBoolean` (`true` or `false`) |
| Confidence in taking medicines | `component` with code `confidence` | optional | 0 to 1 | `valueInteger`; see rule 5 |

`component` is a repeating element whose entries are told apart by their `code`. Each
component's `code` is one coding with `system`
`http://example.org/fhir/pharmacy/CodeSystem/adherence-item` and one of the codes
`missed-doses`, `reason-missed`, `uses-aid`, `confidence`. No other component is
allowed. Each component must carry its value, in exactly the type shown in the table
(for example a `missed-doses` component with `valueString`, or with no value, does not
meet the brief).

## Medication problem — DetectedIssue, profile `medication-problem`

One record for each problem with the patient's medicines found in a review.

| Item | Element | Required? | How many | Values |
|---|---|---|---|---|
| Found in review | extension `found-in-review` (see Extensions) | required | exactly 1 | `valueReference`, a reference to a Procedure (the review session) |
| Status | `status` | required | exactly 1 | fixed: `final` |
| Problem type | `code` | required | exactly 1 | code from the **problem-type** list |
| Severity | `severity` | see rule 7 | 0 to 1 | `high`, `moderate` or `low` (FHIR's own codes) |
| Patient | `patient` | required | exactly 1 | reference to a Patient |
| When found | `identifiedDateTime` (the only allowed type of `identified[x]`) | required | exactly 1 | a dateTime |
| Pharmacist | `author` | required | exactly 1 | reference to a Practitioner |
| Medicines involved | `implicated` | required | 1 to 3 | each a reference to a MedicationStatement or a MedicationRequest; see rule 8 |
| Description | `detail` | optional | 0 to 1 | text |
| Action taken | `mitigation` | required | 1 to 2 | each entry: see the next two rows |
| — what was done | `mitigation.action` | required in each entry | exactly 1 | code from the **pharmacist-action** list |
| — when | `mitigation.date` | optional | 0 to 1 in each entry | a dateTime; see rule 9 |

## Coded lists

Each list is a code system of the service. Every code is listed with its display. The
element named takes codes from that list only; no other code is allowed there.

### review-type — `http://example.org/fhir/pharmacy/CodeSystem/review-type`
Used by: review session `category`.

| Code | Display |
|---|---|
| `new-medicine` | New medicine review |
| `annual` | Annual medication review |
| `post-discharge` | Post-discharge medication review |

### not-done-reason — `http://example.org/fhir/pharmacy/CodeSystem/not-done-reason`
Used by: review session `statusReason`.

| Code | Display |
|---|---|
| `patient-declined` | Patient declined the review |
| `did-not-attend` | Patient did not attend |
| `referred-elsewhere` | Patient referred to GP practice for review |

### review-outcome — `http://example.org/fhir/pharmacy/CodeSystem/review-outcome`
Used by: review session `outcome`.

| Code | Display |
|---|---|
| `no-change` | No change needed |
| `changes-recommended` | Changes recommended to prescriber |
| `referred-gp` | Patient referred to GP |

### consultation-mode — `http://example.org/fhir/pharmacy/CodeSystem/consultation-mode`
Used by: the `valueCode` of the `consultation-mode` extension.

| Code | Display |
|---|---|
| `in-person` | In person at the pharmacy |
| `telephone` | By telephone |
| `video` | By video call |

### adherence-item — `http://example.org/fhir/pharmacy/CodeSystem/adherence-item`
Used by: adherence check `code` (only `adherence-check`, which is fixed there) and
adherence check `component.code` (only `missed-doses`, `reason-missed`, `uses-aid`,
`confidence`).

| Code | Display |
|---|---|
| `adherence-check` | Medication adherence check |
| `missed-doses` | Doses missed in the last 7 days |
| `reason-missed` | Main reason doses were missed |
| `uses-aid` | Uses a compliance aid |
| `confidence` | Confidence in taking medicines (1-10) |

### missed-dose-reason — `http://example.org/fhir/pharmacy/CodeSystem/missed-dose-reason`
Used by: `valueCodeableConcept` of the adherence check component `reason-missed`.

| Code | Display |
|---|---|
| `forgot` | Forgot to take |
| `side-effects` | Stopped because of side effects |
| `not-needed` | Believes the medicine is not needed |
| `supply` | Ran out of supply |
| `difficulty` | Difficulty using the medicine |

### assessment-method — `http://example.org/fhir/pharmacy/CodeSystem/assessment-method`
Used by: adherence check `method`.

| Code | Display |
|---|---|
| `patient-report` | Patient's own report |
| `dose-count` | Count of remaining doses |
| `refill-record` | Pharmacy refill record |

### problem-type — `http://example.org/fhir/pharmacy/CodeSystem/problem-type`
Used by: medication problem `code`.

| Code | Display |
|---|---|
| `adherence` | Medicine not taken as prescribed |
| `side-effect` | Side effect reported |
| `interaction` | Interaction between medicines |
| `dose` | Dose not right for the patient |
| `monitoring` | Monitoring overdue |
| `duplication` | Two medicines for the same purpose |
| `allergy` | Medicine conflicts with a recorded allergy |

The code `no-indication` (Medicine with no current indication) has been withdrawn: it is
no longer in the list and a record using it does not meet the brief.

### pharmacist-action — `http://example.org/fhir/pharmacy/CodeSystem/pharmacist-action`
Used by: medication problem `mitigation.action`.

| Code | Display |
|---|---|
| `advice-given` | Advice given to patient |
| `prescriber-contacted` | Prescriber contacted |
| `referred-gp` | Patient referred to GP |
| `compliance-aid` | Compliance aid supplied |

Note that `referred-gp` is in both review-outcome and pharmacist-action: in each
element only the system of that element's list is allowed.

## Extensions

| Extension | Url | Value type | Carried on | How many |
|---|---|---|---|---|
| Consultation mode — how the review was held | `http://example.org/fhir/pharmacy/StructureDefinition/consultation-mode` | `valueCode`, a code from the consultation-mode list (no other value type) | the review session (Procedure), at the root `extension` | exactly 1 (required) |
| Found in review — the review session in which the problem was found | `http://example.org/fhir/pharmacy/StructureDefinition/found-in-review` | `valueReference`, a reference to a Procedure (no other value type) | the medication problem (DetectedIssue), at the root `extension` | exactly 1 (required) |

## Rules between items

1. **Review session:** `statusReason` is given when `status` is `not-done`, and is not
   given when `status` is `completed`.
2. **Review session:** `outcome` is given when `status` is `completed`, and is not given
   when `status` is `not-done`.
3. **Adherence check:** the `missed-doses` value is from 0 to 28, inclusive.
4. **Adherence check:** the `reason-missed` component is given when the `missed-doses`
   value is greater than 0, and is not given when it is 0.
5. **Adherence check:** the `confidence` value, when given, is from 1 to 10, inclusive.
6. **Adherence check:** the check has no value of its own: no `value[x]` is given on the
   Observation itself (its answers are in its components).
7. **Medication problem:** `severity` is required when `code` is `interaction` or
   `side-effect`; for other problem types it is optional.
8. **Medication problem:** when `code` is `interaction`, `implicated` has at least 2
   entries (and, as for every problem, at most 3).
9. **Medication problem:** every `mitigation.date` that is given is not before
   `identifiedDateTime` (the same time is allowed).
10. **Review session:** the NHS claim reference (the `identifier` entry with system
    `http://example.org/fhir/pharmacy/sid/claim`) is given only when `status` is
    `completed`; a `not-done` session has no claim reference.
