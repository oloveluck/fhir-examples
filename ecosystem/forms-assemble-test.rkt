#lang racket/base

;;; forms-assemble-test.rkt — `Questionnaire/$assemble` held three ways (forms-assemble.rkt):
;;;   1. to the guide's rules, case by case: what each of the 28 cases must give is asserted here
;;;      from the guide's own sentences, whatever a reference answers;
;;;   2. beside the reference (CSIRO's @aehrc/sdc-assemble 2.0.3, its answers kept before this
;;;      toolkit's operation existed): the same outcome on a floor of cases, and every difference —
;;;      of outcome or of a fact — under a class that names what the reference does and what the
;;;      guide says;
;;;   3. beside the guide's own assembled example: a floor of facts the same, and every other one
;;;      under a class that names how the published form departs from its own inputs.

(require rackunit racket/list racket/match racket/string
         "forms-assemble.rkt" "guides.rkt")

(define (outcome-of name) (normal (assembled-here (case-named name))))
(define (facts-of name) (hash-ref (outcome-of name) 'facts))
(define (has? name fact) (and (member fact (facts-of name)) #t))
(define (refused-for? name code)
  (define o (outcome-of name))
  (and (equal? (hash-ref o 'outcome) "refused") (member (string-append "error " code) (hash-ref o 'issues)) #t))
(define fetched? (pair? (guide-resources (guide-named "hl7.fhir.uv.sdc"))))

(test-case "the guide's rules, case by case"
  ;; the items take the display item's place; the display item is gone
  (check-true (has? "one-child" "item /first string"))
  (check-false (has? "one-child" "item /sub display"))
  (check-true (has? "in-group" "item /g/g.1 string"))
  (check-true (has? "in-group" "item /g/first string"))
  ;; what it was assembled from; assemble-root is removed
  (check-true (has? "one-child" "form extension sdc-questionnaire-assembledFrom = http://example.org/Questionnaire/name|1.0.0"))
  (check-false (for/or ([f (facts-of "one-child")]) (regexp-match? #rx"assemble-expectation" f)))
  (check-true (has? "expectation" "form extension sdc-questionnaire-assemble-expectation = independent-root-or-child"))
  ;; the same url and version as the base
  (check-true (has? "one-child" "version 1.0.0"))
  ;; a prefix before linkIds, conditions, contained ids and the references to them
  (check-true (has? "prefix" "item /g/p.why enableWhen p.asked"))
  (check-true (has? "twice" "item /a/a.colour answerValueSet = #a.colours"))
  (check-true (has? "twice" "contained ValueSet/b.colours"))
  ;; recursively, every descendant named
  (check-true (has? "nested" "item /all/mg/first string"))
  (check-true (has? "nested" "form extension sdc-questionnaire-assembledFrom = http://example.org/Questionnaire/middle|1.0.0"))
  (check-true (has? "nested" "form extension sdc-questionnaire-assembledFrom = http://example.org/Questionnaire/name|1.0.0"))
  ;; root extensions: library and launch context to the root, once; variable and constraint to the holder
  (check-true (has? "root-extensions" "form extension cqf-library = http://example.org/Library/rules"))
  (check-equal? (count (lambda (f) (regexp-match? #rx"^form extension sdc-questionnaire-launchContext" f)) (facts-of "root-extensions")) 2)
  (check-true (has? "root-extensions" "item /g extension variable = age=today().year() - %patient.birthDate.year()"))
  (check-true (for/or ([f (facts-of "root-extensions")]) (regexp-match? #rx"^item /g extension targetConstraint" f)))
  (check-true (has? "root-extensions-at-root" "form extension variable = today=today()"))
  (check-true (has? "context-given" "item /g/x string"))
  ;; a form with nothing to assemble is itself
  (check-equal? (facts-of "nothing") (hash-ref (normal (acase-root (case-named "nothing"))) 'facts))
  ;; a canonical with no version assembles, with a warning
  (check-equal? (hash-ref (outcome-of "unversioned") 'issues) '("warning informational"))
  ;; library items
  (check-true (has? "library-item" "item /mine text = Body weight"))
  (check-true (has? "library-item" "item /mine required = #t"))
  (check-true (has? "library-group" "item /vitals/height decimal"))
  ;; the errors
  (check-true (refused-for? "missing" "not-found"))
  (check-true (refused-for? "twice-no-prefix" "duplicate"))
  (check-true (refused-for? "contained-once" "duplicate"))
  (check-true (refused-for? "recursion" "invalid"))
  (check-true (refused-for? "variable-clash" "duplicate"))
  (check-true (refused-for? "prohibited" "invalid"))
  (check-true (refused-for? "language" "invalid"))
  (check-equal? (hash-ref (outcome-of "language-absent") 'outcome) "assembled")
  (check-true (refused-for? "security" "invalid"))
  (check-true (refused-for? "adaptive" "invalid"))
  (check-true (refused-for? "modifier" "not-supported"))
  (check-true (refused-for? "context-missing" "invalid")))

(when fetched?
  (test-case "the guide's own example"
    ;; as the package holds it, the versions the root names are not there
    (check-true (refused-for? "sdc-example-as-published" "not-found"))
    ;; held at those versions, its two groups declare one prefix: duplicate linkIds
    (check-true (refused-for? "sdc-example" "duplicate"))
    ;; with the second prefix as its own assembled form has it
    (check-true (has? "sdc-example-corrected" "item /1/patientname.2 text = First"))
    (check-true (has? "sdc-example-corrected" "item /1/patientname.2 maxLength = 100"))
    (check-true (has? "sdc-example-corrected" "item /5/patientcontact.1/patientcontact.name.3 string"))
    (check-true (has? "sdc-example-corrected" "item /2 extension minValue = 1900-01-01"))
    (check-true (has? "sdc-example-corrected" "item /3 answerValueSet = http://hl7.org/fhir/ValueSet/administrative-gender"))
    (check-true (has? "sdc-example-corrected" "item /4/4.street text = Street address"))
    ;; a definition that is not found is a warning for an item with a text of its own
    (check-equal? (hash-ref (outcome-of "sdc-example-corrected") 'issues) '("warning not-found"))

    (define pf (published-findings))
    (check-equal? (filter (lambda (f) (not (finding-class f))) pf) '())
    (check-true (>= (count (lambda (f) (eq? (finding-kind f) 'same)) pf) 65))
    (for ([f (in-list pf)] #:unless (eq? (finding-kind f) 'same))
      (check-not-false (assq (finding-class f) published-classes)))))

(define fs (findings))
(cond
  [(not fs) (printf "forms-assemble-test: the reference's answers are not kept; not compared\n")]
  [(not fetched?) (printf "forms-assemble-test: the SDC guide is not fetched; the reference comparison needs its example\n")]
  [else
   (test-case "beside the reference: every difference has a cause"
     (define outcomes (filter (lambda (f) (eq? (finding-kind f) 'outcome)) fs))
     (check-equal? (length (cases)) 28)
     (check-true (>= (- (length (cases)) (length outcomes)) 16))
     (check-equal? (filter (lambda (f) (not (finding-class f))) fs) '())
     (for ([f (in-list fs)]) (check-not-false (assq (finding-class f) reference-classes) (format "~a" (finding-class f))))
     ;; no case on which the reference refuses for a rule of the guide and this toolkit assembles:
     ;; where the outcomes differ and this toolkit assembled, the reference refused for its layout
     (for ([f (in-list outcomes)] #:when (regexp-match? #rx"^here assembled" (finding-fact f)))
       (check-eq? (finding-class f) 'root-layout (finding-case f))))])
