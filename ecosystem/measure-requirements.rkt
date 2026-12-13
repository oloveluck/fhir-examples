#lang racket/base

;;; measure-requirements.rkt — `Measure/$data-requirements` (cql/measure) held to what the 71 eCQMs
;;; of ecqm-content-qicore-2024 publish of themselves: each Measure carries, contained, the
;;; "effective data requirements" its authoring tool computed from the same CQL (a module-definition
;;; Library: 1,773 data requirements in all). The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase E.
;;;
;;;   racket ecosystem/measure-requirements.rkt [measure …]    the count, each difference shown
;;;
;;; A Requirement is compared as (list type profile filters): the resource type, the profile
;;; retrieved, and the code filters that say something — a path with its value set, or with its
;;; codes (system and code), a filter said twice counted once. What the published ones state besides is not compared: `mustSupport`
;;; (the elements the logic reads), date filters, and a code filter that names a path alone.
;;; A Comparison is (comparison measure ours same ours-only theirs-only): what cql states, how many
;;; of those are published the same, and the Requirements on one side only.
;;;
;;; The differences, by rule (`classed`):
;;;   narrowed-there   the published requirement is ours with MORE filters: the authoring tool also
;;;                    turns conditions of the query around a retrieve into filters (`status.value`
;;;                    = finished, `value` in a value set). Ours states the retrieve's own filter.
;;;   by-reference     a retrieve of medication requests, dispenses or administrations by the
;;;                    medication's code is published as two more requirements — the Medication
;;;                    resources of that code, and the requests whatever their code — for a
;;;                    medication given by reference. cql does not follow that reference (its
;;;                    CLAUDE.md, "Decided against / left"), and states the one retrieve.
;;;   here-only | there-only   neither: read, and floored in the test.

(require racket/contract racket/list racket/match json
         fhir/r4/schemas fhir/data-source
         (only-in cql/measure measure-data-requirements)
         "ecqm.rkt")

(provide (struct-out comparison)
         (contract-out [measure-comparison (-> string? comparison?)]
                       [classed (-> comparison? hash?)]))

(struct comparison (measure ours same ours-only theirs-only) #:transparent)

(define (read-directory dir)
  (for/list ([f (in-list (sort (map path->string (directory-list dir)) string<?))] #:when (regexp-match? #rx"[.]json$" f))
    (call-with-input-file (build-path dir f) read-json)))

;; the content's Libraries (their CQL), read once
(define libraries
  (let ([made #f])
    (lambda () (unless made (set! made (resources->data-source (read-directory (ecqm-library-directory))))) made)))

;; requirement : DataRequirement -> Requirement
(define (requirement d)
  (list (hash-ref d 'type "")
        (match (hash-ref d 'profile '()) [(cons p _) p] [_ #f])
        (sort (for*/list ([f (in-list (remove-duplicates (hash-ref d 'codeFilter '())))]
                          [said (in-value (cond [(string? (hash-ref f 'valueSet #f)) (hash-ref f 'valueSet)]
                                                [(pair? (hash-ref f 'code '()))
                                                 (sort (for/list ([c (in-list (hash-ref f 'code))])
                                                         (format "~a|~a" (hash-ref c 'system "") (hash-ref c 'code "")))
                                                       string<?)]
                                                [else #f]))]
                          #:when said)
                (list (hash-ref f 'path "") said))
              string<? #:key (lambda (f) (format "~s" f)))))

;; published : Measure -> (listof Requirement)   its contained effective data requirements
(define (published measure)
  (remove-duplicates
   (for*/list ([c (in-list (hash-ref measure 'contained '()))]
               #:when (equal? (hash-ref c 'resourceType #f) "Library")
               [d (in-list (hash-ref c 'dataRequirement '()))])
     (requirement d))))

(define (measure-comparison name)
  (define measure (ecqm-measure name))
  (define ours
    (parameterize ([current-data-source (libraries)])
      (remove-duplicates (map requirement (hash-ref (measure-data-requirements measure) 'dataRequirement '())))))
  (define theirs (published measure))
  (comparison name ours
              (count (lambda (r) (member r theirs)) ours)
              (filter (lambda (r) (not (member r theirs))) ours)
              (filter (lambda (r) (not (member r ours))) theirs)))

;; classed : Comparison -> (hash class -> count)   its differences by the rules above: each
;; published requirement cql does not state is one of cql's with more filters (narrowed-there), or
;; is of a medication by reference; each of cql's that is not published is the wider form of a
;; published one (counted there), or is `here-only`
(define (classed c)
  (define (filters r) (remove-duplicates (caddr r)))
  (define (wider? o t)                                    ; o is t with fewer filters
    (and (equal? (car o) (car t)) (equal? (cadr o) (cadr t))
         (not (equal? (filters o) (filters t)))
         (andmap (lambda (f) (member f (filters t))) (filters o))))
  (define medication-types '("MedicationRequest" "MedicationDispense" "MedicationAdministration"))
  (define (by-reference? t) (or (equal? (car t) "Medication") (and (member (car t) medication-types) (null? (caddr t)))))
  (define theirs (comparison-theirs-only c))
  (define narrowed (filter (lambda (t) (ormap (lambda (o) (wider? o t)) (comparison-ours c))) theirs))
  (define rest (filter (lambda (t) (not (member t narrowed))) theirs))
  (hash 'narrowed-there (length narrowed)
        'by-reference (count by-reference? rest)
        'there-only (count (lambda (t) (not (by-reference? t))) rest)
        'here-only (count (lambda (o) (not (ormap (lambda (t) (wider? o t)) narrowed))) (comparison-ours-only c))))

(module+ main
  (define asked (vector->list (current-command-line-arguments)))
  (unless (ecqm-ready?) (raise-user-error 'measure-requirements "the eCQM content is not fetched: racket ecosystem/ecqm.rkt"))
  (define cs (map measure-comparison (if (null? asked) (ecqm-measures) asked)))
  (for ([c (in-list cs)] #:unless (and (null? (comparison-ours-only c)) (null? (comparison-theirs-only c))))
    (printf "~a: ~a the same\n" (comparison-measure c) (comparison-same c))
    (for ([r (in-list (comparison-ours-only c))]) (printf "    here only   ~s\n" r))
    (for ([r (in-list (comparison-theirs-only c))]) (printf "    there only  ~s\n" r)))
  (define totals (for/fold ([h (hash)]) ([c (in-list cs)]) (for/fold ([h h]) ([(k v) (in-hash (classed c))]) (hash-update h k (lambda (n) (+ n v)) 0))))
  (printf "by rule: ~a narrowed there; ~a by a medication's reference; ~a here only; ~a there only\n"
          (hash-ref totals 'narrowed-there 0) (hash-ref totals 'by-reference 0) (hash-ref totals 'here-only 0) (hash-ref totals 'there-only 0))
  (printf "~a data requirements the same; ~a here only, ~a there only; ~a of ~a measures the same throughout\n"
          (apply + (map comparison-same cs))
          (apply + (map (lambda (c) (length (comparison-ours-only c))) cs))
          (apply + (map (lambda (c) (length (comparison-theirs-only c))) cs))
          (count (lambda (c) (and (null? (comparison-ours-only c)) (null? (comparison-theirs-only c)))) cs)
          (length cs)))
