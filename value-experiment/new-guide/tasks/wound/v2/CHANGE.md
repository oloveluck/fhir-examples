# Changes in version 2

- Wound assessment (`wound-assessment`): new REQUIRED item **wound bed tissue**, a
  `component` with code `tissue` (exactly 1) whose `valueCodeableConcept` is a code of
  the new code system **wound-bed-tissue**
  (`http://example.org/fhir/wound/CodeSystem/wound-bed-tissue`: `epithelial`,
  `granulation`, `slough`, `necrotic`).
- Code system **assessment-item**: code `tissue` (Predominant wound bed tissue) added.
- An assessment without the wound bed tissue component no longer meets the brief.
