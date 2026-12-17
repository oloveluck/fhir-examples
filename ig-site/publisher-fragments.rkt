#lang racket/base
;;; publisher-fragments.rkt — every fragment the IG Publisher's generator writes into `_includes`,
;;; read from its source: what fhir-site's fragment coverage table (fhir/site/fragment-features) is
;;; held to.
;;;
;;;   racket ig-site/publisher-fragments.rkt <PublisherGenerator.java>
;;;
;;; prints a datum (resource kinds name-before-id-kinds guide-fragments): for each call of
;;; `fragment(` or `fragmentError(`, its first argument (the file name) is read. A name built as
;;; `<Type>-<id>-<kind>` gives a resource kind (the last "-…" literal; one with a part computed after
;;; it, such as an actor's id, is written with `<…>` where the part goes); `<Type>-<kind>-<id>` a
;;; kind named before the id; any other literal name a fragment of the guide. Kept as
;;; fhir-site/site/fragments/publisher-fragments.rktd.

(require racket/list racket/string racket/file racket/pretty)

;; first-argument : string natural -> string   the text of a call's first argument, from after its `(`
(define (first-argument src i)
  (let loop ([j i] [depth 0])
    (define c (string-ref src j))
    (cond
      [(char=? c #\") (loop (let skip ([k (add1 j)]) (cond [(char=? (string-ref src k) #\\) (skip (+ k 2))]
                                                         [(char=? (string-ref src k) #\") (add1 k)]
                                                         [else (skip (add1 k))]))
                            depth)]
      [(memv c '(#\( #\[)) (loop (add1 j) (add1 depth))]
      [(memv c '(#\) #\])) (if (zero? depth) (substring src i j) (loop (add1 j) (sub1 depth)))]
      [(and (char=? c #\,) (zero? depth)) (substring src i j)]
      [else (loop (add1 j) depth)])))

(define (literals arg) (map cadr (regexp-match* #px"\"([^\"]*)\"" arg #:match-select values)))

(module+ main
  ;; the source with its comments blanked (a call in a comment writes nothing)
  (define src (regexp-replace* #px"//[^\n]*|/[*].*?[*]/" (file->string (vector-ref (current-command-line-arguments) 0)) ""))
  (define calls (for/list ([m (in-list (regexp-match-positions* #px"\\bfragment(?:Error)?\\(" src))])
                  (first-argument src (cdr m))))
  (define resource '()) (define before '()) (define guide '())
  (for ([arg (in-list calls)] #:unless (regexp-match? #px"^\\s*(String\\s+)?name\\s*$" arg))
    (define ls (literals arg))
    (define dashed (filter (lambda (l) (string-prefix? l "-")) ls))
    (cond
      ;; <Type>-<kind>-<id>: a literal "<Type>-<kind>-" first
      [(and (pair? ls) (regexp-match #px"^[A-Z][A-Za-z]+-([a-z][a-z-]*)-$" (car ls)))
       => (lambda (m) (set! before (cons (cadr m) before)))]
      ;; <Type>-<id>-<kind>: begins with the type (a literal "<Type>-" or the resource's own)
      [(and (pair? dashed) (not (regexp-match? #px"^\\s*\"[a-z]" arg)))
       (define k (substring (last dashed) 1))
       (define computed-after? (not (regexp-match? #px"\"\\s*$" arg)))
       (define parts (string-split arg "+"))
       (set! resource
             (cons (cond
                     ;; a part computed between two literals: "-obligations-actor-"+actorId+"-all"
                     [(and (>= (length dashed) 2) (string=? (last dashed) "-all") (regexp-match? #px"-$" (cadr (reverse dashed))))
                      (string-append (substring (cadr (reverse dashed)) 1) "<actor>-all")]
                     [computed-after? (string-append k "<actor>")]
                     [else k])
                   resource))]
      ;; a fragment of the guide: its literal parts, a computed part as <…>
      [(pair? ls)
       (set! guide (cons (string-join (map (lambda (p) (let ([m (regexp-match #px"^\\s*\"([^\"]*)\"\\s*$" p)]) (if m (cadr m) "<…>")))
                                           (string-split arg "+"))
                                      "")
                         guide))]))
  (define (clean l) (sort (remove-duplicates l) string<?))
  (pretty-write (list (clean resource) (clean before) (clean guide))))
