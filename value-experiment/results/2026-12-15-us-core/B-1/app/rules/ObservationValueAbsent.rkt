#lang racket/base
;; s90eecacd: an Observation without a value includes dataAbsentReason, unless it has components or
;; groups other Observations (hasMember).
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s90eecacd"))

(define (has-value? h)
  (for/or ([k (in-hash-keys h)]) (string-prefix? (symbol->string k) "value")))
(define (nonempty? v) (and (list? v) (pair? v)))

(define (check target previous records)
  (if (or (has-value? target)
          (hash? (hash-ref target 'dataAbsentReason #f))
          (nonempty? (hash-ref target 'component #f))
          (nonempty? (hash-ref target 'hasMember #f)))
      #t
      "An Observation without a value, SHALL include a reason why the data is absent unless there are component observations, or references to other Observations that are grouped within it"))
