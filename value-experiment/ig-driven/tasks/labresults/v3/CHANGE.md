# Changes in version 3 (since version 2)

- Changed coded list `lab-test`: added `TSH` (Thyroid stimulating hormone, unit `m[IU]/L`) and
  `HBA1C` (Hemoglobin A1c, unit `%`); withdrawn `CRP` (C-reactive protein) — writes with `CRP` are
  now refused.
- Added: rule R9 (Observation) — `interpretation` is given only when `valueQuantity` is given.
- Changed: rule X2 — the referenced ServiceRequest's `authoredOn` must also not be after the
  Observation's `effectiveDateTime`.
- Everything else is unchanged.
