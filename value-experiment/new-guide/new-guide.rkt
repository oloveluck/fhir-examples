#lang racket/base

;;; new-guide.rkt — experiment N of value-experiment/PROTOCOL.md: an implementation guide for a use
;;; case that had none, written in FHIR Shorthand with this toolkit (L) or as FHIR JSON with HL7's
;;; validator (G), through a build and two changes to the use case, each guide judged by HL7's
;;; validator on records an independent agent wrote from the requirements.
;;;
;;;   racket new-guide.rkt author OUT [--slots a,b] [--model M]   an agent writes each use case's
;;;                                   three versions and their records into tasks/<slot>
;;;   racket new-guide.rkt check OUT [--slots a,b] [--model M]    a second agent decides every record
;;;                                   on its own; what it decides otherwise is dropped
;;;   racket new-guide.rkt base OUT    HL7's validator on every record against its type alone; what
;;;                                   it refuses is dropped
;;;   racket new-guide.rkt run OUT [--lineages 4] [--slots a,b] [--arms L,G] [--parallel 3]
;;;                                   [--model M] [--resume]   the lineages: three sessions each
;;;   racket new-guide.rkt score OUT [--parallel 3]   each stage's guide given to HL7's validator
;;;                                   with its version's held-out records
;;;   racket new-guide.rkt report OUT|FILE   the comparison the protocol states
;;;   racket new-guide.rkt misses OUT|FILE   the records half an arm's lineages or more get wrong
;;;   racket new-guide.rkt causes OUT|FILE   the wrong verdicts by what HL7's validator says of them
;;;   racket new-guide.rkt keep OUT FILE     the scored run as one file
;;;
;;; NG_VALIDATOR names HL7's validator_cli.jar.
;;;
;;; Data definitions (tasks.rkt has Slot, Version, Arm, Case).
;;; A Verdict is #t (valid) | #f (invalid) | 'none (the validator did not hold the record to the
;;;   profile it claims, or said nothing of it).
;;; A Lineage is one implementer's guide through the three versions: OUT/<slot>-<arm>-<i>/v1 … v3,
;;;   each the directory its session left, with record.json (the session) and score.json.

(require racket/file racket/list racket/string racket/math racket/port racket/path racket/system racket/runtime-path json
         "tasks.rkt" "../implementers.rkt"
         (only-in "../../agent-bench/run-agent.rkt" run-item in-parallel audit current-resume? read-json-file write-json-file))

(provide verdict-of-outcome outcome-path without-claim author-prompt checker-prompt)

;; ---- HL7's validator, as a process -------------------------------------------------------------------
;; validate! : (listof path) (or/c #f path) path path -> (listof jsexpr)   the validator over the
;; sources, with the guide in `ig` loaded when there is one: its OperationOutcomes (none when it
;; wrote no output)
(define (validate! sources ig out log)
  (when (file-exists? out) (delete-file out))
  (define env (environment-variables-copy (current-environment-variables)))
  (environment-variables-set! env #"JAVA_TOOL_OPTIONS" #"")
  (with-output-to-file log #:exists 'truncate
    (lambda ()
      (parameterize ([current-error-port (current-output-port)] [current-environment-variables env])
        (apply system* (find-executable-path "java") "-jar" (validator-jar)
               (append (map path->string sources)
                       (list "-version" "4.0.1")
                       (if ig (list "-ig" (path->string ig)) '())
                       (list "-tx" "n/a" "-allow-example-urls" "true" "-output" (path->string out)))))))
  (cond [(not (file-exists? out)) '()]
        [else
         (define result (read-json-file out))
         (if (equal? (hash-ref result 'resourceType #f) "Bundle")
             (map (lambda (e) (hash-ref e 'resource)) (hash-ref result 'entry '()))
             (list result))]))

;; outcome-path : jsexpr -> (or/c #f string)   the file an OperationOutcome of the validator is about
(define (outcome-path oo)
  (for/or ([e (in-list (hash-ref oo 'extension '()))])
    (and (regexp-match? #rx"operationoutcome-file" (hash-ref e 'url "")) (hash-ref e 'valueString #f))))

(define (issue-text i) (let ([d (hash-ref i 'details #f)]) (or (and (hash? d) (hash-ref d 'text #f)) (hash-ref i 'diagnostics ""))))
(define (error-issue? i) (and (member (hash-ref i 'severity #f) '("error" "fatal")) #t))

;; verdict-of-outcome : jsexpr -> Verdict
(define (verdict-of-outcome oo)
  (define issues (hash-ref oo 'issue '()))
  (cond [(ormap (lambda (i) (regexp-match? #rx"has not been checked because it could not be found" (issue-text i))) issues) 'none]
        [else (not (ormap error-issue? issues))]))

;; without-claim : jsexpr -> jsexpr   the record claiming no profile (an emptied `meta` left out)
(define (without-claim resource)
  (define m (hash-ref resource 'meta #f))
  (define rest (and (hash? m) (hash-remove m 'profile)))
  (cond [(not rest) resource]
        [(zero? (hash-count rest)) (hash-remove resource 'meta)]
        [else (hash-set resource 'meta rest)]))

;; ---- the tasks: written by one agent, decided again by another ---------------------------------------
(define authoring-tools '("Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep"))
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))

;; author-prompt : Slot string -> string
(define (author-prompt slot area)
  (string-append
   "You are writing the material of an experiment in which developers write a FHIR implementation guide for a new use "
   "case and then keep it up to date as the use case changes. Only the files you write count. Work only in this "
   "directory; you may use python3 (standard library) to generate and to check files.\n\n"
   "The use case: " area ". Design it as a small real service would need it: what its staff record, and the rules "
   "their records must meet. State it completely enough that two developers working apart write guides that agree on "
   "every record.\n\n"
   "Write it in three versions, v1 to v3, as it might change over a year:\n"
   "- v1: the use case as first agreed.\n"
   "- v2: a new REQUIRED data item is added to one kind of record.\n"
   "- v3: a coded list changes (codes added and one withdrawn), or how many of an item may be given changes; and a new rule between two items is added.\n"
   "Each version keeps everything of the one before except what its change replaces.\n\n"
   "In every version the use case has:\n"
   "- three or four kinds of record, each a FHIR R4 resource type with a profile id (a session as a Procedure, a reading "
   "as an Observation, …), of at least two different resource types;\n"
   "- for each kind, 6 to 12 data items, each recorded in a named element of the resource (the element as FHIR JSON "
   "names it; for a choice element the one type it takes here, such as valueQuantity), with whether it is required, how "
   "many may be given, and the values it may take;\n"
   "- at least two coded lists whose codes are in code systems of the guide's own: give each code system's url (under "
   "the canonical base, /CodeSystem/<id>) and every code with its display, say which element takes them, and that no "
   "other code is allowed there;\n"
   "- at least one item no element of the resource holds, recorded as an extension: give the extension's url (under the "
   "canonical base, /StructureDefinition/<id>), the type of its value, and where it is carried;\n"
   "- at least one repeating element whose entries are told apart by a code or a system and have requirements of their "
   "own (an Observation's components by their code, identifiers by their system, categories), with which entries are "
   "required;\n"
   "- at least one item fixed to one value (a status, a category, a LOINC or SNOMED CT code given as system and code);\n"
   "- at least three rules between items (if this is given that is required; this time is not before that one; one of "
   "these two and not both; a number within a range).\n"
   "Anything a FHIR profile with FHIRPath invariants can state may be a requirement. Nothing may rest on what the "
   "contract says the judge does not check.\n\n"
   "What a guide is and how one is judged is fixed by this contract, which the developers are given word for word:\n\n"
   "--- CONTRACT.md ---\n" (contract-text slot) "--- end of CONTRACT.md ---\n\n"
   "For each version write a directory (v1, v2, v3) holding:\n\n"
   "1. BRIEF.md — complete and self-contained for its version (never \"as before\"), in the words of the service, for a "
   "developer who knows FHIR: what the service does; each kind of record with its resource type and profile id; a table "
   "of its data items (item, element, required or optional, how many, values); the coded lists in full; the "
   "extensions; the rules between items, numbered. It states requirements: it holds no profile, no FHIR Shorthand and "
   "no StructureDefinition.\n\n"
   "2. CHANGE.md (v2 and v3 only) — what changed since the version before, in a few lines, as a changelog says it.\n\n"
   "3. cases.json — at least 40 records for that version, a JSON array of\n"
   "   {\"id\": \"r01\", \"about\": \"<what it tests, a few words>\", \"change\": false, \"conforms\": true, \"why\": \"\", \"resource\": <the FHIR resource>}\n"
   "   with \"conforms\": false and \"why\": \"<the one requirement it breaks>\" for a record that does not meet the brief.\n"
   "   Every kind of record has cases. About three fifths conform, and between them give every optional item and leave "
   "it out, use every code of every list, and take every branch of every rule. The rest do not conform, each by ONE "
   "fault, and between them break every requirement of the brief at least once: each required item missing, an item "
   "given more times than allowed, a code outside its list, a code of the list under another system, a fixed value "
   "changed, a value of another type than the brief gives (where the resource type itself allows that type: valueString "
   "where the brief says valueQuantity), a required entry of the repeating element missing, the extension missing where "
   "it is required or carrying a value of another type, each rule between items broken.\n"
   "   EVERY record, conforming or not, is valid FHIR R4 for its resource type on its own: only elements the type has, "
   "values of the right JSON shape, the elements FHIR itself requires present, and the codes of FHIR's own required "
   "value sets (a status and the like) right. A fault is against the brief, never against FHIR.\n"
   "   Every record has resourceType, an id, and meta.profile holding the one profile it is held to.\n"
   "   In v2 and v3 at least 10 cases have \"change\": true: a guide still written for the version before would judge them wrongly.\n"
   "   Ids are r01, r02, … in an order that mixes the kinds of record and the faults (every fifth record is shown to the "
   "developers as a sample, without its verdict).\n\n"
   "Generate the records with a Python script you keep in the directory (make_cases.py), and check that every "
   "cases.json parses, its ids are unique and each resource claims a profile under the canonical base. When the three "
   "directories are complete, end with one short line."))

;; checker-prompt : -> string
(define (checker-prompt)
  (string-append
   "You are checking test material. This directory holds three versions (v1 to v3) of a use case for a FHIR "
   "implementation guide. Each version has BRIEF.md (the requirements) and records.json (records: a JSON array of "
   "{\"id\", \"resource\"}). CONTRACT.md says what a guide is and how one is judged.\n\n"
   "For every record of every version, decide for yourself whether it meets that version's brief: whether a guide "
   "that states the brief exactly, judged as the contract says, finds it valid. Nobody has told you the answers. Use "
   "python3 (standard library) where it helps.\n\n"
   "Write, in each version's directory, verdicts.json: a JSON array with one object for each record,\n"
   "  {\"id\": …, \"conforms\": true}   when it meets the brief,\n"
   "  {\"id\": …, \"conforms\": false, \"reason\": \"<the requirement it breaks>\"}   when it does not,\n"
   "  {\"id\": …, \"conforms\": \"undecided\", \"reason\": \"<why>\"}   when the brief and the contract do not decide it, or "
   "when the record is not valid FHIR R4 for its resource type on its own.\n\n"
   "Work only in this directory. When the three verdicts.json files are written, end with one short line."))

(define (ensure-clean-directory! d) (when (directory-exists? d) (delete-directory/files d)) (make-directory* d))

;; author! : Slot dir model -> void   the agent's three versions, put under tasks/<slot>
(define (author! slot out model)
  (define work (build-path out (format "author-~a" slot)))
  (define rec (run-item (format "author-~a" slot) (author-prompt slot (cdr (assoc slot areas))) work model authoring-tools
                        #:builtin builtin #:timeout 5400 #:max-turns 250))
  (define dest (build-path tasks-root slot))
  (ensure-clean-directory! dest)
  (for ([v (in-list versions)])
    (define from (build-path work (format "v~a" v)))
    (define to (build-path dest (format "v~a" v)))
    (make-directory* to)
    (for ([n (in-list '("BRIEF.md" "CHANGE.md" "cases.json"))] #:when (file-exists? (build-path from n)))
      (copy-file (build-path from n) (build-path to n))))
  (make-directory* (build-path dest "author"))
  (for ([f (in-list (find-files (lambda (p) (regexp-match? #rx"[.]py$" (path->string p))) work))])
    (copy-file f (build-path dest "author" (regexp-replace* #rx"/" (path->string (find-relative-path (simplify-path work) (simplify-path f))) "-")) #t))
  (printf "~a: ~as, ~a input tokens, ~a turns; records ~a\n" slot (hash-ref rec 'seconds) (hash-ref rec 'input_tokens) (hash-ref rec 'turns)
          (for/list ([v (in-list versions)]) (with-handlers ([exn:fail? (lambda (e) 'missing)]) (length (all-cases slot v)))))
  (flush-output))

;; check! : Slot dir model -> void   the second agent's verdicts; tasks/<slot>/v<k>/dropped.json
;; names each record it decided otherwise, or did not decide
(define (check! slot out model)
  (define work (build-path out (format "check-~a" slot)))
  (define (prepare)
    (display-to-file (contract-text slot) (build-path work "CONTRACT.md") #:exists 'truncate)
    (for ([v (in-list versions)])
      (define d (build-path work (format "v~a" v)))
      (make-directory* d)
      (display-to-file (brief slot v) (build-path d "BRIEF.md") #:exists 'truncate)
      (write-json-file (build-path d "records.json")
                       (for/list ([c (in-list (all-cases slot v))]) (hasheq 'id (hash-ref c 'id) 'resource (hash-ref c 'resource))))))
  (define rec (run-item (format "check-~a" slot) (checker-prompt) work model authoring-tools
                        #:prepare prepare #:builtin builtin #:timeout 5400 #:max-turns 250))
  (for ([v (in-list versions)])
    (define f (build-path work (format "v~a" v) "verdicts.json"))
    (define verdicts (if (file-exists? f) (with-handlers ([exn:fail? (lambda (_) '())]) (read-json-file f)) '()))
    (define by-id (for/hash ([x (in-list (if (list? verdicts) verdicts '()))] #:when (hash? x)) (values (hash-ref x 'id #f) x)))
    (define dropped
      (for/list ([c (in-list (all-cases slot v))]
                 #:unless (let ([x (hash-ref by-id (hash-ref c 'id) #f)]) (and x (eq? (hash-ref x 'conforms 'none) (hash-ref c 'conforms)))))
        (hasheq 'id (hash-ref c 'id) 'about (hash-ref c 'about "") 'author (hash-ref c 'conforms) 'why (hash-ref c 'why "")
                'checker (or (hash-ref by-id (hash-ref c 'id) #f) "no verdict"))))
    (define dir (build-path tasks-root slot (format "v~a" v)))
    (write-json-file (build-path dir "verdicts.json") (if (list? verdicts) verdicts '()))
    (write-json-file (build-path dir "dropped.json") dropped)
    (printf "~a v~a: ~a records, ~a dropped by the second agent\n" slot v (length (all-cases slot v)) (length dropped)))
  (printf "~a: checked in ~as, ~a input tokens\n" slot (hash-ref rec 'seconds) (hash-ref rec 'input_tokens))
  (flush-output))

;; base! : dir -> void   every record of every use case, its claim taken out, judged by HL7's
;; validator against its resource type alone; tasks/<slot>/v<k>/base.json names those it refuses
(define (base! out)
  (define dir (build-path out "base"))
  (ensure-clean-directory! dir)
  (define (name slot v c) (format "~a-v~a-~a" slot v (hash-ref c 'id)))
  (for* ([slot (in-list (slots))] [v (in-list versions)] [c (in-list (all-cases slot v))])
    (write-json-file (build-path dir (string-append (name slot v c) ".json")) (without-claim (hash-ref c 'resource))))
  (define outcomes (validate! (list dir) #f (build-path out "base.json") (build-path out "base.log")))
  (define by-name
    (for/hash ([oo (in-list outcomes)] #:when (outcome-path oo))
      (values (regexp-replace #rx"[.]json$" (path->string (file-name-from-path (outcome-path oo))) "") oo)))
  (for* ([slot (in-list (slots))] [v (in-list versions)])
    (define refused
      (for/list ([c (in-list (all-cases slot v))]
                 #:unless (let ([oo (hash-ref by-name (name slot v c) #f)]) (and oo (eq? (verdict-of-outcome oo) #t))))
        (define oo (hash-ref by-name (name slot v c) #f))
        (hasheq 'id (hash-ref c 'id) 'conforms (hash-ref c 'conforms)
                'errors (if oo (map issue-text (filter error-issue? (hash-ref oo 'issue '()))) '("no verdict")))))
    (write-json-file (build-path tasks-root slot (format "v~a" v) "base.json") refused)
    (define kept (cases slot v))
    (printf "~a v~a: ~a records, ~a not valid FHIR for their type; ~a kept (~a conform, ~a do not; ~a shown, ~a held out; ~a held out that turn on the change)\n"
            slot v (length (all-cases slot v)) (length refused) (length kept)
            (count (lambda (c) (hash-ref c 'conforms)) kept) (count (lambda (c) (not (hash-ref c 'conforms))) kept)
            (length (sample-cases-of slot v)) (length (held-cases-of slot v))
            (count (lambda (c) (eq? (hash-ref c 'change #f) #t)) (held-cases-of slot v)))))

;; ---- run: a lineage's three sessions ----------------------------------------------------------------
(define (allowed arm)
  (append '("Bash(./try:*)" "Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)"
            "Bash(wc:*)" "Bash(diff:*)" "Read" "Write" "Edit" "Glob" "Grep")
          (if (eq? arm 'L) '("Bash(raco fsh:*)") '())))

;; what a session's commands must not name: the network's tools, where the material came from, and
;; (for G) the toolkit
(define (forbidden arm)
  (append '("pip " "curl" "wget" "git clone" "github" "/home/" "fhir-examples" "value-experiment" "new-guide")
          (if (eq? arm 'G) '("raco " "racket") '())))

(define (lineage-id slot arm i) (format "~a-~a-~a" slot arm i))
(define (stage-dir out slot arm i v) (build-path out (lineage-id slot arm i) (format "v~a" v)))

;; guide-sources : dir -> (listof path)   the files of a stage's guide
(define (guide-sources work)
  (define g (guide-dir work))
  (if (directory-exists? g)
      (sort (find-files (lambda (p) (regexp-match? #rx"[.](fsh|json)$" (path->string p))) g) string<? #:key path->string)
      '()))

;; run-stage! : dir Slot Arm natural Version model -> void   one session of a lineage
(define (run-stage! out slot arm i v model)
  (define work (stage-dir out slot arm i v))
  (define before (and (> v 1) (stage-dir out slot arm i (sub1 v))))
  (define id (format "~a-v~a" (lineage-id slot arm i) v))
  (define rec
    (run-item id (task-prompt arm v) work model (allowed arm)
              #:prepare (lambda () (prepare-stage! slot arm v work before))
              #:builtin builtin #:timeout 3000 #:max-turns 100))
  (define bad (audit rec (forbidden arm)))
  (unless (null? bad) (display-lines-to-file bad (build-path work "AUDIT") #:exists 'truncate))
  (printf "~a ~as in ~a out ~a turns ~a~a~a\n" id (hash-ref rec 'seconds) (hash-ref rec 'input_tokens)
          (hash-ref rec 'output_tokens) (hash-ref rec 'turns)
          (if (null? (guide-sources work)) "  NO guide" "") (if (null? bad) "" "  AUDIT"))
  (flush-output))

(define (run-lineage! out slot arm i model)
  (for ([v (in-list versions)]) (run-stage! out slot arm i v model)))

;; lineages : dir -> (listof (list Slot Arm natural))   the lineages a run holds
(define (lineages out)
  (for*/list ([slot (in-list (slots))] [arm (in-list arms)] [i (in-range 1 100)]
              #:when (directory-exists? (build-path out (lineage-id slot arm i))))
    (list slot arm i)))

;; ---- score: each stage's guide, judged by HL7's validator on the held-out records ---------------------
;; records-dir! : dir Slot Version -> path   the version's held-out records as files, written once
(define (records-dir! out slot v)
  (define d (build-path out "_records" (format "~a-v~a" slot v)))
  (unless (directory-exists? d)
    (make-directory* d)
    (for ([c (in-list (held-cases-of slot v))])
      (write-json-file (build-path d (string-append (hash-ref c 'id) ".json")) (hash-ref c 'resource))))
  d)

;; quietly : (-> any) -> string   what a command printed
(define (quietly thunk)
  (with-output-to-string (lambda () (parameterize ([current-error-port (current-output-port)]) (thunk)))))

;; compiled-guide! : dir Arm -> (or/c #f path)   the stage's guide as FHIR JSON files in one
;; directory: L's compiled by this toolkit, G's as written; #f when there is none
(define (compiled-guide! work arm)
  (define dest (build-path work ".score" "guide"))
  (ensure-clean-directory! dest)
  (case arm
    [(L) (display-to-file
          (quietly (lambda () (system* (find-executable-path "raco") "fsh" (path->string (guide-dir work)) "-o" (path->string dest))))
          (build-path work ".score" "compile.log") #:exists 'truncate)]
    [(G) (for ([f (in-list (guide-sources work))] [k (in-naturals)])
           (copy-file f (build-path dest (format "~a-~a" k (path->string (file-name-from-path f)))) #t))])
  (and (pair? (directory-list dest)) dest))

;; toolkit-verdicts : dir path (listof Case) -> (hash id Verdict)   this toolkit's validator on the
;; held-out records, the guide packed as `./try` packs it ('none when it does not pack or answer):
;; one process a guide (toolkit-verdicts.rkt)
(define-runtime-path verdicts-script "toolkit-verdicts.rkt")
(define (toolkit-verdicts work records held)
  (define package (build-path work ".score" "guide.tgz"))
  (when (file-exists? package) (delete-file package))
  (quietly (lambda () (system* (find-executable-path "raco") "fsh" (path->string (guide-dir work)) "--pack" (path->string package))))
  (define said
    (cond [(not (file-exists? package)) (hasheq)]
          [else
           (define text
             (with-output-to-string
               (lambda ()
                 (parameterize ([current-error-port (open-output-nowhere)])
                   (system* (find-executable-path "racket") (path->string verdicts-script) (path->string package) (path->string records))))))
           (with-handlers ([exn:fail? (lambda (_) (hasheq))]) (let ([j (string->jsexpr text)]) (if (hash? j) j (hasheq))))]))
  (for/hash ([c (in-list held)])
    (define id (hash-ref c 'id))
    (values id (json->verdict (hash-ref said (string->symbol id) (json-null))))))

(define (verdict->json v) (if (eq? v 'none) (json-null) v))
(define (json->verdict v) (if (boolean? v) v 'none))

;; score-stage! : dir Slot Arm natural Version -> void
(define (score-stage! out slot arm i v)
  (define work (stage-dir out slot arm i v))
  (define held (held-cases-of slot v))
  (define records (records-dir! out slot v))
  (define guide (and (directory-exists? work) (compiled-guide! work arm)))
  (define outcomes
    (if guide
        (validate! (list records guide) guide (build-path work ".score" "hl7.json") (build-path work ".score" "hl7.log"))
        '()))
  (define (in-dir? oo dir) (let ([p (outcome-path oo)]) (and p (equal? (path->string (simplify-path (path-only p))) (path->string (simplify-path (path->directory-path dir)))))))
  (define by-id
    (for/hash ([oo (in-list outcomes)] #:when (in-dir? oo records))
      (values (regexp-replace #rx"[.]json$" (path->string (file-name-from-path (outcome-path oo))) "") oo)))
  (define own (if guide (filter (lambda (oo) (in-dir? oo guide)) outcomes) '()))
  (define toolkit (if (and (eq? arm 'L) guide) (toolkit-verdicts work records held) (hash)))
  (write-json-file
   (build-path work "score.json")
   (hasheq 'slot slot 'arm (symbol->string arm) 'lineage i 'version v
           'guide (hasheq 'files (length (guide-sources work)) 'compiled (and guide #t)
                          'resources (length own) 'resources_with_errors (count (lambda (oo) (ormap error-issue? (hash-ref oo 'issue '()))) own))
           'cases (for/hasheq ([c (in-list held)])
                    (define id (hash-ref c 'id))
                    (define oo (hash-ref by-id id #f))
                    (define verdict (if oo (verdict-of-outcome oo) 'none))
                    (values (string->symbol id)
                            (hasheq 'expected (hash-ref c 'conforms) 'verdict (verdict->json verdict)
                                    'right (eq? verdict (hash-ref c 'conforms)) 'change (eq? (hash-ref c 'change #f) #t)
                                    'toolkit (verdict->json (hash-ref toolkit id 'none))
                                    'errors (if oo (take-up-to (map issue-text (filter error-issue? (hash-ref oo 'issue '()))) 3) '()))))))
  (define scored (read-json-file (build-path work "score.json")))
  (printf "~a v~a: ~a of ~a held-out records right~a\n" (lineage-id slot arm i) v
          (count (lambda (c) (hash-ref c 'right)) (hash-values (hash-ref scored 'cases))) (length held)
          (if guide "" "  (no guide)"))
  (flush-output))

(define (take-up-to l n) (take l (min n (length l))))

;; ---- read a scored run ---------------------------------------------------------------------------------
;; A Stage is a jsexpr: a score.json with 'cost, the session's cost.
;; stages : path -> (listof Stage)   a run's directory, or the file kept of one
(define (stages path)
  (cond
    [(directory-exists? path)
     (for*/list ([l (in-list (lineages path))] [v (in-list versions)]
                 [dir (in-value (stage-dir path (car l) (cadr l) (caddr l) v))]
                 #:when (file-exists? (build-path dir "score.json")))
       (define rec (let ([f (build-path dir "record.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
       (hash-set* (read-json-file (build-path dir "score.json"))
                  'cost (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns))])
                          (values k (let ([x (hash-ref rec k 0)]) (if (real? x) x 0))))
                  'audit (file-exists? (build-path dir "AUDIT"))))]
    [else (read-json-file path)]))

;; impls-of : (listof Stage) (Stage Case-jsexpr -> boolean) -> (listof Impl)   the lineages as
;; implementations of their use case over the held-out records `keep?` takes, cost a session's mean
(define (impls-of stages [keep? (lambda (s c) #t)])
  (define groups (group-by (lambda (s) (list (hash-ref s 'slot) (hash-ref s 'arm) (hash-ref s 'lineage))) stages))
  (for/list ([g (in-list groups)])
    (impl (hash-ref (car g) 'slot) (string->symbol (hash-ref (car g) 'arm))
          (for*/hash ([s (in-list g)] [(id c) (in-hash (hash-ref s 'cases))] #:when (keep? s c))
            (values (format "v~a/~a" (hash-ref s 'version) id)
                    (outcome #f (and (hash-ref c 'right) #t) (let ([v (hash-ref c 'verdict)]) (and (boolean? v) (list v))))))
          (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns))])
            (values k (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) g)))))))

;; ---- report --------------------------------------------------------------------------------------------
(define (percent x) (format "~a%" (/ (round (* 1000.0 x)) 10.0)))
(define (points x) (format "~a~a" (if (negative? x) "" "+") (/ (round (* 1000.0 x)) 10.0)))
(define (thousands x) (format "~ak" (/ (round (/ x 100.0)) 10.0)))
(define (two x) (/ (round (* 100.0 x)) 100.0))
(define (padded s n) (string-append s (make-string (max 1 (- n (string-length s))) #\space)))

;; compared : string (listof Impl) -> (values real (cons real real))
(define (compared label impls)
  (define with (filter (lambda (i) (positive? (hash-count (impl-outcomes i)))) impls))
  (define d (difference with 'L 'G))
  (define ci (bootstrap-difference with 'L 'G))
  (define p (permutation-p with 'L 'G))
  (printf "~a L ~a, G ~a: L − G = ~a points (95% interval ~a to ~a; permutation p ~a)\n" (padded label 34)
          (percent (share-right (of-arm with 'L))) (percent (share-right (of-arm with 'G)))
          (points d) (points (car ci)) (points (cdr ci))
          (if (zero? p) "< 0.0001" (format "= ~a" (exact->inexact (/ (round (* 10000 p)) 10000)))))
  (values d ci))

(define (report stages)
  (define impls (impls-of stages))
  (define (of arm) (filter (lambda (s) (equal? (hash-ref s 'arm) (symbol->string arm))) stages))
  (printf "lineages: ~a L, ~a G; sessions ~a; flagged by the audit ~a\n" (length (of-arm impls 'L)) (length (of-arm impls 'G))
          (length stages) (count (lambda (s) (hash-ref s 'audit #f)) stages))
  (printf "held-out records a lineage is judged on: ~a\n\n"
          (string-join (for/list ([u (in-list (units impls))]) (format "~a ~a" u (hash-count (impl-outcomes (car (of-arm impls 'L u)))))) ", "))
  (printf "right over the three stages, each lineage\n")
  (for ([u (in-list (units impls))])
    (printf "  ~a\n" u)
    (for ([a (in-list arms)])
      (define mine (of-arm impls a u))
      (printf "    ~a ~a   ~a   all the same on ~a\n" a
              (string-join (map (lambda (i) (padded (percent (share-right (list i))) 7)) mine) "")
              (padded (percent (share-right mine)) 7) (percent (agreement mine)))))
  (newline)
  (define-values (d ci) (compared "every held-out record" impls))
  (for ([v (in-list versions)])
    (compared (format "  v~a~a" v (if (= v 1) ", the build" ", after a change"))
              (impls-of stages (lambda (s c) (= (hash-ref s 'version) v)))))
  (compared "  records the change decides" (impls-of stages (lambda (s c) (hash-ref c 'change #f))))
  (compared "  records that conform" (impls-of stages (lambda (s c) (hash-ref c 'expected))))
  (compared "  records that do not" (impls-of stages (lambda (s c) (not (hash-ref c 'expected)))))
  (newline)
  (define (whole s) (andmap (lambda (c) (hash-ref c 'right)) (hash-values (hash-ref s 'cases))))
  (define (clean s) (let ([g (hash-ref s 'guide)]) (and (hash-ref g 'compiled) (positive? (hash-ref g 'resources)) (zero? (hash-ref g 'resources_with_errors)))))
  (for ([a (in-list arms)])
    (printf "~a guides right on every held-out record ~a of ~a; whose own resources HL7's validator passes ~a of ~a; no guide ~a\n" a
            (count whole (of a)) (length (of a)) (count clean (of a)) (length (of a))
            (count (lambda (s) (not (hash-ref (hash-ref s 'guide) 'compiled))) (of a))))
  (define (cost a k) (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) (of a))))
  (for ([a (in-list arms)])
    (printf "~a a session: ~a input and ~a output tokens, ~a turns, ~a s\n" a
            (thousands (cost a 'input_tokens)) (thousands (cost a 'output_tokens)) (two (cost a 'turns)) (exact-round (cost a 'seconds))))
  (define ratio (cost-ratio impls 'L 'G 'input_tokens))
  (define ratio-ci (cost-ratio-interval impls 'L 'G 'input_tokens))
  (printf "input tokens: L's are ~a of G's (95% interval ~a to ~a); seconds ~a of G's\n" (two ratio) (two (car ratio-ci)) (two (cdr ratio-ci))
          (two (cost-ratio impls 'L 'G 'seconds)))
  ;; this toolkit's validator beside HL7's, on L's guides
  (define pairs (for*/list ([s (in-list (of 'L))] [c (in-list (hash-values (hash-ref s 'cases)))]
                            #:when (and (boolean? (hash-ref c 'verdict)) (boolean? (hash-ref c 'toolkit))))
                  (cons (hash-ref c 'toolkit) (hash-ref c 'verdict))))
  (printf "L's guides, this toolkit's validator beside HL7's: the same verdict on ~a of ~a records (valid here and not there ~a; the reverse ~a)\n"
          (count (lambda (p) (eq? (car p) (cdr p))) pairs) (length pairs)
          (count (lambda (p) (and (car p) (not (cdr p)))) pairs) (count (lambda (p) (and (cdr p) (not (car p)))) pairs))
  (printf "verdict      ~a\n"
          (cond [(and (> (car ci) 0) (>= d 0.05)) "L is right more often (the protocol's \"significant value\")"]
                [(and (< (cdr ci) 0) (<= d -0.05)) "G is right more often"]
                [(and (>= (car ci) -0.03) (<= (cdr ratio-ci) 2/3)) "L is not worse and costs two thirds or less (the protocol's \"significant value\")"]
                [(> (car ci) 0) "L is right more often, by less than the protocol's 5 points"]
                [(< (cdr ci) 0) "G is right more often, by less than 5 points"]
                [else "no difference shown in being right"])))

;; misses : (listof Stage) -> void   the held-out records half an arm's lineages or more get wrong
(define (misses stages)
  (define by (group-by (lambda (s) (list (hash-ref s 'slot) (hash-ref s 'version))) stages))
  (for ([g (in-list (sort by string<? #:key (lambda (g) (format "~a~a" (hash-ref (car g) 'slot) (hash-ref (car g) 'version)))))])
    (define slot (hash-ref (car g) 'slot)) (define v (hash-ref (car g) 'version))
    (define about (for/hash ([c (in-list (cases slot v))]) (values (hash-ref c 'id) c)))
    (for ([id (in-list (sort (map symbol->string (hash-keys (hash-ref (car g) 'cases))) string<?))])
      (define (wrong a)
        (define mine (filter (lambda (s) (equal? (hash-ref s 'arm) a)) g))
        (cons (count (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) (string->symbol id)) 'right))) mine) (length mine)))
      (define l (wrong "L")) (define gg (wrong "G"))
      (when (or (>= (* 2 (car l)) (max 1 (cdr l))) (>= (* 2 (car gg)) (max 1 (cdr gg))))
        (define c (hash-ref about id (hasheq)))
        (printf "~a v~a ~a  L ~a/~a, G ~a/~a wrong  expected ~a  ~a~a\n" slot v id (car l) (cdr l) (car gg) (cdr gg)
                (if (hash-ref c 'conforms #f) "valid" "invalid") (hash-ref c 'about "")
                (let ([w (hash-ref c 'why "")]) (if (equal? w "") "" (format " — ~a" w))))))))

;; cause-of : string -> string   an error of the validator without what it quotes: the kind of thing it says
(define (cause-of message)
  (define plain
    (regexp-replace* #px"[0-9]+" (regexp-replace* #px"\\([^)]*\\)" (regexp-replace* #px"'[^']*'" message "'…'") "(…)") "N"))
  (substring plain 0 (min 110 (string-length plain))))

;; causes : (listof Stage) -> void   for each arm, the wrong verdicts by what HL7's validator says
;; first (a record that conforms and is refused) or by its silence (one that does not and passes),
;; with the lineages each is in; and, for L, how this toolkit's validator judged the same records
(define (causes stages)
  (for ([arm (in-list '("L" "G"))])
    (define wrong
      (for*/list ([s (in-list stages)] #:when (equal? (hash-ref s 'arm) arm)
                  [(id c) (in-hash (hash-ref s 'cases))] #:unless (hash-ref c 'right))
        (list s id c)))
    (define (kind w)
      (define c (caddr w))
      (cond [(not (boolean? (hash-ref c 'verdict))) "no verdict: the claimed profile was not found"]
            [(hash-ref c 'expected) (string-append "refused though it conforms: " (cause-of (let ([e (hash-ref c 'errors '())]) (if (pair? e) (car e) "?"))))]
            [else "passed though it does not conform"]))
    (printf "~a: ~a wrong verdicts\n" arm (length wrong))
    ;; what the brief says of the records that pass and should not, by its own words
    (define passed (filter (lambda (w) (equal? (kind w) "passed though it does not conform")) wrong))
    (define (reasons)
      (for ([g (in-list (sort (group-by (lambda (w) (reason-of (car w) (cadr w))) passed) > #:key length))])
        (printf "           ~a  ~a\n" (padded (number->string (length g)) 4) (reason-of (car (car g)) (cadr (car g))))))
    (for ([g (in-list (sort (group-by kind wrong) > #:key length))])
      (define lineages (remove-duplicates (map (lambda (w) (format "~a-~a" (hash-ref (car w) 'slot) (hash-ref (car w) 'lineage))) g)))
      (define toolkit (filter (lambda (w) (boolean? (hash-ref (caddr w) 'toolkit))) g))
      (printf "  ~a  ~a~a\n      in ~a\n" (padded (number->string (length g)) 5) (kind (car g))
              (if (and (equal? arm "L") (pair? toolkit))
                  (format "  [this toolkit's validator: right on ~a, wrong on ~a]"
                          (count (lambda (w) (eq? (hash-ref (caddr w) 'toolkit) (hash-ref (caddr w) 'expected))) toolkit)
                          (count (lambda (w) (not (eq? (hash-ref (caddr w) 'toolkit) (hash-ref (caddr w) 'expected)))) toolkit))
                  "")
              (string-join lineages ", "))
      (when (equal? (kind (car g)) "passed though it does not conform") (reasons)))))

;; reason-of : Stage id -> string   why the brief refuses the record (the author's words, numbers
;; left out, so that records refused for one reason are counted together)
(define reasons-kept (make-hash))
(define (reason-of stage id)
  (define key (cons (hash-ref stage 'slot) (hash-ref stage 'version)))
  (define by-id
    (hash-ref! reasons-kept key
               (lambda () (for/hash ([c (in-list (all-cases (car key) (cdr key)))]) (values (hash-ref c 'id) (hash-ref c 'why ""))))))
  (define why (regexp-replace* #px"[0-9]+([.][0-9]+)?" (hash-ref by-id (if (symbol? id) (symbol->string id) id) "?") "N"))
  (format "~a: ~a" (car key) (substring why 0 (min 90 (string-length why)))))

;; ---- command line ---------------------------------------------------------------------------------------
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (usage) (eprintf "usage: racket new-guide.rkt author|check|base|run|score|report|misses|keep OUT …\n") (exit 2))
  (when (< (length args) 2) (usage))
  (define out (cadr args))
  (define chosen (let ([s (option "--slots" #f)]) (and s (string-split s ","))))
  (case (car args)
    [("author")
     (make-directory* out)
     (void (in-parallel 4 (if chosen (filter (lambda (a) (member (car a) chosen)) areas) areas)
                        (lambda (a) (author! (car a) out (option "--model" "opus")))))]
    [("check")
     (void (in-parallel 4 (if chosen (filter (lambda (s) (member s chosen)) (slots)) (slots))
                        (lambda (s) (check! s out (option "--model" "sonnet")))))]
    [("base") (base! out)]
    [("run")
     (define n (string->number (option "--lineages" "4")))
     (define of (map string->symbol (string-split (option "--arms" "L,G") ",")))
     (define model (option "--model" "sonnet"))
     (make-directory* out)
     (define todo (for*/list ([i (in-range 1 (add1 n))] [slot (in-list (or chosen (slots)))] [arm (in-list of)]) (list slot arm i)))
     (parameterize ([current-resume? (and (member "--resume" args) #t)])
       (void (in-parallel (string->number (option "--parallel" "3")) todo
                          (lambda (l) (run-lineage! out (car l) (cadr l) (caddr l) model)))))]
    [("score")
     (define todo (for*/list ([l (in-list (lineages out))] [v (in-list versions)]) (append l (list v))))
     (void (in-parallel (string->number (option "--parallel" "3")) todo
                        (lambda (s) (score-stage! out (car s) (cadr s) (caddr s) (cadddr s)))))]
    [("report") (report (stages out))]
    [("misses") (misses (stages out))]
    [("causes") (causes (stages out))]
    [("keep") (write-json-file (caddr args) (stages out)) (printf "~a stages kept\n" (length (stages out)))]
    [else (usage)]))

(module+ test
  (require rackunit)
  ;; a verdict from the validator's outcome
  (define (oo . issues) (hasheq 'issue (for/list ([i (in-list issues)]) (hasheq 'severity (car i) 'details (hasheq 'text (cdr i))))))
  (check-eq? (verdict-of-outcome (oo (cons "warning" "dom-6"))) #t)
  (check-eq? (verdict-of-outcome (oo (cons "error" "minimum required = 1"))) #f)
  (check-eq? (verdict-of-outcome (oo (cons "warning" "Profile reference 'x' has not been checked because it could not be found, and …"))) 'none)
  (check-equal? (outcome-path (hasheq 'extension (list (hasheq 'url "http://hl7.org/fhir/StructureDefinition/operationoutcome-file" 'valueString "/a/r01.json")))) "/a/r01.json")
  (check-equal? (without-claim (hasheq 'id "a" 'meta (hasheq 'profile '("x")))) (hasheq 'id "a"))
  ;; the author is given the contract word for word and the area; the checker no verdicts
  (check-regexp-match #rx"a school nurse" (author-prompt "screening" (cdr (assoc "screening" areas))))
  (check-regexp-match #rx"http://example.org/fhir/screening/StructureDefinition/x" (author-prompt "screening" "x"))
  (check-regexp-match #rx"Nobody has told you" (checker-prompt))
  ;; lineages as implementations: outcomes by version and record, restricted by a stage or a case
  (let* ([case (lambda (right change) (hasheq 'expected #t 'verdict right 'right right 'change change 'toolkit right))]
         [stage (lambda (arm i v right) (hasheq 'slot "s" 'arm arm 'lineage i 'version v 'guide (hasheq 'compiled #t 'resources 1 'resources_with_errors 0)
                                               'cases (hasheq 'r01 (case right #f) 'r02 (case #t #t)) 'cost (hasheq 'input_tokens 10)))]
         [all (list (stage "L" 1 1 #t) (stage "L" 1 2 #t) (stage "G" 1 1 #f) (stage "G" 1 2 #t))])
    (check-equal? (length (impls-of all)) 2)
    (check-equal? (difference (impls-of all) 'L 'G) 1/4)
    (check-equal? (difference (impls-of all (lambda (s c) (= (hash-ref s 'version) 1))) 'L 'G) 1/2)
    (check-equal? (difference (impls-of all (lambda (s c) (hash-ref c 'change))) 'L 'G) 0)))
