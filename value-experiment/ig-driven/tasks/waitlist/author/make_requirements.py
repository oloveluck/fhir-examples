#!/usr/bin/env python3
"""Write v1..v3/REQUIREMENTS.md and v2, v3/CHANGE.md from one template."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "http://example.org/fhir/waitlist/"
CS = BASE + "CodeSystem/"

SPEC_V1 = [("cardiology", "Cardiology"), ("dermatology", "Dermatology"),
           ("ent", "Ear, nose and throat"), ("gastroenterology", "Gastroenterology"),
           ("neurology", "Neurology"), ("orthopaedics", "Orthopaedics")]
SPEC_V3 = [c for c in SPEC_V1 if c[0] != "ent"] + [("rheumatology", "Rheumatology"),
                                                   ("urology", "Urology")]


def codes_table(rows):
    return "| Code | Display |\n|---|---|\n" + "\n".join("| `%s` | %s |" % r for r in rows)


def doc(V):
    spec = SPEC_V3 if V >= 3 else SPEC_V1
    sr_items = 10 if V >= 2 else 9
    ident_row = ("| Referral number | `identifier` | required | exactly 1 | system "
                 "`http://example.org/fhir/waitlist/identifier/referral-number`; `value` is `REF-` "
                 "followed by exactly six digits 0-9 (e.g. `REF-000123`); nothing else in the Identifier |\n"
                 if V >= 2 else "")
    sr_elems = ("`identifier`, " if V >= 2 else "") + \
        "`status`, `intent`, `category`, `priority`, `code`, `subject`, `authoredOn`, `occurrenceDateTime`, `note`"
    r10 = ("\n**R10 — Target date within 18 weeks.** In a referral, `occurrenceDateTime`, when given, is at "
           "most 126 days after `authoredOn` (126 days after is accepted, 127 days after is refused).\n"
           if V >= 3 else "")
    x4 = ("\n**X4 — Open offers only for an active referral.** An appointment whose `status` is `proposed` "
          "or `booked` is refused (on create and on update) unless the referral it is based on has "
          "`status` `active`. Appointments with any other status may be written whatever the referral's status.\n"
          if V >= 3 else "")
    q9 = ("\n**Q9 — A referral by its number.** `GET /ServiceRequest?identifier=…` — `identifier` (token) "
          "as `system|value` or the value alone; a comma gives several. Example: "
          "`ServiceRequest?identifier=http://example.org/fhir/waitlist/identifier/referral-number|REF-000123`.\n"
          if V >= 2 else "")
    spec_note = ("" if V < 3 else
                 "\nThe code `ent` (Ear, nose and throat) is withdrawn: it is no longer in the list, and a referral "
                 "written with it is refused.\n")
    nR = 10 if V >= 3 else 9
    nX = 4 if V >= 3 else 3
    nQ = 9 if V >= 2 else 8

    return f"""# Referral waiting list service — requirements, version {V}

## 1. What the service is for

The outpatient clinic keeps its referral waiting list in this service. Referrals from GPs and
other hospitals are entered when they arrive; a clinician triages each referral (the specialty
it goes to, its priority and, for urgent referrals, a target date by which the patient should be
seen); the booking office then offers the patient appointments until one is attended or the
referral is closed. The clinic's other software — the intake desk, the triage screen, the
booking office and the monthly reports — reads and writes the list over FHIR R4 REST.

The service holds three kinds of record:

| Record | FHIR R4 resource type | What it is |
|---|---|---|
| Patient | `Patient` | a person who has been referred to the clinic |
| Referral | `ServiceRequest` | one referral of one patient to one specialty: an entry on the waiting list |
| Appointment offer | `Appointment` | one appointment offered to the patient for one referral |

## 2. General

1. The service is a FHIR R4 (4.0.1) server, JSON only, at `http://localhost:PORT/`. `GET /metadata`
   answers 200 with a CapabilityStatement. It starts with an empty store.
2. The interactions are: `PUT /Type/id` (create with the client's id when the service holds no record
   of that type and id, update otherwise); `POST /Type` (create, the service choosing the id);
   `GET /Type/id`; `DELETE /Type/id`; `GET /Type/id/_history`; and the searches of section 7. A body
   sent with `PUT` has the `id` of its path.
3. A record is **held** from the accepted write that creates it until it is deleted (L3). "The service
   holds" always means held at the moment of the write.
4. A write is **accepted** when the record meets every data item of its table (section 3), every rule
   R (section 5) and every rule X (section 6), and its life (section 8) allows the write. Otherwise it
   is **refused** with a 4xx status and an OperationOutcome, and the store is left exactly as it was:
   no record created or changed, no version added. An accepted write answers 200 or 201.
5. An accepted record is kept as written (with its `id` and a `meta` the service sets); a read
   answers it with every element as it was written.
6. **Elements.** A record holds only `resourceType`, `id`, `meta`, `text` and the elements of its
   table (rule R1). Within an element, only the parts the table names are given.
7. **References** are literal relative references in `reference` only: `{{"reference": "Patient/p1"}}`.
8. **Coded items.** A coded item is a CodeableConcept holding exactly one `coding`, whose `system` is the
   one the table names and whose `code` is one of the codes of that list (section 4). The coding may
   also carry `display`, which is not checked. A code outside the list, or another system, is refused.
9. **Dates.** A *full date* is `YYYY-MM-DD`, a real calendar day (a partial date such as `1980-05`, or a
   date with a time, is not a full date). An *instant* is `YYYY-MM-DDThh:mm:ss`, optionally with a
   fraction of a second, and with a time zone (`Z` or `+hh:mm`/`-hh:mm`); instants are compared as
   moments in time.
10. A *non-empty string* has at least one character that is not white space.
11. "how many" counts the entries of a repeating element; an element given as an array is never empty.

## 3. Records and their data items

### 3.1 Patient (`Patient`)

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Hospital number (MRN) | `identifier` | required | exactly 1 | system `http://example.org/fhir/waitlist/identifier/mrn`; `value` exactly eight digits 0-9 (R2) |
| Family name | `name.family` | required | `name` exactly 1, with exactly 1 `family` | non-empty string |
| Given names | `name.given` | optional | 0 to 3 | non-empty strings |
| Birth date | `birthDate` | required | 1 | full date, not before 1900-01-01 (R3) |
| Gender | `gender` | required | 1 | `male`, `female`, `other`, `unknown` |
| Phone numbers | `telecom` | optional | 0 to 2 | each holds `system` = `phone` and a non-empty `value`, and nothing else |

### 3.2 Referral (`ServiceRequest`)

A referral is one entry on the waiting list. Its {sr_items} data items:

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
{ident_row}| Waiting-list status | `status` | required | 1 | `active` (waiting), `on-hold` (paused at the patient's request), `completed` (seen; off the list), `revoked` (removed from the list) |
| Intent | `intent` | required | 1 | `order` only |
| Category | `category` | required | exactly 1 | SNOMED CT `3457005` "Patient referral" (R4) |
| Priority | `priority` | required | 1 | `routine`, `urgent` |
| Specialty | `code` | required | 1 | coded item, list `referral-specialty` (4.1) |
| Patient | `subject` | required | 1 | reference `Patient/id` (X1) |
| Date received | `authoredOn` | required | 1 | full date |
| Target date | `occurrenceDateTime` | optional (R5) | 0 or 1 | full date: the day by which the patient should be seen (R5, R6{", R10" if V >= 3 else ""}) |
| Notes | `note` | optional | 0 to 3 | each holds a non-empty `text` and nothing else |

### 3.3 Appointment offer (`Appointment`)

An appointment offered to the patient for one referral. It has exactly one `participant`: the patient.

| Item | Element | Required | How many | Values |
|---|---|---|---|---|
| Offer status | `status` | required | 1 | `proposed` (offered, awaiting the patient's reply), `booked` (accepted), `fulfilled` (attended), `cancelled`, `noshow` (patient did not attend) |
| Referral | `basedOn` | required | exactly 1 | reference `ServiceRequest/id` (X2) |
| Patient | `participant.actor` | required | `participant` exactly 1, with 1 `actor` | reference `Patient/id` (X2) |
| Patient's reply | `participant.status` | required | 1 | `accepted`, `declined`, `tentative`, `needs-action` (R9) |
| Mode | `serviceType` | required | exactly 1 | coded item, list `appointment-mode` (4.2) |
| Start | `start` | required | 1 | instant |
| End | `end` | required | 1 | instant, later than `start` (R7) |
| Cancellation reason | `cancelationReason` | optional (R8) | 0 or 1 | coded item, list `cancellation-reason` (4.3) |
| Comment | `comment` | optional | 0 or 1 | non-empty string |

## 4. Coded lists

The service's own code systems. Each list is complete: no other code is accepted in it.

### 4.1 referral-specialty — `{CS}referral-specialty`

The specialty a referral is triaged to (`ServiceRequest.code`).

{codes_table(spec)}
{spec_note}
### 4.2 appointment-mode — `{CS}appointment-mode`

How the appointment takes place (`Appointment.serviceType`).

{codes_table([("in-person", "In person at the clinic"), ("telephone", "Telephone consultation"), ("video", "Video consultation")])}

### 4.3 cancellation-reason — `{CS}cancellation-reason`

Why an offered appointment was cancelled (`Appointment.cancelationReason`).

{codes_table([("patient-declined", "Patient declined the offer"), ("clinic-cancelled", "Clinic cancelled the session"), ("referral-closed", "Referral completed or revoked")])}

### 4.4 Standard code

`ServiceRequest.category` is fixed to SNOMED CT: system `http://snomed.info/sct`, code `3457005`
(display "Patient referral"; the display is not checked).

The codes of FHIR's own value sets used by the tables (`gender`, the `status` elements, `intent`,
`priority`, `participant.status`, `telecom.system`) are written without a system, as FHIR has them;
only the codes the tables list are accepted.

## 5. Rules of one record (R)

**R1 — Known elements only.** A record holds no top-level element besides `resourceType`, `id`,
`meta`, `text` and the elements of its table: for a patient `identifier`, `name`, `birthDate`,
`gender`, `telecom`; for a referral {sr_elems}; for an appointment `status`, `basedOn`, `participant`,
`serviceType`, `start`, `end`, `cancelationReason`, `comment`. A record with any other element is refused.

**R2 — Hospital number.** A patient has exactly one `identifier`; its `system` is
`http://example.org/fhir/waitlist/identifier/mrn` and its `value` is exactly eight digits 0-9.

**R3 — Birth date.** A patient's `birthDate` is not before 1900-01-01.

**R4 — Referral category.** A referral's `category` has exactly one entry, holding exactly one coding,
`http://snomed.info/sct` code `3457005`.

**R5 — Urgent referrals have a target date.** When a referral's `priority` is `urgent`,
`occurrenceDateTime` is required. (A routine referral may have one or not.)

**R6 — Target date not before receipt.** In a referral, `occurrenceDateTime`, when given, is not before
`authoredOn` (the same day is accepted).

**R7 — End after start.** In an appointment, `end` is later than `start` (equal is refused).

**R8 — Cancellation reason.** In an appointment, `cancelationReason` is given when, and only when,
`status` is `cancelled`.

**R9 — Reply to a booked appointment.** When an appointment's `status` is `booked`, `fulfilled` or
`noshow`, `participant.status` is `accepted`.
{r10}
## 6. Rules across records (X)

These are checked against what the service holds when the write arrives; deleted appointments are
not held and count for nothing.

**X1 — Referral of a known patient.** A referral's `subject` refers to a patient the service holds.

**X2 — Appointment for a known referral of the same patient.** An appointment's `basedOn` refers to a
referral the service holds, and the appointment's `participant.actor` is that referral's `subject`.

**X3 — One open offer per referral.** An appointment whose `status` is `proposed` or `booked` (an *open*
offer) is refused when the service holds another appointment (with another id) that is open and based on
the same referral. Updating an open appointment itself is not refused by this rule.
{x4}
## 7. Queries (Q)

All are `GET` searches answering a Bundle of type `searchset`. General rules:

- Search parameters are used as FHIR R4 defines them for the resource type. A reference parameter
  takes `Type/id` or the id alone. A token takes `system|code` or the code alone (for an
  identifier, `system|value` or the value alone). A comma between values means OR; a parameter
  given twice means AND.
- A date parameter takes a full date with a prefix `eq` (the default when none is given), `ge`,
  `gt`, `le` or `lt`. The date stands for the whole day, in UTC. For `authored` (a full date) the
  prefixes mean: the same day, on or after, after, on or before, before. For `date` (an instant):
  `eq` — the instant lies within that day; `ge` — at or after the day's start; `gt` — at or after
  the next day's start; `le` — before the next day's start; `lt` — before the day's start.
- Only held records match; a deleted appointment matches nothing.
- `total` is always given: the number of matching resources of the searched type, whatever the page.
- `_sort` orders the matches (`-` before the name: descending); matches with equal sort values are
  ordered by id. `_count=n` makes the Bundle hold only the first n matches (in the sort order); only
  the first page is asked for. `_summary=count` answers `total` and no entries.
- `_include=Appointment:based-on` adds, once each, the referrals the matched appointments of the
  page are based on (search mode `include`); they do not count in `total`.
- No search parameters of the service's own are used.

**Q1 — A patient by hospital number.** `GET /Patient?identifier=…` — `identifier` (token).
Example: `Patient?identifier=http://example.org/fhir/waitlist/identifier/mrn|10000001`.

**Q2 — A patient's referrals.** `GET /ServiceRequest?patient=…[&status=…]` — `patient` (reference,
`ServiceRequest.subject`), optionally `status` (token). Example:
`ServiceRequest?patient=Patient/p1&status=active,on-hold`.

**Q3 — A specialty's waiting list.** `GET /ServiceRequest?code=…&status=…&_sort=authored` — `code`
(token, the specialty), `status` (token), sorted by `authored` (`ServiceRequest.authoredOn`),
ascending (longest waiting first) or `-authored`. Example:
`ServiceRequest?code=cardiology&status=active&_sort=authored`.

**Q4 — Referrals received in a period.** `GET /ServiceRequest?authored=…[&authored=…]` — `authored`
(date, `ServiceRequest.authoredOn`), once or twice. Example:
`ServiceRequest?authored=ge2026-01-01&authored=lt2026-02-01`.

**Q5 — How many referrals of a priority.** `GET /ServiceRequest?[status=…&]priority=…&_summary=count`
— `priority` (token), optionally `status` (token); answers `total` only. Example:
`ServiceRequest?status=active&priority=urgent&_summary=count`.

**Q6 — Appointments in a period, in time order.** `GET /Appointment?date=…[&date=…]&_sort=date[&_count=n]`
— `date` (date, `Appointment.start`), once or twice, sorted by `date` or `-date`, optionally a page
of n. Example: `Appointment?date=ge2026-03-02&date=lt2026-03-03&_sort=date&_count=20`.

**Q7 — A patient's offers with their referrals.**
`GET /Appointment?patient=…&status=…&_include=Appointment:based-on` — `patient` (reference,
`Appointment.participant.actor`), `status` (token), including the referrals. Example:
`Appointment?patient=p1&status=proposed,booked&_include=Appointment:based-on`.

**Q8 — Appointments by mode.** `GET /Appointment?service-type=…[&status=…]` — `service-type`
(token, `Appointment.serviceType`), optionally `status` (token). Example:
`Appointment?service-type=http://example.org/fhir/waitlist/CodeSystem/appointment-mode|video&status=booked`.
{q9}
## 8. Life of records (L)

**L1 — Patient.** A patient may be created and updated. `DELETE` of a patient is refused and changes
nothing; the patient stays readable.

**L2 — Referral.** A referral may be created and updated while its held `status` is `active` or
`on-hold`. Once the service holds it with `status` `completed` or `revoked`, every update of it is
refused (it cannot be reopened or changed). `DELETE` of a referral is refused and changes nothing:
referrals leave the list by `revoked`, not by deletion.

**L3 — Appointment.** An appointment may be created, updated and deleted. After `DELETE` it is no
longer held: `GET /Appointment/id` answers 404 or 410, it matches no search, and it counts for no rule.
(A `DELETE` of an appointment that is not held, and a write reusing a deleted id, are not asked for.)

**L4 — Versions.** Referrals and appointments keep their versions: every accepted create or update adds
one version, and `GET /ServiceRequest/id/_history` or `GET /Appointment/id/_history` answers a Bundle of
type `history` with all versions of that record, newest first. A refused write adds no version. The
history of a patient and of a deleted appointment is not asked for.

## 9. Summary of numbers

Rules R1–R{nR}; rules X1–X{nX}; queries Q1–Q{nQ}; lives L1–L4.
"""


CHANGES = {
    2: """# Changes in version 2

- **Referral (`ServiceRequest`) — new required data item "Referral number"** (`identifier`): exactly one,
  system `http://example.org/fhir/waitlist/identifier/referral-number`, value `REF-` followed by six
  digits. A referral without it, or with a wrong one, is refused, on create and on update.
  Rule R1 now allows `identifier` in a referral.
- **New query Q9** — find a referral by its number: `GET /ServiceRequest?identifier=…`.
- Everything else is unchanged.
""",
    3: """# Changes in version 3

- **Coded list `referral-specialty` changed:** codes `rheumatology` (Rheumatology) and `urology`
  (Urology) added; code `ent` (Ear, nose and throat) withdrawn — a referral written with `ent` is now refused.
- **New rule R10** (between two items of a referral): `occurrenceDateTime`, when given, is at most
  126 days (18 weeks) after `authoredOn`.
- **New rule X4** (across records): an appointment with status `proposed` or `booked` may be written only
  when the referral it is based on has status `active`.
- Everything else is unchanged.
""",
}


def main():
    for V in (1, 2, 3):
        d = os.path.join(HERE, "v%d" % V)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "REQUIREMENTS.md"), "w") as f:
            f.write(doc(V))
        if V in CHANGES:
            with open(os.path.join(d, "CHANGE.md"), "w") as f:
                f.write(CHANGES[V])
    print("written")


if __name__ == "__main__":
    main()
