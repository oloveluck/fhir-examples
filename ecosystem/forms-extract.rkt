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
;;;   racket ecosystem/forms-extract.rkt report [CASE…]              this toolkit's operation beside
;;;                                                                  each kept answer, by class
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
         fhir/r4/schemas fhir/operation fhir/data-source fhir/spec-package fhir/questionnaire/operations fml/operations
         (only-in fhir/sd/sd-index current-sd-packages)
         "guides.rkt" "reference.rkt")

(provide (struct-out xcase) (struct-out comparison) (struct-out difference)
         outcome-causes fact-classes
         (contract-out
          [cases (-> (listof xcase?))]
          [case-named (-> string? xcase?)]
          ;; kept-truth : mechanism-group -> (hash name -> answer) | #f   group: 'maps | 'cr | 'templates
          [kept-truth (-> (or/c 'maps 'cr 'templates) (or/c #f (hash/c string? hash?)))]
          [map-of (-> hash? (or/c string? #f))]
          ;; extracted-here : Case -> resource   `QuestionnaireResponse/$extract` applied to the
          ;; case's response with its form, over the definitions of the case's guide (the result,
          ;; or the OperationOutcome it was refused with)
          [extracted-here (-> xcase? hash?)]
          ;; the comparison beside the kept answers: `comparisons` asks this toolkit now
          [comparisons (->* () ((or/c #f (listof string?))) (listof comparison?))]
          [reference-of (-> xcase? (or/c 'maps 'templates 'cr))]
          [wholly-same? (-> comparison? boolean?)]
          [report (-> (listof comparison?) void?)]
          [parts (-> (or/c hash? #f) (listof (cons/c string? (listof string?))))]
          ;; result-of : what a reference or this toolkit answered -> resource | #f   the Bundle or
          ;; resource extracted (a Parameters' `return`; CSIRO's `bundle`)
          [result-of (-> any/c (or/c hash? #f))]
          ;; facts : resource | #f -> (listof string)   sorted: a line for each value of each
          ;; resource extracted, by its type and path; generated ids and times of extraction masked
          [facts (-> (or/c hash? #f) (listof string?))]))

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

;; ---- this toolkit's answers -------------------------------------------------------------------------
(define definition-types '("StructureMap" "ConceptMap" "StructureDefinition" "CodeSystem" "ValueSet" "Questionnaire"))
(define sources (make-hash))                          ; guide name | #f -> data source
(define (source-of guide)
  (hash-ref! sources guide
             (lambda ()
               (resources->data-source
                (if guide
                    (for/list ([r (in-list (map cdr (guide-resources (guide-named guide))))]
                               #:when (member (hash-ref r 'resourceType #f) definition-types))
                      r)
                    '())))))
;; one list a guide: the definitions index is kept by the IDENTITY of the package list
(define package-lists (make-hash))
(define (packages-of guide)
  (hash-ref! package-lists guide
             (lambda () (append (if guide (guide-packages (guide-named guide)) '()) (list (spec-package-path "hl7.fhir.r4.core.tgz"))))))

(define (extracted-here c)
  (parameterize ([current-data-source (source-of (xcase-guide c))]
                 [current-sd-packages (packages-of (xcase-guide c))])
    (apply-operation/outcome "QuestionnaireResponse/$extract" (xcase-response c) #:questionnaire (xcase-form c))))

;; ---- one form for an answer ------------------------------------------------------------------------------
(define (result-of answer)
  (match answer
    [(hash-table ('resourceType "Parameters") _ ...)
     (for/first ([p (in-list (hash-ref answer 'parameter '()))] #:when (equal? (hash-ref p 'name #f) "return")) (hash-ref p 'resource #f))]
    [(hash-table ('resourceType "OperationOutcome") _ ...) #f]
    [(hash-table ('resourceType _) _ ...) answer]
    [(hash-table ('bundle b) _ ...) (and (hash? b) b)]
    [_ #f]))

;; masked : a text -> the same with every id generated at extraction (a UUID, alone, as a urn or
;; inside a reference or a request's url) written `<uuid>`
(define (masked v)
  (cond [(not (string? v)) v]
        [else (regexp-replace* #px"(urn:uuid:)?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
                               v "<uuid>")]))

;; lines : json path -> (listof string)   a line for each leaf
(define (lines j path)
  (cond [(hash? j) (append* (for/list ([k (in-list (sort (hash-keys j) symbol<?))]) (lines (hash-ref j k) (if (string=? path "") (symbol->string k) (format "~a.~a" path k)))))]
        [(list? j) (append* (for/list ([x (in-list j)] [n (in-naturals)]) (lines x (format "~a[~a]" path n))))]
        [(and (real? j) (not (exact-integer? j)) (= j (floor j))) (list (format "~a = ~a" path (inexact->exact (floor j))))]
        [else (list (format "~a = ~a" path (masked j)))]))

(define (facts result)
  (define (resource-lines r [request #f])
    (define type (hash-ref r 'resourceType "?"))
    (append (for/list ([l (in-list (lines (hash-remove (hash-remove r 'resourceType) 'text) ""))]) (format "~a ~a" type l))
            (if request (list (format "~a request ~a ~a" type (hash-ref request 'method "?") (masked (hash-ref request 'url "?")))) '())))
  (sort (cond [(not result) '()]
              [(equal? (hash-ref result 'resourceType #f) "Bundle")
               (append* (for/list ([e (in-list (hash-ref result 'entry '()))] #:when (hash? (hash-ref e 'resource #f)))
                          (resource-lines (hash-ref e 'resource) (hash-ref e 'request #f))))]
              [else (resource-lines result)])
        string<?))

;; ---- beside the references ---------------------------------------------------------------------------
;; reference-of : Case -> 'maps | 'templates | 'cr   the third party a case's mechanism is set beside
(define (reference-of c)
  (case (xcase-mechanism c) [(map) 'maps] [(template) 'templates] [else 'cr]))

;; A Part is (cons type (listof line)): one resource of an answer, its facts (the request it is to be
;; written with among them)
;; parts : result|#f -> (listof Part)
(define (parts result)
  (define (part r request)
    (define type (hash-ref r 'resourceType "?"))
    (cons type
          (sort (append (lines (hash-remove (hash-remove r 'resourceType) 'text) "")
                        (if request
                            (list (format "request ~a ~a" (hash-ref request 'method "?") (masked (hash-ref request 'url "?"))))
                            '()))
                string<?)))
  (cond [(not result) '()]
        [(equal? (hash-ref result 'resourceType #f) "Bundle")
         (for/list ([e (in-list (hash-ref result 'entry '()))] #:when (hash? (hash-ref e 'resource #f)))
           (part (hash-ref e 'resource) (hash-ref e 'request #f)))]
        [else (list (part result #f))]))

;; minus : (listof x) (listof x) -> (listof x)   as multisets
(define (minus xs ys) (for/fold ([xs xs]) ([y (in-list ys)]) (remove y xs)))
(define (shared xs ys) (- (length xs) (length (minus xs ys))))

;; paired : (listof Part) (listof Part) -> (values (listof (cons Part Part)) (listof Part) (listof Part))
;; each of ours with the reference's resource of its type that shares most facts with it (one at
;; least), the best pairs first; then ours and theirs left over
(define (paired here there)
  (define candidates
    (sort (for*/list ([h (in-list here)] [t (in-list there)]
                      #:when (equal? (car h) (car t))
                      [n (in-value (shared (cdr h) (cdr t)))]
                      #:when (positive? n))
            (list n h t))
          > #:key car))
  (let loop ([cs candidates] [pairs '()] [here here] [there there])
    (cond [(null? cs) (values (reverse pairs) here there)]
          [else
           (define h (cadr (car cs))) (define t (caddr (car cs)))
           (if (and (memq h here) (memq t there))
               (loop (cdr cs) (cons (cons h t) pairs) (remq h here) (remq t there))
               (loop (cdr cs) pairs here there))])))

;; A Difference is (difference side type fact paired? class)
;;   side    : 'here | 'there   who states the fact
;;   paired? : whether the resource it is of has a counterpart on the other side
;;   class   : symbol | #f      why (`fact-classes`), #f when no rule says
(struct difference (side type fact paired? class) #:transparent)

;; A Comparison is (comparison case outcome cause same differences)
;;   outcome : 'answered (both gave a result) | 'refused-here | 'raised-there | 'not-done-there |
;;             'neither
;;   cause   : symbol | #f   for an outcome that is not 'answered: why (`outcome-causes`)
;;   same    : natural       facts both state
(struct comparison (case outcome cause same differences) #:transparent)

;; said : answer -> string   the words of a refusal
(define (said answer)
  (cond [(not (hash? answer)) ""]
        [(hash-ref answer 'raised #f) => (lambda (e) (if (hash? e) (format "~a" (hash-ref e 'message "")) (format "~a" e)))]
        [else
         (define outcome (cond [(equal? (hash-ref answer 'resourceType #f) "OperationOutcome") answer]
                               [(hash? (hash-ref answer 'issues #f)) (hash-ref answer 'issues)]
                               [(hash? (hash-ref answer 'answer #f)) (hash-ref (hash-ref answer 'answer) 'issues (hasheq))]
                               [else (hasheq)]))
         (string-join (for/list ([i (in-list (let ([l (hash-ref outcome 'issue '())]) (if (list? l) l '())))])
                        (format "~a" (or (hash-ref i 'diagnostics #f)
                                         (let ([d (hash-ref i 'details #f)]) (and (hash? d) (hash-ref d 'text #f)))
                                         "")))
                      "; ")]))

;; outcome-causes : why one side gives no result where the other does. Each a rule over the words said.
(define outcome-causes
  (list
   ;; here
   (list 'refused-here 'object-into-a-number #rx"is a decimal, but the rule assigns an object"
         "WHO's map gives an answer that is a Quantity to `field.value`, the NUMBER of a Quantity (its helper ItemToValue, used for a field that is a Quantity). The reference engine writes the Quantity inside the number (doseQuantity.value.value): no FHIR. Refused here at the rule.")
   ;; there
   (list 'raised-there 'definition-not-read #rx"Unable to retrieve definition for item"
         "cqf-fhir-cr implements an earlier form of definition-based extraction (an item-level extension naming a profile) and raises on a form written as the guide now has it (definitionExtract).")
   (list 'raised-there 'decimal-answer #rx"HAPI-1831"
         "cqf-fhir-cr raises on a decimal answer under a coded group (it puts the DecimalType where Observation.value[x] wants a Quantity).")
   (list 'not-done-there 'bundle-template #rx"does not contain any .*templateExtract"
         "CSIRO's library does the templateExtract extension; the guide's other form, a whole Bundle as the template (templateExtractBundle), it does not: it says the form has no template.")))

;; fact-classes : why a fact is stated on one side only, beside cqf-fhir-cr (the two other
;; references leave none). Each (class side paired? rule words): rule : Case fact -> boolean.
(define (marked-codes? c)
  (let loop ([items (hash-ref (xcase-form c) 'item '())])
    (for/or ([i (in-list items)])
      (or (for/or ([code (in-list (hash-ref i 'code '()))])
            (for/or ([e (in-list (hash-ref code 'extension '()))])
              (regexp-match? #rx"observationExtract$" (hash-ref e 'url ""))))
          (loop (hash-ref i 'item '()))))))
(define fact-classes
  (list
   (list 'unmarked-extracted 'there #f (lambda (c f) #t)
         "an Observation for an item the form does not mark for extraction: cqf-fhir-cr extracts every answered item that has a code, whatever observationExtract says (the guide: only where the extension, on the item, its code or an ancestor, is true)")
   (list 'request-url 'either #t (lambda (c f) (regexp-match? #rx"^request " f))
         "the entry's request: `POST Observation` here; there a method and no url")
   (list 'id-assigned 'there #t (lambda (c f) (regexp-match? #rx"^id = " f))
         "cqf-fhir-cr gives each Observation the id `<response id>.<linkId>`; the guide assigns none (the server does, on the POST)")
   (list 'linkid-extension 'there #t (lambda (c f) (regexp-match? #rx"^extension\\[" f))
         "an extension of cqf-fhir-cr's own on each Observation (`derivedFromLinkId`), which the guide's package does not define")
   (list 'default-category 'there #t
         (lambda (c f) (regexp-match? #rx"^category\\[0\\][.]coding\\[0\\][.](code = survey|system = http://hl7.org/fhir/observation-category)$" f))
         "cqf-fhir-cr writes the category `survey` (under a system url FHIR retired) on every Observation, whatever observation-extract-category says; the guide: the category the extension gives")
   (list 'category-extension 'here #t (lambda (c f) (regexp-match? #rx"^category\\[" f))
         "the category the form's observation-extract-category extension gives (on the item, or the nearest ancestor that has one), which cqf-fhir-cr does not read")
   (list 'every-code 'there #t (lambda (c f) (and (marked-codes? c) (regexp-match? #rx"^code[.]coding\\[" f)))
         "the form marks ONE of an item's codes for extraction (observationExtract on the code); cqf-fhir-cr writes them all")
   (list 'every-code 'here #t (lambda (c f) (and (marked-codes? c) (regexp-match? #rx"^code[.]coding\\[" f)))
         "the same: the marked code stands first here, where there it stands after the unmarked ones")))

(define (class-of c side paired? fact)
  (for/first ([k (in-list fact-classes)]
              #:when (memq (cadr k) (list side 'either))
              #:when (eq? (caddr k) paired?)
              #:when ((cadddr k) c fact))
    (car k)))

;; compared : Case answer-here answer-there -> Comparison
(define (compared c here there)
  (define result-here (result-of here))
  (define result-there (result-of (hash-ref there 'answer #f)))
  (define (cause outcome words)
    (for/first ([k (in-list outcome-causes)] #:when (eq? (car k) outcome) #:when (regexp-match? (caddr k) words)) (cadr k)))
  (cond
    [(and result-here result-there)
     (define-values (pairs only-here only-there) (paired (parts result-here) (parts result-there)))
     (define same (for/sum ([p (in-list pairs)]) (shared (cdr (car p)) (cdr (cdr p)))))
     (define differences
       (append
        (for*/list ([p (in-list pairs)] [f (in-list (minus (cdr (car p)) (cdr (cdr p))))])
          (difference 'here (car (car p)) f #t (and (eq? (reference-of c) 'cr) (class-of c 'here #t f))))
        (for*/list ([p (in-list pairs)] [f (in-list (minus (cdr (cdr p)) (cdr (car p))))])
          (difference 'there (car (car p)) f #t (and (eq? (reference-of c) 'cr) (class-of c 'there #t f))))
        (for*/list ([p (in-list only-here)] [f (in-list (cdr p))])
          (difference 'here (car p) f #f (and (eq? (reference-of c) 'cr) (class-of c 'here #f f))))
        (for*/list ([p (in-list only-there)] [f (in-list (cdr p))])
          (difference 'there (car p) f #f (and (eq? (reference-of c) 'cr) (class-of c 'there #f f))))))
     (comparison c 'answered #f same differences)]
    [result-there (comparison c 'refused-here (cause 'refused-here (said here)) 0 '())]
    [result-here
     (define outcome (if (hash-ref there 'raised #f) 'raised-there 'not-done-there))
     (comparison c outcome (cause outcome (said there)) 0 '())]
    [else (comparison c 'neither #f 0 '())]))

;; comparisons : -> (listof Comparison)   every case whose reference's answer is kept, this toolkit
;; asked now
(define (comparisons [only #f])
  (define truths (for/hash ([g (in-list '(maps cr templates))]) (values g (kept-truth g))))
  (for*/list ([c (in-list (cases))]
              #:when (or (not only) (member (xcase-name c) only))
              [there (in-value (let ([t (hash-ref truths (reference-of c))]) (and t (hash-ref t (xcase-name c) #f))))]
              #:when there)
    (compared c (with-handlers ([exn:fail? (lambda (e) (hasheq 'resourceType "OperationOutcome"
                                                               'issue (list (hasheq 'severity "fatal" 'diagnostics (exn-message e)))))])
                  (extracted-here c))
              there)))

;; wholly-same? : Comparison -> boolean   both answered, and state the same facts
(define (wholly-same? k) (and (eq? (comparison-outcome k) 'answered) (null? (comparison-differences k))))

;; report : (listof Comparison) -> void
(define (report ks)
  (for ([reference (in-list '(maps templates cr))])
    (define mine (filter (lambda (k) (eq? (reference-of (comparison-case k)) reference)) ks))
    (unless (null? mine)
      (printf "~a: ~a cases — the same facts on ~a; " reference (length mine) (count wholly-same? mine))
      (printf "~a\n" (string-join (for/list ([o (in-list '(answered refused-here raised-there not-done-there neither))]
                                           #:when (memf (lambda (k) (eq? (comparison-outcome k) o)) mine))
                                  (format "~a ~a" o (count (lambda (k) (eq? (comparison-outcome k) o)) mine)))
                                ", "))
      (printf "  facts where both answer: the same ~a, here only ~a, there only ~a\n"
              (for/sum ([k (in-list mine)]) (comparison-same k))
              (for/sum ([k (in-list mine)]) (count (lambda (d) (eq? (difference-side d) 'here)) (comparison-differences k)))
              (for/sum ([k (in-list mine)]) (count (lambda (d) (eq? (difference-side d) 'there)) (comparison-differences k))))
      (define tally (make-hash))
      (for* ([k (in-list mine)] [d (in-list (comparison-differences k))])
        (hash-update! tally (cons (difference-class d) (difference-side d)) add1 0))
      (for ([(key n) (in-hash tally)])
        (printf "    ~a (~a): ~a\n" (or (car key) "NO CLASS") (cdr key) n))
      (for ([k (in-list mine)] #:unless (eq? (comparison-outcome k) 'answered))
        (printf "  ~a: ~a (~a)\n" (xcase-name (comparison-case k)) (comparison-outcome k) (or (comparison-cause k) "NO CAUSE")))
      (for* ([k (in-list mine)] [d (in-list (comparison-differences k))] #:unless (difference-class d))
        (printf "  ~a: ~a ~a ~a ~a\n" (xcase-name (comparison-case k)) (if (eq? (difference-side d) 'here) "+" "-")
                (difference-type d) (difference-fact d) (if (difference-paired? d) "" "(no counterpart)"))))))


(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "ask-maps" jar) (ask-maps! jar)]
    [(list "ask-cr") (ask-cr!)]
    [(list "ask-templates" node-modules) (ask-templates! node-modules)]
    [(list "report" names ...) (report (comparisons (and (pair? names) names)))]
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
    [_ (eprintf "usage: forms-extract.rkt [ask-maps VALIDATOR_JAR | ask-cr | ask-templates NODE_MODULES | report [CASE…]]\n") (exit 2)]))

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
