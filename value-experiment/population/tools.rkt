#lang racket/base

;;; tools.rkt — experiment C's three arms, each the tools of one process.
;;;
;;;   racket tools.rkt general DIR FHIR_BASE [PREPARED]    get, python, finish
;;;   racket tools.rkt cql DIR                             describe, query (search find fhirpath cql), finish
;;;   racket tools.rkt sql DIR                             describe, query (search find fhirpath view sql), finish
;;;
;;; DIR is the session's directory. For the general arm it is where programs run and write; the
;;; records are behind the FHIR server at FHIR_BASE. For the language arms it is a workspace of the
;;; toolkit whose data is the task's store (workspace.yaml), and `describe` and `query` are the
;;; workspace's own verbs, answered as the product answers them.
;;;
;;; An Answer — what `finish` writes as answer.json — is {"answers": {<patient id>: value, …}}: the
;;; table the arm's own computation made (a file a program wrote; a column of a named result),
;;; never typed by the model.

(require racket/list racket/string racket/file racket/promise json
         "../../agent-bench/tool-server.rkt"
         (only-in "../../agent-bench/fab/rest-server.rkt" rest-tools)
         (only-in "../arms.rkt" workspace-verbs))

(provide arm-tools arms patient-id write-answers! languages-of)

(define arms '("general" "cql" "sql"))

(define (refuse fmt . vs) (raise-user-error (apply format fmt vs)))
(define (text-of args key)
  (define v (hash-ref args key #f))
  (unless (and (string? v) (non-empty-string? (string-trim v))) (refuse "give `~a`" key))
  v)

;; patient-id : jsexpr -> string | #f   a patient as a table names one: "Patient/p1", "p1"
(define (patient-id v)
  (cond [(string? v) (let ([id (regexp-replace #rx"^.*Patient/" (string-trim v) "")]) (and (non-empty-string? id) id))]
        [(exact-integer? v) (number->string v)]
        [else #f]))

;; write-answers! : dir (listof (cons jsexpr jsexpr)) -> string   patient and answer pairs written
;; as the Answer; a row without a patient, or a patient twice, is refused
(define (write-answers! dir pairs)
  (define answers
    (for/fold ([acc (hash)]) ([p (in-list pairs)])
      (define id (patient-id (car p)))
      (unless id (refuse "a row names no patient: ~a" (jsexpr->string (car p))))
      (when (hash-has-key? acc id) (refuse "patient ~a has two rows: one row a patient" id))
      (hash-set acc id (cdr p))))
  (call-with-output-file (build-path dir "answer.json") #:exists 'truncate
    (lambda (o) (write-json (hasheq 'answers (for/hasheq ([(k v) (in-hash answers)]) (values (string->symbol k) v))) o)))
  (format "done: the answers of ~a patients are written" (hash-count answers)))

;; ---- the general arm ---------------------------------------------------------------------------
(define (general-tools dir base prepared)
  (define reading (take (rest-tools dir base prepared) 2))   ; get, python
  (append
   reading
   (list
    (tool "finish"
          "Give the answers: the name of a file a program of yours wrote in its working directory, holding one JSON object from each patient's id to that patient's answer. Ends the task."
          (hasheq 'type "object" 'required '("file") 'properties (hasheq 'file (hasheq 'type "string")))
          (lambda (args)
            (define name (text-of args 'file))
            (define file (build-path dir (let-values ([(_b n _d) (split-path name)]) n)))
            (unless (file-exists? file) (refuse "there is no file ~a: a program writes it (open('~a', 'w'))" name name))
            (define read (with-handlers ([exn:fail? (lambda (_) (refuse "~a is not JSON" name))]) (call-with-input-file file read-json)))
            (unless (hash? read) (refuse "~a must hold one JSON object from patient id to answer" name))
            (write-answers! dir (for/list ([(k v) (in-hash read)]) (cons (symbol->string k) v))))))))

;; ---- the language arms -------------------------------------------------------------------------
;; languages-of : arm -> (listof string)   the languages of the workspace's `query` verb an arm has
(define (languages-of arm)
  (append '("search" "find" "fhirpath") (if (equal? arm "cql") '("cql") '("view" "sql"))))

(define language-words
  (hash "search" "search (a FHIR search, `Type?name=value…`: a page of rows, `total` every match; `_count`, `_sort`, `_summary=count`)"
        "find" "find (words: where they occur in the records — codes by name, identifiers, names)"
        "fhirpath" "fhirpath (an expression evaluated over every resource of the type it starts with)"
        "cql" "cql (a whole CQL library, run for every patient: a row a patient, a column a define)"
        "view" "view (a table over one resource type: `SELECT <FHIRPath> AS <column>, … FROM <Type> [WHERE <FHIRPath>]`)"
        "sql" "sql (one SELECT, SQLite, over views and earlier results by their names)"))

(define (language-tools arm dir verbs)
  (define languages (languages-of arm))
  (define (verb name args) ((cdr (force verbs)) name args))
  (list
   (tool "describe"
         "What the records hold. ref: `data` (the resource types and how many), `data/<Type>` (a type's codes with their names, units, dates and elements), `<Type>/<id>` (one resource), `result://<name>` (an earlier result, paged)."
         (hasheq 'type "object" 'required '("ref") 'properties (hasheq 'ref (hasheq 'type "string")))
         (lambda (args) (verb "describe" (hasheq 'ref (text-of args 'ref)))))
   (tool "query"
         (string-append "Read and compute over the records. language: " (string-join (for/list ([l (in-list languages)]) (hash-ref language-words l)) "; ")
                        ". Give a result a `name` and later queries and `finish` read it by that name.")
         (hasheq 'type "object" 'required '("language" "text")
                 'properties (hasheq 'language (hasheq 'type "string" 'enum languages)
                                     'text (hasheq 'type "string")
                                     'name (hasheq 'type "string")))
         (lambda (args)
           (unless (member (hash-ref args 'language #f) languages) (refuse "`language` is one of: ~a" (string-join languages ", ")))
           (verb "query" (for/hasheq ([(k v) (in-hash args)] #:when (memq k '(language text name))) (values k v)))))
   (tool "finish"
         (format "Give the answers: the `name` of a ~a result with one row a patient, and the `column` that holds each patient's answer~a. Ends the task."
                 (if (equal? arm "cql") "CQL" "SQL")
                 (if (equal? arm "cql") " (a define)" "; its rows name the patient in a column `patient`"))
         (hasheq 'type "object" 'required '("name" "column")
                 'properties (hasheq 'name (hasheq 'type "string") 'column (hasheq 'type "string")))
         (lambda (args)
           (define name (text-of args 'name))
           (define column (string->symbol (text-of args 'column)))
           (define hub-read-result (dynamic-require 'fhir/mcp/workspace 'hub-read-result))
           (define result (hub-read-result (car (force verbs)) (string-append "result://" (regexp-replace #rx"^result://" name ""))))
           (unless (hash? result) (refuse "there is no result named ~a: give a query a `name`" name))
           (define rows (hash-ref result 'rows '()))
           (define columns (map (lambda (c) (if (symbol? c) c (string->symbol c))) (hash-ref result 'columns '())))
           (unless (memq column columns) (refuse "result ~a has no column ~a: its columns are ~a" name column (string-join (map symbol->string columns) ", ")))
           (unless (memq 'patient columns) (refuse "result ~a has no column `patient`: its columns are ~a" name (string-join (map symbol->string columns) ", ")))
           (write-answers! dir (for/list ([r (in-list rows)]) (cons (hash-ref r 'patient #f) (hash-ref r column (json-null)))))))))

;; arm-tools : arm dir [base] [prepared] -> (listof Tool)
(define (arm-tools arm dir [base #f] [prepared #f])
  (cond [(equal? arm "general") (general-tools dir base prepared)]
        [(member arm '("cql" "sql"))
         ;; opened while the client starts and the model reads: the first call waits for it
         (language-tools arm dir (delay/thread (call-with-values (lambda () (workspace-verbs dir)) cons)))]
        [else (raise-user-error 'tools "an arm is one of: ~a" (string-join arms ", "))]))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (unless (>= (length args) 2) (raise-user-error 'tools "tools.rkt ARM DIR [FHIR_BASE] [PREPARED]"))
  (define prepared (and (>= (length args) 4) (fourth args)))
  (serve-tools (arm-tools (first args) (path->complete-path (second args)) (and (>= (length args) 3) (third args))
                          (and prepared (non-empty-string? prepared) prepared))
               "c"))

(module+ test
  (require rackunit)
  (check-equal? (patient-id "Patient/p1") "p1")
  (check-equal? (patient-id "http://x/fhir/Patient/p1") "p1")
  (check-equal? (patient-id "p1") "p1")
  (check-false (patient-id (json-null)))
  (check-equal? (languages-of "cql") '("search" "find" "fhirpath" "cql"))
  (check-equal? (languages-of "sql") '("search" "find" "fhirpath" "view" "sql"))
  (define dir (make-temporary-directory "c-tools-~a"))
  (check-equal? (write-answers! dir (list (cons "Patient/a" #t) (cons "b" 7.5))) "done: the answers of 2 patients are written")
  (check-equal? (call-with-input-file (build-path dir "answer.json") read-json) (hasheq 'answers (hasheq 'a #t 'b 7.5)))
  (check-exn #rx"has two rows" (lambda () (write-answers! dir (list (cons "a" 1) (cons "Patient/a" 2)))))
  (check-exn #rx"names no patient" (lambda () (write-answers! dir (list (cons (json-null) 1)))))
  ;; the general arm's finish reads the file a program wrote
  (define general (general-tools dir "http://localhost:1" #f))
  (check-equal? (map tool-name general) '("get" "python" "finish"))
  (define finish (tool-run (third general)))
  (check-exn #rx"there is no file" (lambda () (finish (hasheq 'file "none.json"))))
  (display-to-file "{\"p1\": true, \"p2\": false}" (build-path dir "out.json"))
  (check-equal? (finish (hasheq 'file "out.json")) "done: the answers of 2 patients are written")
  (display-to-file "[1]" (build-path dir "list.json"))
  (check-exn #rx"one JSON object" (lambda () (finish (hasheq 'file "list.json"))))
  (check-equal? (map tool-name (arm-tools "sql" dir)) '("describe" "query" "finish"))
  (delete-directory/files dir))
