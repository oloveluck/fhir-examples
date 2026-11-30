# Changes in version 3

- Coded list **acuity-chart** (`http://example.org/fhir/screening/CodeSystem/acuity-chart`, taken by the vision reading's `method`):
  - added `kay-pictures` (Kay picture test) and `lea-symbols` (LEA symbols chart), for younger pupils;
  - withdrawn `snellen` (Snellen chart). A vision reading that gives `snellen` no longer meets the brief.
- New rule 7 (vision reading): if the outcome is `refer`, `method` (the chart used) is required.
- Nothing else has changed.
