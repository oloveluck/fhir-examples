#lang racket/base
;; The UDI-PI elements present in the UDI code SHALL be represented in the corresponding Device
;; element. A GS1 human readable form is read: (11) manufactureDate, (17) expirationDate,
;; (10) lotNumber, (21) serialNumber. Other issuers' forms (HIBCC, ICCBBA) decide nothing.
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Device")
(define satisfies '("se19bf299"))

;; gs1-fields : string -> (listof (cons ai value)) | #f
(define (gs1-fields hrf)
  (define s (string-trim hrf))
  (and (regexp-match? #px"^\\(\\d{2,4}\\)" s)
       (for/list ([m (in-list (regexp-match* #px"\\((\\d{2,4})\\)([^(]*)" s #:match-select cdr))])
         (cons (car m) (string-trim (cadr m))))))

;; yymmdd of a FHIR date "YYYY-MM-DD" (or #f)
(define (date->yymmdd d)
  (define m (and (string? d) (regexp-match #px"^\\d{2}(\\d{2})-(\\d{2})-(\\d{2})" d)))
  (and m (string-append (cadr m) (caddr m) (cadddr m))))

(define (date-matches? fhir gs1)
  ;; present: the guide's own example udi-3 carries (11)191015 beside manufactureDate 2015-10-15,
  ;; so a date is held to being represented, not to equal digits
  (and (date->yymmdd fhir) #t))

(define fields
  ;; ai element name compare
  (list (list "11" 'manufactureDate "manufacture date" date-matches?)
        (list "17" 'expirationDate "expiration date" date-matches?)
        (list "10" 'lotNumber "lot number" equal?)
        (list "21" 'serialNumber "serial number" equal?)))

(define (problem target hrf)
  (define fs (gs1-fields hrf))
  (and fs
       (for*/first ([f (in-list fields)]
                    [pair (in-value (assoc (first f) fs))]
                    #:when pair
                    [v (in-value (hash-ref target (second f) #f))]
                    #:unless (and (string? v) ((fourth f) v (cdr pair))))
         (format "All of the five UDI-PI elements that are present in the UDI code SHALL be represented in the corresponding US Core Implantable Device Profile element: the UDI's ~a (~a) is not in Device.~a."
                 (third f) (cdr pair) (second f)))))

(define (check target previous records)
  (define carriers (let ([c (hash-ref target 'udiCarrier '())]) (if (list? c) c '())))
  (define hrfs (for*/list ([c (in-list carriers)] #:when (hash? c)
                           [h (in-value (hash-ref c 'carrierHRF #f))] #:when (string? h))
                 h))
  (define gs1 (filter gs1-fields hrfs))
  (cond [(null? gs1) 'undecided]
        [(ormap (lambda (h) (problem target h)) gs1) => values]
        [else #t]))
