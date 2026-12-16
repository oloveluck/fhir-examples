# Bulk Data `$export`, judged by Inferno's Bulk Data test kit

The server is fhir-server's generated server for US Core 8.0.0 (`raco fhir-server serve-ig
hl7.fhir.us.core-8.0.0.tgz --auth clients.json --base-url https://localhost:8443`) over the store the
SMART runs used (the US Core reference data: patients 85 and 355), behind the TLS proxy of
`../2026-12-16-smart-step2/tls-proxy.rkt`, with one Group of the two patients added (`group.json`,
loaded with `raco fhir-server load`). The judge is Inferno's Bulk Data test kit
(inferno-framework/bulk-data-test-kit at 7428430, suite `bulk_data_v200`: Bulk Data Access 2.0.0),
run by `run.sh` as SMART Backend Services client `bulk` (`clients.json`: the kit's published public
keys, its key set's url as `jwks_uri`), scope `system/*.read`, group `bulk-group`, `_since`
2015-01-01T00:00:00Z.

## Baseline, before `$export` existed (`baseline.json.gz`)

48 tests: 12 pass, 15 fail, 21 skip. What passes is SMART (discovery, Backend Services token),
TLS, and the three kick-offs refused without a token (401). Every kick-off with a token is 404 (no
`$export` route), each statement check finds no export operation, and everything after a kick-off
is skipped for want of a status url.

## After `$export` (`after.json.gz`)

The same server started with `--bulk-export` (fhir-server's http/bulk-export.rkt on the
definitions generated from hl7.fhir.uv.bulkdata 2.0.0). 48 tests: **45 pass, 3 fail, 0 skip.**
Every kick-off is 202 with a status url; each status is polled to its manifest; the files are
read and the resources in them checked; a deleted job's status is 404 with an OperationOutcome;
`_outputFormat` in its three spellings and `_since` are accepted; the statement instantiates the
guide's and names the three exports. The three failures are one cause, the data's own: 21 of the
reference data's 40 Immunizations carry CVX 140 with a display the code system no longer gives
it ("Influenza, seasonal, injectable, preservative free"), which Inferno's validator refuses — the
same refusal the US Core runs of `../2026-12-16-smart-step2` meet on the same data. Inferno warns
(not fails) that the guide's statement names the Patient and Group exports `patient-export` and
`group-export`, not `export`: the statement is the guide's own, imported as it is published.
