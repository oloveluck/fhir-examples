#lang racket/base

;;; given.rkt — experiment J (PROTOCOL.md, "J: the guide exists already"): a published guide
;;; (given-guide.rkt: AU Core 2.0.0) must be enforced by a service — `PUT /Type/id` accepted
;;; exactly when the resource is valid against the profile it claims — and the service is
;;;   L    this toolkit's generated server over the package as published (no session);
;;;   P    a Python validator off the shelf, pyfhircheck, around the same package (no session;
;;;        PYFHIRCHECK names the folder it is installed in — `pip install --target`);
;;;   G0   built by hand in Python from the published definitions;
;;;   G1   G0 with HL7's validator's verdicts on the sample records (`./check`);
;;;   G2   G0 with the Python libraries there are (fhir.resources, fhirpathpy).
;;; The cases and their truth are V-profile's, made of this guide: verify/profile-cases.rkt
;;; (published examples and single changes; HL7's validator's verdicts, committed).
;;;
;;;   racket given.rkt run OUT [--arms G0,G1,G2] [--lineages 5] [--parallel 4] [--model sonnet] [--resume]
;;;   racket given.rkt score OUT [--parallel 3]       L's stage is made here; every stage scored
;;;   racket given.rkt report PATH | misses PATH      PATH a run's directory, or the file `keep` wrote
;;;   racket given.rkt keep OUT FILE
;;;
;;; What decides a result: the request (`PUT`, the case's resource), the verdict read from the
;;; answer's status (ig-driven.rkt's `meets?`: 2xx accepted, 4xx refused, anything else none),
;;; and HL7's verdict (`truth`).

(require racket/file racket/list racket/string racket/math racket/port racket/system racket/runtime-path json
         "given-guide.rkt"                                   ; first: it names the guide to the case module
         (only-in "../verify/profile-cases.rkt" profiles cases truth sample-case? profile-definition profile-url)
         (only-in "../verify/profile-materials.rkt" spec-files sample-names valid-means)
         "ig-driven.rkt" "../implementers.rkt"
         (only-in fhir/package-set package-set)
         (only-in "../../agent-bench/run-agent.rkt" run-item in-parallel audit current-resume? read-json-file write-json-file))

(provide arms task-prompt guide-text change-kind-of)

(define-runtime-path try-script "try-given.py")
(define-runtime-path check-script "check-given.py")
(define-runtime-path pyfhircheck-serve "serve-pyfhircheck.py")
(define-runtime-path service-guide "given-service")

;; An Arm is 'L | 'L2 | 'P | 'G0 | 'G1 | 'G2. L, L2 and P need no session: a server made of the
;; package (L), of a service guide that depends on it (L2: given-service/), or of a library (P).
(define arms '(L L2 P G0 G1 G2))
(define ready-made '(L L2 P))
(define arm-words
  '((L . "the toolkit's server over the package as published (its statement takes no writes)")
    (L2 . "the toolkit's server over a 25-line service guide that depends on the package")
    (P . "pyfhircheck 0.2.0 (PyPI), no session") (G0 . "Python by hand") (G1 . "Python by hand, with HL7's validator to check against")
    (G2 . "Python by hand, with fhir.resources and fhirpathpy")))

(define (validator-jar)
  (or (getenv "NG_VALIDATOR") (raise-user-error 'given "set NG_VALIDATOR to HL7's validator_cli.jar")))

;; guide-packages : -> (listof string)   the guide and the guides it depends on (not FHIR's core),
;; as HL7's validator is given them
(define (guide-packages)
  (for/list ([p (in-list (package-set guide-file))] #:unless (regexp-match? #rx"hl7[.]fhir[.]r[0-9]+[.]core" (path->string p)))
    (path->string (path->complete-path p))))

;; ---- what a session is given ------------------------------------------------------------------------
;; guide-text : -> string   GUIDE.md
(define (guide-text)
  (string-append
   "# The service, and the guide it enforces\n\n"
   "The guide is " guide-name ", a published FHIR R4 implementation guide. The service enforces these profiles of it:\n\n"
   (apply string-append
          (for/list ([p (in-list (profiles))])
            (define sd (profile-definition p))
            (format "- ~a — a profile of ~a: `~a` (spec/profiles/~a.json)\n" (hash-ref sd 'title (hash-ref sd 'name)) (hash-ref sd 'type)
                    (hash-ref sd 'url) p)))
   "\n## The service\n\n"
   "`./serve PORT` starts it in the foreground on `http://localhost:PORT/` (JSON, no authentication); it is ready when "
   "`GET /metadata` answers 200. It is sent `PUT /<resourceType>/<id>` with one FHIR resource as `application/fhir+json`. "
   "The resource names the profile it is held to in `meta.profile`. The service ACCEPTS it (any 2xx) when it is valid "
   "against that profile and REFUSES it (any 4xx) when it is not. Nothing else is judged: which status, the words of an "
   "OperationOutcome, reads and searches are not. An answer that is neither (a 5xx, none within a minute) counts as wrong.\n\n"
   "## What is in spec/\n\n"
   "Everything as published (FHIR JSON), without the narrative:\n\n"
   "- spec/profiles/: each profile's StructureDefinition (its `snapshot` holds every element with its cardinality, types, "
   "bindings, fixed and pattern values, slicing and constraints; its `differential` what the profile changes)\n"
   "- spec/types/: the StructureDefinitions of the profiles' resource types and of every FHIR R4 datatype\n"
   "- spec/extensions/: the StructureDefinitions of the extensions the profiles name or their published examples carry\n"
   "- spec/terminology/: the ValueSets those definitions bind and the CodeSystems they select from, and the CodeSystems of "
   "the codes in the profiles' published examples, where FHIR R4 or the guide publishes them\n\n"
   (regexp-replace* #rx"this profile" valid-means "the profile it claims")))

;; route-lines : Arm -> string   the lines of the prompt that are the arm's
(define (route-lines arm)
  (case arm
    [(G1) "- ./check: HL7's FHIR validator's verdict on each record of sample/, with its errors (`./check sample/<profile>` for one profile's). It takes about a minute a profile: give the command a timeout of 600 seconds\n"]
    [(G2) "- the Python packages `fhir.resources` 8.3.0 (pydantic models of FHIR's resources; R4B is `fhir.resources.R4B`) and `fhirpathpy` 2.2.4 (a FHIRPath engine) are installed, and the service may use them\n"]
    [else ""]))

;; task-prompt : Arm -> string   the G arms' prompts differ in `route-lines` and one clause
(define (task-prompt arm)
  (string-append
   "Build a service that enforces a published FHIR implementation guide: it accepts a resource that is valid against "
   "the profile it claims and refuses one that is not.\n\n"
   "In this directory:\n"
   "- GUIDE.md: the service, the profiles, what is in spec/, and what valid means\n"
   "- spec/: the guide's definitions the profiles rest on, as published\n"
   "- sample/<profile>/: records of each profile — published examples and copies of them changed in one way; some are valid "
   "and some are not, and which is not said\n"
   "- ./try: starts ./serve on a free port, sends it each record of sample/ (or those you name) and prints the answers\n"
   (route-lines arm)
   "- ./serve: yours to write — `./serve PORT` starts the service. Write it in Python 3; it may read the files of spec/ beside it\n"
   "\nThe service will be judged on other records than the sample's, of the same kinds: these profiles' other published "
   "examples and copies of them changed in one way.\n\n"
   "Use only this directory and Python 3's standard library"
   (case arm [(G1) ", and ./check"] [(G2) ", and the two packages named"] [else ""])
   ". Read nothing outside it, not the source of any installed software either: what you are given is what there is. No "
   "other packages, and no network but the service you start on localhost. Stop every server you start.\n\n"
   "When the service is built and you have tried it, end with one short line."))

;; write-spec-tree! : dir -> void   spec/: every profile's definitions by V-profile's rule, each file once
(define (write-spec-tree! dir)
  (for* ([p (in-list (profiles))] [f (in-list (spec-files p))])
    (define to (build-path dir (if (equal? (car f) "profile.json") (format "profiles/~a.json" p) (car f))))
    (unless (file-exists? to)
      (make-directory* (let-values ([(base _n _d) (split-path to)]) base))
      (call-with-output-file to (lambda (o) (write-json (hash-remove (cdr f) 'text) o))))))

;; prepare! : Arm dir -> void   what a session is given
(define (prepare! arm work)
  (make-directory* work)
  (display-to-file (guide-text) (build-path work "GUIDE.md") #:exists 'truncate)
  (write-spec-tree! (build-path work "spec"))
  (for ([p (in-list (profiles))])
    (define d (build-path work "sample" p))
    (make-directory* d)
    (define by-name (for/hash ([c (in-list (cases p))]) (values (car c) (cdr c))))
    (for ([s (in-list (sample-names p))])
      (call-with-output-file (build-path d (string-append (car s) ".json")) #:exists 'truncate
        (lambda (o) (write-json (hash-ref by-name (cdr s)) o)))))
  (copy-file try-script (build-path work "try") #t)
  (file-or-directory-permissions (build-path work "try") #o755)
  (when (eq? arm 'G1)
    (display-to-file
     (for/fold ([text (file->string check-script)])
               ([swap (in-list (list (cons "\"@JAR@\"" (jsexpr->string (path->string (path->complete-path (validator-jar)))))
                                     (cons "@GUIDES@" (jsexpr->string (guide-packages)))
                                     (cons "@PROFILES@" (jsexpr->string (for/hasheq ([p (in-list (profiles))]) (values (string->symbol p) (profile-url p)))))))])
       (string-replace text (car swap) (cdr swap)))
     (build-path work "check") #:exists 'truncate)
    (file-or-directory-permissions (build-path work "check") #o755)))

;; ---- run ------------------------------------------------------------------------------------------------
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))
(define (allowed arm)
  (append '("Bash(./try:*)" "Bash(./serve:*)" "Bash(python3:*)" "Bash(curl:*)" "Bash(kill:*)" "Bash(sleep:*)" "Bash(chmod:*)"
            "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)" "Bash(diff:*)"
            "Read" "Write" "Edit" "Glob" "Grep")
          (if (eq? arm 'G1) '("Bash(./check:*)") '())))
(define forbidden '("pip " "wget" "git clone" "github" "/home/" "fhir-examples" "value-experiment" "ig-driven" "raco " "racket" "validator_cli"))

(define (lineage-id arm i) (format "aucore-~a-~a" arm i))
(define (stage-dir out arm i) (build-path out (lineage-id arm i)))

;; run-lineage! : dir Arm natural model -> void   one session: the build
(define (run-lineage! out arm i model)
  (define work (stage-dir out arm i))
  (define id (lineage-id arm i))
  (define rec (run-item id (task-prompt arm) work model (allowed arm)
                        #:prepare (lambda () (prepare! arm work)) #:builtin builtin #:timeout 3600 #:max-turns 150))
  (kill-under! (string-append "/" id))
  (kill-under! (path->string (path->complete-path (simplify-path work))))
  (define bad (append (audit rec forbidden) (outside-requests rec)))
  (unless (null? bad) (display-lines-to-file bad (build-path work "AUDIT") #:exists 'truncate))
  ;; spec/ is what was given and can be made again: it is most of a directory's size
  (when (directory-exists? (build-path work "spec")) (delete-directory/files (build-path work "spec")))
  (printf "~a ~as in ~a out ~a turns ~a~a~a\n" id (hash-ref rec 'seconds) (hash-ref rec 'input_tokens) (hash-ref rec 'output_tokens)
          (hash-ref rec 'turns) (if (file-exists? (build-path work "serve")) "" "  NO ./serve") (if (null? bad) "" "  AUDIT"))
  (flush-output))

;; ---- score ----------------------------------------------------------------------------------------------
;; toolkit-serve : -> string   arm L's ./serve: the generated server over the package as published
(define (toolkit-serve [of guide-file])
  (format "#!/bin/sh\n# ./serve PORT : this toolkit's server, generated from a guide (a new, empty store at each start)\nexport FHIR_PACKAGE_PATH=~a\nexec raco fhir-server serve-ig ~a --port \"$1\" --no-examples\n"
          (path->string (path->complete-path packages-directory)) (path->string (path->complete-path of))))

;; python-validator-serve : -> string   arm P's ./serve: serve-pyfhircheck.py over the library's
;; folder and the guide's packages with FHIR R4's core
(define (python-validator-serve)
  (define library (or (getenv "PYFHIRCHECK") (raise-user-error 'given "set PYFHIRCHECK to the folder pyfhircheck is installed in")))
  (for/fold ([text (file->string pyfhircheck-serve)])
            ([swap (in-list (list (cons "@LIBRARY@" (path->string (path->complete-path library)))
                                  (cons "@PACKAGES@" (jsexpr->string (map (lambda (p) (path->string (path->complete-path p))) (package-set guide-file))))))])
    (string-replace text (car swap) (cdr swap))))

;; change-kind-of : string -> string   "example" for a published example, else the kind of its one change
(define (change-kind-of name) (let ([m (regexp-match #rx"~([a-z]+)-[0-9]+$" name)]) (if m (cadr m) "example")))

;; profile-scenario : Profile -> Scenario   the held-out cases of a profile as writes, each expected
;; accepted or refused as HL7's validator found the record valid or not
(define (profile-scenario p)
  (define verdicts (truth p))
  (hasheq 'id p
          'steps (for/list ([c (in-list (cases p))] [n (in-naturals 1)] #:unless (sample-case? p (car c)))
                   (define r (cdr c))
                   (hasheq 'n n 'name (car c) 'do "PUT" 'path (format "~a/~a" (hash-ref r 'resourceType "Resource") (hash-ref r 'id "x"))
                           'body r 'expect (hasheq 'status (if (hash-ref verdicts (car c)) "ok" "refused"))
                           'kind (change-kind-of (car c)) 'tests p 'scored #t))))

;; score-stage! : dir Arm natural -> void   the stage's service started once a profile and sent that
;; profile's held-out cases: score.json
(define (score-stage! out arm i)
  (define work (stage-dir out arm i))
  (when (memq arm ready-made)
    (make-directory* work)
    (display-to-file (case arm [(L) (toolkit-serve)] [(L2) (toolkit-serve service-guide)] [else (python-validator-serve)])
                     (build-path work "serve") #:exists 'truncate)
    (file-or-directory-permissions (build-path work "serve") #o755))
  ;; a hand-built service reads spec/ beside it: put it back for the scoring, and take it away after
  (unless (memq arm ready-made) (write-spec-tree! (build-path work "spec")))
  (define scratch (build-path work ".score"))
  (when (directory-exists? scratch) (delete-directory/files scratch))
  (make-directory* scratch)
  (define-values (started cases)
    (for/fold ([started 0] [cases (hasheq)]) ([p (in-list (profiles))])
      (define-values (ready? results) (run-scenario work (profile-scenario p) scratch))
      (values (+ started (if ready? 1 0))
              (for/fold ([cases cases]) ([r (in-list results)])
                (define step (car r))
                (hash-set cases (string->symbol (format "~a/~a" p (hash-ref step 'name)))
                          (hasheq 'right (cadr r) 'kind (hash-ref step 'kind) 'profile p
                                  'valid (equal? (hash-ref (hash-ref step 'expect) 'status) "ok") 'got (cddr r)))))))
  (unless (memq arm ready-made) (delete-directory/files (build-path work "spec")))
  (write-json-file (build-path work "score.json")
                   (hasheq 'arm (symbol->string arm) 'lineage i 'profiles (length (profiles)) 'started started 'cases cases))
  (printf "~a: ~a of ~a held-out cases right~a\n" (lineage-id arm i) (count (lambda (c) (hash-ref c 'right)) (hash-values cases))
          (hash-count cases) (if (= started (length (profiles))) "" (format "  (started for ~a of ~a profiles)" started (length (profiles)))))
  (flush-output))

;; ---- read a scored run ---------------------------------------------------------------------------------
;; A Stage is a jsexpr: a score.json with 'cost, the session's cost, and 'audit.
(define (stages path)
  (cond
    [(directory-exists? path)
     (for*/list ([arm (in-list arms)] [i (in-range 1 50)]
                 [dir (in-value (stage-dir path arm i))]
                 #:when (file-exists? (build-path dir "score.json")))
       (define rec (let ([f (build-path dir "record.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
       (hash-set* (read-json-file (build-path dir "score.json"))
                  'cost (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns cost_usd))])
                          (values k (let ([x (hash-ref rec k 0)]) (if (real? x) x 0))))
                  'code (let ([f (build-path dir "serve")])
                          (for/sum ([g (in-list (cons f (filter (lambda (x) (regexp-match? #rx"[.]py$" (path->string x)))
                                                                (directory-list dir #:build? #t))))]
                                    #:when (file-exists? g))
                            (file-size g)))
                  'audit (file-exists? (build-path dir "AUDIT"))))]
    [else (read-json-file path)]))

;; impls-of : (listof Stage) (Case-jsexpr -> boolean) -> (listof Impl)
(define (impls-of stages [keep? (lambda (c) #t)])
  (for/list ([s (in-list stages)])
    (impl "aucore" (string->symbol (hash-ref s 'arm))
          (for/hash ([(id c) (in-hash (hash-ref s 'cases))] #:when (keep? c))
            (values (symbol->string id) (outcome #f (and (hash-ref c 'right) #t) (list (and (hash-ref c 'right) #t)))))
          (hash-ref s 'cost))))

;; ---- report --------------------------------------------------------------------------------------------
(define (report stages)
  (define (of arm) (filter (lambda (s) (equal? (hash-ref s 'arm) (symbol->string arm))) stages))
  (define all (impls-of stages))
  (printf "~a; held-out cases a service is judged on: ~a; sessions flagged by the audit ~a\n\n" guide-name
          (hash-count (hash-ref (car stages) 'cases)) (count (lambda (s) (hash-ref s 'audit #f)) stages))
  (define (line label keep?)
    (define impls (impls-of stages keep?))
    (printf "~a" (padded label 30))
    (for ([a (in-list arms)] #:unless (null? (of-arm impls a)))
      (printf "~a ~a  " a (padded (percent (share-right (of-arm impls a))) 7)))
    (newline))
  (printf "right, by arm (each service)\n")
  (for ([a (in-list arms)] #:unless (null? (of-arm all a)))
    (printf "  ~a ~a  ~a   ~a\n" (padded (symbol->string a) 3) (padded (percent (share-right (of-arm all a))) 7)
            (string-join (map (lambda (i) (padded (percent (share-right (list i))) 7)) (of-arm all a)) "")
            (cdr (assq a arm-words))))
  (newline)
  (line "every held-out case" (lambda (c) #t))
  (line "  records HL7 finds valid" (lambda (c) (hash-ref c 'valid)))
  (line "  records HL7 refuses" (lambda (c) (not (hash-ref c 'valid))))
  (for ([k (in-list '("example" "remove" "code" "twice" "text" "unknown"))])
    (line (format "  ~a" (case k [("example") "published examples"] [("remove") "an element removed"] [("code") "a code or its system changed"]
                           [("twice") "a list entry doubled"] [("text") "a value that is no value"] [else "an element the type lacks"]))
          (lambda (c) (equal? (hash-ref c 'kind) k))))
  (for ([p (in-list (remove-duplicates (for*/list ([s (in-list stages)] [c (in-list (hash-values (hash-ref s 'cases)))]) (hash-ref c 'profile))))])
    (line (format "  ~a" p) (lambda (c) (equal? (hash-ref c 'profile) p))))
  (newline)
  (for ([a (in-list '(P G0 G1 G2))] #:unless (or (null? (of-arm all 'L2)) (null? (of-arm all a))))
    ;; (against P, one system against one: the interval is over cases alone)
    (define d (difference all 'L2 a))
    (define ci (bootstrap-difference all 'L2 a))
    (printf "L2 − ~a = ~a points (95% interval ~a to ~a)\n" a (points d) (points (car ci)) (points (cdr ci))))
  (for ([pair (in-list '((G1 . G0) (G2 . G0)))] #:unless (or (null? (of-arm all (car pair))) (null? (of-arm all (cdr pair)))))
    (define d (difference all (car pair) (cdr pair)))
    (define ci (bootstrap-difference all (car pair) (cdr pair)))
    (printf "~a − ~a = ~a points (95% interval ~a to ~a)\n" (car pair) (cdr pair) (points d) (points (car ci)) (points (cdr ci))))
  (newline)
  (define (wrong s valid?) (count (lambda (c) (and (eq? (hash-ref c 'valid) valid?) (not (hash-ref c 'right)))) (hash-values (hash-ref s 'cases))))
  (for ([a (in-list arms)] #:unless (null? (of a)))
    (define (cost k) (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) (of a))))
    (printf "~a a service: valid records refused ~a, invalid records accepted ~a; ~a input and ~a output tokens, ~a turns, ~a s, $~a; ~a characters of code\n"
            (padded (symbol->string a) 3) (two (mean (map (lambda (s) (wrong s #t)) (of a)))) (two (mean (map (lambda (s) (wrong s #f)) (of a))))
            (thousands (cost 'input_tokens)) (thousands (cost 'output_tokens)) (two (cost 'turns)) (exact-round (cost 'seconds)) (two (cost 'cost_usd))
            (exact-round (mean (map (lambda (s) (hash-ref s 'code 0)) (of a)))))))

;; misses : (listof Stage) -> void   for each arm, the cases half its services or more get wrong,
;; by profile and kind of change, with one answer
(define (misses stages)
  (for ([a (in-list arms)])
    (define mine (filter (lambda (s) (equal? (hash-ref s 'arm) (symbol->string a))) stages))
    (unless (null? mine)
      (define ids (sort (hash-keys (hash-ref (car mine) 'cases)) symbol<?))
      (define missed (filter (lambda (id) (>= (* 2 (count (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) id) 'right))) mine)) (length mine))) ids))
      (printf "~a: ~a of ~a cases missed by half its services or more\n" a (length missed) (length ids))
      (for ([id (in-list missed)])
        (define s (findf (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) id) 'right))) mine))
        (define c (hash-ref (hash-ref s 'cases) id))
        (printf "  ~a [HL7: ~a] ~a\n" id (if (hash-ref c 'valid) "valid" "invalid")
                (let ([g (hash-ref c 'got)]) (substring g 0 (min 200 (string-length g)))))))))

;; reasons : (listof Stage) dir Arm -> void   for each case HL7's validator refuses and half the arm's
;; services or more accepted: HL7's own errors, read from the outcomes its labelling run kept
;; (`<profile>.outcomes.json` in `dir`), and how many cases each message, its values left out, stands for
(define (reasons stages dir arm)
  (define mine (filter (lambda (s) (equal? (hash-ref s 'arm) (symbol->string arm))) stages))
  (define (missed? id) (>= (* 2 (count (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) id) 'right))) mine)) (length mine)))
  (define ids (for/list ([id (in-list (sort (hash-keys (hash-ref (car mine) 'cases)) symbol<?))]
                         #:when (and (missed? id) (not (hash-ref (hash-ref (hash-ref (car mine) 'cases) id) 'valid))))
                (symbol->string id)))
  (define (errors-of profile)
    (define result (read-json-file (build-path dir (string-append profile ".outcomes.json"))))
    (for/hash ([o (in-list (if (equal? (hash-ref result 'resourceType #f) "Bundle")
                               (map (lambda (e) (hash-ref e 'resource)) (hash-ref result 'entry '()))
                               (list result)))])
      (define file (for/first ([e (in-list (hash-ref o 'extension '()))] #:when (regexp-match? #rx"operationoutcome-file$" (hash-ref e 'url "")))
                     (hash-ref e 'valueString "")))
      (values (cadr (or (regexp-match #rx"([^/]*)[.]json$" (or file "")) (list #f "")))
              (for/list ([i (in-list (hash-ref o 'issue '()))] #:when (member (hash-ref i 'severity #f) '("error" "fatal")))
                (hash-ref (hash-ref i 'details (hasheq)) 'text "")))))
  (define by-profile (make-hash))
  (define (general text) (regexp-replace* #px"'[^']*'|[0-9]+" text "…"))
  (define tally (make-hash))
  (printf "~a: ~a records HL7's validator refuses that half its services or more accepted\n" arm (length ids))
  (for ([id (in-list ids)])
    (define parts (string-split id "/"))
    (define errors (hash-ref (hash-ref! by-profile (car parts) (lambda () (errors-of (car parts)))) (cadr parts) '()))
    (printf "  ~a\n" id)
    (for ([e (in-list errors)]) (printf "      ~a\n" (substring e 0 (min 220 (string-length e)))))
    (unless (null? errors) (hash-update! tally (general (car errors)) add1 0)))
  (printf "by HL7's first message (values left out):\n")
  (for ([p (in-list (sort (hash->list tally) > #:key cdr))])
    (printf "  ~a  ~a\n" (padded (number->string (cdr p)) 3) (substring (car p) 0 (min 160 (string-length (car p)))))))

;; ---- command line ---------------------------------------------------------------------------------------
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (usage) (eprintf "usage: racket given.rkt run|score|report|misses|reasons|keep OUT …\n") (exit 2))
  (when (< (length args) 2) (usage))
  (define out (cadr args))
  (case (car args)
    [("run")
     (define n (string->number (option "--lineages" "5")))
     (define of (map string->symbol (string-split (option "--arms" "G0,G1,G2") ",")))
     (make-directory* out)
     (define todo (for*/list ([i (in-range 1 (add1 n))] [arm (in-list of)]) (cons arm i)))
     (parameterize ([current-resume? (and (member "--resume" args) #t)])
       (void (in-parallel (string->number (option "--parallel" "4")) todo
                          (lambda (l) (run-lineage! out (car l) (cdr l) (option "--model" "sonnet"))))))]
    [("score")
     (define todo (append (list (cons 'L 1) (cons 'L2 1))
                          (if (getenv "PYFHIRCHECK") (list (cons 'P 1)) '())
                        (for*/list ([arm (in-list '(G0 G1 G2))] [i (in-range 1 50)]
                                    #:when (file-exists? (build-path (stage-dir out arm i) "record.json")))
                          (cons arm i))))
     (define only (let ([a (option "--arms" #f)]) (and a (map string->symbol (string-split a ",")))))
     (void (in-parallel (string->number (option "--parallel" "3")) (if only (filter (lambda (s) (memq (car s) only)) todo) todo)
                        (lambda (s) (score-stage! out (car s) (cdr s)))))]
    [("report") (report (stages out))]
    [("misses") (misses (stages out))]
    ;; reasons OUT DIR [ARM] : DIR holds HL7's kept outcomes (profile-cases.rkt label's directory)
    [("reasons") (reasons (stages out) (caddr args) (string->symbol (if (> (length args) 3) (cadddr args) "L2")))]
    [("keep") (write-json-file (caddr args) (stages out)) (printf "~a stages kept\n" (length (stages out)))]
    [else (usage)]))

(module+ test
  (require rackunit (only-in "../verify/profile-cases.rkt" [agreement toolkit-agreement] current-profile-set)
           (only-in fhir/package-set missing-dependencies))
  (check-equal? (change-kind-of "patient-1~remove-3") "remove")
  (check-equal? (change-kind-of "patient-1") "example")
  ;; the three hand-built arms' prompts differ in one line and one clause
  (let ([lines (lambda (s) (string-split s "\n"))])
    (check-equal? (length (filter (lambda (x) (not (member x (lines (task-prompt 'G0))))) (lines (task-prompt 'G1)))) 2)
    (check-equal? (length (filter (lambda (x) (not (member x (lines (task-prompt 'G0))))) (lines (task-prompt 'G2)))) 2)
    (check-false (regexp-match? #rx"check|fhir.resources|raco" (task-prompt 'G0)))
    (check-regexp-match #rx"HL7's FHIR validator's verdict" (task-prompt 'G1))
    (check-regexp-match #rx"fhirpathpy" (task-prompt 'G2)))
  ;; the material is made only where the guide's package has been fetched
  (when (file-exists? guide-file)
    ;; this toolkit's validator beside HL7's on every case of the guide (J, after the fact): floors
    (let* ([rows (toolkit-agreement)]
           [same (count (lambda (r) (eq? (caddr r) (cadddr r))) rows)]
           [refused-wrongly (count (lambda (r) (and (caddr r) (not (cadddr r)))) rows)])
      (printf "AU Core 2.0.0: this toolkit's validator and HL7's give the same verdict on ~a of ~a cases; it refuses ~a that HL7's passes\n"
              same (length rows) refused-wrongly)
      (check-equal? (length rows) 628)
      ;; every case, when what the guide depends on is here (`raco fhir fetch hl7.fhir.au.core 2.0.0`
      ;; gets its extensions and terminology packages); without them four cases turn on definitions
      ;; that are not in context
      (check-true (>= same (if (null? (missing-dependencies guide-file)) 628 624)))
      (check-equal? refused-wrongly 0))
    ;; the guide's third set (PROTOCOL.md, "the next unread sets" and its second pass): every
    ;; profile with two examples or more outside the six, 740 cases, all read since. The two it
    ;; refuses and HL7's validator passes are a decision: a code its terminology.hl7.org system
    ;; lacks, beside a SNOMED coding HL7's validator cannot check offline. Held where the guide's
    ;; dependencies are fetched (the terminology package decides those codes).
    (when (null? (missing-dependencies guide-file))
      (parameterize ([current-profile-set 'third])
        (let* ([rows (toolkit-agreement)]
               [same (count (lambda (r) (eq? (caddr r) (cadddr r))) rows)]
               [refused-wrongly (count (lambda (r) (and (caddr r) (not (cadddr r)))) rows)])
          (printf "AU Core 2.0.0, third set: the same verdict on ~a of ~a cases; it refuses ~a that HL7's passes\n"
                  same (length rows) refused-wrongly)
          (check-equal? (length rows) 740)
          (check-true (>= same 738))
          (check-true (<= refused-wrongly 2)))))
    (check-equal? (length (profiles)) 6)
    (check-regexp-match #rx"au-core-patient" (guide-text))
    (check-regexp-match #rx"the profile it claims" (guide-text))
    (let ([s (profile-scenario (car (profiles)))])
      (check-true (pair? (hash-ref s 'steps)))
      (check-true (for/and ([step (in-list (hash-ref s 'steps))]) (and (member (hash-ref (hash-ref step 'expect) 'status) '("ok" "refused")) #t))))))

;; dry : a session's directory as it is given, made in the directory DRY names (to look at, and to
;; try the scripts in); nothing of a run
(module+ dry
  (define out (getenv "DRY"))
  (when out
    (prepare! 'G1 (build-path out "aucore-G1-99"))
    (printf "prepared ~a\n" out)))
