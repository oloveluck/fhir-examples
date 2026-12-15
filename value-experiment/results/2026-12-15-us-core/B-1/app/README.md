# A FHIR server built from its implementation guide

`raco fhir-server build <guide> -o <this directory>` compiled the guide's profiles, operations,
terminology and server statement to a server, and gave the statements the guide makes in English,
which those parts do not enforce, to a coding agent, all of them together (more sessions only for
a very large guide), in three passes, each a session of its own: a test pass writes tests from the
statements; a code pass writes code that makes them pass, or declines a statement; a review pass
reads each decline. This directory is what they wrote and what the compiler checked; `raco fhir-server serve
<this directory>` serves the guide with it. `build.lock` says, for each statement, the code that
implements it.

## Rules: `rules/`

A rule is asked of every create and update of one resource type. It is given the record being
written (FHIR JSON), the version the server held (none on a create) and the server's records as
they would stand with the write made. It answers: accept, refuse (with a message), or undecided.
A file names the statements it implements by their ids (`build.lock`, or the prompt the agent was
given); one file may implement several. A Racket rule that refuses with a statement's own words is
reported with that statement's id, otherwise with every id the file implements.

Racket (`rules/<name>.rkt`):

```racket
#lang racket/base
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Patient")
(define satisfies '("s1a2b3c4d"))
;; check : target previous records -> #t | #f | message | 'undecided
(define (check target previous records)
  (or (hash-has-key? target 'birthDate) "A patient SHALL have a birth date."))
```

`records` reads the server's records: `records-all`, `records-read`, `records-of-patient`
(fhir/store/rule-kit).

CQL (`rules/<Type>Rules.cql`), where a rule reads as CQL: a Library with parameters `target` and
`previous` of that type and a define named by each statement id it implements; true accepts,
false refuses, null decides nothing. A define in `context Patient` reads the written record's
patient's records (with the write made); one after `context Unfiltered` reads every record.

```cql
library EncounterRules version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'

parameter "target" Encounter
parameter "previous" Encounter

context Patient

define "s5e6f7a8b":
  target.status != 'in-progress'
    or not exists ([Encounter] E
                    where E.id != target.id and E.status = 'in-progress')
```

## Operations: `operations/`

An operation the guide defines with no logic is answered by code. Racket provides `operation`
(its code, without `$`), `satisfies` and `run`: `(run inputs subject records)` is given the `in`
parameters (a hash of name to a list of values) and the resource it is called on (or #f), and
answers a hash of its `out` parameters. CQL:
`operations/<Code>Operation.cql`, a define for each `out` parameter: it implements the
operation's statement.

## Tests: `tests/*.json`

A test, or a list of them, each naming its `statement`. `previous` and `data` may be left out.

- A write: `{"statement": id, "write": resource, "previous": resource, "data": [resource...],
  "expect": "accept" | "refuse"}`.
- An operation: `{"statement": id, "operation": code, "inputs": {name: [value...]}, "subject":
  resource, "data": [resource...], "expect": {name: value}}`.
- A request, answered by the whole server over HTTP (the generated server with this directory's
  code): `{"statement": id, "data": [resource...], "request": {"method": "GET", "url":
  "Observation?patient=Patient/a&code=1234-5", "body": resource}, "expect": {"status": 200,
  "ids": ["Observation/o1"], "total": 1}}`. The data is stored first (each needs an `id`; the
  server must accept it) and removed after. `expect` may hold any of the three: `ids` are the
  resources of the answer (a search's entries, or the resource itself); with no `status`, any 2xx.

Each rule needs a write test it refuses whose record the generated server alone accepts: that is
what shows the rule adds something. A record the server refuses already (its profiles, an
invariant) shows nothing about the rule, and the check fails it.

A statement the generated server already holds is shown by tests with no code: a write test that
expects `refuse` and that the server refuses, a request test it answers as expected. Search
behaviour ("the server SHALL support …") is shown this way. When the server does not do what such
a request test expects, the statement is reported `unmet`: a gap of the generated server, not of
this directory.

The test pass's files are listed in `build.lock` (`tests`). During a build the code pass may add
tests in files of its own but not change those: a change is put back. A code pass that thinks one
is wrong says why in `disputes.json`, `{"tests/<file>.json": "why"}`, and the test pass is given it
the next round: it corrects the test or keeps it.

## Declined: `declined.json`

`{"<statement id>": "why this server does not enforce it"}`: something no write or request shows.
Do not decline a statement because the generated server holds it: show it with a test.

Each decline is reviewed: `reviewed.json` keeps, for each, the reason reviewed and the verdict,
`agree` or `disagree: why`. A disagreement goes back to the code pass; one that stands is said, as
`disputed`, a warning. A new reason is reviewed again.

The compiler sets aside, itself, what no server code is for: SHOULD and MAY (advice a write may
break) and requirements of clients alone. Those are not given to you.

## What the compiler checks

Each file loads; no rule refuses or raises on one of the guide's own examples (in
`.build/guide/example/`); each test answers as it expects; each rule has a test it refuses that
the generated server accepts; each statement is implemented by some file, held by tests, or
declined. The guide's resources are in `.build/guide/`. `raco fhir-server build <guide>
-o <this directory>` without `--agent` runs the check alone and calls no agent (`build.lock`
names the guide); it exits 1 when something fails.
