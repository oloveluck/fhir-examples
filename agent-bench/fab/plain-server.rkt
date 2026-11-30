#lang racket/base

;;; plain-server.rkt — the tables alone, as the tools of one process (value-experiment/PROTOCOL.md,
;;; A1's cell T0): the relational tables over the store and nothing made from the benchmark's
;;; training split at question time.
;;;
;;;   racket plain-server.rkt [DIR]
;;;
;;; A Model Context Protocol server on stdin/stdout over the question's workspace DIR. Two tools:
;;;
;;;   sql     {text}        one SQLite statement over the tables; its rows as JSON
;;;   answer  {sql [say]}   the query that answers the question: run, its rows printed, the answer
;;;                         stated from them (or `say`), the resources behind the rows found, the
;;;                         answer file written
;;;
;;; What tables-server.rkt has and this has not: the `kind` tool (the training split's worked
;;; examples, the names looked up, the time phrases) and every note and hold of `answer`
;;; (query-checks.rkt, the ties, the shape beside an example). What they share: how a statement is
;;; run, how rows are stated as an answer (answer.rkt `answer-text`) and how the resources behind
;;; a query's rows are found (check-ids.rkt `row-queries`: the tables' `fhir_id` columns).

(require racket/list racket/port racket/promise racket/string json
         "../tool-server.rkt"
         (only-in "answer.rkt" answer-text all-rows cells done-line)
         (only-in "check-ids.rkt" row-queries id-columns))

(provide plain-tools plain-answer!)

;; cell-text : Cell -> string   as answer.rkt prints a cell
(define (cell-text c)
  (cond [(and (real? c) (integer? c)) (number->string (inexact->exact c))]
        [(real? c) (number->string c)]
        [else (format "~a" c)]))

;; resources-behind : (string -> run-result) string -> (listof string)   the "Type/id"s in the id
;; columns of the rows the query's main table gives; none when those rows cannot be asked for
(define (resources-behind run sql)
  (with-handlers ([exn:fail? (lambda (_) '())])
    (remove-duplicates
     (append*
      (for/list ([q (in-list (map all-rows (row-queries sql)))])
        (define-values (cols rs) (cells (run q)))
        (define ids (id-columns cols))
        (for*/list ([r (in-list rs)] [c (in-list cols)] [v (in-value (list-ref r (index-of cols c)))]
                    #:when (and (memq c ids) (string? v))
                    [id (in-list (string-split v #px"[\\s,]+"))] #:when (regexp-match? #rx"/" id))
          id))))))

;; plain-answer! : (string -> run-result) string text|#f path -> string   the query run, the answer
;; file written, and what is said of it. A query that does not run raises exn:fail:user with the
;; first line of what the tables said.
(define (plain-answer! run sql said out)
  (define-values (columns rows)
    (with-handlers ([exn:fail? (lambda (e) (raise-user-error (car (string-split (exn-message e) "\n"))))])
      (cells (run sql))))
  (define resources (resources-behind run sql))
  (define answer (or said (answer-text sql rows (pair? resources))))
  (call-with-output-file out #:exists 'truncate
    (lambda (o) (write-json (hasheq 'answer answer 'resources resources) o)))
  (with-output-to-string
    (lambda ()
      (printf "~a row~a (~a)\n" (length rows) (if (= (length rows) 1) "" "s") (string-join (map symbol->string columns) ", "))
      (for ([r (in-list (take rows (min 40 (length rows))))]) (printf "  ~a\n" (string-join (map cell-text r) " | ")))
      (when (> (length rows) 40) (printf "  … ~a more\n" (- (length rows) 40)))
      (printf "answer: ~a\nresources: ~a\n~a\n" answer (length resources) done-line))))

;; A Workspace is (workspace run query), as tables-server.rkt's.
(struct workspace (run query))

;; plain-tools : dir (promise Workspace) -> (listof Tool)
(define (plain-tools dir opened)
  (define text (hasheq 'type "string"))
  (define (need args key)
    (define v (hash-ref args key #f))
    (unless (and (string? v) (non-empty-string? (string-trim v))) (raise-user-error (format "`~a` is required" key)))
    v)
  (list
   (tool "sql"
         "One SQLite statement over the tables; its rows come back as JSON."
         (hasheq 'type "object" 'required '("text") 'properties (hasheq 'text text))
         (lambda (args)
           (define-values (answered error?) ((workspace-query (force opened)) (need args 'text)))
           (if error? (raise-user-error answered) answered)))
   (tool "answer"
         "The query that answers the question: runs it, prints its rows, states the answer from them, finds the resources behind them, and writes the answer file. `say` words the answer yourself (when the rows need a sentence, or the answer is that there is none)."
         (hasheq 'type "object" 'required '("sql") 'properties (hasheq 'sql text 'say text))
         (lambda (args)
           (define said (let ([s (hash-ref args 'say #f)]) (and (string? s) (non-empty-string? (string-trim s)) s)))
           (plain-answer! (workspace-run (force opened)) (need args 'sql) said (build-path dir "answer.json"))))))

;; open-workspace : dir -> Workspace   as tables-server.rkt opens one
(define (open-workspace dir)
  (define open-hub (dynamic-require 'fhir/mcp/workspace 'open-hub))
  (define with-hub (dynamic-require 'fhir/mcp/workspace 'with-hub))
  (define execute (dynamic-require 'fhir/mcp/run 'execute))
  (define workspace-tools (dynamic-require 'fhir/mcp/verbs 'workspace-tools))
  (define tool-name (dynamic-require 'fhir/mcp/tools 'tool-name))
  (define call-tool (dynamic-require 'fhir/mcp/tools 'call-tool))
  (define h (parameterize ([current-directory dir]) (open-hub dir)))
  (define query (findf (lambda (t) (equal? (tool-name t) "query")) (workspace-tools h)))
  (workspace (lambda (sql) (parameterize ([current-directory dir]) (execute h "sql" #f sql (hasheq))))
             (lambda (sql) (parameterize ([current-directory dir])
                             (with-hub h (lambda () (call-tool query (hasheq 'language "sql" 'text sql))))))))

(module+ main
  (define dir (path->complete-path (let ([args (current-command-line-arguments)])
                                     (if (zero? (vector-length args)) (current-directory) (vector-ref args 0)))))
  (define opened (delay/thread (open-workspace dir)))
  (serve-tools (plain-tools dir opened)))

(module+ test
  (require rackunit racket/file (only-in fhir/lang/workspace run-result))
  (define dir (make-temporary-file "plain-server-~a" 'directory))
  (define out (build-path dir "answer.json"))
  ;; a run that answers one row whatever it is asked, with the resource behind it
  (define (run q) (run-result "sql" '(valuenum fhir_id) (list (hasheq 'valuenum 7.5 'fhir_id "Observation/a")) (hasheq)))
  (define said (plain-answer! run "SELECT l.valuenum FROM labevents l WHERE l.subject_id = 1" #f out))
  (check-regexp-match #rx"^1 row \\(valuenum, fhir_id\\)\n  7.5 \\| Observation/a\nanswer: " said)
  (check-regexp-match #rx"done: the answer is written" said)
  (check-false (regexp-match? #rx"note:|hold:|NOT written" said))
  (check-equal? (hash-ref (call-with-input-file out read-json) 'resources) '("Observation/a"))
  ;; the answer worded by the agent
  (void (plain-answer! run "SELECT 1" "none" out))
  (check-equal? (hash-ref (call-with-input-file out read-json) 'answer) "none")
  ;; a query that does not run is the tables' first line, and nothing is written over
  (check-exn #rx"^no such table: x$" (lambda () (plain-answer! (lambda (q) (error "no such table: x\nmore")) "SELECT 1 FROM x" #f out)))
  ;; the two tools, and no third
  (check-equal? (map tool-name (plain-tools dir (delay (error "not opened")))) '("sql" "answer"))
  (delete-directory/files dir))
