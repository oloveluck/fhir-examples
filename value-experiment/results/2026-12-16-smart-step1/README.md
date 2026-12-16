# SMART step 1: Backend Services, judged by Inferno (2026-12-16)

The plan is the fhir repository's `docs/smart-plan.md` (committed before any code); its section 7
has these numbers. US Core 8.0.0 served by `raco fhir-server serve-ig … --auth clients.json`, with
Inferno's reference data loaded first (the same data and judge as experiment U).

| run | result |
|---|---|
| SMART App Launch STU2.2 suite, group 3 (Backend Services) | 8 of 10: TLS not run; `authorization_endpoint` asked for by Inferno, conditional in the specification (step 2) |
| US Core v8 group 4 (FHIR API), with a `system/*.rs` token | 520 of 543, all 544 results the same as U's run without auth |

Files: `smart-backend-services.json.gz`, `uscore-system-token.json.gz` (Inferno's JSON results),
`load.txt`, `clients.json` (the public halves of the client keys Inferno's SMART test kit publishes
in its `smart_jwks.json`), and the scripts as run (`run.sh` serves, `inferno.sh` judges, `token.rkt`
signs the first token with the kit's ES384 test key; `$SCRATCH` stood for the session's scratch
directory, `INFERNO_JWKS` names the kit's `smart_jwks.json`).
