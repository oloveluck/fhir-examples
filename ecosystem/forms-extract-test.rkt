#lang racket/base

;;; forms-extract-test.rkt — `QuestionnaireResponse/$extract` held two ways (forms-extract.rkt):
;;;   1. to the guide's rules, case by case: what the written cases and the guide's own examples
;;;      must give is asserted here from the guide's sentences ("Form Data Extraction"), whatever a
;;;      reference answers;
;;;   2. beside three third parties, each for the mechanism it does, their answers kept before this
;;;      toolkit's operation was run on a case: HL7's StructureMap engine (map-based), CSIRO's
;;;      sdc-template-extract (template-based), cqf-fhir-cr (observation- and definition-based).
;;;      A floor of cases with the same facts; every other case under a named cause, every fact one
;;;      side alone states under a named class; nothing under none.
;;; The cases over a guide's own forms need the guide fetched (`racket ecosystem/guides.rkt`): they
;;; are skipped, with a note, where it is not.

(require rackunit racket/list racket/string
         "forms-extract.rkt" "guides.rkt")

(define sdc? (pair? (guide-resources (guide-named "hl7.fhir.uv.sdc"))))
(define who? (pair? (guide-resources (guide-named "smart.who.int.immunizations"))))

;; answers, asked once a case
(define asked (make-hash))
(define (answer name) (hash-ref! asked name (lambda () (extracted-here (case-named name)))))
;; resources : case-name -> (listof Part)   what was extracted
(define (resources name) (parts (result-of (answer name))))
(define (of-type name type) (filter (lambda (p) (equal? (car p) type)) (resources name)))
(define (says? part fact) (and (member fact (cdr part)) #t))
;; the-one : case-name type fact -> Part | #f   the resource of the type that states the fact
(define (the-one name type fact) (findf (lambda (p) (says? p fact)) (of-type name type)))
;; issues : case-name -> (listof string)   what the operation said beside its result
(define (issues name)
  (define a (answer name))
  (for*/list ([p (in-list (hash-ref a 'parameter '()))] #:when (equal? (hash-ref p 'name #f) "issues")
              [i (in-list (hash-ref (hash-ref p 'resource (hasheq)) 'issue '()))])
    (format "~a: ~a" (hash-ref i 'severity "") (hash-ref i 'diagnostics ""))))

(test-case "observation-based extraction, by the guide's rules"
  ;; "extraction … for an item … if the extension is true on the item, its code, or an ancestor":
  ;; at the root, every coded question that is answered; an answer each for a repeating question
  (check-equal? (length (resources "obs-root")) 4)
  (check-equal? (length (filter (lambda (p) (says? p "code.coding[0].code = 75325-1")) (resources "obs-root"))) 2)
  ;; a decimal with a unit is a Quantity, a boolean a boolean, a coding a CodeableConcept
  (let ([weight (the-one "obs-root" "Observation" "code.coding[0].code = 29463-7")])
    (check-true (says? weight "valueQuantity.value = 72.5"))
    (check-true (says? weight "valueQuantity.code = kg")))
  (check-true (says? (the-one "obs-root" "Observation" "code.coding[0].code = 72166-2") "valueBoolean = #f"))
  ;; what an Observation takes from the response (the guide's list)
  (for ([p (in-list (resources "obs-root"))])
    (check-true (says? p "status = final"))
    (check-true (says? p "subject.reference = Patient/ann"))
    (check-true (says? p "encounter.reference = Encounter/e1"))
    (check-true (says? p "basedOn[0].reference = ServiceRequest/sr1"))
    (check-true (says? p "effectiveDateTime = 2026-03-04T10:30:00Z"))
    (check-true (says? p "issued = 2026-03-04T10:30:00Z"))
    (check-true (says? p "performer[0].reference = Practitioner/drew"))
    (check-true (says? p "derivedFrom[0].reference = QuestionnaireResponse/obs-root-response"))
    (check-true (says? p "request POST Observation")))
  ;; on one item: that item alone
  (check-equal? (length (resources "obs-item")) 1)
  (check-true (says? (car (resources "obs-item")) "code.coding[0].code = 29463-7"))
  ;; inherited, and switched off on an item
  (check-equal? (length (resources "obs-off")) 3)
  (check-false (the-one "obs-off" "Observation" "code.coding[0].code = 72166-2"))
  ;; nowhere: nothing, whatever codes the items have
  (check-equal? (resources "obs-none") '())
  ;; "The category value on an item or code will override any category declared on ancestor elements"
  (check-true (says? (the-one "obs-category" "Observation" "code.coding[0].code = 29463-7") "category[0].coding[0].code = vital-signs"))
  (check-true (says? (the-one "obs-category" "Observation" "code.coding[0].code = 72166-2") "category[0].coding[0].code = survey"))
  ;; the extension on one of an item's codes: that code alone
  (let ([weight (the-one "obs-code" "Observation" "code.coding[0].code = 29463-7")])
    (check-true (and weight #t))
    (check-false (for/or ([f (in-list (cdr weight))]) (regexp-match? #rx"^code[.]coding\\[1\\]" f))))
  ;; a coded group: its children its components
  (check-equal? (length (resources "obs-component")) 1)
  (let ([bp (car (resources "obs-component"))])
    (check-true (says? bp "code.coding[0].code = 85354-9"))
    (check-true (says? bp "component[0].code.coding[0].code = 8480-6"))
    (check-true (says? bp "component[0].valueQuantity.value = 120"))
    (check-true (says? bp "component[1].code.coding[0].code = 8462-4")))
  ;; … or its members: an Observation each, the group's naming them
  (check-equal? (length (resources "obs-member")) 3)
  (let ([panel (the-one "obs-member" "Observation" "code.coding[0].code = 85354-9")])
    (check-true (says? panel "hasMember[0].reference = <uuid>"))
    (check-true (says? panel "hasMember[1].reference = <uuid>"))))

(when sdc?
  (test-case "the guide's own forms"
    ;; PHQ-9: the form marks the total score's LOINC code and no other
    (check-equal? (length (resources "sdc-phq9")) 1)
    (let ([score (car (resources "sdc-phq9"))])
      (check-true (says? score "code.coding[0].code = 44261-6"))
      (check-true (says? score "valueInteger = 7"))
      (check-true (says? score "category[0].coding[0].code = survey")))
    ;; the multi-subject example, with its published response: an Observation for each answered
    ;; measurement, of the subject its group is about, and the report the form defines
    (check-equal? (length (of-type "sdc-multi-subject" "Observation")) 6)
    (check-equal? (length (of-type "sdc-multi-subject" "DiagnosticReport")) 1)
    (check-equal? (length (filter (lambda (p) (says? p "subject.reference = http://example.org/fhir/Patient/123456"))
                                  (of-type "sdc-multi-subject" "Observation")))
                  4)
    ;; definition-based, the demographics form: the patient whose id is answered is updated, a
    ;; related person with an id too, one without is created
    (check-true (and (the-one "sdc-demographics" "Patient" "request PUT Patient/ann") #t))
    (check-true (and (the-one "sdc-demographics" "RelatedPerson" "request PUT RelatedPerson/rp-carl") #t))
    (check-true (and (the-one "sdc-demographics" "RelatedPerson" "request POST RelatedPerson") #t))
    ;; the complex example, four ways. By definitions: a Patient, two related persons, and an
    ;; Observation for each measurement — `Observation.effective`, as the guide's form names the
    ;; choice, written under the member its value is
    (check-equal? (map car (resources "extract-complex-defn3-full"))
                  '("Patient" "RelatedPerson" "RelatedPerson" "Observation" "Observation"))
    (for ([p (in-list (of-type "extract-complex-defn3-full" "Observation"))])
      (check-true (says? p "effectiveDateTime = 2026-03-04T10:30:00Z"))
      (check-true (says? p "subject.reference = <uuid>")))
    (check-true (says? (the-one "extract-complex-defn3-full" "Observation" "code.coding[0].code = 8302-2") "valueQuantity.unit = m"))
    ;; the form gives its third measurement values and no definitionExtract to start a resource:
    ;; said (the guide: a tool "can also warn if there is no definitionExtract that would initiate
    ;; the extraction"), once
    (check-equal? (filter (lambda (i) (regexp-match? #rx"complication" i)) (issues "extract-complex-defn3-full"))
                  '("warning: item complication: no resource of http://hl7.org/fhir/StructureDefinition/Observation is being extracted here"))
    ;; by templates, one a resource or one Bundle: the same six resources
    (for ([name (in-list '("extract-complex-template-full" "extract-complex-template2-full" "extract-complex-smap-full"))])
      (check-equal? (map car (resources name))
                    '("Patient" "RelatedPerson" "RelatedPerson" "Observation" "Observation" "Observation")
                    name))
    ;; fewer answers, fewer resources
    (for ([name (in-list '("extract-complex-template-part" "extract-complex-template2-part" "extract-complex-smap-part" "extract-complex-defn3-part"))])
      (check-equal? (map car (resources name)) '("Patient" "Observation") name))))

(define (kept? group) (and (kept-truth group) #t))

(test-case "beside the references: every difference named"
  (define ks (comparisons))
  (define (of reference) (filter (lambda (k) (eq? (reference-of (comparison-case k)) reference)) ks))
  (define (named k) (xcase-name (comparison-case k)))
  (define (outcomes reference outcome) (sort (map named (filter (lambda (k) (eq? (comparison-outcome k) outcome)) (of reference))) string<?))
  (define (same reference) (for/sum ([k (in-list (of reference))]) (comparison-same k)))
  ;; nothing under no class, and no case without a cause
  (for* ([k (in-list ks)] [d (in-list (comparison-differences k))])
    (check-true (and (difference-class d) #t)
                (format "~a: ~a ~a ~a" (named k) (difference-side d) (difference-type d) (difference-fact d))))
  (for ([k (in-list ks)] #:unless (eq? (comparison-outcome k) 'answered))
    (check-true (and (comparison-cause k) #t) (format "~a: ~a with no cause" (named k) (comparison-outcome k))))
  (check-equal? (filter (lambda (k) (eq? (comparison-outcome k) 'neither)) ks) '())

  ;; HL7's StructureMap engine. As first measured, before anything was read: none of the 36 cases
  ;; the same (all 33 of WHO's refused here: a model created on its own could not be written
  ;; into). Read, four things were fml's (its CLAUDE.md, "Published maps"); now:
  (when (and who? sdc? (kept? 'maps))
    (check-equal? (length (of 'maps)) 36)
    (check-true (>= (count wholly-same? (of 'maps)) 34))
    (check-true (>= (same 'maps) 2630))
    ;; a WHO map puts a Quantity where a Quantity's number goes; the reference writes it
    (check-equal? (outcomes 'maps 'refused-here)
                  '("who-Example.IMMZ.D13.QuestionnaireResponse.BCG" "who-Example.IMMZ.D13.QuestionnaireResponse.Measles"))
    (check-equal? (outcomes 'maps 'raised-there) '()))

  ;; CSIRO's template extraction: the same facts where it does the form's kind of template
  (when (and sdc? (kept? 'templates))
    (check-equal? (map named (filter wholly-same? (of 'templates)))
                  '("extract-complex-template-full" "extract-complex-template-part"))
    (check-true (>= (same 'templates) 91))
    (check-equal? (outcomes 'templates 'not-done-there) '("extract-complex-template2-full" "extract-complex-template2-part")))

  ;; cqf-fhir-cr: a weak reference here. It raises on six of the thirteen cases, and where it
  ;; answers it extracts every coded item whatever the form marks; what both state is a floor.
  (when (and sdc? (kept? 'cr))
    (check-equal? (length (of 'cr)) 13)
    (check-equal? (outcomes 'cr 'raised-there)
                  '("extract-complex-defn3-full" "extract-complex-defn3-part" "obs-component" "obs-member"
                    "sdc-demographics" "sdc-multi-subject"))
    (check-equal? (outcomes 'cr 'refused-here) '())
    (check-true (>= (same 'cr) 236))
    ;; no Observation here that it lacks: every resource extracted here has its counterpart there
    (check-equal? (for*/list ([k (in-list (of 'cr))] [d (in-list (comparison-differences k))]
                              #:when (eq? (difference-side d) 'here) #:unless (difference-paired? d))
                    (named k))
                  '())))

(unless sdc? (eprintf "forms-extract-test: the SDC guide is not fetched (racket ecosystem/guides.rkt): its cases are skipped\n"))
(unless who? (eprintf "forms-extract-test: WHO's immunization guide is not fetched: its cases are skipped\n"))
