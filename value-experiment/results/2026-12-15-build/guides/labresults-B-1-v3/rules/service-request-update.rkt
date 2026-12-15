#lang racket/base
;; s8bcc8396: a held ServiceRequest that is completed or revoked is never updated.
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "ServiceRequest")
(define satisfies '("s8bcc8396"))

(define message
  "An update of a ServiceRequest (a PUT to an id the server already holds) SHALL be refused with a 4xx status, and the store left unchanged, when the ServiceRequest the server holds has the status completed or revoked.")

(define (check target previous records)
  (if (and previous (member (hash-ref previous 'status #f) '("completed" "revoked")))
      message
      #t))
