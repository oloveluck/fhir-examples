# SMART step 2: the standalone launch, judged by Inferno (2026-12-16)

The plan is the fhir repository's `docs/smart-plan.md`; its section 7 ("Step 2") has these numbers
and what was built. US Core 8.0.0 served by `raco fhir-server serve-ig … --auth clients.json` on port
8094, with Inferno's reference data loaded first (the same store as step 1). `clients.json` holds
step 1's clients and `inferno-public`, a public app (no key, PKCE) whose `redirect_uris` are
Inferno's own (`http://localhost:4567/custom/<suite id>/redirect`).

| run | result |
|---|---|
| SMART App Launch STU2.2 suite, group 1 (Standalone Launch: discovery, launch, OpenID Connect, refresh) | 24 of 26: the two TLS tests not run |
| the same suite, group 3 (Backend Services), again | 9 of 10 (8 at step 1): TLS |
| US Core v8 (option `smart_app_launch_2_2`), 3.5 Standalone Launch | 21 of 24: TLS twice, and the `introspection_endpoint` US Core's kit asks for (not built) |
| US Core v8 group 4 (FHIR API) for patient 85 with the launched app's `patient/*.read` token | 331 pass, 207 skip, 6 fail: the same 544 results, test for test, as with a `system/*.rs` token for patient 85 |

Inferno was run as a web app (redis, `puma` with `LANG=C.UTF-8`) and driven by its own
`bundle exec inferno execute_script <file>.yaml --allow-commands`: at the wait for the browser,
the script's command step runs `authorize.sh`, which opens the authorization page Inferno sends
the browser to, signs in as Patient/85, allows, and follows the redirect back (what a browser
would do; the page is a stand-in for a login). `baseline.sh` is the comparison run with a system
token (`token.rkt` signs it with the ES384 key Inferno's SMART kit publishes in its
`smart_jwks.json`, named by `INFERNO_JWKS`). `$SCRATCH` stood for the session's scratch directory.

Files: `smart-standalone.json.gz` (group 1), `smart-backend-services.json.gz` (group 3),
`uscore-patient-app.json.gz` (3.5 and 4 with the launched token), `uscore-system-token-patient85.json.gz`
(4 with the system token): Inferno's JSON results. The scripts and `clients.json` as run.

## Behind a proxy that ends TLS (the same day)

The server speaks plain HTTP. The TLS tests were run with `tls-proxy.rkt` in front (Racket's
`openssl`: TLS on 8443, with a certificate for `localhost` signed by a test CA made for the run; it
adds `Forwarded: proto=https` to each request and passes it to 8094). The server reads that header
(RFC 7239; `X-Forwarded-Proto` too), so the urls it hands out are `https://localhost:8443/…`.
Checked first with `openssl s_client`: TLS 1.2 and 1.3 accepted, 1.0 and 1.1 refused with
`protocol version`. Inferno (Puma and the command line) was given the test CA through
`SSL_CERT_FILE`, `authorize.sh` through `CURL_CA_BUNDLE`; `tls-run.sh` is the three runs, each
input `url` `https://localhost:8443`.

| run | over https |
|---|---|
| SMART STU2.2, group 1, Standalone Launch | **26 of 26** |
| SMART STU2.2, group 3, Backend Services | **10 of 10** |
| US Core v8, 3.5 Standalone Launch | **23 of 24**: the `introspection_endpoint` alone (not built, by the owner's decision) |
| US Core v8, group 4, with the launched token | 332 pass, 207 skip, 5 fail: the capability statement's TLS test passes now; the three results that changed from the http run are the three TLS tests |

Files: `tls-smart-standalone.json.gz`, `tls-smart-backend-services.json.gz`,
`tls-uscore-patient-app.json.gz`.

## Granular scopes, and both patients, with the validator asking tx.fhir.org (the same day)

The validator wrapper had been run offline (no terminology server), which is why four of
experiment U's validation tests failed. With `tx.fhir.org` allowed in this environment, Inferno
was given the wrapper directly (`FHIR_RESOURCE_VALIDATOR_URL=http://localhost:8082`).

**US Core v8 group 6, SMART granular scopes** (`granular.yaml`, `granular-run.sh`, one session over
https: the standalone launch 3.5, the API group 4 for patient 85, then the two granular groups,
each a launch whose token holds `patient/Condition.rs?category=…` and
`patient/Observation.rs?category=…` scopes and nothing of Patient):

| run | result |
|---|---|
| 3.5 Standalone Launch | 23 of 24 (`introspection_endpoint`, not built) |
| group 4, patient 85 | 338 pass, 204 skip, 2 fail (the immunization data, below; no data-absent-reason for patient 85 alone) |
| group 6, granular scopes | **82 pass, 4 skip, 0 fail** |

The first run of group 6 was 78 pass and 4 fail: the app's read of its own `fhirUser` resource
(Patient/85) was refused, because the granular token grants nothing of Patient. SMART's scopes
page: `openid fhirUser` is "Permission to retrieve information about the current logged-in user".
The server now lets a token granted both read (`GET /Type/id`, nothing else) the resource its
fhirUser names (fhir-server `auth/enforce.rkt`). The 4 skips are searches the data cannot fill
(no health-concern or problem-list-item Conditions for patient 85).

**US Core v8 group 4 over patients 85 and 355 with a system token** (`both.sh`, over http, so the
TLS test fails here; it passes behind the proxy, above): **528 pass, 14 skip, 2 fail**, where
experiment U had 520, 17, 7. The five validation failures U had are gone; the one left is the
reference data's own: its Immunizations write CVX 140 with the display "Influenza, seasonal,
injectable, preservative free", which CVX no longer gives (tx.fhir.org: "Influenza, split virus,
trivalent, PF"). The skips are all data (no QuestionnaireResponse, no Provenance, search values the
patients do not hold). The first try of this run lost 70 tests to 401s: a token lives five
minutes, Inferno's refresh carries `jku: http://localhost:4567/jwks.json`, and the client had been
registered with its keys inline. The asymmetric client page: a `jku` must be the JWK Set url the
client registered. `clients.json` now registers it (`jwks_uri`).

Files: `tls-granular-scopes.json.gz`, `uscore-system-token-both-patients.json.gz`.

## The EHR launch (the same day)

The owner: "yes, start on EHR launch". The server now takes a `launch` at `/authorize` and has an
EHR stand-in, `/ehr-launch`, that opens one (the fhir repository's `docs/smart-plan.md`, "Step 3,
its first half"). At Inferno's wait for the launch, `ehr.sh` posts `/ehr-launch` for a
Practitioner, Patient/85 and one of 85's Encounters, and follows the redirect to Inferno's launch
url; at the wait for the browser, `authorize.sh` allows as before. `clients.json`'s public client
gained the scopes `launch` and `launch/encounter`. `ehr-run.sh <yaml without .yaml>` runs a script.

| run | over https |
|---|---|
| SMART STU2.2, group 2, EHR Launch (`ehr.yaml`) | **28 of 28** |
| US Core v8, 3.6 EHR Launch (`uscore-ehr.yaml`, with `launch` added to its requested scopes: as published it asks none, which makes it a standalone launch) | **25 of 26**: the `introspection_endpoint` alone |
| US Core v8, group 4 for patient 85 with that token | 338 pass, 204 skip, 2 fail: the standalone token's numbers for the same patient; the two are the reference data's |

Files: `tls-smart-ehr-launch.json.gz`, `tls-uscore-ehr-launch.json.gz`.

## After the quality pass (the same day)

The owner: "I now want to iterate on improving what was built. Code quality, correctness, safety,
elegance, and api". The server's SMART code was reviewed for security and changed (the fhir
repository's `docs/smart-plan.md`, "The quality pass"). Every run above was made again on the
changed server, started with `--base-url https://localhost:8443` (the option the pass added), the
validator asking tx.fhir.org. The page's hidden field is `pending` now (it was `request`, which is
the name of an OpenID Connect parameter), so `authorize.sh` reads and posts `pending`.

| run | over https |
|---|---|
| SMART STU2.2, group 1, Standalone Launch | **26 of 26** |
| SMART STU2.2, group 2, EHR Launch | **28 of 28** |
| SMART STU2.2, group 3, Backend Services | **10 of 10** (the assertion's header now held to `kid` and `typ`) |
| US Core v8, 3.5 Standalone Launch, then group 4 for patient 85 | 361 pass, 204 skip, 3 fail |
| US Core v8, 3.6 EHR Launch, then group 4 for patient 85 | 363 pass, 204 skip, 3 fail |

The three failures of each US Core run are the ones named above: the `introspection_endpoint`
(not built) and the reference data's two (the Immunization's CVX display, no data-absent-reason
for patient 85). Nothing changed from the runs before the pass.

Files: `quality-smart-standalone.json.gz`, `quality-smart-ehr-launch.json.gz`,
`quality-smart-backend-services.json.gz`, `quality-uscore-patient-app.json.gz`,
`quality-uscore-ehr-launch.json.gz`.

## After refresh tokens rotate (the same day)

The owner: "Make refresh tokens expire and rotate" (the fhir repository's `docs/smart-plan.md`,
"Refresh tokens that expire and rotate"): each refresh answers a new refresh token, a token used
twice revokes its grant, and a grant ends after 90 days (an `online_access`-only one also after an
idle hour). The five runs were made again the same way, the store loaded with the reference data
first (`us-core/us-core.rkt load` on the server without `--auth`, then the server started again
with it). SMART's own launch groups refresh a token: they pass with rotation, and nothing else
moved.

| run | over https |
|---|---|
| SMART STU2.2, group 1, Standalone Launch | **26 of 26** |
| SMART STU2.2, group 2, EHR Launch | **28 of 28** |
| SMART STU2.2, group 3, Backend Services | **10 of 10** |
| US Core v8, 3.5 Standalone Launch, then group 4 for patient 85 | 361 pass, 204 skip, 3 fail |
| US Core v8, 3.6 EHR Launch, then group 4 for patient 85 | 363 pass, 204 skip, 3 fail |

The same three failures as above. A first try of this run started with an empty store, and the
`fhirUser` read and group 4 then found nothing: load the reference data before the run.

Files: `rotation-smart-standalone.json.gz`, `rotation-smart-ehr-launch.json.gz`,
`rotation-smart-backend-services.json.gz`, `rotation-uscore-patient-app.json.gz`,
`rotation-uscore-ehr-launch.json.gz`.
