#lang racket/base

;;; forms-assemble.rkt — `Questionnaire/$assemble` (Structured Data Capture, "Modular Forms") over
;;; cases, beside a third party's implementation. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase F.
;;;
;;;   racket ecosystem/forms-assemble.rkt ask NODE_MODULES   ask the reference every case and keep
;;;                                                          its answers (truth/forms-assemble.jsonl.gz)
;;;   racket ecosystem/forms-assemble.rkt                    this toolkit's answers beside the kept ones
;;;
;;; The reference is CSIRO's `@aehrc/sdc-assemble` 2.0.3 (npm; Apache-2.0), asked through
;;; reference/sdc/SdcReference.cjs, which only calls and prints. `npm install
;;; @aehrc/sdc-assemble@2.0.3` into a scratch directory gives NODE_MODULES; it is not committed.
;;;
;;; A Case is (acase name about root library)
;;;   name    : string
;;;   about   : string   the rule of the guide the case turns on
;;;   root    : Questionnaire   the form to assemble
;;;   library : (listof resource)   what a server would hold beside it: the Questionnaires its
;;;             items name, a StructureDefinition an item's `definition` names
;;;
;;; The guide publishes ONE worked example (sdc-modular-root, its two sub-questionnaires and the
;;; assembled form). The rest of the cases are written here, one to a rule of the guide's page:
;;; every extension in them is made from its definition in the catalogue generated from the
;;; guide's package (fhir/questionnaire/sdc/extensions), so no url is typed.
;;;
;;; An Assembled is what an implementation answered, read into one form (`normal`):
;;;   (hasheq 'outcome "assembled" | "refused" | "raised"
;;;           'facts   (listof string)   sorted: one line for each thing the assembled form states —
;;;                    an item at its place with its type, text and definition; an item's or the
;;;                    form's extension by name and value; a condition's question; a contained
;;;                    resource's id; the form's url and version
;;;           'issues  (listof string)   severity and code of each issue reported)

(require racket/contract racket/file racket/list racket/match racket/port racket/runtime-path racket/string
         racket/system racket/path json file/gzip file/gunzip
         fhir/kernel/extension-definition fhir/questionnaire/sdc/extensions
         fhir/operation fhir/data-source fhir/questionnaire/operations
         "guides.rkt")

(provide (struct-out acase)
         (contract-out
          [cases (-> (listof acase?))]
          [case-named (-> string? acase?)]
          ;; kept-truth : -> (hash name -> answer) | #f   the reference's answers as kept; an answer
          ;; is (hasheq 'answer resource) or (hasheq 'raised message)
          [kept-truth (-> (or/c #f (hash/c string? hash?)))]
          ;; normal : answer-resource | #f -> Assembled
          [normal (-> (or/c hash? #f) hash?)]
          ;; assembled-here : Case -> answer-resource   `Questionnaire/$assemble` applied to the
          ;; case's root over a data source that holds its library
          [assembled-here (-> acase? hash?)]))

(struct acase (name about root library) #:transparent)

(define-runtime-path truth-file "truth/forms-assemble.jsonl.gz")
(define-runtime-path bridge "reference/sdc/SdcReference.cjs")
(define reference-version "@aehrc/sdc-assemble 2.0.3")

;; ---- building forms ----------------------------------------------------------------------------------
(define base "http://example.org/Questionnaire/")
(define (url-of id) (string-append base id))

;; form : id items [options] -> Questionnaire
(define (form id items #:version [version "1.0.0"] #:extension [extension '()] #:more [more (hasheq)])
  (define q (hash-set* (hasheq 'resourceType "Questionnaire" 'id id 'url (url-of id) 'version version
                               'status "active" 'item items)
                       'extension extension))
  (for/fold ([q (if (null? extension) (hash-remove q 'extension) q)]) ([(k v) (in-hash more)]) (hash-set q k v)))

(define (question linkId text [type "string"] #:extension [extension '()] #:more [more (hasheq)])
  (define i (hasheq 'linkId linkId 'text text 'type type))
  (for/fold ([i (if (null? extension) i (hash-set i 'extension extension))]) ([(k v) (in-hash more)]) (hash-set i k v)))

(define (group linkId items #:text [text #f] #:extension [extension '()] #:more [more (hasheq)])
  (hash-set (question linkId (or text (string-append "Group " linkId)) "group" #:extension extension #:more more) 'item items))

;; placeholder : linkId canonical -> item   the display item a sub-questionnaire takes the place of
(define (placeholder linkId canonical)
  (question linkId (format "Sub-questionnaire ~a not available" canonical) "display"
            #:extension (list (extension-json ext:sdc-questionnaire-subQuestionnaire canonical))))

(define (fhirpath expression [name #f])
  (define e (hasheq 'language "text/fhirpath" 'expression expression))
  (if name (hash-set e 'name name) e))
(define (variable name expression) (extension-json ext:variable (fhirpath expression name)))
(define (expectation code) (extension-json ext:sdc-questionnaire-assemble-expectation code))
(define (needs name) (extension-json ext:sdc-questionnaire-assembleContext name))
(define (launch name type)
  (extension-json/parts ext:sdc-questionnaire-launchContext
                        (list (cons "name" (hasheq 'system "http://hl7.org/fhir/uv/sdc/CodeSystem/launchContext" 'code name))
                              (cons "type" type))))
(define (enabled-when question) (hasheq 'enableWhen (list (hasheq 'question question 'operator "exists" 'answerBoolean #t))))
(define (versioned id [version "1.0.0"]) (string-append (url-of id) "|" version))

;; ---- the guide's own example -----------------------------------------------------------------------
(define sdc (guide-named "hl7.fhir.uv.sdc"))
(define (published file)
  (define hit (assoc file (guide-resources sdc)))
  (and hit (hash-remove (cdr hit) 'text)))
(define (published-example)
  (define root (published "Questionnaire-sdc-modular-root.json"))
  (define children (filter values (map published '("Questionnaire-sdc-modular-name.json" "Questionnaire-sdc-modular-contact.json"))))
  (define library (filter values (list (published "StructureDefinition-SdcQuestionLibrary.json"))))
  ;; the published root declares the prefix 'patientname.' on BOTH of its groups, so its two
  ;; imports collide; its published assembled form has 'patientcontact.' on the second
  (define (corrected root)
    (hash-set root 'item
              (for/list ([i (in-list (hash-ref root 'item))])
                (if (equal? (hash-ref i 'linkId #f) "5")
                    (hash-set i 'extension
                              (for/list ([x (in-list (hash-ref i 'extension '()))])
                                (if (equal? (variable-of x) "linkIdPrefix") (variable "linkIdPrefix" "'patientcontact.'") x)))
                    i))))
  (define (variable-of x) (let ([v (extension-value (hasheq 'extension (list x)) ext:variable)]) (and (hash? v) (hash-ref v 'name #f))))
  (if (and root (= (length children) 2))
      (list
       (acase "sdc-example-corrected" "the guide's example with the second group's prefix as its published assembled form has it"
              (corrected root) (append (for/list ([c (in-list children)]) (hash-set c 'version "3.0.0")) library))
       ;; the root names its children at version 3.0.0; the package holds them at 4.0.0
       (acase "sdc-example" "the guide's example, its sub-questionnaires held at the version the root names"
              root (append (for/list ([c (in-list children)]) (hash-set c 'version "3.0.0")) library))
       (acase "sdc-example-as-published" "the guide's example as the package holds it: the versions the root names are not held"
              root (append children library)))
      '()))

;; ---- the written cases ------------------------------------------------------------------------------
;; Most cases put their placeholder inside the form's FIRST root item, a group: the one layout the
;; reference reads (it looks for placeholders in `item[0].item` and refuses a form without them),
;; so that its answer is about the case's rule. Three keep the placeholder at the form's root, which
;; the guide allows ("If the display item is at the root, then this will also be at the root").
;; within : placeholder-or-items ... -> (listof item)   one root group holding them
(define (within . items) (list (group "all" items #:text "Everything")))
(define name-form
  (form "name" (list (question "first" "First name") (question "last" "Last name"))
        #:extension (list (expectation "assemble-child"))))

(define (written)
  (list
   (acase "one-child" "a display item with subQuestionnaire is replaced by the referenced form's root items"
          (form "root" (list (question "before" "Before") (placeholder "sub" (versioned "name")) (question "after" "After"))
                #:extension (list (expectation "assemble-root")))
          (list name-form))
   (acase "in-group" "the items take the display item's place inside its group"
          (form "root" (list (group "g" (list (question "g.1" "In the group") (placeholder "g.sub" (versioned "name"))))))
          (list name-form))
   (acase "unversioned" "a canonical with no version names the form held"
          (form "root" (within (placeholder "sub" (url-of "name"))))
          (list name-form))
   (acase "missing" "a sub-questionnaire that is not held"
          (form "root" (within (placeholder "sub" (versioned "absent"))))
          '())
   (acase "nothing" "a form with nothing to assemble is itself"
          (form "root" (list (question "q" "A question")))
          '())
   (acase "prefix" "a linkIdPrefix in scope is put before each imported linkId and enableWhen.question"
          (form "root" (list (group "g" (list (placeholder "g.sub" (versioned "cond")))
                                    #:extension (list (variable "linkIdPrefix" "'p.'")))))
          (list (form "cond" (list (question "asked" "Asked?" "boolean")
                                   (question "why" "Why?" "string" #:more (enabled-when "asked")))
                      #:extension (list (expectation "assemble-child") (needs "linkIdPrefix")))))
   (acase "twice" "the same form imported twice under two prefixes; its contained resource once a prefix"
          (form "root" (list (group "a" (list (placeholder "a.sub" (versioned "coded")))
                                    #:extension (list (variable "linkIdPrefix" "'a.'")))
                             (group "b" (list (placeholder "b.sub" (versioned "coded")))
                                    #:extension (list (variable "linkIdPrefix" "'b.'")))))
          (list (form "coded" (list (question "colour" "Colour" "choice" #:more (hasheq 'answerValueSet "#colours")))
                      #:extension (list (expectation "assemble-child") (needs "linkIdPrefix"))
                      #:more (hasheq 'contained
                                     (list (hasheq 'resourceType "ValueSet" 'id "colours" 'status "active"
                                                   'compose (hasheq 'include (list (hasheq 'system "http://example.org/colours"
                                                                                           'concept (list (hasheq 'code "red") (hasheq 'code "blue")))))))))))
   (acase "twice-no-prefix" "the same form imported twice with no prefix: duplicate linkIds are an error"
          (form "root" (list (group "a" (list (placeholder "a.sub" (versioned "name"))))
                             (group "b" (list (placeholder "b.sub" (versioned "name"))))))
          (list name-form))
   (acase "contained-once" "a form imported twice in one place: its contained resource is added once (and its linkIds collide)"
          (form "root" (within (placeholder "sub" (versioned "coded")) (placeholder "again" (versioned "coded"))))
          (list (form "coded" (list (question "colour" "Colour" "choice" #:more (hasheq 'answerValueSet "#colours")))
                      #:more (hasheq 'contained
                                     (list (hasheq 'resourceType "ValueSet" 'id "colours" 'status "active"
                                                   'compose (hasheq 'include (list (hasheq 'system "http://example.org/colours"
                                                                                           'concept (list (hasheq 'code "red")))))))))))
   (acase "nested" "a sub-questionnaire that has a sub-questionnaire: the process recurs"
          (form "root" (within (placeholder "sub" (versioned "middle"))))
          (list (form "middle" (list (group "mg" (list (question "m" "Middle question") (placeholder "mg.sub" (versioned "name")))))
                      #:extension (list (expectation "assemble-child")))
                name-form))
   (acase "recursion" "a form that reaches itself is an error"
          (form "root" (within (placeholder "sub" (versioned "loop-a"))))
          (list (form "loop-a" (list (group "a" (list (placeholder "a.sub" (versioned "loop-b"))))))
                (form "loop-b" (list (group "b" (list (placeholder "b.sub" (versioned "loop-a"))))))))
   (acase "root-extensions" "a sub-questionnaire's root extensions: library and launch context to the root (once), variable and targetConstraint to the containing item"
          (form "root" (list (group "g" (list (placeholder "g.sub" (versioned "rich")))))
                #:extension (list (launch "patient" "Patient")))
          (list (form "rich" (list (question "r" "A rich question"))
                      #:extension (list (expectation "assemble-child")
                                        (launch "patient" "Patient")
                                        (launch "user" "Practitioner")
                                        (extension-json ext:cqf-library "http://example.org/Library/rules")
                                        (variable "age" "today().year() - %patient.birthDate.year()")
                                        (extension-json/parts ext:targetConstraint
                                                              (list (cons "key" "rich-1") (cons "severity" "error")
                                                                    (cons "human" "An answer is needed")
                                                                    (cons "expression" (fhirpath "item.where(linkId = 'r').answer.exists()"))))))))
   (acase "root-extensions-at-root" "the display item is at the root: the variable goes to the form's root"
          (form "root" (list (placeholder "sub" (versioned "varied"))))
          (list (form "varied" (list (question "v" "A question"))
                      #:extension (list (variable "today" "today()")))))
   (acase "variable-clash" "a propagated variable of a name the containing item already has is an error"
          (form "root" (list (group "g" (list (placeholder "g.sub" (versioned "varied")))
                                    #:extension (list (variable "today" "now()")))))
          (list (form "varied" (list (question "v" "A question"))
                      #:extension (list (variable "today" "today()")))))
   (acase "prohibited" "an item population context on a sub-questionnaire's root is an error"
          (form "root" (within (placeholder "sub" (versioned "bad"))))
          (list (form "bad" (list (question "x" "A question"))
                      #:extension (list (extension-json ext:sdc-questionnaire-itemPopulationContext (fhirpath "%patient.contact" "c"))))))
   (acase "language" "a sub-questionnaire in another language than its parent is an error"
          (form "root" (within (placeholder "sub" (versioned "french"))) #:more (hasheq 'language "en"))
          (list (form "french" (list (question "x" "Une question")) #:more (hasheq 'language "fr"))))
   (acase "language-absent" "a sub-questionnaire that states no language agrees with any parent"
          (form "root" (within (placeholder "sub" (versioned "name"))) #:more (hasheq 'language "en"))
          (list name-form))
   (acase "security" "a sub-questionnaire with a security label its parent lacks is an error"
          (form "root" (within (placeholder "sub" (versioned "secret"))))
          (list (form "secret" (list (question "x" "A question"))
                      #:more (hasheq 'meta (hasheq 'security (list (hasheq 'system "http://terminology.hl7.org/CodeSystem/v3-Confidentiality" 'code "R")))))))
   (acase "adaptive" "an adaptive sub-questionnaire is an error"
          (form "root" (within (placeholder "sub" (versioned "adaptive"))))
          (list (form "adaptive" (list (question "x" "A question"))
                      #:extension (list (extension-json ext:sdc-questionnaire-questionnaireAdaptive #t #:type "boolean")))))
   (acase "modifier" "a sub-questionnaire with a modifier extension is refused"
          (form "root" (within (placeholder "sub" (versioned "modified"))))
          (list (form "modified" (list (question "x" "A question"))
                      #:more (hasheq 'modifierExtension (list (hasheq 'url "http://example.org/StructureDefinition/changes-meaning" 'valueBoolean #t))))))
   (acase "expectation" "assemble-root-or-child becomes independent-root-or-child"
          (form "root" (within (placeholder "sub" (versioned "name")))
                #:extension (list (expectation "assemble-root-or-child")))
          (list name-form))
   (acase "context-missing" "a sub-questionnaire that needs a variable its referencing item does not have is an error"
          (form "root" (within (placeholder "sub" (versioned "needy"))))
          (list (form "needy" (list (question "x" "A question" "string"
                                              #:extension (list (extension-json ext:sdc-questionnaire-initialExpression (fhirpath "%person.name.first().family")))))
                      #:extension (list (expectation "assemble-child") (needs "person")))))
   (acase "context-given" "the variable it needs is in scope at the referencing item"
          (form "root" (list (group "g" (list (placeholder "g.sub" (versioned "needy")))
                                    #:extension (list (variable "person" "%patient")))))
          (list (form "needy" (list (question "x" "A question" "string"
                                              #:extension (list (extension-json ext:sdc-questionnaire-initialExpression (fhirpath "%person.name.first().family")))))
                      #:extension (list (expectation "assemble-child") (needs "person")))))
   (acase "library-item" "an item whose definition names an item of another Questionnaire takes that item's content"
          (form "root" (list (hasheq 'linkId "mine" 'type "string" 'definition (string-append (url-of "bank") "#weight"))))
          (list (form "bank" (list (question "weight" "Body weight" "decimal"
                                             #:more (hasheq 'required #t 'code (list (hasheq 'system "http://loinc.org" 'code "29463-7"))))
                                   (question "height" "Body height" "decimal")))))
   (acase "library-group" "a referenced library item is taken with its descendants"
          (form "root" (list (hasheq 'linkId "vitals" 'type "group" 'definition (string-append (url-of "bank") "#vitals"))))
          (list (form "bank" (list (group "vitals" (list (question "weight" "Body weight" "decimal") (question "height" "Body height" "decimal"))
                                          #:text "Vital signs")))))))

(define (cases) (append (published-example) (written)))
(define (case-named name)
  (or (findf (lambda (c) (equal? (acase-name c) name)) (cases)) (error 'case-named "no case named ~a" name)))

;; ---- the reference's answers --------------------------------------------------------------------------
(define (case-json c) (hasheq 'name (acase-name c) 'root (acase-root c) 'library (acase-library c)))

;; ask! : node-modules -> void   the bridge over every case; its answers kept, the first line saying
;; what was asked
(define (ask! node-modules)
  (define node (or (find-executable-path "node") (error 'ask "node is not on the PATH")))
  (define dir (make-temporary-file "assemble~a" 'directory))
  (define in (build-path dir "cases.jsonl"))
  (define out (build-path dir "answers.jsonl"))
  (with-output-to-file in (lambda () (for ([c (in-list (cases))]) (write-json (case-json c)) (newline))))
  (putenv "NODE_PATH" (path->string (simple-form-path node-modules)))
  (unless (system* node (path->string bridge) "assemble" (path->string in) (path->string out))
    (error 'ask "the bridge failed"))
  (define answers (file->lines out))
  (unless (= (length answers) (length (cases))) (error 'ask "~a answers for ~a cases" (length answers) (length (cases))))
  (define text
    (with-output-to-string
      (lambda ()
        (write-json (hasheq 'reference reference-version 'cases (length answers))) (newline)
        (for ([l (in-list answers)]) (displayln l)))))
  (make-directory* (let-values ([(d _n _) (split-path truth-file)]) d))
  (call-with-output-file truth-file #:exists 'truncate
    (lambda (o) (gzip-through-ports (open-input-string text) o #f 0)))
  (delete-directory/files dir)
  (printf "kept ~a answers of ~a in ~a\n" (length answers) reference-version truth-file))

(define (kept-truth)
  (and (file-exists? truth-file)
       (let* ([text (with-output-to-string
                      (lambda () (call-with-input-file truth-file (lambda (in) (gunzip-through-ports in (current-output-port))))))]
              [lines (map string->jsexpr (filter (lambda (l) (not (string=? l ""))) (string-split text "\n")))])
         (for/hash ([l (in-list (cdr lines))]) (values (hash-ref l 'name) (hash-remove l 'name))))))

;; ---- one form for an answer ------------------------------------------------------------------------------
;; value-text : extension-json -> string   its value as text: an Expression as name=expression, a
;; complex extension as its parts
(define (value-text e)
  (define value (for/first ([(k v) (in-hash e)] #:when (regexp-match? #rx"^value" (symbol->string k))) v))
  (cond [(and (hash? value) (hash-ref value 'expression #f))
         (format "~a=~a" (hash-ref value 'name "") (hash-ref value 'expression))]
        [(hash? value) (jsexpr->string value)]
        [value (format "~a" value)]
        [else (string-join (sort (for/list ([p (in-list (hash-ref e 'extension '()))]) (format "~a:~a" (hash-ref p 'url "") (value-text p))) string<?) ",")]))
(define (extension-facts where j)
  (for/list ([e (in-list (hash-ref j 'extension '()))])
    (format "~a extension ~a = ~a" where (last (string-split (hash-ref e 'url "") "/")) (value-text e))))

;; item-facts : (listof item) place -> (listof string)
(define (item-facts items place)
  (append*
   (for/list ([i (in-list items)])
     (define here (string-append place "/" (hash-ref i 'linkId "?")))
     (append (list (format "item ~a ~a" here (hash-ref i 'type "?")))
             (for/list ([k (in-list '(text definition required repeats answerValueSet))] #:when (hash-has-key? i k))
               (format "item ~a ~a = ~a" here k (hash-ref i k)))
             (for/list ([w (in-list (hash-ref i 'enableWhen '()))]) (format "item ~a enableWhen ~a" here (hash-ref w 'question "?")))
             (extension-facts (string-append "item " here) i)
             (item-facts (hash-ref i 'item '()) here)))))

(define (questionnaire-facts q)
  (sort (append (list (format "url ~a" (hash-ref q 'url "")) (format "version ~a" (hash-ref q 'version "")))
                (extension-facts "form" q)
                (for/list ([c (in-list (hash-ref q 'contained '()))]) (format "contained ~a/~a" (hash-ref c 'resourceType "?") (hash-ref c 'id "?")))
                (item-facts (hash-ref q 'item '()) ""))
        string<?))

(define (issue-lines outcome)
  (sort (for/list ([i (in-list (hash-ref outcome 'issue '()))]) (format "~a ~a" (hash-ref i 'severity "?") (hash-ref i 'code "?"))) string<?))

;; normal : what an implementation answered (a Questionnaire, an OperationOutcome, a Parameters of
;; both) or #f (it raised) -> Assembled
(define (normal answer)
  (match answer
    [#f (hasheq 'outcome "raised" 'facts '() 'issues '())]
    [(hash-table ('resourceType "Questionnaire") _ ...) (hasheq 'outcome "assembled" 'facts (questionnaire-facts answer) 'issues '())]
    [(hash-table ('resourceType "OperationOutcome") _ ...)
     (hasheq 'outcome (if (for/or ([i (in-list (hash-ref answer 'issue '()))]) (member (hash-ref i 'severity "error") '("error" "fatal"))) "refused" "assembled")
             'facts '() 'issues (issue-lines answer))]
    [(hash-table ('resourceType "Parameters") _ ...)
     (define parts (map (lambda (p) (hash-ref p 'resource (hasheq))) (hash-ref answer 'parameter '())))
     (define q (findf (lambda (r) (equal? (hash-ref r 'resourceType #f) "Questionnaire")) parts))
     (define oo (findf (lambda (r) (equal? (hash-ref r 'resourceType #f) "OperationOutcome")) parts))
     (hasheq 'outcome (if q "assembled" "refused") 'facts (if q (questionnaire-facts q) '()) 'issues (if oo (issue-lines oo) '()))]
    [_ (hasheq 'outcome "raised" 'facts '() 'issues '())]))

;; ---- this toolkit's answers -------------------------------------------------------------------------
(define (assembled-here c)
  (parameterize ([current-data-source (resources->data-source (acase-library c))])
    (apply-operation/outcome "Questionnaire/$assemble" (acase-root c))))

(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "ask" node-modules) (ask! node-modules)]
    [(list)
     (define truth (kept-truth))
     (printf "~a cases~a\n" (length (cases)) (if truth "" "; the reference's answers are not kept (ask NODE_MODULES)"))
     (for ([c (in-list (cases))])
       (define there (and truth (hash-ref truth (acase-name c) #f)))
       (define n (and there (normal (hash-ref there 'answer #f))))
       (printf "  ~a~a  ~a\n" (acase-name c)
               (if n (format "  [reference: ~a, ~a facts~a]" (hash-ref n 'outcome) (length (hash-ref n 'facts))
                             (if (null? (hash-ref n 'issues)) "" (format ", ~a" (string-join (hash-ref n 'issues) "; "))))
                   "")
               (acase-about c)))]
    [_ (eprintf "usage: forms-assemble.rkt [ask NODE_MODULES]\n") (exit 2)]))

(module+ test
  (require rackunit)
  (check-true (>= (length (written)) 25))
  (check-false (check-duplicates (map acase-name (cases))))
  ;; a case's forms name their extensions by the guide's own urls
  (define one (case-named "one-child"))
  (check-equal? (hash-ref (car (hash-ref (cadr (hash-ref (acase-root one) 'item)) 'extension)) 'url)
                "http://hl7.org/fhir/uv/sdc/StructureDefinition/sdc-questionnaire-subQuestionnaire")
  (check-equal? (hash-ref (normal (acase-root one)) 'outcome) "assembled")
  (check-not-false (member "item /sub display" (hash-ref (normal (acase-root one)) 'facts)))
  (check-equal? (hash-ref (normal (hasheq 'resourceType "OperationOutcome" 'issue (list (hasheq 'severity "error" 'code "invalid")))) 'outcome)
                "refused")
  (check-equal? (hash-ref (normal #f) 'outcome) "raised"))
