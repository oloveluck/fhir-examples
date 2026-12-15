#lang racket/base
;; Device UDI: s6623a139 (the UDI is carried in udiCarrier.carrierHRF) and se19bf299 (every UDI-PI
;; element present in the UDI string is represented in its Device element).
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Device")
(define satisfies '("s6623a139" "se19bf299"))

(define hrf-msg
  "Implantable medical devices that have UDI information SHALL represent the UDI code in `Device.udiCarrier.carrierHRF`.")
(define pi-msg
  "All of the five UDI-PI elements that are present in the UDI code SHALL be represented in the corresponding US Core Implantable Device Profile element.")

;; GS1 Application Identifiers of the production identifier, and the Device element each maps to
(define pi-elements
  '(("10" . lotNumber) ("11" . manufactureDate) ("17" . expirationDate) ("21" . serialNumber)))

;; gs1-ais : string -> (listof string)   the AIs of a GS1 human readable form "(01)…(17)…"
(define (gs1-ais hrf)
  (map cadr (regexp-match* #px"\\((\\d{2,4})\\)" hrf #:match-select values)))

(define (present? v) (and v (not (and (string? v) (string=? (string-trim v) "")))))

(define (check target previous records)
  (define carriers (let ([u (hash-ref target 'udiCarrier '())]) (if (list? u) u '())))
  (or
   (for/or ([c (in-list carriers)] #:when (hash? c))
     ;; a carrier that holds UDI information (a DI or the barcode) but no human readable form
     (and (or (present? (hash-ref c 'deviceIdentifier #f)) (present? (hash-ref c 'carrierAIDC #f)))
          (not (present? (hash-ref c 'carrierHRF #f)))
          hrf-msg))
   (for*/or ([c (in-list carriers)] #:when (hash? c)
             [hrf (in-value (hash-ref c 'carrierHRF #f))] #:when (string? hrf)
             [ai (in-list (gs1-ais hrf))])
     (define el (assoc ai pi-elements))
     (and el (not (present? (hash-ref target (cdr el) #f))) pi-msg))
   #t))
