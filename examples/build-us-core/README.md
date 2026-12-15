# US Core 8.0.0, built by Claude Code

```sh
raco fhir fetch hl7.fhir.us.core 8.0.0     # its dependencies (us.nlm.vsac 0.23.0 is not on the registry)
raco fhir-server build hl7.fhir.us.core-8.0.0.tgz -o app --timeout 3600 \
  --agent 'claude -p --model opus --effort high --permission-mode bypassPermissions --output-format json'
```

The build reads 346 statements the generated server does not enforce. 280 of them come from the
server statement's documentation and 66 from the profiles. Most are about search ("a client SHALL
provide a value precise to the second"), about clients, or the profiles' own boilerplate. All of
them go to one agent session.

## What happened (2026-12-15)

Runs 1 and 2 used Sonnet, run 3 Opus at high effort.

| run | session | rules written | statements |
|---|---|---|---|
| 1 | 5 turns, 37 s, $0.25 | 3 Racket rules | 4 implemented, 343 declined (347 statements) |
| 2 | 5 turns, 31 s, $0.23 | 1 Racket rule | 2 implemented, 344 declined (346 statements) |
| 3 (Opus, high effort) | 19 turns, 3.9 min, $1.69 | 6 Racket rules, 37 tests | 9 implemented, 337 declined (346 statements) |
| 4 (Opus, the new check) | 52 turns, 15 min, $4.86 | 8 Racket rules, 44 test files | 212 implemented (202 by tests of the generated server), 13 declined, 105 set aside, 16 unmet |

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

## Run 3: Opus

Opus read the statements one by one rather than by pattern, and ran the check itself. It wrote
rules for the data-absent reason (two statements), a UCUM code on lab and clinical-result
quantities (two), the UDI in `carrierHRF` and its parts agreeing with the UDI string (two),
provenance-1, us-core-13 and the text of the race and ethnicity extensions. It also found a
mistake in the guide: the example `Device/udi-3` encodes the manufacture date 2019-10-15 and
records 2015-10-15, so its rule checks that the dates are there, not their values.

Its 19 refusing tests, each validated against US Core alone (`raco fhir-validate --package`):

- 12 are accepted by the generated server and refused by the rule: the rule adds something.
- 6 are refused already: the race text (the extension's definition requires it), the UCUM code on
  a record that claims the profile (us-core-3), and one data-absent test that breaks obs-7 for
  an unrelated reason. Those rules repeat the guide, and that test proves nothing.
- 1 (us-core-13) claims no profile, so the profile's invariant does not reach it.

The check does not see either kind: it runs a test only with the rules in place.

## Run 4: Opus under the new check

The check now asks each rule for a test the generated server alone accepts, holds a statement
shown by tests alone to the generated server (a write it refuses, a search it answers), and sets
aside SHOULD, MAY and requirements of clients itself. From nothing, Opus held 202 statements by
tests of the generated server (most of them its searches), wrote 8 rules, and declined 13 (it
declined 337 before).

The 16 unmet statements are what the generated server does not do. 15 are one gap: a token search
written `system|code` on an element of type `code` (`Observation?status=http://hl7.org/fhir/observation-status|final`)
finds nothing, where US Core says the server SHALL support both forms. The 16th is a 401 for an
unauthorised request, which the server does not model.

The run also showed two defects of the build, fixed after it: the client rule took "the system
and code values" for an actor, and the agent wrote `$docref` as code, which would have replaced
the generated server's own (code for an operation the server answers now fails the check).

**After the fact: the search gap, fixed in the server.** A `code` element is now indexed under
the system its required binding's value set gives it (fhir-server's `store/implied-system.rkt`),
as FHIR's token table says. The same build checked again without an agent: 225 implemented,
13 declined, 105 set aside, 2 failing (the `$docref` code above), and 1 unmet (the 401). The 15
request tests the agent wrote for the search are what showed the gap; the server's own search
oracle could not, because its probes were read back from the index (it now derives them from the
token table: 5,412 probes over US Core 9.0.0's examples, where it made 2,468).
