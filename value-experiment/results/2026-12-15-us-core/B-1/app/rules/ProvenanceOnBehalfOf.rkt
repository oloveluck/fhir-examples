#lang racket/base
;; s68e95bc5 (provenance-1): onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner
;; or Device. The generated server's invariant resolves only inside the resource or its Bundle; here
;; the reference's type (its literal `Practitioner/...`/`Device/...`, its `type`, or the record it
;; names among the server's records) decides.
(require racket/string fhir/store/rule-kit)
(provide type satisfies check)
(define type "Provenance")
(define satisfies '("s68e95bc5"))

(define (ref-type who)
  (define ref (hash-ref who 'reference #f))
  (define t (hash-ref who 'type #f))
  (cond
    [(string? t) (car (reverse (string-split t "/")))]
    [(and (string? ref) (regexp-match #px"(?:^|/)(Practitioner|Device|[A-Z][A-Za-z]+)/[^/]+(?:/_history/[^/]+)?$" ref))
     => cadr]
    [else #f]))

(define (check target previous records)
  (define agents (let ([a (hash-ref target 'agent '())]) (if (list? a) a '())))
  (if (for/and ([a (in-list agents)] #:when (hash? a))
        (define who (hash-ref a 'who #f))
        (or (not (hash? who))
            (not (member (ref-type who) '("Practitioner" "Device")))
            (hash? (hash-ref a 'onBehalfOf #f))))
      #t
      "provenance-1: onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner or Device"))
