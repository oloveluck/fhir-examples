#lang racket/base

;;; reference.rkt — the reference engine for Clinical Reasoning, asked from Racket
;;; (reference/README.md: cqf-fhir-cr behind a bridge that only calls and prints). Nothing is decided
;;; here either: a Command goes out as it is given and an Answer comes back as the bridge printed it.
;;;
;;; A Command is a jsexpr (reference/Bridge.java's header is the grammar): `op`, `repository` (a
;;;   list of sources: a package archive, a directory, a resource file), and the operation's inputs.
;;; An Answer is a jsexpr: (hasheq 'ok resource …) or (hasheq 'error (hasheq 'class … 'message …) …).
;;;
;;; The engine is there once `reference/build.sh fetch` has run (222 MB of jars, not committed);
;;; `reference-ready?` says whether it is, and a test that needs it skips itself with a note.

(require racket/contract racket/list racket/port racket/runtime-path json)

(provide (contract-out
          [reference-ready? (-> boolean?)]
          ;; ask-reference : (listof Command) -> (listof Answer)   one process, the answers in order
          [ask-reference (-> (listof hash?) (listof hash?))]))

(define-runtime-path here "reference")

(define (reference-ready?)
  (and (directory-exists? (build-path here "lib")) (directory-exists? (build-path here "classes"))
       (find-executable-path "java") #t))

(define (ask-reference commands)
  (unless (reference-ready?)
    (raise-user-error 'reference "the reference engine is not built: run ecosystem/reference/build.sh fetch"))
  (define-values (process out in err)
    (subprocess #f #f #f (find-executable-path "sh") (path->string (build-path here "run.sh"))))
  (define log (open-output-string))
  (define drain (thread (lambda () (copy-port err log))))
  (define feed (thread (lambda ()
                         (for ([c (in-list commands)]) (write-json c in) (newline in))
                         (close-output-port in))))
  (define answers
    (for/list ([line (in-lines out)] #:when (regexp-match? #rx"^{" line)) (string->jsexpr line)))
  (thread-wait feed) (thread-wait drain) (subprocess-wait process)
  (close-input-port out) (close-input-port err)
  (unless (= (length answers) (length commands))
    (raise-user-error 'reference "~a commands, ~a answers; the engine said:\n~a" (length commands) (length answers)
                      (let ([s (get-output-string log)]) (substring s (max 0 (- (string-length s) 2000))))))
  answers)

(module+ test
  (require rackunit fhir/r4/schemas fhir/data-source fhir/context
           (only-in cql/measure evaluate-measure) "guides.rkt" "expressions.rkt")
  (define who (guide-file (guide-named "smart.who.int.immunizations")))
  (cond
    [(not (reference-ready?)) (printf "reference.rkt: the reference engine is not built, skipped\n")]
    [(not who) (printf "reference.rkt: WHO's guide is not fetched, skipped\n")]
    [else
     ;; one real call: WHO's first immunization indicator for its example patient
     (define answers
       (ask-reference
        (list (hasheq 'id "who-ind01" 'op "measure-evaluate" 'repository (list (path->string who))
                      'measure "Measure/IMMZIND01" 'periodStart "2024-01-01" 'periodEnd "2024-12-31"
                      'reportType "subject" 'subject "Patient/IMMZ.C.Patient.1")
              ;; and one the engine refuses: its error is the answer
              (hasheq 'id "nothing" 'op "measure-evaluate" 'repository (list (path->string who))
                      'measure "Measure/NoSuchMeasure" 'periodStart "2024-01-01" 'periodEnd "2024-12-31"
                      'reportType "subject" 'subject "Patient/IMMZ.C.Patient.1"))))
     (check-equal? (map (lambda (a) (hash-ref a 'id)) answers) '("who-ind01" "nothing"))
     (define report (hash-ref (car answers) 'ok))
     (check-equal? (hash-ref report 'resourceType) "MeasureReport")
     (define (populations r)
       (for*/list ([g (in-list (hash-ref r 'group))] [p (in-list (hash-ref g 'population))])
         (cons (hash-ref (car (hash-ref (hash-ref p 'code) 'coding)) 'code) (hash-ref p 'count))))
     (check-equal? (populations report) '(("initial-population" . 1) ("denominator" . 1) ("numerator" . 0)))
     (check-true (hash-has-key? (cadr answers) 'error))
     ;; the same question asked of this toolkit (cql/measure, through the Expression seam) over the
     ;; same package: one case, the same populations. A first sighting, not a result: the
     ;; comparison proper is the plan's phase E, its truth committed before this toolkit is asked.
     (define ds (context-data (guide-content (guide-named "smart.who.int.immunizations"))))
     (define ours
       (parameterize ([current-data-source ds])
         (evaluate-measure (findf (lambda (m) (equal? (hash-ref m 'id #f) "IMMZIND01")) ((data-source-all ds) "Measure"))
                           "2024-01-01" "2024-12-31" #:subject "Patient/IMMZ.C.Patient.1")))
     (check-equal? (populations ours) (populations report))]))
