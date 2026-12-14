#lang racket/base

;;; ecqm-cases-test.rkt — `cql/measure` held to the eCQM content's 3,509 test cases (ecqm-cases.rkt),
;;; where the content is fetched (`racket ecosystem/ecqm.rkt`; it is not vendored: 359 MB).
;;; Floors that only rise, and no difference under no class: every case that is not MADiE's expected
;;; result is of a class decided by evidence (ecqm-cases.rkt's header) or is one of the cases named
;;; here, each read and given its reason.
;;;
;;; As first measured (the engine before phase E: proportion scoring, patient-based): 2,906 the same,
;;; 32 of 71 measures with every case. About three and a half minutes.

(require rackunit racket/list "ecqm.rkt" "ecqm-cases.rkt")

;; The cases under no class, by id, each with why it is not MADiE's answer.
(define named
  (hash
   ;; MADiE counts a numerator exclusion for an episode that is not in the numerator. The Quality
   ;; Measure guide (ratio measures): "Numerator Exclusion: Identify that subset of the Numerator
   ;; that meets the Numerator Exclusion criteria."
   "21d7f7e1-3977-4227-8792-2e316460326f" "CMS1017: a numerator exclusion outside the numerator"
   "4d82afdc-16a1-4f82-849f-10ed8bf9d9a0" "CMS1017: a numerator exclusion outside the numerator"
   "76c1dbbc-10c3-43af-acd3-41cf5d4838eb" "CMS1017: a numerator exclusion outside the numerator"
   "951a2d40-7274-4820-bfa5-51d28cfd91ab" "CMS1017: a numerator exclusion outside the numerator"
   ;; the Encounter's diagnoses refer to `Resource/BleedingDisorder-81e0` and
   ;; `Resource/severe-maternal-morbidity-diagnoses-adc1`: the case as exported holds no resource
   ;; of those ids (its two Conditions have other ids), so no diagnosis is found
   "62e987f4-91e2-40d5-add1-ff824422bda5" "CMS1028: diagnoses that refer to ids the export lacks"
   ;; an LDL result whose quantity names the system `https://ucum.org`: FHIRHelpers.ToQuantity
   ;; raises its Message of severity Error, which stops evaluation (CQL: "Error … the only severity
   ;; that stops evaluation"); MADiE's engine goes on
   "6da189af-7eb0-47b0-8c77-905944706aa1" "Statin therapy: a Message of severity Error stops evaluation"))

(cond
  [(not (ecqm-ready?))
   (printf "ecqm-cases-test: the eCQM content is not fetched (racket ecosystem/ecqm.rkt): nothing checked\n")]
  [else
   (define outcomes (append-map measure-outcomes (ecqm-measures)))
   (define (of class) (filter (lambda (o) (eq? (outcome-class o) class)) outcomes))
   (define whole
     (for/sum ([m (in-list (ecqm-measures))])
       (if (for/and ([o (in-list outcomes)] #:when (equal? (outcome-measure o) m)) (eq? (outcome-class o) 'same)) 1 0)))
   (printf "eCQM cases: ~a of ~a the same as MADiE's expected results; ~a of ~a measures with every case\n"
           (length (of 'same)) (length outcomes) whole (length (ecqm-measures)))
   (printf "  ~a the seconds-and-milliseconds rule; ~a a value set the content lacks; ~a the reference engine's answer; ~a named\n"
           (length (of 'subsecond)) (length (of 'no-value-set)) (length (of 'as-reference))
           (+ (length (of 'differs)) (length (of 'error))))
   (check-equal? (length outcomes) 3509)
   ;; floors
   (check-true (>= (length (of 'same)) 3452) (format "~a the same" (length (of 'same))))
   (check-true (>= whole 60) (format "~a measures whole" whole))
   ;; ceilings: a class does not grow. The one subsecond case (HF beta-blocker, d528720a): a heart
   ;; rate at 14:40:00 during an encounter from 14:40:00.000 — at its start by CQL's text, unknown
   ;; when the two are separate precisions, as cql-execution compares them (75 cases were the other
   ;; way when cql read them as separate: a difference in days, which cql-execution reads as decimals)
   (check-true (<= (length (of 'subsecond)) 1))
   (check-true (<= (length (of 'no-value-set)) 43))
   (check-true (<= (length (of 'as-reference)) 7))
   ;; the other third party: wherever the reference engine gives MADiE's populations, so does
   ;; cql/measure (the engine gives them for 2,528 cases and no report for 753)
   (define (theirs r) (filter (lambda (o) (eq? (outcome-reference o) r)) outcomes))
   (printf "  the reference engine: MADiE's populations for ~a cases, others for ~a, no report for ~a\n"
           (length (theirs 'agrees)) (length (theirs 'differs)) (length (theirs 'raises)))
   ;; (but the subsecond case: the reference engine compares as separate precisions there too)
   (check-equal? (for/list ([o (in-list (theirs 'agrees))] #:unless (memq (outcome-class o) '(same subsecond))) (outcome-case o)) '())
   ;; nothing under no class but the named cases
   (for ([o (in-list (append (of 'differs) (of 'error)))])
     (check-true (hash-has-key? named (outcome-case o))
                 (format "~a ~a (~a) is under no class:\n~a" (outcome-measure o) (outcome-name o) (outcome-case o) (outcome-detail o))))])
