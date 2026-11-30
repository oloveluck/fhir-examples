# Changes in version 3

- Code list **travel-vaccine** (http://example.org/fhir/travel/CodeSystem/travel-vaccine):
  added `dengue` (Dengue) and `chikungunya` (Chikungunya); withdrawn `typhoid-oral`
  (Typhoid, oral), which no record may use any more.
- Rule 3 follows the list: `cholera-oral` is now the only oral vaccine (route `PO`).
- New rule 7 (Vaccination): the batch expiry date (`expirationDate`) is not before the date part
  of `occurrenceDateTime`; the same day is allowed.
- Nothing else changed.
