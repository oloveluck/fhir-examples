#lang racket/base

;;; measure-requirements-test.rkt — `Measure/$data-requirements` held to the effective data
;;; requirements the 71 eCQMs publish of themselves (measure-requirements.rkt), where the content
;;; is fetched. Floors, and nothing under no rule: cql states no requirement that is not published
;;; (as written, or as the wider form of a published one), and every published requirement cql
;;; does not state is one of cql's with more filters, or a medication by reference.

(require rackunit racket/list "ecqm.rkt" "measure-requirements.rkt")

(cond
  [(not (ecqm-ready?))
   (printf "measure-requirements-test: the eCQM content is not fetched (racket ecosystem/ecqm.rkt): nothing checked\n")]
  [else
   (define cs (map measure-comparison (ecqm-measures)))
   (define totals
     (for/fold ([h (hash)]) ([c (in-list cs)])
       (for/fold ([h h]) ([(k v) (in-hash (classed c))]) (hash-update h k (lambda (n) (+ n v)) 0))))
   (define same (apply + (map comparison-same cs)))
   (printf "Measure/$data-requirements: ~a requirements as published; ~a published with more filters; ~a published for a medication by reference\n"
           same (hash-ref totals 'narrowed-there) (hash-ref totals 'by-reference))
   (check-equal? (length cs) 71)
   (check-true (>= same 1407) (format "~a the same" same))
   (check-equal? (hash-ref totals 'here-only) 0)
   (check-equal? (hash-ref totals 'there-only) 0)])
