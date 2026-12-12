#lang racket/base

;;; library-evaluate-test.rkt — Library/$evaluate (cql/operations) held to the reference engine's
;;; kept answers (library-evaluate.rkt; truth/library-evaluate.jsonl.gz, asked and committed before
;;; this toolkit's operation was run on a case). The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase C.
;;;
;;; Every definition's value is the engine's, or differs from it in a way the comparison names (the
;;; engine's own encoding of a value, or its clock): none is under no class, none is an error here
;;; where the engine answered, and none is named by one answer alone. The numbers are floors for
;;; `same` and ceilings for every other class; a class not listed for a guide may not appear.
;;;
;;; As first measured, before any difference was read: 8,530 of 9,051 values the same. What reading
;;; them found is in fhir-examples' and cql's CLAUDE.md (an empty string written as a FHIR string,
;;; and six defects of the engine).
;;;
;;; A guide that is not fetched is skipped (`racket ecosystem/guides.rkt` fetches them); so is the
;;; whole test where the truth file is not there.

(module+ test
  (require rackunit racket/list
           fhir/r4/schemas
           "guides.rkt" "library-evaluate.rkt")

  ;; expected : guide -> (list cases-compared (hash class -> count))
  (define expected
    (hash
     "hl7.fhir.uv.cql"
     (list 8 (hash 'same 203 'time-format-there 6 'error-there 2))
     "fhir.cdc.opioid-cds-r4"
     (list 25 (hash 'same 246 'date-period 15 'clock 2 'bare-there+null-in-list 1))
     "smart.who.int.immunizations"
     (list 550 (hash 'same 8108 'empty-string 470 'error-there 2))))

  (define fetched?
    (for/and ([name (in-hash-keys expected)])
      (let ([g (findf (lambda (g) (equal? (guide-name g) name)) guides)]) (and g (guide-file g) #t))))

  (cond
    [(not (kept-truth)) (printf "  no kept truth: skipped\n")]
    [(not fetched?) (printf "  the guides are not fetched: skipped\n")]
    [else
     (define findings (all-findings))
     (for ([(name spec) (in-hash expected)])
       (define mine (filter (lambda (f) (equal? (case-guide (finding-case f)) name)) findings))
       (define tally
         (for/fold ([h (hash)]) ([f (in-list mine)]) (hash-update h (finding-class f) add1 0)))
       (test-case (format "~a: the cases compared" name)
         (check-equal? (length (remove-duplicates (map finding-case mine))) (first spec)))
       (test-case (format "~a: every value the engine's, or a named difference" name)
         (for ([(class n) (in-hash tally)])
           (define limit (hash-ref (second spec) class #f))
           (check-true (and limit #t) (format "~a: a class not expected here: ~a (~a)" name class n))
           (when limit
             (if (eq? class 'same)
                 (check-true (>= n limit) (format "~a: same ~a, floor ~a" name n limit))
                 (check-true (<= n limit) (format "~a: ~a ~a, ceiling ~a" name class n limit)))))
         (check-true (>= (hash-ref tally 'same 0) (hash-ref (second spec) 'same)))))
     (test-case "no value under no class, none an error here, none named by one answer alone"
       (check-equal? (filter (lambda (f) (memq (finding-class f) '(other error-here missing-here missing-there))) findings)
                     '()))
     (define same (count (lambda (f) (eq? (finding-class f) 'same)) findings))
     (define compared (count (lambda (f) (not (memq (finding-class f) '(error-there not-evaluated)))) findings))
     (printf "  Library/$evaluate against the reference engine: ~a of ~a values the same, ~a a named difference of encoding or clock\n"
             same compared (- compared same))]))
