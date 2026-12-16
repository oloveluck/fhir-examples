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
