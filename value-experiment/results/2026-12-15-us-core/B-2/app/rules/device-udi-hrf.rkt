#lang racket/base
;; Implantable devices that have UDI information SHALL represent the UDI code in
;; Device.udiCarrier.carrierHRF: every udiCarrier given carries a carrierHRF.
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Device")
(define satisfies '("s6623a139"))

(define (check target previous records)
  (define carriers (let ([c (hash-ref target 'udiCarrier '())]) (if (list? c) c '())))
  (or (for/and ([c (in-list carriers)])
        (and (hash? c) (let ([h (hash-ref c 'carrierHRF #f)]) (and (string? h) (> (string-length h) 0)))))
      "Implantable medical devices that have UDI information SHALL represent the UDI code in Device.udiCarrier.carrierHRF."))
