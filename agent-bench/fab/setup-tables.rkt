#lang racket/base

;;; setup-tables.rkt — one agent, given FHIR-AgentBench's relational schema and the FHIR store,
;;; defines the schema's tables in a workspace.
;;;
;;;   racket -l- fhir-examples/agent-bench/fab/setup-tables [--model M] [--timeout SECONDS] [--max-turns N] OUT_DIR
;;;   racket -l- fhir-examples/agent-bench/fab/setup-tables --amend FROM_WORKSPACE "<what to change>" OUT_DIR
;;;       a second agent, in a copy of a workspace the first one wrote, makes one stated change
;;;       and holds the tables to the same queries
;;;
;;; The benchmark's answers are SQL over MIMIC-IV's tables (schema.md); its agents get the same data
;;; as FHIR. This stage is the step between: an agent that has the schema and the workspace's guides
;;; writes ViewDefinitions (`*.view.json`) and tables over them (`*.sql`: `CREATE VIEW`s) until the benchmark's own
;;; train-split queries, asked of the workspace unchanged, give the benchmark's answers
;;; (check-tables.rkt, which it runs as `./check`). What it wrote is OUT_DIR/workspace; record.json
;;; there has what the session cost and every command it ran.
;;;
;;; The question agents (run.rkt, arm `tables`) then answer over a copy of that workspace.
;;;
;;;   FAB_STORE: the store (a fhir-server SQLite file of MIMIC-IV on FHIR)
;;;   FAB_REPO:  a checkout of github.com/glee4810/FHIR-AgentBench
;;;   FAB_REFERENCE (optional): the relational database itself (the benchmark's create_db.py over
;;;       the MIMIC-IV demo's CSV files). With it the agent also has `./check-rows`
;;;       (check-rows.rkt): each table compared with the database row for row.
;;; An amending agent also has `./check-ids` (check-ids.rkt): the resources its tables put behind
;;; each train answer against the benchmark's.

(require racket/cmdline racket/file racket/string racket/runtime-path json
         "../run-agent.rkt")

(define-runtime-path schema-file "schema.md")

(define task #<<EOF
You are setting up a FHIR workspace so that a relational schema can be queried directly.

The data is a hospital dataset held as FHIR R4 resources in this directory's workspace (a store of about 930,000 resources: Patient, Encounter, Observation, Condition, Procedure, Medication, MedicationRequest, Specimen, Location and more). Other people compute against the relational schema below. Your job: define every table of that schema over the FHIR data, as files in this directory, so that a query written for the schema runs as it stands.

How: read `raco fhir guide tables` first (the two kinds of file, the steps, what goes wrong), then `raco fhir guide sql-on-fhir` for ViewDefinitions and `raco fhir guide data` for looking at the store. Every `raco fhir-mcp call …` runs in this directory.

How you know a table is right: `./check` asks this workspace queries that were written for the schema and compares each answer with the known one.
  ./check --table labevents --show 5     the queries whose main table is labevents; the first 5 failures of each kind, with the query, the expected answer and yours
  ./check --limit 300                    the first 300 queries of every table
  ./check                                all of them (several minutes)
Work one table at a time, smallest first (patients, admissions, icustays, transfers, then the others). A query usually reads several tables: `admissions` is in nearly all of them.

Time: a view over a few thousand resources is computed in seconds. A view over the Observations (more than 800,000) takes about three minutes the first time it is used and each time its text changes, so decide its columns before you run it, and keep renames, casts and joins in the `.sql` files, which cost nothing to change. Give such a command a timeout of 10 minutes.

Stop when every table is defined and the failures that remain are ones the FHIR data cannot answer (say which, and why). Do not change `check` or look for the queries' answers anywhere but in what `./check` prints.

When done, write {answer_file}: {"tables": ["<each table you defined>"], "passing": "<n>/<m> as the last full ./check printed", "unresolved": [{"table": "…", "what": "…", "why": "…"}]}. Then end with one short line.

## The schema

{schema}
EOF
  )

;; what an agent is told of `./check-rows`, when the relational database is at hand
(define rows-note
  (string-append
   "`./check-rows` compares each table, row for row, with the relational database the schema describes (`./check-rows --table admissions --show 20` for one table; all of them take about a minute): the rows only the database has, the rows only your table has, and for each column how many of the database's values your table lacks, which says which column to look at. It reads only the schema's columns.\n\n"))

;; what an agent is told of `./check-ids`
(define ids-note
  (string-append
   "`./check-ids` asks, for each of those queries, which resources stand behind its answer: the rows of the query's main table that meet its conditions, and of each row the columns named `fhir_id` or ending in `_fhir_id` (`Type/id`; one to a cell, or several separated by spaces). It compares them with the resources the schema's keepers put behind the same answer and prints, by table, how many agree and, for the first that differ, a resource only they name and an id only your rows name (`./check-ids --table prescriptions --show 5`; all of them take about four minutes).\n\n"))

;; the task of an agent that changes tables already defined
(define amend-task #<<END
This directory is a FHIR workspace in which the tables of a relational schema are already defined over a hospital's FHIR data: ViewDefinitions (`*.view.json`, each one resource type flattened) and tables defined over them (`*.sql`, each table a `CREATE VIEW name AS SELECT …`). `raco fhir guide tables` explains the two kinds of file. Every `raco fhir-mcp call …` runs in this directory.

Make this change: {change}

`./check` asks the workspace queries written for the schema and compares each answer with the known one (`./check --table labevents --show 5` for one table's queries; `./check` for all, a few minutes). Before your change {passing} of them pass; after it the same ones must.

{rows}{ids}Time: a `.sql` file costs nothing to change. A view over the Observations (more than 800,000) takes about three minutes to compute again when its text changes, so change such a view only if you must, and give such a command a timeout of 10 minutes.

When done, write {answer_file}: {"changed": ["<each file you changed>"], "passing": "<n>/<m> as the last full ./check printed", "notes": "<anything a user of the tables should know>"}. Then end with one short line.

## The schema

{schema}
END
  )

(module+ main
  (define model "sonnet")
  (define timeout 14400)
  (define max-turns 400)
  (define amend #f)                                   ; (cons from-workspace change) | #f
  (define out
    (command-line
     #:program "setup-tables"
     #:once-each
     [("--model") m "model (default sonnet)" (set! model m)]
     [("--timeout") s "seconds the agent may take (default 14400)" (set! timeout (string->number s))]
     [("--max-turns") n "turns the agent may take (default 400)" (set! max-turns (string->number n))]
     [("--amend") from change "start from the workspace FROM and make one stated change" (set! amend (cons from change))]
     #:args (out-dir) out-dir))
  (define store (or (getenv "FAB_STORE") (raise-user-error 'setup-tables "FAB_STORE names the store")))
  (define repo (or (getenv "FAB_REPO") (raise-user-error 'setup-tables "FAB_REPO names a checkout of FHIR-AgentBench")))
  (define reference (getenv "FAB_REFERENCE"))
  (define work (build-path (path->complete-path out) "workspace"))
  (define schema (string-trim (regexp-replace #px"\n`check-tables.rkt`[^\n]*\n?$" (file->string schema-file) "")))
  ;; prepare : -> void   the workspace over the store, and `./check`: the benchmark's train-split
  ;; queries asked of this directory
  (define (prepare)
    ;; amending: the first agent's files, and the rows it had computed (kept by their place in the
    ;; workspace, so the copy reads them)
    (when amend
      (define from (path->complete-path (car amend)))
      (for ([f (in-list (directory-list from))] #:when (regexp-match? #rx"[.](view[.]json|sql)$" (path->string f)))
        (copy-file (build-path from f) (build-path work f) #t))
      (make-directory* (build-path work ".fhir-mcp"))
      (copy-file (build-path from ".fhir-mcp" "views.db") (build-path work ".fhir-mcp" "views.db") #t))
    (display-to-file (format "fhirVersion: 4.0.1\ndata: ~a\n" (path->complete-path store)) (build-path work "workspace.yaml") #:exists 'truncate)
    (define check (build-path work "check"))
    (display-to-file
     (format "#!/bin/sh\n# the schema's own queries (the benchmark's train split) asked of this workspace\nFAB_REPO='~a' exec racket -l- fhir-examples/agent-bench/fab/check-tables --split train \"$@\" \"$(dirname \"$0\")\"\n"
             (path->complete-path repo))
     check)
    (file-or-directory-permissions check #o755)
    (define ids (build-path work "check-ids"))
    (display-to-file
     (format "#!/bin/sh\n# the resources behind each answer (the benchmark's train split) asked of this workspace\nFAB_REPO='~a' exec racket -l- fhir-examples/agent-bench/fab/check-ids --split train \"$@\" \"$(dirname \"$0\")\"\n"
             (path->complete-path repo))
     ids #:exists 'truncate)
    (file-or-directory-permissions ids #o755)
    (when reference
      (define rows (build-path work "check-rows"))
      (display-to-file
       (format "#!/bin/sh\n# each table of the schema compared, row for row, with the relational database itself\nexec racket -l- fhir-examples/agent-bench/fab/check-rows \"$@\" '~a' \"$(dirname \"$0\")\"\n"
               (path->complete-path reference))
       rows #:exists 'truncate)
      (file-or-directory-permissions rows #o755)))
  (define rec
    (run-item "workspace"
              (lambda (dir)
                (define passing
                  (and amend
                       (let ([a (with-handlers ([exn:fail? (lambda (_) (hasheq))])
                                  (call-with-input-file (build-path (car amend) "answer.json") read-json))])
                         (hash-ref a 'passing "most"))))
                (for/fold ([t (if amend amend-task task)])
                          ([kv (list (cons "{schema}" schema)
                                     (cons "{answer_file}" (path->string (build-path dir "answer.json")))
                                     (cons "{change}" (if amend (cdr amend) ""))
                                     (cons "{passing}" (or passing ""))
                                     (cons "{rows}" (if reference rows-note ""))
                                     (cons "{ids}" ids-note))])
                  (string-replace t (car kv) (cdr kv))))
              work model
              (append '("Bash(raco fhir-mcp:*)" "Bash(raco fhir guide:*)" "Bash(./check:*)" "Bash(./check-ids:*)")
                      (if reference '("Bash(./check-rows:*)") '())
                      '("Bash(python3:*)" "Bash(jq:*)" "Read" "Write" "Edit"))
              #:prepare prepare #:timeout timeout #:max-turns max-turns
              ;; a first query over a view of the Observations takes minutes
              #:env '(("BASH_DEFAULT_TIMEOUT_MS" . "900000") ("BASH_MAX_TIMEOUT_MS" . "1800000"))))
  (printf "~a  ~a s, ~a turns, $~a\n" (if (hash? (hash-ref rec 'answer)) (jsexpr->string (hash-ref rec 'answer)) (hash-ref rec 'error))
          (hash-ref rec 'seconds) (hash-ref rec 'turns) (hash-ref rec 'cost_usd)))
