#lang racket/base

;;; measure-reports-test.rkt — the floors of measure-reports.rkt: WHO's immunization measures against
;;; the reference engine's kept answers, and CPG's published MeasureReports. Skipped, with a note,
;;; where a guide is not fetched (racket ecosystem/guides.rkt).

(require rackunit racket/list "measure-reports.rkt")

(define (count-of outcomes class) (count (lambda (o) (eq? (outcome-class o) class)) outcomes))
(define (unnamed outcomes) (filter (lambda (o) (memq (outcome-class o) '(differs error))) outcomes))

(define who (who-outcomes))
(cond
  [(not who) (printf "measure-reports-test: WHO's guide or the kept truth is not here: skipped\n")]
  [else
   (test-case "WHO's 41 measures, three ways: the reference engine's populations and scores"
     (check-equal? (length who) 164)
     (check-true (>= (count-of who 'same) 160) (format "same: ~a" (count-of who 'same)))
     ;; the one measure whose library is in `context Immunization`: four questions, no more
     (check-true (<= (count-of who 'other-context) 4))
     (check-equal? (remove-duplicates (map outcome-measure (filter (lambda (o) (eq? (outcome-class o) 'other-context)) who)))
                   '("IMMZIND44"))
     (check-equal? (map (lambda (o) (list (outcome-measure o) (outcome-asked o) (outcome-detail o))) (unnamed who)) '()))])

(define cpg (cpg-outcomes))
(cond
  [(not cpg) (printf "measure-reports-test: CPG's guide is not here: skipped\n")]
  [else
   (test-case "CPG's nine published MeasureReports"
     (check-equal? (length cpg) 9)
     (check-true (>= (count-of cpg 'same) 6) (format "same: ~a" (count-of cpg 'same)))
     (check-true (<= (count-of cpg 'published-otherwise) 3))
     (check-equal? (map (lambda (o) (list (outcome-asked o) (outcome-detail o))) (unnamed cpg)) '()))])
