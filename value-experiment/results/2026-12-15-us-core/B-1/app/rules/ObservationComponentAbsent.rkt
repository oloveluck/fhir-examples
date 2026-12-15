#lang racket/base
;; s20587933: an Observation.component without a value includes dataAbsentReason.
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s20587933"))

(define (has-value? h)
  (for/or ([k (in-hash-keys h)]) (string-prefix? (symbol->string k) "value")))

(define (check target previous records)
  (define comps (let ([c (hash-ref target 'component '())]) (if (list? c) c '())))
  (if (for/and ([c (in-list comps)])
        (or (not (hash? c)) (has-value? c) (hash? (hash-ref c 'dataAbsentReason #f))))
      #t
      "An `Observation.component` without a value, SHALL include a reason why the data is absent."))
