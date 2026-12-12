#lang racket/base

;;; library-elm-test.rkt — a published Library run from its PUBLISHED ELM (application/elm+json, the
;;; reference translator's, read by cql/elm/read) answers what it answers from its CQL. The fhir
;;; repository's docs/ecosystem-alignment-plan.md, phase C.
;;;
;;; For each guide that publishes ELM JSON beside its CQL (the CQL IG and CDC's opioid guide; WHO's
;;; publishes none), every Library of the guide's content that carries ELM JSON has its CQL taken
;;; out, so it and every Library it includes are held by their ELM alone; Library/$evaluate is
;;; then asked for each case of library-evaluate.rkt (the guide's example patient, private
;;; definitions too, at the instant the reference engine was asked) and compared, definition by
;;; definition in that module's normal form, with the answer from the CQL. No translator of this
;;; toolkit is in the ELM route: what runs is the reference translator's output.
;;;
;;; A guide that is not fetched is skipped.

(module+ test
  (require rackunit racket/list racket/string
           fhir/r4/schemas fhir/context fhir/data-source fhir/operation
           cql/operations (only-in cql/value current-evaluation-time)
           "guides.rkt" "expressions.rkt" "library-evaluate.rkt")

  (define asked (let ([t (kept-truth)]) (if t (car t) "2026-12-12T18:47:27Z")))
  (define (elm-json? c) (string-prefix? (hash-ref c 'contentType "") "application/elm+json"))
  (define (cql? c) (string-prefix? (hash-ref c 'contentType "") "text/cql"))
  ;; by-elm : Library -> Library   without its CQL, when it carries ELM JSON
  (define (by-elm l)
    (if (ormap elm-json? (hash-ref l 'content '()))
        (hash-set l 'content (filter (lambda (c) (not (cql? c))) (hash-ref l 'content)))
        l))

  ;; expected : guide -> (list cases definitions)   floors
  (define expected (hash "hl7.fhir.uv.cql" (list 9 270) "fhir.cdc.opioid-cds-r4" (list 27 264)))

  (for ([(name spec) (in-hash expected)])
    (define g (guide-named name))
    (cond
      [(not (guide-file g)) (printf "  ~a: not fetched, skipped\n" name)]
      [else
       (define ds (context-data (guide-content g)))
       (define libraries ((data-source-all ds) "Library"))
       (define elm-ds (layered-data-source (resources->data-source (map by-elm libraries)) ds))
       (define (evaluated data library patient)
         (parameterize ([current-data-source data] [current-evaluation-time asked])
           (normal (apply-operation "Library/$evaluate" #:url (hash-ref library 'url)
                                    #:subject (format "Patient/~a" patient) #:includePrivate #t))))
       (define-values (ran same differing)
         (for/fold ([ran 0] [same 0] [differing '()])
                   ([c (in-list (cases))] #:when (equal? (case-guide c) name))
           (define library (findf (lambda (l) (equal? (hash-ref l 'id #f) (case-library c))) libraries))
           (cond
             [(not (ormap elm-json? (hash-ref library 'content '()))) (values ran same differing)]
             [else
              (define from-cql (evaluated ds library (case-patient c)))
              (define from-elm (evaluated elm-ds library (case-patient c)))
              (define names (remove-duplicates (append (hash-keys from-cql) (hash-keys from-elm))))
              (define off (filter (lambda (n) (not (equal? (hash-ref from-cql n #f) (hash-ref from-elm n #f)))) names))
              (values (add1 ran) (+ same (- (length names) (length off)))
                      (append (map (lambda (n) (format "~a ~a" (case-library c) n)) off) differing))])))
       (printf "  ~a: ~a Libraries run from their published ELM, ~a definitions the same as from their CQL, ~a differ\n"
               name ran same (length differing))
       (test-case (format "~a: from the published ELM as from the CQL" name)
         (check-equal? differing '())
         (check-true (>= ran (first spec)) (format "~a Libraries run" ran))
         (check-true (>= same (second spec)) (format "~a definitions the same" same)))])))
