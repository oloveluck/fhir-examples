#lang racket/base
;;; fragments-compare.rkt — this toolkit's `_includes` fragments held to the IG Publisher's, kind by
;;; kind.
;;;
;;;   racket ig-site/fragments-compare.rkt <run> [kind …]
;;;
;;; <run> is a directory the IG Publisher built a guide in. Every fragment this toolkit writes
;;; (fhir/site/fragments) is set beside the official file of that name, byte for byte, and each
;;; kind is reported: how many the official run wrote, how many are the same here, how many
;;; differ (the first few named), how many this toolkit writes that the official run did not.
;;; The official files of kinds not made here are counted by kind (the census of what is left).
;;; With kinds named, only those are reported, and every difference of them is shown.

(require racket/file racket/list racket/string
         fhir/site/project fhir/site/fragments fhir/site/fragment-features
         (only-in fhir/site/table current-tree-images))

;; official-bytes : path path -> bytes   an official fragment as compared: a table drawn with its
;; images inline names each tree image as `url(<the run's temp/pages>data:…)` (the generator puts
;; its image path, the language's folder for a translated page, before the data: the publisher's
;; slip), which is written here as `url(data:…)`
(define (official-bytes run f)
  (define bs (file->bytes f))
  (define leaked (byte-regexp (bytes-append #"url\\(" (regexp-quote (path->bytes (path->complete-path (build-path run "temp" "pages"))))
                                            #"(/[a-z][a-z])?data:")))
  (regexp-replace* leaked bs #"url(data:"))

;; kind-of : string (listof string) -> (values string|#f string|#f)   an official fragment's
;; resource prefix ("Type-id") and kind, by the guide's resources (longest prefix first)
(define (kind-of name prefixes)
  (define p (for/first ([p (in-list prefixes)] #:when (string-prefix? name (string-append p "-"))) p))
  (cond
    [p (values p (pattern-kind (regexp-replace #rx"(-[a-z][a-z])?\\.xhtml$" (substring name (add1 (string-length p))) "")))]
    [else (values #f #f)]))

;; pattern-kind : string -> string   a kind of a computed part named by its pattern
;; (`obligations-actor-Consumer` is `obligations-actor-<actor>`)
(define (pattern-kind k)
  (cond [(regexp-match #rx"^obligations-actor-[A-Za-z0-9.-]+?(-all)?$" k)
         => (lambda (m) (string-append "obligations-actor-<actor>" (or (cadr m) "")))]
        [else k]))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define run (car args))
  (define only (cdr args))
  ;; the snapshot drawn: the one the official run published (its output); with
  ;; FRAGMENTS_SNAPSHOT=own, the one this toolkit generates. The official run writes every view
  ;; (this toolkit's builds write JSON alone), so the pages' links name all three.
  (define p (open-project run
                          #:snapshots (if (equal? (getenv "FRAGMENTS_SNAPSHOT") "own") 'own 'published)
                          #:formats '("xml" "json" "ttl")))
  (define resources (project-resources p))
  (define s (project-site p))
  (define started (current-inexact-milliseconds))
  ;; an official run's bytes hold its generator's slip: one table of tree images for the whole run
  ;; (fhir/site/table `current-tree-images`), so the resources are drawn in its order with one table
  ;; (a unit's files of the pages themselves — `../<file>`: downloads, images — are no includes)
  (define ours (parameterize ([current-tree-images (make-hash)])
                 (filter (lambda (f) (not (regexp-match? #rx"^[.][.]/" (car f))))
                         (append* (map (lambda (r) (resource-fragments r s)) resources)))))
  (define took (- (current-inexact-milliseconds) started))
  (define includes (build-path run "temp" "pages" "_includes"))
  (define prefixes (sort (for/list ([r (in-list resources)]) (format "~a-~a" (hash-ref r 'resourceType) (hash-ref r 'id)))
                         > #:key string-length))
  (define official
    (for/list ([f (in-list (directory-list includes))] #:when (file-exists? (build-path includes f))) (path->string f)))
  (define made-kinds (map car kinds))
  ;; per kind: official count, same, differ (names), ours only
  (define stats (make-hash))
  (define (bump! k field v) (hash-update! stats k (lambda (h) (hash-update h field (lambda (x) (cons v x)) '())) (hash)))
  (define ours-by (for/hash ([o (in-list ours)]) (values (car o) (cdr o))))
  (for ([n (in-list official)])
    (define-values (p k) (kind-of n prefixes))
    (when k
      (bump! k 'official n)
      (define o (hash-ref ours-by n #f))
      (cond
        [(not o) (bump! k 'missing n)]
        [(equal? (string->bytes/utf-8 o) (official-bytes run (build-path includes n))) (bump! k 'same n)]
        [else (bump! k 'differ n)])))
  (define official-set (for/hash ([n (in-list official)]) (values n #t)))
  (for ([o (in-list ours)] #:unless (hash-ref official-set (car o) #f))
    (define-values (p k) (kind-of (car o) prefixes))
    (bump! (or k (car o)) 'ours-only (car o)))
  ;; FRAGMENTS_DUMP=dir: every differing fragment of ours written there, to diff with the official
  (let ([dump (getenv "FRAGMENTS_DUMP")])
    (when dump
      (make-directory* dump)
      (for* ([(k v) (in-hash stats)] [d (in-list (hash-ref v 'differ '()))])
        (call-with-output-file (build-path dump d) (lambda (o) (write-string (hash-ref ours-by d) o)) #:exists 'replace))))
  (define (n k f) (length (hash-ref (hash-ref stats k (hash)) f '())))
  (printf "~a fragments written here in ~a ms; ~a files in the official _includes\n" (length ours) (round took) (length official))
  (printf "kinds made here:\n")
  (for ([k (in-list made-kinds)] #:when (or (null? only) (member k only)))
    (printf "  ~a: official ~a, the same ~a, differ ~a, here only ~a\n" k (n k 'official) (n k 'same) (n k 'differ) (n k 'ours-only))
    (define ds (reverse (hash-ref (hash-ref stats k (hash)) 'differ '())))
    (for ([d (in-list (take ds (min (if (null? only) 3 (length ds)) (length ds))))])
      (printf "    differs: ~a\n" d))
    (for ([d (in-list (take (hash-ref (hash-ref stats k (hash)) 'missing '()) (min 3 (n k 'missing))))])
      (printf "    not made: ~a\n" d))
    (for ([d (in-list (take (hash-ref (hash-ref stats k (hash)) 'ours-only '()) (min 3 (n k 'ours-only))))])
      (printf "    here only: ~a\n" d)))
  (when (null? only)
    (define left (for/list ([(k v) (in-hash stats)] #:unless (member k made-kinds)) (cons k (length (hash-ref v 'official '())))))
    (printf "kinds not made here: ~a, ~a files\n" (length left) (apply + (map cdr left)))
    (for ([k (in-list (sort left > #:key cdr))]) (printf "  ~a ~a\n" (car k) (cdr k)))
    ;; every kind the official run wrote has a row in the coverage table
    (define patterns
      (for/list ([r (in-list fragment-rows)] #:when (eq? (row-group r) 'resource))
        (pregexp (string-append "^" (string-replace (regexp-quote (row-name r)) "<actor>" "(?:<actor>|[A-Za-z0-9.-]+)") "$"))))
    (define unrowed (for/list ([(k v) (in-hash stats)] #:unless (for/or ([p (in-list patterns)]) (regexp-match? p k))) k))
    (printf "official kinds with no row in the coverage table: ~a\n" (if (null? unrowed) "none" (sort unrowed string<?)))))
