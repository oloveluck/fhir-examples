#lang racket/base
;; Observation value or data absent reason: s90eecacd (the Observation) and s20587933 (each component)
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s90eecacd" "s20587933"))

(define obs-msg
  "An Observation without a value, SHALL include a reason why the data is absent unless there are component observations, or references to other Observations that are grouped within it")
(define comp-msg
  "An `Observation.component` without a value, SHALL include a reason why the data is absent.")

(define (has-value? h)
  (for/or ([k (in-hash-keys h)])
    (define s (symbol->string k))
    (and (string-prefix? s "value") (> (string-length s) 5))))
(define (nonempty-list? v) (and (list? v) (pair? v)))

(define (check target previous records)
  (define comps (let ([c (hash-ref target 'component '())]) (if (list? c) c '())))
  (cond
    [(and (not (has-value? target))
          (not (hash-has-key? target 'dataAbsentReason))
          (not (nonempty-list? (hash-ref target 'component #f)))
          (not (nonempty-list? (hash-ref target 'hasMember #f))))
     obs-msg]
    [(for/or ([c (in-list comps)] #:when (hash? c))
       (and (not (has-value? c)) (not (hash-has-key? c 'dataAbsentReason))))
     comp-msg]
    [else #t]))
