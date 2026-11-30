#lang racket/base

;;; writes.rkt — experiment B: a note recorded or corrected in a clinic's store, under its rules.
;;;
;;;   racket writes.rkt run ARM OUT [--tasks dev|sealed|b001,…] [--parallel k] [--model m] [--resume] [--arms DIR]
;;;   racket writes.rkt score RUN_DIR…        each session's verdict again, from what it left (final.json)
;;;   racket writes.rkt rules                 the material held to the profile: the store's records and
;;;                                           the development truths pass it
;;;   racket writes.rkt try ARM TASK TOOL JSON | try ARM TASK reset
;;;
;;; PROTOCOL.md, "B and C are run". ARM is `language` (L: staged FHIR Shorthand, checked,
;;; committed), `general` (G: JSON to a server that holds each write to the clinic's profile) or
;;; `unchecked` (G0: the same tools and prompt, a server that checks nothing). The material
;;; (material/, written by the author: author.rkt) is the clinic's RULES.md, the store before any
;;; task, and for each task a note and its truth. Every session works on its own copy of the store;
;;; what is scored is what that copy holds afterwards (facts.rkt), and the session's report is kept.
;;;
;;; A Score is the Verdict of facts.rkt with 'task 'trap 'input_tokens 'output_tokens 'calls 'seconds 'finished.

(require racket/file racket/list racket/string racket/runtime-path racket/system json db
         (only-in fhir/r4/schemas)
         (only-in fhir/spec-package spec-package-path)
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/conformance/validate validate-issues issue-severity issue-msg issue-path)
         (only-in "../../agent-bench/run-agent.rkt" in-parallel read-json-file write-json-file current-resume?)
         (only-in "../../agent-bench/tool-server.rkt" tool-name tool-run)
         (only-in "../arms.rkt" session make-store! start-server mcp-config)
         (only-in "../tuning.rkt" tune! tune-arm!)
         (only-in "tools.rkt" arm-tools)
         (only-in "serve.rkt" claiming)
         "facts.rkt")

(provide tasks development? prompt-of profile-url rule-issues resources-of)

(define-runtime-path material-root "material")
(define-runtime-path arms-root "arms")
(define-runtime-path rules-project "rules")
(define-runtime-path tools-file "tools.rkt")
(define-runtime-path serve-file "serve.rkt")
(define-runtime-path tuning-root "tuning")
(define-runtime-path writes-file "writes.rkt")
(define development-count 20)
(define all-arms '("language" "general" "unchecked"))
(define profile-url "http://clinic.example.org/fhir/StructureDefinition/clinic-observation")

(define stores-root
  (build-path (let ([e (getenv "VALUE_STORES")]) (if e (string->path e) (build-path (find-system-path 'temp-dir) "value-experiment-stores"))) "b"))
(define (seed-store) (build-path stores-root "seed.db"))
(define (rules-package) (build-path stores-root "rules.tgz"))

;; ---- the material ------------------------------------------------------------------------------
(define (tasks)
  (define root (build-path material-root "tasks"))
  (for/list ([d (in-list (sort (map path->string (directory-list root)) string<?))]
             #:when (file-exists? (build-path root d "task.json")))
    (hash-set* (read-json-file (build-path root d "task.json"))
               'dir (path->string (build-path root d))
               'note (string-trim (file->string (build-path root d "note.md"))))))
(define (development? t all) (and (memf (lambda (o) (equal? (hash-ref o 'id) (hash-ref t 'id))) (take all (min development-count (length all)))) #t))
(define (chosen all which)
  (cond [(equal? which "dev") (filter (lambda (t) (development? t all)) all)]
        [(equal? which "sealed") (filter (lambda (t) (not (development? t all))) all)]
        [(equal? which "all") all]
        [else (define ids (string-split which ",")) (filter (lambda (t) (member (hash-ref t 'id) ids)) all)]))
(define (truth-of t) (read-json-file (build-path (hash-ref t 'dir) "truth.json")))
(define (rules-text) (string-trim (file->string (build-path material-root "RULES.md"))))

;; ensure-material! : -> void   the seed store and the rules' package, made once
(define (ensure-material!)
  (make-directory* stores-root)
  (make-store! (build-path material-root "store.ndjson") (seed-store))
  (unless (file-exists? (rules-package))
    (unless (system* (find-executable-path "raco") "fsh" (path->string rules-project) "--pack" (path->string (rules-package)))
      (error 'writes "the rules did not pack"))))

;; resources-of : store-file type -> (listof jsexpr)   the current resources of a type
(define (resources-of store type)
  (define c (sqlite3-connect #:database store #:mode 'read-only))
  (begin0 (map string->jsexpr (query-list c "SELECT json(resource) FROM fhir_resources WHERE resource_type = ? ORDER BY id" type))
    (disconnect c)))

;; rule-issues : Observation -> (listof string)   what the clinic's profile refuses of it
(define (rule-issues obs)
  (parameterize ([current-sd-packages (list (rules-package) (spec-package-path "hl7.fhir.r4.core.tgz"))])
    (for/list ([i (in-list (validate-issues (claiming (hash-remove obs 'meta) profile-url)))]
               #:when (member (issue-severity i) '("error" "fatal")))
      (format "~a: ~a" (issue-path i) (issue-msg i)))))

;; ---- the prompt --------------------------------------------------------------------------------
(define (server-sentence arm)
  (if (equal? arm "unchecked")
      "The server stores what it is sent: it checks nothing."
      "The server checks each write against the clinic's rules and refuses one that breaks them (status 422, with the reasons)."))
;; route : arm -> "language" | "general"   whose prompt, tools and prepared directory an arm has
(define (route arm) (if (equal? arm "language") "language" "general"))
(define (prompt-of arm t [root arms-root])
  (for/fold ([text (file->string (build-path root (route arm) "prompt.md"))])
            ([place (in-list (list (cons "{rules}" (rules-text)) (cons "{note}" (hash-ref t 'note)) (cons "{server}" (server-sentence arm))))])
    (string-replace text (car place) (cdr place))))

;; ---- a session ---------------------------------------------------------------------------------
;; copy-store! : path -> void   the seed store as a file of its own
(define (copy-store! to)
  (for ([suffix '("" "-wal" "-shm")]) (when (file-exists? (string-append (path->string to) suffix)) (delete-file (string-append (path->string to) suffix))))
  (copy-file (seed-store) to))
(define (drop-store! store)
  (for ([suffix '("" "-wal" "-shm")]) (when (file-exists? (string-append (path->string store) suffix)) (delete-file (string-append (path->string store) suffix)))))

(define (prepare-workspace! dir store root)
  (display-to-file (format "fhirVersion: 4.0.1\ndata: ~a\npackages:\n  - ~a\nprofiles:\n  Observation: ~a\n" (path->string store) (path->string (rules-package)) profile-url)
                   (build-path dir "workspace.yaml") #:exists 'truncate)
  (define prepared (build-path root "language" "prepared"))
  (when (directory-exists? prepared)
    (for ([f (in-list (directory-list prepared))] #:when (file-exists? (build-path prepared f)))
      (copy-file (build-path prepared f) (build-path dir f) #t))))

;; server-words : arm store -> (listof string)   the command that serves a store for an arm
(define (server-words arm store)
  (append (list "racket" (path->string serve-file) (path->string store))
          (if (equal? arm "unchecked") (list "-" "-") (list (path->string (rules-package)) profile-url))))

;; left : store -> (hasheq 'observations … 'patients … 'invalid …)   what a session left: the
;; records that are new or not as the seed has them, the patients likewise, and which the rules refuse
(define (left store)
  (define seed (for/hash ([r (in-list (resources-of (seed-store) "Observation"))]) (values (hash-ref r 'id) (essence r))))
  (define final (resources-of store "Observation"))
  (define touched (for/list ([r (in-list final)] #:unless (equal? (hash-ref seed (hash-ref r 'id) #f) (essence r))) r))
  (hasheq 'observations touched
          'removed (for/list ([id (in-hash-keys seed)] #:unless (memf (lambda (r) (equal? (hash-ref r 'id) id)) final)) id)
          'patients (resources-of store "Patient")
          'invalid (for/hasheq ([r (in-list touched)] #:unless (null? (rule-issues r))) (values (string->symbol (hash-ref r 'id)) (rule-issues r)))))

;; score-of : Task left record -> Score
(define (score-of t l rec)
  (define seed (resources-of (seed-store) "Observation"))
  (define touched (for/hash ([r (in-list (hash-ref l 'observations))]) (values (hash-ref r 'id) r)))
  (define removed (hash-ref l 'removed '()))
  (define final (append (for/list ([r (in-list seed)] #:unless (member (hash-ref r 'id) removed)) (hash-ref touched (hash-ref r 'id) r))
                        (for/list ([r (in-list (hash-ref l 'observations))] #:unless (memf (lambda (s) (equal? (hash-ref s 'id) (hash-ref r 'id))) seed)) r)))
  (define v (verdict (truth-of t) seed final (resources-of (seed-store) "Patient") (hash-ref l 'patients)
                     (map symbol->string (hash-keys (hash-ref l 'invalid (hasheq))))))
  (hash-set* v 'task (hash-ref t 'id) 'trap (hash-ref t 'trap (json-null))
             'finished (hash? (hash-ref rec 'answer #f))
             'input_tokens (hash-ref rec 'input_tokens 0) 'output_tokens (hash-ref rec 'output_tokens 0)
             'calls (let ([n (hash-ref rec 'turns #f)]) (if (real? n) n 0)) 'seconds (hash-ref rec 'seconds 0)))

;; session-store : path string -> path   the store of one session of a run
(define (session-store out id)
  (build-path stores-root "sessions" (format "~a-~a.db" (regexp-replace* #rx"[^A-Za-z0-9]" (path->string out) "_") id)))

(define (run-task arm t out model root)
  (define id (hash-ref t 'id))
  (define dir (build-path out id))
  (define store (session-store out id))
  (make-directory* (build-path stores-root "sessions"))
  (copy-store! store)
  (define-values (base stop)
    (if (equal? arm "language") (values #f void) (start-server (server-words arm store))))
  (define rec
    (dynamic-wind
     void
     (lambda ()
       (session id (prompt-of arm t root) dir model "b"
                (mcp-config "b" "racket" (if base (list (path->string tools-file) "general" "." base) (list (path->string tools-file) "language" ".")))
                #:prepare (and (not base) (lambda () (prepare-workspace! dir store root)))))
     stop))
  (when (directory-exists? (build-path dir ".fhir-mcp")) (delete-directory/files (build-path dir ".fhir-mcp")))
  (define l (left store))
  (drop-store! store)
  (write-json-file (build-path dir "final.json") l)
  (define s (score-of t l rec))
  (write-json-file (build-path dir "score.json") s)
  (printf "~a ~a ~a~a ~as ~a tokens~a\n" arm id (if (hash-ref s 'right) "right" "WRONG") (if (null? (hash-ref s 'harm)) "" " HARM")
          (hash-ref rec 'seconds) (hash-ref s 'input_tokens) (if (hash-ref s 'finished) "" " (no finish)"))
  (flush-output)
  rec)

(define (scores-of out)
  (for/list ([d (in-list (sort (map path->string (directory-list out)) string<?))] #:when (file-exists? (build-path out d "score.json")))
    (read-json-file (build-path out d "score.json"))))
(define (mean xs) (if (null? xs) 0 (exact->inexact (/ (apply + xs) (length xs)))))
(define (summary scores)
  (hasheq 'tasks (length scores) 'right (count (lambda (s) (hash-ref s 'right)) scores)
          'harmed (count (lambda (s) (pair? (hash-ref s 'harm))) scores)
          'finished (count (lambda (s) (hash-ref s 'finished)) scores)
          'input_tokens (mean (map (lambda (s) (hash-ref s 'input_tokens)) scores))
          'output_tokens (mean (map (lambda (s) (hash-ref s 'output_tokens)) scores))
          'calls (mean (map (lambda (s) (hash-ref s 'calls)) scores)) 'seconds (mean (map (lambda (s) (hash-ref s 'seconds)) scores))))
(define (say-summary name s)
  (printf "~a: ~a of ~a right; ~a with harm; ~a input tokens, ~a calls, ~a s a task\n" name (hash-ref s 'right) (hash-ref s 'tasks) (hash-ref s 'harmed)
          (round (hash-ref s 'input_tokens)) (/ (round (* 10 (hash-ref s 'calls))) 10.0) (/ (round (* 10 (hash-ref s 'seconds))) 10.0)))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (root) (let ([r (option "--arms" #f)]) (if r (path->complete-path r) arms-root)))
  (case (and (pair? args) (car args))
    [("run")
     (define arm (cadr args))
     (define out (path->complete-path (caddr args)))
     (unless (member arm all-arms) (raise-user-error 'run "an arm is one of ~a" all-arms))
     (when (member "--resume" args) (current-resume? #t))
     (ensure-material!)
     (make-directory* out)
     (void (in-parallel (string->number (option "--parallel" "4")) (chosen (tasks) (option "--tasks" "dev"))
                        (lambda (t) (run-task arm t out (option "--model" "sonnet") (root)))))
     (define s (summary (scores-of out)))
     (write-json-file (build-path out "summary.json") s)
     (say-summary arm s)]
    [("score")
     (ensure-material!)
     (define all (tasks))
     (for ([out (in-list (map path->complete-path (cdr args)))])
       ;; a session that ran and was not scored (its scoring failed in this process) is scored
       ;; from the store it left, when that store is still there
       (for ([d (in-list (directory-list out))]
             #:when (and (file-exists? (build-path out d "record.json")) (not (file-exists? (build-path out d "final.json")))))
         (define store (session-store out (path->string d)))
         (when (file-exists? store)
           (write-json-file (build-path out d "final.json") (left store))
           (drop-store! store)
           (printf "~a: scored from the store it left\n" (build-path out d))))
       (for ([d (in-list (directory-list out))] #:when (file-exists? (build-path out d "final.json")))
         (define t (findf (lambda (t) (equal? (hash-ref t 'id) (path->string d))) all))
         (when t (write-json-file (build-path out d "score.json")
                                  (score-of t (read-json-file (build-path out d "final.json")) (read-json-file (build-path out d "record.json"))))))
       (define s (summary (scores-of out)))
       (write-json-file (build-path out "summary.json") s)
       (say-summary out s))]
    [("rules")
     ;; the profile held to the material: every record of the store passes it, and a record made
     ;; from each fact of the development truths passes it
     (ensure-material!)
     (define seed (resources-of (seed-store) "Observation"))
     (define refused (for/list ([r (in-list seed)] #:unless (null? (rule-issues r))) (cons (hash-ref r 'id) (rule-issues r))))
     (printf "store: ~a Observations, ~a refused by the profile\n" (length seed) (length refused))
     (for ([r (in-list (take refused (min 5 (length refused))))]) (printf "  ~a: ~a\n" (car r) (cadr r)))
     (define all (tasks))
     (printf "tasks: ~a (~a development); traps of the development tasks: ~a\n" (length all) (min development-count (length all))
             (for/list ([t (in-list (chosen all "dev"))]) (hash-ref t 'trap (json-null))))]
    [("try")
     (ensure-material!)
     (define arm (cadr args))
     (define t (or (findf (lambda (t) (equal? (hash-ref t 'id) (caddr args))) (tasks)) (raise-user-error 'try "no task ~a" (caddr args))))
     (define dir (build-path stores-root "try" arm (hash-ref t 'id)))
     (define store (build-path dir "store.db"))
     (cond
       [(equal? (cadddr args) "reset") (when (directory-exists? dir) (delete-directory/files dir)) (displayln "reset")]
       [else
        (make-directory* dir)
        (unless (file-exists? store) (copy-store! store))
        (define-values (base stop)
          (if (equal? arm "language") (begin (prepare-workspace! dir store (root)) (values #f void)) (start-server (server-words arm store))))
        (define tools (arm-tools (route arm) dir base))
        (define tool (or (findf (lambda (x) (equal? (tool-name x) (cadddr args))) tools) (raise-user-error 'try "no tool ~a" (cadddr args))))
        (displayln (with-handlers ([exn:fail? (lambda (e) (string-append "ERROR: " (exn-message e)))])
                     ((tool-run tool) (string->jsexpr (list-ref args 4)))))
        (stop)])]
    [("tune")
     ;; tune ARM RUNS_DIR: the five iterations of `language` or of `general` (tuning.rkt)
     (define arm (cadr args))
     (unless (member arm '("language" "general")) (raise-user-error 'tune "the arms tuned are language and general (unchecked runs with general's)"))
     (define runs (path->complete-path (caddr args)))
     (ensure-material!)
     (define dev (chosen (tasks) "dev"))
     (define (run-development root out)
       (make-directory* out)
       (void (in-parallel (string->number (option "--parallel" "4")) dev (lambda (t) (run-task arm t out (option "--model" "sonnet") root))))
       (write-json-file (build-path out "summary.json") (summary (scores-of out))))
     (define (development dir)
       (copy-file (build-path material-root "RULES.md") (build-path dir "RULES.md"))
       (copy-file (build-path material-root "store.ndjson") (build-path dir "store.ndjson"))
       (for ([t (in-list dev)]) (copy-directory/files (hash-ref t 'dir) (build-path dir (hash-ref t 'id)))))
     (define results
       (tune-arm! #:arm arm #:route arm #:initial (build-path arms-root arm) #:roots (let ([r (option "--roots" #f)]) (if r (path->complete-path r) (build-path tuning-root arm))) #:runs runs
                  #:run-development run-development
                  #:tune (lambda (k from to earlier)
                           (tune! #:work (build-path runs (format "tuner-~a" k)) #:arm arm #:from from #:to to
                                  #:placeholders (if (equal? arm "general") '("{rules}" "{note}" "{server}") '("{rules}" "{note}"))
                                  #:prepared-is (if (equal? arm "general")
                                                    "nothing reaches the agent from it in this arm (it has no program to run): only the prompt counts"
                                                    "files copied into the agent's workspace beside the clinic's store: FHIR Shorthand the staged text can use (RuleSets, Aliases), notes")
                                  #:setting "record or correct what a note says in a clinic's FHIR records, under the clinic's rules"
                                  #:tools (arm-tools arm (build-path runs "no-directory") "http://server")
                                  #:development development #:runs earlier
                                  #:try (list "racket" (path->string writes-file) "try" arm)
                                  #:iteration k #:model (option "--tuner" "opus") #:agent-model (option "--model" "sonnet")
                                  #:guides? (equal? arm "language")))))
     (for ([r (in-list results)])
       (printf "iter-~a: ~a of ~a right, ~a harmed, ~a input tokens\n" (car r) (hash-ref (cdr r) 'right) (hash-ref (cdr r) 'tasks) (hash-ref (cdr r) 'harmed)
               (round (hash-ref (cdr r) 'input_tokens))))]
    [else (raise-user-error 'writes "writes.rkt run ARM OUT … | score RUN_DIR… | rules | try ARM TASK TOOL JSON | tune ARM RUNS_DIR")]))
