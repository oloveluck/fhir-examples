#lang racket/base

;;; arms.rkt — experiment U's arms that take a session (PROTOCOL.md, "U: US Core 8.0.0 served, judged
;;; by Inferno").
;;;
;;;   racket arms.rkt B OUT I     the I-th build: `raco fhir-server build` of US Core 8.0.0 into OUT/B-I/app
;;;   racket arms.rkt G OUT I     the I-th developer session: a US Core server by hand in Python, in OUT/G-I
;;;   racket arms.rkt serve DIR PORT
;;;                               the arm's server in DIR on PORT, in the foreground (a store of its own)
;;;
;;; Data definitions
;;;   An Arm is 'B or 'G. A run's directory OUT/<arm>-<i> holds what the arm left and record.json
;;;   (a G session's record, as agent-bench/run-agent.rkt writes one; a B run's seconds and status,
;;;   with the build's own agent sessions in app/.build/*.log).

(require racket/list racket/string racket/file racket/system racket/port json
         (only-in "../../agent-bench/run-agent.rkt" run-item audit write-json-file))

;; the guide, as the generated server reads it (fhir-spec's copy; its dependencies are fetched)
(define guide
  (let ([d (collection-file-path "hl7.fhir.us.core-8.0.0.tgz" "fhir-spec")]) (path->string d)))

;; build-agent : string   the build's agent (as experiment I's arm B: the session's own variables withheld)
(define build-agent
  (string-append "env -u CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD -u CLAUDE_ADDITIONAL_DIRECTORIES -u CLAUDE_CODE_REMOTE "
                 "-u CLAUDE_CODE_REMOTE_SESSION_ID -u CLAUDE_CODE_ENTRYPOINT "
                 "claude -p --model opus --effort high --permission-mode bypassPermissions --output-format json"))

;; run-build! : path -> void   arm B: the guide built into DIR/app; the build's console in DIR/build.txt
(define (run-build! dir)
  (make-directory* dir)
  (define start (current-inexact-milliseconds))
  (define status
    (parameterize ([current-directory dir])
      (system/exit-code
       (format "raco fhir-server build ~a -o app --timeout 3600 --rounds 3 --agent '~a' > build.txt 2>&1"
               guide build-agent))))
  (write-json-file (build-path dir "record.json")
                   (hasheq 'arm "B" 'status status
                           'seconds (/ (round (/ (- (current-inexact-milliseconds) start) 100)) 10.0))))

;; the developer's prompt (arm G). It names the guide, the statement to implement and the contract,
;; and nothing about how the server will be judged.
(define g-prompt #<<PROMPT
Build a FHIR R4 server that implements the US Core 8.0.0 implementation guide's server
CapabilityStatement (us-core/package/CapabilityStatement-us-core-server.json). The guide's package
is unpacked in us-core/ (its profiles, search parameters, value sets, examples and operation
definitions are in us-core/package/).

Write it in Python 3, with the standard library and sqlite3 only: nothing can be installed.

The contract:
- `./serve PORT` starts the server on localhost:PORT in the foreground, with an empty store.
- It speaks FHIR R4 JSON. `GET /metadata` answers the server's CapabilityStatement.
- Data is loaded by a transaction or batch Bundle POSTed to `/` (entries are PUTs and POSTs; fullUrls
  may be urn:uuid, and references to them must be resolved as FHIR's transaction rules say).
- Every request carries `Authorization: Bearer <token>`; accept any token.
- Clients then read and search the data as the CapabilityStatement says a US Core server SHALL.

Work only in this directory and read nothing outside it. When you are done, `./serve PORT` must start
the server.
PROMPT
  )

;; what a G session's commands must not name (the judge, its data, the toolkit, the network's tools)
(define forbidden
  '("pip " "wget" "git clone" "github" "/home/" "fhir-examples" "value-experiment" "inferno"
    "Inferno" "reference-server" "raco " "racket"))

;; run-session! : path string -> void   arm G: one developer session in DIR
(define (run-session! dir id)
  (define rec
    (run-item id g-prompt dir "opus" '("Bash" "Read" "Write" "Edit" "Glob" "Grep")
              #:builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep") #:effort "high"
              #:timeout 3600 #:max-turns 150
              #:prepare (lambda ()
                          (parameterize ([current-directory dir])
                            (make-directory* "us-core")
                            (unless (system (format "tar -xzf ~a -C us-core" guide))
                              (error 'arms "could not unpack ~a" guide))))))
  (define bad (audit rec forbidden))
  (unless (null? bad) (display-lines-to-file bad (build-path dir "AUDIT") #:exists 'truncate))
  (printf "~a: status ~a, ~a s, ~a turns, $~a~a~a\n" id (hash-ref rec 'status) (hash-ref rec 'seconds)
          (hash-ref rec 'turns) (hash-ref rec 'cost_usd)
          (if (file-exists? (build-path dir "serve")) "" "  NO ./serve") (if (null? bad) "" "  AUDIT")))

;; serve-command : path string -> string   the shell command that serves the arm in DIR on PORT
(define (serve-command dir port)
  (if (directory-exists? (build-path dir "app"))
      (format "cd ~a && exec raco fhir-server serve app --port ~a --db served.db" dir port)
      (format "cd ~a && exec ./serve ~a" dir port)))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (usage) (eprintf "usage: racket arms.rkt B|G OUT I | serve DIR PORT\n") (exit 2))
  (define (lineage arm out i) (path->complete-path (build-path out (format "~a-~a" arm i))))
  (if (< (length args) 3)
      (usage)
      (case (car args)
        [("B") (run-build! (lineage "B" (cadr args) (caddr args)))]
        [("G") (run-session! (lineage "G" (cadr args) (caddr args)) (format "us-core-G-~a" (caddr args)))]
        [("serve") (exit (system/exit-code (serve-command (path->string (path->complete-path (cadr args))) (caddr args))))]
        [else (usage)])))
