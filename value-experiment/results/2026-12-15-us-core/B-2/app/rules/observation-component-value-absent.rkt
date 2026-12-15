#lang racket/base
;; Each Observation.component with no value[x] SHALL say why (component.dataAbsentReason).
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s20587933"))

(define (has-value? h)
  (for/or ([k (in-hash-keys h)]) (string-prefix? (symbol->string k) "value")))

(define (check target previous records)
  (define comps (let ([c (hash-ref target 'component '())]) (if (list? c) c '())))
  (define bad
    (for/list ([c (in-list comps)] [i (in-naturals)]
               #:when (and (hash? c) (not (has-value? c)) (not (hash-ref c 'dataAbsentReason #f))))
      i))
  (or (null? bad)
      (format "An Observation.component without a value SHALL include a reason why the data is absent (component[~a] has neither value[x] nor dataAbsentReason)."
              (first bad))))
