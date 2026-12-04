#lang racket/base

;;; compare.rkt — cql against fhir4ds on the QI-Core 2024 measures' MADiE cases (README.md).
;;;
;;;   racket compare.rkt <qicore-2024 dir> <out dir> <copies>
;;;
;;; Runs cql here (each case, then every case of a measure copied <copies> times into one
;;; population), reads what run_fhir4ds.py wrote for fhir4ds (<out>/fhir4ds-cases.json,
;;; <out>/fhir4ds-scale-<copies>.json), scores both against each case's MeasureReport, prints the
;;; tables and writes <out>/comparison.json.
;;;
;;; Data:
;;;   A Case is (case measure id name resources expected period)
;;;     resources : (listof jsexpr)   the case's files but its MeasureReport
;;;     expected  : (hash code -> count)  the MeasureReport's first group
;;;     period    : (cons start end)  ISO dates
;;;   An Answer is (hash code -> count) | string   populations, or why there are none

(require racket/list racket/string racket/file racket/match racket/format json
         (only-in cql/parser/parse parse-cql parse-cql-expr)
         (only-in cql/compile compile-expr)
         (only-in cql/interp eval-elm make-ienv)
         (only-in cql/error cql-error? cql-error-string)
         (only-in cql/value current-evaluation-offset)
         cql/run
         (only-in cql/population population-populations)
         (only-in fhir/result/result ok? ok-value))

(struct case (measure id name resources expected period) #:transparent)

(define libraries "elm-corpus/ecqm-content-qicore-2024")

;; read-cases : root -> (listof Case)   every case of every measure, in measure and case-id order
(define (read-cases root)
  (for*/list ([mfile (in-list (sorted-names (build-path root "measure")))]
              [m (in-value (path->string (path-replace-extension mfile #"")))]
              [names (in-value (case-names (build-path root "tests" m "README.txt")))]
              [c (in-list (sorted-names (build-path root "tests" m)))]
              #:when (directory-exists? (build-path root "tests" m c)))
    (define files (for/list ([f (in-list (sorted-names (build-path root "tests" m c)))]
                             #:when (regexp-match? #rx"[.]json$" f))
                    (call-with-input-file (build-path root "tests" m c f) read-json)))
    (define-values (reports resources) (partition (lambda (r) (equal? (hash-ref r 'resourceType #f) "MeasureReport")) files))
    (define mr (car reports))
    (case m c (hash-ref names c c) (own-patient resources) (report-populations mr)
      (cons (hash-ref (hash-ref mr 'period) 'start) (hash-ref (hash-ref mr 'period) 'end)))))

(define (sorted-names dir) (sort (map path->string (directory-list dir)) string<?))

;; own-patient : (listof jsexpr) -> (listof jsexpr)   the case's references to another patient made
;; references to its own (README: MADiE evaluates every resource of a case for the case's patient;
;; some name `Patient/Patient-1`). The same rule as run_fhir4ds.py's own_patient.
(define (own-patient rs)
  (define pid (for/first ([r (in-list rs)] #:when (equal? (hash-ref r 'resourceType #f) "Patient")) (hash-ref r 'id)))
  (define own (string-append "Patient/" pid))
  (define (walk v)
    (cond [(hash? v) (for/hasheq ([(k x) (in-hash v)])
                       (values k (if (and (eq? k 'reference) (string? x) (string-prefix? x "Patient/")) own (walk x))))]
          [(list? v) (map walk v)]
          [else v]))
  (map walk rs))

;; report-populations : MeasureReport -> (hash code -> count)
(define (report-populations mr)
  (define g (car (hash-ref mr 'group '(#hasheq()))))
  (for/hash ([p (in-list (hash-ref g 'population '()))])
    (values (hash-ref (car (hash-ref (hash-ref p 'code) 'coding)) 'code) (hash-ref p 'count 0))))

;; case-names : README path -> (hash case-id -> name)
(define (case-names f)
  (if (file-exists? f)
      (for*/hash ([l (in-list (file->lines f))] [m (in-value (regexp-match #px"^(\\S+) = (.*)$" (string-trim l)))] #:when m)
        (values (cadr m) (caddr m)))
      (hash)))

;; ---------------------------------------------------------------------------------------------
;; cql

;; An Engine is what cql needs for a measure: (engine measure resolver terminology)
(define (resolver-for root)
  (caching-resolver
   (lambda (n _v)
     (define f (build-path root libraries (format "~a.cql" n)))
     (and (file-exists? f) (let ([r (parse-cql (file->string f))]) (and (ok? r) (ok-value r)))))))

;; period-text : (cons start end) -> string   the CQL of [start 00:00:00.000Z, end 23:59:59.999Z]
(define (period-text p) (format "Interval[@~aT00:00:00.000Z, @~aT23:59:59.999Z]" (car p) (cdr p)))
;; period-value : (cons start end) -> Interval<DateTime>
(define (period-value p)
  (parameterize ([current-evaluation-offset 0])
    (eval-elm (ok-value (compile-expr (ok-value (parse-cql-expr (period-text p))))) (make-ienv))))

;; measure-linker : resolver terminology name period -> (Data -> rlib)   the measure's library over
;; each patient's data, what does not depend on the patient worked out once
(define (measure-linker res tx name period)
  (library-linker (res (string->symbol name) #f) #:resolver res #:valuesets tx #:offset 0
                  #:parameters (hash "Measurement Period" (period-value period))))

;; populations-of : measure (Data -> rlib) data -> Answer
(define (populations-of measure link data)
  (with-handlers ([cql-error? cql-error-string] [exn:fail? exn-message])
    (measure-populations measure (link data))))

;; cql-populations : measure resolver terminology period data -> Answer   one case, linked on its own
(define (cql-populations measure name res tx period data)
  (populations-of measure (measure-linker res tx name period) data))

(define (seconds thunk)
  (define t (current-inexact-milliseconds))
  (define v (thunk))
  (values v (/ (- (current-inexact-milliseconds) t) 1000.0)))

;; run-cql-cases : root cases -> (values (hash (cons measure id) -> Answer) (hash measure -> compile s) (hash (cons measure id) -> s))
(define (run-cql-cases root cases)
  (define tx (valuesets->terminology (read-json-files (build-path root "valueset"))))
  (define res (resolver-for root))
  (define compile-times (make-hash))
  (define answers (make-hash))
  (define times (make-hash))
  (for ([c (in-list cases)])
    (define m (case-measure c))
    (define measure (measure-of root m))
    (unless (hash-has-key? compile-times m)
      ;; the measure's library and includes translated once, over no data
      (define-values (_ s) (seconds (lambda () (cql-populations measure m res tx (case-period c) (resources->data '())))))
      (hash-set! compile-times m s))
    (define-values (a s)
      (seconds (lambda () (cql-populations measure m res tx (case-period c)
                                           (resources->data (case-resources c))))))
    (hash-set! answers (cons m (case-id c)) a)
    (hash-set! times (cons m (case-id c)) s))
  (values answers compile-times times))

(define measures (make-hash))
(define (measure-of root m)
  (hash-ref! measures m (lambda () (call-with-input-file (build-path root "measure" (format "~a.json" m)) read-json))))

;; copy-of : (listof jsexpr) tag -> (listof jsexpr)   every id and reference suffixed "-<tag>" (urls
;; aside), the tag naming the case and the copy ("c3k7"): ids repeat across cases, so a suffix of
;; the copy alone would make two cases' resources one. The same rule as run_fhir4ds.py's copy_of.
(define (copy-of rs k)
  (define (walk v)
    (cond [(hash? v) (for/hasheq ([(key x) (in-hash v)])
                       (values key (if (and (memq key '(id reference)) (string? x) (not (regexp-match? #rx"^(http|urn:)" x)))
                                       (format "~a-~a" x k)
                                       (walk x))))]
          [(list? v) (map walk v)]
          [else v]))
  (map walk rs))

;; run-cql-scale : root cases copies -> (listof scale-row)
;; A scale row: (hash measure patients resources seconds wrong) — `wrong` lists each copy whose
;; populations differ from what cql answered for its original case
(define (run-cql-scale root cases copies case-answers)
  (define tx (valuesets->terminology (read-json-files (build-path root "valueset"))))
  (define res (resolver-for root))
  (for/list ([m (in-list (remove-duplicates (map case-measure cases)))])
    (define ms (filter (lambda (c) (equal? (case-measure c) m)) cases))
    (define period (case-period (car ms)))
    (define measure (measure-of root m))
    (define copies-of (for*/list ([(c i) (in-indexed ms)] [k (in-range copies)])
                        (cons c (copy-of (case-resources c) (format "c~ak~a" i k)))))
    (define all (append-map cdr copies-of))
    (define by-type (for/fold ([h (hash)]) ([r (in-list all)]) (hash-update h (hash-ref r 'resourceType) (lambda (l) (cons r l)) '())))
    (define (all-of type) (reverse (hash-ref by-type type '())))
    (cql-populations measure m res tx period (resources->data '()))  ; compiled before timing, as for cases
    (define-values (results s)
      (seconds
       (lambda ()
         (define data-of (patients-data all-of))
         (define link (measure-linker res tx m period))
         (for/list ([cc (in-list copies-of)])
           (define pid (for/first ([r (in-list (cdr cc))] #:when (equal? (hash-ref r 'resourceType) "Patient")) (hash-ref r 'id)))
           (cons (car cc) (populations-of measure link (data-of pid)))))))
    ;; the same population through cql/population on worker processes: their start, the library's
    ;; translation in each and the value sets read are inside the time
    (define spec (hash 'measure measure 'library m 'libraries (path->string (build-path root libraries))
                       'valuesets (path->string (build-path root "valueset")) 'offset 0
                       'parameters (hash "Measurement Period" (period-text period))))
    (define-values (answers-w s-w)
      (seconds (lambda () (population-populations spec (map cdr copies-of) #:workers workers))))
    (define (wrong rs) (for/list ([r (in-list rs)]
                                  #:unless (equal? (cdr r) (hash-ref case-answers (cons m (case-id (car r))))))
                         (case-id (car r))))
    (hash 'measure m 'patients (length copies-of) 'resources (length all) 'seconds s
          'wrong (wrong results)
          'workers workers 'seconds-workers s-w 'wrong-workers (wrong (map cons (map car copies-of) answers-w)))))

;; the cores cql/population is given at scale
(define workers (string->number (or (getenv "CQL_WORKERS") "4")))

;; ---------------------------------------------------------------------------------------------
;; fhir4ds's answers, as run_fhir4ds.py wrote them

;; fhir4ds-cases : path -> (values (hash (cons measure id) -> Answer) (hash measure -> compile s) (hash key -> s) (hash key -> raw))
(define (fhir4ds-cases f)
  (define rows (hash-ref (call-with-input-file f read-json) 'rows))
  (define answers (make-hash)) (define compile (make-hash)) (define times (make-hash)) (define raws (make-hash))
  (for ([r (in-list rows)])
    (define m (hash-ref r 'measure))
    (cond [(hash-has-key? r 'compile_seconds) (hash-set! compile m (hash-ref r 'compile_seconds))]
          [else
           (define k (cons m (hash-ref r 'case)))
           (cond [(hash-has-key? r 'error) (hash-set! answers k (hash-ref r 'error))]
                 [else (hash-set! answers k (for/hash ([(c n) (in-hash (hash-ref r 'actual))]) (values (symbol->string c) n)))
                       (hash-set! raws k (hash-ref r 'raw))
                       (hash-set! times k (+ (hash-ref r 'load_seconds) (hash-ref r 'evaluate_seconds)))])]))
  (values answers compile times raws))

;; fhir4ds-scale-rows : path raws -> (listof scale-row)   each copy's raw row against its case's
(define (fhir4ds-scale-rows f raws)
  (for/list ([r (in-list (hash-ref (call-with-input-file f read-json) 'rows))])
    (define m (hash-ref r 'measure))
    (cond
      [(hash-has-key? r 'error) (hash 'measure m 'error (hash-ref r 'error))]
      [else
       (define patient-case (hash-ref r 'patient_case))
       (define raw (hash-ref r 'raw))
       (hash 'measure m 'patients (hash-ref r 'patients) 'resources (hash-ref r 'resources)
             'seconds (+ (hash-ref r 'load_seconds) (hash-ref r 'evaluate_seconds) (hash-ref r 'report_seconds))
             'compile (hash-ref r 'compile_seconds)
             'wrong (for/list ([(pid c) (in-hash patient-case)]
                               #:unless (equal? (hash-ref raw pid #f) (hash-ref raws (cons m c) 'no-case-row)))
                      (symbol->string pid)))])))

;; ---------------------------------------------------------------------------------------------
;; scoring and report

(define (right? expected a) (and (hash? a) (equal? expected a)))

(define (main root out copies)
  (define cases (read-cases root))
  (define-values (cql-answers cql-compile cql-times) (run-cql-cases root cases))
  (define-values (f4-answers f4-compile f4-times f4-raws) (fhir4ds-cases (build-path out "fhir4ds-cases.json")))
  (define ms (remove-duplicates (map case-measure cases)))
  (define (per m) (filter (lambda (c) (equal? (case-measure c) m)) cases))
  (define (key c) (cons (case-measure c) (case-id c)))
  (printf "Correctness: cases whose populations equal MADiE's expected report\n")
  (printf "  ~a ~a ~a ~a\n" (~a "measure" #:width 58) (~a "cases" #:width 6) (~a "cql" #:width 6) "fhir4ds")
  (for ([m (in-list ms)])
    (define cs (per m))
    (printf "  ~a ~a ~a ~a\n" (~a m #:width 58) (~a (length cs) #:width 6)
            (~a (count (lambda (c) (right? (case-expected c) (hash-ref cql-answers (key c)))) cs) #:width 6)
            (count (lambda (c) (right? (case-expected c) (hash-ref f4-answers (key c) "not run"))) cs)))
  (define (total answers) (count (lambda (c) (right? (case-expected c) (hash-ref answers (key c) "not run"))) cases))
  (printf "  ~a ~a ~a ~a\n\n" (~a "all" #:width 58) (~a (length cases) #:width 6) (~a (total cql-answers) #:width 6) (total f4-answers))
  (printf "Cases either engine gets wrong:\n")
  (for ([c (in-list cases)]
        #:unless (and (right? (case-expected c) (hash-ref cql-answers (key c)))
                      (right? (case-expected c) (hash-ref f4-answers (key c) "not run"))))
    (printf "  ~a | ~a\n    expected ~s\n    cql      ~s\n    fhir4ds  ~s\n"
            (case-measure c) (case-name c) (case-expected c) (shorten (hash-ref cql-answers (key c))) (shorten (hash-ref f4-answers (key c) "not run"))))
  (printf "\nSpeed per case (compiled measure reused), seconds\n")
  (printf "  ~a ~a ~a ~a ~a\n" (~a "measure" #:width 58) (~a "cql compile" #:width 12) (~a "fhir4ds compile" #:width 16) (~a "cql median" #:width 11) "fhir4ds median")
  (for ([m (in-list ms)])
    (define cs (per m))
    (define (med times) (let ([ts (filter values (map (lambda (c) (hash-ref times (key c) #f)) cs))]) (if (null? ts) "-" (~r (median ts) #:precision 4))))
    (define f4c (hash-ref f4-compile m '()))
    (printf "  ~a ~a ~a ~a ~a\n" (~a m #:width 58) (~a (~r (hash-ref cql-compile m) #:precision 2) #:width 12)
            (~a (if (null? f4c) "failed" (~r (car f4c) #:precision 2)) #:width 16) (~a (med cql-times) #:width 11) (med f4-times)))
  (define scale-file (build-path out (format "fhir4ds-scale-~a.json" copies)))
  (define cql-scale (run-cql-scale root cases copies cql-answers))
  (define f4-scale (if (file-exists? scale-file) (fhir4ds-scale-rows scale-file f4-raws) '()))
  (printf "\nAt scale: every case copied ~a times into one population, seconds (data given, populations computed)\n" copies)
  (printf "  ~a ~a ~a ~a ~a ~a ~a\n" (~a "measure" #:width 58) (~a "patients" #:width 9) (~a "cql" #:width 9)
          (~a (format "cql ~a workers" workers) #:width 14) (~a "fhir4ds" #:width 9) (~a "cql wrong" #:width 10) "fhir4ds wrong")
  (for ([r (in-list cql-scale)])
    (define f (for/first ([x (in-list f4-scale)] #:when (equal? (hash-ref x 'measure) (hash-ref r 'measure))) x))
    (printf "  ~a ~a ~a ~a ~a ~a ~a\n" (~a (hash-ref r 'measure) #:width 58) (~a (hash-ref r 'patients) #:width 9)
            (~a (~r (hash-ref r 'seconds) #:precision 2) #:width 9)
            (~a (~r (hash-ref r 'seconds-workers) #:precision 2) #:width 14)
            (~a (cond [(not f) "-"] [(hash-has-key? f 'error) "failed"] [else (~r (hash-ref f 'seconds) #:precision 2)]) #:width 9)
            (~a (+ (length (hash-ref r 'wrong)) (length (hash-ref r 'wrong-workers))) #:width 10)
            (cond [(not f) "-"] [(hash-has-key? f 'error) "-"] [else (length (hash-ref f 'wrong))])))
  (call-with-output-file (build-path out "comparison.json") #:exists 'replace
    (lambda (o)
      (write-json
       (hasheq 'cases (for/list ([c (in-list cases)])
                        (hasheq 'measure (case-measure c) 'case (case-id c) 'name (case-name c)
                                'expected (stringify (case-expected c))
                                'cql (stringify (hash-ref cql-answers (key c))) 'cql_seconds (hash-ref cql-times (key c))
                                'fhir4ds (stringify (hash-ref f4-answers (key c) "not run")) 'fhir4ds_seconds (hash-ref f4-times (key c) #f)))
               'compile (hasheq 'cql (stringify cql-compile) 'fhir4ds (stringify f4-compile))
               'scale (hasheq 'copies copies 'cql (map stringify cql-scale) 'fhir4ds (map stringify f4-scale)))
       o))))

(define (shorten a) (if (string? a) (let ([s (car (string-split a "\n"))]) (if (> (string-length s) 140) (string-append (substring s 0 140) "…") s)) a))
(define (median xs) (let ([s (sort xs <)] [n (length xs)]) (if (odd? n) (list-ref s (quotient n 2)) (/ (+ (list-ref s (sub1 (quotient n 2))) (list-ref s (quotient n 2))) 2))))
;; stringify : jsexpr-ish -> jsexpr   string keys as symbols
(define (stringify v)
  (cond [(hash? v) (for/hasheq ([(k x) (in-hash v)]) (values (if (string? k) (string->symbol k) k) (stringify x)))]
        [(list? v) (map stringify v)]
        [else v]))

(module+ main
  (match (current-command-line-arguments)
    [(vector root out copies) (main root out (string->number copies))]
    [_ (eprintf "usage: racket compare.rkt <qicore-2024 dir> <out dir> <copies>\n") (exit 2)]))

;; for a benchmark or a profile of one engine's run (bench-cql.rkt)
(module+ engine (provide read-cases run-cql-cases run-cql-scale case-measure case-resources copy-of measure-linker populations-of resolver-for period-text))
