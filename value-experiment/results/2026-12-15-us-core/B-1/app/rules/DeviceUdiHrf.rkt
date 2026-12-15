#lang racket/base
;; s6623a139: an implantable device with UDI information represents the UDI code in
;; Device.udiCarrier.carrierHRF: every udiCarrier given carries carrierHRF.
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Device")
(define satisfies '("s6623a139"))

(define (nonblank? v) (and (string? v) (regexp-match? #rx"[^ \t\r\n]" v)))

(define (check target previous records)
  (define carriers (let ([c (hash-ref target 'udiCarrier '())]) (if (list? c) c '())))
  (if (for/and ([c (in-list carriers)])
        (and (hash? c) (nonblank? (hash-ref c 'carrierHRF #f))))
      #t
      "Implantable medical devices that have UDI information SHALL represent the UDI code in `Device.udiCarrier.carrierHRF`."))
