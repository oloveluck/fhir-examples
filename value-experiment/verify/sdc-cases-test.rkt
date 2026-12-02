#lang racket/base

;;; sdc-cases-test.rkt — this toolkit's validator beside HL7's on SDC 4.0.0's first set
;;; (PROTOCOL.md, "the gaps J left, and the next unread sets" and its second pass): four profiles
;;; of Questionnaires, 736 cases judged by HL7's validator, every one read since. Floors that only
;;; rise, where the guide and the dependencies it was measured with have been fetched
;;; (`raco fhir fetch hl7.terminology.r4 7.1.0`, `hl7.fhir.uv.extensions.r4 5.3.0-ballot-tc1`,
;;; `hl7.fhir.uv.tools.r4 1.1.2` into ig-servers/packages; SDC's two large dependencies,
;;; hl7.fhir.r4.examples and hl7.fhir.uv.xver-r5.r4, were not there when it was measured).
;;;
;;; The 19 cases left, each named in RESULTS.md: 13 are one published example and its changes,
;;; which HL7's validator refuses by a context invariant of a NEWER extensions package than the
;;; guide declares; 2 turn on R4's que-12 as HL7's validator corrects it; 2 are HL7's validator
;;; holding an item three deep to the profile where it holds one two deep to the base type; and 2
;;; are refused here and passed there, by decision: a date that is no date, two items deep.

(require rackunit racket/list
         "sdc-guide.rkt"
         (only-in fhir/package-set missing-dependencies)
         "profile-cases.rkt")

(define wanted '("hl7.terminology.r4" "hl7.fhir.uv.extensions.r4" "hl7.fhir.uv.tools.r4"))

(cond
  [(not (file-exists? guide-file)) (printf "sdc-cases-test: SDC 4.0.0 is not fetched: skipped\n")]
  [(for/or ([m (in-list (missing-dependencies guide-file))]) (member (car m) wanted))
   (printf "sdc-cases-test: SDC's terminology, extensions or tools package is not fetched: skipped\n")]
  [else
   (define rows (agreement))
   (define (over? r) (and (caddr r) (not (cadddr r))))
   (define sample (filter (lambda (r) (sample-case? (car r) (cadr r))) rows))
   (printf "SDC 4.0.0: this toolkit's validator and HL7's give the same verdict on ~a of ~a cases; it refuses ~a that HL7's passes\n"
           (count agree? rows) (length rows) (count over? rows))
   (check-equal? (length rows) 736)
   (check-true (>= (count agree? rows) 717) "agreement with HL7's validator on SDC fell")
   (check-true (<= (count over? rows) 2) "refused more on SDC that HL7's validator passes")
   (check-equal? (count agree? sample) (length sample) "every sample case")])
