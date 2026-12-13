#lang racket/base

;;; measure-reports.rkt — Measure evaluation (cql/measure) over two guides' own material, report by
;;; report. The fhir repository's docs/ecosystem-alignment-plan.md, phase E.
;;;
;;;   racket ecosystem/measure-reports.rkt        both comparisons, counted by class
;;;
;;; WHO's immunization guide: 41 proportion measures over the guide's example patients, asked three
;;; ways (each patient, the population, the subject list); truth is the reference engine's kept
;;; answers (measure-evaluate.rkt, asked before this toolkit was).
;;; CPG: nine MeasureReports the guide publishes for its continuous-variable "metric" measures (a
;;; measure observation and nothing else: a patient's weight, urine output, a weight change); truth
;;; is the published report. The measures' library takes an `Encounter` and reads the clock, so a
;;; report is asked with the patient's Encounter and on the day its period ends.
;;;
;;; An Outcome is (outcome set measure asked class detail)
;;;   set    : "who" | "cpg"
;;;   asked  : how it was asked (a report type and subject; a published report's id)
;;;   class  : 'same               the populations' counts and the score are the truth's
;;;          | 'other-context      WHO's IMMZIND44: its library is in `context Immunization`, a
;;;                                 measure of immunization events asked of patients; the reference
;;;                                 engine counts nobody, this toolkit evaluates the definitions
;;;                                 once a patient. Neither is the count of events the measure means.
;;;          | 'published-otherwise CPG's three weight-change reports: the measure's definition is
;;;                                 `"Current Body Weight".value - "Previous Body Weight".value`,
;;;                                 two choices, which the library's own published ELM reads as
;;;                                 Integers — null for the weights, which are Quantities — while
;;;                                 the published reports state −1.4, 1.5 and −1.2 kg/d (a rate the
;;;                                 subtraction of two weights does not have as its unit)
;;;          | 'reference-error    the reference engine gave no report
;;;          | 'differs | 'error
;;;   detail : what differs, as text; "" when nothing does

(require racket/contract racket/list racket/match racket/string
         fhir/r4/schemas fhir/data-source
         (only-in cql/measure evaluate-measure)
         (only-in cql/fhir-values parameters->values)
         (only-in cql/value current-evaluation-time)
         "guides.rkt" "measure-evaluate.rkt")

(provide (struct-out outcome)
         (contract-out
          ;; who-outcomes, cpg-outcomes : -> (listof Outcome) | #f   #f where the guide is not fetched
          ;; (or, for WHO, the truth is not kept)
          [who-outcomes (-> (or/c #f (listof outcome?)))]
          [cpg-outcomes (-> (or/c #f (listof outcome?)))]
          [class-counts (-> (listof outcome?) (listof (cons/c symbol? exact-nonnegative-integer?)))]))

(struct outcome (set measure asked class detail) #:transparent)

(define who-guide "smart.who.int.immunizations")
(define cpg-guide "hl7.fhir.uv.cpg")

;; fetched : guide-name -> (listof resource) | #f
(define (fetched name)
  (define g (findf (lambda (g) (equal? (guide-name g) name)) guides))
  (and g (guide-file g) (map cdr (guide-resources g))))

;; ---- a report, as compared -----------------------------------------------------------------------------
;; A Shape is (listof (list (listof (cons code count)) score)) : a group's populations in order and
;; its score as (value . code) or #f. A number is compared as a number (0 and 0.0 are one score).
(define (population-code p)
  (for/first ([c (in-list (hash-ref (hash-ref p 'code (hasheq)) 'coding '()))]) (hash-ref c 'code #f)))
(define (shape report)
  (for/list ([g (in-list (hash-ref report 'group '()))])
    (list (for/list ([p (in-list (hash-ref g 'population '()))]) (cons (population-code p) (hash-ref p 'count 0)))
          (let ([s (hash-ref g 'measureScore #f)])
            (and s (hash-ref s 'value #f) (cons (hash-ref s 'value) (hash-ref s 'code #f)))))))
(define (same-score? a b)
  (cond [(and a b) (and (= (car a) (car b)) (equal? (cdr a) (cdr b)))]
        [else (not (or a b))]))
(define (same-shape? a b)
  (and (= (length a) (length b))
       (for/and ([x (in-list a)] [y (in-list b)]) (and (equal? (car x) (car y)) (same-score? (cadr x) (cadr y))))))
(define (told v) (if (string? v) v (format "~s" v)))

;; evaluated : thunk -> Shape | string   a report's shape, or the error's message
(define (evaluated thunk)
  (with-handlers ([(lambda (e) #t) (lambda (e) (if (exn? e) (exn-message e) (format "~a" e)))])
    (shape (thunk))))

(define (measure-of resources key value)
  (findf (lambda (r) (and (equal? (hash-ref r 'resourceType #f) "Measure") (equal? (hash-ref r key #f) value))) resources))

;; ---- WHO ---------------------------------------------------------------------------------------------------
(define other-context '("IMMZIND44"))

(define (who-outcomes)
  (define resources (fetched who-guide))
  (define truth (kept-truth))
  (and resources truth
       (parameterize ([current-data-source (resources->data-source resources)])
         (for/list ([q (in-list (questions))] #:when (equal? (question-set q) "who"))
           (define reference (hash-ref (hash-ref truth q (hasheq)) 'ok #f))
           (define ours
             (evaluated (lambda ()
                          (evaluate-measure (measure-of resources 'id (question-measure q)) "2024-01-01" "2024-12-31"
                                            #:subject (and (question-subject q) (string-append "Patient/" (question-subject q)))
                                            #:report-type (question-type q) #:offset 0))))
           (define asked (string-append (question-type q) (if (question-subject q) (string-append " " (question-subject q)) "")))
           (define-values (class detail)
             (cond [(not reference) (values 'reference-error "")]
                   [(string? ours) (values 'error ours)]
                   [(same-shape? ours (shape reference)) (values 'same "")]
                   [(member (question-measure q) other-context) (values 'other-context "")]
                   [else (values 'differs (format "reference ~s ours ~s" (shape reference) ours))]))
           (outcome "who" (question-measure q) asked class detail)))))

;; ---- CPG ---------------------------------------------------------------------------------------------------
;; a report whose measure subtracts two choices, which the published ELM reads as Integers
(define published-otherwise '("chf-scenario1-bodyweight-change1" "chf-scenario1-bodyweight-change2" "chf-scenario1-bodyweight-change3"))

;; encounter-parameter : resources patient-reference -> (hash name -> CqlValue)   the library's
;; `Encounter` parameter: the patient's Encounter in the guide, when there is one
(define (encounter-parameter resources patient)
  (define encounter
    (findf (lambda (r) (and (equal? (hash-ref r 'resourceType #f) "Encounter")
                            (equal? (hash-ref (hash-ref r 'subject (hasheq)) 'reference #f) patient)))
           resources))
  (if encounter
      (parameters->values (hasheq 'resourceType "Parameters" 'parameter (list (hasheq 'name "Encounter" 'resource encounter))))
      (hash)))

(define (cpg-outcomes)
  (define resources (fetched cpg-guide))
  (and resources
       (parameterize ([current-data-source (resources->data-source resources)])
         (for/list ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType #f) "MeasureReport"))
           (define measure (measure-of resources 'url (hash-ref r 'measure)))
           (define period (hash-ref r 'period))
           (define patient (hash-ref (hash-ref r 'subject) 'reference))
           (define ours
             (evaluated (lambda ()
                          (parameterize ([current-evaluation-time (hash-ref period 'end)])
                            (evaluate-measure measure (hash-ref period 'start) (hash-ref period 'end) #:subject patient
                                              #:parameters (encounter-parameter resources patient) #:offset 0)))))
           (define-values (class detail)
             (cond [(string? ours) (values 'error ours)]
                   [(same-shape? ours (shape r)) (values 'same "")]
                   ;; named only while it is what the published ELM gives: nothing observed
                   [(and (member (hash-ref r 'id) published-otherwise) (equal? ours '(((("measure-observation" . 0)) #f))))
                    (values 'published-otherwise "")]
                   [else (values 'differs (format "published ~s ours ~s" (shape r) ours))]))
           (outcome "cpg" (hash-ref measure 'id) (hash-ref r 'id) class detail)))))

;; ---- counting ----------------------------------------------------------------------------------------------
(define (class-counts outcomes)
  (define counts (for/fold ([h (hasheq)]) ([o (in-list outcomes)]) (hash-update h (outcome-class o) add1 0)))
  (sort (hash->list counts) > #:key cdr))

(module+ main
  (for ([name (in-list '("WHO's immunization measures, against the reference engine" "CPG's published reports"))]
        [outcomes (in-list (list (who-outcomes) (cpg-outcomes)))])
    (cond
      [(not outcomes) (printf "~a: not fetched\n" name)]
      [else
       (printf "~a: ~a asked\n" name (length outcomes))
       (for ([c (in-list (class-counts outcomes))]) (printf "  ~a ~a\n" (cdr c) (car c)))
       (for ([o (in-list outcomes)] #:when (memq (outcome-class o) '(differs error)))
         (printf "    ~a ~a: ~a\n" (outcome-measure o) (outcome-asked o) (told (outcome-detail o))))])))

(module+ test
  (require rackunit)
  (define (report populations score)
    (hasheq 'group (list (let ([g (hasheq 'population (for/list ([p (in-list populations)])
                                                         (hasheq 'code (hasheq 'coding (list (hasheq 'code (car p)))) 'count (cdr p))))])
                           (if score (hash-set g 'measureScore score) g)))))
  ;; a score is compared as a number, with its unit
  (check-true (same-shape? (shape (report '(("numerator" . 0)) (hasheq 'value 0)))
                           (shape (report '(("numerator" . 0)) (hasheq 'value 0.0)))))
  (check-false (same-shape? (shape (report '(("numerator" . 0)) (hasheq 'value 96 'code "kg")))
                            (shape (report '(("numerator" . 0)) (hasheq 'value 96 'code "g")))))
  (check-false (same-shape? (shape (report '(("numerator" . 1)) #f)) (shape (report '(("numerator" . 0)) #f))))
  (check-false (same-shape? (shape (report '(("numerator" . 1)) #f)) (shape (report '(("numerator" . 1)) (hasheq 'value 1)))))
  (check-equal? (class-counts (list (outcome "who" "m" "a" 'same "") (outcome "who" "m" "b" 'same "") (outcome "who" "n" "a" 'differs "x")))
                '((same . 2) (differs . 1))))
