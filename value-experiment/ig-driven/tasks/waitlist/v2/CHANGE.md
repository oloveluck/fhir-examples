# Changes in version 2

- **Referral (`ServiceRequest`) — new required data item "Referral number"** (`identifier`): exactly one,
  system `http://example.org/fhir/waitlist/identifier/referral-number`, value `REF-` followed by six
  digits. A referral without it, or with a wrong one, is refused, on create and on update.
  Rule R1 now allows `identifier` in a referral.
- **New query Q9** — find a referral by its number: `GET /ServiceRequest?identifier=…`.
- Everything else is unchanged.
