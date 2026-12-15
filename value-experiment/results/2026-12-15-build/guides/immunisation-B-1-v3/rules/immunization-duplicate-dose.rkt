#lang racket/base
;; sa05be44a: no two completed Immunizations (different ids) of the same patient, vaccine code and
;; dose number.
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Immunization")
(define satisfies '("sa05be44a"))

(define (patient-ref r)
  (define p (hash-ref r 'patient #f))
  (and (hash? p) (hash-ref p 'reference #f)))
(define (codes-of r)
  (define cc (hash-ref r 'vaccineCode #f))
  (define l (if (hash? cc) (hash-ref cc 'coding '()) '()))
  (filter string? (map (lambda (c) (and (hash? c) (hash-ref c 'code #f))) (if (list? l) l '()))))
(define (dose-numbers r)
  (define pa (hash-ref r 'protocolApplied '()))
  (filter values (map (lambda (p) (and (hash? p) (hash-ref p 'doseNumberPositiveInt #f))) (if (list? pa) pa '()))))
(define (overlap? a b) (for/or ([x (in-list a)]) (member x b)))

(define (check target previous records)
  (cond
    [(not (equal? (hash-ref target 'status #f) "completed")) #t]
    [else
     (define id (hash-ref target 'id #f))
     (define patient (patient-ref target))
     (define codes (codes-of target))
     (define doses (dose-numbers target))
     (define clash
       (for/or ([o (in-list (records-all records "Immunization"))])
         (and (not (equal? (hash-ref o 'id #f) id))
              (equal? (hash-ref o 'status #f) "completed")
              (string? patient)
              (equal? (patient-ref o) patient)
              (overlap? codes (codes-of o))
              (overlap? doses (dose-numbers o)))))
     (if clash
         "A write that results in an Immunization with status completed SHALL be refused when the store holds another Immunization (a different id; the one being updated is not compared with its own earlier version) with status completed, the same patient reference, the same vaccineCode coding code and the same protocolApplied doseNumberPositiveInt."
         #t)]))
