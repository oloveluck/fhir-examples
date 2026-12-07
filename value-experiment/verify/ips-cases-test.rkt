#lang racket/base

;;; ips-cases-test.rkt — this toolkit's validator beside HL7's on IPS 2.0.1 (PROTOCOL.md,
;;; "V-profile: a resource inside a resource, and a set nobody read" and its second pass): every
;;; profile two published examples claim, 599 cases (155 of its document Bundle), HL7's verdicts
;;; committed before this validator was asked. As first measured, unread: 554, none refused that
;;; HL7's passes. Every disagreement has been read since. Floors that only rise, where the
;;; packages IPS declares are fetched (into ig-servers/packages).
;;;
;;; The 34 cases left, each named in RESULTS.md: 32 are HL7's validator, run with no terminology
;;; server, unable to hold an Observation's LOINC code to the value set a profile requires: it
;;; takes the Observation for every such profile's and refuses the entry as matching more than
;;; one slice — three of IPS's own published Bundles among them, and every change made to those.
;;; One is a DICOM code HL7's validator knows from a package this context does not hold; one a
;;; Range whose two units differ, where FHIR's rng-2 answers nothing (held here, failed there).

(require rackunit racket/list
         "ips-guide.rkt"
         (only-in fhir/package-set missing-dependencies)
         "profile-cases.rkt")

(current-profile-set 'all)

(cond
  [(pair? (missing-dependencies guide-file))
   (printf "ips-cases-test: a package IPS declares is not fetched (~a): skipped\n" (map car (missing-dependencies guide-file)))]
  [else
   (define rows (agreement))
   (define (over? r) (and (caddr r) (not (cadddr r))))
   (printf "IPS 2.0.1: this toolkit's validator and HL7's give the same verdict on ~a of ~a cases; it refuses ~a that HL7's passes\n"
           (count agree? rows) (length rows) (count over? rows))
   (check-equal? (length rows) 599)
   (check-true (>= (count agree? rows) 565) "agreement with HL7's validator on IPS fell")
   (check-equal? (count over? rows) 0 "refused on IPS what HL7's validator passes")])
