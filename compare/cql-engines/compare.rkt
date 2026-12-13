#lang racket/base

;;; compare.rkt — cql against cqf-fhir-cr and cql-execution over every case of the 71 eCQMs of
;;; ecqm-content-qicore-2024: which engine gives MADiE's populations, and how long a case takes.
;;; The method is README.md (written before any scored run).
;;;
;;;   racket compare.rkt OUT [measure …]
;;;
;;; OUT/js/<measure>.jsonl is what run-js.sh had cql-execution print. This module asks cql in this
;;; process and cqf-fhir-cr through ../../ecosystem/reference (one JVM a measure, its repository
;;; and compiled libraries reused across the measure's cases). It writes OUT/cases.json (every
;;; case, every engine: right or not, first and warm milliseconds) and prints the comparison.
;;;
;;; An Answer is (answer pops first warm):
;;;   pops    (listof (hash code -> count)), one a group, measure observations left out; or a
;;;           String, why the engine gave none
;;;   first   ms, the first evaluation of the case (for a measure's first case: what the engine
;;;           compiles, included)
;;;   warm    ms, the second evaluation of the case, in the same process

(require racket/list racket/string racket/match racket/math racket/format json
         fhir/data-source
         (only-in cql/measure measure-results)
         cql/scoring
         (only-in cql/value cql-null)
         "../../ecosystem/ecqm.rkt"
         "../../ecosystem/reference.rkt"
         (only-in "../../ecosystem/ecqm-cases.rkt" expected-groups cases-source computed-groups))

(provide (struct-out answer) right? js-answers ours-answers reference-answers)

(struct answer (pops first warm) #:transparent)

(define (now) (current-inexact-monotonic-milliseconds))
(define (message e) (if (exn? e) (exn-message e) (format "~a" e)))

;; right? : (listof (hash code -> count)) Answer -> Boolean   every group the expected report states
(define (right? expected a)
  (define pops (answer-pops a))
  (and (list? pops) (<= (length expected) (length pops))
       (for/and ([e (in-list expected)] [p (in-list pops)]) (equal? e p))))

;; expected : Case -> (listof (hash code -> count))   MADiE's
(define (expected c) (map car (expected-groups (ecqm-case-report c))))

;; ---- cql (this family's) -------------------------------------------------------------------------
;; ours-answers : name -> (hash patient -> Answer)
(define (ours-answers name)
  (define measure (ecqm-measure name))
  (define cases (ecqm-cases name))
  (define-values (start end) (ecqm-period name))
  (parameterize ([current-data-source (cases-source cases)])
    (for/hash ([c (in-list cases)])
      (define period (hash-ref (ecqm-case-report c) 'period))
      (define (once)
        (define t0 (now))
        (define pops
          (with-handlers ([(lambda (e) (not (exn:break? e))) message])
            (define-values (groups results)
              (measure-results measure (hash-ref period 'start start) (hash-ref period 'end end)
                               #:subject (string-append "Patient/" (ecqm-case-patient c)) #:offset 0))
            (map car (computed-groups groups (cdar results)))))
        (values pops (- (now) t0)))
      (define-values (_ first) (once))
      (define-values (pops warm) (once))
      (values (ecqm-case-patient c) (answer pops first warm)))))

;; ---- cqf-fhir-cr ---------------------------------------------------------------------------------
(define (code-of p) (for/first ([c (in-list (hash-ref (hash-ref p 'code (hasheq)) 'coding '()))]) (hash-ref c 'code #f)))

;; reference-answers : name -> (hash patient -> Answer)   each case asked twice
(define (reference-answers name)
  (define cases (ecqm-cases name))
  (define-values (start end) (ecqm-period name))
  (define sources (map path->string (list (ecqm-library-directory) (ecqm-measure-file name) (ecqm-valueset-directory)
                                          (ecqm-flat-directory name))))
  (define (command c)
    (define period (hash-ref (ecqm-case-report c) 'period))
    (hasheq 'op "measure-evaluate" 'repository sources 'reuse #t 'timing #t
            'measure (string-append "Measure/" name)
            'periodStart (hash-ref period 'start start) 'periodEnd (hash-ref period 'end end)
            'reportType "subject" 'subject (string-append "Patient/" (ecqm-case-patient c))))
  (define answers (ask-reference (append (map command cases) (map command cases))))
  (define-values (firsts warms) (split-at answers (length cases)))
  (define (call-ms a) (/ (hash-ref a 'callUs 0) 1000.0))
  (define (pops-of a)
    (define r (hash-ref a 'ok #f))
    (cond [(not r) (format "~a" (hash-ref (hash-ref a 'error (hasheq)) 'message "no answer"))]
          [(not (equal? (hash-ref r 'status #f) "complete")) (format "status ~a" (hash-ref r 'status #f))]
          [else (for/list ([g (in-list (hash-ref r 'group '()))])
                  (for/hash ([p (in-list (hash-ref g 'population '()))]
                             #:unless (regexp-match? #rx"observation" (or (code-of p) "")))
                    (values (code-of p) (hash-ref p 'count 0))))]))
  (for/hash ([c (in-list cases)] [f (in-list firsts)] [w (in-list warms)])
    (values (ecqm-case-patient c) (answer (pops-of w) (call-ms f) (call-ms w)))))

;; ---- cql-execution -------------------------------------------------------------------------------
;; js-answers : OUT name -> (hash case-directory-name -> Answer) | #f   what run_cqljs.js printed,
;; the criteria values made populations by the scoring rules cql uses
(define (js-answers out name)
  (define f (build-path out "js" (string-append name ".jsonl")))
  (and (file-exists? f)
       (let* ([lines (for/list ([l (in-lines (open-input-file f))] #:unless (equal? l "")) (string->jsexpr l))]
              [cases (filter (lambda (j) (hash-has-key? j 'case)) lines)]
              [timings (for/first ([j (in-list lines)] #:when (hash-has-key? j 'timings)) (hash-ref j 'timings))]
              [groups (measure-groups (ecqm-measure name))])
         (if (not timings)
             (for/hash ([j (in-list cases)]) (values (hash-ref j 'case) (answer "the run did not finish" +nan.0 +nan.0)))
             (for/hash ([j (in-list cases)] [first (in-list (hash-ref timings 'first))] [warm (in-list (hash-ref timings 'warm))])
               (values (hash-ref j 'case) (answer (js-populations groups (hash-ref j 'criteria)) first warm)))))))

;; js-populations : (listof GroupDef) (hash name -> Summary) -> pops | String
(define (js-populations groups raw)
  (define (value-of criteria)
    (define e (hash-ref criteria 'expression #f))
    (define v (hash-ref raw (string->symbol (or e "")) (lambda () 'absent)))
    (match v
      ['absent (lambda _ cql-null)]          ; a measure observation's function, or a stratifier
      [(? boolean?) v]
      [(== (json-null)) cql-null]
      [(? list?) v]
      [(hash-table ('error msg)) (raise (format "~a: ~a" e msg))]
      [_ v]))
  (with-handlers ([string? values])
    (for/list ([g (in-list groups)])
      (define t (subject-result-whole (group-subject-result g value-of)))
      (for/hash ([p (in-list (group-def-populations g))] [n (in-list (tally-counts t))]) (values (pop-def-code p) n)))))

;; ---- the comparison ------------------------------------------------------------------------------
(define (median xs) (if (null? xs) +nan.0 (let ([s (sort xs <)] [n (length xs)])
                                             (if (odd? n) (list-ref s (quotient n 2)) (/ (+ (list-ref s (sub1 (quotient n 2))) (list-ref s (quotient n 2))) 2)))))
(define (percentile xs q) (if (null? xs) +nan.0 (list-ref (sort xs <) (min (sub1 (length xs)) (exact-floor (* q (length xs)))))))
(define (ms x) (cond [(nan? x) "—"] [(< x 10) (~r x #:precision 2)] [(< x 100) (~r x #:precision 1)] [else (~r x #:precision 0)]))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (when (null? args) (raise-user-error 'compare "usage: racket compare.rkt OUT [measure …]"))
  (define out (car args))
  (define measures (if (null? (cdr args)) (ecqm-measures) (cdr args)))
  (unless (reference-ready?) (raise-user-error 'compare "the reference engine is not built: ecosystem/reference/build.sh fetch"))
  (define rows
    (for/list ([m (in-list measures)] [i (in-naturals 1)])
      (define cases (ecqm-cases m))
      (define ours (ours-answers m))
      (define ref (with-handlers ([exn:fail? (lambda (e) (eprintf "~a: reference: ~a\n" m (exn-message e)) (hash))])
                    (reference-answers m)))
      (define js (or (js-answers out m) (hash)))
      (define (row-of c)
        (define dir (let-values ([(_b n _d) (split-path (ecqm-case-directory c))]) (path->string n)))
        (define e (expected c))
        (define (entry a) (if a (hasheq 'right (right? e a) 'first (answer-first a) 'warm (answer-warm a)
                                        'why (if (string? (answer-pops a)) (answer-pops a) (json-null)))
                              (hasheq 'right #f 'first (json-null) 'warm (json-null) 'why "not asked")))
        (hasheq 'measure m 'case dir 'patient (ecqm-case-patient c)
                'cql (entry (hash-ref ours (ecqm-case-patient c) #f))
                'cqf-fhir-cr (entry (hash-ref ref (ecqm-case-patient c) #f))
                'cql-execution (entry (hash-ref js dir #f))))
      (define rs (map row-of cases))
      (define (right engine) (count (lambda (r) (hash-ref (hash-ref r engine) 'right)) rs))
      (eprintf "~a/~a ~a: ~a cases; right cql ~a, cqf-fhir-cr ~a, cql-execution ~a\n" i (length measures) m (length rs)
               (right 'cql) (right 'cqf-fhir-cr) (right 'cql-execution))
      rs))
  (define all (append* rows))
  (call-with-output-file (build-path out "cases.json") #:exists 'truncate
    (lambda (o) (write-json all o)))
  (define engines '(cql cqf-fhir-cr cql-execution))
  (define (times engine key)
    (for*/list ([r (in-list all)] [v (in-value (hash-ref (hash-ref r engine) key))] #:when (real? v)) v))
  (define (first-of-measure engine)
    (for*/list ([rs (in-list rows)] #:when (pair? rs) [v (in-value (hash-ref (hash-ref (car rs) engine) 'first))] #:when (real? v)) v))
  (printf "~a cases of ~a measures\n\n" (length all) (length rows))
  (printf "| engine | right | warm per case, median | 90th percentile | all cases, warm | a measure's first case, median |\n")
  (printf "|---|---|---|---|---|---|\n")
  (for ([e (in-list engines)])
    (define w (times e 'warm))
    (printf "| ~a | ~a | ~a ms | ~a ms | ~a s | ~a ms |\n" e
            (count (lambda (r) (hash-ref (hash-ref r e) 'right)) all)
            (ms (median w)) (ms (percentile w 0.9)) (~r (/ (apply + w) 1000) #:precision 1) (ms (median (first-of-measure e)))))
  (printf "\nWarm, per case, as a multiple of cql's (median over the cases all three answered):\n")
  (for ([e (in-list (cdr engines))])
    (define ratios (for*/list ([r (in-list all)]
                               [a (in-value (hash-ref (hash-ref r 'cql) 'warm))] [b (in-value (hash-ref (hash-ref r e) 'warm))]
                               #:when (and (real? a) (real? b) (> a 0) (not (nan? b))))
                     (/ b a)))
    (printf "  ~a: ~ax\n" e (~r (median ratios) #:precision 1)))
  (printf "\nRight by measure (cql / cqf-fhir-cr / cql-execution of cases):\n")
  (for ([rs (in-list rows)] #:when (pair? rs))
    (define (right e) (count (lambda (r) (hash-ref (hash-ref r e) 'right)) rs))
    (printf "  ~a: ~a / ~a / ~a of ~a\n" (hash-ref (car rs) 'measure) (right 'cql) (right 'cqf-fhir-cr) (right 'cql-execution) (length rs))))
