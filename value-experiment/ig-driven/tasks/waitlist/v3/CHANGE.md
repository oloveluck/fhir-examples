# Changes in version 3

- **Coded list `referral-specialty` changed:** codes `rheumatology` (Rheumatology) and `urology`
  (Urology) added; code `ent` (Ear, nose and throat) withdrawn — a referral written with `ent` is now refused.
- **New rule R10** (between two items of a referral): `occurrenceDateTime`, when given, is at most
  126 days (18 weeks) after `authoredOn`.
- **New rule X4** (across records): an appointment with status `proposed` or `booked` may be written only
  when the referral it is based on has status `active`.
- Everything else is unchanged.
