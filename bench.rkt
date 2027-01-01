#lang racket/base

;;; bench.rkt — how well does a spec author (a model) turn FHIR prose into a working FSH spec?
;;;
;;; A TASK is a real IG with one profile taken out: the profile's FSH and its example instances are
;;; removed from the IG's own sources, and the prompt gives what the IG publishes ABOUT the profile in
;;; words (its description and purpose, and each constrained element's short / definition / comment
;;; from the published StructureDefinition) — never the constraints themselves (cardinality, types,
;;; bindings, fixed/pattern values, slicing). It does name WHICH elements the profile constrains:
;;; the stand-in for an IG's "key elements" page, and stated as such in every report.
;;;
;;; A CANDIDATE (FSH text: the profile and at least one example) is scored against the published IG,
;;; four ways, all by tools in this repo:
;;;   check     — `fsh check` errors in the candidate (compile, rule-level, its examples vs its profile)
;;;   fidelity  — facet agreement of the compiled profile with the PUBLISHED profile's differential
;;;               (min, max, mustSupport, types + profiles, binding, fixed/pattern, slicing, slices),
;;;               per published element; extra constrained elements are counted separately
;;;   accepts   — the IG's own published examples of that profile, validated against the CANDIDATE's
;;;               profile (a profile that rejects them is wrong)
;;;   conforms  — the candidate's examples, validated against the PUBLISHED profile
;;; Baselines: `oracle` (the IG's own FSH for the profile, through our compiler — the ceiling the
;;; toolchain allows) and `empty`.
;;;
;;; `run` asks a model through any shell command (prompt on stdin, answer on stdout; the answer's
;;; last ```fsh block is the candidate) for up to N rounds: after a round with check errors, the next
;;; prompt carries the previous FSH and the positioned diagnostics — the spec-driven loop, measured.

(require racket/contract racket/list racket/string racket/file racket/port racket/match
         json
         (only-in fhir/diagnostic diagnostic-severity diagnostic-loc diagnostic-message loc-source loc-line loc-column
                  emit-diagnostics)
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/spec-package spec-package-path)
         (only-in fhir/conformance/validate validate-issues issue-severity issue-path issue-msg)
         (only-in fhir/serialize/read-json strip-jnum)
         (only-in fhir/package read-package)
         fsh/check
         (only-in "model.rkt" ask extract-block)
         (only-in fsh/project compile-project project-located project-texts project-artifacts find-config fsh-files)
         (only-in fsh/ig-config read-ig-config ig-config-canonical ig-config-dependencies ig-config-fhir-version
                  ig-config-title ig-config-name dependency-packages)
         (only-in fsh/pack pack-package!)
         (only-in fsh/parser/ast fsh-profile? fsh-profile-name fsh-profile-metadata
                  fsh-extension? fsh-valueset? fsh-codesystem? fsh-alias? fsh-alias-name fsh-alias-value
                  fsh-instance? fsh-instance-name fsh-instance-metadata
                  fsh-extension-name fsh-valueset-name fsh-codesystem-name))

(provide
 (contract-out
  [list-tasks  (-> path-string? (listof (list/c string? string? exact-nonnegative-integer?)))]
  [make-task!  (-> path-string? path-string? string? path-string? path?)]
  ;; #:format: the candidate is FSH (the DSL) or FHIR JSON (the representation FSH compiles to)
  [score-task  (->* (path-string? string?) (#:format (or/c 'fsh 'json)) hash?)]
  ;; #:prompt: 'design (the IG's words about the profile; the constraints are for the model to
  ;; decide) or 'requirements (every constraint stated in words; the model encodes them)
  [run-task!   (->* (path-string? string?) (#:rounds exact-positive-integer? #:timeout (and/c real? positive?)
                                            #:format (or/c 'fsh 'json) #:prompt (or/c 'design 'requirements))
                    (listof hash?))]
  ;; json-oracle : task-dir -> string   the published StructureDefinition and examples, as the JSON arm's ceiling
  [json-oracle (-> path-string? string?)]
  ;; a published package by path, file name in fhir-spec, or package name (`hl7.fhir.us.mcode-4.0.0`)
  [published-package (-> string? path?)]))

(define (published-package s)
  (cond [(file-exists? s) (path->complete-path s)]
        [(spec-package-path (if (regexp-match? #rx"[.]tgz$" s) s (string-append s ".tgz")) #:optional? #t) => values]
        [else (raise-user-error 'spec-bench "no package ~a (a path, or a file in fhir-spec)" s)]))

;; ---- tasks ------------------------------------------------------------------------------------------
;; A task directory holds: project/ (the IG minus the profile), prompt.md, task.rktd:
;;   (hash 'ig <dir> 'published <tgz> 'profile <name> 'id <id> 'url <canonical> 'oracle <fsh text>
;;         'removed (names…))

;; list-tasks : ig-dir -> (listof (list profile-name id examples))   the profiles that can be taken
;; out alone: no other local profile derives from them
(define (list-tasks ig)
  (define located (project-located (compile-project ig)))
  (define profiles (for/list ([l (in-list located)] #:when (fsh-profile? (car l))) (car l)))
  (define parents (for/list ([p (in-list profiles)]) (meta p 'parent)))
  (for/list ([p (in-list profiles)]
             #:unless (or (member (fsh-profile-name p) parents) (member (profile-id p) parents)))
    (list (fsh-profile-name p) (profile-id p) (length (instances-of located p)))))

(define (meta e k) (let ([m (assoc k (if (fsh-profile? e) (fsh-profile-metadata e) (fsh-instance-metadata e)))]) (and m (cdr m))))
(define (profile-id p) (or (meta p 'id) (fsh-profile-name p)))
(define (instances-of located p)
  (for/list ([l (in-list located)]
             #:when (and (fsh-instance? (car l)) (member (meta (car l) 'instanceOf) (list (fsh-profile-name p) (profile-id p)))))
    (car l)))

;; make-task! : ig-dir published.tgz profile-name out-dir -> out-dir
(define (make-task! ig published name out)
  (define p (compile-project ig))
  (define located (project-located p))
  (define prof (or (for/first ([l (in-list located)] #:when (and (fsh-profile? (car l)) (equal? (fsh-profile-name (car l)) name))) (car l))
                   (raise-user-error 'spec-bench "no profile named ~a" name)))
  (define removed (cons prof (instances-of located prof)))
  (define cfg (read-ig-config (find-config ig)))
  (define url (format "~a/StructureDefinition/~a" (ig-config-canonical cfg) (profile-id prof)))
  ;; each removed entity's text: from its header to the next entity in the same file
  (define spans (entity-spans located (project-texts p)))
  (define oracle (string-join (for/list ([e (in-list removed)]) (hash-ref spans e)) "\n"))
  (when (directory-exists? out) (delete-directory/files out))
  (make-directory* out)
  (copy-directory/files ig (build-path out "project"))
  (for ([f (in-list (fsh-files (build-path out "project")))])
    (define original (file->string f))
    (define kept (for/fold ([t original]) ([e (in-list removed)]) (string-replace t (hash-ref spans e) "" #:all? #f)))
    (unless (equal? kept original) (call-with-output-file f #:exists 'truncate (lambda (o) (write-string kept o)))))
  (define published-sd (or (for/first ([r (in-list (let-values ([(_m rs _e) (read-package published)]) rs))]
                                       #:when (equal? (hash-ref (cdr r) 'url #f) url))
                             (cdr r))
                           (raise-user-error 'spec-bench "~a is not in ~a" url published)))
  ;; the IG's other definitions by name and canonical: FSH can cite a name, JSON needs the url, so
  ;; both prompts carry both
  (define urls (for/hash ([a (in-list (project-artifacts p))] #:when (and (hash-ref a 'name #f) (hash-ref a 'url #f)))
                 (values (hash-ref a 'name) (hash-ref a 'url))))
  (for ([fmt (in-list '(fsh json))])
    (call-with-output-file (build-path out (if (eq? fmt 'fsh) "prompt.md" "prompt-json.md")) #:exists 'truncate
      (lambda (o) (write-string (prompt-text cfg prof url published-sd located removed urls fmt) o)))
    ;; the same profile as REQUIREMENTS: every constraint stated in words (requirements-text), for
    ;; measuring how well a format encodes a known intent — the design prompt above withholds the
    ;; constraints, so most of its misses are guesses either format makes alike
    (call-with-output-file (build-path out (if (eq? fmt 'fsh) "prompt-req.md" "prompt-req-json.md")) #:exists 'truncate
      (lambda (o) (write-string (requirements-prompt cfg prof url published-sd urls fmt) o))))
  (call-with-output-file (build-path out "task.rktd")
    (lambda (o) (write (hash 'ig (path->string (path->complete-path ig)) 'published (path->string (path->complete-path published))
                             'profile name 'id (profile-id prof) 'url url 'oracle oracle
                             'removed (map entity-name removed))
                       o)))
  (path->complete-path out))

(define (entity-name e) (if (fsh-profile? e) (fsh-profile-name e) (fsh-instance-name e)))

;; entity-spans : located texts -> (hash entity -> its source text)
(define (entity-spans located texts)
  (define by-file (group-by (lambda (l) (loc-source (cdr l))) located))
  (for*/hash ([ls (in-list by-file)]
              [sorted (in-value (sort ls < #:key (lambda (l) (loc-line (cdr l)))))]
              [(l i) (in-indexed sorted)])
    (define lines (string-split (hash-ref texts (loc-source (cdr l))) "\n" #:trim? #f))
    (define from (sub1 (loc-line (cdr l))))
    (define to (if (< (add1 i) (length sorted)) (sub1 (loc-line (cdr (list-ref sorted (add1 i))))) (length lines)))
    (values (car l) (string-join (take (drop lines from) (- to from)) "\n"))))

;; prompt-text : … urls format -> string   the task in words; the two formats differ only in the
;; language asked for and its reply block
(define (prompt-text cfg prof url sd located removed urls fmt)
  (define (txt e k) (let ([v (hash-ref e k #f)]) (and (string? v) (string-normalize-spaces v))))
  (define elements (hash-ref (hash-ref sd 'differential (hash)) 'element '()))
  (define names
    (for/list ([l (in-list located)] #:unless (memq (car l) removed)
               #:when (or (fsh-profile? (car l)) (fsh-extension? (car l)) (fsh-valueset? (car l)) (fsh-codesystem? (car l))))
      (define e (car l))
      (define name (cond [(fsh-profile? e) (fsh-profile-name e)] [(fsh-extension? e) (fsh-extension-name e)]
                         [(fsh-valueset? e) (fsh-valueset-name e)] [else (fsh-codesystem-name e)]))
      (format "~a ~a~a" (cond [(fsh-profile? e) "Profile"] [(fsh-extension? e) "Extension"] [(fsh-valueset? e) "ValueSet"] [else "CodeSystem"])
              name (let ([u (hash-ref urls name #f)]) (if u (format " = ~a" u) "")))))
  (define aliases (for/list ([l (in-list located)] #:when (fsh-alias? (car l)))
                    (format "Alias: ~a = ~a" (fsh-alias-name (car l)) (fsh-alias-value (car l)))))
  (string-append
   (format "# Task: write one FHIR ~a for ~a\n\n"
           (if (eq? fmt 'fsh) "Shorthand (FSH) profile" "profile, as a StructureDefinition in FHIR JSON")
           (or (ig-config-title cfg) (ig-config-name cfg) "this IG"))
   (format "The IG targets FHIR ~a and depends on: ~a. Its canonical is ~a.\n\n"
           (ig-config-fhir-version cfg)
           (string-join (for/list ([d (in-list (ig-config-dependencies cfg))]) (format "~a#~a" (car d) (cdr d))) ", ")
           (ig-config-canonical cfg))
   (if (eq? fmt 'fsh)
       (string-append
        (format "Write `Profile: ~a` with `Id: ~a` (its url will be ~a), and at least one example `Instance` of it "
                (fsh-profile-name prof) (profile-id prof) url)
        "that is valid against it. Use the IG's existing names below where they fit. Reply with ONE ```fsh code block holding all of it.\n\n")
       (string-append
        (format "Write the StructureDefinition with `name` ~a, `id` ~a and `url` ~a (a constraint on its base: `derivation` constraint, the rules in its `differential`), "
                (fsh-profile-name prof) (profile-id prof) url)
        "and at least one example resource that claims it (`meta.profile`) and is valid against it. Use the IG's existing definitions below (by their urls) where they fit. "
        "Reply with ONE ```json code block holding a JSON array of all of them.\n\n"))
   "## What the IG says about this profile\n\n"
   (format "~a\n\n" (or (txt sd 'description) ""))
   (if (txt sd 'purpose) (format "Purpose: ~a\n\n" (txt sd 'purpose)) "")
   "## The elements it constrains, in the IG's words\n\n"
   "(The IG's published element descriptions; deciding the constraints is the task.)\n\n"
   ;; EVERY element the profile constrains (an element without published text is still named:
   ;; leaving it out hid, e.g., that TumorSize fixes Observation.code)
   (apply string-append
          (for/list ([e (in-list elements)] #:when (pair? (facets e)))
            (format "- `~a`: ~a~a~a\n" (hash-ref e 'id) (or (txt e 'short) "(no description published)")
                    (if (and (txt e 'definition) (not (equal? (txt e 'definition) (txt e 'short)))) (format " — ~a" (txt e 'definition)) "")
                    (if (txt e 'comment) (format " (~a)" (txt e 'comment)) ""))))
   "\n## Names already defined in this IG\n\n"
   (string-join aliases "\n") "\n\n" (string-join names "\n") "\n"))

;; ---- requirements: the published constraints in words -------------------------------------------
;; requirements-prompt : cfg profile url sd urls format -> string
(define (requirements-prompt cfg prof url sd urls fmt)
  (string-append
   (format "# Task: write one FHIR ~a for ~a\n\n"
           (if (eq? fmt 'fsh) "Shorthand (FSH) profile" "profile, as a StructureDefinition in FHIR JSON")
           (or (ig-config-title cfg) (ig-config-name cfg) "this IG"))
   (format "The IG targets FHIR ~a. Its canonical is ~a.\n\n" (ig-config-fhir-version cfg) (ig-config-canonical cfg))
   (if (eq? fmt 'fsh)
       (string-append
        (format "Write `Profile: ~a` with `Id: ~a` (its url will be ~a) that states exactly the requirements below, and at least one example `Instance` of it that is valid against it. "
                (fsh-profile-name prof) (profile-id prof) url)
        "A definition of this IG may be cited by its name. Reply with ONE ```fsh code block holding all of it.\n\n")
       (string-append
        (format "Write the StructureDefinition with `name` ~a, `id` ~a and `url` ~a (`derivation` constraint, the rules in its `differential`) that states exactly the requirements below, "
                (fsh-profile-name prof) (profile-id prof) url)
        "and at least one example resource that claims it (`meta.profile`) and is valid against it. "
        "Reply with ONE ```json code block holding a JSON array of all of them.\n\n"))
   (requirements-text sd (for/hash ([(n u) (in-hash urls)]) (values u n)))))

;; requirements-text : sd (hash url -> name) -> string   what the profile requires, one line per
;; constrained element, in words: neither FSH nor ElementDefinition JSON. An element is named by its
;; path with a slice said as one (`component (slice tumorLongestDimension) > code`); a definition of
;; the IG by its name and url, any other by its url.
(define (requirements-text sd url->name)
  (define (unver u) (if (string? u) (regexp-replace #rx"[|].*$" u "") u))
  (define (named u) (let ([n (hash-ref url->name (unver u) #f)]) (if n (format "~a (~a)" n u) u)))
  (define type (hash-ref sd 'type ""))
  (define (where id)
    (define rest (regexp-replace (regexp (string-append "^" (regexp-quote type) "[.]?")) id ""))
    (if (string=? rest "") "the resource itself"
        (string-join (for/list ([seg (in-list (string-split rest "."))])
                       (define m (regexp-match #rx"^([^:]*):(.*)$" seg))
                       (if m (format "~a (slice ~a)" (cadr m) (caddr m)) seg))
                     " > ")))
  (define (value-words v)
    (define (coding c) (format "~a|~a~a" (hash-ref c 'system "") (hash-ref c 'code "")
                               (if (hash-ref c 'display #f) (format " \"~a\"" (hash-ref c 'display)) "")))
    (cond [(and (hash? v) (list? (hash-ref v 'coding #f)) (andmap hash? (hash-ref v 'coding)) (= (hash-count v) 1))
           (format "a CodeableConcept with coding ~a" (string-join (map coding (hash-ref v 'coding)) " and "))]
          [(and (hash? v) (hash-ref v 'code #f) (hash-ref v 'system #f) (andmap (lambda (k) (memq k '(system code display))) (hash-keys v)))
           (format "the coding ~a" (coding v))]
          [(string? v) (format "\"~a\"" v)]
          [(boolean? v) (if v "true" "false")]
          [(number? v) (number->string v)]
          [else (jsexpr->string v)]))
  (define (type-words t)
    (define profiles (map named (hash-ref t 'profile '())))
    (define targets (map named (hash-ref t 'targetProfile '())))
    (string-append (hash-ref t 'code "")
                   (if (pair? profiles) (format " conforming to ~a" (string-join profiles " or ")) "")
                   (if (pair? targets) (format " to ~a" (string-join targets " or ")) "")))
  (define (facet-words e)
    (define min (hash-ref e 'min #f)) (define max (hash-ref e 'max #f))
    (append
     (cond [(and min max) (list (format "cardinality ~a..~a" min max))]
           [min (list (format "minimum cardinality ~a" min))]
           [max (list (format "maximum cardinality ~a" max))]
           [else '()])
     (if (hash-has-key? e 'mustSupport) (list (if (hash-ref e 'mustSupport) "must be supported" "not must-support (stated)")) '())
     (if (pair? (hash-ref e 'type '()))
         (list (format "type restricted to ~a" (string-join (map type-words (hash-ref e 'type)) ", or ")))
         '())
     (let ([b (hash-ref e 'binding #f)])
       (if (and (hash? b) (hash-ref b 'valueSet #f))
           (list (format "bound (~a) to the value set ~a" (hash-ref b 'strength "?") (named (hash-ref b 'valueSet))))
           '()))
     (for/list ([(k v) (in-hash e)] #:when (regexp-match? #rx"^(fixed|pattern)" (symbol->string k)))
       (cond [(not (or (hash? v) (list? v))) (format "value fixed to ~a" (value-words v))]
             [(regexp-match? #rx"^fixed" (symbol->string k)) (format "fixed to exactly ~a" (value-words v))]
             [else (format "must match the pattern ~a (nothing more in the pattern)" (value-words v))]))
     (let ([sl (hash-ref e 'slicing #f)])
       (if (hash? sl)
           (list (format "sliced by ~a, ~a~a"
                         (string-join (for/list ([d (in-list (hash-ref sl 'discriminator '()))])
                                        (format "~a of `~a`" (hash-ref d 'type "?") (hash-ref d 'path "?")))
                                      " and ")
                         (hash-ref sl 'rules "open")
                         (if (hash-ref sl 'ordered #f) ", ordered" "")))
           '()))))
  (string-append
   "## Requirements\n\n"
   (format "A constraint on ~a (a profile of ~a). For each element below, everything stated is required and nothing else is constrained:\n\n"
           (named (hash-ref sd 'baseDefinition "?")) type)
   (apply string-append
          (for/list ([e (in-list (hash-ref (hash-ref sd 'differential (hash)) 'element '()))] #:when (pair? (facets e)))
            (format "- ~a: ~a\n" (where (hash-ref e 'id)) (string-join (facet-words e) "; "))))))

;; ---- scoring --------------------------------------------------------------------------------------
(define (read-task dir) (call-with-input-file (build-path dir "task.rktd") read))

;; score-task : task-dir candidate [#:format] -> (hash …)
;; A Front is what a format's own checks make of a candidate: the artifacts (the IG's and the
;; candidate's resources), the errors in all, the diagnostics (errors and warnings) in the
;; candidate, and their text for the next round.
;; Everything after it is the same for both formats: what is scored is FHIR.
(struct front (artifacts errors in-candidate text))

(define (score-task dir candidate #:format [fmt 'fsh])
  (define t (read-task dir))
  (define url (hash-ref t 'url))
  (define work (make-temporary-directory "spec-bench-~a"))
  (define proj (build-path work "project"))
  (copy-directory/files (build-path dir "project") proj)
  ;; the packages: the IG's dependencies and core
  (define cfg (read-ig-config (find-config proj)))
  (define-values (deps _missing) (dependency-packages (ig-config-dependencies cfg)))
  (define core (spec-package-path (if (regexp-match? #rx"^4" (ig-config-fhir-version cfg)) "hl7.fhir.r4.core.tgz" "hl7.fhir.r5.core.tgz")))
  (define own (build-path work "candidate.tgz"))
  (define f (if (eq? fmt 'fsh)
                (fsh-front proj candidate)
                (json-front proj candidate url cfg own deps core)))
  (define artifacts (front-artifacts f))
  (define cand-sd (findf (lambda (a) (and (equal? (hash-ref a 'resourceType #f) "StructureDefinition") (equal? (hash-ref a 'url #f) url))) artifacts))
  (define published (hash-ref t 'published))
  (define pub-sd (for/first ([x (in-list (let-values ([(_m rs _e) (read-package published)]) rs))] #:when (equal? (hash-ref (cdr x) 'url #f) url)) (cdr x)))
  (define-values (fid-ok fid-total extra) (fidelity pub-sd cand-sd))
  (define missed (missed-facets pub-sd cand-sd))
  (define (claims? js) (let ([m (hash-ref js 'meta #f)]) (and (hash? m) (list? (hash-ref m 'profile '())) (member url (hash-ref m 'profile '())) #t)))
  (define rejections '())                            ; why examples failed: (file-or-id path message)
  (define (errors-of js [label (hash-ref js 'id "?")])
    (define es (for/list ([i (in-list (validate-issues (strip-jnum js)))] #:when (member (issue-severity i) '("error" "fatal"))) i))
    (for ([i (in-list (take es (min 3 (length es))))])
      (set! rejections (cons (format "~a: ~a ~a" label (issue-path i) (issue-msg i)) rejections)))
    (length es))
  ;; accepts: the IG's published examples of this profile against the candidate's profile
  (define pub-examples (for/list ([x (in-list (let-values ([(_m _r xs) (read-package published)]) xs))] #:when (claims? (cdr x))) (cdr x)))
  (unless (file-exists? own) (pack-package! own cfg artifacts (hash)))
  (define accepted
    (if cand-sd
        (parameterize ([current-sd-packages (append (list own) deps (list core))])
          (for/sum ([x (in-list pub-examples)]) (if (zero? (errors-of x)) 1 0)))
        0))
  ;; conforms: the candidate's examples against the published profile
  (define cand-examples (filter (lambda (a) (and (string? (hash-ref a 'resourceType #f)) (not (equal? (hash-ref a 'resourceType) "StructureDefinition")) (claims? a))) artifacts))
  (define conforming
    (parameterize ([current-sd-packages (append (list published) deps (list core))])
      (for/sum ([x (in-list cand-examples)]) (if (zero? (errors-of x (format "candidate ~a" (hash-ref x 'id "?")))) 1 0))))
  (delete-directory/files work #:must-exist? #f)
  (hasheq 'task (hash-ref t 'profile)
          'format (symbol->string fmt)
          'check_errors (front-errors f)
          'candidate_diagnostics (front-in-candidate f)
          'profile_compiled (and cand-sd #t)
          'fidelity (list fid-ok fid-total)
          'extra_constrained_elements extra
          'missed_facets missed
          'accepts_published_examples (list accepted (length pub-examples))
          'examples_conform_to_published (list conforming (length cand-examples))
          'rejections (reverse rejections)
          'diagnostics_text (string-replace (front-text f) (path->string proj) "")))

;; fsh-front : project-dir fsh -> Front   the candidate as a file of the project, `fsh check`ed
(define (fsh-front proj candidate)
  (define cand-file (build-path proj "input" "fsh" "zz-candidate.fsh"))
  (make-directory* (build-path proj "input" "fsh"))
  (call-with-output-file cand-file (lambda (o) (write-string candidate o)))
  (define r (check-fsh-project proj))
  (define in-candidate
    (for/list ([d (in-list (check-report-diagnostics r))]
               #:when (let ([l (diagnostic-loc d)]) (and l (string? (loc-source l)) (string-suffix? (loc-source l) "zz-candidate.fsh"))))
      d))
  (define errors (for/sum ([d (in-list (check-report-diagnostics r))]) (if (eq? (diagnostic-severity d) 'error) 1 0)))
  (define text (with-output-to-string
                 (lambda () (parameterize ([current-error-port (current-output-port)])
                              (emit-diagnostics in-candidate #:format 'text
                                                #:text-of (lambda (s) (and s (hash-ref (check-report-texts r) s #f))))))))
  (front (check-report-artifacts r) errors (length in-candidate) text))

;; candidate-resources : json-text -> (values (listof resource) (listof string))   a JSON array of
;; resources, a Bundle's entries or one resource; what is not, said
(define (candidate-resources text)
  (define js (with-handlers ([exn:fail? (lambda (e) (exn-message e))]) (string->jsexpr text)))
  (define (resource? v) (and (hash? v) (string? (hash-ref v 'resourceType #f))))
  (cond [(string? js) (values '() (list (format "the answer is not JSON: ~a" js)))]
        [(and (list? js) (andmap resource? js)) (values js '())]
        [(and (resource? js) (equal? (hash-ref js 'resourceType) "Bundle"))
         (values (for/list ([e (in-list (hash-ref js 'entry '()))] #:when (and (hash? e) (resource? (hash-ref e 'resource #f)))) (hash-ref e 'resource)) '())]
        [(resource? js) (values (list js) '())]
        [else (values '() (list "the answer is not a JSON array of FHIR resources"))]))

;; json-front : project-dir json url cfg own deps core -> Front   the candidate's resources beside the
;; IG's own (compiled from its FSH), each validated as FHIR — the profile against StructureDefinition,
;; the examples against the base types and the profiles they claim, the candidate's among them — the
;; checks `fsh check` makes of an FSH candidate, made of the representation itself
(define (json-front proj candidate url cfg own deps core)
  (define-values (resources problems) (candidate-resources candidate))
  (define ig (project-artifacts (compile-project proj)))
  (define cand-urls (for/list ([r (in-list resources)] #:when (hash-ref r 'url #f)) (hash-ref r 'url)))
  (define artifacts (append (filter (lambda (a) (not (member (hash-ref a 'url #f) cand-urls))) ig) resources))
  (pack-package! own cfg artifacts (hash))
  (define lines
    (append problems
            (if (or (pair? problems) (findf (lambda (r) (equal? (hash-ref r 'url #f) url)) resources)) '()
                (list (format "no StructureDefinition with url ~a in the answer" url)))
            (parameterize ([current-sd-packages (append (list own) deps (list core))])
              (for*/list ([r (in-list resources)]
                          [i (in-list (validate-issues (strip-jnum r)))]
                          #:when (member (issue-severity i) '("error" "fatal")))
                (format "~a/~a: ~a: ~a" (hash-ref r 'resourceType) (hash-ref r 'id "?") (issue-path i) (issue-msg i))))))
  (front artifacts (length lines) (length lines) (string-append* (map (lambda (l) (string-append l "\n")) lines))))

;; json-oracle : task-dir -> string   the published profile (its differential, no snapshot or text) and
;; the published examples that claim it, as a JSON array: what a perfect JSON answer would be
(define (json-oracle dir)
  (define t (read-task dir))
  (define url (hash-ref t 'url))
  (define-values (_m rs xs) (read-package (hash-ref t 'published)))
  (define sd (for/first ([x (in-list rs)] #:when (equal? (hash-ref (cdr x) 'url #f) url)) (cdr x)))
  (define examples (for/list ([x (in-list xs)]
                              #:when (let ([m (hash-ref (cdr x) 'meta #f)]) (and (hash? m) (member url (hash-ref m 'profile '())))))
                     (cdr x)))
  (jsexpr->string (cons (hash-remove (hash-remove sd 'snapshot) 'text) examples)))

;; ---- fidelity: facets of a differential element -----------------------------------------------------
;; fidelity : published-sd candidate-sd|#f -> (values matched total extra)
(define (fidelity pub cand)
  (define pub-els (if pub (hash-ref (hash-ref pub 'differential (hash)) 'element '()) '()))
  (define cand-els (if cand (for/hash ([e (in-list (hash-ref (hash-ref cand 'differential (hash)) 'element '()))]) (values (hash-ref e 'id) e)) (hash)))
  (define-values (ok total)
    (for*/fold ([ok 0] [total 0]) ([e (in-list pub-els)] [f (in-list (facets e))])
      (define c (hash-ref cand-els (hash-ref e 'id) #f))
      (values (if (and c (member f (facets c))) (add1 ok) ok) (add1 total))))
  (define pub-ids (map (lambda (e) (hash-ref e 'id)) pub-els))
  (define extra (for/sum ([(id e) (in-hash cand-els)]) (if (or (member id pub-ids) (null? (facets e))) 0 1)))
  (values ok total extra))

;; missed-facets : published-sd candidate-sd|#f -> (listof (list element-id facet published candidate))
;; each published facet the candidate lacks, as text: what was published, and what the candidate
;; says of that facet there ("absent" when it says nothing; "no element" when it lacks the element)
(define (missed-facets pub cand)
  (define pub-els (if pub (hash-ref (hash-ref pub 'differential (hash)) 'element '()) '()))
  (define cand-els (if cand (for/hash ([e (in-list (hash-ref (hash-ref cand 'differential (hash)) 'element '()))]) (values (hash-ref e 'id #f) e)) (hash)))
  (define (show v) (let ([t (if (string? v) v (format "~s" (if (or (hash? v) (list? v)) (with-handlers ([exn:fail? (lambda (_) v)]) (jsexpr->string v)) v)))])
                     (if (> (string-length t) 160) (string-append (substring t 0 160) "…") t)))
  (for*/list ([e (in-list pub-els)] [f (in-list (facets e))]
              #:unless (let ([c (hash-ref cand-els (hash-ref e 'id) #f)]) (and c (member f (facets c)))))
    (define c (hash-ref cand-els (hash-ref e 'id) #f))
    (define theirs (and c (assq (car f) (facets c))))
    (list (hash-ref e 'id) (symbol->string (car f)) (show (cdr f))
          (cond [(not c) "no element"] [theirs (show (cdr theirs))] [else "absent"]))))

;; facets : element -> (listof (cons name value))   the constraints, normalised (versions dropped from
;; canonicals, type lists sorted); text (short/definition/comment) is not a constraint
(define (facets e)
  (define (unver u) (if (string? u) (regexp-replace #rx"[|].*$" u "") u))
  (append
   (for/list ([k (in-list '(min max mustSupport sliceName))] #:when (hash-has-key? e k)) (cons k (hash-ref e k)))
   (if (pair? (hash-ref e 'type '()))
       (list (cons 'type (sort (for/list ([t (in-list (hash-ref e 'type))])
                                 (format "~a ~a ~a" (hash-ref t 'code "") (map unver (hash-ref t 'profile '()))
                                         (sort (map unver (hash-ref t 'targetProfile '())) string<?)))
                               string<?)))
       '())
   (let ([b (hash-ref e 'binding #f)])
     (if (and (hash? b) (hash-ref b 'valueSet #f)) (list (cons 'binding (list (hash-ref b 'strength #f) (unver (hash-ref b 'valueSet))))) '()))
   ;; for a primitive value fixed[x] and pattern[x] are one constraint (FHIR: a primitive matches a
   ;; pattern only by being equal to it), so `* status = #active` and `… (exactly)` are one facet
   (for/list ([(k v) (in-hash e)] #:when (regexp-match? #rx"^(fixed|pattern)" (symbol->string k)))
     (cons (if (or (hash? v) (list? v)) k (string->symbol (regexp-replace #rx"^(fixed|pattern)" (symbol->string k) "value"))) v))
   (let ([s (hash-ref e 'slicing #f)])
     (if (hash? s) (list (cons 'slicing (list (hash-ref s 'discriminator '()) (hash-ref s 'rules #f)))) '()))))

;; ---- running a model ---------------------------------------------------------------------------------
;; run-task! : task-dir shell-command [#:rounds n #:timeout s #:format f] -> (listof score)
;; Each run gets runs/<stamp>/ with round-N.prompt.md, round-N.answer.txt, round-N.err.txt and
;; round-N.fsh (or .json); every round's score (with seconds, exit code, timeout, tokens) is appended
;; to results.jsonl. Rounds stop when the candidate checks clean, the model times out or fails, or at
;; `rounds`. A command that answers with Claude Code's JSON (`claude -p --output-format json`) is
;; unwrapped: its `result` is the answer, its `usage` the round's tokens.
(define (run-task! dir cmd #:rounds [rounds 3] #:timeout [timeout 1200] #:format [fmt 'fsh] #:prompt [kind 'design])
  (define lang (symbol->string fmt))
  (define base (file->string (build-path dir (format "prompt~a~a.md" (if (eq? kind 'requirements) "-req" "") (if (eq? fmt 'fsh) "" "-json")))))
  (define run-dir (build-path dir "runs" (format "~a-~a-~a-~a" (current-seconds) (current-milliseconds) kind lang)))
  (make-directory* run-dir)
  (let loop ([round 1] [prompt base] [acc '()])
    (define (file ext) (build-path run-dir (format "round-~a.~a" round ext)))
    (call-with-output-file (file "prompt.md") (lambda (o) (write-string prompt o)))
    (define-values (code seconds timed-out?) (ask cmd (file "prompt.md") (file "answer.txt") (file "err.txt") timeout))
    (define-values (answer usage) (unwrapped (file->string (file "answer.txt"))))
    (define text (extract-block answer lang))
    (call-with-output-file (file lang) (lambda (o) (write-string text o)))
    (define answered? (and (eqv? code 0) (not timed-out?) (positive? (string-length (string-trim text)))))
    (define s (hash-set* (if answered? (score-task dir text #:format fmt) (hasheq 'task (hash-ref (read-task dir) 'profile) 'format lang))
                         'prompt (symbol->string kind)
                         'round round 'model_command cmd 'seconds seconds 'exit_code code
                         'timed_out timed-out? 'answered answered? 'run (path->string run-dir)
                         'answer_chars (string-length text)
                         'input_tokens (hash-ref usage 'input_tokens (json-null))
                         'output_tokens (hash-ref usage 'output_tokens (json-null))
                         'thinking_tokens (hash-ref usage 'thinking_tokens (json-null))))
    (call-with-output-file (build-path dir "results.jsonl") #:exists 'append
      (lambda (o) (write-json (hash-set s 'candidate text) o) (newline o)))
    (define acc* (append acc (list s)))
    (if (or (not answered?) (= round rounds) (zero? (hash-ref s 'candidate_diagnostics)))
        acc*
        (loop (add1 round)
              (string-append base "\n\n## Your previous answer\n\n```" lang "\n" text "\n```\n\n"
                             (if (eq? fmt 'fsh)
                                 "## `fsh check` reported (zz-candidate.fsh is your answer)\n\n```\n"
                                 "## Validating these resources reported\n\n```\n")
                             (hash-ref s 'diagnostics_text) "```\n\n"
                             (format "Fix these and reply with the complete corrected answer in ONE ```~a block.\n" lang))
              acc*))))

;; unwrapped : text -> (values answer usage)   Claude Code's `--output-format json` reply taken apart
;; (`usage`: input tokens counted with the cache's, and output tokens); any other text is the answer
(define (unwrapped text)
  (define js (with-handlers ([exn:fail? (lambda (_) #f)]) (string->jsexpr text)))
  (cond [(and (hash? js) (string? (hash-ref js 'result #f)) (hash? (hash-ref js 'usage #f)))
         (define u (hash-ref js 'usage))
         (define (n k) (let ([v (hash-ref u k 0)]) (if (real? v) v 0)))
         (define details (let ([d (hash-ref u 'output_tokens_details #f)]) (if (hash? d) d (hasheq))))
         (values (hash-ref js 'result)
                 (hasheq 'input_tokens (+ (n 'input_tokens) (n 'cache_read_input_tokens) (n 'cache_creation_input_tokens))
                         'output_tokens (n 'output_tokens)
                         ;; the model's thinking, inside output_tokens: spent whatever the answer's form
                         'thinking_tokens (let ([v (hash-ref details 'thinking_tokens 0)]) (if (real? v) v 0))))]
        [else (values text (hasheq))]))

(module+ test
  (require rackunit)
  ;; facets ignore text and canonical versions
  (check-equal? (facets (hasheq 'id "O.code" 'short "x" 'min 1 'binding (hasheq 'strength "required" 'valueSet "http://v|1.0")))
                (list (cons 'min 1) (cons 'binding (list "required" "http://v"))))
  (define-values (ok total extra)
    (fidelity (hasheq 'differential (hasheq 'element (list (hasheq 'id "O.a" 'min 1 'max "1") (hasheq 'id "O.b" 'mustSupport #t))))
              (hasheq 'differential (hasheq 'element (list (hasheq 'id "O.a" 'min 1) (hasheq 'id "O.c" 'max "0"))))))
  (check-equal? (list ok total extra) '(1 3 1))
  ;; fixed and pattern are one facet for a primitive, two for a complex value
  (check-equal? (facets (hasheq 'id "O.status" 'fixedCode "final")) (facets (hasheq 'id "O.status" 'patternCode "final")))
  (check-not-equal? (facets (hasheq 'id "O.code" 'fixedCoding (hasheq 'code "a"))) (facets (hasheq 'id "O.code" 'patternCoding (hasheq 'code "a"))))
  ;; Claude Code's JSON reply is unwrapped, its tokens kept; other text is the answer
  (let-values ([(a u) (unwrapped "{\"result\":\"```fsh\\nX\\n```\",\"usage\":{\"input_tokens\":3,\"cache_read_input_tokens\":10,\"output_tokens\":7}}")])
    (check-equal? (list a (hash-ref u 'input_tokens) (hash-ref u 'output_tokens)) '("```fsh\nX\n```" 13 7)))
  (let-values ([(a u) (unwrapped "plain")]) (check-equal? (list a u) (list "plain" (hasheq))))
  ;; a candidate's resources: an array, a Bundle's entries, one resource; anything else said
  (let-values ([(rs ps) (candidate-resources "[{\"resourceType\":\"Patient\"}]")]) (check-equal? (list (length rs) ps) '(1 ())))
  (let-values ([(rs ps) (candidate-resources "{\"resourceType\":\"Bundle\",\"entry\":[{\"resource\":{\"resourceType\":\"Patient\"}}]}")]) (check-equal? (length rs) 1))
  (let-values ([(rs ps) (candidate-resources "not json")]) (check-equal? (length ps) 1)))
