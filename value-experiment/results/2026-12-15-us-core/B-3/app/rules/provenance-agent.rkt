#lang racket/base
;; provenance-1 (s68e95bc5): onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner
;; or Device. The profile's invariant resolves only inside the resource; a stored reference is
;; resolved here by its type, a contained one by the contained resource's type.
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Provenance")
(define satisfies '("s68e95bc5"))

(define msg "provenance-1: onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner or Device")

;; who-type : Provenance Reference -> string | #f
(define (who-type target who)
  (define ref (and (hash? who) (hash-ref who 'reference #f)))
  (cond
    [(not (string? ref)) (and (hash? who) (let ([t (hash-ref who 'type #f)]) (and (string? t) t)))]
    [(string-prefix? ref "#")
     (for/or ([c (in-list (let ([cs (hash-ref target 'contained '())]) (if (list? cs) cs '())))])
       (and (hash? c) (equal? (hash-ref c 'id #f) (substring ref 1)) (hash-ref c 'resourceType #f)))]
    [else
     ;; [base/]Type/id[/_history/v]
     (define m (regexp-match #px"(?:^|/)([A-Z][A-Za-z]+)/[A-Za-z0-9.-]{1,64}(?:/_history/[^/]+)?$" ref))
     (and m (cadr m))]))

(define (check target previous records)
  (define agents (let ([a (hash-ref target 'agent '())]) (if (list? a) a '())))
  (or (for/or ([a (in-list agents)] #:when (hash? a))
        (and (member (who-type target (hash-ref a 'who #f)) '("Practitioner" "Device"))
             (not (hash-ref a 'onBehalfOf #f))
             msg))
      #t))
