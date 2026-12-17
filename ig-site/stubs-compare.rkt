#lang racket/base
;;; stubs-compare.rkt — this toolkit's page stubs held to the IG Publisher's, file by file.
;;;
;;;   racket ig-site/stubs-compare.rkt <run>
;;;
;;; <run> is a directory the IG Publisher built a guide in. Every `.html` file it wrote at the top
;;; of temp/pages and in each language's folder is set beside the one this toolkit writes
;;; (fhir/site/stubs), byte for byte. A file only one side has is classed: an XML or Turtle view
;;; (not made here, by decision), or a file the template copies as it is (`template/content`).

(require racket/file racket/list racket/string json
         fhir/site/template fhir/site/pages fhir/site/stubs)

;; guide-resources : path -> (listof jsexpr)   what the guide's sources compile to (SUSHI's output)
(define (guide-resources run)
  (for/list ([f (in-list (sort (directory-list (build-path run "fsh-generated" "resources") #:build? #t) path<?))]
             #:when (regexp-match? #rx"[.]json$" (path->string f)))
    (call-with-input-file f read-json)))

;; class-of : string path -> symbol   why a file is on one side only
(define (class-of name run)
  (cond
    [(regexp-match? #rx"[.](xml|ttl)[.]html$" name) 'xml-or-turtle-not-made]
    [(file-exists? (build-path run "template" "content" (last (string-split name "/")))) 'template-content]
    [else 'unclassed]))

(module+ main
  (define run (vector-ref (current-command-line-arguments) 0))
  (define template (build-path run "template"))
  (define ig (call-with-input-file (build-path template "onGenerate-ig-working.json") read-json))
  (define config (call-with-input-file (build-path template "config.json") read-json))
  (define resources (guide-resources run))
  (define guide (for/first ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType) "ImplementationGuide")) r))
  (define examples
    (for/hash ([e (in-list (hash-ref (hash-ref guide 'definition) 'resource '()))]
               #:when (or (eq? (hash-ref e 'exampleBoolean #f) #t) (hash-ref e 'exampleCanonical #f)))
      (values (hash-ref (hash-ref e 'reference) 'reference) #t)))
  (define started (current-inexact-milliseconds))
  (define ours
    (page-stubs (finished-ig (grouped-ig ig (template-groupings template))) resources
                (hash-ref config 'defaults)
                (for/list ([t (in-list (hash-ref config 'extraTemplates '()))]) (hash-ref t 'name))
                (let ([cache (make-hash)])
                  (lambda (p) (hash-ref! cache p (lambda () (file->string (build-path run p))))))
                #:example? (lambda (r) (hash-ref examples (format "~a/~a" (hash-ref r 'resourceType) (hash-ref r 'id)) #f))
                #:languages (ig-languages ig)))
  (define took (- (current-inexact-milliseconds) started))
  (define pages (build-path run "temp" "pages"))
  (define theirs
    (for*/list ([dir (in-list (cons #f (ig-languages ig)))]
                [f (in-list (directory-list (if dir (build-path pages dir) pages)))]
                #:when (regexp-match? #rx"[.]html$" (path->string f)))
      (if dir (string-append dir "/" (path->string f)) (path->string f))))
  (define ours-by (for/hash ([s (in-list ours)]) (values (car s) (cdr s))))
  (define theirs-set (for/hash ([t (in-list theirs)]) (values t #t)))
  (define same 0)
  (define differ '())
  (define only (make-hash))
  (for ([t (in-list theirs)])
    (define o (hash-ref ours-by t #f))
    (cond
      [(not o) (hash-update! only (list 'theirs (class-of t run)) (lambda (l) (cons t l)) '())]
      [(equal? (string->bytes/utf-8 o) (file->bytes (build-path pages t))) (set! same (add1 same))]
      [else (set! differ (cons t differ))]))
  (for ([s (in-list ours)] #:unless (hash-ref theirs-set (car s) #f))
    (hash-update! only (list 'ours 'unclassed) (lambda (l) (cons (car s) l)) '()))
  (printf "~a stubs written here in ~a ms; ~a HTML files of the official temp/pages\n"
          (length ours) (round took) (length theirs))
  (printf "  the same: ~a\n  differ: ~a~a\n" same (length differ)
          (if (null? differ) "" (format " (e.g. ~a)" (take differ (min 5 (length differ))))))
  (for ([(k v) (in-hash only)])
    (printf "  only ~a, ~a: ~a~a\n" (first k) (second k) (length v)
            (if (eq? (second k) 'unclassed) (format " (e.g. ~a)" (take v (min 5 (length v)))) ""))))
