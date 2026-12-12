#lang racket/base

;;; census.rkt — what published content uses: the count the ecosystem plan's scope rests on (the
;;; fhir repository's docs/ecosystem-alignment-plan.md, section 3).
;;;
;;; Pure over a guide's resources (FHIR JSON). An Expression is found wherever it stands: any object
;;; with a `language` and an `expression` or a `reference`.
;;;   racket ecosystem/census.rkt        the table, for the guides that are fetched
;;;
;;; A Found is (found language text reference holder): the Expression's own words and the resource
;;; (file name . jsexpr) it stands in.
;;; A Census is a hash:
;;;   'types      : (hash resourceType -> count)
;;;   'languages  : (hash language -> count)             of Expressions
;;;   'triggers   : (hash trigger type -> count)         of TriggerDefinitions
;;;   'content    : (hash contentType -> count)          of Library.content
;;;   'libraries  : (hash 'cql|'elm|'parameter|'dataRequirement|'elm-only -> count)   Libraries that carry each
;;;   'plans      : (hash PlanDefinition.type code -> count)

(require racket/contract racket/list racket/string
         "guides.rkt")

(provide (struct-out found)
         (contract-out
          [expressions-of (-> (cons/c string? hash?) (listof found?))]
          [guide-expressions (-> guide? (listof found?))]
          [census (-> (listof (cons/c string? hash?)) hash?)]
          [guide-census (-> guide? hash?)]))

(struct found (language text reference holder) #:transparent)

;; expressions-of : (cons file resource) -> (listof Found)   in document order
(define (expressions-of entry)
  (let walk ([v (cdr entry)])
    (cond
      [(hash? v)
       (append (if (and (string? (hash-ref v 'language #f))
                        (or (hash-has-key? v 'expression) (hash-has-key? v 'reference)))
                   (list (found (hash-ref v 'language) (hash-ref v 'expression #f) (hash-ref v 'reference #f) entry))
                   '())
               (append* (for/list ([k (in-list (sort (hash-keys v) symbol<?))]) (walk (hash-ref v k)))))]
      [(list? v) (append-map walk v)]
      [else '()])))

(define (guide-expressions g) (append-map expressions-of (guide-resources g)))

;; triggers-of : jsexpr -> (listof type)   every TriggerDefinition under a `trigger` key
(define (triggers-of v)
  (cond [(hash? v)
         (append (let ([t (hash-ref v 'trigger #f)])
                   (if (list? t) (for/list ([x (in-list t)] #:when (hash? x)) (hash-ref x 'type #f)) '()))
                 (append* (for/list ([(_k x) (in-hash v)]) (triggers-of x))))]
        [(list? v) (append-map triggers-of v)]
        [else '()]))

(define (tally xs) (for/fold ([h (hash)]) ([x (in-list xs)]) (hash-update h x add1 0)))

(define (census entries)
  (define rs (map cdr entries))
  (define (of type) (filter (lambda (r) (equal? (hash-ref r 'resourceType #f) type)) rs))
  (define libs (of "Library"))
  (define (content-types l) (for/list ([c (in-list (hash-ref l 'content '()))]) (hash-ref c 'contentType #f)))
  (define (cql? l) (and (member "text/cql" (content-types l)) #t))
  (define (elm? l) (for/or ([t (in-list (content-types l))]) (and (string? t) (regexp-match? #rx"^application/elm[+]" t))))
  (hash 'types (tally (map (lambda (r) (hash-ref r 'resourceType)) rs))
        'languages (tally (map found-language (append-map expressions-of entries)))
        'triggers (tally (append-map triggers-of rs))
        'content (tally (append-map content-types libs))
        'libraries (hash 'cql (count cql? libs) 'elm (count elm? libs)
                         'elm-only (count (lambda (l) (and (elm? l) (not (cql? l)))) libs)
                         'parameter (count (lambda (l) (pair? (hash-ref l 'parameter '()))) libs)
                         'dataRequirement (count (lambda (l) (pair? (hash-ref l 'dataRequirement '()))) libs))
        'plans (tally (for/list ([p (in-list (of "PlanDefinition"))])
                        (define cs (hash-ref (hash-ref p 'type (hash)) 'coding '()))
                        (and (pair? cs) (hash-ref (car cs) 'code #f))))))

(define (guide-census g) (census (guide-resources g)))

(module+ main
  (define (show h) (string-join (for/list ([k (in-list (sort (hash-keys h) string<? #:key (lambda (k) (format "~a" k))))])
                                  (format "~a ~a" k (hash-ref h k)))
                                ", "))
  (for ([g (in-list guides)])
    (cond
      [(not (guide-file g)) (printf "~a ~a: not fetched (racket ecosystem/guides.rkt)\n" (guide-name g) (guide-version g))]
      [else
       (define c (guide-census g))
       (define (n type) (hash-ref (hash-ref c 'types) type 0))
       (printf "~a ~a\n  Library ~a, PlanDefinition ~a, ActivityDefinition ~a, Measure ~a, Questionnaire ~a, StructureMap ~a\n"
               (guide-name g) (guide-version g) (n "Library") (n "PlanDefinition") (n "ActivityDefinition")
               (n "Measure") (n "Questionnaire") (n "StructureMap"))
       (for ([k (in-list '(languages triggers content libraries plans))])
         (unless (zero? (hash-count (hash-ref c k))) (printf "  ~a: ~a\n" k (show (hash-ref c k)))))])))

(module+ test
  (require rackunit)
  (define entry
    (cons "Measure-m.json"
          (hasheq 'resourceType "Measure"
                  'group (list (hasheq 'population
                                       (list (hasheq 'criteria (hasheq 'language "text/cql-identifier" 'expression "Numerator"))))))))
  (define lib (cons "Library-l.json" (hasheq 'resourceType "Library"
                                             'content (list (hasheq 'contentType "application/elm+json")))))
  (define plan (cons "PlanDefinition-p.json"
                     (hasheq 'resourceType "PlanDefinition"
                             'type (hasheq 'coding (list (hasheq 'code "eca-rule")))
                             'action (list (hasheq 'trigger (list (hasheq 'type "named-event" 'name "order-sign"))
                                                   'condition (list (hasheq 'expression (hasheq 'language "text/fhirpath"
                                                                                                'reference "http://x"))))))))
  (check-equal? (map found-text (expressions-of entry)) '("Numerator"))
  (define c (census (list entry lib plan)))
  (check-equal? (hash-ref c 'languages) (hash "text/cql-identifier" 1 "text/fhirpath" 1))
  (check-equal? (hash-ref c 'triggers) (hash "named-event" 1))
  (check-equal? (hash-ref (hash-ref c 'libraries) 'elm-only) 1)
  (check-equal? (hash-ref c 'plans) (hash "eca-rule" 1)))
