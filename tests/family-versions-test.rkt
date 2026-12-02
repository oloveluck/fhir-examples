#lang racket/base

;;; family-versions-test.rkt — every command line of the family under every FHIR version it reads.
;;;
;;; The toolkit reads FHIR R4 (4.0.1), R5 (5.0.0) and R6 (its fourth ballot, 6.0.0-ballot4), and a
;;; version reaches it by many routes. This test is the command-line route, whole: each tool asked
;;; the same small thing under each version, with `--fhir-version` written the same way for all
;;; of them (the foundation's fhir/release is the one table they read it by). The thing asked turns
;;; on the one element the three versions say differently here — where a MedicationRequest names
;;; its medication: R4's `medicationCodeableConcept`, R5's and R6's `medication.concept` — so a tool
;;; that reads the wrong version's types answers wrongly, not merely differently.
;;;
;;; What it found when first written (2026-12-02): `raco fhirpath` had no `--fhir-version`; `raco
;;; sql-on-fhir` took `6.0.0` and refused `6.0.0-ballot4`, where `raco fhir-mcp init` took only
;;; the latter; `raco fhir roundtrip` read by R6 alone and `raco fhir snapshot` by R5 alone; `raco
;;; fhir-tx` read the R5 core whatever was asked; `raco fsh --decompile` read every resource by
;;; R5's types; `raco fsh --fhir-version 3.0.2` compiled as R5 without a word; a package packed
;;; for R6 named R4's core package as its dependency; a measure evaluated from the command line
;;; could not find the shipped FHIRHelpers, and its report was R4's shape under every version.
;;;
;;; The other routes have their own tests: the agent workspace (fhir's fhir-mcp/tests/
;;; versions-workspace-test.rkt), the function server and Python (fhir-api/tests/versions-test.rkt,
;;; clients/python/tests/test_versions.py), a server generated from a guide (fhir-server/tests/
;;; versions-test.rkt), a Racket program (fhir-validation/tests/versions-test.rkt).

(require rackunit racket/file racket/list racket/port racket/string racket/system json)

(define raco (find-executable-path "raco"))

;; run : string … -> (values exit-code stdout stderr)   `raco <args>`, with no warm workspace process
(define (run . args)
  (define out (open-output-string))
  (define err (open-output-string))
  (define code
    (parameterize ([current-output-port out] [current-error-port err] [current-input-port (open-input-string "")])
      (putenv "FHIR_MCP_DAEMON" "0")
      (apply system*/exit-code raco args)))
  (values code (get-output-string out) (get-output-string err)))

;; installed? : collection file -> boolean   is an optional tool of the family here?
(define (installed? collection file)
  (and (collection-file-path file collection #:fail (lambda (_) #f)) #t))

;; ---- what the versions say differently -------------------------------------------------------
(struct version (name text r4?) #:transparent)
(define versions (list (version "R4" "4.0.1" #t) (version "R5" "5.0.0" #f) (version "R6" "6.0.0-ballot4" #f)))

(define rxnorm "http://www.nlm.nih.gov/research/umls/rxnorm")
(define coded (hasheq 'coding (list (hasheq 'system rxnorm 'code "860975"))))
;; request : boolean -> jsexpr   a MedicationRequest as R4 writes it, or as R5 and R6 do
(define (request r4?)
  (define base (hasheq 'resourceType "MedicationRequest" 'id "m1" 'status "active" 'intent "order"
                       'subject (hasheq 'reference "Patient/p1") 'authoredOn "2025-03-01"))
  (if r4? (hash-set base 'medicationCodeableConcept coded) (hash-set base 'medication (hasheq 'concept coded))))
(define patient (hasheq 'resourceType "Patient" 'id "p1" 'gender "female" 'birthDate "1980-02-28"))

(define (med-path v) (if (version-r4? v) "medication.ofType(CodeableConcept)" "medication.concept"))
(define (med-rule v) (if (version-r4? v) "medicationCodeableConcept" "medication.concept"))

(define profile
  (hasheq 'resourceType "StructureDefinition" 'id "dated" 'url "http://example.org/StructureDefinition/dated"
          'name "Dated" 'status "draft" 'kind "resource" 'abstract #f 'type "MedicationRequest"
          'baseDefinition "http://hl7.org/fhir/StructureDefinition/MedicationRequest" 'derivation "constraint"
          'differential (hasheq 'element (list (hasheq 'id "MedicationRequest.authoredOn" 'path "MedicationRequest.authoredOn" 'min 1)))))

(define (fsh-project v)
  (string-append "Profile: DatedOrder\nParent: MedicationRequest\n* authoredOn 1..1\n\n"
                 "Instance: o1\nInstanceOf: DatedOrder\n* status = #active\n* intent = #order\n"
                 "* subject = Reference(Patient/p1)\n* authoredOn = \"2025-03-01\"\n"
                 "* " (med-rule v) " = " rxnorm "#860975\n"))

(define (order-map v)
  (string-append
   "/// url = \"http://example.org/StructureMap/order\"\n/// name = \"Order\"\n\n"
   "uses \"http://hl7.org/fhir/StructureDefinition/QuestionnaireResponse\" alias QR as source\n"
   "uses \"http://hl7.org/fhir/StructureDefinition/MedicationRequest\" alias MR as target\n\n"
   "group Order(source src : QR, target tgt : MR) {\n"
   "  src -> tgt.status = 'active', tgt.intent = 'order' \"fixed\";\n"
   "  src.subject as s -> tgt.subject = s \"subject\";\n"
   (if (version-r4? v)
       (string-append "  src.item as item where (linkId = 'drug') then {\n"
                      "    item.answer as ans -> tgt.medication = create('CodeableConcept') as c then {\n"
                      "      ans.value as v -> c.coding = v \"coding\";\n    } \"answer\";\n  } \"drug\";\n")
       (string-append "  src.item as item where (linkId = 'drug') -> tgt.medication as m then {\n"
                      "    item.answer as ans -> m.concept as c then {\n"
                      "      ans.value as v -> c.coding = v \"coding\";\n    } \"answer\";\n  } \"drug\";\n"))
   "}\n"))
(define form
  (hasheq 'resourceType "QuestionnaireResponse" 'id "q1" 'questionnaire "http://example.org/Questionnaire/order"
          'status "completed" 'subject (hasheq 'reference "Patient/p1")
          'item (list (hasheq 'linkId "drug" 'answer (list (hasheq 'valueCoding (hasheq 'system rxnorm 'code "860975")))))))

(define (library v)
  (format (string-append "library Rx version '1.0.0'\nusing FHIR version '~a'\ninclude FHIRHelpers version '~a'\n"
                         "context Patient\n"
                         "define \"Initial Population\": Patient.gender = 'female'\n"
                         "define \"Denominator\": \"Initial Population\"\n"
                         "define \"Numerator\": exists ([MedicationRequest] M where M.status = 'active')\n")
          (version-text v) (version-text v)))
(define measure
  (let ([population (lambda (code define)
                      (hasheq 'code (hasheq 'coding (list (hasheq 'system "http://terminology.hl7.org/CodeSystem/measure-population" 'code code)))
                              'criteria (hasheq 'language "text/cql-identifier" 'expression define)))])
    (hasheq 'resourceType "Measure" 'id "rx" 'url "http://example.org/Measure/rx" 'status "active"
            'library (list "http://example.org/Library/Rx")
            'scoring (hasheq 'coding (list (hasheq 'system "http://terminology.hl7.org/CodeSystem/measure-scoring" 'code "proportion")))
            'group (list (hasheq 'population (list (population "initial-population" "Initial Population")
                                                   (population "denominator" "Denominator")
                                                   (population "numerator" "Numerator")))))))

;; ---- one directory a version ------------------------------------------------------------------
(define (write-json-file f js) (call-with-output-file f (lambda (o) (write-json js o))))
(define (path . parts) (path->string (apply build-path parts)))

(for ([v (in-list versions)])
  (define other (findf (lambda (o) (not (eq? (version-r4? o) (version-r4? v)))) versions))
  (define dir (make-temporary-directory (format "family-~a-~~a" (version-name v))))
  (define as (version-text v))
  (define mr (path dir "mr.json"))
  (define foreign (path dir "foreign.json"))
  (write-json-file mr (request (version-r4? v)))
  (write-json-file foreign (request (version-r4? other)))

  (test-case (format "FHIR ~a: raco fhirpath reads the version's element" (version-name v))
    (define-values (code out err) (run "fhirpath" (string-append (med-path v) ".coding.code") mr "--fhir-version" as))
    (check-equal? (list code (string-trim out)) (list 0 "860975") err))

  (test-case (format "FHIR ~a: raco fhir-validate accepts the version's shape and refuses another's" (version-name v))
    (define-values (code out err) (run "fhir-validate" mr "--fhir-version" as))
    (check-equal? code 0 out)
    (define-values (code2 out2 err2) (run "fhir-validate" foreign "--fhir-version" as))
    (check-equal? code2 1)
    (check-regexp-match #rx"is not defined at MedicationRequest" out2))

  (test-case (format "FHIR ~a: raco fhir roundtrip and snapshot" (version-name v))
    (define-values (code out err) (run "fhir" "roundtrip" mr "--fhir-version" as))
    (check-equal? code 0 err)
    (define-values (code2 _out2 err2) (run "fhir" "roundtrip" foreign "--fhir-version" as))
    (check-equal? code2 1)
    (check-regexp-match #rx"unknown field" err2)
    (define prof (path dir "profile.json"))
    (write-json-file prof profile)
    (define-values (code3 out3 err3) (run "fhir" "snapshot" prof "--fhir-version" as))
    (check-equal? code3 0 err3)
    (define elements (hash-ref (hash-ref (string->jsexpr out3) 'snapshot) 'element))
    (define paths (map (lambda (e) (hash-ref e 'path)) elements))
    (check-not-false (member (if (version-r4? v) "MedicationRequest.medication[x]" "MedicationRequest.medication") paths))
    (check-equal? (for/first ([e (in-list elements)] #:when (equal? (hash-ref e 'path) "MedicationRequest.authoredOn")) (hash-ref e 'min)) 1))

  (test-case (format "FHIR ~a: raco fhir-tx reads the version's core package" (version-name v))
    (define-values (code out err) (run "fhir-tx" "lookup" "http://hl7.org/fhir/administrative-gender" "female" "--fhir-version" as))
    (check-equal? code 0 err)
    (check-regexp-match #rx"Female" out)
    ;; a value set that R6 has grown: request-intent holds 9 codes in R4 and R5
    (define-values (code2 out2 err2) (run "fhir-tx" "expand" "http://hl7.org/fhir/ValueSet/request-intent" "--fhir-version" as))
    (check-equal? code2 0 err2)
    (define total (length (hash-ref (hash-ref (string->jsexpr out2) 'expansion) 'contains)))
    (check-true (if (equal? (version-name v) "R6") (> total 9) (= total 9)) (format "~a codes" total)))

  (test-case (format "FHIR ~a: raco fsh compiles, checks and decompiles by the version" (version-name v))
    (define project (path dir "guide"))
    (make-directory project)
    (display-to-file (fsh-project v) (path project "orders.fsh"))
    (define out-dir (path dir "out"))
    (define-values (code out err) (run "fsh" project "-o" out-dir "--fhir-version" as))
    (check-equal? code 0 (string-append out err))
    (define sd (call-with-input-file (path out-dir "StructureDefinition-DatedOrder.json") read-json))
    (check-equal? (hash-ref sd 'fhirVersion) as)
    ;; checked: the project says its version itself, as a guide does
    (display-to-file (format "id: example.orders\ncanonical: http://example.org/orders\nname: Orders\nversion: 0.1.0\nfhirVersion: ~a\n" as)
                     (path project "sushi-config.yaml"))
    (define-values (code2 out2 err2) (run "fsh" "check" project))
    (check-equal? code2 0 (string-append out2 err2))
    ;; and back: the resource as an Instance, the medication one rule in the version's own element
    (define-values (code3 out3 err3) (run "fsh" "--decompile" mr "--fhir-version" as))
    (check-equal? code3 0 err3)
    (check-regexp-match (regexp (regexp-quote (string-append "* " (med-rule v) " = " rxnorm "#860975"))) out3))

  (test-case (format "FHIR ~a: raco fml writes the version's element, and refuses another's" (version-name v))
    (define map-file (path dir "order.map"))
    (define form-file (path dir "form.json"))
    (display-to-file (order-map v) map-file)
    (write-json-file form-file form)
    (define-values (code out err) (run "fml" map-file "--transform" form-file "--fhir-version" as))
    (check-equal? code 0 err)
    (define made (string->jsexpr out))
    (define concept (if (version-r4? v) (hash-ref made 'medicationCodeableConcept #f) (hash-ref (hash-ref made 'medication (hasheq)) 'concept #f)))
    (check-equal? (and concept (hash-ref (car (hash-ref concept 'coding)) 'code)) "860975")
    ;; the other version's map names an element this version's MedicationRequest lacks
    (define foreign-map (path dir "foreign.map"))
    (display-to-file (order-map other) foreign-map)
    (define-values (code2 out2 err2) (run "fml" "check" foreign-map "--examples" form-file "--fhir-version" as))
    (check-equal? code2 1 (string-append out2 err2)))

  (test-case (format "FHIR ~a: raco sql-on-fhir reads the version's element" (version-name v))
    (define view (path dir "codes.sof"))
    (display-to-file (format "CREATE VIEW codes WITH (status = 'active') AS\nSELECT id, ~a.coding.code.first() AS code FROM MedicationRequest\n" (med-path v)) view)
    (define-values (code out err) (run "sql-on-fhir" "run" view mr "--fhir-version" as))
    (check-equal? code 0 err)
    (check-equal? (string->jsexpr out) (hasheq 'id "m1" 'code "860975")))

  (test-case (format "FHIR ~a: raco cql, and a measure over a store loaded and evaluated by the version" (version-name v))
    (define data (path dir "data"))
    (make-directory data)
    (write-json-file (path data "patient.json") patient)
    (write-json-file (path data "mr.json") (request (version-r4? v)))
    (display-to-file (library v) (path data "Rx.cql"))
    (define-values (code out err) (run "cql" (path data "Rx.cql") "--data" data))
    (check-equal? code 0 err)
    (check-regexp-match #rx"Numerator: true" out)
    ;; the same library behind a Measure, over a store
    (write-json-file (path data "measure.json") measure)
    (define store (path dir "store.db"))
    (define-values (code2 out2 err2) (run "fhir-server" "load" store data "--fhir-version" as))
    (check-equal? code2 0 (string-append out2 err2))
    (check-regexp-match (regexp (regexp-quote (format "indexed for FHIR ~a search" as))) out2)
    (define-values (code3 out3 err3)
      (run "fhir-server" "evaluate-measure" store "rx" "--period-start" "2025-01-01" "--period-end" "2025-12-31" "--fhir-version" as))
    (check-equal? code3 0 err3)
    (define report (string->jsexpr out3))
    (define group (car (hash-ref report 'group)))
    (check-equal? (map (lambda (p) (hash-ref p 'count)) (hash-ref group 'population)) '(1 1 1))
    ;; the score is where the version's MeasureReport has it, and the report is valid in the version
    (check-equal? (hash-ref (hash-ref group (if (version-r4? v) 'measureScore 'measureScoreQuantity)) 'value) 1.0)
    (define report-file (path dir "report.json"))
    (write-json-file report-file report)
    (define-values (code4 out4 err4) (run "fhir-validate" report-file "--fhir-version" as))
    (check-equal? code4 0 out4))

  (when (installed? "fhir" "api-cli.rkt")
    (test-case (format "FHIR ~a: raco fhir-api (the function server behind Python)" (version-name v))
      (define-values (code out err) (run "fhir-api" "call" "version" "{}" "--fhir-version" as))
      (check-equal? code 0 err)
      (check-equal? (hash-ref (string->jsexpr out) 'fhirVersion) as)
      (define-values (code2 out2 err2)
        (run "fhir-api" "call" "fhirpath" (jsexpr->string (hasheq 'expression (string-append (med-path v) ".coding.code") 'resource (request (version-r4? v))))
             "--fhir-version" as))
      (check-equal? (hash-ref (string->jsexpr out2) 'values) '("860975") err2)))

  (when (installed? "fhir" "mcp-cli.rkt")
    (test-case (format "FHIR ~a: raco fhir-mcp init makes a workspace of the version" (version-name v))
      (define ws (path dir "workspace"))
      (define-values (code out err) (run "fhir-mcp" "init" ws "--fhir-version" as))
      (check-equal? code 0 err)
      (define-values (code2 out2 err2) (run "fhir-mcp" "call" "check" "--workspace" ws))
      (check-equal? code2 0 err2)
      (check-equal? (hash-ref (hash-ref (string->jsexpr out2) 'workspace) 'fhirVersion) as)))

  (delete-directory/files dir))

;; ---- one way to name a version, for every command ---------------------------------------------
;; R6 is its fourth ballot: `6.0.0` and `R6` name it too, for every tool; a version the toolkit
;; does not read is refused by every tool, saying the versions there are.
(let ([dir (make-temporary-directory "family-spellings-~a")])
  (define mr (path dir "mr.json"))
  (write-json-file mr (request #f))
  (define view (path dir "v.sof"))
  (display-to-file "CREATE VIEW v WITH (status = 'active') AS\nSELECT id FROM MedicationRequest\n" view)
  (define fsh (path dir "p.fsh"))
  (display-to-file "Profile: P\nParent: MedicationRequest\n* authoredOn 1..1\n" fsh)
  (define map-file (path dir "o.map"))
  (display-to-file (order-map (third versions)) map-file)
  (define form-file (path dir "form.json"))
  (write-json-file form-file form)
  ;; each command with the version left out: (version -> arguments)
  (define commands
    (append
     (list (cons "fhirpath" (lambda (v) (list "fhirpath" "id" mr "--fhir-version" v)))
           (cons "fhir-validate" (lambda (v) (list "fhir-validate" mr "--fhir-version" v)))
           (cons "fhir roundtrip" (lambda (v) (list "fhir" "roundtrip" mr "--fhir-version" v)))
           (cons "fhir-tx" (lambda (v) (list "fhir-tx" "lookup" "http://hl7.org/fhir/administrative-gender" "female" "--fhir-version" v)))
           (cons "fsh" (lambda (v) (list "fsh" fsh "-o" (path dir "out") "--fhir-version" v)))
           (cons "fsh --decompile" (lambda (v) (list "fsh" "--decompile" mr "--fhir-version" v)))
           (cons "fml" (lambda (v) (list "fml" map-file "--transform" form-file "--fhir-version" v)))
           (cons "sql-on-fhir" (lambda (v) (list "sql-on-fhir" "run" view mr "--fhir-version" v)))
           (cons "fhir-server load" (lambda (v) (list "fhir-server" "load" (path dir (format "s-~a.db" v)) mr "--fhir-version" v))))
     (if (installed? "fhir" "api-cli.rkt")
         (list (cons "fhir-api" (lambda (v) (list "fhir-api" "call" "version" "{}" "--fhir-version" v))))
         '())))
  (for ([c (in-list commands)])
    (test-case (format "raco ~a: 6.0.0 and R6 name the ballot; 3.0.2 is refused, saying what is read" (car c))
      (for ([spelling (in-list '("6.0.0-ballot4" "6.0.0" "R6"))])
        (define-values (code out err) (apply run ((cdr c) spelling)))
        (check-equal? code 0 (format "~a: ~a~a" spelling out err)))
      (define-values (code out err) (apply run ((cdr c) "3.0.2")))
      (check-not-equal? code 0)
      (check-regexp-match #rx"4[.]0[.]1.*5[.]0[.]0.*6[.]0[.]0-ballot4" (string-append out err))))
  (delete-directory/files dir))
