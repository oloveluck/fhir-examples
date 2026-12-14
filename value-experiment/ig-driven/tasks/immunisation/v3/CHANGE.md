# Changes in version 3

- Changed: the Vaccine code list (`http://example.org/fhir/immunisation/CodeSystem/vaccine`) — added `flu-inj` (Inactivated influenza vaccine (injection)) and `mmr` (MMR vaccine); withdrawn `laiv` (Live attenuated influenza vaccine (nasal spray)), which is now refused in consents and doses.
- Added: rule **R9** — a Consent's valid period (`provision.period.start`) may not start before the date it was signed (`dateTime`).
- Added: rule **X4** — no two pupils held may share a pupil number; a deleted pupil's number may be reused.
- Everything else is as in version 2.
