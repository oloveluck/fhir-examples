#lang racket/base
;; se19bf299: each UDI-PI element present in the UDI code (carrierHRF) is represented in the
;; Device element that corresponds to it. GS1 application identifiers in the human readable form:
;; (11) manufacture date, (17) expiration date, (10) lot number, (21) serial number.
;; HIBCC and ICCBBA forms are not parsed here (undecided).
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Device")
(define satisfies '("se19bf299"))

(define gs1-pi '(("11" . manufactureDate) ("17" . expirationDate) ("10" . lotNumber) ("21" . serialNumber)))

;; hrf-ais : string -> (listof string)   the GS1 application identifiers the HRF carries, with a value
(define (hrf-ais hrf)
  (for/list ([m (in-list (regexp-match* #px"\\((\\d{2,4})\\)([^(]*)" hrf #:match-select cdr))]
             #:when (regexp-match? #px"\\S" (cadr m)))
    (car m)))

(define (present? target field)
  (define v (hash-ref target field #f))
  (and (string? v) (regexp-match? #px"\\S" v)))

(define (check target previous records)
  (define carriers (let ([c (hash-ref target 'udiCarrier '())]) (if (list? c) c '())))
  (define hrfs (for/list ([c (in-list carriers)]
                          #:when (and (hash? c) (string? (hash-ref c 'carrierHRF #f))
                                      (string-prefix? (string-trim (hash-ref c 'carrierHRF)) "(")))
                 (hash-ref c 'carrierHRF)))
  (cond
    [(null? hrfs) 'undecided]
    [(for*/and ([h (in-list hrfs)] [ai (in-list (hrf-ais h))])
       (define field (cond [(assoc ai gs1-pi) => cdr] [else #f]))
       (or (not field) (present? target field)))
     #t]
    [else "All of the five UDI-PI elements that are present in the UDI code SHALL be represented in the corresponding US Core Implantable Device Profile element."]))
