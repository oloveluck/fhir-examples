#lang racket/base

;;; ecqm-cases.rkt — Measure evaluation (cql/measure) held to the eCQM content's own expected
;;; results: every test case of the 71 measures of ecqm-content-qicore-2024 (ecqm.rkt), each case's
;;; populations and measure observations against the individual MeasureReport MADiE exported with
;;; it. The fhir repository's docs/ecosystem-alignment-plan.md, phase E.
;;;
;;;   racket ecosystem/ecqm-cases.rkt [measure …]     the count by measure, each difference shown
;;;
;;; How a case is evaluated: as MADiE evaluates it. A case is one patient's record, so every
;;; resource of the case is the patient's, whatever its subject says (some name `Patient/Patient-1`,
;;; MADiE's id before export); the Measurement Period is the expected report's, whole days at UTC.
;;; The measure's Libraries (their CQL), and the value sets with their expansions, are the content's.
;;;
;;; What is compared, group by group:
;;;   populations    code -> count, as the report states them (an episode-based measure counts
;;;                  episodes)
;;;   observations   MADiE writes each measure observation as a population entry coded
;;;                  `<population>-observation` whose `count` is the observed VALUE; they are
;;;                  compared as the values observed of each population, in any order
;;; An Outcome is (outcome measure case name class detail reference). `reference` is what the
;;; reference engine made of the case: 'agrees (MADiE's populations), 'differs, 'raises (no report).
;;; Its class is 'same, or why it is not:
;;;   'subsecond      the same once a time written to the second and one written to the millisecond
;;;                   are compared as separate precisions (cql's `current-subsecond-precision`
;;;                   'distinct: three of HL7's suite's tests, and the reference engine). cql follows
;;;                   CQL's text: one decimal precision, for comparisons and durations alike. MADiE's
;;;                   engine (cql-execution) reads them as one in a duration and as two in a comparison.
;;;   'no-value-set   the case needs a value set the content does not carry (cql raises: a value
;;;                   set that is not there is never "no member")
;;;   'as-reference   not MADiE's answer, and the reference engine's (cqf-fhir-cr, asked before:
;;;                   measure-evaluate.rkt) population for population
;;;   'differs | 'error   none of those: read one by one, and named in the test

(require racket/contract racket/list racket/string racket/match json
         fhir/r4/schemas fhir/data-source fhir/operation
         (only-in cql/measure measure-results)
         cql/scoring
         (only-in cql/fhir-values value->fhir-json)
         (only-in cql/interp/compare current-subsecond-precision)
         "ecqm.rkt" (only-in "measure-evaluate.rkt" kept-truth question))

(provide (struct-out outcome)
         (contract-out
          [measure-outcomes (-> string? (listof outcome?))]
          [expected-groups (-> hash? list?)]
          ;; what compare/cql-engines asks too
          [cases-source (-> (listof ecqm-case?) data-source?)]
          [computed-groups (-> list? list? list?)]))

(struct outcome (measure case name class detail reference) #:transparent)

(define (read-directory dir)
  (for/list ([f (in-list (sort (map path->string (directory-list dir)) string<?))] #:when (regexp-match? #rx"[.]json$" f))
    (call-with-input-file (build-path dir f) read-json)))

;; the content every measure shares: its Libraries and value sets, read once
(define shared
  (let ([made #f])
    (lambda ()
      (unless made
        (set! made (resources->data-source (append (read-directory (ecqm-library-directory)) (read-directory (ecqm-valueset-directory))))))
      made)))

;; cases-source : (listof Case) -> data-source   every case's resources; a patient's are its case's
(define (cases-source cases)
  (define by-case
    (for/hash ([c (in-list cases)])
      (values (ecqm-case-patient c)
              (filter (lambda (r) (not (equal? (hash-ref r 'resourceType #f) "MeasureReport"))) (read-directory (ecqm-case-directory c))))))
  (define content (shared))
  (define (of-type rs type) (filter (lambda (r) (equal? (hash-ref r 'resourceType #f) type)) rs))
  (data-source
   (lambda (type)
     (append (for*/list ([c (in-list cases)] [r (in-list (of-type (hash-ref by-case (ecqm-case-patient c)) type))]) r)
             ((data-source-all content) type)))
   (lambda (type id)
     (or (for*/first ([c (in-list cases)] [r (in-list (hash-ref by-case (ecqm-case-patient c)))]
                      #:when (and (equal? (hash-ref r 'resourceType #f) type) (equal? (hash-ref r 'id #f) id)))
           r)
         ((data-source-read content) type id)))
   (lambda (type pid) (of-type (hash-ref by-case pid '()) type))
   #f))

;; ---- what a report expects --------------------------------------------------------------------------
(define (code-of p) (for/first ([c (in-list (hash-ref (hash-ref p 'code (hasheq)) 'coding '()))]) (hash-ref c 'code #f)))

;; expected-groups : MeasureReport -> (listof (cons populations observations))   a group's
;; populations as code -> count, its observations as population code -> the values, sorted
(define (expected-groups report)
  (for/list ([g (in-list (hash-ref report 'group '()))])
    (define-values (observed plain)
      (partition (lambda (p) (regexp-match? #rx"-observation$" (or (code-of p) ""))) (hash-ref g 'population '())))
    (cons (for/hash ([p (in-list plain)]) (values (code-of p) (hash-ref p 'count 0)))
          (for/fold ([h (hash)]) ([p (in-list observed)])
            (hash-update h (regexp-replace #rx"-observation$" (code-of p) "")
                         (lambda (vs) (sort (cons (hash-ref p 'count 0) vs) <)) '())))))

;; number-of : an observed value -> number   a Quantity's value, a number itself
(define (number-of v)
  (match (value->fhir-json v)
    [(list (? real? n)) n]
    [(list (? hash? q)) (hash-ref q 'value v)]
    [_ v]))

;; computed-groups : (listof GroupDef) (listof SubjectResult) -> the same shape
(define (computed-groups groups results)
  (for/list ([g (in-list groups)] [r (in-list results)])
    (define t (subject-result-whole r))
    (cons (for/hash ([p (in-list (group-def-populations g))] [c (in-list (tally-counts t))]) (values (pop-def-code p) c))
          (for/fold ([h (hash)]) ([o (in-list (group-def-observations g))] [vs (in-list (tally-values t))] #:when (pair? vs))
            (define target (for/first ([p (in-list (group-def-populations g))] #:when (equal? (pop-def-id p) (obs-def-target o))) (pop-def-code p)))
            (hash-update h (or target "measure") (lambda (had) (sort (append (map number-of vs) had) <)) '())))))

(define (same-numbers? a b) (and (= (length a) (length b)) (andmap (lambda (x y) (and (real? x) (real? y) (= x y))) a b)))
;; same-groups? : expected computed -> boolean   group by group, in the Measure's order, for as many
;; groups as the expected report states (MADiE's report of a case in no initial population of a
;; measure of two groups states one: seven cases of CMS1028)
(define (same-groups? expected computed)
  (and (<= (length expected) (length computed))
       (for/and ([e (in-list expected)] [c (in-list computed)])
         (and (equal? (car e) (car c))
              (equal? (sort (hash-keys (cdr e)) string<?) (sort (hash-keys (cdr c)) string<?))
              (for/and ([(k vs) (in-hash (cdr e))]) (same-numbers? vs (hash-ref (cdr c) k)))))))

;; reference-populations : measure patient -> (listof (hash code -> count)) | #f   what the reference
;; engine answered for the case (its observation entries left out: it writes them its own way), #f
;; when it raised or was not asked
(define truth (let ([t #f]) (lambda () (unless t (set! t (kept-truth))) t)))
(define (reference-populations measure patient)
  (define report (hash-ref (hash-ref (truth) (question "ecqm" measure "subject" patient) (hasheq)) 'ok #f))
  (and report (equal? (hash-ref report 'status #f) "complete")
       (for/list ([g (in-list (hash-ref report 'group '()))])
         (for/hash ([p (in-list (hash-ref g 'population '()))]
                    #:unless (regexp-match? #rx"observation" (or (code-of p) "")))
           (values (code-of p) (hash-ref p 'count 0))))))

;; measure-outcomes : name -> (listof Outcome)   every case of a measure
(define (measure-outcomes name)
  (define measure (ecqm-measure name))
  (define cases (ecqm-cases name))
  (define-values (start end) (ecqm-period name))
  (define (message e) (if (exn? e) (exn-message e) (format "~a" e)))
  ;; computed : Case -> groups | message   the case evaluated
  (define (computed c)
    (define period (hash-ref (ecqm-case-report c) 'period))
    (with-handlers ([(lambda (e) (not (exn:break? e))) message])
      (define-values (groups results)
        (measure-results measure (hash-ref period 'start start) (hash-ref period 'end end)
                         #:subject (string-append "Patient/" (ecqm-case-patient c)) #:offset 0))
      (computed-groups groups (cdar results))))
  (parameterize ([current-data-source (cases-source cases)])
    (for/list ([c (in-list cases)])
      (define expected (expected-groups (ecqm-case-report c)))
      (define ours (computed c))
      (define theirs (reference-populations name (ecqm-case-patient c)))
      (define (answer class detail)
        (outcome name (ecqm-case-id c) (ecqm-case-name c) class detail
                 (cond [(not theirs) 'raises] [(equal? theirs (map car expected)) 'agrees] [else 'differs])))
      (define (detail) (if (string? ours) ours (format "expected ~s\n          computed ~s" expected ours)))
      (cond
        [(and (list? ours) (same-groups? expected ours)) (answer 'same #f)]
        [(let ([other (parameterize ([current-subsecond-precision 'distinct]) (computed c))])
           (and (list? other) (same-groups? expected other)))
         (answer 'subsecond (detail))]
        [(and (string? ours) (regexp-match #rx"value set ([^ ]+) is not available" ours))
         => (lambda (m) (if (content-value-set? (cadr m)) (answer 'error ours) (answer 'no-value-set ours)))]
        [(and (list? ours) (equal? (map car ours) theirs))
         (answer 'as-reference (detail))]
        [else (answer (if (string? ours) 'error 'differs) (detail))]))))

;; content-value-set? : url -> boolean   the content carries a ValueSet of that url
(define (content-value-set? url)
  (for/or ([v (in-list ((data-source-all (shared)) "ValueSet"))]) (equal? (hash-ref v 'url #f) url)))

(module+ main
  (define asked (vector->list (current-command-line-arguments)))
  (unless (ecqm-ready?) (raise-user-error 'ecqm-cases "the eCQM content is not fetched: racket ecosystem/ecqm.rkt"))
  (define classes (make-hash))
  (define-values (total whole)
    (for/fold ([total 0] [whole 0]) ([m (in-list (if (null? asked) (ecqm-measures) asked))])
      (define os (measure-outcomes m))
      (define n (count (lambda (o) (eq? (outcome-class o) 'same)) os))
      (printf "~a: ~a/~a\n" m n (length os))
      (for ([o (in-list os)])
        (hash-update! classes (outcome-class o) add1 0)
        (hash-update! classes (case (outcome-reference o) [(differs) 'differs*] [else (outcome-reference o)]) add1 0)
        (unless (eq? (outcome-class o) 'same)
          (printf "    ~a ~a (~a)\n          ~a\n" (outcome-class o) (outcome-name o) (outcome-case o)
                  (let ([d (outcome-detail o)]) (if (> (string-length d) 900) (substring d 0 900) d)))))
      (flush-output)
      (values (+ total (length os)) (+ whole (if (= n (length os)) 1 0)))))
  (printf "~a of ~a cases the same; ~a measures with every case\n" (hash-ref classes 'same 0) total whole)
  (for ([k (in-list '(subsecond no-value-set as-reference differs error))])
    (printf "  ~a ~a\n" (hash-ref classes k 0) k))
  (printf "the reference engine: MADiE's populations for ~a cases, others for ~a, no report for ~a\n"
          (hash-ref classes 'agrees 0) (hash-ref classes 'differs* 0) (hash-ref classes 'raises 0)))
