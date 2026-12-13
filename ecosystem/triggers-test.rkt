#lang racket/base

;;; triggers-test.rkt — the triggers published plans carry, read by the foundation's
;;; `fhir/reasoning/triggers` (the fhir repository's plan, phase H). Two kinds occur in the guides
;;; here: CDC's opioid rules are raised by named events (CDS Hooks), Clinical Practice Guidelines'
;;; pathway plans by a period. What is held: every trigger of both guides is read; each periodic
;;; one is a plain repetition whose interval the module decides (so `due?` never answers
;;; 'unknown for published content); each named event is one the CDS Hooks specification defines.

(module+ test
  (require rackunit racket/list
           fhir/reasoning/triggers
           (only-in fhir/reasoning/hooks/spec hook-definitions)
           (only-in fhir/kernel/hook-definition hook-definition-name)
           "guides.rkt")

  (define (plans name)
    (for/list ([r (in-list (map cdr (guide-resources (guide-named name))))]
               #:when (equal? (hash-ref r 'resourceType #f) "PlanDefinition"))
      r))
  (define (triggers name) (append-map plan-triggers (plans name)))
  (define (tally ts) (sort (for/list ([g (in-list (group-by trigger-kind ts))]) (cons (trigger-kind (car g)) (length g)))
                           symbol<? #:key car))

  (test-case "CDC's opioid rules: named events, each a hook of the specification"
    (define ts (triggers "fhir.cdc.opioid-cds-r4"))
    (check-equal? (tally ts) '((named-event . 15)))
    (check-equal? (sort (remove-duplicates (map trigger-name ts)) string<?) '("order-select" "order-sign" "patient-view"))
    (define known (map hook-definition-name hook-definitions))
    (check-equal? (filter (lambda (t) (not (member (trigger-name t) known))) ts) '()))

  (test-case "Clinical Practice Guidelines: periodic, every one a plain repetition of a day"
    (define ts (triggers "hl7.fhir.uv.cpg"))
    (check-equal? (tally ts) '((periodic . 9)))
    (check-equal? (remove-duplicates (map (lambda (t) (interval-seconds (trigger-timing t))) ts)) '(86400))
    ;; so time decides each: due when never considered, not within the day, due a day on
    (for ([t (in-list ts)])
      (check-equal? (list (due? t #f 0) (due? t 0 86399) (due? t 0 86400)) '(#t #f #t)))))
