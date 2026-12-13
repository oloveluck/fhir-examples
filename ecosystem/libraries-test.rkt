#lang racket/base

;;; libraries-test.rkt — the published Libraries held to their own CQL (libraries.rkt): how many
;;; entries of `parameter`, `dataRequirement` and `relatedArtifact` are the same as cql's
;;; translator states them, and every difference in a named class. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase C.
;;;
;;; The numbers are floors for `same` and ceilings for every other class: a class may shrink, an
;;; agreement may grow, and a class that is not listed for a guide may not appear at all. No entry
;;; of a published `parameter` or `dataRequirement` list is under no class (`other`). A guide that
;;; is not fetched is skipped (`racket ecosystem/guides.rkt` fetches them).

(module+ test
  (require rackunit racket/list
           "guides.rkt" "libraries.rkt")

  ;; expected : guide -> (list Libraries (hash (cons element class) -> count))
  (define expected
    (hash
     "hl7.fhir.uv.cql"
     (list 9 (hash '(parameter . same) 225
                   '(dataRequirement . same) 16 '(dataRequirement . context-here) 4
                   '(dataRequirement . through-a-reference) 1
                   '(relatedArtifact . same) 41))
     "hl7.fhir.uv.cpg"
     (list 20 (hash '(parameter . same) 186
                    '(dataRequirement . same) 56 '(dataRequirement . context-here) 20
                    '(relatedArtifact . same) 27 '(relatedArtifact . include-here) 20))
     "hl7.fhir.uv.sdc"
     (list 1 (hash '(parameter . same) 20
                   '(dataRequirement . same) 6 '(dataRequirement . context-here) 1 '(dataRequirement . stale-there) 8
                   '(relatedArtifact . same) 2 '(relatedArtifact . declared-here) 1 '(relatedArtifact . include-here) 1
                   '(relatedArtifact . not-in-the-cql) 1 '(relatedArtifact . version-there) 2))
     "fhir.cdc.opioid-cds-r4"
     (list 27 (hash '(parameter . same) 254 '(parameter . wider-there) 24
                    '(dataRequirement . same) 21 '(dataRequirement . from-includes) 3
                    '(dataRequirement . must-support-there) 20 '(dataRequirement . narrowed-there) 2
                    '(dataRequirement . through-a-reference) 1
                    '(relatedArtifact . same) 137 '(relatedArtifact . model-there) 23))
     "smart.who.int.immunizations"
     (list 279 (hash '(parameter . same) 4598
                     '(dataRequirement . same) 44 '(dataRequirement . context-here) 5
                     '(relatedArtifact . same) 1181 '(relatedArtifact . elsewhere-there) 41
                     '(relatedArtifact . include-here) 276))
     "hl7.fhir.us.cqfmeasures"
     (list 27 (hash '(parameter . same) 328 '(parameter . not-in-the-cql) 9
                    '(dataRequirement . same) 157 '(dataRequirement . context-here) 3
                    '(dataRequirement . from-includes) 52 '(dataRequirement . narrowed-here) 15
                    '(dataRequirement . narrowed-there) 28 '(dataRequirement . stale-there) 8
                    '(dataRequirement . unlisted-there) 10
                    '(relatedArtifact . same) 271 '(relatedArtifact . declared-here) 7
                    '(relatedArtifact . elsewhere-there) 34 '(relatedArtifact . from-includes) 61
                    '(relatedArtifact . include-here) 1 '(relatedArtifact . model-there) 25
                    '(relatedArtifact . not-in-the-cql) 9 '(relatedArtifact . version-there) 20))))

  (define totals (make-hash))
  (for ([(name spec) (in-hash expected)])
    (define g (findf (lambda (g) (equal? (guide-name g) name)) guides))
    (cond
      [(not (and g (guide-file g))) (printf "  ~a: not fetched, skipped\n" name)]
      [else
       (define t (tally (guide-findings g)))
       (define classes (cadr spec))
       (test-case name
         ;; every Library that carries its CQL translates and is compared
         (check-equal? (hash-ref t '(library . compared) 0) (car spec))
         (check-equal? (hash-ref t '(library . not-translated) 0) 0)
         (for ([(k n) (in-hash t)] #:unless (eq? (car k) 'library))
           (hash-update! totals k (lambda (m) (+ m n)) 0)
           (cond [(eq? (cdr k) 'same)
                  (check-true (>= n (hash-ref classes k 0)) (format "~a ~a: ~a the same, the floor is ~a" name (car k) n (hash-ref classes k 0)))]
                 [else
                  (check-true (hash-has-key? classes k) (format "~a: ~a ~a is a class this guide did not have (~a)" name (car k) (cdr k) n))
                  (check-true (<= n (hash-ref classes k 0)) (format "~a ~a ~a: ~a, the ceiling is ~a" name (car k) (cdr k) n (hash-ref classes k 0)))]))
         (for ([k (in-hash-keys classes)] #:when (eq? (cdr k) 'same))
           (check-true (hash-has-key? t k) (format "~a: no ~a is the same" name (car k)))))]))

  ;; over the six guides that hold Libraries with CQL (when all are fetched): the write-up's totals
  (when (for/and ([name (in-hash-keys expected)])
          (let ([g (findf (lambda (g) (equal? (guide-name g) name)) guides)]) (and g (guide-file g))))
    (test-case "the totals the plan states"
      ;; (5,609 and 35 until two definitions that subtract a choice from a choice were typed as
      ;; the reference types them: an Integer, where this translator had said nothing)
      (check-true (>= (hash-ref totals '(parameter . same) 0) 5611))
      (check-true (<= (for/sum ([(k n) (in-hash totals)] #:when (and (eq? (car k) 'parameter) (not (eq? (cdr k) 'same)))) n) 33))
      (check-true (>= (hash-ref totals '(dataRequirement . same) 0) 300))
      (check-true (>= (hash-ref totals '(relatedArtifact . same) 0) 1659))
      (for ([element (in-list '(parameter dataRequirement relatedArtifact))])
        (check-equal? (hash-ref totals (cons element 'other) 0) 0 (format "~a under no class" element))))))
