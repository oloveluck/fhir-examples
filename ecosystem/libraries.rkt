#lang racket/base

;;; libraries.rkt — each published Library that carries its CQL, held to what its CQL says of it:
;;; the `parameter` list (what it takes and answers), the `dataRequirement` list (what it
;;; retrieves) and the `relatedArtifact` dependencies. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase C: the Library as the module.
;;;
;;;   racket ecosystem/libraries.rkt [guide …]     the count by element and class, with examples
;;;
;;; The published elements were written by the publishers' tooling from the same CQL (several
;;; versions of it, by several publishers); ours by cql's translator (cql/expression
;;; `library-computed`). They are compared element by element, and every difference is put in a
;;; CLASS, by a rule over the two sides alone. A class says whose the difference is:
;;;
;;;   parameter (compared by use and name)
;;;     same               the same use, name, min, max and type
;;;     wider-there        published `Resource` where ours names a type: the reference translator
;;;                        types `if c then <list of T> else {}` as a list of Any
;;;     narrower-there     published a type where ours is `Resource`: the reference picks the first
;;;                        overload for an operator of two choices (an Integer subtraction)
;;;     not-in-the-cql     published lists a name the Library's own CQL does not define: the
;;;                        resource is older than its CQL (the guide's own)
;;;   dataRequirement (compared whole, without a code's display, where the published Library
;;;   states any). Ours is each retrieve of the Library as written: type, profile, code filter.
;;;     same
;;;     must-support-there the same but for a `mustSupport` list: the publisher's tooling adds the
;;;                        elements the logic reads (ours does not)
;;;     context-here       ours lists the context's own retrieve (`context Patient` reads the
;;;                        Patient) and the published list does not
;;;     context-there      the reverse
;;;     from-includes      a published requirement that is one of an INCLUDED library's retrieves:
;;;                        the publisher's tooling gathers them, ours states a library's own
;;;     narrowed-there     a published requirement that is one of ours (or of an included
;;;                        library's) with MORE said: a date filter, or a filter on another element
;;;                        — its tooling reads the conditions of the query around a retrieve
;;;     narrowed-here      ours, where the published list holds only such narrowed forms of it
;;;     stale-there        a published requirement of the same type, path and codes as one of
;;;                        ours under another code system or version (the resource is older than
;;;                        its CQL), and that one of ours
;;;                        (or a value set the CQL declares by a placeholder that is no url)
;;;     through-a-reference  a published bare `Medication`, or a bare requirement of a type ours
;;;                        retrieves by a code: the newer reference translator unites a retrieve
;;;                        of medication requests by code with the Medications they reference
;;;                        (cql's CLAUDE.md, the pass of 2026-11-13: decided against)
;;;     unlisted-there     ours for a retrieve the published list has nothing of
;;;     other              a published requirement under no class
;;;   relatedArtifact of type depends-on (compared by canonical)
;;;     same
;;;     version-there      the same url, with a version on one side only or another version
;;;                        (pinned when the guide was published)
;;;     elsewhere-there    a Library of the same name under another canonical base: the publisher's
;;;                        tooling wrote where IT found FHIRHelpers; ours where this content has it
;;;     include-here       ours lists an included Library the published list leaves out
;;;                        (FHIRHelpers, in most guides)
;;;     model-there        published lists the data model as a Library (`FHIR-ModelInfo`)
;;;     from-includes      published lists a code system or value set an included library declares
;;;     declared-here      ours lists a code system or value set the CQL declares and the published
;;;                        list leaves out
;;;     not-in-the-cql     published lists a canonical neither the Library's CQL nor its includes name

(require racket/contract racket/list racket/string racket/match
         fhir/context
         (only-in fhir/canonical canonical-url)
         (only-in cql/expression library-source library-computed)
         "guides.rkt" "expressions.rkt")

(provide (struct-out finding)
         (contract-out
          ;; guide-findings : Guide -> (listof Finding)   every compared entry of every Library of
          ;; the guide that carries its CQL and translates
          [guide-findings (-> guide? (listof finding?))]
          ;; tally : (listof Finding) -> (hash (cons element class) -> count)
          [tally (-> (listof finding?) hash?)]
          ;; libraries-of : Guide -> (listof Library)   the guide's own Libraries that carry their CQL
          [libraries-of (-> guide? (listof hash?))]))

;; A Finding is (finding library element class detail)
;;   element : 'parameter | 'dataRequirement | 'relatedArtifact | 'library
;;   class   : a symbol of the header's lists; for 'library: 'compared | 'not-translated
(struct finding (library element class detail) #:transparent)

;; ---- the Libraries ------------------------------------------------------------------------------
(define (libraries-of g)
  (for/list ([r (in-list (guide-resources g))]
             #:when (and (equal? (hash-ref (cdr r) 'resourceType #f) "Library") (library-source (cdr r))))
    (cdr r)))
(define (key-of lib) (or (hash-ref lib 'url #f) (hash-ref lib 'name)))

(define (guide-findings g)
  (define ctx (guide-content g))
  (define published (libraries-of g))
  ;; computed : key -> Library|#f   ours, made once (an included library's is asked for by its
  ;; includers' `from-includes` rule)
  (define memo (make-hash))
  (define (computed key)
    (hash-ref! memo key
               (lambda ()
                 (with-handlers ([exn:fail? (lambda (_) #f)])
                   (let-values ([(l _errors) (library-computed ctx key #:elm? #f)]) l)))))
  (append*
   (for/list ([pub (in-list published)])
     (define name (hash-ref pub 'name (hash-ref pub 'id "")))
     (define ours (computed (key-of pub)))
     (cond
       [(not ours) (list (finding name 'library 'not-translated ""))]
       [else
        ;; the libraries it includes, transitively, as ours state their own requirements
        (define included (included-closure ours computed))
        (append (list (finding name 'library 'compared ""))
                (parameter-findings name pub ours)
                (requirement-findings name pub ours included)
                (dependency-findings name pub ours included))]))))

;; included-closure : Library (key -> Library|#f) -> (listof Library)   every Library ours depends
;; on as a Library, through the includes of includes
(define (included-closure lib computed)
  (let loop ([todo (library-dependencies lib)] [seen '()] [acc '()])
    (cond [(null? todo) (reverse acc)]
          [(member (canonical-url (car todo)) seen) (loop (cdr todo) seen acc)]
          [else
           (define l (computed (canonical-url (car todo))))
           (loop (append (cdr todo) (if l (library-dependencies l) '()))
                 (cons (canonical-url (car todo)) seen)
                 (if l (cons l acc) acc))])))
(define (depends-on lib)
  (for/list ([a (in-list (hash-ref lib 'relatedArtifact '()))] #:when (equal? (hash-ref a 'type #f) "depends-on"))
    (or (hash-ref a 'resource #f) (hash-ref a 'url #f) "")))
(define (library-dependencies lib) (filter (lambda (c) (regexp-match? #rx"/Library/" c)) (depends-on lib)))

;; ---- parameter ----------------------------------------------------------------------------------
(define (parameter-findings name pub ours)
  (define theirs (hash-ref pub 'parameter '()))
  (define mine (hash-ref ours 'parameter '()))
  (define (key p) (cons (hash-ref p 'use #f) (hash-ref p 'name #f)))
  (define (facts p) (for/list ([k (in-list '(use name min max type))]) (hash-ref p k #f)))
  (cond
    [(null? theirs) '()]                                   ; the published Library states none
    [else
     (append
      (for/list ([p (in-list theirs)])
        (define o (findf (lambda (o) (equal? (key o) (key p))) mine))
        (define said (format "~a ~a: published ~a ~a" (hash-ref p 'use #f) (hash-ref p 'name #f) (hash-ref p 'type #f) (hash-ref p 'max #f)))
        (finding name 'parameter
                 (cond [(not o) 'not-in-the-cql]
                       [(equal? (facts o) (facts p)) 'same]
                       [(not (equal? (hash-ref o 'max #f) (hash-ref p 'max #f))) 'other]
                       [(equal? (hash-ref p 'type #f) "Resource") 'wider-there]
                       [(equal? (hash-ref o 'type #f) "Resource") 'narrower-there]
                       [else 'other])
                 (if o (format "~a, ours ~a ~a" said (hash-ref o 'type #f) (hash-ref o 'max #f)) said)))
      (for/list ([o (in-list mine)] #:unless (findf (lambda (p) (equal? (key o) (key p))) theirs))
        (finding name 'parameter 'other (format "ours only: ~a ~a" (hash-ref o 'use #f) (hash-ref o 'name #f)))))]))

;; ---- dataRequirement ----------------------------------------------------------------------------
;; plain : DataRequirement -> DataRequirement   without what is said of a code beyond what it is
;; (its display: the published tooling writes one for some codes and not for others)
(define (plain r)
  (define (coding c) (hash-remove c 'display))
  (define (filter-of f) (if (hash-has-key? f 'code) (hash-set f 'code (map coding (hash-ref f 'code))) f))
  (if (hash-has-key? r 'codeFilter) (hash-set r 'codeFilter (map filter-of (hash-ref r 'codeFilter))) r))
;; bare? : DataRequirement -> boolean   a type and its profile, no filter
(define (bare? r) (for/and ([k (in-list (hash-keys r))]) (memq k '(type profile))))
;; filters : DataRequirement -> (listof Filter)   each code filter as its path and what it holds,
;; a value set without its version and codes without their systems (the SHAPE of a filter)
(define (filters r)
  (for/list ([f (in-list (hash-ref r 'codeFilter '()))])
    (list (hash-ref f 'path #f)
          (let ([vs (hash-ref f 'valueSet #f)]) (and vs (regexp-match? #rx":" vs) (canonical-url vs)))
          (map (lambda (c) (hash-ref c 'code #f)) (hash-ref f 'code '())))))
(define (type-of r) (hash-ref r 'type #f))
(define (shape r) (list (type-of r) (filters r)))
;; narrows? : DataRequirement DataRequirement -> boolean   `a` says everything `b` does of the
;; same type, and more (another filter, a date filter)
(define (narrows? a b)
  (and (equal? (type-of a) (type-of b))
       (for/and ([f (in-list (filters b))]) (member f (filters a)))
       (or (> (length (filters a)) (length (filters b))) (pair? (hash-ref a 'dateFilter '())))))

(define (requirement-findings name pub ours included)
  (define stated (remove-duplicates (map plain (hash-ref pub 'dataRequirement '()))))
  (define (unsupported r) (hash-remove r 'mustSupport))
  (define theirs (remove-duplicates (map unsupported stated)))
  (define mine (remove-duplicates (map plain (hash-ref ours 'dataRequirement '()))))
  (define of-includes (remove-duplicates (append* (for/list ([l (in-list included)]) (map plain (hash-ref l 'dataRequirement '()))))))
  (define context-types
    (for/list ([p (in-list (hash-ref ours 'parameter '()))]
               #:when (and (equal? (hash-ref p 'use #f) "out") (equal? (hash-ref p 'name #f) (hash-ref p 'type #f))))
      (hash-ref p 'type)))
  (define (context? r) (and (bare? r) (member (type-of r) context-types) #t))
  (define (said r) (let ([s (format "~s~a" (shape r) (if (pair? (hash-ref r 'dateFilter '())) " +date" ""))])
                     (substring s 0 (min 170 (string-length s)))))
  (cond
    [(null? theirs) '()]                                   ; the published Library states none
    [else
     (append
      (for/list ([full (in-list stated)])
        (define r (unsupported full))
        (finding name 'dataRequirement
                 (cond [(member full mine) 'same]
                       [(member r mine) 'must-support-there]
                       [(and (bare? r) (equal? (type-of r) "Patient")) 'context-there]
                       [(member r of-includes) 'from-includes]
                       [(findf (lambda (o) (narrows? r o)) (append mine of-includes)) 'narrowed-there]
                       [(findf (lambda (o) (equal? (shape o) (shape r))) (append mine of-includes)) 'stale-there]
                       [(and (bare? r) (or (equal? (type-of r) "Medication")
                                           (findf (lambda (o) (and (equal? (type-of o) (type-of r)) (pair? (filters o)))) mine)))
                        'through-a-reference]
                       [else 'other])
                 (format "published only: ~a" (said r))))
      (for/list ([o (in-list mine)] #:unless (member o theirs))
        (finding name 'dataRequirement
                 (cond [(context? o) 'context-here]
                       [(findf (lambda (r) (narrows? r o)) theirs) 'narrowed-here]
                       [(findf (lambda (r) (equal? (shape o) (shape r))) theirs) 'stale-there]
                       [else 'unlisted-there])
                 (format "ours only: ~a" (said o)))))]))

;; ---- relatedArtifact ----------------------------------------------------------------------------
(define (dependency-findings name pub ours included)
  (define theirs (remove-duplicates (depends-on pub)))
  (define mine (remove-duplicates (depends-on ours)))
  (define of-includes (remove-duplicates (append* (map depends-on included))))
  (define (same-url? a b) (equal? (canonical-url a) (canonical-url b)))
  (define (library? c) (regexp-match? #rx"/Library/" c))
  (define (library-name c) (last (string-split (canonical-url c) "/")))
  (define (same-library? a b) (and (library? a) (library? b) (equal? (library-name a) (library-name b))))
  (cond
    [(null? theirs) '()]
    [else
     (append
      (for/list ([c (in-list theirs)])
        (finding name 'relatedArtifact
                 (cond [(member c mine) 'same]
                       [(findf (lambda (o) (same-url? o c)) mine) 'version-there]
                       [(regexp-match? #rx"ModelInfo" c) 'model-there]
                       [(findf (lambda (o) (same-library? o c)) mine) 'elsewhere-there]
                       [(findf (lambda (o) (same-url? o c)) of-includes) 'from-includes]
                       [else 'not-in-the-cql])
                 (format "published only: ~a" c)))
      (for/list ([o (in-list mine)] #:unless (findf (lambda (c) (or (same-url? o c) (same-library? o c))) theirs))
        (finding name 'relatedArtifact
                 (if (library? o) 'include-here 'declared-here)
                 (format "ours only: ~a" o))))]))

(define (tally findings)
  (for/fold ([h (hash)]) ([f (in-list findings)])
    (hash-update h (cons (finding-element f) (finding-class f)) add1 0)))

(module+ main
  (require racket/cmdline)
  (define names (command-line #:args names names))
  (for ([g (in-list guides)] #:when (and (guide-file g) (or (null? names) (member (guide-name g) names))))
    (define fs (guide-findings g))
    (unless (null? fs)
      (printf "~a\n" (guide-name g))
      (define t (tally fs))
      (for ([k (in-list (sort (hash-keys t) string<? #:key (lambda (k) (format "~a ~a" (car k) (cdr k)))))])
        (printf "  ~a ~a: ~a\n" (car k) (cdr k) (hash-ref t k))
        (unless (memq (cdr k) '(same compared))
          (for ([f (in-list (let ([l (filter (lambda (f) (and (eq? (finding-element f) (car k)) (eq? (finding-class f) (cdr k)))) fs)])
                              (take l (min 3 (length l)))))])
            (printf "        ~a: ~a\n" (finding-library f) (finding-detail f))))))))
