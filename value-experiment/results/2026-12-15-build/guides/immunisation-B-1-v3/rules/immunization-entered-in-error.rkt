#lang racket/base
;; s9b50c79f: a write of an Immunization is refused when the Immunization held under that id has
;; status entered-in-error, whatever the write contains.
;;
;; The held record is looked up by id: the server passes as `previous` the record its store holds
;; under the written id, and `records` is also searched for a record of that id that is not the
;; one being written (records stand with the write made, so the written record itself, which may
;; well say entered-in-error, is never taken for the held one).
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Immunization")
(define satisfies '("s9b50c79f"))

(define (entered-in-error? r) (and (hash? r) (equal? (hash-ref r 'status #f) "entered-in-error")))

(define (held-versions target previous records)
  (define id (hash-ref target 'id #f))
  (append
   (if (hash? previous) (list previous) '())
   (if (string? id)
       (let ([read (records-read records "Immunization" id)])
         (append
          (if (and read (not (eq? read target))) (list read) '())
          (for/list ([r (in-list (records-all records "Immunization"))]
                     #:when (and (equal? (hash-ref r 'id #f) id) (not (eq? r target))))
            r)))
       '())))

(define (check target previous records)
  (if (ormap entered-in-error? (held-versions target previous records))
      "A write of an Immunization SHALL be refused when, among the Immunization records the store holds, the one with the same id as the written one has status entered-in-error, whatever the write contains (look the held record up by id among the records; do not rely on a previous-version argument alone)."
      #t))
