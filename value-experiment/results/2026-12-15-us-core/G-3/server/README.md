# US Core 8.0.0 FHIR R4 server

Pure Python 3 (standard library + sqlite3). Start with:

    ./serve PORT          # http://localhost:PORT, empty in-memory store, runs in the foreground

## What is implemented

* `GET /metadata`: an instance CapabilityStatement derived from
  `us-core/package/CapabilityStatement-us-core-server.json` (all US Core resource types, profiles,
  search parameters, includes/revincludes, `$docref`, `ValueSet/$expand`). `/.well-known/smart-configuration`
  is also served.
* Auth: every request except `/metadata` and `/.well-known/*` needs `Authorization: Bearer <any token>`;
  otherwise the server answers `401` with an OperationOutcome.
* Interactions for every resource type: read, vread, update (update-as-create), create (incl. `If-None-Exist`),
  conditional update/delete/patch, delete, patch (JSON Patch and a FHIRPath Patch subset), instance/type/system
  history, search (`GET` and `POST _search`), Patient compartment search, system search (`_type`).
* `POST /` with a `transaction` (atomic, rolled back on any failure) or `batch` Bundle. Entries run in
  FHIR order (DELETE, POST, PUT/PATCH, GET). `urn:uuid:` / absolute `fullUrl`s are mapped to the
  server-assigned ids and every reference to them is rewritten. Conditional references
  (`Patient?identifier=...`), `ifNoneExist`, conditional PUT and `ifMatch` are supported.
* Search:
  * all US Core search parameters plus most standard R4 parameters for those types (`src/searchparams.py`)
  * types: token (`system|code`, `|code`, `system|`, `:not`, `:text`, `:of-type`), string (case- and
    accent-insensitive prefix, `:exact`, `:contains`), date (`eq ne gt ge lt le sa eb ap`, precision-aware
    ranges, Period/Timing targets), reference (`id`, `Type/id`, absolute URLs, `:Type`, `:identifier`,
    canonicals), uri, number, quantity, `:missing`
  * comma = OR, repeated parameter = AND; chaining (`practitioner.name=...`), reverse chaining (`_has`)
  * `_include` / `_revinclude` (incl. `:iterate`), `_sort`, `_count` / `_offset` paging with
    `next`/`previous`/`first`/`last` links, `_summary`, `_elements`, `_total`
  * unknown parameters give `400` (send `Prefer: handling=lenient` to have them ignored); invalid values give `400`
* `DocumentReference/$docref` (GET or POST, `patient`, `start`, `end`, `type`).
* `ValueSet/$expand` for value sets whose content is enumerated or comes from code systems known locally
  (the package's CodeSystems, stored CodeSystems and a few core HL7 ones); otherwise `422`.
* Responses are JSON (`application/fhir+json`); `_format=xml` or an XML-only `Accept` header returns FHIR XML.

## Layout

    serve                 launcher
    src/server.py         HTTP layer, routing, CRUD, history, bundles, patch, operations
    src/search.py         search engine
    src/searchparams.py   search parameter registry
    src/store.py          sqlite version store + in-memory current versions and reference index
    src/capability.py     CapabilityStatement / SMART configuration
    src/terminology.py    $expand
    src/xmlout.py         JSON -> FHIR XML serialiser
    src/util.py           dates, paths, helpers
    tests/                smoke and conformance scripts to run against a live server

## Tests

    ./serve 8765 &
    python3 tests/smoke.py              # CRUD, transactions, search features (expects an empty store)
    python3 tests/load_examples.py      # loads every US Core example via one transaction
    python3 tests/inferno_like.py       # checks every US Core search parameter against the examples
