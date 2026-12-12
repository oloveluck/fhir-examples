#lang racket/base

;;; library-evaluate.rkt — Library/$evaluate (cql/operations) held to the reference engine, case by
;;; case: every Library of three published guides that carries its CQL, evaluated for each of the
;;; guide's example patients. The fhir repository's docs/ecosystem-alignment-plan.md, phase C.
;;;
;;;   racket ecosystem/library-evaluate.rkt ask       ask the reference engine every case and KEEP
;;;                                                   its answers (truth/library-evaluate.jsonl.gz);
;;;                                                   done once, before this toolkit was asked
;;;   racket ecosystem/library-evaluate.rkt           this toolkit asked the same, compared: the
;;;                                                   count by guide and class, with examples
;;;
;;; A Case is (case guide library patient): a guide's name, a Library's id, a Patient's id.
;;; The kept truth is one JSON line a case, the engine's answer as the bridge printed it, but each
;;; whole resource among the values written as its "Type/id" (a Library's answer holds the Patient
;;; whole, hundreds of times over); its first line says when the engine was asked. The libraries
;;; read the clock (an immunization is due by the patient's age today), so this toolkit is asked
;;; with the evaluation time set to that instant.
;;;
;;; Both answers are Parameters resources. The engine's encoding of a CQL value is its own (the
;;; reference's README, note 7), so each is read into a NORMAL FORM before comparing, definition by
;;; definition:
;;;   a Norm is  "Type/id" (a resource) | 'null | 'empty | (list 'value key json) |
;;;              (list 'parts (listof (cons name (listof Norm))))
;;; with numbers compared by value and the cqf-cqlType extension left out.
;;;
;;; A Finding is (finding case name class detail); the classes:
;;;   same               the definition's values are the same
;;;   not-evaluated      the engine answered no Parameters for the case (it does not find the
;;;                      Library, or raised): nothing to compare
;;;   error-there        the engine's answer is an evaluation error (a part named `evaluation
;;;                      error`): nothing to compare
;;;   error-here         this toolkit raised for the definition where the engine answered a value
;;;   missing-here / missing-there     a definition only one answer names
;;;   other              the values differ

(require racket/contract racket/list racket/string racket/match racket/port racket/runtime-path
         json file/gzip file/gunzip
         fhir/operation fhir/data-source fhir/context
         (only-in cql/expression library-source)
         (only-in cql/value current-evaluation-time)
         cql/operations
         "guides.rkt" "expressions.rkt" "reference.rkt")

(provide (struct-out case) (struct-out finding)
         (contract-out
          [cases (-> (listof case?))]
          [kept-truth (-> (or/c #f (cons/c string? (hash/c case? any/c))))]
          [case-findings (-> case? any/c string? (listof finding?))]
          [all-findings (-> (listof finding?))]
          [normal (-> hash? hash?)]))

(struct case (guide library patient) #:transparent)
(struct finding (case name class detail) #:transparent)

(define-runtime-path truth-file "truth/library-evaluate.jsonl.gz")
(define case-guides '("hl7.fhir.uv.cql" "fhir.cdc.opioid-cds-r4" "smart.who.int.immunizations"))

(define (guide-of name) (findf (lambda (g) (equal? (guide-name g) name)) guides))

;; cases : -> (listof Case)   each fetched guide's Libraries with CQL by its Patients, in id order
(define (cases)
  (append*
   (for/list ([name (in-list case-guides)])
     (define g (guide-of name))
     (cond
       [(not (and g (guide-file g))) '()]
       [else
        (define rs (map cdr (guide-resources g)))
        (define (ids type keep?) (sort (for/list ([r (in-list rs)] #:when (and (equal? (hash-ref r 'resourceType #f) type) (keep? r))) (hash-ref r 'id)) string<?))
        (for*/list ([l (in-list (ids "Library" library-source))] [p (in-list (ids "Patient" (lambda (r) #t)))])
          (case name l p))]))))

;; ---- the reference's answers --------------------------------------------------------------------
;; reduced : jsexpr -> jsexpr   each whole resource among a Parameters' values as its "Type/id"
(define (reduced x)
  (cond [(and (hash? x) (hash? (hash-ref x 'resource #f)))
         (let ([r (hash-ref x 'resource)])
           (if (member (hash-ref r 'resourceType #f) '("OperationOutcome"))
               x
               (hash-set x 'resource (format "~a/~a" (hash-ref r 'resourceType "?") (hash-ref r 'id "?")))))]
        [(hash? x) (for/hasheq ([(k v) (in-hash x)]) (values k (reduced v)))]
        [(list? x) (map reduced x)]
        [else x]))

(define (ask!)
  (define cs (cases))
  (define asked (let ([d (seconds->date (current-seconds) #f)])
                  (define (two n) (if (< n 10) (format "0~a" n) (format "~a" n)))
                  (format "~a-~a-~aT~a:~a:~aZ" (date-year d) (two (date-month d)) (two (date-day d))
                          (two (date-hour d)) (two (date-minute d)) (two (date-second d)))))
  (define answers
    (ask-reference
     (for/list ([c (in-list cs)])
       (hasheq 'op "library-evaluate" 'reuse #t
               'repository (list (path->string (guide-file (guide-of (case-guide c)))))
               'library (format "Library/~a" (case-library c)) 'subject (format "Patient/~a" (case-patient c))))))
  (define text
    (with-output-to-string
      (lambda ()
        (write-json (hasheq 'asked asked 'engine "org.opencds.cqf.fhir:cqf-fhir-cr 4.17.0" 'cases (length cs)))
        (newline)
        (for ([c (in-list cs)] [a (in-list answers)])
          (write-json (hasheq 'guide (case-guide c) 'library (case-library c) 'patient (case-patient c)
                              'answer (reduced (hash-remove a 'id))))
          (newline)))))
  (make-directory* (let-values ([(dir _n _d) (split-path truth-file)]) dir))
  (call-with-output-file truth-file #:exists 'truncate
    (lambda (out) (gzip-through-ports (open-input-string text) out "library-evaluate.jsonl" 0)))
  (printf "~a cases asked at ~a, kept in ~a\n" (length cs) asked truth-file))
(define (make-directory* d) (unless (directory-exists? d) (make-directory d)))

;; kept-truth : -> (cons asked (hash Case -> answer)) | #f
(define (kept-truth)
  (and (file-exists? truth-file)
       (let* ([text (with-output-to-string (lambda () (call-with-input-file truth-file (lambda (in) (gunzip-through-ports in (current-output-port))))))]
              [lines (map string->jsexpr (filter (lambda (l) (not (string=? l ""))) (string-split text "\n")))])
         (cons (hash-ref (car lines) 'asked)
               (for/hash ([l (in-list (cdr lines))])
                 (values (case (hash-ref l 'guide) (hash-ref l 'library) (hash-ref l 'patient)) (hash-ref l 'answer)))))))

;; ---- the normal form ----------------------------------------------------------------------------
(define absent-url "http://hl7.org/fhir/StructureDefinition/data-absent-reason")
(define empty-urls '("http://hl7.org/fhir/StructureDefinition/cqf-isEmptyList" "http://hl7.org/fhir/StructureDefinition/cqf-isEmptyTuple"))

;; plain : jsexpr -> jsexpr   numbers by value, no extension, an id of a datatype left out
(define (plain x)
  (cond [(hash? x) (for/hasheq ([(k v) (in-hash x)] #:unless (memq k '(extension))) (values k (plain v)))]
        [(list? x) (map plain x)]
        [(and (number? x) (not (exact-integer? x)) (integer? x)) (inexact->exact x)]
        [(number? x) (if (exact? x) x (inexact->exact x))]
        [else x]))

;; norm : Parameters.parameter -> Norm
(define (norm p)
  (define marker
    (for*/first ([(k v) (in-hash p)] #:when (and (regexp-match? #rx"^_value" (symbol->string k)) (hash? v))
                 [e (in-list (hash-ref v 'extension '()))]
                 #:when (or (equal? (hash-ref e 'url #f) absent-url) (member (hash-ref e 'url #f) empty-urls)))
      (if (equal? (hash-ref e 'url) absent-url) 'null 'empty)))
  (define value-key (for/first ([k (in-list (sort (hash-keys p) symbol<?))] #:when (regexp-match? #rx"^value[A-Z]" (symbol->string k))) k))
  (cond [(hash-ref p 'resource #f)
         => (lambda (r) (if (hash? r) (format "~a/~a" (hash-ref r 'resourceType "?") (hash-ref r 'id "?")) r))]
        [(hash-ref p 'part #f) => (lambda (parts) (list 'parts (by-name parts)))]
        [value-key (list 'value (symbol->string value-key) (plain (hash-ref p value-key)))]
        [marker marker]
        [else 'null]))
(define (by-name ps)
  (define names (sort (remove-duplicates (map (lambda (p) (hash-ref p 'name "")) ps)) string<?))
  (for/list ([n (in-list names)])
    (cons n (for/list ([p (in-list ps)] #:when (equal? (hash-ref p 'name "") n)) (norm p)))))

;; normal : Parameters -> (hash name -> (listof Norm))
(define (normal parameters)
  (for/hash ([pair (in-list (by-name (hash-ref parameters 'parameter '())))]) (values (car pair) (cdr pair))))

;; ---- this toolkit, asked the same ---------------------------------------------------------------
(define contents (make-hash))                    ; guide name -> data source
(define (data-of name) (hash-ref! contents name (lambda () (context-data (guide-content (guide-of name))))))

(define (ours c asked)
  (define ds (data-of (case-guide c)))
  (define library (findf (lambda (l) (equal? (hash-ref l 'id #f) (case-library c))) ((data-source-all ds) "Library")))
  (parameterize ([current-data-source ds] [current-evaluation-time asked])
    (with-handlers ([exn:fail? (lambda (e) (hasheq 'failed (exn-message e)))])
      (apply-operation "Library/$evaluate" #:url (or (hash-ref library 'url #f) (hash-ref library 'name)) #:subject (format "Patient/~a" (case-patient c))))))

(define (shown x) (let ([s (format "~s" x)]) (substring s 0 (min 150 (string-length s)))))
(define (error-norm? n) (and (string? n) (regexp-match? #rx"^OperationOutcome/" n)))
(define (outcome? ns) (and (pair? ns) (let ([n (car ns)]) (or (error-norm? n) (and (pair? n) (eq? (car n) 'outcome))))))

;; case-findings : Case answer asked -> (listof Finding)
(define (case-findings c answer asked)
  (define theirs (hash-ref answer 'ok #f))
  (cond
    [(not (and (hash? theirs) (equal? (hash-ref theirs 'resourceType #f) "Parameters")))
     (list (finding c "" 'not-evaluated (shown (hash-ref answer 'error answer))))]
    [(for/or ([p (in-list (hash-ref theirs 'parameter '()))]) (equal? (hash-ref p 'name #f) "evaluation error"))
     (list (finding c "" 'error-there (shown (hash-ref theirs 'parameter))))]
    [else
     (define mine (ours c asked))
     (cond
       [(hash-ref mine 'failed #f) => (lambda (m) (list (finding c "" 'error-here m)))]
       [else
        (define t (normal theirs))
        (define failed-here                          ; names whose value here is an OperationOutcome
          (for/list ([p (in-list (hash-ref mine 'parameter '()))]
                     #:when (let ([r (hash-ref p 'resource #f)]) (and (hash? r) (equal? (hash-ref r 'resourceType #f) "OperationOutcome"))))
            (hash-ref p 'name)))
        (define o (normal mine))
        (append
         (for/list ([(name ts) (in-hash t)])
           (define os (hash-ref o name #f))
           (finding c name
                    (cond [(not os) 'missing-here]
                          [(member name failed-here) 'error-here]
                          [(equal? os ts) 'same]
                          [else 'other])
                    (if (equal? os ts) "" (format "theirs ~a ours ~a" (shown ts) (shown os)))))
         (for/list ([name (in-hash-keys o)] #:unless (hash-has-key? t name))
           (finding c name 'missing-there (shown (hash-ref o name)))))])]))

(define (all-findings)
  (define truth (kept-truth))
  (if truth
      (append* (for/list ([c (in-list (cases))] #:when (hash-has-key? (cdr truth) c))
                 (case-findings c (hash-ref (cdr truth) c) (car truth))))
      '()))

(module+ main
  (require racket/cmdline)
  (define mode (command-line #:args ([mode "report"]) mode))
  (cond
    [(equal? mode "ask") (ask!)]
    [else
     (define fs (all-findings))
     (for ([name (in-list case-guides)])
       (define mine (filter (lambda (f) (equal? (case-guide (finding-case f)) name)) fs))
       (unless (null? mine)
         (printf "~a: ~a cases\n" name (length (remove-duplicates (map finding-case mine))))
         (define classes (remove-duplicates (map finding-class mine)))
         (for ([k (in-list (sort classes symbol<?))])
           (define of (filter (lambda (f) (eq? (finding-class f) k)) mine))
           (printf "  ~a: ~a\n" k (length of))
           (unless (eq? k 'same)
             (for ([f (in-list (take of (min 4 (length of))))])
               (printf "        ~a ~a ~a: ~a\n" (case-library (finding-case f)) (case-patient (finding-case f)) (finding-name f) (finding-detail f)))))))]))
