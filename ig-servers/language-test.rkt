#lang racket/base

;;; language-test.rkt — the language derived from a guide (`#lang fhir/ig <guide>`, the fhir
;;; repository's fhir/ig), held to the guides fetched into packages/: every published resource
;;; that claims one of the guide's profiles is stated as a form in the guide's words, that form
;;; built again is the resource, and it compiles with no error but for the examples named here.
;;; A guide not fetched is skipped (the test never touches the network). The four guides fhir-spec
;;; vendors are held in the fhir repository (fhir-validation/tests/ig-language-test.rkt).

(require racket/list racket/string
         (only-in fhir/spec-package current-package-directories)
         "fetch.rkt")

;; (name version claiming differ refused): `refused` are the guide's own examples this
;; toolkit's validator refuses, each for the reason beside it
(define guides
  '(("hl7.fhir.us.qicore" "6.0.0" 82 21 ())
    ("ch.fhir.ig.ch-core" "6.0.0" 45 29 ())
    ("hl7.fhir.us.carin-bb" "2.2.0" 42 26 ())
    ("hl7.fhir.uv.sdc" "4.0.0" 59 53 ())
    ("hl7.fhir.us.davinci-pdex-plan-net" "1.2.0" 49 49 ())
    ;; FR Core slices Organization.identifier by `type` and gives the slices their value below it
    ;; (`type.coding.system`): the slicing cannot be evaluated, which is said of each Organization
    ;; (the rule that follows HL7's validator since experiment N; not asked of HL7's on this guide)
    ("hl7.fhir.fr.core" "2.2.0" 30 23 ("Organization/hopitaltest-eg-4-members" "Organization/hopitaltest-ej-350005179"))
    ("hl7.fhir.be.core" "2.2.0" 9 6 ())))

(module+ test
  (require rackunit fhir/tests/ig-language-harness)
  (parameterize ([current-package-directories (cons (packages-dir) (current-package-directories))])
    (for ([row (in-list guides)])
      (define-values (name version claiming differ refused) (apply values row))
      (cond
        [(not (file-exists? (build-path (packages-dir) (format "~a-~a.tgz" name version))))
         (printf "  ~a ~a: not fetched, skipped\n" name version)]
        [else
         (define t (language-law (format "~a ~a" name version)))
         (report-law t)
         (check-equal? (hash-ref t 'claiming) claiming name)
         (check-equal? (hash-ref t 'words) claiming (format "~a: every resource in the guide's words" name))
         (check-equal? (hash-ref t 'unstated) '() name)
         (check-equal? (sort (map car (hash-ref t 'invalid)) string<?) (sort refused string<?) (format "~a: forms that do not compile" name))
         (check-true (>= (hash-ref t 'differ) differ) (format "~a: forms the guide's words write otherwise" name))]))))
