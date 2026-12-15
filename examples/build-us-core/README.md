# US Core 8.0.0, built by Claude Code

```sh
raco fhir fetch hl7.fhir.us.core 8.0.0     # its dependencies (us.nlm.vsac 0.23.0 is not on the registry)
raco fhir-server build hl7.fhir.us.core-8.0.0.tgz -o app --timeout 3600 \
  --agent 'claude -p --model sonnet --permission-mode bypassPermissions --output-format json'
```

The build reads 346 statements the generated server does not enforce. 280 of them come from the
server statement's documentation and 66 from the profiles. Most are about search ("a client SHALL
provide a value precise to the second"), about clients, or the profiles' own boilerplate. All of
them go to one agent session.

## What happened (2026-12-15)

| run | session | rules written | statements |
|---|---|---|---|
| 1 | 5 turns, 37 s, $0.25 | 3 Racket rules | 4 implemented, 343 declined (347 statements) |
| 2 | 5 turns, 31 s, $0.23 | 1 Racket rule | 2 implemented, 344 declined (346 statements) |

Run 1 showed two defects of the build, both fixed before run 2:

- **`$docref` was offered to the agent as an operation with no code.** The generated server
  already builds it from US Core's own definition. The build now counts an operation as
  implemented when the server builds it, or when a Library answers it.
- **A SHOULD NOT became a refusal.** "SSNs SHOULD NOT be used as an identifier" was turned into a
  422. The check now fails a rule for a SHOULD, SHOULD NOT or MAY statement, because refusing such
  a write refuses what the guide allows.

In both runs the agent says it gave the declines their reasons by pattern-matching the statements'
text, not by reading each one. Of the 33 SHALL statements that are not about search, clients or
boilerplate, three or four could be held on a write:

- provenance-1 (written in run 1 and declined in run 2);
- a UDI in `Device.udiCarrier.carrierHRF`;
- a UCUM code for `valueQuantity` (also an invariant of the profiles).

Both runs held the one rule they share: an Observation, or a component, with no value has a reason
the data is absent. The profiles' invariant us-core-2 already says the same for the whole
Observation.

The finding: on a published guide whose formal parts are complete, the English adds very little a
write can show, and the build's output is mostly a classification. The check accepts every
decline unexamined, and a large session declines in bulk.
