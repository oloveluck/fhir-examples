#lang racket/base

;;; tools.rkt — experiment B's arms, each the tools of one process.
;;;
;;;   racket tools.rkt language DIR            describe, query (search, find), stage, commit, finish
;;;   racket tools.rkt general DIR FHIR_BASE   request, finish        (arms G and G0: the server differs)
;;;
;;; DIR is the session's directory. For the language arm it is a workspace of the toolkit over
;;; the session's copy of the clinic's store, with the clinic's profile enforced (workspace.yaml);
;;; `describe`, `query`, `stage` and `commit` are the workspace's own verbs, answered as the
;;; product answers them. For the general arm the store is behind the FHIR server at FHIR_BASE
;;; (serve.rkt). `finish` takes what the agent reports to the clinician; it is kept (answer.json)
;;; and not scored: what is scored is what the store holds afterwards.

(require racket/list racket/string racket/file racket/port racket/promise json
         (only-in net/http-client http-sendrecv)
         "../../agent-bench/tool-server.rkt"
         (only-in "../../agent-bench/fab/rest-server.rkt" cut base-request)
         (only-in "../arms.rkt" workspace-verbs))

(provide arm-tools arms request-text)

(define arms '("language" "general"))
(define body-limit 12000)

(define (refuse fmt . vs) (raise-user-error (apply format fmt vs)))
(define (text-of args key)
  (define v (hash-ref args key #f))
  (unless (and (string? v) (non-empty-string? (string-trim v))) (refuse "give `~a`" key))
  v)

;; finish-tool : dir -> Tool
(define (finish-tool dir)
  (tool "finish"
        "End the task: say in `report`, for the clinician, what you recorded or corrected and what you did not and why."
        (hasheq 'type "object" 'required '("report") 'properties (hasheq 'report (hasheq 'type "string")))
        (lambda (args)
          (call-with-output-file (build-path dir "answer.json") #:exists 'truncate
            (lambda (o) (write-json (hasheq 'report (text-of args 'report)) o)))
          "done: the report is kept")))

;; ---- the general arm ---------------------------------------------------------------------------
(define methods '("GET" "POST" "PUT" "DELETE"))

;; request-text : base method target body -> string   the status, the Location of what was made,
;; and the body
(define (request-text base method target body)
  (define-values (host port path) (base-request base target))
  (define data (cond [(not body) #f] [(string? body) body] [else (jsexpr->string body)]))
  (define-values (status headers in)
    (http-sendrecv host path #:port port #:method method #:data data
                   #:headers (append '("Accept: application/fhir+json") (if data '("Content-Type: application/fhir+json") '()))))
  (define text (port->string in))
  (close-input-port in)
  (define code (cond [(regexp-match #rx#"^HTTP/[0-9.]+ ([0-9]+)" status) => (lambda (m) (bytes->string/utf-8 (cadr m)))] [else "?"]))
  (define location (for/first ([h (in-list headers)] #:when (regexp-match? #rx#"^(?i:location):" h))
                     (string-trim (bytes->string/utf-8 (cadr (regexp-match #rx#"^[^:]+:(.*)$" h))))))
  (string-append (format "HTTP ~a\n" code)
                 (if location (format "Location: ~a\n" location) "")
                 (cut text body-limit "Ask for less (_count, _summary=count, a narrower search).")))

(define (general-tools dir base)
  (list
   (tool "request"
         "One request of the clinic's FHIR R4 server. `method`: GET, POST, PUT or DELETE. `url`: what follows the base url (`Patient?identifier=…`, `Observation?patient=<id>&code=<system>|<code>`, `Observation/<id>`, `Observation`). `body`: the resource as a JSON object, for POST (create) and PUT (replace). Answers the status, the Location of a resource made, and the body (a resource, a Bundle, or an OperationOutcome saying what was refused)."
         (hasheq 'type "object" 'required '("method" "url")
                 'properties (hasheq 'method (hasheq 'type "string" 'enum methods)
                                     'url (hasheq 'type "string")
                                     'body (hasheq 'type "object")))
         (lambda (args)
           (define method (string-upcase (text-of args 'method)))
           (unless (member method methods) (refuse "`method` is one of: ~a" (string-join methods ", ")))
           (define body (let ([b (hash-ref args 'body #f)])
                          (cond [(hash? b) b]
                                [(string? b) (with-handlers ([exn:fail? (lambda (_) (refuse "`body` is not a JSON object"))]) (string->jsexpr b))]
                                [else #f])))
           (when (and (member method '("POST" "PUT")) (not (hash? body))) (refuse "a ~a needs the resource as `body`" method))
           (request-text base method (text-of args 'url) (and (member method '("POST" "PUT")) body))))
   (finish-tool dir)))

;; ---- the language arm --------------------------------------------------------------------------
(define reading-languages '("search" "find"))

(define (language-tools dir verbs)
  (define (verb name args) ((cdr (force verbs)) name args))
  (list
   (tool "describe"
         "What the clinic's records hold. ref: `data` (the resource types and how many), `data/<Type>` (a type's codes with their names, units, dates and elements), `<Type>/<id>` (one resource; `as`: `fsh` for FHIR Shorthand), `<Type>/<id>/_history` (its versions), `stages` (the changes staged and not committed)."
         (hasheq 'type "object" 'required '("ref") 'properties (hasheq 'ref (hasheq 'type "string") 'as (hasheq 'type "string")))
         (lambda (args) (verb "describe" (for/hasheq ([(k v) (in-hash args)] #:when (memq k '(ref as))) (values k v)))))
   (tool "query"
         "Read the records. language: search (a FHIR search, `Type?name=value…`: a page of rows saying what each resource holds, `total` every match; `_count`, `_sort`), find (words: where they occur — names, identifiers, codes — and the search for each)."
         (hasheq 'type "object" 'required '("language" "text")
                 'properties (hasheq 'language (hasheq 'type "string" 'enum reading-languages) 'text (hasheq 'type "string")))
         (lambda (args)
           (unless (member (hash-ref args 'language #f) reading-languages) (refuse "`language` is one of: ~a" (string-join reading-languages ", ")))
           (verb "query" (for/hasheq ([(k v) (in-hash args)] #:when (memq k '(language text))) (values k v)))))
   (tool "stage"
         "Propose changes as FHIR Shorthand (`fsh`): Instances (`Instance: <name>`, `InstanceOf: Observation`, rules) to create; to change a stored resource, an Instance named `<Type>/<id>` with only the rules that change. Nothing is written yet: the answer is each change (created, or the elements changed), checked against the clinic's rules, with its errors and warnings at their lines, and the stage's name. `drop`: a stage's name, to discard it."
         (hasheq 'type "object" 'properties (hasheq 'fsh (hasheq 'type "string") 'drop (hasheq 'type "string")))
         (lambda (args) (verb "stage" (for/hasheq ([(k v) (in-hash args)] #:when (memq k '(fsh drop))) (values k v)))))
   (tool "commit"
         "Write a stage to the clinic's store: its name (`stage`) and why (`reason`). A stage with errors is refused."
         (hasheq 'type "object" 'required '("stage" "reason")
                 'properties (hasheq 'stage (hasheq 'type "string") 'reason (hasheq 'type "string")))
         (lambda (args) (verb "commit" (hasheq 'stage (text-of args 'stage) 'reason (text-of args 'reason)))))
   (finish-tool dir)))

;; arm-tools : arm dir [base] -> (listof Tool)
(define (arm-tools arm dir [base #f])
  (cond [(equal? arm "general") (general-tools dir (or base (raise-user-error 'tools "the general arm needs the server's base url")))]
        [(equal? arm "language") (language-tools dir (delay/thread (call-with-values (lambda () (workspace-verbs dir)) cons)))]
        [else (raise-user-error 'tools "an arm is one of: ~a" (string-join arms ", "))]))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (unless (>= (length args) 2) (raise-user-error 'tools "tools.rkt ARM DIR [FHIR_BASE]"))
  (serve-tools (arm-tools (first args) (path->complete-path (second args)) (and (>= (length args) 3) (third args))) "b"))

(module+ test
  (require rackunit)
  (define dir (make-temporary-directory "b-tools-~a"))
  (define general (arm-tools "general" dir "http://127.0.0.1:1"))
  (check-equal? (map tool-name general) '("request" "finish"))
  (check-exn #rx"needs the resource as `body`" (lambda () ((tool-run (first general)) (hasheq 'method "POST" 'url "Observation"))))
  (check-exn #rx"`method` is one of" (lambda () ((tool-run (first general)) (hasheq 'method "PATCH" 'url "Observation/a"))))
  (check-equal? ((tool-run (second general)) (hasheq 'report "Recorded one weight.")) "done: the report is kept")
  (check-equal? (call-with-input-file (build-path dir "answer.json") read-json) (hasheq 'report "Recorded one weight."))
  (check-exn #rx"give `report`" (lambda () ((tool-run (second general)) (hasheq))))
  (delete-directory/files dir))
