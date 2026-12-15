#lang racket/base
;; An Observation with no value[x] SHALL say why (dataAbsentReason), unless it groups component
;; observations or other Observations (hasMember).
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s90eecacd"))

(define (has-value? h)
  (for/or ([k (in-hash-keys h)]) (string-prefix? (symbol->string k) "value")))
(define (present? h k)
  (let ([v (hash-ref h k #f)]) (and v (not (null? v)))))

(define (check target previous records)
  (or (has-value? target)
      (present? target 'dataAbsentReason)
      (present? target 'component)
      (present? target 'hasMember)
      "An Observation without a value SHALL include a reason why the data is absent (dataAbsentReason) unless there are component observations or references to other Observations (hasMember) grouped within it."))
