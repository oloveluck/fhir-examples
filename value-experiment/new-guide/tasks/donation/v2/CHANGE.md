# Changes in version 2

- Donation session (Procedure, `donation-session`): new **required** item *Collection site* —
  `location`, 1..1, with `location.reference` of the form `Location/<id>` (the donation centre or
  mobile unit where the donation took place). A session without a location, or with a location given
  only by display, no longer conforms.
- Nothing else changed.
