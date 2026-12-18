#lang racket/base
;;; data-compare.rkt — this toolkit's `_data/*.json` held to the IG Publisher's, file by file.
;;;
;;;   racket ig-site/data-compare.rkt <run>
;;;
;;; <run> is a directory the IG Publisher built a guide in (its template/ and temp/pages/_data/).
;;; Each file this toolkit makes is compared with the official one as JSON values: the same, or the
;;; paths at which they differ (the first few shown). The files are the project's own
;;; (fhir/site/project `project-data`), given the ImplementationGuide the publisher hands the
;;; template (template/onGenerate-ig-working.json).

(require racket/file racket/list racket/string json fhir/site/project)

(provide json-differences)

;; fhir.json's values that only the IG Publisher's run knows: when, which tool, how many errors, the
;; git remote, its terminology server, and the dependencies its package cache resolved (their web
;; addresses, by package)
(define run-facts '(errorCount toolingVersion toolingRevision toolingVersionFull genDate genDay totalFiles
                    processedFiles repoSource tx-server ver))

;; run-specific : path ours theirs -> boolean   a value the IG Publisher takes from the moment it
;; ran: the date it gives a definition that states none
(define (run-specific? path ours theirs)
  (or (and (pair? path) (memq (car path) run-facts) #t)
      (and (equal? path '(ig tx-server)))
      (and (equal? path '(ig date)) (eq? ours 'absent))
      (and (= (length path) 1) (eq? ours 'absent) (string? theirs) (regexp-match? #rx"^https?://" theirs))
      (and (pair? path) (eq? (last path) 'date) (equal? ours "<generated>"))
      ;; the IG Publisher names the guide's own file by its absolute path
      (and (pair? path) (eq? (last path) 'source) (string? theirs) (string-prefix? theirs "/"))))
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
  (define (official name) (call-with-input-file (build-path run "temp" "pages" "_data" name) read-json))
  ;; a definition that states no date is given the time of the run: a mark here, set aside below
  (define ours (project-data (open-project run) #:run-date "<generated>" #:generated "<generated>"))
  (define out (getenv "DATA_COMPARE_OUT"))
  (when out
    (make-directory* out)
    (for ([o (in-list ours)])
      (call-with-output-file (build-path out (car o)) #:exists 'replace (lambda (p) (write-json (cdr o) p)))))
  (for ([o (in-list ours)])
    (define all (json-differences (cdr o) (official (car o))))
    (define ds (filter (lambda (d) (not (apply run-specific? d))) all))
    (define run (- (length all) (length ds)))
    (printf "~a: ~a~a\n" (car o) (if (null? ds) "the same" (format "~a differences" (length ds)))
            (if (zero? run) "" (format " (and ~a values only the IG Publisher's run knows)" run)))
    (unless (null? ds)
      (define by (for/fold ([h (hash)]) ([d (in-list ds)])
                   (hash-update h (let ([p (filter symbol? (first d))]) (if (null? p) 'top (last p))) add1 0)))
      (printf "  by field: ~a\n" (sort (hash->list by) > #:key cdr)))
    (define shown (let ([skip (getenv "DATA_COMPARE_SKIP")])
                    (if skip (filter (lambda (d) (not (memq (string->symbol skip) (first d)))) ds) ds)))
    (for ([d (in-list (take shown (min (string->number (or (getenv "DATA_COMPARE_SHOW") "5")) (length shown))))])
      (printf "  ~s: ours ~s, theirs ~s\n" (first d) (second d) (third d)))))
