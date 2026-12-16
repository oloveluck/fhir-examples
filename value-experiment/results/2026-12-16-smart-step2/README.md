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
