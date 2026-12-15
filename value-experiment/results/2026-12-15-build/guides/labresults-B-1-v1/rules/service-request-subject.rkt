#lang racket/base
;; s7e5ac76e: a ServiceRequest's subject must name a Patient the server holds.
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "ServiceRequest")
(define satisfies '("s7e5ac76e"))

(define message
  "A ServiceRequest SHALL be refused when its subject does not refer to a Patient the server holds.")

(define (check target previous records)
  (define s (hash-ref target 'subject #f))
  (define ref (and (hash? s) (hash-ref s 'reference #f)))
  (if (and (string? ref)
           (string-prefix? ref "Patient/")
           (records-read records "Patient" (substring ref (string-length "Patient/"))))
      #t
      message))
