#lang racket/base

;;; tasks.rkt — the material of experiment N (PROTOCOL.md, "a new guide for a new use case"): the
;;; use cases an independent agent wrote (tasks/<slot>/v1 … v3: BRIEF.md, CHANGE.md, cases.json;
;;; dropped.json names the records a second agent decided otherwise, base.json those HL7's
;;; validator refuses against their type alone), the contract, an implementer's prompt for each
;;; arm and version, and its directory.
;;;
;;; Data definitions.
;;; A Slot is a string: a use case's directory under tasks/, and the last step of its canonical.
;;; A Version is 1 | 2 | 3: the use case as first agreed, then after each change.
;;; An Arm is 'L (FHIR Shorthand with this toolkit) | 'G (FHIR JSON with HL7's validator).
;;; A Case is a jsexpr {id, about, change, conforms, why, resource}: a record, whether it meets
;;;   the brief, and whether its verdict rests on what the version changed.

(require racket/file racket/list racket/string racket/runtime-path json)

(provide areas slots versions arms canonical-of tasks-root
         brief change-text all-cases cases sample-case? sample-cases-of held-cases-of
         contract-text task-prompt prepare-stage! guide-dir validator-jar)

(define-runtime-path tasks-root "tasks")
(define-runtime-path try-l "try-l.py")
(define-runtime-path try-g "try-g.py")

(define versions '(1 2 3))
(define arms '(L G))

;; areas : (listof (cons Slot string))   the areas named in the protocol (N's four, then N2's
;; four); the author fills each
(define areas
  '(("dialysis" . "a home haemodialysis programme's records of each dialysis session a patient runs at home")
    ("screening" . "a school nurse's vision and hearing screening of pupils")
    ("wound" . "a community wound-care service's assessments of chronic wounds at each visit")
    ("travel" . "a travel clinic's pre-travel consultations and the vaccines it gives")
    ;; N2 (PROTOCOL.md, "N2: the same, on use cases nobody has seen"): named before their author ran
    ("physio" . "a physiotherapy clinic's treatment sessions and the exercises it prescribes")
    ("donation" . "a blood donation service's donor screening and donations")
    ("pharmacy" . "a community pharmacy's medication reviews with patients")
    ("dental" . "a dental practice's examinations and treatment plans")))

;; slots : -> (listof Slot)   the use cases written so far, in the protocol's order
(define (slots)
  (for/list ([a (in-list areas)] #:when (file-exists? (build-path tasks-root (car a) "v1" "BRIEF.md"))) (car a)))

;; canonical-of : Slot -> string   the guide's canonical base
(define (canonical-of slot) (format "http://example.org/fhir/~a" slot))

;; validator-jar : -> string   HL7's validator_cli.jar (NG_VALIDATOR)
(define (validator-jar)
  (or (getenv "NG_VALIDATOR") (raise-user-error 'new-guide "set NG_VALIDATOR to HL7's validator_cli.jar")))

(define (version-dir slot v) (build-path tasks-root slot (format "v~a" v)))
(define (read-json-file f) (call-with-input-file f read-json))

(define (brief slot v) (file->string (build-path (version-dir slot v) "BRIEF.md")))
(define (change-text slot v) (file->string (build-path (version-dir slot v) "CHANGE.md")))

;; all-cases : Slot Version -> (listof Case)   as the author wrote them, in id order
(define (all-cases slot v)
  (sort (read-json-file (build-path (version-dir slot v) "cases.json")) string<?
        #:key (lambda (c) (hash-ref c 'id))))

;; left-out : Slot Version string -> (listof string)   the ids a file of the version names
(define (left-out slot v file)
  (define f (build-path (version-dir slot v) file))
  (if (file-exists? f) (map (lambda (d) (hash-ref d 'id)) (read-json-file f)) '()))

;; cases : Slot Version -> (listof Case)   without those the second agent decided otherwise and
;; those that are not valid FHIR for their type
(define (cases slot v)
  (define out (append (left-out slot v "dropped.json") (left-out slot v "base.json")))
  (filter (lambda (c) (not (member (hash-ref c 'id) out))) (all-cases slot v)))

;; sample-case? : natural -> boolean   every fifth case, in id order, is shown to implementers
(define (sample-case? index) (zero? (modulo index 5)))
(define (sample-cases-of slot v) (for/list ([c (in-list (cases slot v))] [k (in-naturals)] #:when (sample-case? k)) c))
(define (held-cases-of slot v) (for/list ([c (in-list (cases slot v))] [k (in-naturals)] #:unless (sample-case? k)) c))

;; ---- the contract ------------------------------------------------------------------------------------
;; contract-text : Slot -> string   given word for word to the author, the checker and every implementer
(define (contract-text slot)
  (string-append
   "# What a guide is, and how it is judged\n\n"
   "A guide is a set of FHIR R4 (4.0.1) conformance resources: StructureDefinitions (profiles of resources, and "
   "extensions), ValueSets and CodeSystems. Its canonical base is " (canonical-of slot) ": a profile with the id "
   "`x` has the url " (canonical-of slot) "/StructureDefinition/x, and value sets and code systems are under "
   "/ValueSet/ and /CodeSystem/ in the same way. The brief names each profile's id and each code system's url.\n\n"
   "A record is one FHIR resource as JSON. It says which profile it is held to in `meta.profile`.\n\n"
   "The guide is judged by HL7's FHIR validator (the reference validator), run on FHIR R4 with the guide's resources "
   "loaded, without a terminology server and with `http://example.org/…` urls allowed. A record CONFORMS when the "
   "validator reports no error for it against the profile it claims; warnings and information messages do not count. "
   "A guide is right about a record when the record conforms exactly when it meets the brief.\n\n"
   "What follows from how the judge works:\n"
   "- A code of a code system the guide defines is checked against that code system and against the value set an "
   "element is bound to. A code of an outside system (LOINC, SNOMED CT, UCUM, …) is not looked up: a requirement may "
   "fix such a code as a value (this element is exactly this system and code), and never rests on a code being a "
   "member of an outside value set.\n"
   "- A reference is not followed: what it points to is not read. A reference's `reference` text and `type` can be "
   "constrained.\n"
   "- A record that claims a profile the guide does not define gets no verdict, which counts as a wrong one.\n"
   "- Narrative text, must-support flags and the order of JSON keys are not judged.\n"))

;; ---- an implementer's directory and prompt ----------------------------------------------------------
;; guide-dir : dir -> path
(define (guide-dir work) (build-path work "guide"))

;; sushi-config : Slot -> string   what an FSH project of the guide starts from
(define (sushi-config slot)
  (string-append "id: example.fhir." slot "\ncanonical: " (canonical-of slot) "\nname: " (string-titlecase slot)
                 "Guide\nstatus: draft\nversion: 0.1.0\nfhirVersion: 4.0.1\n"))

;; route-lines : Arm -> string   the lines of the prompt that are the route's
(define (route-lines arm)
  (case arm
    [(L)
     (string-append
      "- guide/: where the guide goes, as FHIR Shorthand (.fsh files); its sushi-config.yaml is there\n"
      "- FSH.md: FHIR Shorthand as the toolkit installed here reads it; `raco fsh check guide` compiles the guide and reports each problem at its line\n"
      "- ./try: compiles guide/ and prints this toolkit's validator's verdict on each record of sample/ (`./try sample/r03.json` for one)\n")]
    [(G)
     (string-append
      "- guide/: where the guide goes, as FHIR JSON, one resource a file (StructureDefinition-<id>.json, ValueSet-<id>.json, CodeSystem-<id>.json); a StructureDefinition needs its differential only\n"
      "- ./try: runs HL7's validator: what it says of each resource of guide/, and its verdict on each record of sample/ (`./try sample/r03.json` for one). It starts anew each time and takes about a minute and a half: give the command a timeout of 300 seconds\n")]))

;; task-prompt : Arm Version -> string   the two arms' prompts differ in `route-lines` and in one
;; clause naming the command an arm may use
(define (task-prompt arm v)
  (string-append
   (if (= v 1)
       (string-append
        "Write the implementation guide for the use case in BRIEF.md: the FHIR R4 conformance resources (profiles, "
        "extensions, value sets, code systems) under which a record that meets the brief is valid and a record that "
        "does not is not.\n\n")
       (string-append
        "The use case has changed. guide/ holds the implementation guide as it was written for the version before; "
        "CHANGE.md says what changed, and BRIEF.md is the brief as it now is. Bring the guide up to the brief: a record "
        "that meets it is valid, a record that does not is not.\n\n"))
   "In this directory:\n"
   "- BRIEF.md: the use case and its requirements\n"
   (if (= v 1) "" "- CHANGE.md: what changed since the version before\n")
   "- CONTRACT.md: what a guide is and how it is judged\n"
   "- sample/: records of this version — some meet the brief and some do not; which is not said\n"
   (route-lines arm)
   "\nThe guide will be judged on other records than the sample's, of the same kinds, by HL7's validator.\n\n"
   "Use only this directory" (if (eq? arm 'L) " and the `raco fsh` command" "")
   " and Python 3's standard library. Read nothing outside it, not the source of any installed software either: "
   "what you are given is what there is. No network, no packages.\n\n"
   "When the guide is written and you have tried it, end with one short line."))

;; copy-tree! : dir dir -> void
(define (copy-tree! from to)
  (make-directory* to)
  (for ([f (in-list (directory-list from))])
    (define src (build-path from f))
    (cond [(directory-exists? src) (copy-tree! src (build-path to f))]
          [else (copy-file src (build-path to f) #t)])))

;; prepare-stage! : Slot Arm Version dir (or/c #f dir) -> void   what a session of a lineage is given:
;; the version's brief, change and sample, the contract, the route's files, and the guide the
;; session before left
(define (prepare-stage! slot arm v work before)
  (make-directory* work)
  (display-to-file (brief slot v) (build-path work "BRIEF.md") #:exists 'truncate)
  (display-to-file (contract-text slot) (build-path work "CONTRACT.md") #:exists 'truncate)
  (when (> v 1) (display-to-file (change-text slot v) (build-path work "CHANGE.md") #:exists 'truncate))
  (make-directory* (build-path work "sample"))
  (for ([c (in-list (sample-cases-of slot v))])
    (call-with-output-file (build-path work "sample" (string-append (hash-ref c 'id) ".json")) #:exists 'truncate
      (lambda (o) (write-json (hash-ref c 'resource) o))))
  (cond [(and before (directory-exists? (guide-dir before))) (copy-tree! (guide-dir before) (guide-dir work))]
        [else (make-directory* (guide-dir work))])
  (case arm
    [(L)
     (unless (file-exists? (build-path (guide-dir work) "sushi-config.yaml"))
       (display-to-file (sushi-config slot) (build-path (guide-dir work) "sushi-config.yaml")))
     (copy-file (collection-file-path "guide.md" "fsh") (build-path work "FSH.md") #t)
     (copy-file try-l (build-path work "try") #t)]
    [(G)
     (display-to-file (string-replace (file->string try-g) "@JAR@" (validator-jar)) (build-path work "try") #:exists 'truncate)])
  (file-or-directory-permissions (build-path work "try") #o755))

(module+ test
  (require rackunit)
  (check-equal? (map car areas) '("dialysis" "screening" "wound" "travel" "physio" "donation" "pharmacy" "dental"))
  (check-equal? (canonical-of "wound") "http://example.org/fhir/wound")
  (check-equal? (filter sample-case? (range 11)) '(0 5 10))
  ;; the two arms' prompts differ in the route's lines and the one clause
  (let* ([lines (lambda (s) (string-split s "\n"))] [l (task-prompt 'L 1)] [g (task-prompt 'G 1)])
    (check-equal? (length (filter (lambda (x) (not (member x (lines g)))) (lines l))) 4)
    (check-equal? (length (filter (lambda (x) (not (member x (lines l)))) (lines g))) 3)
    (check-regexp-match #rx"FHIR Shorthand" l)
    (check-false (regexp-match? #rx"raco|Shorthand" g))
    (check-regexp-match #rx"CHANGE.md says what changed" (task-prompt 'G 2)))
  (check-regexp-match #rx"http://example.org/fhir/travel/StructureDefinition/x" (contract-text "travel")))
