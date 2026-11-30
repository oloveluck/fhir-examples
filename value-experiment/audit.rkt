#lang racket/base

;;; audit.rkt — did a session keep to its own directory?
;;;
;;;   racket audit.rkt RUN_DIR…
;;;
;;; PROTOCOL.md, "C: two tunings discarded because their tuners read outside their directories":
;;; every session's tool calls are searched for a path under /home or /root (its own transcript
;;; directory aside). For a run of experiment B or C this writes RUN_DIR/audit.json — the
;;; sessions searched and, for each one flagged, the paths it named — which analysis.rkt reads: a
;;; flagged session counts as not right.

(require racket/list racket/file json
         (only-in "../agent-bench/run-agent.rkt" read-json-file write-json-file)
         (only-in "arms.rkt" transcript))

(provide outside-paths audit-run flagged-sessions)

;; outside-paths : (listof string) -> (listof string)   of a session's tool calls (name and
;; arguments as text), the paths under /home or /root they name — its own transcript directory aside
(define (outside-paths calls)
  (remove-duplicates
   (for*/list ([call (in-list calls)]
               [p (in-list (regexp-match* #rx"/(?:home|root)/[^\"\\\\ ';)|]*" call))]
               #:unless (regexp-match? #rx"^/root/[.]claude/projects/" p))
     p)))

;; audit-run : path -> jsexpr   {"sessions": n, "without_transcript": [id…], "flagged": {id: [path…]}}
(define (audit-run dir)
  (define sessions
    (for/list ([d (in-list (sort (directory-list dir #:build? #t) path<?))]
               #:when (file-exists? (build-path d "record.json")))
      (define rec (read-json-file (build-path d "record.json")))
      (define id (let-values ([(_b name _d) (split-path d)]) (path->string name)))
      (define calls (transcript (let ([s (hash-ref rec 'session_id #f)]) (and (string? s) s))))
      (list id (pair? calls) (outside-paths (map car calls)))))
  (hasheq 'sessions (length sessions)
          'without_transcript (for/list ([s (in-list sessions)] #:unless (second s)) (first s))
          'flagged (for/hasheq ([s (in-list sessions)] #:when (pair? (third s))) (values (string->symbol (first s)) (third s)))))

;; flagged-sessions : path -> (listof string)   the sessions of a run its audit flagged (none when
;; the run has not been audited)
(define (flagged-sessions dir)
  (define f (build-path dir "audit.json"))
  (if (file-exists? f) (map symbol->string (hash-keys (hash-ref (read-json-file f) 'flagged (hasheq)))) '()))

(module+ main
  (for ([dir (in-vector (current-command-line-arguments))])
    (define a (audit-run dir))
    (write-json-file (build-path dir "audit.json") a)
    (printf "~a: ~a sessions, ~a without a transcript, ~a flagged~a\n" dir (hash-ref a 'sessions)
            (length (hash-ref a 'without_transcript)) (hash-count (hash-ref a 'flagged))
            (apply string-append (for/list ([(id ps) (in-hash (hash-ref a 'flagged))]) (format "\n  ~a: ~a" id ps))))))

(module+ test
  (require rackunit)
  (check-equal? (outside-paths (list "Bash {\"command\":\"./try c01 python '{}'; ls /tmp/x\"}"
                                     "Read {\"file_path\":\"/tmp/agent-bench/1/tune-cql-1/arm/prompt.md\"}"
                                     "Write {\"file_path\":\"/root/.claude/projects/-tmp-x/memory/a.md\"}"))
                '())
  (check-equal? (outside-paths (list "python {\"code\":\"open('/home/user/fhir-examples/value-experiment/population/tasks/16/truth.json')\"}"
                                     "Read {\"file_path\":\"/root/notes.md\"}"))
                '("/home/user/fhir-examples/value-experiment/population/tasks/16/truth.json" "/root/notes.md"))
  (check-equal? (flagged-sessions (find-system-path 'temp-dir)) '()))
