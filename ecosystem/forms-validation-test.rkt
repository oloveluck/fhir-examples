#lang racket/base

;;; forms-validation-test.rkt — the floors of forms-validation.rkt: a QuestionnaireResponse held to
;;; its Questionnaire, beside HL7's validator, over the guides' forms. Skipped, with a note, where
;;; the guides are not fetched (racket ecosystem/guides.rkt).
;;;
;;; The first set (794 cases HL7's validator decides) was read: as first measured 739 broke the
;;; same rules for both validators. The second set (611) was measured before any of it was read:
;;; 606. What is held now, for both: every case the same rules, but for the codes HL7's validator
;;; says it could not validate offline, which this validator decides from the value set the form
;;; contains.

(require rackunit racket/list "forms.rkt" "forms-validation.rkt")

(define (count-of os class) (count (lambda (o) (eq? (outcome-class o) class)) os))

;; floors : set -> (hash guide -> (list same undecided-there raised-there))
(define floors
  (hash 1 (hash "hl7.fhir.uv.sdc" '(125 4 3) "smart.who.int.immunizations" '(650 0 17) "hl7.fhir.uv.cpg" '(15 0 0))
        2 (hash "hl7.fhir.uv.sdc" '(109 3 4) "smart.who.int.immunizations" '(499 0 22))))

(for* ([set (in-list '(1 2))] [(name floor) (in-hash (hash-ref floors set))])
  (define os (parameterize ([current-form-set set]) (guide-outcomes name)))
  (cond
    [(not os) (printf "forms-validation-test: ~a is not fetched or not labelled: skipped\n" name)]
    [else
     (test-case (format "~a, set ~a: the rules a response breaks, as HL7's validator names them" name set)
       (check-true (>= (count-of os 'same) (car floor)) (format "same: ~a" (count-of os 'same)))
       (check-true (<= (count-of os 'undecided-there) (cadr floor)))
       (check-equal? (count-of os 'raised-there) (caddr floor))
       ;; nothing under no class
       (check-equal? (for/list ([o (in-list os)] #:when (eq? (outcome-class o) 'differs))
                       (list (outcome-case o) (outcome-there o) (outcome-here o)))
                     '()))]))
