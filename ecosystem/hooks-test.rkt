#lang racket/base

;;; hooks-test.rkt — CDS Hooks served from CDC's published plans (fhir/reasoning/hooks), called
;;; with the 38 requests of the guide's own test pages and set beside the responses its authors
;;; expect (hooks.rkt; truth/hooks/cdc/). What is held:
;;;   - every request is one by the specification's tables (generated: fhir/reasoning/hooks/spec)
;;;     and is answered, but one whose patient nobody holds (refused, 412);
;;;   - discovery: a service a plan, each a service by the specification's table;
;;;   - the decision, a card or none, is the expected one on 24 of the 36 cases that have an
;;;     expected response; each of the 12 others was read, has a cause, and the fact its cause
;;;     rests on is checked here against the published material;
;;;   - no card's words are compared, and why: none of the 17 expected summaries occurs in the
;;;     published plans or Libraries (the responses were recorded from earlier rules).
;;; About two minutes.

(module+ test
  (require rackunit racket/list
           fhir/kernel/hook-definition fhir/reasoning/hooks
           (only-in fhir/reasoning/hooks/spec wire-objects hook-definitions)
           "hooks.rkt" "guides.rkt")

  (define rs (results))
  (define (verdicts v) (filter (lambda (r) (eq? (result-verdict r) v)) rs))

  (test-case "CDC's requests are requests, by the specification's own tables"
    (for ([c (in-list (hook-cases))])
      (define request (hook-case-request c))
      (check-equal? (wire-problems wire-objects "HTTP Request" request "request") '() (hook-case-name c))
      (define hook (findf (lambda (h) (equal? (hook-definition-name h) (hook-case-hook c))) hook-definitions))
      (check-equal? (context-problems hook (hash-ref request 'context)) '() (hook-case-name c))))

  (test-case "discovery: a service a plan"
    (define plans (sort (hash-values (cdc-plans)) string<? #:key (lambda (p) (hash-ref p 'id))))
    (define by-url
      (for/hash ([r (in-list (map cdr (guide-resources (guide-named cdc-guide))))] #:when (string? (hash-ref r 'url #f)))
        (values (hash-ref r 'url) r)))
    (define services (hash-ref (discovery plans (lambda (u) (hash-ref by-url (car (regexp-split #rx"[|]" u)) #f))) 'services))
    (check-equal? (map (lambda (s) (hash-ref s 'id)) services) (map (lambda (p) (hash-ref p 'id)) plans))
    (check-equal? (length services) 13)
    (for ([s (in-list services)])
      (check-equal? (wire-problems wire-objects "Response" s "service") '() (hash-ref s 'id))
      ;; every plan's Library retrieves something of the patient: a prefetch template for each type
      (check-true (hash? (hash-ref s 'prefetch #f)) (hash-ref s 'id)))
    (check-equal? (for/list ([hook '("order-sign" "patient-view" "order-select")])
                    (count (lambda (s) (equal? (hash-ref s 'hook) hook)) services))
                  '(9 3 1))
    (check-equal? (hash-ref (hash-ref (findf (lambda (s) (equal? (hash-ref s 'id) "opioidcds-10-patient-view")) services) 'prefetch)
                            'patient)
                  "Patient/{{context.patientId}}"))

  (test-case "every case is answered; the decision beside the expected one"
    (check-equal? (length rs) 36)
    ;; nothing failed; one request is about a patient nobody holds
    (check-equal? (for/list ([r (in-list rs)] #:unless (number? (result-here r))) (cons (hook-case-name (result-case r)) (result-here r)))
                  '(("rec-11-patient-view-benzo-trigger-with-opioid" . refused-412)))
    (check-equal? (length (verdicts 'same)) 24)
    (check-equal? (verdicts 'unread) '())
    (check-equal? (for/list ([cause (in-list causes)]) (cons (car cause) (length (verdicts (car cause)))))
                  '((record-not-in-request . 7) (request-not-as-described . 2) (expected-of-earlier-rules . 2)
                    (response-contradicts-its-description . 1))))

  (test-case "each cause rests on a fact of the published material, and only where the decision differs"
    (for* ([cause (in-list causes)] [entry (in-list (caddr cause))])
      (define c (hook-case-named (car entry)))
      (check-true ((cdr entry) c) (format "~a: ~a" (car cause) (car entry)))
      (check-eq? (result-verdict (findf (lambda (r) (eq? (result-case r) c)) rs)) (car cause) (car entry))))

  (test-case "the two cases with no expected response are answered"
    (for ([c (in-list (hook-cases))] #:unless (hook-case-response c))
      (define-values (answer _applied) (called-here c))
      (check-true (and (hash? answer) (list? (hash-ref answer 'cards))) (hook-case-name c))))

  (test-case "why no card's words are compared"
    (define-values (found of) (summaries-published))
    (check-equal? (list found of) '(0 17))))
