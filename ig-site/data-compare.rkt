#lang racket/base
;;; data-compare.rkt — this toolkit's `_data/*.json` held to the IG Publisher's, file by file.
;;;
;;;   racket ig-site/data-compare.rkt <run>
;;;
;;; <run> is a directory the IG Publisher built a guide in (its template/ and temp/pages/_data/).
;;; Each file this toolkit makes is compared with the official one as JSON values: the same, or the
;;; paths at which they differ (the first few shown). So far the template's own scripts, given the
;;; ImplementationGuide the publisher hands them (template/onGenerate-ig-working.json).

(require racket/file racket/list racket/string racket/port json file/gunzip file/untar
         fhir/site/template fhir/site/pages fhir/site/data fhir/package fhir/spec-package
         (only-in fhir/package-set package-file package-manifest))

(provide json-differences)

;; package-file-json : path string -> jsexpr|#f   one file of a package (a byte-order mark aside)
(define (package-file-json tgz name)
  (define found #f)
  (define-values (pin pout) (make-pipe (* 1024 1024)))
  (thread (lambda () (call-with-input-file tgz (lambda (gz) (gunzip-through-ports gz pout))) (close-output-port pout)))
  (untar pin #:handle-entry
         (lambda (kind n content size attribs)
           (define bs (if (eq? kind 'file) (read-bytes size content) #""))
           (when (and (eq? kind 'file) (equal? (path->string n) name))
             (set! found (bytes->jsexpr (regexp-replace #rx#"^\357\273\277" bs #""))))
           '()))
  found)

;; guide-resources : path -> (listof jsexpr)   what the guide's sources compile to (SUSHI's output
;; for now; this toolkit's FSH compile next)
(define (guide-resources run)
  (for/list ([f (in-list (sort (directory-list (build-path run "fsh-generated" "resources") #:build? #t) path<?))]
             #:when (regexp-match? #rx"[.]json$" (path->string f)))
    (call-with-input-file f read-json)))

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
  (define ig (call-with-input-file (build-path run "template" "onGenerate-ig-working.json") read-json))
  (define template (build-path run "template"))
  (define (official name) (call-with-input-file (build-path run "temp" "pages" "_data" name) read-json))
  (define grouped (grouped-ig ig (template-groupings template)))
  (define resources (guide-resources run))
  (define guide (for/first ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType) "ImplementationGuide")) r))
  (define ours
    (list (cons "info.json" (info-json ig))
          (cons "artifacts.json" (artifacts-json ig))
          (cons "artifactsTable.json" (artifacts-table grouped))
          (cons "stringsArtifacts.json"
                (strings-artifacts ig (template-groupings template)
                                   (call-with-input-file (build-path template "translations" "stringsArtifacts.json") read-json)))
          (cons "canonicals.json" (canonicals resources guide))
          (cons "structuredefinitions.json"
                (let* ([core (spec-package-path "hl7.fhir.r4.core.tgz")]
                       [sds (let-values ([(m rs ex) (read-package core #:select (lambda (f) (regexp-match? #rx"^StructureDefinition-" f)))])
                              (for/hash ([e (in-list rs)]) (values (hash-ref (cdr e) 'url) (cdr e))))]
                       [known (known-definitions resources guide
                                                 #:packages (list (cons (package-file-json core "package/package.json")
                                                                        (package-file-json core "other/spec.internals")))
                                                 #:definition (lambda (u) (hash-ref sds u #f)))])
                  (structure-definitions resources guide known #:languages (ig-languages ig) #:generated "<generated>")))
          (cons "languages.json"
                (languages-json ig (package-file-json (spec-package-path "hl7.fhir.r4.core.tgz") "package/ValueSet-languages.json")))
          (cons "stringsBase.json" (call-with-input-file (build-path template "translations" "stringsBase.json") read-json))
          (cons "resources.json"
                (let* ([files (sort (for/list ([r (in-list resources)])
                                      (cons (format "fsh-generated/resources/~a-~a.json" (hash-ref r 'resourceType) (hash-ref r 'id)) r))
                                    (lambda (a b) (or (equal? (hash-ref (cdr a) 'resourceType) "ImplementationGuide")
                                                      (and (not (equal? (hash-ref (cdr b) 'resourceType) "ImplementationGuide"))
                                                           (string<? (car a) (car b))))))]
                       [examples (for/hash ([e (in-list (hash-ref (hash-ref guide 'definition) 'resource '()))]
                                            #:when (or (eq? (hash-ref e 'exampleBoolean #f) #t) (hash-ref e 'exampleCanonical #f)))
                                   (values (hash-ref (hash-ref e 'reference) 'reference) #t))])
                  (define r5-types
                    (let-values ([(m rs ex) (read-package (spec-package-path "hl7.fhir.r5.core.tgz")
                                                          #:select (lambda (f) (regexp-match? #rx"^StructureDefinition-" f)))])
                      (for/hash ([e (in-list rs)] #:when (equal? (hash-ref (cdr e) 'kind #f) "resource"))
                        (values (hash-ref (cdr e) 'type) #t))))
                  (for/hasheq ([e (in-list (resources-json files ig
                                                           #:modelled? (lambda (t) (hash-ref r5-types t #f))
                                                           #:example? (lambda (r) (hash-ref examples (format "~a/~a" (hash-ref r 'resourceType) (hash-ref r 'id)) #f))
                                                           #:run-date "<generated>"
                                                          
                                                           #:languages (ig-languages ig)))])
                    (values (string->symbol (car e)) (cdr e)))))
          (cons "fhir.json"
                (let* ([core (spec-package-path "hl7.fhir.r4.core.tgz")]
                       [sds (let-values ([(m rs ex) (read-package core #:select (lambda (f) (regexp-match? #rx"^StructureDefinition-" f)))])
                              (map cdr rs))])
                  (fhir-json ig (package-file-json core "package/package.json") (package-file-json core "other/spec.internals") sds
                             #:languages (ig-languages ig))))
          (cons "questionnaires.json"
                (questionnaires-json resources ig #:run-date "<generated>" #:languages (ig-languages ig)
                                     #:start (for/sum ([r (in-list resources)]) (if (equal? (hash-ref r 'resourceType) "StructureDefinition") 1 0))))
          (cons "related.json"
                ;; the guides it names as related, by their packages here (the IG Publisher loads
                ;; each one's current build)
                (related-json ig (lambda (id) (let ([f (package-file id)]) (and f (package-manifest f))))))
          (cons "pages.json"
                (let ([intros (for/list ([f (in-list (directory-list (build-path run "input" "pagecontent")))]
                                         #:when (regexp-match? #rx"-intro[.]" (path->string f)))
                                (path->string f))]
                      [defaults (hash-ref (call-with-input-file (build-path template "config.json") read-json) 'defaults)])
                  (for/hasheq ([p (in-list (pages-json (finished-ig grouped) defaults #:intros intros))])
                    (values (string->symbol (car p)) (cdr p)))))))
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
