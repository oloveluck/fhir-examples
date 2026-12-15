#lang racket/base
;; provenance-1: onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner or Device.
;; The generated server resolves only inside the resource or its Bundle; here the type is read from
;; the reference itself (relative, absolute or a contained resource).
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "Provenance")
(define satisfies '("s68e95bc5"))

(define (ref-type target ref)
  (define r (and (hash? ref) (hash-ref ref 'reference #f)))
  (cond
    [(not (string? r)) (and (hash? ref) (hash-ref ref 'type #f))]
    [(string-prefix? r "#")
     (define id (substring r 1))
     (define c (findf (lambda (c) (and (hash? c) (equal? (hash-ref c 'id #f) id)))
                      (let ([cs (hash-ref target 'contained '())]) (if (list? cs) cs '()))))
     (and c (hash-ref c 'resourceType #f))]
    [else
     (define parts (string-split (car (string-split (string-append r " ") "?")) "/"))
     ;; [...]/Type/id or [...]/Type/id/_history/v
     (define ps (if (and (>= (length parts) 4) (equal? (list-ref parts (- (length parts) 2)) "_history"))
                    (drop-right parts 2) parts))
     (and (>= (length ps) 2) (list-ref ps (- (length ps) 2)))]))

(define (check target previous records)
  (define agents (let ([a (hash-ref target 'agent '())]) (if (list? a) a '())))
  (define bad
    (for/first ([a (in-list agents)]
                #:when (and (hash? a)
                            (member (ref-type target (hash-ref a 'who #f)) '("Practitioner" "Device"))
                            (not (hash-ref a 'onBehalfOf #f))))
      a))
  (or (not bad)
      "provenance-1: onBehalfOf SHALL be present when Provenance.agent.who is a Practitioner or Device"))
