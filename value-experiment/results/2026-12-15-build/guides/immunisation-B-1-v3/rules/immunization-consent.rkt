#lang racket/base
;; sabc5e083: a write that makes an Immunization completed (a create, or an update from a held
;; version that was not completed) needs an active permit Consent of the same patient for the
;; vaccine, dated on or before the occurrence (calendar days).
;; s39278269: an update of a held Immunization that is completed and stays completed is not
;; checked against consents.
(require racket/list racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Immunization")
(define satisfies '("sabc5e083" "s39278269"))

(define (completed? r) (and (hash? r) (equal? (hash-ref r 'status #f) "completed")))
(define (patient-ref r)
  (define p (hash-ref r 'patient #f))
  (and (hash? p) (hash-ref p 'reference #f)))
(define (codings cc)
  (if (hash? cc) (let ([l (hash-ref cc 'coding '())]) (if (list? l) l '())) '()))
(define (codes-of cc)
  (filter string? (map (lambda (c) (and (hash? c) (hash-ref c 'code #f))) (codings cc))))
;; day : string|#f -> "YYYY-MM-DD"|#f   the calendar day of a date or dateTime
(define (day s)
  (and (string? s) (regexp-match? #rx"^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]" s) (substring s 0 10)))

(define (permits? consent patient vaccine-codes occurred)
  (define prov (hash-ref consent 'provision #f))
  (define signed (day (hash-ref consent 'dateTime #f)))
  (and (equal? (hash-ref consent 'status #f) "active")
       (equal? (patient-ref consent) patient)
       (hash? prov)
       (equal? (hash-ref prov 'type #f) "permit")
       (let ([pcs (hash-ref prov 'code '())])
         (and (list? pcs)
              (for*/or ([cc (in-list pcs)] [c (in-list (codes-of cc))]) (member c vaccine-codes))))
       signed occurred
       (not (string>? signed occurred))))

(define (check target previous records)
  (cond
    [(not (completed? target)) #t]
    ;; completed and stays completed: not checked against consents (s39278269)
    [(completed? previous) #t]
    [else
     (define patient (patient-ref target))
     (define vaccine-codes (codes-of (hash-ref target 'vaccineCode #f)))
     (define occurred (day (hash-ref target 'occurrenceDateTime #f)))
     (if (and (string? patient)
              (pair? vaccine-codes)
              (for/or ([c (in-list (records-all records "Consent"))])
                (permits? c patient vaccine-codes occurred)))
         #t
         "A write that creates an Immunization with status completed, or updates a held Immunization whose status is not completed so that it becomes completed, SHALL be refused unless the store holds a Consent with the same patient reference, status active, provision.type permit, a provision.code coding whose code equals the Immunization's vaccineCode coding code, and dateTime on or before the Immunization's occurrenceDateTime (compared as calendar days).")]))
