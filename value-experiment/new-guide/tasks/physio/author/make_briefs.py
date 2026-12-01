#!/usr/bin/env python3
"""Write v1/BRIEF.md, v2/BRIEF.md and v3/BRIEF.md from one template."""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
B = "http://example.org/fhir/physio"


def body_rows(v):
    rows = [("neck", "Neck"), ("shoulder", "Shoulder")]
    rows += [("back", "Back")] if v < 3 else [("upper-back", "Upper back"), ("lower-back", "Lower back")]
    rows += [("hip", "Hip"), ("knee", "Knee"), ("ankle-foot", "Ankle and foot")]
    return rows


def code_table(rows):
    return "| Code | Display |\n|---|---|\n" + "".join("| `%s` | %s |\n" % r for r in rows)


def brief(v):
    loc_row = ("| Location | `location` | required | exactly 1 | a reference to a Location: "
               "`reference` of the form `Location/<id>` (the clinic room, the gym or the home-visit "
               "address where the session was held) |\n") if v >= 2 else ""
    rule8 = ("\n8. **Initial assessment names the body region.** In a treatment session whose "
             "session type (`code`) is `initial-assessment`, at least one body region (`bodySite`) "
             "is required.\n") if v >= 3 else ""
    n_session_items = 11 if v >= 2 else 10
    return f"""# Physiotherapy clinic: treatment sessions and home exercises (version {v})

## What the service does

A small outpatient physiotherapy clinic keeps a record of its work with each patient.
A physiotherapist records every **treatment session** held with a patient, the **pain
scores** the patient gives during the session, and the **home exercises** prescribed to
the patient. These records are exchanged as FHIR R4 (4.0.1) resources. This brief says
what each record must hold. The guide's canonical base is `{B}`.

There are three kinds of record:

| Kind of record | Resource type | Profile id | Profile url |
|---|---|---|---|
| Treatment session | Procedure | `physio-session` | `{B}/StructureDefinition/physio-session` |
| Exercise prescription | ServiceRequest | `physio-exercise-prescription` | `{B}/StructureDefinition/physio-exercise-prescription` |
| Pain reading | Observation | `physio-pain-reading` | `{B}/StructureDefinition/physio-pain-reading` |

## How to read the tables

- Each record names, in `meta.profile`, the url of the one profile it is held to.
- **Element** is the element as FHIR JSON names it. Where the element is a choice
  (`performed[x]`, `occurrence[x]`, `quantity[x]`, `effective[x]`, `value[x]`), the name given
  (such as `performedPeriod`) is the only type allowed; the other types of that choice are not
  allowed.
- **How many**: "exactly 1" means it must be given once and no more; "0..1" at most once;
  "0..*" any number. A required item must be given.
- **A reference to a Patient** (Practitioner, Location, Procedure) means a reference whose
  `reference` is a relative reference of the form `Patient/<id>` (`Practitioner/<id>`, …).
  References to any other resource type are not allowed there.
- **A code of list X** means a CodeableConcept whose codings each carry the system url of
  list X and one of its codes (see "Coded lists"); `display`, when given, is the display the
  list gives. No other code and no other system is allowed in that element.
- **Fixed** means the element must hold exactly that value. A fixed coding is given as
  CodeableConcept holding that system and code (display optional).
- Elements this brief does not name may be present and carry no requirements, unless the
  brief says they must not be given.

## Treatment session (Procedure, profile `physio-session`)

One record for each session a physiotherapist holds with a patient, written when the
session is over. It has {n_session_items} data items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Session number | `identifier` | required | exactly 1 | `system` is `{B}/sid/session-number`; `value` is required (the clinic's session number, text) |
| Status | `status` | required | exactly 1 | fixed: `completed` |
| Session type | `code` | required | exactly 1 | a code of the **Session type** list |
| Patient | `subject` | required | exactly 1 | a reference to a Patient |
| Session time | `performedPeriod` | required | exactly 1 | a Period with both `start` and `end` (dateTimes); see rule 2 |
| Therapist | `performer` | required | exactly 1 | `performer.actor` is a reference to a Practitioner |
{loc_row}| Body regions treated | `bodySite` | optional | 0..* | each a code of the **Body region** list |
| Home programme reviewed | extension `home-programme-reviewed` | required | exactly 1 | `valueBoolean`: true when the patient's home exercise programme was gone through in the session |
| Outcome | `outcome.text` | optional (required by rule 1) | 0..1 | free text: what the session achieved |
| Notes | `note` | optional | 0..* | `note.text`, free text |

## Exercise prescription (ServiceRequest, profile `physio-exercise-prescription`)

One record for each exercise a physiotherapist prescribes to a patient to do at home:
which exercise, how many sets of how many repetitions, and over what period.
It has 12 data items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | exactly 1 | fixed: `active` |
| Intent | `intent` | required | exactly 1 | fixed: `order` |
| Category | `category` | required | exactly 1 | fixed: SNOMED CT, system `http://snomed.info/sct`, code `91251008` (Physical therapy procedure) |
| Exercise | `code` | required | exactly 1 | a code of the **Exercise** list |
| Patient | `subject` | required | exactly 1 | a reference to a Patient |
| Prescribed on | `authoredOn` | required | exactly 1 | a date `YYYY-MM-DD` with no time (rule 4) |
| Prescriber | `requester` | required | exactly 1 | a reference to a Practitioner |
| Programme period | `occurrencePeriod` | required | exactly 1 | a Period: `start` required, `end` optional; both dates `YYYY-MM-DD` with no time (rules 3 and 4) |
| Repetitions per set | `quantityQuantity` | required | exactly 1 | `value` from 1 to 30 (rule 6); `system` `http://unitsofmeasure.org` and `code` `{{repetitions}}`, both required and fixed; `unit` optional text |
| Sets | extension `exercise-sets` | required | exactly 1 | `valueInteger` from 1 to 5 (rule 5) |
| Body region | `bodySite` | optional | 0..1 | a code of the **Body region** list |
| Patient instruction | `patientInstruction` | optional | 0..1 | free text |

## Pain reading (Observation, profile `physio-pain-reading`)

One record each time the physiotherapist asks the patient to rate their pain on the
0–10 verbal numeric scale during a session. The scores are kept in components, one for
each context in which pain was rated. It has 10 data items.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Status | `status` | required | exactly 1 | fixed: `final` |
| Category | `category` | required | exactly 1 | fixed: system `http://terminology.hl7.org/CodeSystem/observation-category`, code `survey` |
| Reading code | `code` | required | exactly 1 | fixed: LOINC, system `http://loinc.org`, code `72514-3` (Pain severity - 0-10 verbal numeric rating [Score] - Reported) |
| Patient | `subject` | required | exactly 1 | a reference to a Patient |
| Taken at | `effectiveDateTime` | required | exactly 1 | a dateTime |
| Session | `partOf` | required | exactly 1 | a reference to a Procedure (the treatment session) |
| Recorded by | `performer` | optional | 0..1 | a reference to a Practitioner |
| Pain scores | `component` | required | 1 to 3 | entries told apart by `component.code`, see below |
| Body region | `bodySite` | optional | 0..1 | a code of the **Body region** list |
| Notes | `note` | optional | 0..* | `note.text`, free text |

The reading itself carries no value: `value[x]` (of any type) must not be given.

Pain score entries (`component`). Every component's `code` is a code of the **Pain
context** list, and every component has a `valueInteger` (required; no other value type is
allowed), from 0 to 10 (rule 7).

| Entry | `component.code` | Required | How many | Value |
|---|---|---|---|---|
| Pain at rest | `at-rest` | required | exactly 1 | `valueInteger` 0–10 |
| Pain on movement | `on-movement` | optional | 0..1 | `valueInteger` 0–10 |
| Pain at night | `at-night` | optional | 0..1 | `valueInteger` 0–10 |

## Coded lists

Each list is a code system of the guide's own. The codes below are all its codes; no other
code is allowed in the elements that take it, and its codes are not allowed there under any
other system.

### Session type

System url `{B}/CodeSystem/session-type`. Taken by: treatment session `code`.

{code_table([("initial-assessment", "Initial assessment"), ("treatment", "Treatment session"), ("review", "Progress review"), ("discharge", "Discharge session")])}
### Body region

System url `{B}/CodeSystem/body-region`. Taken by: treatment session `bodySite`,
exercise prescription `bodySite`, pain reading `bodySite`.

{code_table(body_rows(v))}
### Exercise

System url `{B}/CodeSystem/exercise`. Taken by: exercise prescription `code`.

{code_table([("squat", "Squat"), ("glute-bridge", "Glute bridge"), ("heel-raise", "Heel raise"), ("wall-slide", "Wall slide"), ("band-row", "Resistance band row"), ("plank", "Plank"), ("hamstring-stretch", "Hamstring stretch"), ("calf-stretch", "Calf stretch")])}
### Pain context

System url `{B}/CodeSystem/pain-context`. Taken by: pain reading `component.code`.

{code_table([("at-rest", "Pain at rest"), ("on-movement", "Pain on movement"), ("at-night", "Pain at night")])}
## Extensions

| Extension | Url | Value | Carried in | How many |
|---|---|---|---|---|
| Home programme reviewed | `{B}/StructureDefinition/home-programme-reviewed` | `valueBoolean` (no other type) | `Procedure.extension` of a treatment session | exactly 1, required |
| Sets | `{B}/StructureDefinition/exercise-sets` | `valueInteger` (no other type) | `ServiceRequest.extension` of an exercise prescription | exactly 1, required |

## Rules between items

1. **Discharge needs an outcome.** In a treatment session whose session type (`code`) is
   `discharge`, the outcome (`outcome.text`) is required. For other session types it is optional.
2. **A session takes time.** In a treatment session, `performedPeriod.end` is later than
   `performedPeriod.start` (equal is not allowed).
3. **No exercise before it is prescribed.** In an exercise prescription,
   `occurrencePeriod.start` is not before `authoredOn` (the same day is allowed).
4. **Prescription dates are days.** In an exercise prescription, `authoredOn`,
   `occurrencePeriod.start` and `occurrencePeriod.end` (when given) are dates of the form
   `YYYY-MM-DD`, with no time.
5. **Sets.** In an exercise prescription, the `exercise-sets` value is from 1 to 5 inclusive.
6. **Repetitions.** In an exercise prescription, `quantityQuantity.value` is from 1 to 30 inclusive.
7. **Pain scale.** In a pain reading, every component's `valueInteger` is from 0 to 10 inclusive.
{rule8}"""


for v in (1, 2, 3):
    with open(os.path.join(ROOT, "v%d" % v, "BRIEF.md"), "w") as fh:
        fh.write(brief(v))
print("briefs written")
