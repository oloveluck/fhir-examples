#lang racket/base
;; s0c7e0800: an Observation is written only when its basedOn names a held ServiceRequest
;; with the same subject reference, the same lab-test code, and a status other than revoked.
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s0c7e0800"))

(define lab-test "http://example.org/fhir/labresults/CodeSystem/lab-test")
(define message
  "A create or update of an Observation SHALL be refused with a 4xx status, and the store left unchanged, unless its basedOn refers to a ServiceRequest the server holds that has the same subject reference as the Observation, has the same code (the same code of the lab-test coding) as the Observation, and does not have the status revoked.")

(define (subject-ref r)
  (let ([s (hash-ref r 'subject #f)])
    (and (hash? s) (hash-ref s 'reference #f))))

(define (lab-codes r)
  (let* ([cc (hash-ref r 'code #f)]
         [codings (if (hash? cc) (hash-ref cc 'coding '()) '())])
    (for/list ([c (in-list codings)]
               #:when (and (hash? c) (equal? (hash-ref c 'system #f) lab-test)))
      (hash-ref c 'code #f))))

(define (sr-id ref)
  (and (string? ref) (string-prefix? ref "ServiceRequest/")
       (substring ref (string-length "ServiceRequest/"))))

(define (matches? target sr)
  (and (hash? sr)
       (subject-ref target)
       (equal? (subject-ref sr) (subject-ref target))
       (pair? (lab-codes target))
       (equal? (lab-codes sr) (lab-codes target))
       (not (equal? (hash-ref sr 'status #f) "revoked"))))

(define (check target previous records)
  (define based-on (hash-ref target 'basedOn '()))
  (or (for/or ([b (in-list (if (list? based-on) based-on '()))])
        (define id (and (hash? b) (sr-id (hash-ref b 'reference #f))))
        (and id (matches? target (records-read records "ServiceRequest" id))))
      message))
