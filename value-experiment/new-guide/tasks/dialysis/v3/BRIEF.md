# Home haemodialysis session records — brief, version 3

## The service

Our home haemodialysis programme trains patients (and, where they have one, a
carer) to run their own haemodialysis at home on a programme machine. For
every session run at home we keep:

- a **session record**: who ran it, when, through which vascular access, at what
  blood flow rate, how much fluid was removed, and how it ended;
- two **readings** (one before and one after the session): body weight, blood
  pressure and pulse (pulse may be left out before the session, never after it);
- a **complication record** for each problem that happened during the session
  (for symptomatic hypotension, also the saline bolus given, if any).

These records are sent to the programme's renal unit, which reviews them. This
brief states what each record must hold. A record that meets everything below
is acceptable; any record that fails any one requirement is not.

Canonical base of the guide: `http://example.org/fhir/dialysis`.

## Kinds of record

| Kind of record | FHIR R4 resource | Profile id | Profile url |
|---|---|---|---|
| Home dialysis session | Procedure | `home-hd-session` | http://example.org/fhir/dialysis/StructureDefinition/home-hd-session |
| Session reading (pre or post) | Observation | `hd-session-reading` | http://example.org/fhir/dialysis/StructureDefinition/hd-session-reading |
| Session complication | Observation | `hd-complication` | http://example.org/fhir/dialysis/StructureDefinition/hd-complication |

Every record names the one profile it is held to in `meta.profile`.

## Conventions that apply to every record

1. **Required / how many.** "Required" means the element must be present.
   "How many" gives the least and the most number of times it may occur
   (`1..1`, `0..1`, `0..*`, …). An element given more often than allowed breaks
   the brief.
2. **Coded items.** Where an item is a CodeableConcept, it holds **exactly one
   coding**, and that coding has the `system` and `code` stated (a fixed value
   or a code of the named list). A `display` may be added; if added it is the
   display shown in this brief. `text` may be added. Where the brief names a
   coded list, no code outside that list is allowed, and a code of the list
   given under any other `system` is not allowed.
3. **References.** A reference item is a Reference whose `reference` is
   present and has the form `<ResourceType>/<id>` with one of the resource types
   the table allows (e.g. `Patient/pat-1`). What it points to is not read.
4. **Quantities.** A quantity item is a Quantity with a `value`, `system`
   `http://unitsofmeasure.org` and `code` exactly the UCUM code stated. `unit`
   (human text) may be added. A quantity in any other unit is not allowed, even
   if it could be converted.
5. **Choice elements.** Where the table names one type of a choice element
   (e.g. `performedPeriod`), that is the only type allowed; the element may
   not be given as any other type (e.g. `performedDateTime`).
6. **Ranges** in this brief include both ends.
7. **Elements not named.** Elements of the resource that a table does not name
   (for example `id`, `meta`, `text`, `language`) are neither required nor
   constrained by this brief.

## 1. Home dialysis session — Procedure, profile `home-hd-session`

One record per session the patient started at home.

| # | Item | Element | Required | How many | Values |
|---|---|---|---|---|---|
| 1.1 | Session identifiers | `identifier` | required | 1..2 | Entries told apart by `system`; see "Session identifiers" below. |
| 1.2 | Session status | `status` | required | 1..1 | `completed` or `stopped` only (rule 2). |
| 1.3 | What was done | `code` | required | 1..1 | Fixed: one coding, system `http://snomed.info/sct`, code `302497006` (Haemodialysis). |
| 1.4 | Patient | `subject` | required | 1..1 | Reference to `Patient/<id>`. |
| 1.5 | Session time | `performedPeriod` | required | 1..1 | A Period with both `start` and `end` given (rule 1). No other type of `performed[x]`. |
| 1.6 | Who ran the session | `performer` | required | 1..1 | `performer.actor` is a reference to `Patient/<id>` (the patient ran it) or `RelatedPerson/<id>` (a carer ran it). |
| 1.7 | Vascular access used | `bodySite` | required | 1..1 | A code of the **vascular-access** list. |
| 1.8 | How the session ended | `outcome` | required | 1..1 | A code of the **session-outcome** list (rule 2). |
| 1.9 | Blood flow rate | extension `blood-flow-rate` | required | 1..1 | `valueQuantity` in `mL/min` (rule 3). |
| 1.10 | Notes | `note` | optional | 0..* | Free text in `note.text`. |
| 1.11 | Fluid removed (ultrafiltration volume) | extension `ultrafiltration-volume` | required | 1..1 | `valueQuantity` in `mL`, value from 0 to 6000. |

### Session identifiers (`identifier`)

The entries of `identifier` are told apart by their `system`. Each entry has a
`value`. No identifier of any other system is allowed.

| Entry | `system` | Required | How many | `value` |
|---|---|---|---|---|
| Programme session number | `http://example.org/fhir/dialysis/session-number` | required | 1..1 | any string, required |
| Machine treatment log number | `http://example.org/fhir/dialysis/machine-log` | optional | 0..1 | any string, required |

## 2. Session reading — Observation, profile `hd-session-reading`

One record for the reading taken just before a session, and one for the
reading taken just after it. The reading's measurements are its components.

| # | Item | Element | Required | How many | Values |
|---|---|---|---|---|---|
| 2.1 | Reading status | `status` | required | 1..1 | `final`, `amended` or `corrected` only. |
| 2.2 | Category | `category` | required | 1..1 | Fixed: one coding, system `http://terminology.hl7.org/CodeSystem/observation-category`, code `procedure`. |
| 2.3 | Before or after | `code` | required | 1..1 | A code of the **reading-timing** list. |
| 2.4 | Patient | `subject` | required | 1..1 | Reference to `Patient/<id>`. |
| 2.5 | Session | `partOf` | required | 1..1 | Reference to `Procedure/<id>` (the session record). |
| 2.6 | Time of the reading | `effectiveDateTime` | required | 1..1 | A dateTime. No other type of `effective[x]`. |
| 2.7 | Who took the reading | `performer` | optional | 0..1 | Reference to `Patient/<id>` or `RelatedPerson/<id>`. |
| 2.8 | Measurements | `component` | required | 3..4 | Entries told apart by `code`; see "Reading components" below (rules 4, 5, 8). |
| 2.9 | Value of the reading itself | `value[x]` | not allowed | 0..0 | The reading has no value of its own; every measurement is a component. |
| 2.10 | Notes | `note` | optional | 0..* | Free text in `note.text`. |

### Reading components (`component`)

Each component's `code` holds exactly one coding with system
`http://loinc.org` and one of the codes below; that code tells the entries
apart. Each component **must** carry its measurement as a `valueQuantity` in
the unit stated (no other type of `value[x]`, and not left out). No component
with any other code is allowed.

| Entry | `code` (system `http://loinc.org`) | Required | How many | `valueQuantity` unit (UCUM code) |
|---|---|---|---|---|
| Body weight | `29463-7` | required | 1..1 | `kg` (rule 5) |
| Systolic blood pressure | `8480-6` | required | 1..1 | `mm[Hg]` (rule 4) |
| Diastolic blood pressure | `8462-4` | required | 1..1 | `mm[Hg]` (rule 4) |
| Heart rate (pulse) | `8867-4` | optional in a pre-dialysis reading, required in a post-dialysis reading (rule 8) | 0..1 (1..1 post-dialysis) | `/min` |

## 3. Session complication — Observation, profile `hd-complication`

One record for each problem that happened during a session.

| # | Item | Element | Required | How many | Values |
|---|---|---|---|---|---|
| 3.1 | Record status | `status` | required | 1..1 | `final` or `amended` only. |
| 3.2 | What this records | `code` | required | 1..1 | Fixed: one coding, system `http://snomed.info/sct`, code `116223007` (Complication). |
| 3.3 | Patient | `subject` | required | 1..1 | Reference to `Patient/<id>`. |
| 3.4 | Session | `partOf` | required | 1..1 | Reference to `Procedure/<id>` (the session record). |
| 3.5 | When it happened | `effectiveDateTime` | required | 1..1 | A dateTime. No other type of `effective[x]`. |
| 3.6 | Kind of complication | `valueCodeableConcept` | required | 1..1 | A code of the **complication-type** list. No other type of `value[x]`. |
| 3.7 | Saline bolus given | extension `saline-bolus` | optional | 0..1 | `valueQuantity` in `mL` (rules 6, 7). |
| 3.8 | Notes | `note` | optional | 0..* | Free text in `note.text`. |

## Coded lists

Each list is a code system of this guide. Only the codes shown are in it.

### vascular-access — `http://example.org/fhir/dialysis/CodeSystem/vascular-access`

Taken by the session's `bodySite`; no other code is allowed there.

| Code | Display |
|---|---|
| `avf` | Arteriovenous fistula |
| `avg` | Arteriovenous graft |
| `cvc` | Central venous catheter |

### session-outcome — `http://example.org/fhir/dialysis/CodeSystem/session-outcome`

Taken by the session's `outcome`; no other code is allowed there.

| Code | Display |
|---|---|
| `as-prescribed` | Completed as prescribed |
| `early-patient` | Ended early at the patient's request |
| `early-machine` | Ended early because of a machine fault |
| `early-clinical` | Ended early for a clinical reason |

### reading-timing — `http://example.org/fhir/dialysis/CodeSystem/reading-timing`

Taken by the reading's `code`; no other code is allowed there.

| Code | Display |
|---|---|
| `pre-dialysis` | Reading before the session |
| `post-dialysis` | Reading after the session |

### complication-type — `http://example.org/fhir/dialysis/CodeSystem/complication-type`

Taken by the complication's `valueCodeableConcept`; no other code is allowed there.

| Code | Display |
|---|---|
| `hypotension` | Symptomatic hypotension |
| `cramps` | Muscle cramps |
| `nausea` | Nausea |
| `vomiting` | Vomiting |
| `circuit-clotting` | Clotting of the extracorporeal circuit |
| `access-bleeding` | Bleeding from the vascular access |
| `chest-pain` | Chest pain |

The code `nausea-vomiting` (Nausea or vomiting) of earlier versions is withdrawn: it is no longer in the list and is not allowed. Record nausea and vomiting with `nausea` and/or `vomiting` instead (one complication record each).

## Extensions

| Extension | Url | Value type | Carried on | Required there | How many |
|---|---|---|---|---|---|
| Blood flow rate — the pump blood flow rate the session ran at | http://example.org/fhir/dialysis/StructureDefinition/blood-flow-rate | `valueQuantity`, UCUM code `mL/min` | the session record (Procedure, at the root, in `extension`) | required | 1..1 |
| Ultrafiltration volume — net fluid removed during the session, as the machine reports it | http://example.org/fhir/dialysis/StructureDefinition/ultrafiltration-volume | `valueQuantity`, UCUM code `mL`, value from 0 to 6000 | the session record (Procedure, at the root, in `extension`) | required | 1..1 |
| Saline bolus — volume of saline given to treat the complication | http://example.org/fhir/dialysis/StructureDefinition/saline-bolus | `valueQuantity`, UCUM code `mL` | the complication record (Observation, at the root, in `extension`) | optional | 0..1 |

An extension carries a value of the type stated and of no other type.

## Rules between items

1. **Session time.** In the session, `performedPeriod.end` is later than
   `performedPeriod.start` (equal is not allowed).
2. **Status and outcome agree.** In the session, `status` is `stopped` exactly
   when `outcome` is `early-patient`, `early-machine` or `early-clinical`;
   `status` is `completed` exactly when `outcome` is `as-prescribed`.
3. **Blood flow rate range.** The session's blood flow rate value is from 150
   to 500 mL/min.
4. **Blood pressure.** In a reading, the systolic value is greater than the
   diastolic value (equal is not allowed).
5. **Weight range.** In a reading, the body weight value is from 20 to 300 kg.
6. **Saline only for hypotension.** A complication carries the `saline-bolus`
   extension only when its `valueCodeableConcept` code is `hypotension`. (A
   hypotension record may leave it out.)
7. **Saline bolus range.** The saline bolus value is from 50 to 1000 mL.
8. **Pulse after the session.** A reading whose `code` is `post-dialysis` has
   the heart rate component (`8867-4`). A `pre-dialysis` reading may leave it
   out.
