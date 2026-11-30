#lang racket/base

;;; every.rkt — S2's second set of cases (value-experiment/PROTOCOL.md, "S2 after its run"): every
;;; single change of V-profile's catalogue to every held-out example of the six profiles, each
;;; judged by HL7's validator against the profile and against the resource's type alone, and the
;;; implementations S2 built (and V-profile's, for reference) held to them.
;;;
;;;   racket every.rkt write DIR            DIR/<profile>/{profile,type}/<case>.json
;;;   racket every.rkt label DIR JAR        HL7's validator over both; truth-every/<profile>.json
;;;   racket every.rkt score RUN [JSON-RUN] FILE   each implementation's verdict for every case, kept as FILE
;;;   racket every.rkt report FILE          the comparison the protocol states
;;;   racket every.rkt misses FILE          the decided cases missed, by kind of change and by case
;;;
;;; Data definitions.
;;; A Case is (cons name resource); a name is "<example id>" or "<example id>~<kind>-<n>", n counting
;;;   every change of the example in the catalogue's order.
;;; A Truth is (hash name (cons profile-valid? type-valid?)): HL7's validator's two verdicts.
;;; A case the profile DECIDES is one refused against the profile and passed against the type.

(require racket/file racket/list racket/string racket/system racket/runtime-path json
         (except-in "../verify/profile-cases.rkt" agreement)
         (only-in "../verify/profile-materials.rkt" short-name)
         (only-in "../verify/profile-verify.rkt" call-valid truthy? implementers)
         "../implementers.rkt"
         (only-in "../../agent-bench/run-agent.rkt" in-parallel read-json-file write-json-file))

(provide every-cases without-claim stratum)

(define-runtime-path truth-dir "truth-every")

;; ---- the cases --------------------------------------------------------------------------------------
;; every-cases : Profile -> (listof Case)   each held-out example, then every change to it
(define (every-cases p)
  (append*
   (for/list ([ex (in-list (cdr (profile-examples p)))])
     (cons ex
           (for/list ([c (in-list (changes (cdr ex)))] [n (in-naturals 1)])
             (cons (format "~a~~~a-~a" (car ex) (car c) n) (caddr c)))))))

;; without-claim : jsexpr -> jsexpr   the resource claiming no profile (an empty `meta` left out)
(define (without-claim resource)
  (define m (hash-ref resource 'meta #f))
  (define rest (and (hash? m) (hash-remove m 'profile)))
  (cond [(not rest) resource]
        [(zero? (hash-count rest)) (hash-remove resource 'meta)]
        [else (hash-set resource 'meta rest)]))

;; write! : dir -> void
(define (write! dir)
  (for ([p (in-list (profiles))])
    (for ([way (in-list '("profile" "type"))])
      (define d (build-path dir p way))
      (when (directory-exists? d) (delete-directory/files d))
      (make-directory* d)
      (for ([c (in-list (every-cases p))])
        (call-with-output-file (build-path d (string-append (car c) ".json"))
          (lambda (o) (write-json (if (equal? way "type") (without-claim (cdr c)) (cdr c)) o)))))
    (printf "~a: ~a cases\n" p (length (every-cases p)))))

;; ---- truth: HL7's validator, twice ---------------------------------------------------------------------
;; verdicts : dir Profile string path -> (hash name boolean)   as profile-cases.rkt's `label!` runs it;
;; held to the profile, or (way "type") to nothing but the type
(define (verdicts dir p way jar)
  (define out (build-path dir (format "~a.~a.outcomes.json" p way)))
  (define log (build-path dir (format "~a.~a.log" p way)))
  (with-output-to-file log #:exists 'truncate
    (lambda ()
      (parameterize ([current-error-port (current-output-port)])
        (apply system* (find-executable-path "java") "-jar" (path->string (path->complete-path jar))
               (path->string (build-path dir p way)) "-version" "4.0.1" "-ig" (path->string guide-package)
               (append (if (equal? way "profile") (list "-profile" (profile-url p)) '())
                       (list "-tx" "n/a" "-allow-example-urls" "true" "-output" (path->string out)))))))
  (define result (call-with-input-file out read-json))
  (define outcomes (if (equal? (hash-ref result 'resourceType #f) "Bundle")
                       (map (lambda (e) (hash-ref e 'resource)) (hash-ref result 'entry '()))
                       (list result)))
  (for/hash ([oo (in-list outcomes)] #:when (outcome-file oo)) (values (outcome-file oo) (not (outcome-errors? oo)))))

;; label! : dir path -> void
(define (label! dir jar)
  (make-directory* truth-dir)
  (for ([p (in-list (profiles))])
    (define names (map car (every-cases p)))
    (define held (verdicts dir p "profile" jar))
    (define bare (verdicts dir p "type" jar))
    (for ([v (in-list (list held bare))] [way (in-list '("profile" "type"))])
      (unless (for/and ([n (in-list names)]) (hash-has-key? v n))
        (raise-user-error 'label "HL7's validator answered ~a of ~a cases of ~a against the ~a" (hash-count v) (length names) p way)))
    (call-with-output-file (build-path truth-dir (string-append p ".json")) #:exists 'truncate
      (lambda (o)
        (write-json (for/hasheq ([n (in-list names)])
                      (values (string->symbol n) (hasheq 'profile (hash-ref held n) 'type (hash-ref bare n))))
                    o)))
    (printf "~a: ~a cases; valid against the profile ~a, against the type alone ~a\n" p (length names)
            (count (lambda (n) (hash-ref held n)) names) (count (lambda (n) (hash-ref bare n)) names))))

;; truth-every : Profile -> Truth
(define (truth-every p)
  (for/hash ([(k v) (in-hash (read-json-file (build-path truth-dir (string-append p ".json"))))])
    (values (symbol->string k) (cons (hash-ref v 'profile) (hash-ref v 'type)))))

;; stratum : (cons boolean boolean) -> string   what decides a case
(define (stratum t)
  (cond [(car t) "valid"] [(cdr t) "the profile"] [else "FHIR"]))

;; ---- score ----------------------------------------------------------------------------------------------
;; implementations : dir (or/c #f dir) -> (listof (list id Profile Arm dir))   S2's sessions, and
;; V-profile's builds when their run's directory is given
(define (implementations run json-run)
  (append
   (for*/list ([p (in-list (profiles))] [arm (in-list '(N F))] [i (in-range 1 (add1 implementers))]
               [id (in-value (format "~a-~a-~a" (short-name p) i arm))]
               #:when (file-exists? (build-path run id "validator.py")))
     (list id p arm (build-path run id)))
   (if json-run
       (for*/list ([p (in-list (profiles))] [i (in-range 1 (add1 implementers))]
                   [id (in-value (format "~a-~a-B" (short-name p) i))]
                   #:when (file-exists? (build-path json-run id "validator.py")))
         (list (format "~a-~a-J" (short-name p) i) p 'J (build-path json-run id)))
       '())))

;; score! : dir (or/c #f dir) path -> void   every implementation over every case of its profile:
;; what it said (true, false, or the error), kept as one file
(define (score! run json-run file)
  (define all (implementations run json-run))
  (define said
    (in-parallel 4 all
                 (lambda (i)
                   (define cs (every-cases (cadr i)))
                   (define answers (call-valid (cadddr i) cs (build-path (cadddr i) "score-every.log")))
                   (hasheq 'id (car i) 'profile (cadr i) 'arm (symbol->string (caddr i))
                           'said (for/hasheq ([c (in-list cs)])
                                   (define a (hash-ref answers (car c)))
                                   (values (string->symbol (car c))
                                           (if (hash-ref a 'error #f) (format "ERROR ~a" (hash-ref a 'error)) (truthy? (hash-ref a 'answer #f)))))))))
  (write-json-file file said)
  (printf "~a implementations scored\n" (length said)))

;; ---- report ---------------------------------------------------------------------------------------------
;; impls-of : path (string -> boolean) -> (listof Impl)   the kept verdicts as implementations over
;; the cases whose stratum is wanted
(define (impls-of file wanted?)
  (for/list ([r (in-list (read-json-file file))])
    (define p (hash-ref r 'profile))
    (define t (truth-every p))
    (impl p (string->symbol (hash-ref r 'arm))
          (for/hash ([(c said) (in-hash (hash-ref r 'said))]
                     #:when (wanted? (stratum (hash-ref t (symbol->string c)))))
            (define expected (car (hash-ref t (symbol->string c))))
            (values (symbol->string c) (outcome #f (and (boolean? said) (eq? said expected)) (and (boolean? said) (list said)))))
          (hasheq))))

(define (percent x) (format "~a%" (/ (round (* 1000.0 x)) 10.0)))
(define (points x) (format "~a~a" (if (negative? x) "" "+") (/ (round (* 1000.0 x)) 10.0)))
(define (padded s n) (string-append s (make-string (max 1 (- n (string-length s))) #\space)))

;; compared : string (listof Impl) -> void   one stratum: each arm's share, F − N with its interval
(define (compared label impls)
  (define two (filter (lambda (i) (memq (impl-arm i) '(N F))) impls))
  (define with-cases (filter (lambda (i) (positive? (hash-count (impl-outcomes i)))) two))
  (define n (for/sum ([u (in-list (units with-cases))]) (length (held-cases (car (of-arm with-cases 'N u))))))
  (define d (difference with-cases 'F 'N))
  (define ci (bootstrap-difference with-cases 'F 'N))
  (define p (permutation-p with-cases 'F 'N))
  (define j (filter (lambda (i) (and (eq? (impl-arm i) 'J) (positive? (hash-count (impl-outcomes i))))) impls))
  (printf "~a ~a cases: N ~a, F ~a~a; F − N = ~a points (95% interval ~a to ~a; permutation p ~a)\n"
          (padded label 30) n (percent (share-right (of-arm with-cases 'N))) (percent (share-right (of-arm with-cases 'F)))
          (if (pair? j) (format ", J ~a" (percent (share-right j))) "")
          (points d) (points (car ci)) (points (cdr ci))
          (if (zero? p) "< 0.0001" (format "= ~a" (exact->inexact (/ (round (* 10000 p)) 10000)))))
  (values d ci))

(define (report file)
  (define decided (impls-of file (lambda (s) (equal? s "the profile"))))
  (define counts
    (for/fold ([h (hash)]) ([p (in-list (profiles))] #:when #t [(c t) (in-hash (truth-every p))])
      (hash-update h (stratum t) add1 0)))
  (printf "implementations: ~a\n"
          (string-join (for/list ([a (in-list '(N F J))] #:when (pair? (of-arm decided a))) (format "~a ~a" (length (of-arm decided a)) a)) ", "))
  (printf "cases: ~a; valid ~a, refused by FHIR itself ~a, decided by the profile ~a\n\n"
          (apply + (hash-values counts)) (hash-ref counts "valid" 0) (hash-ref counts "FHIR" 0) (hash-ref counts "the profile" 0))
  (printf "right on the cases the profile decides, each implementer\n")
  (for ([u (in-list (units decided))])
    (printf "  ~a (~a cases)\n" (short-name u) (hash-count (impl-outcomes (car (of-arm decided 'N u)))))
    (for ([a (in-list '(N F J))] #:when (pair? (of-arm decided a u)))
      (define mine (of-arm decided a u))
      (printf "    ~a ~a   ~a   all five the same on ~a\n" a
              (string-join (map (lambda (i) (padded (percent (share-right (list i))) 7)) mine) "")
              (padded (percent (share-right mine)) 7) (percent (agreement mine)))))
  (newline)
  (define-values (d ci) (compared "where the profile decides" decided))
  (compared "where FHIR itself refuses" (impls-of file (lambda (s) (equal? s "FHIR"))))
  (compared "where the resource is valid" (impls-of file (lambda (s) (equal? s "valid"))))
  (compared "every case" (impls-of file (lambda (s) #t)))
  (define (whole arm) (count (lambda (i) (= 1 (share-right (list i)))) (of-arm decided arm)))
  (printf "\nevery decided case right: ~a\n"
          (string-join (for/list ([a (in-list '(N F J))] #:when (pair? (of-arm decided a))) (format "~a ~a of ~a" a (whole a) (length (of-arm decided a)))) ", "))
  (printf "agreement on the decided cases: N ~a, F ~a\n" (percent (agreement (of-arm decided 'N))) (percent (agreement (of-arm decided 'F))))
  (printf "verdict (where the profile decides): ~a\n"
          (cond [(and (> (car ci) 0) (>= d 0.05)) "the language's implementers are right more often (the protocol's \"significant value\")"]
                [(> (car ci) 0) "the language's implementers are right more often, by less than the protocol's 5 points"]
                [(and (< (cdr ci) 0) (<= d -0.05)) "the narrative's implementers are right more often"]
                [(< (cdr ci) 0) "the narrative's implementers are right more often, by less than 5 points"]
                [else "no difference shown in being right"])))

;; misses : path -> void   the decided cases: wrong verdicts by kind of change, and the cases at
;; least three of an arm's five implementers got wrong
(define (misses file)
  (define decided (impls-of file (lambda (s) (equal? s "the profile"))))
  (define kinds (remove-duplicates (for*/list ([i (in-list decided)] [c (in-hash-keys (impl-outcomes i))]) (change-kind c))))
  (printf "wrong verdicts on the cases the profile decides, by kind of change\n")
  (for ([k (in-list (sort kinds string<?))])
    (printf "  ~a" (padded k 10))
    (for ([a (in-list '(N F J))] #:when (pair? (of-arm decided a)))
      (define verdicts (for*/list ([i (in-list (of-arm decided a))] [(c o) (in-hash (impl-outcomes i))] #:when (equal? (change-kind c) k)) (outcome-right? o)))
      (printf "  ~a ~a of ~a (~a)" a (count not verdicts) (length verdicts) (if (null? verdicts) "-" (percent (/ (count not verdicts) (length verdicts))))))
    (newline))
  (printf "\ndecided cases at least three of an arm's five got wrong (what was changed)\n")
  (for* ([u (in-list (units decided))] [c (in-list (sort (hash-keys (impl-outcomes (car (of-arm decided 'N u)))) string<?))])
    (define (wrong a) (count (lambda (i) (not (outcome-right? (hash-ref (impl-outcomes i) c)))) (of-arm decided a u)))
    (when (or (>= (wrong 'N) 3) (>= (wrong 'F) 3))
      (define ex (case-example c))
      (define n (string->number (cadr (regexp-match #rx"-([0-9]+)$" c))))
      (define change (list-ref (changes (cdr (assoc ex (profile-examples u)))) (sub1 n)))
      (printf "  N ~a, F ~a~a wrong  ~a  ~a ~a\n" (wrong 'N) (wrong 'F)
              (if (pair? (of-arm decided 'J u)) (format ", J ~a" (wrong 'J)) "")
              (short-name u) (car change)
              (string-join (map (lambda (s) (format "~a" s)) (cadr change)) ".")))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (usage) (eprintf "usage: racket every.rkt write DIR | label DIR JAR | score RUN [JSON-RUN] FILE | report FILE | misses FILE\n") (exit 2))
  (when (< (length args) 2) (usage))
  (case (car args)
    [("write") (write! (cadr args))]
    [("label") (label! (cadr args) (caddr args))]
    [("score") (if (= (length args) 4) (score! (cadr args) (caddr args) (cadddr args)) (score! (cadr args) #f (caddr args)))]
    [("report") (report (cadr args))]
    [("misses") (misses (cadr args))]
    [else (usage)]))

(module+ test
  (require rackunit)
  ;; every change of a held-out example is a case, the sample's example gives none
  (let* ([p "us-core-practitioner"] [cs (every-cases p)] [exs (profile-examples p)])
    (check-equal? (length cs) (for/sum ([e (in-list (cdr exs))]) (add1 (length (changes (cdr e))))))
    (check-false (for/or ([c (in-list cs)]) (equal? (case-example (car c)) (car (car exs)))))
    (check-equal? (length (remove-duplicates (map car cs))) (length cs)))
  ;; a resource claiming nothing: the claim out, an emptied meta out, the rest as it was
  (check-equal? (without-claim (hasheq 'id "a" 'meta (hasheq 'profile '("x")))) (hasheq 'id "a"))
  (check-equal? (without-claim (hasheq 'id "a" 'meta (hasheq 'profile '("x") 'versionId "1"))) (hasheq 'id "a" 'meta (hasheq 'versionId "1")))
  (check-equal? (without-claim (hasheq 'id "a")) (hasheq 'id "a"))
  ;; what decides a case
  (check-equal? (map stratum (list (cons #t #t) (cons #f #t) (cons #f #f))) '("valid" "the profile" "FHIR")))
