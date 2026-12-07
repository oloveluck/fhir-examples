#lang racket/base

;;; chcore-cases-test.rkt — this toolkit's validator beside HL7's on CH Core 6.0.0 (PASS2.md, 2;
;;; RESULTS-2.md, "After the fact: CH Core, read"): every profile two published examples claim,
;;; 862 cases judged by HL7's validator (7.0.9) before any library was asked. As first measured,
;;; unread, the two gave the same verdict on 828; every disagreement has been read since, and the
;;; causes — a resource inside a Bundle held to the profiles it claims, a reference names and a
;;; slice is told by; a datatype profile inside a slice; an extension slice typed with a profile
;;; of another extension — are the validator's now. Floors that only rise, where the guide and
;;; the dependencies it declares are fetched (ch.fhir.ig.ch-term 3.3.0, hl7.terminology.r4 7.0.1,
;;; hl7.fhir.uv.extensions.r4 5.3.0-ballot-tc1, into ig-servers/packages).

(require rackunit racket/list
         "chcore-guide.rkt"
         (only-in fhir/package-set missing-dependencies)
         "../../value-experiment/verify/profile-cases.rkt")

(current-profile-set 'all)

(cond
  [(not (file-exists? guide-file)) (printf "chcore-cases-test: CH Core 6.0.0 is not fetched: skipped\n")]
  [(pair? (missing-dependencies guide-file))
   (printf "chcore-cases-test: a package CH Core declares is not fetched (~a): skipped\n"
           (map car (missing-dependencies guide-file)))]
  [else
   (define rows (agreement))
   (define (over? r) (and (caddr r) (not (cadddr r))))
   (printf "CH Core 6.0.0: this toolkit's validator and HL7's give the same verdict on ~a of ~a cases; it refuses ~a that HL7's passes\n"
           (count agree? rows) (length rows) (count over? rows))
   (check-equal? (length rows) 862)
   (check-true (>= (count agree? rows) 862) "agreement with HL7's validator on CH Core fell")
   (check-equal? (count over? rows) 0 "refused on CH Core what HL7's validator passes")])
