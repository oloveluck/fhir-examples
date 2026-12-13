#lang racket/base

;;; attribution.rkt — where cql's speed on the 71 measures comes from: the same cases, warm, under
;;; one evaluator setting a process (the setting is read from the environment when cql loads).
;;;
;;;   racket attribution.rkt LABEL [measure …]      prints one line: LABEL, right, median and total
;;;
;;; run-attribution.sh runs it under each setting:
;;;   interpreter   CQL_ELM_EVALUATOR=tree and every experiment off: the ELM walked node by node,
;;;                 FHIRHelpers interpreted from its CQL, no caches or indexes (an ELM interpreter,
;;;                 as cqf-fhir-cr and cql-execution are)
;;;   walker        the ELM walked, with FHIRHelpers native and the caches and indexes
;;;   closures      CQL_ELM_EVALUATOR=compiled: each node compiled once into a closure
;;;   default       a node walked first, then compiled through the Core IR with its passes
;;;   no-natives    the default with FHIRHelpers interpreted (CQL_EXPERIMENT_OFF=NATIVES)

(require racket/list racket/format racket/math
         "../../ecosystem/ecqm.rkt"
         (only-in "../../ecosystem/ecqm-cases.rkt" expected-groups)
         (only-in "compare.rkt" ours-answers answer-warm right?))

(define (median xs) (let ([s (sort xs <)] [n (length xs)])
                      (if (odd? n) (list-ref s (quotient n 2)) (/ (+ (list-ref s (sub1 (quotient n 2))) (list-ref s (quotient n 2))) 2))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define label (car args))
  (define measures (if (null? (cdr args)) (ecqm-measures) (cdr args)))
  (define-values (right warms)
    (for/fold ([right 0] [warms '()]) ([m (in-list measures)])
      (define answers (ours-answers m))
      (for/fold ([right right] [warms warms]) ([c (in-list (ecqm-cases m))])
        (define a (hash-ref answers (ecqm-case-patient c)))
        (values (+ right (if (right? (map car (expected-groups (ecqm-case-report c))) a) 1 0))
                (cons (answer-warm a) warms)))))
  (printf "| ~a | ~a | ~a ms | ~a s |\n" label right (~r (median warms) #:precision 3)
          (~r (/ (apply + warms) 1000) #:precision 2)))
