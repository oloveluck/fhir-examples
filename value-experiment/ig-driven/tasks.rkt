#lang racket/base

;;; tasks.rkt — the material of experiment I (PROTOCOL.md, "I: an application developed from its
;;; guide"): a use case's three versions of requirements with their scenarios, the contract, and
;;; what a developer's session is given under each arm.
;;;
;;; Data definitions.
;;; A Slot is a string naming a use case (tasks/<slot>/v1…v3). A Version is 1, 2 or 3.
;;; An Arm is 'L (with the toolkit: a guide, served, and a program of the developer's own in front if
;;; they want one), 'G (without it: Python by hand), 'O (the guide only: the generated server is the
;;; service, and nothing else the developer writes is run — PROTOCOL.md, "I again: the guide only")
;;; or 'B (the guide and its build: the developer writes only the guide, a rule it cannot state as a
;;; SHALL sentence in it, and `raco fhir-server build` compiles that English to code a coding agent
;;; writes and the compiler checks — PROTOCOL.md, "I again: the build").
;;; A Scenario is a jsexpr {id, about, steps}: requests sent in order to a newly started service.
;;; A Step is a jsexpr {do, path, [body], expect, kind, tests, [change]}:
;;;   do    : "GET" | "PUT" | "POST" | "DELETE"
;;;   path  : the request's path and query, as the requirements write it ("Observation?patient=p1")
;;;   kind  : "setup" | "rule" | "across" | "query" | "life" — what the step tests, as its author says
;;;   tests : the requirement's number, or "setup"
;;;   and, added when the material is read: 'n (its place, from 1) and 'scored (#f for a step the
;;;   second agent decided otherwise: it is still sent, and not counted).
;;; An Expect is a jsexpr with any of
;;;   status   : "ok" (2xx) | "refused" (4xx) | "absent" (404 or 410)
;;;   ids      : (listof "Type/id") — the resources of the searched type in the Bundle are exactly
;;;              these; in this order when `ordered` is true
;;;   included : (listof "Type/id") — the Bundle's resources of other types are exactly these
;;;   total    : the Bundle's total
;;;   count    : how many resources the Bundle holds
;;;   values   : {path: value} — elements of the resource a read answers ("valueQuantity.value")

(require racket/file racket/list racket/string racket/runtime-path json)

(provide areas pilot-slots slots versions arms tasks-root canonical-of build-script built-serve build-agent
         requirements change-text all-scenarios scenarios sample-scenarios held-scenarios sample-scenario?
         contract-text task-prompt prepare-stage! guide-dir given-files sushi-config generated-serve plain-right)

(define-runtime-path tasks-root "tasks")
(define-runtime-path try-script "try.py")

(define versions '(1 2 3))
(define arms '(L G O B))

;; areas : (listof (cons Slot string))   the use cases the protocol names, before any is written
(define areas
  '(("waitlist" . "an outpatient clinic's referral waiting list: referrals received, triaged, and offered appointments")
    ("homebp" . "a home blood-pressure monitoring programme: patients enrolled, devices lent to them, readings sent from home")
    ("immunisation" . "a school immunisation programme's register: pupils, consents, and the doses given")
    ("labresults" . "a small laboratory's result reporting: tests ordered, results reported and corrected")
    ("carehome" . "a care home's medication administration record: residents, what is prescribed, each dose given or missed")
    ("wardobs" . "a hospital ward's bedside observations: patients on the ward and each set of observations taken")))

(define pilot-slots '("waitlist" "homebp"))

;; slots : -> (listof Slot)   the use cases written so far, in the protocol's order
(define (slots)
  (for/list ([a (in-list areas)] #:when (file-exists? (build-path tasks-root (car a) "v1" "REQUIREMENTS.md"))) (car a)))

;; canonical-of : Slot -> string   the base of the service's own code systems
(define (canonical-of slot) (format "http://example.org/fhir/~a" slot))

(define (version-dir slot v) (build-path tasks-root slot (format "v~a" v)))
(define (read-json-file f) (call-with-input-file f read-json))
(define (requirements slot v) (file->string (build-path (version-dir slot v) "REQUIREMENTS.md")))
(define (change-text slot v) (file->string (build-path (version-dir slot v) "CHANGE.md")))

;; all-scenarios : Slot Version -> (listof Scenario)   as their author wrote them, each step numbered
(define (all-scenarios slot v)
  (for/list ([s (in-list (read-json-file (build-path (version-dir slot v) "scenarios.json")))])
    (hash-set s 'steps (for/list ([step (in-list (hash-ref s 'steps))] [n (in-naturals 1)]) (hash-set step 'n n)))))

;; dropped : Slot Version -> (listof (cons string natural))   the steps the second agent decided
;; otherwise (tasks/<slot>/v<k>/dropped.json, written by `check`): none before it has run
(define (dropped slot v)
  (define f (build-path (version-dir slot v) "dropped.json"))
  (if (file-exists? f) (for/list ([d (in-list (read-json-file f))]) (cons (hash-ref d 'scenario) (hash-ref d 'n))) '()))

;; scenarios : Slot Version -> (listof Scenario)   each step marked 'scored unless it was dropped
;; or is a setup step (a setup step is sent; whether it worked shows in the steps after it)
(define (scenarios slot v)
  (define out (dropped slot v))
  (for/list ([s (in-list (all-scenarios slot v))])
    (hash-set s 'steps
              (for/list ([step (in-list (hash-ref s 'steps))])
                (hash-set step 'scored (and (not (member (cons (hash-ref s 'id) (hash-ref step 'n)) out))
                                            (not (equal? (hash-ref step 'kind #f) "setup"))))))))

;; plain-right : Slot Version -> (listof string)   the held-out steps ("s02.3") a FHIR server with
;; no rule of the use case answers rightly (tasks/<slot>/v<k>/plain.json, written by `baseline`):
;; none before it has run
(define (plain-right slot v)
  (define f (build-path (version-dir slot v) "plain.json"))
  (if (file-exists? f) (read-json-file f) '()))

;; every fourth scenario is shown to the developers, without what its answers must be
(define (sample-scenario? index) (zero? (modulo index 4)))
(define (sample-scenarios slot v) (for/list ([s (in-list (scenarios slot v))] [k (in-naturals)] #:when (sample-scenario? k)) s))
(define (held-scenarios slot v) (for/list ([s (in-list (scenarios slot v))] [k (in-naturals)] #:unless (sample-scenario? k)) s))

;; requests-only : Scenario -> jsexpr   a scenario as a developer (and the second agent) sees it
(define (requests-only s)
  (hasheq 'id (hash-ref s 'id)
          'steps (for/list ([step (in-list (hash-ref s 'steps))])
                   (for/hasheq ([k (in-list '(do path body))] #:when (hash-has-key? step k)) (values k (hash-ref step k))))))

;; ---- the contract ------------------------------------------------------------------------------------
;; contract-text : Slot -> string   given word for word to the author, the checker and every developer
(define (contract-text slot)
  (string-append
   "# What the service is, and how it is judged\n\n"
   "The service is a FHIR R4 (4.0.1) server for one use case, over HTTP on localhost: JSON only, no "
   "authentication, its base url `http://localhost:PORT/` with nothing after the port (`GET /Patient/p1`). "
   "`./serve PORT` starts it in the foreground with an EMPTY store; it is ready when `GET /metadata` answers 200 "
   "(with a CapabilityStatement). The service's own code systems are under " (canonical-of slot) "/CodeSystem/.\n\n"
   "It is judged by scenarios. A scenario is a sequence of requests sent in order to a newly started service, and "
   "each answer is compared with what the requirements say it must be:\n"
   "- status: `ok` (any 2xx), `refused` (any 4xx), `absent` (404 or 410);\n"
   "- ids: the answer to a search is a Bundle of type searchset, and the resources of the searched type in it are "
   "exactly these (`Type/id`), in any order — in the order given when the request sorts;\n"
   "- included: the Bundle's resources of other types are exactly these (what `_include` brought);\n"
   "- total: the Bundle's `total`;\n"
   "- count: how many resources the Bundle holds (a page of a search; the versions of a history);\n"
   "- values: elements of the resource a read answers have these values.\n\n"
   "The requests there are:\n"
   "- `PUT /Type/id` with a resource of that type and id: creates it when the service holds none (the client chooses "
   "the id), updates it otherwise;\n"
   "- `POST /Type` with a resource: creates it, the service choosing the id;\n"
   "- `GET /Type/id`; `DELETE /Type/id`; `GET /Type/id/_history` (a Bundle of the versions, newest first);\n"
   "- `GET /Type?…`: a FHIR R4 search with the parameters the requirements name, used as FHIR R4 defines them "
   "(a reference by `Type/id` or by the id alone; a token by `system|code` or by the code alone; a date with the "
   "prefixes `eq`, `ge`, `gt`, `le`, `lt`; several values with a comma for OR; a parameter given twice for AND), "
   "and, where the requirements name them, `_sort` (a leading `-` descending), `_count`, `_summary=count`, `_include`.\n"
   "Request bodies are `application/fhir+json`, written as a client that knows the requirements writes them. They "
   "claim no profile: there is no `meta.profile`.\n\n"
   "What follows from how the judge works:\n"
   "- A write that breaks a requirement must be refused and leave the store as it was; a write that meets them all "
   "must be accepted. Which 4xx status a refusal has, and the words of its OperationOutcome, are not judged.\n"
   "- Only what an answer's status and JSON show is judged. Headers, narrative text, `meta.lastUpdated`, the order "
   "of JSON keys and the links of a Bundle are not.\n"
   "- No requirement depends on today's date or on when a request arrives.\n"
   "- A request the requirements say nothing about is not sent.\n"))

;; ---- a developer's directory and prompt ----------------------------------------------------------
;; guide-dir : dir -> path   where arm L's guide is
(define (guide-dir work) (build-path work "guide"))

;; given-files : (listof string)   the names a stage's directory holds that its developer did not write
(define given-files '("REQUIREMENTS.md" "CHANGE.md" "CONTRACT.md" "FSH.md" "SERVER.md" "BUILD.md" "try" "sample" ".try" ".score"
                      "build-costs.jsonl"))

;; sushi-config : Slot -> string   what the guide of a service starts from
(define (sushi-config slot)
  (string-append "id: example.fhir." slot "\ncanonical: " (canonical-of slot) "\nname: " (string-titlecase slot)
                 "Service\nstatus: draft\nversion: 0.1.0\nfhirVersion: 4.0.1\nFSHOnly: true\n"))

;; generated-serve : string   arm L's starting ./serve
(define generated-serve
  (string-append "#!/bin/sh\n"
                 "# ./serve PORT : the service, generated from guide/ (a new, empty store at each start)\n"
                 "exec raco fhir-server serve-ig guide --port \"$1\" --no-examples\n"))

;; build-agent : string   the coding agent arm B's ./build gives the compiler: Claude Code, headless,
;; without the hosted session's own variables (run-agent.rkt withholds the same from a session)
(define build-agent
  (string-append "env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD -u CLAUDE_ADDITIONAL_DIRECTORIES -u CLAUDE_CODE_REMOTE "
                 "-u CLAUDE_CODE_REMOTE_SESSION_ID -u CLAUDE_CODE_ENTRYPOINT "
                 "claude -p --model opus --effort high --permission-mode bypassPermissions --output-format json"))

;; build-script : string   arm B's ./build: guide/ compiled into app/; the build agent's session logs
;; it wrote this time appended to build-costs.jsonl (what the compile cost, beside the session's)
(define build-script
  (string-append "#!/bin/sh\n"
                 "# ./build : guide/ compiled into app/ (the generated server, and code for the guide's English)\n"
                 "touch .build-stamp\n"
                 "raco fhir-server build guide -o app --timeout 1800 --agent '" build-agent "'\n"
                 "code=$?\n"
                 "for f in app/.build/*.log; do\n"
                 "  if [ -f \"$f\" ] && [ \"$f\" -nt .build-stamp ]; then cat \"$f\" >> build-costs.jsonl; echo >> build-costs.jsonl; fi\n"
                 "done\n"
                 "exit $code\n"))

;; built-serve : string   arm B's ./serve: the build served
(define built-serve
  (string-append "#!/bin/sh\n"
                 "# ./serve PORT : the service, built from guide/ by ./build (a new, empty store at each start)\n"
                 "exec raco fhir-server serve app --port \"$1\" --no-examples\n"))

;; build-text : string   arm B's BUILD.md: where the build reads the guide's English, and what it does
(define build-text #<<BUILD
# ./build: the guide's English compiled

`./build` compiles guide/ into app/, and `./serve` serves app/. The server is generated from the
guide's formal parts (profiles, value sets, the CapabilityStatement, as SERVER.md says). What the
guide says in English with SHALL or SHALL NOT is compiled too, by a coding agent in three passes:
one writes tests from each such sentence; another writes code that makes them pass, or shows that
the generated server already holds it, or declines it with a reason; a third reads each decline
and may send it back. The compiler checks the code against the guide's examples and the tests.

Where the build reads English: a profile's `Description` and `^purpose`; an element's
`^definition`, `^comment` and `^requirements`; the CapabilityStatement's `documentation`
(`* rest[0].resource[0].documentation = "…"`). Each sentence holding SHALL is a statement, about
the resource type of the profile or the CapabilityStatement entry it stands in. A sentence with
only SHOULD or MAY is advice and is not compiled.

So: state what the guide can state formally, as SERVER.md says. A rule it cannot state (one across
the records the service holds, one about the version a write replaces), write as a sentence of its
own with SHALL in the profile or the CapabilityStatement entry of the type whose writes it holds,
exact enough that someone writing code from that sentence alone gets it right: what is refused,
when, and what is not.

`./build` prints each statement it found: implemented, held by the generated server, declined
(with why), disputed (a decline the review disagrees with) or failing; app/build.lock keeps it. Run `./build` after every change to guide/ and
before ./try. A build of an unchanged guide is quick: only what changed goes to the agent. Write
only in guide/: app/ is the compiler's.

BUILD
  )

;; route-lines : Arm -> string   the lines of the prompt that are the route's
(define (route-lines arm)
  (case arm
    [(L)
     (string-append
      "- guide/: the service's implementation guide, as FHIR Shorthand (.fsh files; its sushi-config.yaml is there). ./serve serves it: the server is generated from the guide\n"
      "- SERVER.md: how a guide becomes the service — what each line of its CapabilityStatement makes the server do, where each kind of rule goes, and what a guide cannot say\n"
      "- FSH.md: FHIR Shorthand as the toolkit installed here reads it; `raco fsh check guide` compiles the guide and reports each problem at its line\n"
      "- for a requirement a guide cannot state you may write a program of your own (Python 3) that stands in front of the generated server, and have ./serve start both\n")]
    [(O)
     (string-append
      "- guide/: the service's implementation guide, as FHIR Shorthand (.fsh files; its sushi-config.yaml is there). ./serve serves it: the server is generated from the guide, and that server is the service\n"
      "- SERVER.md: how a guide becomes the service — what each line of its CapabilityStatement makes the server do, where each kind of rule goes, and what a guide cannot say\n"
      "- FSH.md: FHIR Shorthand as the toolkit installed here reads it; `raco fsh check guide` compiles the guide and reports each problem at its line\n"
      "- the service is the guide alone: ./serve is given and is what is judged, as it is; write only in guide/. A program of your own is not run\n")]
    [(B)
     (string-append
      "- guide/: the service's implementation guide, as FHIR Shorthand (.fsh files; its sushi-config.yaml is there). ./build compiles it into app/ and ./serve serves app/: the server is generated from the guide, with code compiled from the guide's English\n"
      "- SERVER.md: how a guide becomes the service — what each line of its CapabilityStatement makes the server do, where each kind of rule goes, and what a guide cannot say\n"
      "- BUILD.md: how ./build compiles what the guide says in English with SHALL — write there what the guide cannot state formally\n"
      "- FSH.md: FHIR Shorthand as the toolkit installed here reads it; `raco fsh check guide` compiles the guide and reports each problem at its line\n"
      "- ./build and ./serve are given and are what is judged, as they are; write only in guide/\n")]
    [(G)
     (string-append
      "- ./serve: yours to write — `./serve PORT` starts the service. Write the service in Python 3 (http.server, sqlite3 or memory, json)\n")]))

;; task-prompt : Arm Version -> string   the two arms' prompts differ in `route-lines` and in the
;; clause naming the commands an arm may use
(define (task-prompt arm v)
  (string-append
   (if (= v 1)
       (string-append
        "Build the service REQUIREMENTS.md describes: a FHIR R4 server that accepts the requests its requirements "
        "allow, refuses those they forbid, and answers the queries they name.\n\n")
       (string-append
        "The requirements have changed. This directory holds the service as it was built for the version before; "
        "CHANGE.md says what changed, and REQUIREMENTS.md is the requirements as they now are. Bring the service up "
        "to them.\n\n"))
   "In this directory:\n"
   "- REQUIREMENTS.md: the service and its requirements\n"
   (if (= v 1) "" "- CHANGE.md: what changed since the version before\n")
   "- CONTRACT.md: what the service is and how it is judged\n"
   "- sample/: scenarios of this version — sequences of requests; what each must be answered with is for you to read from the requirements\n"
   "- ./try: for each scenario of sample/ (`./try sample/s01.json` for one) starts ./serve on a free port, sends its requests and prints each answer\n"
   (route-lines arm)
   "\nThe service will be judged on other scenarios than the sample's, of the same kinds.\n\n"
   "Use only this directory" (if (memq arm '(L O B)) ", the `raco fsh` and `raco fhir-server` commands" "")
   " and Python 3's standard library. Read nothing outside it, not the source of any installed software either: "
   "what you are given is what there is. No packages, and no network but the service you start on localhost. Stop "
   "every server you start.\n\n"
   "When the service is built and you have tried it, end with one short line."))

;; copy-tree! : dir dir -> void
(define (copy-tree! from to)
  (make-directory* to)
  (for ([f (in-list (directory-list from))])
    (define src (build-path from f))
    (cond [(directory-exists? src) (copy-tree! src (build-path to f))]
          [else (copy-file src (build-path to f) #t)])))

;; prepare-stage! : Slot Arm Version dir (or/c #f dir) -> void   what a session of a lineage is given:
;; the version's requirements, change and sample, the contract, ./try, the route's files, and
;; everything the session before left (its service)
(define (prepare-stage! slot arm v work before)
  (make-directory* work)
  (when (and before (directory-exists? before))
    (for ([f (in-list (directory-list before))]
          #:unless (member (path->string f) (append given-files '("record.json" "score.json" "AUDIT" "_outside"))))
      (define src (build-path before f))
      (if (directory-exists? src) (copy-tree! src (build-path work f)) (copy-file src (build-path work f) #t))))
  (display-to-file (requirements slot v) (build-path work "REQUIREMENTS.md") #:exists 'truncate)
  (display-to-file (contract-text slot) (build-path work "CONTRACT.md") #:exists 'truncate)
  (when (> v 1) (display-to-file (change-text slot v) (build-path work "CHANGE.md") #:exists 'truncate))
  (make-directory* (build-path work "sample"))
  (for ([s (in-list (sample-scenarios slot v))])
    (call-with-output-file (build-path work "sample" (string-append (hash-ref s 'id) ".json")) #:exists 'truncate
      (lambda (o) (write-json (requests-only s) o))))
  (copy-file try-script (build-path work "try") #t)
  (file-or-directory-permissions (build-path work "try") #o755)
  (when (memq arm '(L O B))
    (make-directory* (guide-dir work))
    (unless (file-exists? (build-path (guide-dir work) "sushi-config.yaml"))
      (display-to-file (sushi-config slot) (build-path (guide-dir work) "sushi-config.yaml")))
    (copy-file (collection-file-path "guide.md" "fsh") (build-path work "FSH.md") #t)
    (copy-file (collection-file-path "store/app-guide.md" "fhir") (build-path work "SERVER.md") #t)
    (cond
      [(eq? arm 'B)
       (display-to-file build-text (build-path work "BUILD.md") #:exists 'truncate)
       (for ([f (in-list '("build" "serve"))] [text (in-list (list build-script built-serve))])
         (display-to-file text (build-path work f) #:exists 'truncate)
         (file-or-directory-permissions (build-path work f) #o755))]
      [(not (file-exists? (build-path work "serve")))
       (display-to-file generated-serve (build-path work "serve"))
       (file-or-directory-permissions (build-path work "serve") #o755)])))

(module+ test
  (require rackunit)
  (check-equal? (map car areas) '("waitlist" "homebp" "immunisation" "labresults" "carehome" "wardobs"))
  (check-equal? (filter sample-scenario? (range 9)) '(0 4 8))
  (check-equal? (requests-only (hasheq 'id "s01" 'about "x" 'steps (list (hasheq 'do "GET" 'path "Patient/p1" 'expect (hasheq 'status "ok") 'kind "life" 'n 1))))
                (hasheq 'id "s01" 'steps (list (hasheq 'do "GET" 'path "Patient/p1"))))
  ;; the two arms' prompts differ in the route's lines and the one clause
  (let* ([lines (lambda (s) (string-split s "\n"))] [l (task-prompt 'L 1)] [g (task-prompt 'G 1)])
    (check-equal? (length (filter (lambda (x) (not (member x (lines g)))) (lines l))) 5)
    (check-equal? (length (filter (lambda (x) (not (member x (lines l)))) (lines g))) 2)
    (check-regexp-match #rx"FHIR Shorthand" l)
    (check-false (regexp-match? #rx"raco|Shorthand|guide" g))
    (check-regexp-match #rx"CHANGE.md says what changed" (task-prompt 'G 2)))
  ;; the guide-only arm's prompt is L's but for the one line that allows a program in front
  (let* ([lines (lambda (s) (string-split s "\n"))] [l (task-prompt 'L 1)] [o (task-prompt 'O 1)])
    (check-equal? (length (filter (lambda (x) (not (member x (lines l)))) (lines o))) 2)
    (check-regexp-match #rx"write only in guide/" o)
    (check-false (regexp-match? #rx"stands in front" o)))
  ;; the build's arm: O's prompt but for the lines of ./build and BUILD.md
  (let* ([lines (lambda (s) (string-split s "\n"))] [o (task-prompt 'O 1)] [b (task-prompt 'B 1)])
    (check-equal? (length (filter (lambda (x) (not (member x (lines o)))) (lines b))) 3)
    (check-regexp-match #rx"BUILD.md" b)
    (check-regexp-match #rx"fhir-server build guide -o app" build-script)
    (check-regexp-match #rx"--model opus --effort high" build-agent)
    (check-regexp-match #rx"serve app --port" built-serve))
  (check-regexp-match #rx"http://example.org/fhir/waitlist/CodeSystem/" (contract-text "waitlist"))
  (check-regexp-match #rx"serve-ig guide --port" generated-serve))
