# Changes in version 3

- Coded list *reading-position*: codes `standing-1min` (Standing, 1 minute after rising) and
  `standing-3min` (Standing, 3 minutes after rising) added; code `standing` withdrawn — any write
  carrying it is now refused.
- New rule **R8** (Observation): when `device` is given, the heart-rate component (LOINC
  `8867-4`) must be given too.
- New rule **X4**: a patient may not have two readings (other than `entered-in-error` ones) with
  the same `effectiveDateTime`.
- Everything else is as in version 2.
