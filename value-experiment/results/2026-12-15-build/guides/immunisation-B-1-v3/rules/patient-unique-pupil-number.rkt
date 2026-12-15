#lang racket/base
;; s2550f531: no two held Patients (different ids) share an identifier value (the pupil number).
;; Deleted Patients are not among the records, so their pupil numbers may be reused.
(require racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Patient")
(define satisfies '("s2550f531"))

(define (identifier-values r)
  (define ids (hash-ref r 'identifier '()))
  (filter string?
          (map (lambda (i) (and (hash? i) (hash-ref i 'value #f)))
               (if (list? ids) ids '()))))

(define (check target previous records)
  (define id (hash-ref target 'id #f))
  (define values (identifier-values target))
  (define clash
    (and (pair? values)
         (for/or ([o (in-list (records-all records "Patient"))])
           (and (not (equal? (hash-ref o 'id #f) id))
                (for/or ([v (in-list (identifier-values o))]) (member v values))))))
  (if clash
      "A write of a Patient SHALL be refused when the store holds another Patient (a different id; the Patient being written is not compared with its own earlier version; deleted Patients are not held) whose identifier value (the pupil number) equals the identifier value of the written Patient."
      #t))
