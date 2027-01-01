#lang racket/base

;;; r4-map-test.rkt — a map packed in an R4 guide is an R4 StructureMap, and reads back as the same
;;; map. It was written in R5's form (no typeMode, no contextType, a call's `parameter`, a concept
;;; map's `relationship`), which R4 refuses: a server stored it "as published", with its errors.

(require rackunit racket/file racket/list racket/string
         fsh/project
         (only-in fhir/package read-package)
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/spec-package spec-package-path)
         (only-in fhir/conformance/validate validate-issues issue-severity issue-path issue-msg)
         (only-in fhir/result/result ok-value)
         (only-in fml/parser/parse parse-fml)
         (only-in fml/print fml->text)
         (only-in fml/structuremap structuremap->fml))

(define map-text #<<MAP
/// url = 'http://example.org/g/StructureMap/FormToPatient'
/// name = 'FormToPatient'

conceptmap "sexes" {
  prefix s = "http://example.org/sexes"
  prefix t = "http://hl7.org/fhir/administrative-gender"
  s:f == t:female
}

uses "http://hl7.org/fhir/StructureDefinition/QuestionnaireResponse" alias Form as source
uses "http://hl7.org/fhir/StructureDefinition/Patient" alias Patient as target

group FormToPatient(source form : Form, target patient : Patient) {
  form.item as item where (linkId = 'sex') then {
    item.answer as a -> patient.gender = translate(a, '#sexes', 'code') "sex";
  } "item";
  form -> patient.name as name then Name(form, name) "name";
}

group Name(source form, target name) {
  form.status as s -> name.text = s "text";
}
MAP
  )

(define dir (make-temporary-directory "r4-map-~a"))
(define (pack version)
  (define project (build-path dir version))
  (make-directory* project)
  (display-to-file (format "id: example.g\ncanonical: http://example.org/g\nname: G\nversion: 0.1.0\nfhirVersion: ~a\nstatus: draft\n" version)
                   (build-path project "sushi-config.yaml"))
  (display-to-file "Instance: p\nInstanceOf: Patient\n* active = true\n" (build-path project "p.fsh"))
  (display-to-file map-text (build-path project "FormToPatient.map"))
  (define tgz (build-path dir (string-append version ".tgz")))
  (void (pack-project! (compile-project project) tgz))
  (define-values (_m resources _examples) (read-package tgz))
  (for/first ([r (in-list resources)] #:when (equal? (hash-ref (cdr r) 'resourceType) "StructureMap")) (cdr r)))

(define (errors sm core)
  (parameterize ([current-sd-packages (list (spec-package-path core))])
    (for/list ([i (in-list (validate-issues sm))] #:when (member (issue-severity i) '("error" "fatal")))
      (format "~a: ~a" (issue-path i) (issue-msg i)))))

(define r4 (pack "4.0.1"))
(check-equal? (errors r4 "hl7.fhir.r4.core.tgz") '())
(define call (car (hash-ref (second (hash-ref (first (hash-ref r4 'group)) 'rule)) 'dependent)))
(check-equal? (hash-ref call 'variable) '("form" "name"))
(check-equal? (hash-ref (first (hash-ref (first (hash-ref (first (hash-ref (first (hash-ref r4 'contained)) 'group)) 'element)) 'target)) 'equivalence)
              "equivalent")
(define r5 (pack "5.0.0"))
(check-false (hash-has-key? (first (hash-ref r5 'group)) 'typeMode))

;; either form is the same map
(check-equal? (fml->text (structuremap->fml r4)) (fml->text (structuremap->fml r5)))
(delete-directory/files dir)
