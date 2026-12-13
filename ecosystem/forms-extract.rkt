#lang racket/base

;;; forms-extract.rkt — `QuestionnaireResponse/$extract` (Structured Data Capture, "Form Data
;;; Extraction") over cases, beside three third parties. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase F.
;;;
;;;   racket ecosystem/forms-extract.rkt ask-maps VALIDATOR_JAR      HL7's StructureMap engine over
;;;                                                                  the map-based cases
;;;   racket ecosystem/forms-extract.rkt ask-cr                      cqf-fhir-cr over the
;;;                                                                  observation- and definition-based
;;;   racket ecosystem/forms-extract.rkt ask-templates NODE_MODULES  CSIRO's sdc-template-extract over
;;;                                                                  the template-based
;;;   racket ecosystem/forms-extract.rkt                             the cases, and what is kept
;;;
;;; The guide has four mechanisms, and no one implementation at hand does all four, so each is set
;;; beside the third party that does it:
;;;   'map          the form names a StructureMap (`targetStructureMap`): HL7's validator's own
;;;                 StructureMap engine (reference/MapBridge.java), with the guide's package loaded
;;;   'observation  items with a code, marked `observationExtract`: cqf-fhir-cr 4.17.0
;;;                 (reference/Bridge.java)
;;;   'definition   `definitionExtract` and items' `definition`: cqf-fhir-cr too (it implements the
;;;                 guide's earlier form of it; what it answers is kept whatever it is)
;;;   'template     `templateExtract` / `templateExtractBundle` over contained templates: CSIRO's
;;;                 @aehrc/sdc-template-extract 1.0.17 (reference/sdc/SdcReference.cjs)
;;; Each bridge only calls and prints. A reference's answers are kept (truth/forms-extract-*.jsonl.gz)
;;; BEFORE this toolkit's operation is run on a case.
;;;
;;; A Case is (xcase name mechanism about form response guide)
;;;   name      : string
;;;   mechanism : 'map | 'observation | 'definition | 'template
;;;   about     : string   what the case turns on
;;;   form      : Questionnaire
;;;   response  : QuestionnaireResponse (its `questionnaire` names the form)
;;;   guide     : string | #f   the guide whose package holds the form's map and structures
;;;
;;; The cases: WHO's immunization guide publishes 33 responses to five forms wired to StructureMaps
;;; (all 33 are cases); SDC publishes its extraction examples as forms with no response, so one
;;; response is written for the item tree its four "complex" examples share (forms-data/extract/
;;; complex-full.json; complex-part.json answers less), one each for its demographics, PHQ-9 and
;;; hunger forms, and its multi-subject example is taken with its published response. Eight small
;;; observation forms are written here, one to a rule of the guide's page, their extensions made
;;; from the generated catalogue.

(require racket/contract racket/file racket/list racket/match racket/path racket/port racket/runtime-path
         racket/string racket/system json file/gzip file/gunzip
         fhir/kernel/extension-definition fhir/questionnaire/sdc/extensions
         "guides.rkt" "reference.rkt")

(provide (struct-out xcase)
         (contract-out
          [cases (-> (listof xcase?))]
          [case-named (-> string? xcase?)]
          ;; kept-truth : mechanism-group -> (hash name -> answer) | #f   group: 'maps | 'cr | 'templates
          [kept-truth (-> (or/c 'maps 'cr 'templates) (or/c #f (hash/c string? hash?)))]
          [map-of (-> hash? (or/c string? #f))]))

(struct xcase (name mechanism about form response guide) #:transparent)

(define-runtime-path data "forms-data/extract")
(define-runtime-path truth "truth")
(define-runtime-path map-bridge "reference/MapBridge.java")
(define-runtime-path node-bridge "reference/sdc/SdcReference.cjs")
(define (truth-file group) (build-path truth (format "forms-extract-~a.jsonl.gz" group)))
(define references
  (hash 'maps "HL7 validator_cli 7.0.9, its StructureMap engine (FHIR 4.0.1, no terminology server)"
        'cr "org.opencds.cqf.fhir:cqf-fhir-cr 4.17.0"
        'templates "@aehrc/sdc-template-extract 1.0.17"))

;; ---- published material ------------------------------------------------------------------------------
(define sdc (guide-named "hl7.fhir.uv.sdc"))
(define who (guide-named "smart.who.int.immunizations"))
(define (resources-of g type) (for/list ([r (in-list (guide-resources g))] #:when (equal? (hash-ref (cdr r) 'resourceType #f) type)) (cdr r)))
(define (form-with-id g id)
  (for/first ([q (in-list (resources-of g "Questionnaire"))] #:when (equal? (hash-ref q 'id #f) id)) (hash-remove q 'text)))
(define (form-with-url g url)
  (for/first ([q (in-list (resources-of g "Questionnaire"))] #:when (equal? (hash-ref q 'url #f) url)) (hash-remove q 'text)))
(define (written file) (call-with-input-file (build-path data file) read-json))
;; answering : response form -> response   the response as one to that form
(define (answering response form [name #f])
  (let ([r (hash-set response 'questionnaire (hash-ref form 'url))]) (if name (hash-set r 'id name) r)))

;; map-of : Questionnaire -> canonical | #f   the StructureMap its extraction names
(define (map-of form) (let ([m (extension-value form ext:sdc-questionnaire-targetStructureMap)]) (and (string? m) m)))

;; who-cases : every published response of WHO's guide to a form that names a map
(define (who-cases)
  (for*/list ([r (in-list (resources-of who "QuestionnaireResponse"))]
              [form (in-value (let ([q (hash-ref r 'questionnaire #f)]) (and (string? q) (form-with-url who (car (string-split q "|"))))))]
              #:when (and form (map-of form)))
    (xcase (string-append "who-" (hash-ref r 'id)) 'map (format "WHO's published response to ~a" (hash-ref form 'id))
           form (hash-remove r 'text) (guide-name who))))

(define (sdc-cases)
  (define (complex id mechanism about)
    (define form (form-with-id sdc id))
    (if form
        (list (xcase (string-append id "-full") mechanism about form (answering (written "complex-full.json") form (string-append id "-full")) (guide-name sdc))
              (xcase (string-append id "-part") mechanism (string-append about "; fewer answers: no identifier, no contact, one observation")
                     form (answering (written "complex-part.json") form (string-append id "-part")) (guide-name sdc)))
        '()))
  (define (one name id mechanism about file)
    (define form (form-with-id sdc id))
    (if form (list (xcase name mechanism about form (answering (written file) form) (guide-name sdc))) '()))
  (define multi
    (let ([form (form-with-id sdc "questionnaire-sdc-profile-example-multi-subject")]
          [response (for/first ([r (in-list (resources-of sdc "QuestionnaireResponse"))]
                                #:when (equal? (hash-ref r 'id #f) "questionnaireresponse-sdc-profile-example-multi-subject"))
                      (hash-remove r 'text))])
      (if (and form response)
          (list (xcase "sdc-multi-subject" 'observation "the guide's multi-subject example with its published response: observations with entries, and a definition-based resource"
                       form response (guide-name sdc)))
          '())))
  (append (complex "extract-complex-smap" 'map "the guide's complex example, by its StructureMap")
          (one "sdc-hunger" "SDOHCC-QuestionnaireHungerVitalSign" 'map "the guide's Hunger Vital Sign form, by its StructureMap" "hunger.json")
          (complex "extract-complex-template" 'template "the guide's complex example, by a template for each resource")
          (complex "extract-complex-template2" 'template "the guide's complex example, by one template Bundle")
          (complex "extract-complex-defn3" 'definition "the guide's complex example, by definitions")
          (one "sdc-demographics" "demographics" 'definition "the guide's demographics form: a patient updated (its id answered), two related persons, one new" "demographics.json")
          (one "sdc-phq9" "questionnaire-sdc-profile-example-cqf-PHQ9" 'observation "the guide's PHQ-9: only the total score's LOINC code is marked for extraction" "phq9.json")
          multi))

;; ---- written observation forms -----------------------------------------------------------------------
(define loinc "http://loinc.org")
(define (coded code [display #f] #:system [system loinc] #:extract [extract 'unsaid])
  (define c (hasheq 'system system 'code code))
  (define d (if display (hash-set c 'display display) c))
  (if (eq? extract 'unsaid) d (hash-set d 'extension (list (extension-json ext:sdc-questionnaire-observationExtract extract #:type "boolean")))))
(define (extract-flag v) (extension-json ext:sdc-questionnaire-observationExtract v #:type (if (boolean? v) "boolean" "code")))
(define (category code)
  (extension-json ext:sdc-questionnaire-observation-extract-category
                  (hasheq 'coding (list (hasheq 'system "http://terminology.hl7.org/CodeSystem/observation-category" 'code code)))))
(define kg (extension-json ext:questionnaire-unit (hasheq 'system "http://unitsofmeasure.org" 'code "kg" 'display "kg")))
(define (item linkId type text #:code [codes '()] #:extension [extension '()] #:items [items '()] #:more [more (hasheq)])
  (define i (hasheq 'linkId linkId 'type type 'text text))
  (define with-code (if (null? codes) i (hash-set i 'code codes)))
  (define with-ext (if (null? extension) with-code (hash-set with-code 'extension extension)))
  (define with-items (if (null? items) with-ext (hash-set with-ext 'item items)))
  (for/fold ([i with-items]) ([(k v) (in-hash more)]) (hash-set i k v)))
(define (observation-form id items #:extension [extension '()])
  (define q (hasheq 'resourceType "Questionnaire" 'id id 'url (string-append "http://example.org/Questionnaire/" id) 'version "1.0.0"
                    'status "active" 'item items))
  (if (null? extension) q (hash-set q 'extension extension)))
(define (answers linkId . values) (hasheq 'linkId linkId 'answer (for/list ([v (in-list values)]) (hasheq (car v) (cdr v)))))
(define (observation-response form . items)
  (hasheq 'resourceType "QuestionnaireResponse" 'id (string-append (hash-ref form 'id) "-response") 'questionnaire (hash-ref form 'url)
          'status "completed" 'subject (hasheq 'reference "Patient/ann") 'encounter (hasheq 'reference "Encounter/e1")
          'authored "2026-03-04T10:30:00Z" 'author (hasheq 'reference "Practitioner/drew")
          'basedOn (list (hasheq 'reference "ServiceRequest/sr1"))
          'item items))

(define (written-observation-cases)
  (define weight (item "weight" "decimal" "Body weight" #:code (list (coded "29463-7" "Body weight")) #:extension (list kg)))
  (define smoker (item "smoker" "boolean" "Smokes?" #:code (list (coded "72166-2" "Tobacco smoking status"))))
  (define note (item "note" "string" "A note"))                                     ; no code: nothing to extract
  (define pulse (item "pulse" "integer" "Pulse" #:code (list (coded "8867-4" "Heart rate"))))   ; left unanswered
  (define symptoms (item "symptoms" "choice" "Symptoms" #:code (list (coded "75325-1" "Symptom")) #:more (hasheq 'repeats #t)))
  (define basic-answers
    (list (answers "weight" (cons 'valueDecimal 72.5)) (answers "smoker" (cons 'valueBoolean #f)) (answers "note" (cons 'valueString "none"))
          (answers "symptoms" (cons 'valueCoding (hasheq 'system "http://snomed.info/sct" 'code "49727002" 'display "Cough"))
                   (cons 'valueCoding (hasheq 'system "http://snomed.info/sct" 'code "25064002" 'display "Headache")))))
  (define (basic name about #:root [root '()] #:change [change values])
    (define form (observation-form name (change (list weight smoker note pulse symptoms)) #:extension root))
    (xcase name 'observation about form (apply observation-response form basic-answers) #f))
  (define panel
    (lambda (name relationship about)
      (define form
        (observation-form name
                          (list (item "bp" "group" "Blood pressure" #:code (list (coded "85354-9" "Blood pressure panel"))
                                      #:extension (list (extract-flag relationship))
                                      #:items (list (item "sys" "decimal" "Systolic" #:code (list (coded "8480-6" "Systolic blood pressure")))
                                                    (item "dia" "decimal" "Diastolic" #:code (list (coded "8462-4" "Diastolic blood pressure"))))))))
      (xcase name 'observation about form
             (observation-response form (hasheq 'linkId "bp" 'item (list (answers "sys" (cons 'valueDecimal 120)) (answers "dia" (cons 'valueDecimal 80)))))
             #f)))
  (list
   (basic "obs-root" "observationExtract at the form's root: every coded, answered question is an Observation; each answer of a repeating question its own; a unit makes a Quantity"
          #:root (list (extract-flag #t)))
   (basic "obs-item" "observationExtract on one item: only that item is extracted"
          #:change (lambda (items) (cons (hash-set (car items) 'extension (list kg (extract-flag #t))) (cdr items))))
   (basic "obs-off" "at the root, and switched off on one item: the extension is inherited and overridden"
          #:root (list (extract-flag #t))
          #:change (lambda (items) (list* (car items) (hash-set (cadr items) 'extension (list (extract-flag #f))) (cddr items))))
   (basic "obs-none" "no observationExtract anywhere: nothing is extracted, whatever codes the items have")
   (basic "obs-category" "a category at the root, another on one item: the item's replaces it"
          #:root (list (extract-flag #t) (category "survey"))
          #:change (lambda (items) (cons (hash-set (car items) 'extension (list kg (category "vital-signs"))) (cdr items))))
   (basic "obs-code" "the extension on one of an item's two codes: only that code is the Observation's"
          #:root (list (extract-flag #t))
          #:change (lambda (items)
                     (cons (hash-set (car items) 'code (list (coded "29463-7" "Body weight" #:extract #t)
                                                             (coded "27113001" "Body weight" #:system "http://snomed.info/sct")))
                           (cdr items))))
   (panel "obs-component" "component" "a coded group whose relationship is `component`: one Observation, its children its components")
   (panel "obs-member" "member" "a coded group whose relationship is `member`: an Observation for the group and one for each child, as its members")))

(define (cases) (append (who-cases) (sdc-cases) (written-observation-cases)))
(define (case-named name) (or (findf (lambda (c) (equal? (xcase-name c) name)) (cases)) (error 'case-named "no case named ~a" name)))
(define (of-mechanisms . ms) (filter (lambda (c) (memq (xcase-mechanism c) ms)) (cases)))

;; ---- keeping answers ---------------------------------------------------------------------------------------
;; keep! : group (listof (cons name answer-json)) -> void
(define (keep! group answers)
  (define text
    (with-output-to-string
      (lambda ()
        (write-json (hasheq 'reference (hash-ref references group) 'cases (length answers))) (newline)
        (for ([a (in-list answers)]) (write-json (hash-set (cdr a) 'name (car a))) (newline)))))
  (make-directory* truth)
  (call-with-output-file (truth-file group) #:exists 'truncate
    (lambda (o) (gzip-through-ports (open-input-string text) o #f 0)))
  (printf "kept ~a answers of ~a in ~a\n" (length answers) (hash-ref references group) (truth-file group)))

(define (kept-truth group)
  (define file (truth-file group))
  (and (file-exists? file)
       (let* ([text (with-output-to-string (lambda () (call-with-input-file file (lambda (in) (gunzip-through-ports in (current-output-port))))))]
              [lines (map string->jsexpr (filter (lambda (l) (not (string=? l ""))) (string-split text "\n")))])
         (for/hash ([l (in-list (cdr lines))]) (values (hash-ref l 'name) (hash-remove l 'name))))))

(define (jsonl-lines file) (map string->jsexpr (filter (lambda (l) (not (string=? (string-trim l) ""))) (file->lines file))))

;; ---- HL7's StructureMap engine ---------------------------------------------------------------------------
;; ask-maps! : validator-jar -> void   each map-based case's response transformed by the map its
;; form names, with the guides' packages (and what they depend on) loaded
(define (ask-maps! jar)
  (define java (or (find-executable-path "java") (error 'ask-maps "java is not on the PATH")))
  (define javac (or (find-executable-path "javac") (error 'ask-maps "javac is not on the PATH")))
  (define dir (make-temporary-file "extractmaps~a" 'directory))
  (define classes (build-path dir "classes"))
  (make-directory* classes)
  (putenv "JAVA_TOOL_OPTIONS" "")
  (unless (system* javac "-proc:none" "-cp" jar "-d" (path->string classes) (path->string map-bridge))
    (error 'ask-maps "the bridge did not compile"))
  (define cs (of-mechanisms 'map))
  (define pairs (build-path dir "pairs.jsonl"))
  (with-output-to-file pairs
    (lambda ()
      (for ([c (in-list cs)] [n (in-naturals)])
        (define file (build-path dir (format "response-~a.json" n)))
        (with-output-to-file file (lambda () (write-json (xcase-response c))))
        (write-json (hasheq 'id (xcase-name c) 'map (map-of (xcase-form c)) 'file (path->string file)))
        (newline))))
  (define out (build-path dir "answers.jsonl"))
  (define igs (remove-duplicates (map path->string (append (guide-packages who) (guide-packages sdc)))))
  (unless (apply system* java "-cp" (string-append jar ":" (path->string classes)) "MapBridge" (path->string pairs) (path->string out) igs)
    (error 'ask-maps "the bridge failed"))
  (keep! 'maps
         (for/list ([a (in-list (jsonl-lines out))])
           (cons (hash-ref a 'id)
                 (if (hash-ref a 'result #f)
                     (hasheq 'answer (string->jsexpr (hash-ref a 'result)))
                     (hasheq 'raised (hash-ref a 'error "?"))))))
  (delete-directory/files dir))

;; ---- cqf-fhir-cr ------------------------------------------------------------------------------------------
(define (ask-cr!)
  (define cs (of-mechanisms 'observation 'definition))
  (define answers
    (ask-reference
     (for/list ([c (in-list cs)])
       (hasheq 'op "questionnaireresponse-extract" 'reuse #t
               'repository (if (xcase-guide c) (list (path->string (guide-file (guide-named (xcase-guide c))))) '())
               'questionnaireResponse (xcase-response c) 'questionnaire (xcase-form c)))))
  (keep! 'cr (for/list ([c (in-list cs)] [a (in-list answers)])
               (cons (xcase-name c)
                     (if (hash-ref a 'ok #f) (hasheq 'answer (hash-ref a 'ok)) (hasheq 'raised (hash-ref a 'error (hasheq))))))))

;; ---- CSIRO's template extraction ------------------------------------------------------------------------
(define (ask-templates! node-modules)
  (define node (or (find-executable-path "node") (error 'ask-templates "node is not on the PATH")))
  (define dir (make-temporary-file "extracttemplates~a" 'directory))
  (define in (build-path dir "cases.jsonl"))
  (define out (build-path dir "answers.jsonl"))
  (define cs (of-mechanisms 'template))
  (with-output-to-file in
    (lambda () (for ([c (in-list cs)]) (write-json (hasheq 'name (xcase-name c) 'questionnaire (xcase-form c) 'response (xcase-response c))) (newline))))
  (putenv "NODE_PATH" (path->string (simple-form-path node-modules)))
  (unless (system* node (path->string node-bridge) "extract" (path->string in) (path->string out))
    (error 'ask-templates "the bridge failed"))
  (keep! 'templates (for/list ([a (in-list (jsonl-lines out))]) (cons (hash-ref a 'name) (hash-remove a 'name))))
  (delete-directory/files dir))

(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "ask-maps" jar) (ask-maps! jar)]
    [(list "ask-cr") (ask-cr!)]
    [(list "ask-templates" node-modules) (ask-templates! node-modules)]
    [(list)
     (define truths (for/hash ([g (in-list '(maps cr templates))]) (values g (kept-truth g))))
     (define (group-of c) (case (xcase-mechanism c) [(map) 'maps] [(template) 'templates] [else 'cr]))
     (printf "~a cases\n" (length (cases)))
     (for ([c (in-list (cases))])
       (define t (hash-ref truths (group-of c)))
       (define a (and t (hash-ref t (xcase-name c) #f)))
       (printf "  ~a [~a]~a  ~a\n" (xcase-name c) (xcase-mechanism c)
               (cond [(not a) ""]
                     [(hash-ref a 'raised #f) " [reference raised]"]
                     [else " [reference answered]"])
               (xcase-about c)))]
    [_ (eprintf "usage: forms-extract.rkt [ask-maps VALIDATOR_JAR | ask-cr | ask-templates NODE_MODULES]\n") (exit 2)]))

(module+ test
  (require rackunit)
  (check-false (check-duplicates (map xcase-name (cases))))
  (check-equal? (length (written-observation-cases)) 8)
  (define root (case-named "obs-root"))
  (check-equal? (hash-ref (car (hash-ref (xcase-form root) 'extension)) 'url)
                "http://hl7.org/fhir/uv/sdc/StructureDefinition/sdc-questionnaire-observationExtract")
  (check-equal? (hash-ref (xcase-response root) 'questionnaire) "http://example.org/Questionnaire/obs-root")
  (when (pair? (guide-resources who))
    (check-equal? (length (who-cases)) 33))
  (when (pair? (guide-resources sdc))
    (check-equal? (length (sdc-cases)) 12)
    (check-equal? (map-of (xcase-form (case-named "extract-complex-smap-full"))) "http://hl7.org/fhir/uv/sdc/StructureMap/ExtractComplexSmap")))
