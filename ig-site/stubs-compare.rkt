#lang racket/base
;;; stubs-compare.rkt — this toolkit's page stubs held to the IG Publisher's, file by file.
;;;
;;;   racket ig-site/stubs-compare.rkt <run>
;;;
;;; <run> is a directory the IG Publisher built a guide in. Every `.html` file it wrote at the top
;;; of temp/pages and in each language's folder is set beside the one this toolkit writes
;;; (fhir/site/project `project-stubs`), byte for byte. A file only one side has is classed: an XML or Turtle view
;;; (not made here, by decision), or a file the template copies as it is (`template/content`).

(require racket/file racket/list racket/string
         fhir/site/project)

;; class-of : string path -> symbol   why a file is on one side only
(define (class-of name run)
  (cond
    [(regexp-match? #rx"[.](xml|ttl)[.]html$" name) 'xml-or-turtle-not-made]
    [(file-exists? (build-path run "template" "content" (last (string-split name "/")))) 'template-content]
    [else 'unclassed]))

(module+ main
  (define run (vector-ref (current-command-line-arguments) 0))
  (define p (open-project run))
  (define started (current-inexact-milliseconds))
  (define ours (project-stubs p))
  (define took (- (current-inexact-milliseconds) started))
  (define pages (build-path run "temp" "pages"))
  (define theirs
    (for*/list ([dir (in-list (cons #f (project-languages p)))]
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
