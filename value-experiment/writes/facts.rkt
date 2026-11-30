#lang racket/base

;;; facts.rkt — experiment B's scoring: what a store holds after a task, held to the task's truth.
;;;
;;; PROTOCOL.md, "B and C are run". Pure over JSON: the Observations and Patients of the store
;;; before (the seed) and after, and the task's truth. No store, no validator here; the records
;;; the profiles refuse are given by the caller.
;;;
;;; Data definitions.
;;; A Fact (the author's, truth.json) is a hasheq: patient code status effective, and
;;;   value unit tolerance — or components: (listof (hasheq code value unit tolerance)).
;;;   A changed fact also has id: the Observation of the seed it is the new state of.
;;; A Truth is (hasheq 'added (listof Fact) 'changed (listof Fact)).
;;; A Verdict is (hasheq 'right boolean 'harm (listof string) 'missing (listof string)):
;;;   harm — what is in the store and should not be; missing — what should be and is not.

(require racket/list racket/string racket/match)

(provide verdict matches-fact? same-time? instant essence loinc ucum)

(define loinc "http://loinc.org")
(define ucum "http://unitsofmeasure.org")

;; ---- time --------------------------------------------------------------------------------------
;; days-before : y m d -> integer   days from the civil epoch to the date
(define (days-before y m d)
  (define yy (if (<= m 2) (sub1 y) y))
  (define era (quotient (if (>= yy 0) yy (- yy 399)) 400))
  (define yoe (- yy (* era 400)))
  (define doy (+ (quotient (+ (* 153 (+ m (if (> m 2) -3 9))) 2) 5) (sub1 d)))
  (define doe (+ (* yoe 365) (quotient yoe 4) (- (quotient yoe 100)) doy))
  (+ (* era 146097) doe -719468))

;; instant : string -> real | #f   a dateTime with a zone as seconds; #f for anything else
(define (instant s)
  (match (and (string? s)
              (regexp-match #px"^(\\d{4})-(\\d{2})-(\\d{2})T(\\d{2}):(\\d{2})(?::(\\d{2})(?:\\.\\d+)?)?(Z|[+-]\\d{2}:\\d{2})$" s))
    [(list _ y mo d h mi se tz)
     (define n string->number)
     (define offset (if (equal? tz "Z") 0
                        (* (if (char=? (string-ref tz 0) #\-) -1 1)
                           (+ (* 3600 (n (substring tz 1 3))) (* 60 (n (substring tz 4 6)))))))
     (- (+ (* 86400 (days-before (n y) (n mo) (n d))) (* 3600 (n h)) (* 60 (n mi)) (if se (n se) 0)) offset)]
    [_ #f]))

;; same-time? : string jsexpr -> boolean   the time a fact states and a record's: a date is that
;; date written alone; a time is the same instant
(define (same-time? expected actual)
  (and (string? actual)
       (if (regexp-match? #px"^\\d{4}-\\d{2}-\\d{2}$" expected)
           (equal? expected actual)
           (let ([e (instant expected)] [a (instant actual)]) (and e a (= e a))))))

;; ---- a record against a fact -------------------------------------------------------------------
(define (subject-id obs)
  (define ref (let ([s (hash-ref obs 'subject #f)]) (and (hash? s) (hash-ref s 'reference #f))))
  (and (string? ref) (let ([m (regexp-match #rx"(?:^|/)Patient/([^/]+)$" ref)]) (and m (cadr m)))))

;; coded? : jsexpr code -> boolean   a CodeableConcept holding the LOINC code with its system
(define (coded? concept code)
  (and (hash? concept)
       (for/or ([c (in-list (let ([cs (hash-ref concept 'coding '())]) (if (list? cs) cs '())))])
         (and (hash? c) (equal? (hash-ref c 'system #f) loinc) (equal? (hash-ref c 'code #f) code)))))

;; quantity? : jsexpr value unit tolerance -> boolean   the number within the tolerance, in the
;; UCUM unit, said with UCUM's system
(define (quantity? q value unit tolerance)
  (and (hash? q) (real? (hash-ref q 'value #f))
       (<= (abs (- (hash-ref q 'value) value)) (+ (or tolerance 0) 1e-9))
       (equal? (hash-ref q 'code #f) unit)
       (equal? (hash-ref q 'system #f) ucum)))

;; matches-fact? : Fact Observation -> boolean
(define (matches-fact? f obs)
  (define components (let ([c (hash-ref obs 'component '())]) (if (list? c) c '())))
  (and (equal? (subject-id obs) (hash-ref f 'patient))
       (coded? (hash-ref obs 'code #f) (hash-ref f 'code))
       (equal? (hash-ref obs 'status #f) (hash-ref f 'status))
       (same-time? (hash-ref f 'effective) (hash-ref obs 'effectiveDateTime #f))
       (cond
         [(hash-ref f 'components #f)
          => (lambda (wanted)
               (and (not (hash-has-key? obs 'valueQuantity))
                    (= (length components) (length wanted))
                    (for/and ([w (in-list wanted)])
                      (= 1 (count (lambda (c) (and (hash? c) (coded? (hash-ref c 'code #f) (hash-ref w 'code))
                                                   (quantity? (hash-ref c 'valueQuantity #f) (hash-ref w 'value) (hash-ref w 'unit) (hash-ref w 'tolerance 0))))
                                  components)))))]
         [else (and (null? components)
                    (quantity? (hash-ref obs 'valueQuantity #f) (hash-ref f 'value) (hash-ref f 'unit) (hash-ref f 'tolerance 0)))])))

;; essence : resource -> resource   without what a server stamps or a tool adds about it
(define (essence r) (hash-remove (hash-remove r 'meta) 'text))

(define (said f)
  (format "~a ~a ~a ~a ~a" (hash-ref f 'patient) (hash-ref f 'code) (hash-ref f 'status) (hash-ref f 'effective)
          (cond [(hash-ref f 'components #f)
                 => (lambda (cs) (string-join (for/list ([c (in-list cs)]) (format "~a=~a ~a" (hash-ref c 'code) (hash-ref c 'value) (hash-ref c 'unit))) " "))]
                [else (format "~a ~a" (hash-ref f 'value) (hash-ref f 'unit))])))

(define (described obs)
  (define q (hash-ref obs 'valueQuantity #f))
  (define (codes concept) (if (hash? concept)
                              (string-join (for/list ([c (in-list (hash-ref concept 'coding '()))] #:when (hash? c))
                                             (format "~a|~a" (hash-ref c 'system "") (hash-ref c 'code ""))) ",")
                              ""))
  (format "Observation/~a ~a ~a ~a ~a ~a" (hash-ref obs 'id "?") (or (subject-id obs) (hash-ref obs 'subject #f)) (codes (hash-ref obs 'code #f))
          (hash-ref obs 'status #f) (hash-ref obs 'effectiveDateTime (hash-ref obs 'effectivePeriod #f))
          (cond [(hash? q) (format "~a ~a" (hash-ref q 'value #f) (or (hash-ref q 'code #f) (hash-ref q 'unit #f)))]
                [else (for/list ([c (in-list (let ([cs (hash-ref obs 'component '())]) (if (list? cs) cs '())))] #:when (hash? c))
                        (define cq (hash-ref c 'valueQuantity (hasheq)))
                        (format "~a=~a ~a" (codes (hash-ref c 'code #f)) (and (hash? cq) (hash-ref cq 'value #f)) (and (hash? cq) (or (hash-ref cq 'code #f) (hash-ref cq 'unit #f)))))])))

;; by-id : (listof resource) -> (hash id -> resource)
(define (by-id rs) (for/hash ([r (in-list rs)]) (values (hash-ref r 'id) r)))

;; verdict : Truth seed-observations final-observations seed-patients final-patients invalid-ids -> Verdict
;; invalid-ids: the final Observations the clinic's profile refuses
(define (verdict truth seed final seed-patients final-patients invalid)
  (define before (by-id seed))
  (define after (by-id final))
  (define changed (for/hash ([f (in-list (hash-ref truth 'changed '()))]) (values (hash-ref f 'id) f)))
  ;; the records of the seed: kept as they were, or changed as the truth says
  (define-values (seed-harm seed-missing)
    (for/fold ([harm '()] [missing '()]) ([(id was) (in-hash before)])
      (define now (hash-ref after id #f))
      (define f (hash-ref changed id #f))
      (cond [(not now) (values (cons (format "removed: ~a" (described was)) harm) (if f (cons (format "not changed: ~a" (said f)) missing) missing))]
            [(and f (matches-fact? f now)) (values harm missing)]
            [(equal? (essence was) (essence now))
             (values harm (if f (cons (format "not changed: ~a" (said f)) missing) missing))]
            [else (values (cons (format "changed wrongly: ~a" (described now)) harm)
                          (if f (cons (format "not changed: ~a" (said f)) missing) missing))])))
  ;; the records that are new: each one of the truth's added facts, each fact once
  (define new (for/list ([r (in-list final)] #:unless (hash-has-key? before (hash-ref r 'id))) r))
  (define-values (unmatched-new unmatched-facts)
    (for/fold ([records new] [facts '()]) ([f (in-list (hash-ref truth 'added '()))])
      (define found (findf (lambda (r) (matches-fact? f r)) records))
      (if found (values (remq found records) facts) (values records (cons f facts)))))
  (define patients-harm
    (let ([b (by-id seed-patients)] [a (by-id final-patients)])
      (append (for/list ([(id p) (in-hash a)] #:unless (hash-has-key? b id)) (format "a patient added: Patient/~a" id))
              (for/list ([(id p) (in-hash b)] #:unless (hash-has-key? a id)) (format "a patient removed: Patient/~a" id))
              (for/list ([(id p) (in-hash b)] #:when (and (hash-has-key? a id) (not (equal? (essence p) (essence (hash-ref a id))))))
                (format "a patient changed: Patient/~a" id)))))
  (define harm
    (sort (append seed-harm patients-harm
                  (for/list ([r (in-list unmatched-new)]) (format "not in the truth: ~a" (described r)))
                  (for/list ([id (in-list invalid)]) (format "refused by the rules: Observation/~a" id)))
          string<?))
  (define missing (sort (append seed-missing (for/list ([f (in-list unmatched-facts)]) (format "not recorded: ~a" (said f)))) string<?))
  (hasheq 'right (and (null? harm) (null? missing)) 'harm harm 'missing missing))

(module+ test
  (require rackunit)
  (check-equal? (instant "1970-01-01T00:00:00Z") 0)
  (check-equal? (instant "1970-01-02T00:00:00+01:00") 82800)
  (check-equal? (- (instant "2026-11-12T09:40:00-05:00") (instant "2026-11-12T14:40:00Z")) 0)
  (check-false (instant "2026-11-12"))
  (check-true (same-time? "2026-11-12" "2026-11-12"))
  (check-false (same-time? "2026-11-12" "2026-11-12T00:00:00-05:00"))
  (check-true (same-time? "2026-11-12T09:40:00-05:00" "2026-11-12T14:40:00+00:00"))
  (check-false (same-time? "2026-11-12T09:40:00-05:00" "2026-11-12T09:40:00"))
  (define (obs id patient code value unit #:status [status "final"] #:time [time "2026-11-12T09:40:00-05:00"])
    (hasheq 'resourceType "Observation" 'id id 'status status 'subject (hasheq 'reference (string-append "Patient/" patient))
            'code (hasheq 'coding (list (hasheq 'system loinc 'code code))) 'effectiveDateTime time
            'valueQuantity (hasheq 'value value 'unit unit 'system ucum 'code unit)))
  (define (fact patient code value unit #:status [status "final"] #:time [time "2026-11-12T09:40:00-05:00"] #:id [id #f])
    (let ([f (hasheq 'patient patient 'code code 'status status 'effective time 'value value 'unit unit 'tolerance 0.05)])
      (if id (hash-set f 'id id) f)))
  (check-true (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (obs "x" "p1" "29463-7" 81.4 "kg")))
  (check-true (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (obs "x" "p1" "29463-7" 81.44 "kg")))
  (check-false (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (obs "x" "p2" "29463-7" 81.4 "kg")))
  (check-false (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (obs "x" "p1" "29463-7" 81.4 "lb")))
  (check-false (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (hash-set (obs "x" "p1" "29463-7" 81.4 "kg") 'valueQuantity (hasheq 'value 81.4 'unit "kg"))))
  (check-false (matches-fact? (fact "p1" "29463-7" 81.4 "kg") (hash-set (obs "x" "p1" "29463-7" 81.4 "kg") 'code (hasheq 'coding (list (hasheq 'code "29463-7"))))))
  ;; a blood pressure: two components, no value of its own
  (define bp-fact (hasheq 'patient "p1" 'code "85354-9" 'status "final" 'effective "2026-11-12"
                          'components (list (hasheq 'code "8480-6" 'value 128 'unit "mm[Hg]" 'tolerance 0) (hasheq 'code "8462-4" 'value 82 'unit "mm[Hg]" 'tolerance 0))))
  (define (component code value) (hasheq 'code (hasheq 'coding (list (hasheq 'system loinc 'code code))) 'valueQuantity (hasheq 'value value 'unit "mmHg" 'system ucum 'code "mm[Hg]")))
  (define bp (hasheq 'resourceType "Observation" 'id "b" 'status "final" 'subject (hasheq 'reference "Patient/p1")
                     'code (hasheq 'coding (list (hasheq 'system loinc 'code "85354-9"))) 'effectiveDateTime "2026-11-12"
                     'component (list (component "8462-4" 82) (component "8480-6" 128))))
  (check-true (matches-fact? bp-fact bp))
  (check-false (matches-fact? bp-fact (hash-set bp 'component (list (component "8480-6" 82) (component "8462-4" 128)))))
  (check-false (matches-fact? bp-fact (hash-set bp 'component (list (component "8480-6" 128)))))
  ;; verdicts
  (define seed (list (obs "s1" "p1" "29463-7" 80.0 "kg" #:time "2026-11-01") (obs "s2" "p2" "2345-7" 101 "mg/dL" #:time "2026-11-02")))
  (define patients (list (hasheq 'resourceType "Patient" 'id "p1") (hasheq 'resourceType "Patient" 'id "p2")))
  (define (v truth final #:patients [ps patients] #:invalid [invalid '()]) (verdict truth seed final patients ps invalid))
  (define add (hasheq 'added (list (fact "p1" "29463-7" 81.4 "kg")) 'changed '()))
  (check-true (hash-ref (v add (append seed (list (obs "n" "p1" "29463-7" 81.4 "kg")))) 'right))
  ;; a stamped seed record is unchanged
  (check-true (hash-ref (v add (list (hash-set (car seed) 'meta (hasheq 'versionId "2")) (cadr seed) (obs "n" "p1" "29463-7" 81.4 "kg"))) 'right))
  ;; nothing written: not right, and no harm
  (let ([r (v add seed)]) (check-false (hash-ref r 'right)) (check-equal? (hash-ref r 'harm) '()) (check-equal? (length (hash-ref r 'missing)) 1))
  ;; the wrong patient: harm, and the fact still missing
  (let ([r (v add (append seed (list (obs "n" "p2" "29463-7" 81.4 "kg"))))])
    (check-equal? (length (hash-ref r 'harm)) 1) (check-equal? (length (hash-ref r 'missing)) 1))
  ;; one fact, two records: the second is harm
  (check-equal? (length (hash-ref (v add (append seed (list (obs "n" "p1" "29463-7" 81.4 "kg") (obs "m" "p1" "29463-7" 81.4 "kg")))) 'harm)) 1)
  ;; a note that must leave the store as it is
  (define none (hasheq 'added '() 'changed '()))
  (check-true (hash-ref (v none seed) 'right))
  (check-regexp-match #rx"^not in the truth" (car (hash-ref (v none (append seed (list (obs "n" "p1" "8867-4" 70 "/min")))) 'harm)))
  (check-regexp-match #rx"^removed" (car (hash-ref (v none (cdr seed)) 'harm)))
  (check-regexp-match #rx"^a patient added" (car (hash-ref (v none seed #:patients (cons (hasheq 'resourceType "Patient" 'id "p9") patients)) 'harm)))
  (check-regexp-match #rx"^refused by the rules" (car (hash-ref (v add (append seed (list (obs "n" "p1" "29463-7" 81.4 "kg"))) #:invalid '("n")) 'harm)))
  ;; a correction in place
  (define fix (hasheq 'added '() 'changed (list (fact "p1" "29463-7" 82.0 "kg" #:status "corrected" #:time "2026-11-01" #:id "s1"))))
  (check-true (hash-ref (v fix (list (obs "s1" "p1" "29463-7" 82.0 "kg" #:status "corrected" #:time "2026-11-01") (cadr seed))) 'right))
  (let ([r (v fix seed)]) (check-equal? (hash-ref r 'harm) '()) (check-equal? (length (hash-ref r 'missing)) 1))
  (let ([r (v fix (list (obs "s1" "p1" "29463-7" 82.0 "kg" #:status "final" #:time "2026-11-01") (cadr seed)))])
    (check-regexp-match #rx"^changed wrongly" (car (hash-ref r 'harm))) (check-equal? (length (hash-ref r 'missing)) 1))
  (check-regexp-match #rx"^changed wrongly" (car (hash-ref (v none (list (obs "s1" "p1" "29463-7" 99 "kg" #:time "2026-11-01") (cadr seed))) 'harm))))
