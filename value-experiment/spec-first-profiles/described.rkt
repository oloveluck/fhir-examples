#lang racket/base

;;; described.rkt — experiment S2 of value-experiment/PROTOCOL.md: implementations of "is this
;;; resource valid against the profile?" written by independent agents from the profile as its
;;; guide describes it in words (N) or as FHIR Shorthand (F), held to HL7's validator's verdicts
;;; on resources none of them saw. The task, the cases, the sample, the tools and the scoring are
;;; V-profile's (../verify/); the one factor is how the profile is described.
;;;
;;;   racket described.rkt run OUT [--arms N,F] [--only id,id] [--parallel 4] [--model M] [--resume]
;;;   racket described.rkt score OUT
;;;   racket described.rkt report OUT|FILE [JSON-BUILT.json]   the comparison the protocol states
;;;   racket described.rkt misses OUT|FILE                     the held-out verdicts missed, by kind of change
;;;   racket described.rkt strata OUT|FILE                     after the fact: the misses by what decides a case
;;;   racket described.rkt keep OUT FILE                       the scored run as one file
;;;
;;; Data definitions.
;;; An Arm is 'N | 'F.  A session's id is "<profile's short name>-<i>-<arm>", its directory OUT/<id>.
;;; An Impl and an Outcome are ../implementers.rkt's: the unit is the profile, an outcome's answer
;;;   the verdict said (#t, #f) or #f when the implementation gave none (an error).

(require racket/file racket/list racket/string racket/math json
         (only-in fsh/decompile fhir->fsh)
         (only-in fsh/compile fsh->fhir)
         (only-in fsh/context fsh-fhir-version canonical-base)
         (only-in fhir/package-set package-set)
         (only-in fhir/sd/sd-index current-sd-packages)
         "narrative.rkt"
         (except-in "../verify/profile-cases.rkt" agreement) "../verify/profile-materials.rkt"
         (only-in "../verify/profile-verify.rkt" build-prompt score-one! allowed forbidden builtin session-turns implementers)
         "../implementers.rkt"
         (only-in "../../agent-bench/run-agent.rkt" run-item in-parallel audit current-resume? read-json-file write-json-file))

(provide arms profile-fsh restated task-prompt described-text prepare! read-impls)

(define arms '(N F))

;; ---- the two descriptions ---------------------------------------------------------------------------
;; in-guide : (-> any) -> any   under the packages the profiles were published with
(define (in-guide thunk)
  (parameterize ([current-sd-packages (package-set guide-package)] [fsh-fhir-version "4.0.1"]
                 [canonical-base "http://hl7.org/fhir/us/core"])
    (thunk)))

;; profile-fsh : Profile -> string   the published StructureDefinition as FHIR Shorthand
(define (profile-fsh p) (in-guide (lambda () (fhir->fsh (profile-definition p)))))

;; What decides validity in a differential element, in one compared form.
(define deciding '(min max type binding constraint slicing sliceName contentReference))
(define (pin? k) (regexp-match? #rx"^(fixed|pattern|minValue|maxValue|maxLength)" (symbol->string k)))
(define (numbers v)
  (cond [(hash? v) (for/hasheq ([(k x) (in-hash v)]) (values k (numbers x)))] [(list? v) (map numbers v)]
        [(number? v) (exact->inexact v)] [else v]))
(define (fact k v)
  (numbers
   (case k
     [(type) (for/list ([t (in-list v)]) (list (hash-ref t 'code #f) (hash-ref t 'profile '()) (hash-ref t 'targetProfile '())))]
     [(constraint) (for/list ([c (in-list v)]) (list (hash-ref c 'key) (hash-ref c 'severity #f) (hash-ref c 'expression #f)))]
     [(binding) (list (hash-ref v 'strength #f) (hash-ref v 'valueSet #f))]
     [(slicing) (list (hash-ref v 'rules #f) (hash-ref v 'ordered #f)
                      (for/list ([d (in-list (hash-ref v 'discriminator '()))]) (list (hash-ref d 'type) (hash-ref d 'path))))]
     [else v])))

;; restated : Profile -> (listof (list element-id key published compiled))
;; the FSH compiled back, against the published differential: every deciding property of every
;; published element that does not come back the same. What is left is what the published
;; differential says again though the base says it (see the test).
(define (restated p)
  (define sd (profile-definition p))
  (define back (in-guide (lambda () (fsh->fhir (fhir->fsh sd)))))
  (define mine (findf (lambda (r) (equal? (hash-ref r 'id #f) p)) (if (list? back) back (list back))))
  (define (elements x) (hash-ref (hash-ref x 'differential) 'element))
  (define by-id (for/hash ([e (in-list (elements mine))]) (values (hash-ref e 'id) e)))
  (for*/list ([e (in-list (elements sd))]
              [o (in-value (hash-ref by-id (hash-ref e 'id) #f))]
              [k (in-list (if o (remove-duplicates (append (hash-keys e) (hash-keys o))) '(absent)))]
              #:when (or (not o) (memq k deciding) (pin? k))
              [a (in-value (and o (hash-has-key? e k) (fact k (hash-ref e k))))]
              [b (in-value (and o (hash-has-key? o k) (fact k (hash-ref o k))))]
              #:unless (and o (equal? a b)))
    (list (hash-ref e 'id) k a b)))

;; ---- a session's directory and prompt ---------------------------------------------------------------
;; the lines of V-profile's prompt that name the description, and each arm's in their place
(define json-lines
  (string-append
   "- PROFILE.md: the profile, what is in spec/, and what valid means\n"
   "- spec/: the profile's published definition and the definitions it rests on (FHIR JSON)\n"))
(define spec-line
  "- spec/: the published definitions the profile rests on (FHIR JSON): its resource type's, FHIR's datatypes', the extensions', the value sets and code systems\n")
(define (description-line arm)
  (case arm
    [(N) "- NARRATIVE.md: the profile as its implementation guide describes it in words: the text of the guide's page for the profile, up to its formal views\n"]
    [(F) "- profile.fsh: the profile in FHIR Shorthand (FSH): everything it requires of its resource type\n"]))

;; task-prompt : Profile Arm -> string   V-profile's build prompt, but for the lines that name the
;; description
(define (task-prompt p arm)
  (define j (build-prompt p))
  (unless (string-contains? j json-lines) (error 'task-prompt "V-profile's prompt has changed"))
  (string-replace j json-lines
                  (string-append "- PROFILE.md: the profile, what is in this directory, and what valid means\n"
                                 (description-line arm) spec-line)))

;; described-text : Profile Arm -> string   PROFILE.md
(define (described-text p arm)
  (string-append
   (profile-heading p)
   "## What is in this directory\n\n"
   (description-line arm)
   "- spec/: published definitions (FHIR JSON), each without its generated text:\n"
   (regexp-replace* #rx"(?m:^- )" (spec-rest-text p) "  - ")
   valid-means))

;; prepare! : Profile Arm dir -> void   what an implementer is given
(define (prepare! p arm dir)
  (make-directory* dir)
  (display-to-file (described-text p arm) (build-path dir "PROFILE.md") #:exists 'truncate)
  (display-to-file contract-text (build-path dir "CONTRACT.md") #:exists 'truncate)
  (write-spec! p (build-path dir "spec"))
  (delete-file (build-path dir "spec" "profile.json"))
  (case arm
    [(N) (copy-file (narrative-file p) (build-path dir "NARRATIVE.md") #t)]
    [(F) (display-to-file (profile-fsh p) (build-path dir "profile.fsh") #:exists 'truncate)])
  (write-sample! p (build-path dir "sample"))
  (copy-file try-script (build-path dir "try.py") #t))

(define try-script (build-path (collection-path "fhir-examples") "value-experiment" "verify" "profile-try.py"))

;; ---- run ----------------------------------------------------------------------------------------------
(define (session-id p arm i) (format "~a-~a-~a" (short-name p) i arm))
;; sessions : (listof Arm) -> (listof (list id Profile Arm))
(define (sessions [of arms])
  (for*/list ([p (in-list (profiles))] [arm (in-list of)] [i (in-range 1 (add1 implementers))])
    (list (session-id p arm i) p arm)))

;; run-one! : dir id Profile Arm model -> void
(define (run-one! out id p arm model)
  (define work (build-path out id))
  (define rec
    (run-item id (task-prompt p arm) work model (allowed 'B)
              #:prepare (lambda () (prepare! p arm work))
              #:builtin builtin #:timeout 3000 #:max-turns session-turns))
  (define bad (audit rec forbidden))
  (unless (null? bad) (display-lines-to-file bad (build-path work "AUDIT") #:exists 'truncate))
  (printf "~a ~as in ~a out ~a turns ~a~a~a~a\n" id (hash-ref rec 'seconds) (hash-ref rec 'input_tokens)
          (hash-ref rec 'output_tokens) (hash-ref rec 'turns)
          (if (file-exists? (build-path work "validator.py")) "" "  no validator.py")
          (if (null? bad) "" "  AUDIT")
          (if (directory-exists? (build-path work "_outside")) "  WROTE OUTSIDE" ""))
  (flush-output))

;; ---- read -----------------------------------------------------------------------------------------------
;; outcomes : (hash symbol jsexpr) -> (hash case Outcome)   a score.json's cases
(define (outcomes cases)
  (for/hash ([(c v) (in-hash cases)])
    (define said (hash-ref v 'said))
    (values (symbol->string c) (outcome (and (hash-ref v 'sample) #t) (and (hash-ref v 'right) #t) (if (boolean? said) (list said) #f)))))

;; read-impls : path -> (listof Impl)   a scored run's directory, or the file kept of one
(define (read-impls path)
  (cond
    [(directory-exists? path)
     (for/list ([s (in-list (sessions))] #:when (file-exists? (build-path path (car s) "score.json")))
       (define rec (read-json-file (build-path path (car s) "record.json")))
       (impl (cadr s) (caddr s)
             (outcomes (hash-ref (read-json-file (build-path path (car s) "score.json")) 'cases))
             (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns))])
               (values k (let ([v (hash-ref rec k 0)]) (if (real? v) v 0))))))]
    [else
     (for/list ([r (in-list (read-json-file path))])
       (impl (hash-ref r 'profile) (string->symbol (hash-ref r 'arm)) (outcomes (hash-ref r 'cases)) (hash-ref r 'cost)))]))

;; keep! : dir path -> void   the scored run as one file: each implementation's verdicts and cost
(define (keep! out file)
  (write-json-file
   file
   (for/list ([s (in-list (sessions))] #:when (file-exists? (build-path out (car s) "score.json")))
     (define rec (read-json-file (build-path out (car s) "record.json")))
     (hasheq 'id (car s) 'profile (cadr s) 'arm (symbol->string (caddr s))
             'cases (for/hasheq ([(c v) (in-hash (hash-ref (read-json-file (build-path out (car s) "score.json")) 'cases))])
                      (values c (hasheq 'sample (hash-ref v 'sample) 'right (hash-ref v 'right) 'said (hash-ref v 'said))))
             'cost (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns))])
                     (values k (let ([v (hash-ref rec k 0)]) (if (real? v) v 0))))
             'audit (file-exists? (build-path out (car s) "AUDIT"))))))

;; json-built : path -> (listof Impl)   V-profile's kept run: the implementations as built from the
;; StructureDefinition (arm 'J). The kept file says right or not, so a verdict is the expected one
;; or its opposite; an implementation that gave no verdict counts as having given the wrong one.
(define (json-built file)
  (for/list ([r (in-list (read-json-file file))])
    (define p (string-append "us-core-" (regexp-replace #rx"-[0-9]+$" (hash-ref r 'start) "")))
    (define t (truth p))
    (impl p 'J
          (for/hash ([(c right) (in-hash (hash-ref r 'before))])
            (define name (symbol->string c))
            (values name (outcome #f (and right #t) (list (if right (hash-ref t name) (not (hash-ref t name)))))))
          (hash-ref (hash-ref r 'cost) 'B))))

;; ---- report ---------------------------------------------------------------------------------------------
(define (percent x) (format "~a%" (/ (round (* 1000.0 x)) 10.0)))
(define (points x) (format "~a~a" (if (negative? x) "" "+") (/ (round (* 1000.0 x)) 10.0)))
(define (thousands x) (format "~ak" (/ (round (/ x 100.0)) 10.0)))
(define (padded s n) (string-append s (make-string (max 1 (- n (string-length s))) #\space)))
(define arm-words (hash 'N "the narrative (N)" 'F "FSH (F)" 'J "the StructureDefinition as JSON (J, built 2026-11-22)"))

(define (report impls [reference '()])
  (define every (append impls reference))
  (define shown (filter (lambda (a) (pair? (of-arm every a))) '(N F J)))
  (printf "implementations: ~a\n"
          (string-join (for/list ([a (in-list shown)]) (format "~a from ~a" (length (of-arm every a)) (hash-ref arm-words a))) ", "))
  (printf "held-out cases: ~a\n\n"
          (for/sum ([u (in-list (units impls))]) (length (held-cases (car (of-arm impls (impl-arm (car impls)) u))))))
  (printf "~a~a\n" (padded "right, each implementer; agreement" 42) "")
  (for ([u (in-list (units impls))])
    (printf "  ~a\n" (short-name u))
    (for ([a (in-list shown)])
      (define mine (of-arm every a u))
      (printf "    ~a ~a   ~a   all five the same on ~a\n" a
              (string-join (map (lambda (i) (padded (percent (share-right (list i))) 7)) mine) "")
              (padded (percent (share-right mine)) 7) (percent (agreement mine)))))
  (define d (difference impls 'F 'N))
  (define ci (bootstrap-difference impls 'F 'N))
  (define ad (- (agreement (of-arm impls 'F)) (agreement (of-arm impls 'N))))
  (define aci (agreement-interval impls 'F 'N))
  (printf "\nright        N ~a, F ~a: F − N = ~a points (95% interval ~a to ~a; permutation p = ~a)\n"
          (percent (share-right (of-arm impls 'N))) (percent (share-right (of-arm impls 'F)))
          (points d) (points (car ci)) (points (cdr ci)) (exact->inexact (/ (round (* 10000 (permutation-p impls 'F 'N))) 10000)))
  (printf "agreement    N ~a, F ~a: F − N = ~a points (95% interval ~a to ~a)\n"
          (percent (agreement (of-arm impls 'N))) (percent (agreement (of-arm impls 'F)))
          (points ad) (points (car aci)) (points (cdr aci)))
  (define (whole arm) (count (lambda (i) (= 1 (share-right (list i)))) (of-arm every arm)))
  (printf "every case   implementations right on every held-out case: ~a\n"
          (string-join (for/list ([a (in-list shown)]) (format "~a ~a of ~a" a (whole a) (length (of-arm every a)))) ", "))
  (define (cost-mean arm key) (mean (map (lambda (i) (hash-ref (impl-cost i) key 0)) (of-arm every arm))))
  (for ([a (in-list shown)])
    (printf "~a an implementation from ~a: ~a input and ~a output tokens, ~a turns, ~a s\n"
            (if (eq? a (car shown)) "cost        " "            ") a
            (thousands (cost-mean a 'input_tokens)) (thousands (cost-mean a 'output_tokens))
            (exact->inexact (/ (round (* 10 (cost-mean a 'turns))) 10)) (exact-round (cost-mean a 'seconds))))
  (when (pair? reference)
    (printf "reference    J ~a right (not run again, part of no test); F − J = ~a points, N − J = ~a points\n"
            (percent (share-right (of-arm every 'J)))
            (points (- (share-right (of-arm every 'F)) (share-right (of-arm every 'J))))
            (points (- (share-right (of-arm every 'N)) (share-right (of-arm every 'J))))))
  (printf "verdict      ~a\n"
          (cond [(and (> (car ci) 0) (>= d 0.05)) "the language's implementers are right more often (the protocol's \"significant value\")"]
                [(> (car ci) 0) "the language's implementers are right more often, by less than the protocol's 5 points"]
                [(and (< (cdr ci) 0) (<= d -0.05)) "the narrative's implementers are right more often"]
                [(< (cdr ci) 0) "the narrative's implementers are right more often, by less than 5 points"]
                [else "no difference shown in being right"])))

;; kind-of : Profile case -> string   what was changed in a case (the published examples: "example")
(define (kind-of p c) (let ([k (change-kind c)]) (if k (format "~a" k) "example")))

;; misses : (listof Impl) (listof Impl) -> void   wrong held-out verdicts by the kind of change, for
;; each arm, and the cases every implementer of an arm got wrong
(define (misses impls [reference '()])
  (define every (append impls reference))
  (define shown (filter (lambda (a) (pair? (of-arm every a))) '(N F J)))
  (define kinds
    (remove-duplicates (for*/list ([u (in-list (units impls))] [c (in-list (held-cases (car (of-arm impls 'N u))))]) (kind-of u c))))
  (printf "wrong held-out verdicts by kind of change (of the verdicts given on cases of that kind)\n")
  (for ([k (in-list (sort kinds string<?))])
    (printf "  ~a" (padded k 22))
    (for ([a (in-list shown)])
      (define verdicts
        (for*/list ([i (in-list (of-arm every a))] [c (in-list (held-cases i))] #:when (equal? (kind-of (impl-unit i) c) k))
          (outcome-right? (hash-ref (impl-outcomes i) c))))
      (printf "  ~a ~a of ~a (~a)" a (count not verdicts) (length verdicts)
              (if (null? verdicts) "-" (percent (/ (count not verdicts) (length verdicts))))))
    (newline))
  (printf "\nheld-out cases every implementer of an arm got wrong\n")
  (for* ([u (in-list (units impls))] [c (in-list (held-cases (car (of-arm impls 'N u))))])
    (define (all-wrong? a) (let ([mine (of-arm every a u)]) (and (pair? mine) (andmap (lambda (i) (not (outcome-right? (hash-ref (impl-outcomes i) c)))) mine))))
    (define which (filter all-wrong? shown))
    (when (pair? which)
      (printf "  ~a  ~a  expected ~a  (~a)\n" (string-join (map symbol->string which) ",") c
              (if (hash-ref (truth u) c) "valid" "invalid") (short-name u)))))

;; decided-by : Profile case jsexpr -> string   AFTER THE FACT (not in the protocol's entry): what
;; decides a held-out case's verdict. "valid": HL7's validator passes it. "the profile": HL7's
;; refuses it and this toolkit's validator finds no error in it against its type alone, so the
;; refusal rests on something the profile adds. "FHIR": refused against the type alone as well.
;; The toolkit's validator only sorts the cases here; it scores nothing.
(define (decided-by p name resource)
  (cond [(hash-ref (truth p) name) "valid"]
        [(base-valid? resource) "the profile"]
        [else "FHIR"]))

;; strata : (listof Impl) (listof Impl) -> void   wrong held-out verdicts by what decides the case
(define (strata impls [reference '()])
  (define every (append impls reference))
  (define shown (filter (lambda (a) (pair? (of-arm every a))) '(N F J)))
  (define by
    (for*/hash ([u (in-list (units impls))] [c (in-list (cases u))])
      (values (cons u (car c)) (decided-by u (car c) (cdr c)))))
  (printf "AFTER THE FACT: wrong held-out verdicts by what decides the case\n")
  (for ([k (in-list '("valid" "FHIR" "the profile"))])
    (define n (for*/sum ([u (in-list (units impls))] [c (in-list (held-cases (car (of-arm impls 'N u))))])
                (if (equal? (hash-ref by (cons u c)) k) 1 0)))
    (printf "  ~a ~a cases" (padded k 12) n)
    (for ([a (in-list shown)])
      (define verdicts
        (for*/list ([i (in-list (of-arm every a))] [c (in-list (held-cases i))] #:when (equal? (hash-ref by (cons (impl-unit i) c)) k))
          (outcome-right? (hash-ref (impl-outcomes i) c))))
      (printf "   ~a ~a of ~a (~a)" a (count not verdicts) (length verdicts)
              (if (null? verdicts) "-" (percent (/ (count not verdicts) (length verdicts))))))
    (newline))
  ;; the two arms on the cases the profile decides, with the analysis of the whole
  (define (only-decided i)
    (impl (impl-unit i) (impl-arm i)
          (for/hash ([(c o) (in-hash (impl-outcomes i))]
                     #:when (and (not (outcome-sample? o)) (equal? (hash-ref by (cons (impl-unit i) c) #f) "the profile")))
            (values c o))
          (impl-cost i)))
  (define narrowed (filter (lambda (i) (positive? (hash-count (impl-outcomes i)))) (map only-decided impls)))
  (define d (difference narrowed 'F 'N))
  (define ci (bootstrap-difference narrowed 'F 'N))
  (printf "on the cases the profile decides: N ~a right, F ~a: F − N = ~a points (95% interval ~a to ~a; permutation p = ~a)\n"
          (percent (share-right (of-arm narrowed 'N))) (percent (share-right (of-arm narrowed 'F)))
          (points d) (points (car ci)) (points (cdr ci))
          (exact->inexact (/ (round (* 10000 (permutation-p narrowed 'F 'N))) 10000))))

;; ---- main -----------------------------------------------------------------------------------------------
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default)
    (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (usage) (eprintf "usage: racket described.rkt run|score|report|misses|keep OUT …\n") (exit 2))
  (when (< (length args) 2) (usage))
  (define out (cadr args))
  (case (car args)
    [("run")
     (define of (map string->symbol (string-split (option "--arms" "N,F") ",")))
     (define only (let ([o (option "--only" #f)]) (and o (string-split o ","))))
     (define model (option "--model" "sonnet"))
     (make-directory* out)
     (parameterize ([current-resume? (and (member "--resume" args) #t)])
       (void (in-parallel (string->number (option "--parallel" "4"))
                          (filter (lambda (s) (or (not only) (member (car s) only))) (sessions of))
                          (lambda (s) (run-one! out (car s) (cadr s) (caddr s) model)))))]
    [("score")
     (void (in-parallel 6 (filter (lambda (s) (directory-exists? (build-path out (car s)))) (sessions))
                        (lambda (s) (score-one! out (car s) (cadr s)))))]
    [("report" "misses" "strata")
     (define reference (if (and (pair? (cddr args)) (not (regexp-match? #rx"^--" (caddr args)))) (json-built (caddr args)) '()))
     ((case (car args) [("report") report] [("misses") misses] [else strata]) (read-impls out) reference)]
    [("keep") (keep! out (caddr args))]
    [else (usage)]))

(module+ test
  (require rackunit (only-in racket/path find-relative-path))
  ;; the FSH carries the definition: compiled back, what does not come back the same is a property
  ;; the published differential restates from the base — a type list, a max — or a slice's default
  ;; bound that the compiler writes and the publisher left out
  (for ([p (in-list (profiles))])
    (define left (restated p))
    (check-true (pair? (regexp-match #rx"^Profile: " (profile-fsh p))) p)
    (for ([d (in-list left)])
      (check-true (and (memq (cadr d) '(type max min)) (or (not (caddr d)) (not (cadddr d))) #t)
                  (format "~a ~a" p d))))
  (check-equal? (length (append-map restated (profiles))) 34)
  ;; the two prompts differ in one line, and from V-profile's in the lines that name the description
  (let* ([p "us-core-patient"] [n (task-prompt p 'N)] [f (task-prompt p 'F)]
         [lines (lambda (s) (string-split s "\n"))])
    (check-equal? (length (filter (lambda (l) (not (member l (lines f)))) (lines n))) 1)
    (check-equal? (length (filter (lambda (l) (not (member l (lines (build-prompt p))))) (lines n))) 3)
    (check-regexp-match #rx"NARRATIVE.md" n)
    (check-regexp-match #rx"profile.fsh" f)
    (check-false (regexp-match? #rx"profile.json|published definition and" n)))
  ;; a session's directory: its description, no StructureDefinition of the profile, the rest alike
  (let ([dir (make-temporary-file "described-~a" 'directory)])
    (prepare! "us-core-organization" 'N (build-path dir "n"))
    (prepare! "us-core-organization" 'F (build-path dir "f"))
    (define (files d) (sort (for/list ([f (in-directory d)] #:when (file-exists? f)) (path->string (find-relative-path d f))) string<?))
    (check-equal? (remove "NARRATIVE.md" (files (build-path dir "n"))) (remove "profile.fsh" (files (build-path dir "f"))))
    (check-false (member "spec/profile.json" (files (build-path dir "n"))))
    (check-true (file-exists? (build-path dir "n" "spec" "types" "Organization.json")))
    (check-regexp-match #rx"NARRATIVE.md" (file->string (build-path dir "n" "PROFILE.md")))
    (check-false (regexp-match? #rx"profile.json" (file->string (build-path dir "f" "PROFILE.md"))))
    (delete-directory/files dir))
  ;; the analysis reads implementations: two arms, a difference
  (let* ([o (lambda (right) (outcome #f right (list right)))]
         [mk (lambda (arm rights) (impl "u" arm (for/hash ([r (in-list rights)] [k (in-naturals)]) (values (format "c~a" k) (o r))) (hasheq 'input_tokens 10)))]
         [impls (list (mk 'N '(#t #f #f #t)) (mk 'F '(#t #t #t #t)))])
    (check-equal? (difference impls 'F 'N) 1/2)))
