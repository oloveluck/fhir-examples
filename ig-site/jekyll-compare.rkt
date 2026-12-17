#lang racket/base
;;; jekyll-compare.rkt — this toolkit's Jekyll step (fhir/site/build) held to Jekyll's own.
;;;
;;;   racket ig-site/jekyll-compare.rkt <run>/temp/pages <run>/output <scratch-out> [--show N] [--no-build]
;;;
;;; --no-build compares what is already in <scratch-out> (a site rendered another way).
;;;
;;; The IG Publisher writes a Jekyll site source (temp/pages) and Jekyll renders it into output/.
;;; Given the same site source, this toolkit's renderer must write the same pages: every HTML page
;;; of output/ is compared with ours in a normal form (whitespace runs one space, none between
;;; tags; the publish box, which the IG Publisher fills after Jekyll, set aside). A page that differs
;;; is shown at its first difference, and classed by a rule (`class-of`): a class names a cause.

(require racket/file racket/path racket/string racket/list racket/match
         fhir/site/build fhir/site/markdown)

(provide normal-form first-difference class-of after-jekyll?)

;; normal-form : string -> string
(define (normal-form html)
  (let* ([s (regexp-replace* #px"<!--ReleaseHeader-->.*?<!--EndReleaseHeader-->" html "<!--publish-box-->")]
         [s (regexp-replace* #px"\\s+" s " ")]
         [s (regexp-replace* #px"> <" s "><")])
    (string-trim s)))

;; first-difference : string string -> (values natural string string)   where, and 80 characters each
(define (first-difference a b)
  (define n (min (string-length a) (string-length b)))
  (define i (or (for/first ([k (in-range n)] #:unless (char=? (string-ref a k) (string-ref b k))) k) n))
  (define (around s) (substring s (max 0 (- i 30)) (min (string-length s) (+ i 80))))
  (values i (around a) (around b)))

;; after-jekyll? : path -> boolean   a page the IG Publisher writes into output/ after Jekyll ran:
;; its QA report (qa.html, qa-tx.html, qa-dep.html …), which no site source holds
(define (after-jekyll? rel)
  (regexp-match? #rx"^qa([.-][^/]*)?[.]html$" (path->string rel)))

;; class-of : string string -> symbol   ours, theirs at the first difference
(define (class-of ours theirs)
  'unclassed)

(module+ main
  (define args (current-command-line-arguments))
  (define src (vector-ref args 0))
  (define official (vector-ref args 1))
  (define out (vector-ref args 2))
  (define flags (vector->list args))
  (define show (let ([m (member "--show" flags)]) (if m (string->number (cadr m)) 5)))
  (unless (member "--no-build" flags)
    (delete-directory/files out #:must-exist? #f)
    (define r (build-site src out #:markdown markdown->html))
    (printf "rendered ~a pages, copied ~a files in ~a s\n" (report-pages r) (report-copied r) (report-seconds r))
    (for ([w (in-list (take (report-warnings r) (min 10 (length (report-warnings r)))))])
      (printf "  warning x~a: ~a\n" (cdr w) (car w))))
  (define pages
    (sort (for/list ([f (in-directory official)] #:when (regexp-match? #rx"[.]html$" (path->string f)))
            (find-relative-path (simple-form-path official) (simple-form-path f)))
          string<? #:key path->string))
  (define results
    (for/list ([rel (in-list pages)])
      (define ours-f (build-path out rel))
      (cond
        [(not (file-exists? ours-f))
         (list rel (if (after-jekyll? rel) 'written-after-jekyll 'missing) #f #f)]
        [else
         (define a (normal-form (file->string ours-f)))
         (define b (normal-form (file->string (build-path official rel))))
         (if (equal? a b) (list rel 'same #f #f)
             (let-values ([(i x y) (first-difference a b)]) (list rel (class-of x y) x y)))])))
  (define by (for/fold ([h (hash)]) ([r (in-list results)]) (hash-update h (cadr r) add1 0)))
  (printf "~a HTML pages of the official output: ~a\n" (length pages)
          (string-join (for/list ([(k v) (in-hash by)]) (format "~a ~a" k v)) ", "))
  (for ([r (in-list (filter (lambda (r) (memq (cadr r) '(unclassed missing))) results))] [k (in-range show)])
    (printf "\n~a (~a)\n  ours:   ~s\n  theirs: ~s\n" (car r) (cadr r) (caddr r) (cadddr r))))
