#lang racket/base

;;; forms-populate-test.rkt — `Questionnaire/$populate` over the published forms (forms-populate.rkt):
;;; beside the reference engine's kept answers, against what the written data must give, and on
;;; the guide's own example of map-based population.

(module+ test
  (require rackunit racket/list "forms-populate.rkt" "guides.rkt" "forms.rkt")
  (define fs (and (andmap (lambda (n) (guide-file (guide-named n))) form-guides) (findings)))
  (cond
    [(not fs) (printf "forms-populate-test: the form guides are not fetched, or the reference's answers are not kept: skipped\n")]
    [else
     (define (of class) (filter (lambda (f) (eq? (finding-class f) class)) fs))
     (define (by-cause class cause) (count (lambda (f) (eq? (finding-cause f) cause)) (of class)))
     (printf "populate: ~a answers the same as the reference engine's, ~a only here, ~a only there, ~a otherwise\n"
             (length (of 'same)) (length (of 'here-only)) (length (of 'there-only)) (length (of 'differs)))

     (test-case "beside the reference engine: its answers are given, but for the differences named"
       (check-true (>= (length (of 'same)) 21))
       (check-equal? (length (of 'differs)) 0)
       ;; the one form that names a StructureMap: the map takes precedence (the guide), the
       ;; reference engine answers two items by their expressions
       (check-equal? (length (of 'there-only)) 2)
       (check-equal? (by-cause 'there-only 'map-precedence) 2)
       (for ([f (in-list (append (of 'there-only) (of 'differs)))])
         (check-not-false (finding-cause f) (format "~a ~a has no cause" (question-form (finding-question f)) (path-text (finding-path f))))))

     (test-case "what only this toolkit answers is answered by a mechanism of the guide"
       ;; the reference engine compiles FHIRPath as CQL and runs no query (reference/README.md, note 4)
       (for ([f (in-list (of 'here-only))])
         (check-not-false (finding-cause f) (format "~a ~a: no mechanism of the form answers it" (question-form (finding-question f)) (path-text (finding-path f)))))
       (check-true (>= (by-cause 'here-only 'population-context) 11))
       (check-true (>= (by-cause 'here-only 'initial-expression) 7))
       (check-true (>= (by-cause 'here-only 'observation) 5))
       (check-true (>= (by-cause 'here-only 'calculated) 1)))

     (test-case "what the written data must give (forms-data/population.json)"
       (define ours (populated))
       (define (answers form)
         (for/list ([a (in-list (answers-of (car (hash-ref ours (question "hl7.fhir.uv.sdc" form)))))])
           (cons (path-links (answered-path a)) (cdr (answered-value a)))))
       (define (at form . links) (for/list ([a (in-list (answers form))] #:when (equal? (car a) links)) (cdr a)))
       (define panel "questionnaire-sdc-profile-example-weight-height-tracking-panel")
       ;; observation-based: the latest FINAL weight of the subject, within the year — not the later
       ;; preliminary one, not the one with a focus, not another patient's
       (check-equal? (at panel "/29463-7") '(72.0))
       ;; the height recorded in the item's unit, and the body-mass index calculated from the two
       (check-equal? (at panel "/8302-2") '(65))
       (check-equal? (at panel "/39156-5") '(26.4))
       ;; a query as a population context: the patient's related persons, not another patient's
       (check-equal? (at "demographics" "relative" "relative.id") '("rp-carl" "rp-dana"))
       (check-equal? (at "demographics" "patient.name" "patient.name.given") '("Ann" "Marie" "Ann"))
       ;; a context of one value: the home address, not the work one
       (check-equal? (at "questionnaire-sdc-profile-example-form-behavior" "4" "4.6" "4.6.3") '("York"))
       ;; two launch contexts
       (check-equal? (at "questionnaire-sdc-test-fhirpath-prepop-initialexpression" "grp" "provider-details" "provider-name") '("Drew Ng"))
       ;; a non-repeating item two values were found for is not answered, and that is said
       (check-equal? (at "questionnaire-sdc-test-fhirpath-prepop-initialexpression" "grp" "part-details" "contact-number") '())
       (check-true (for/or ([i (in-list (cdr (hash-ref ours (question "hl7.fhir.uv.sdc" "questionnaire-sdc-test-fhirpath-prepop-initialexpression"))))])
                     (regexp-match? #rx"'contact-number' does not repeat and 2 values" i))))

     (test-case "the guide's own example of map-based population"
       ;; its map over its published Bundle of query results, beside the response it publishes: of
       ;; 11 answers 7 are the same. The other four are the published response's own: the map
       ;; writes a medication's status as `c('…medication-status', status)`, a Coding, and the
       ;; published response holds the text "active" (three answers); and its first medication is
       ;; a `medicationReference`, which has neither the `text` nor the `coding` the map reads,
       ;; where the published response gives it the third medication's name.
       (define m (map-outcome))
       (check-equal? (map length m) '(7 0 1 3))
       (check-equal? (map path-text (caddr m)) '("grp.0 > meds.0 > med-name.0"))
       (check-true (andmap (lambda (p) (equal? (last (path-links p)) "med-status")) (cadddr m)))
       ;; and end to end: the form's queries asked of a store, their results given to the map
       (define t (map-through-operation))
       (check-equal? (length (cadr t)) 10)
       (check-equal? (cadr t) (car t))
       (check-equal? (caddr t) '()))]))
