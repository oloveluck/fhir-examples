#lang racket/base
;;; data-compare.rkt — this toolkit's `_data/*.json` held to the IG Publisher's, file by file.
;;;
;;;   racket ig-site/data-compare.rkt <run>
;;;
;;; <run> is a directory the IG Publisher built a guide in (its template/ and temp/pages/_data/).
;;; Each file this toolkit makes is compared with the official one as JSON values: the same, or the
;;; paths at which they differ (the first few shown). So far the template's own scripts, given the
;;; ImplementationGuide the publisher hands them (template/onGenerate-ig-working.json).

(require racket/file racket/list racket/string json fhir/site/template fhir/site/pages)

(provide json-differences)

;; json-differences : jsexpr jsexpr -> (listof (list path ours theirs))
(define (json-differences a b [path '()])
  (cond
    [(and (hash? a) (hash? b))
     (append*
      (for/list ([k (in-list (sort (remove-duplicates (append (hash-keys a) (hash-keys b))) symbol<?))])
        (json-differences (hash-ref a k 'absent) (hash-ref b k 'absent) (cons k path))))]
    [(and (list? a) (list? b))
     (if (= (length a) (length b))
         (append* (for/list ([x (in-list a)] [y (in-list b)] [i (in-naturals)]) (json-differences x y (cons i path))))
         (list (list (reverse (cons 'length path)) (length a) (length b))))]
    [(equal? a b) '()]
    [else (list (list (reverse path) a b))]))

(module+ main
  (define run (vector-ref (current-command-line-arguments) 0))
  (define ig (call-with-input-file (build-path run "template" "onGenerate-ig-working.json") read-json))
  (define template (build-path run "template"))
  (define (official name) (call-with-input-file (build-path run "temp" "pages" "_data" name) read-json))
  (define grouped (grouped-ig ig (template-groupings template)))
  (define ours
    (list (cons "info.json" (info-json ig))
          (cons "artifacts.json" (artifacts-json ig))
          (cons "artifactsTable.json" (artifacts-table grouped))
          (cons "stringsArtifacts.json"
                (strings-artifacts ig (template-groupings template)
                                   (call-with-input-file (build-path template "translations" "stringsArtifacts.json") read-json)))
          (cons "pages.json"
                (let ([intros (for/list ([f (in-list (directory-list (build-path run "input" "pagecontent")))]
                                         #:when (regexp-match? #rx"-intro[.]" (path->string f)))
                                (path->string f))]
                      [defaults (hash-ref (call-with-input-file (build-path template "config.json") read-json) 'defaults)])
                  (for/hasheq ([p (in-list (pages-json (finished-ig grouped) defaults #:intros intros))])
                    (values (string->symbol (car p)) (cdr p)))))))
  (for ([o (in-list ours)])
    (define ds (json-differences (cdr o) (official (car o))))
    (printf "~a: ~a\n" (car o) (if (null? ds) "the same" (format "~a differences" (length ds))))
    (for ([d (in-list (take ds (min 5 (length ds))))])
      (printf "  ~s: ours ~s, theirs ~s\n" (first d) (second d) (third d)))))
