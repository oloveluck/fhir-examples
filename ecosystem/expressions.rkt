#lang racket/base

;;; expressions.rkt — every Expression of the published guides asked through the seam
;;; (fhir/expression): does it find an evaluator, its Library, its definition, and is its text the
;;; language. The fhir repository's docs/ecosystem-alignment-plan.md, phase B.
;;;
;;;   racket ecosystem/expressions.rkt [guide …]     the count by guide and by outcome, with examples
;;;
;;; An expression is prepared in a Context whose content is the guide's own resources and the
;;; Libraries of the packages it depends on; nothing is run. Its Scope is what its holder (the
;;; resource it stands in) names: `library`, the `cqf-library` extension, and for a Library itself.
;;;
;;; An Outcome is one of
;;;   'prepared            the seam made it ready
;;;   'unknown-function    prepared, and FHIRPath has no function of a name it calls
;;;   'needs-a-library     CQL that names something, in a holder that names no Library (an
;;;                        ActivityDefinition's expressions are read in the Library of the plan
;;;                        that applies it)
;;;   the seam's own kinds: 'no-language 'no-library 'no-source 'no-definition 'not-compiled
;;; A Row is (row found outcome note): note the refusal's message, or the unknown functions.

(require racket/contract racket/list racket/string racket/match
         fhir/expression fhir/context
         (only-in fhir/data-source resources->data-source)
         (only-in fhir/package read-package)
         (only-in fhirpath/parser/parse parse-fhirpath)
         (only-in fhirpath/functions function-known?)
         (only-in cql/expression library-source library-problems)
         "guides.rkt" "census.rkt")

(provide (struct-out row)
         (contract-out
          [guide-content (-> guide? context?)]
          [holder-scope (-> hash? scope?)]
          [guide-rows (-> guide? (listof row?))]
          ;; guide-library-problems : Guide -> (listof (cons Library-id (listof message)))   each of
          ;; the guide's Libraries that carries its CQL, translated whole: its errors (none: it
          ;; translates). Preparing a definition by name finds it; this says whether it translates.
          [guide-library-problems (-> guide? (listof (cons/c string? (listof string?))))]
          [outcomes (-> (listof row?) (hash/c symbol? exact-nonnegative-integer?))]))

(struct row (found outcome note) #:transparent)

;; guide-content : Guide -> Context   the guide's resources, then its dependencies' Libraries
(define (guide-content g)
  (define own (map cdr (guide-resources g)))
  (define others
    (append* (for/list ([f (in-list (cdr (guide-packages g)))])
               (define-values (_m rs _e) (read-package f #:select (lambda (name) (regexp-match? #rx"^Library-" name))))
               (map cdr rs))))
  (make-context #:data (resources->data-source (append own others))))

;; holder-scope : resource -> Scope   the Libraries a holder names; a Library's own expressions
;; are read in itself
(define (holder-scope holder)
  (define direct
    (if (equal? (hash-ref holder 'resourceType #f) "Library")
        (list (hash-ref holder 'url #f))
        (let ([l (hash-ref holder 'library '())]) (if (list? l) l (list l)))))
  (define by-extension
    (for/list ([e (in-list (hash-ref holder 'extension '()))]
               #:when (and (hash? e) (regexp-match? #rx"/cqf-library$" (hash-ref e 'url ""))
                           (string? (hash-ref e 'valueCanonical #f))))
      (hash-ref e 'valueCanonical)))
  (scope (filter string? (append direct by-extension)) #f))

;; called : FHIRPath AST -> (listof symbol)   every function it calls
(define (called ast)
  (cond [(struct? ast)
         (define v (struct->vector ast))
         (append (if (eq? (vector-ref v 0) 'struct:fp-call) (list (vector-ref v 2)) '())
                 (append* (for/list ([x (in-vector v 1)]) (called x))))]
        [(list? ast) (append-map called ast)]
        [else '()]))

;; outcome-of : Found Context -> Row
(define (outcome-of f ctx)
  (define e (for/hasheq ([(k v) (in-hash (hasheq 'language (found-language f) 'expression (found-text f)
                                                 'reference (found-reference f)))]
                         #:when v)
              (values k v)))
  (define sc (holder-scope (cdr (found-holder f))))
  (with-handlers ([exn:fail:expression?
                   (lambda (x)
                     (define cql? (regexp-match? #rx"^text/cql" (found-language f)))
                     (row f
                          (if (and cql? (null? (scope-libraries sc)) (not (found-reference f))
                                   (memq (exn:fail:expression-kind x) '(not-compiled no-library)))
                              'needs-a-library
                              (exn:fail:expression-kind x))
                          (exn-message x)))])
    (prepare-expression e sc ctx)
    (define unknown
      (if (equal? (expression-language e) "text/fhirpath")
          (remove-duplicates (filter (lambda (n) (not (function-known? n))) (called (parse-fhirpath (found-text f)))))
          '()))
    (if (null? unknown)
        (row f 'prepared #f)
        (row f 'unknown-function (string-join (map symbol->string unknown) ", ")))))

(define (guide-rows g)
  (define ctx (guide-content g))
  (for/list ([f (in-list (guide-expressions g))]) (outcome-of f ctx)))

(define (guide-library-problems g)
  (define ctx (guide-content g))
  (for/list ([r (in-list (guide-resources g))]
             #:when (and (equal? (hash-ref (cdr r) 'resourceType #f) "Library") (library-source (cdr r))))
    (define l (cdr r))
    (cons (hash-ref l 'id "")
          (with-handlers ([exn:fail? (lambda (e) (list (exn-message e)))])
            (library-problems ctx (or (hash-ref l 'url #f) (hash-ref l 'name)))))))

(define (outcomes rows)
  (for/fold ([h (hash)]) ([r (in-list rows)]) (hash-update h (row-outcome r) add1 0)))

(module+ main
  (require racket/cmdline)
  (define names (command-line #:args names names))
  (for ([g (in-list (if (null? names) guides (map guide-named names)))] #:when (guide-file g))
    (define translated (guide-library-problems g))
    (unless (null? translated)
      (define failing (filter (lambda (t) (pair? (cdr t))) translated))
      (printf "~a ~a: ~a of ~a Libraries translate with no error\n" (guide-name g) (guide-version g)
              (- (length translated) (length failing)) (length translated))
      (for ([t (in-list failing)])
        (printf "      ~a: ~a\n" (car t) (car (string-split (cadr t) "\n")))))
    (define rows (guide-rows g))
    (unless (null? rows)
      (define o (outcomes rows))
      (printf "~a ~a: ~a expressions\n" (guide-name g) (guide-version g) (length rows))
      (for ([k (in-list (sort (hash-keys o) > #:key (lambda (k) (hash-ref o k))))])
        (printf "  ~a ~a\n" k (hash-ref o k))
        (unless (eq? k 'prepared)
          ;; the refusals of this kind by their words, the commonest first
          (define notes (for/fold ([h (hash)]) ([r (in-list rows)] #:when (eq? (row-outcome r) k))
                          (hash-update h (regexp-replace* #rx"\n.*" (row-note r) "") add1 0)))
          (for ([n (in-list (take (sort (hash-keys notes) > #:key (lambda (n) (hash-ref notes n))) (min 6 (hash-count notes))))])
            (printf "      ~a  ~a\n" (hash-ref notes n) (if (> (string-length n) 150) (string-append (substring n 0 150) "…") n))))))))
