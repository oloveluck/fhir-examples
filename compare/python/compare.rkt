#lang racket/base

;;; compare.rkt — FHIR from Python: this toolkit beside the alternatives (README.md is the method).
;;;
;;;   racket compare.rkt views <python> <engine> [<argument>]      the SQL on FHIR suite
;;;   racket compare.rkt validation <python> <set> <library> …      HL7's verdicts on changed examples
;;;   racket compare.rkt models <python> <library>                  US Core's examples through a profile's class
;;;   racket compare.rkt maps <python> <library>                    the mapping tutorial
;;;
;;; A bridge (bridges/*.py) only calls a library and prints what it answered or raised; everything
;;; that decides whether an answer is right is here, or in the module that holds this toolkit to
;;; the same truth (sql-on-fhir's harness, the value experiment's cases, fml's tutorial harness).
;;; FHIRPath is the fhir repository's clients/python/bench/fhirpath-suite.rkt with
;;; bridges/fhirpath_bridge.py.

(require racket/list racket/string racket/port racket/system racket/runtime-path json
         (only-in sql-on-fhir/tests/harness suite-files judge-answer)
         (only-in fhir/package-set package-set)
         (only-in fhir/package read-package)
         (only-in fml/tests/matchbox-harness tutorial-material judge-tutorial)
         (only-in "../../value-experiment/verify/profile-cases.rkt"
                  guide-package profiles current-profile-set profile-url cases truth change-kind case-changes outcome-file))

(define-runtime-path bridges "bridges")

;; An Answer is a jsexpr the bridge wrote for a job: a hash with 'id and either 'error or the job's
;; own keys.

;; ask : python bridge-name (listof string) (listof jsexpr) -> (hash id Answer)
;; the jobs given to the bridge a line each, its answers by id; what the bridge prints besides goes
;; to this process's standard error
(define (ask python bridge arguments jobs)
  (define out (open-output-string))
  (define script (path->string (build-path bridges bridge)))
  (parameterize ([current-input-port (open-input-string (string-join (map jsexpr->string jobs) "\n"))]
                 [current-output-port out])
    (unless (apply system* (or (find-executable-path python) python) script arguments)
      (eprintf "compare: ~a ~a ended with an error; the jobs it did not answer count as failed\n" bridge arguments)))
  (for/hash ([line (in-list (string-split (get-output-string out) "\n"))] #:when (regexp-match? #rx"^{" line))
    (define js (string->jsexpr line))
    (values (hash-ref js 'id) js)))

;; error-class : string -> string   an error by its exception's name, else its first words
(define (error-class message)
  (cond [(regexp-match #px"^([A-Za-z_.]+): " message) => cadr]
        [else (if (> (string-length message) 30) (substring message 0 30) message)]))

;; tally-line : (listof string) -> string   classes of a list, largest first, with their counts
(define (tally-line classes [most 6])
  (define counted (sort (map (lambda (g) (cons (car g) (length g))) (group-by values classes)) > #:key cdr))
  (string-join (for/list ([c (in-list (take counted (min most (length counted))))]) (format "~a (~a)" (car c) (cdr c))) ", "))

;; ---- views: the SQL on FHIR suite ---------------------------------------------------------------
;; A ViewTest is (list file title test resources).
(define (view-tests)
  (for*/list ([f (in-list (suite-files))]
              [suite (in-value (call-with-input-file f read-json))]
              [t (in-list (hash-ref suite 'tests '()))])
    (list (let-values ([(_d name _x) (split-path f)]) (path->string name)) (hash-ref t 'title "") t (hash-ref suite 'resources '()))))

;; view-answer : Answer -> string | (cons rows columns)   as sql-on-fhir's harness judges one
(define (view-answer a)
  (cond [(not a) "the engine gave no answer"]
        [(hash-has-key? a 'error) (hash-ref a 'error)]
        [else (cons (hash-ref a 'rows) (map string->symbol (hash-ref a 'columns)))]))

(define (views python engine arguments show)
  (define tests (view-tests))
  (define got (ask python "view_bridge.py" (cons engine arguments)
                   (for/list ([t (in-list tests)] [i (in-naturals)])
                     (hasheq 'id i 'view (hash-ref (caddr t) 'view) 'resources (cadddr t)))))
  (define outcomes (for/list ([t (in-list tests)] [i (in-naturals)])
                     (cons t (judge-answer (caddr t) (view-answer (hash-ref got i #f))))))
  (define failed (filter (lambda (o) (not (eq? (cdr o) 'pass))) outcomes))
  (printf "The SQL on FHIR suite, ~a tests in ~a files\n" (length tests) (length (suite-files)))
  (printf "  ~a~a: ~a right\n" engine (if (null? arguments) "" (format " (~a)" (string-join arguments " "))) (- (length tests) (length failed)))
  (define by-file (group-by (lambda (o) (car (car o))) failed))
  (unless (null? failed)
    (printf "  not right, by file: ~a\n" (string-join (for/list ([g (in-list by-file)]) (format "~a ~a" (car (car (car g))) (length g))) ", "))
    (define errors (for/list ([o (in-list failed)] #:when (regexp-match? #rx"^error: " (cdr o))) (error-class (substring (cdr o) 7))))
    (printf "  ~a raised an error where rows are expected~a; ~a gave other rows or columns; ~a gave rows where an error is expected\n"
            (length errors) (if (null? errors) "" (format " (~a)" (tally-line errors)))
            (count (lambda (o) (regexp-match? #rx"^(rows mismatch|columns)" (cdr o))) failed)
            (count (lambda (o) (regexp-match? #rx"^expected an error" (cdr o))) failed)))
  (for ([o (in-list (take failed (min show (length failed))))])
    (printf "    ~a: ~a\n      ~a\n" (car (car o)) (cadr (car o)) (let ([m (cdr o)]) (if (> (string-length m) 400) (substring m 0 400) m)))))

;; ---- validation: HL7's validator's verdicts on examples and single changes to them ---------------
;; claimed : jsexpr url -> jsexpr   the resource claiming the profile, as the published examples do
(define (claimed resource url)
  ;; the profile asked about first, and the case's own claims kept: HL7's validator was given the
  ;; file as written (profile-cases.rkt's `toolkit-valid?` keeps them since 2026-12-07; this copy
  ;; dropped them, and so held CH Core's documents to their profile alone)
  (define meta (let ([m (hash-ref resource 'meta #f)]) (if (hash? m) m (hasheq))))
  (define own (let ([ps (hash-ref meta 'profile '())]) (if (list? ps) (filter string? ps) '())))
  (hash-set resource 'meta (hash-set meta 'profile (remove-duplicates (cons url own)))))

;; A Verdict row is (list profile case hl7-valid? answer errors): answer #t | #f | (string: no
;; verdict); errors the (listof Said) the library reported.
;; verdict-rows : python library -> (listof Verdict)   every case of the set in force
(define (verdict-rows python library)
  (define all (for*/list ([p (in-list (profiles))] [c (in-list (cases p))]) (list p (car c) (cdr c))))
  (define got (ask python "validate_bridge.py" (cons library (map path->string (package-set guide-package)))
                   (for/list ([c (in-list all)] [i (in-naturals)])
                     (hasheq 'id i 'profile (profile-url (car c)) 'resource (claimed (caddr c) (profile-url (car c)))))))
  (define truths (for/hash ([p (in-list (profiles))]) (values p (truth p))))
  (for/list ([c (in-list all)] [i (in-naturals)])
    (define a (hash-ref got i #f))
    (list (car c) (cadr c) (hash-ref (hash-ref truths (car c)) (cadr c))
          (cond [(not a) "no answer"] [(hash-has-key? a 'error) (hash-ref a 'error)] [else (hash-ref a 'valid)])
          (if (and a (hash-has-key? a 'errors)) (map said (hash-ref a 'errors)) '()))))

;; ---- where the error is (PASS2.md, 3) ------------------------------------------------------------
;; A Said is (cons at says): one error a validator reported — the place it gives (a string or #f)
;; and its words. A Place is a (listof string): element names from the resource down, list indexes
;; and the resource's own name left out. A Change is (cons kind path), as the case module made it.

;; said : jsexpr -> Said   an error as the bridge printed it
(define (said e)
  (cons (let ([at (hash-ref e 'at #f)]) (and (string? at) at))
        (let ([w (hash-ref e 'says "")]) (if (string? w) w ""))))

;; change-place : (listof (or symbol natural)) -> Place   the element names of a change's path
(define (change-place path) (for/list ([step (in-list path)] #:when (symbol? step)) (symbol->string step)))

;; location-place : string -> Place   a location as validators write one ("Patient.name[0].given[1]",
;; "name.0.given", "Observation.value[x]"): its steps that are element names, a leading resource
;; type dropped
(define (location-place at)
  (define steps
    (for/list ([step (in-list (string-split at "."))]
               #:when (regexp-match? #px"^[A-Za-z_][A-Za-z0-9_]*(\\[[^]]*\\])*$" step))
      (regexp-replace #px"\\[[0-9]*\\]$" step "")))
  (if (and (pair? steps) (char-upper-case? (string-ref (car steps) 0))) (cdr steps) steps))

;; same-element? : string string -> boolean   two names of one element: the same, or a choice
;; element named with and without its type (valueQuantity, value[x], value)
(define (same-element? a b)
  (define (base n) (regexp-replace #rx"\\[x\\]$" n ""))
  (define (typed-of? long short)
    (and (> (string-length long) (string-length short)) (string-prefix? long short)
         (char-upper-case? (string-ref long (string-length short)))))
  (let ([a (base a)] [b (base b)]) (or (string=? a b) (typed-of? a b) (typed-of? b a))))

;; points-at? : Place Place -> boolean   a location agrees with a change's place: one a prefix of
;; the other, the location naming at least one element and no more than two short of the change
(define (points-at? change location)
  (and (pair? location)
       (<= (- (length change) (length location)) 2)
       (for/and ([c (in-list change)] [l (in-list location)]) (same-element? c l))))

;; changed-name : Change -> string   the element a change is about: the one added, for an element
;; the type lacks; else the last element of its path
(define (changed-name change)
  (cond [(eq? (car change) 'unknown) "notAnElement"]
        [else (let ([place (change-place (cdr change))]) (if (null? place) "" (last place)))]))

;; where : Change (listof Said) -> 'points | 'names | 'neither   what a refusal says of the one
;; change that caused it. An element the type lacks is at the object it was put in, or at itself.
(define (where change errors)
  (define place (change-place (cdr change)))
  (define places (if (eq? (car change) 'unknown) (list place (append place '("notAnElement"))) (list place)))
  (define name (changed-name change))
  (define word (pregexp (string-append "(?<![A-Za-z0-9])" (regexp-quote name) "(?![A-Za-z0-9])")))
  (cond [(for*/or ([e (in-list errors)] #:when (car e) [p (in-list places)]) (points-at? p (location-place (car e)))) 'points]
        [(and (non-empty-string? name)
              (for/or ([e (in-list errors)]) (or (regexp-match? word (cdr e)) (and (car e) (regexp-match? word (car e))))))
         'names]
        [else 'neither]))

;; hl7-said : path -> (hash (cons profile case) (listof Said))   the errors HL7's validator reported
;; for each case, from the OperationOutcomes its labelling run wrote in a directory
(define (hl7-said dir)
  (for*/hash ([p (in-list (profiles))]
              [f (in-value (build-path dir (string-append p ".outcomes.json")))]
              #:when (file-exists? f)
              [oo (in-list (let ([r (call-with-input-file f read-json)])
                             (if (equal? (hash-ref r 'resourceType #f) "Bundle")
                                 (map (lambda (e) (hash-ref e 'resource)) (hash-ref r 'entry '()))
                                 (list r))))]
              #:when (outcome-file oo))
    (values (cons p (outcome-file oo))
            (for/list ([i (in-list (hash-ref oo 'issue '()))] #:when (member (hash-ref i 'severity #f) '("error" "fatal")))
              (cons (let ([x (append (hash-ref i 'expression '()) (hash-ref i 'location '()))]) (and (pair? x) (car x)))
                    (string-append (hash-ref (hash-ref i 'details (hasheq)) 'text "") " " (hash-ref i 'diagnostics "")))))))

;; locality-line : string (listof (list Change refused? (listof Said))) -> void
(define (locality-line who rows)
  (define kinds (for/list ([r (in-list rows)] #:when (cadr r)) (where (car r) (caddr r))))
  (define (n k) (count (lambda (x) (eq? x k)) kinds))
  (define (pct x) (if (null? rows) "-" (real->decimal-string (* 100.0 (/ x (length rows))) 1)))
  (printf "    ~a: of ~a invalid changed cases it refuses ~a (~a%); points at the change ~a (~a%); only names the element ~a (~a%); neither ~a\n"
          who (length rows) (length kinds) (pct (length kinds)) (n 'points) (pct (n 'points)) (n 'names) (pct (n 'names)) (n 'neither)))

(define (validation python set libraries)
  (current-profile-set (string->symbol set))
  (define-values (manifest _r _e) (read-package guide-package))
  (printf "HL7's validator's verdicts, the ~a set: ~a profiles of ~a ~a, ~a cases, ~a of them valid\n"
          set (length (profiles)) (hash-ref manifest 'name "?") (hash-ref manifest 'version "?")
          (for/sum ([p (in-list (profiles))]) (length (cases p)))
          (for/sum ([p (in-list (profiles))]) (count values (hash-values (truth p)))))
  (define changes (for/hash ([p (in-list (profiles))]) (values p (case-changes p))))
  ;; invalid-changed : rows (row -> (listof Said)) (row -> boolean) -> the invalid changed cases,
  ;; each with its change, whether it was refused and what was said
  (define (invalid-changed rows errors-of refused?)
    (for/list ([r (in-list rows)] #:when (and (not (caddr r)) (hash-has-key? (hash-ref changes (car r)) (cadr r))))
      (list (hash-ref (hash-ref changes (car r)) (cadr r)) (refused? r) (errors-of r))))
  (for ([library (in-list libraries)])
    (define rows (verdict-rows python library))
    (define (agree? r) (eq? (caddr r) (cadddr r)))
    (define decided (filter (lambda (r) (boolean? (cadddr r))) rows))
    (define undecided (filter (lambda (r) (string? (cadddr r))) rows))
    (printf "  ~a: the same verdict on ~a of ~a (~a%)\n" library (count agree? rows) (length rows)
            (real->decimal-string (* 100.0 (/ (count agree? rows) (length rows))) 1))
    (printf "    passes what HL7's refuses: ~a of ~a invalid; refuses what HL7's passes: ~a of ~a valid; gave no verdict: ~a~a\n"
            (count (lambda (r) (and (eq? (cadddr r) #t) (not (caddr r)))) decided) (count (lambda (r) (not (caddr r))) rows)
            (count (lambda (r) (and (eq? (cadddr r) #f) (caddr r))) decided) (count caddr rows)
            (length undecided)
            (if (null? undecided) "" (format " (~a)" (tally-line (map (lambda (r) (error-class (cadddr r))) undecided) 3))))
    (printf "    by what was done to the example: ~a\n"
            (string-join (for/list ([kind (in-list '("published" "remove" "code" "twice" "text" "unknown"))])
                           (define mine (filter (lambda (r) (equal? kind (change-kind (cadr r)))) rows))
                           (format "~a ~a/~a" kind (count agree? mine) (length mine)))
                         ", "))
    (locality-line "where the error is" (invalid-changed rows (lambda (r) (list-ref r 4)) (lambda (r) (eq? (cadddr r) #f))))
    ;; COMPARE_KEEP: a directory to keep each library's verdicts in, a file a guide and library
    (when (getenv "COMPARE_KEEP")
      (call-with-output-file (build-path (getenv "COMPARE_KEEP") (format "~a-~a.json" (hash-ref manifest 'name "guide") library))
        #:exists 'truncate
        (lambda (o)
          (write-json (for/list ([r (in-list rows)]) (hasheq 'profile (car r) 'case (cadr r) 'hl7 (caddr r) 'verdict (cadddr r))) o)))))
  ;; COMPARE_HL7: the directory HL7's validator's labelling run wrote its OperationOutcomes in
  (when (getenv "COMPARE_HL7")
    (define saids (hl7-said (getenv "COMPARE_HL7")))
    (define rows (for*/list ([p (in-list (profiles))] [(name valid?) (in-hash (truth p))]) (list p name valid?)))
    (locality-line "HL7's validator itself (the bar)"
                   (invalid-changed rows (lambda (r) (hash-ref saids (cons (car r) (cadr r)) '())) (lambda (_) #t)))))

;; ---- typed classes: a guide's published examples through the class of the profile they claim ------
;; same-json? : jsexpr jsexpr -> boolean   equal as JSON: a number is its value, an object its keys
(define (same-json? a b)
  (cond [(and (number? a) (number? b)) (= a b)]
        [(and (hash? a) (hash? b))
         (and (= (hash-count a) (hash-count b))
              (for/and ([(k v) (in-hash a)]) (and (hash-has-key? b k) (same-json? v (hash-ref b k)))))]
        [(and (list? a) (list? b)) (and (= (length a) (length b)) (andmap same-json? a b))]
        [else (equal? a b)]))

;; first-difference : jsexpr jsexpr [path] -> string   where two JSON values first differ
(define (first-difference a b [path ""])
  (cond [(and (hash? a) (hash? b))
         (or (for/or ([k (in-list (sort (remove-duplicates (append (hash-keys a) (hash-keys b))) symbol<?))])
               (cond [(not (hash-has-key? b k)) (format "~a.~a is not written" path k)]
                     [(not (hash-has-key? a k)) (format "~a.~a is written and was not there" path k)]
                     [(same-json? (hash-ref a k) (hash-ref b k)) #f]
                     [else (first-difference (hash-ref a k) (hash-ref b k) (format "~a.~a" path k))]))
             path)]
        [(and (list? a) (list? b) (= (length a) (length b)))
         (or (for/or ([x (in-list a)] [y (in-list b)] [i (in-naturals)])
               (and (not (same-json? x y)) (first-difference x y (format "~a[~a]" path i))))
             path)]
        [else (format "~a differs" path)]))

;; claimed-examples : -> (listof (list id profile-url resource))   each example of the guide with
;; the first profile it claims that the guide defines for resources
(define (claimed-examples)
  (define-values (_m resources examples) (read-package guide-package))
  (define own (for/list ([r (in-list resources)]
                         #:when (and (equal? (hash-ref (cdr r) 'resourceType #f) "StructureDefinition")
                                     (equal? (hash-ref (cdr r) 'kind #f) "resource")))
                (hash-ref (cdr r) 'url)))
  (for*/list ([e (in-list examples)]
              [claims (in-value (let ([m (hash-ref (cdr e) 'meta #f)]) (if (hash? m) (hash-ref m 'profile '()) '())))]
              [url (in-value (for/first ([c (in-list claims)] #:when (member (car (string-split c "|")) own)) (car (string-split c "|"))))]
              #:when url)
    (list (format "~a/~a" (hash-ref (cdr e) 'resourceType) (hash-ref (cdr e) 'id "?")) url (cdr e))))

(define (models python libraries show)
  (define examples (claimed-examples))
  (printf "US Core 9.0.0's published examples that claim one of its profiles: ~a, of ~a profiles\n"
          (length examples) (length (remove-duplicates (map cadr examples))))
  (for ([library (in-list libraries)])
    (define got (ask python "model_bridge.py" (cons library (map path->string (package-set guide-package)))
                     (for/list ([e (in-list examples)] [i (in-naturals)]) (hasheq 'id i 'profile (cadr e) 'resource (caddr e)))))
    (define outcomes
      (for/list ([e (in-list examples)] [i (in-naturals)])
        (define a (hash-ref got i #f))
        (cons e (cond [(not a) '(class "no answer")]
                      [(hash-has-key? a 'error) (list (string->symbol (hash-ref a 'stage "class")) (hash-ref a 'error))]
                      [(same-json? (hash-ref a 'written) (caddr e)) 'same]
                      [else (list 'differs (first-difference (caddr e) (hash-ref a 'written)))]))))
    (define (of stage) (filter (lambda (o) (and (pair? (cdr o)) (eq? (cadr o) stage))) outcomes))
    (printf "  ~a: read and written back as the same JSON: ~a of ~a\n" library (count (lambda (o) (eq? (cdr o) 'same)) outcomes) (length outcomes))
    (printf "    the class did not build: ~a (~a profiles); it refused the example: ~a; the object did not write: ~a; written differently: ~a\n"
            (length (of 'class)) (length (remove-duplicates (map (lambda (o) (cadr (car o))) (of 'class))))
            (length (of 'read)) (length (of 'write)) (length (of 'differs)))
    (for ([stage (in-list '(class read differs))])
      (for ([o (in-list (take (of stage) (min show (length (of stage)))))])
        (printf "      ~a ~a: ~a\n" stage (car (car o)) (let ([m (caddr o)]) (if (> (string-length m) 260) (substring m 0 260) m)))))))

;; ---- the mapping language: the FHIR mapping tutorial as matchbox ships it ---------------------------
(define tutorial-directory (collection-file-path "tests/vendor/matchbox" "fml"))

;; named : jsexpr expectation -> jsexpr   a result that does not say its type takes the expected
;; one's (an engine may write a logical model's instance without `resourceType`): the kinder reading
(define (named result expectation)
  (if (and (hash? result) (hash? expectation) (not (hash-has-key? result 'resourceType)) (hash-has-key? expectation 'resourceType))
      (hash-set result 'resourceType (hash-ref expectation 'resourceType))
      result))

(define (maps python engines show)
  (define material (filter (lambda (m) (not (eq? (list-ref m 4) 'skip))) (tutorial-material tutorial-directory)))
  (printf "The FHIR mapping tutorial: ~a results expected of ~a maps (~a of them an error)\n"
          (length material) (length (remove-duplicates (map cadr material))) (count (lambda (m) (eq? (list-ref m 4) 'error)) material))
  (for ([engine (in-list engines)])
    (define got (ask python "map_bridge.py" (list engine)
                     (for/list ([m (in-list material)] [i (in-naturals)])
                       (hasheq 'id i 'map (cadr m) 'structures (caddr m) 'source (cadddr m)))))
    (define outcomes
      (for/list ([m (in-list material)] [i (in-naturals)])
        (define a (hash-ref got i #f))
        (define expectation (list-ref m 4))
        (cons m (judge-tutorial expectation
                                (cond [(not a) (list 'error "the engine gave no answer")]
                                      [(hash-has-key? a 'error) (list 'error (hash-ref a 'error))]
                                      [else (named (hash-ref a 'result) expectation)])))))
    (define failed (filter (lambda (o) (not (eq? (cdr o) 'pass))) outcomes))
    (define raised (filter (lambda (o) (not (regexp-match? #rx"^(mismatch|expected an error)" (cdr o)))) failed))
    (printf "  ~a: ~a right of ~a\n" engine (- (length outcomes) (length failed)) (length outcomes))
    (unless (null? failed)
      (printf "    ~a raised an error where a result is expected~a; ~a gave another result; ~a gave a result where an error is expected\n"
              (length raised) (if (null? raised) "" (format " (~a)" (tally-line (map (lambda (o) (error-class (cdr o))) raised) 4)))
              (count (lambda (o) (regexp-match? #rx"^mismatch" (cdr o))) failed)
              (count (lambda (o) (regexp-match? #rx"^expected an error" (cdr o))) failed)))
    (for ([o (in-list (take failed (min show (length failed))))])
      (printf "      ~a: ~a\n" (car (car o)) (let ([m (regexp-replace* #rx"\n *" (cdr o) " ")]) (if (> (string-length m) 300) (substring m 0 300) m))))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define show (let ([s (getenv "COMPARE_SHOW")]) (if s (string->number s) 0)))
  (cond
    [(and (>= (length args) 3) (equal? (car args) "views")) (views (cadr args) (caddr args) (cdddr args) show)]
    [(and (>= (length args) 4) (equal? (car args) "validation")) (validation (cadr args) (caddr args) (cdddr args))]
    [(and (>= (length args) 3) (equal? (car args) "models")) (models (cadr args) (cddr args) show)]
    [(and (>= (length args) 3) (equal? (car args) "maps")) (maps (cadr args) (cddr args) show)]
    [else (raise-user-error 'compare "views | validation | models | maps … (see the file's header)")]))

(module+ test
  (require rackunit)
  ;; where the error is
  (check-equal? (change-place '(name 0 given 1)) '("name" "given"))
  (check-equal? (location-place "Patient.name[0].given[1]") '("name" "given"))
  (check-equal? (location-place "name.0.given") '("name" "given"))
  (check-equal? (location-place "Observation.value[x]") '("value[x]"))
  (check-equal? (location-place "Patient") '())
  (check-true (same-element? "valueQuantity" "value[x]"))
  (check-true (same-element? "value" "valueQuantity"))
  (check-false (same-element? "valueset" "value"))
  (check-true (points-at? '("category" "coding" "code") '("category")))
  (check-false (points-at? '("a" "b" "c" "d") '("a")))                ; three short
  (check-false (points-at? '("name" "family") '()))                   ; only the resource
  (check-false (points-at? '("name" "family") '("telecom")))
  (check-true (points-at? '("name") '("name" "family")))
  (check-equal? (where '(code gender) (list (cons "Patient.gender" "code `x` not in …"))) 'points)
  (check-equal? (where '(remove subject) (list (cons "Observation" "Observation.subject: minimum required = 1"))) 'names)
  (check-equal? (where '(remove subject) (list (cons #f "something is wrong"))) 'neither)
  (check-equal? (where '(unknown name 0) (list (cons "Patient.name[0]" "Unrecognized property 'notAnElement'"))) 'points)
  (check-equal? (where '(unknown name 0) (list (cons "Patient" "extra field notAnElement"))) 'names)
  (check-equal? (said (hasheq 'at "Patient.gender" 'says "no")) (cons "Patient.gender" "no"))
  (check-equal? (said (hasheq 'says "no")) (cons #f "no"))
  ;; JSON compared as JSON: a number by its value, an object whatever its keys' order
  (check-true (same-json? (hasheq 'a 1 'b (list 2.0 "x")) (hasheq 'b (list 2 "x") 'a 1.0)))
  (check-false (same-json? (hasheq 'a 1) (hasheq 'a 1 'b 2)))
  (check-false (same-json? (list 1 2) (list 2 1)))
  (check-equal? (first-difference (hasheq 'a (hasheq 'b 1)) (hasheq 'a (hasheq 'b 2))) ".a.b differs")
  (check-equal? (first-difference (hasheq 'a 1 'c 3) (hasheq 'a 1)) ".c is not written")
  (check-equal? (first-difference (hasheq 'a 1) (hasheq 'a 1 'z 0)) ".z is written and was not there")
  (check-equal? (first-difference (hasheq 'a (list 1 (hasheq 'k "x"))) (hasheq 'a (list 1 (hasheq 'k "y")))) ".a[1].k differs")
  ;; a resource claims the profile it is held to first, and keeps what it claimed (as HL7's
  ;; validator was given it)
  (check-equal? (hash-ref (hash-ref (claimed (hasheq 'resourceType "Patient" 'meta (hasheq 'versionId "1" 'profile '("x"))) "u") 'meta) 'profile) '("u" "x"))
  (check-equal? (hash-ref (hash-ref (claimed (hasheq 'resourceType "Patient") "u") 'meta) 'profile) '("u"))
  ;; a result that does not say its type takes the expected one's; one that does keeps its own
  (check-equal? (named (hasheq 'a 1) (hasheq 'resourceType "TRight" 'a 1)) (hasheq 'resourceType "TRight" 'a 1))
  (check-equal? (named (hasheq 'resourceType "Other") (hasheq 'resourceType "TRight")) (hasheq 'resourceType "Other"))
  (check-equal? (named (hasheq 'a 1) 'error) (hasheq 'a 1))
  ;; errors by kind, the most frequent first
  (check-equal? (error-class "ValidationError: 1 validation error for X") "ValidationError")
  (check-equal? (error-class "NoVerdict: the class of u does not build") "NoVerdict")
  (check-equal? (tally-line '("a" "b" "a" "c" "a" "b")) "a (3), b (2), c (1)")
  ;; an engine's answer as the views harness judges one
  (check-equal? (view-answer #f) "the engine gave no answer")
  (check-equal? (view-answer (hasheq 'id 0 'error "boom")) "boom")
  (check-equal? (view-answer (hasheq 'id 0 'columns '("id") 'rows (list (hasheq 'id "p")))) (cons (list (hasheq 'id "p")) '(id)))
  ;; the material is there: the suite, the tutorial
  (check-equal? (length (view-tests)) 144)
  (check-equal? (length (filter (lambda (m) (not (eq? (list-ref m 4) 'skip))) (tutorial-material tutorial-directory))) 37))
