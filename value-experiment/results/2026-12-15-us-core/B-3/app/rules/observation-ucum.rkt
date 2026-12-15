#lang racket/base
;; UCUM units of a numeric result: s3631841a (US Core Observation Clinical Result) and s80db4fed
;; (US Core Laboratory Result Observation, which derives from it). Applies to an Observation that
;; claims either profile; a valueQuantity with a code must take it from UCUM.
(require racket/string racket/list fhir/store/rule-kit (only-in fhirpath/ucum ucum-valid?))
(provide type satisfies check)
(define type "Observation")
(define satisfies '("s3631841a" "s80db4fed"))

(define msg "If a numeric value, valueQuantity.code SHALL be selected from [UCUM](http://unitsofmeasure.org).")
(define ucum "http://unitsofmeasure.org")
(define profiles
  '("http://hl7.org/fhir/us/core/StructureDefinition/us-core-observation-clinical-result"
    "http://hl7.org/fhir/us/core/StructureDefinition/us-core-observation-lab"))

(define (claims? target)
  (define ps (hash-ref (hash-ref target 'meta (hasheq)) 'profile '()))
  (for/or ([p (in-list (if (list? ps) ps '()))] #:when (string? p))
    (member (car (string-split p "|" #:trim? #f)) profiles)))

(define (check target previous records)
  (define q (hash-ref target 'valueQuantity #f))
  (cond
    [(not (and (claims? target) (hash? q))) 'undecided]
    [(not (hash-has-key? q 'code)) 'undecided]
    [(let ([code (hash-ref q 'code)] [sys (hash-ref q 'system #f)])
       (and (string? code) (equal? sys ucum) (ucum-valid? code)))
     #t]
    [else msg]))
