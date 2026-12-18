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

(require racket/file racket/list racket/string json file/gunzip file/untar file/tar
         (only-in fhir/site/snapshot published-snapshot snapshot-extensions) (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/package-set find-package)
         fhir/site/fragments fhir/site/fragment-features fhir/site/txcache fhir/site/expansions fhir/site/template (only-in fhir/site/stubs property) fhir/site/definitions fhir/spec-package fhir/package
         (only-in fhir/site/data package-paths) (only-in fhir/serialize/read-json read-fhir-json)
         (only-in fhir/serialize/fast-json fast-read-json fast-bytes->jsexpr)
         (only-in fhir/package-store package-entries package-entry-kind package-entry-url entry-bytes))

;; package-file-json : path string -> jsexpr|#f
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

(define (guide-resources run)
  (for/list ([f (in-list (sort (directory-list (build-path run "fsh-generated" "resources") #:build? #t) path<?))]
             #:when (regexp-match? #rx"[.]json$" (path->string f)))
    (call-with-input-file f read-json)))

;; official-bytes : path path -> bytes   an official fragment as compared: a table drawn with its
;; images inline names each tree image as `url(<the run's temp/pages>data:…)` (the generator puts
;; its image path, the language's folder for a translated page, before the data: the publisher's
;; slip), which is written here as `url(data:…)`
(define (official-bytes run f)
  (define bs (file->bytes f))
  (define leaked (byte-regexp (bytes-append #"url\\(" (regexp-quote (path->bytes (path->complete-path (build-path run "temp" "pages"))))
                                            #"(/[a-z][a-z])?data:")))
  (regexp-replace* leaked bs #"url(data:"))

;; types-in : json -> (listof string)   every resourceType in a resource, its contained and entries
(define (types-in j)
  (cond [(hash? j) (append (let ([t (hash-ref j 'resourceType #f)]) (if (string? t) (list t) '()))
                           (append* (map types-in (hash-values j))))]
        [(list? j) (append* (map types-in j))]
        [else '()]))

;; kind-of : string (listof string) -> (values string|#f string|#f)   an official fragment's
;; resource prefix ("Type-id") and kind, by the guide's resources (longest prefix first)
(define (kind-of name prefixes)
  (define p (for/first ([p (in-list prefixes)] #:when (string-prefix? name (string-append p "-"))) p))
  (cond
    [p (values p (pattern-kind (regexp-replace #rx"(-[a-z][a-z])?\\.xhtml$" (substring name (add1 (string-length p))) "")))]
    [else (values #f #f)]))

;; own-snapshots : (listof Resource) string -> (SD SD -> SD)   the snapshot this toolkit generates for a
;; profile or logical model of the guide (from SUSHI's differential, in the context the official run used: the
;; guide's own definitions at the guide's version, as the publisher stamps it, the extensions
;; package, the core), put in place of the published one
(define (own-snapshots resources version)
  (define dir (make-temporary-file "ips-own~a" 'directory))
  (make-directory* (build-path dir "package"))
  (call-with-output-file (build-path dir "package" "package.json")
    (lambda (o) (write-json (hasheq 'name "guide.own" 'version "0.0.0" 'fhirVersions '("4.0.1")) o)))
  (for ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType) "StructureDefinition"))
    (call-with-output-file (build-path dir "package" (format "StructureDefinition-~a.json" (hash-ref r 'id)))
      (lambda (o) (write-json (hash-set r 'version version) o))))
  (define tgz (build-path dir "own.tgz"))
  (parameterize ([current-directory dir]) (tar-gzip tgz "package"))
  (define core (spec-package-path "hl7.fhir.r4.core.tgz"))
  (define context (list tgz (find-package "hl7.fhir.uv.extensions.r4" "5.3.0") core))
  ;; the core specification's pages (its spec.internals' targets) and web root (its manifest's url)
  (define root (hash-ref (package-file-json core "package/package.json") 'url))
  (define pages (for/hash ([t (in-list (hash-ref (package-file-json core "other/spec.internals") 'targets '()))])
                  (values (car (string-split t "#" #:trim? #f)) #t)))
  (define (base-link u)
    (and (not (regexp-match? #rx"^[A-Za-z][A-Za-z0-9+.-]*:" u))
         (hash-ref pages (car (string-split u "#" #:trim? #f)) #f)
         (string-append root "/" u)))
  (define made (make-hash))
  (lambda (published r)
    (if (member (hash-ref r 'derivation #f) '("constraint" "specialization"))
        (hash-set published 'snapshot
                  (hash-ref! made (hash-ref r 'id)
                             (lambda ()
                               (parameterize ([current-sd-packages context])
                                 (define sd (hash-set r 'version version))
                                 (define exts (snapshot-extensions sd))
                                 (define els (published-snapshot sd #:base-link base-link))
                                 (if (null? exts) (hasheq 'element els) (hasheq 'extension exts 'element els))))))
        published)))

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
  (define template (build-path run "template"))
  (define ig (call-with-input-file (build-path template "onGenerate-ig-working.json") read-json))
  (define resources (guide-resources run))
  (define guide (for/first ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType) "ImplementationGuide")) r))
  (define examples
    (for/hash ([e (in-list (hash-ref (hash-ref guide 'definition) 'resource '()))]
               #:when (or (eq? (hash-ref e 'exampleBoolean #f) #t) (hash-ref e 'exampleCanonical #f)))
      (values (hash-ref (hash-ref e 'reference) 'reference) #t)))
  ;; R5's resource types: its StructureDefinitions of kind `resource`, each named by its url's last
  ;; step (read from the package store's index and the file's `kind`, none parsed)
  (define r5-types
    (for/hash ([e (in-list (package-entries (spec-package-path "hl7.fhir.r5.core.tgz")))]
               #:when (and (equal? (package-entry-kind e) "StructureDefinition") (package-entry-url e)
                           (regexp-match? #rx#"\"kind\" *: *\"resource\"" (entry-bytes e))))
      (values (last (string-split (package-entry-url e) "/")) #t)))
  (define config (call-with-input-file (build-path template "config.json") read-json))
  (define (example? r) (hash-ref examples (format "~a/~a" (hash-ref r 'resourceType) (hash-ref r 'id)) #f))
;; a package read from a directory the official run's cache holds (the versions it resolved:
  ;; run-specific): its manifest, its spec.internals and its definitions by url
  (define (cached-package name)
    (define d (build-path (find-system-path 'home-dir) ".fhir" "packages" name "package"))
    (and (directory-exists? d)
         (list (call-with-input-file (build-path d "package.json") read-json)
               (call-with-input-file (build-path d "other" "spec.internals") read-json)
               (for/hash ([f (in-list (directory-list d #:build? #t))]
                          #:when (regexp-match? #rx"/(StructureDefinition|ValueSet|CodeSystem|OperationDefinition)-[^/]*[.]json$" (path->string f)))
                 (define j (call-with-input-file f fast-read-json))
                 (values (hash-ref j 'url) j)))))
  (define cached (filter values (map cached-package '("hl7.fhir.uv.extensions.r4#5.3.0" "hl7.terminology.r4#7.5.0"
                                                     ;; IPA 1.1.0's (a dependency of IPS)
                                                     "hl7.terminology.r4#6.2.0"
                                                     ;; IPS's own dependency
                                                     "hl7.fhir.uv.ipa#1.1.0"))))
  (define core (spec-package-path "hl7.fhir.r4.core.tgz"))
  (define core-manifest (package-file-json core "package/package.json"))
  (define core-sds
    (for/hash ([e (in-list (package-entries core))]
               #:when (member (package-entry-kind e) '("StructureDefinition" "ValueSet" "CodeSystem"))
               [j (in-value (fast-bytes->jsexpr (entry-bytes e)))]
               #:when (hash? j))
      (values (hash-ref j 'url) j)))
  (define definitions
    (definition-index resources ig
      #:packages (cons (list core-manifest (package-file-json core "other/spec.internals") core-sds) cached)))
  ;; every search parameter in the official run's context: the core's (no page), the extensions
  ;; packages' (both versions it loaded: IPS's own and IPA's), the guide's own
  (define (cached-search-parameters name)
    (define d (build-path (find-system-path 'home-dir) ".fhir" "packages" name "package"))
    (define manifest (call-with-input-file (build-path d "package.json") read-json))
    (define paths (package-paths manifest (call-with-input-file (build-path d "other" "spec.internals") read-json)))
    (for/list ([f (in-list (directory-list d #:build? #t))]
               #:when (regexp-match? #rx"/SearchParameter-[^/]*[.]json$" (path->string f)))
      (define j (call-with-input-file f fast-read-json))
      (list j (hash-ref paths (hash-ref j 'url) #f) (hash-ref manifest 'name))))
  (define search-parameters
    (append
     (for/list ([j (in-list resources)] #:when (equal? (hash-ref j 'resourceType) "SearchParameter"))
       (list j (format "SearchParameter-~a.html" (hash-ref j 'id)) (hash-ref ig 'packageId)))
     (let-values ([(m rs ex) (read-package core #:select (lambda (f) (regexp-match? #rx"^SearchParameter-" f)))])
       (for/list ([e (in-list rs)]) (list (cdr e) #f (hash-ref core-manifest 'name))))
     (append-map cached-search-parameters '("hl7.fhir.uv.extensions.r4#5.3.0" "hl7.fhir.uv.extensions.r4#5.2.0"))))
  (define txcache (build-path run "input-cache" "txcache"))
  (define s (site ig (hash-ref ig 'packageId) (hash-ref core-manifest 'url) "dev"
                  example?
                  (lambda (r) (for/and ([t (in-list (types-in r))]) (hash-ref r5-types t #f)))
                  (ig-languages ig) definitions (hash-ref ig 'date "") resources
                  ;; the official run writes every view; this toolkit's builds write JSON alone
                  '("xml" "json" "ttl")
                  (lambda (r name) (property (hash-ref config 'defaults) r (example? r) name))
                  ;; the snapshot drawn: the one the official run published (its output); with
                  ;; FRAGMENTS_SNAPSHOT=own, its snapshot is the one this toolkit generates
                  (let ([own (and (equal? (getenv "FRAGMENTS_SNAPSHOT") "own") (own-snapshots resources (hash-ref ig 'version)))])
                    (lambda (r)
                      (define f (build-path run "output" (format "StructureDefinition-~a.json" (hash-ref r 'id))))
                      (and (file-exists? f)
                           (let ([published (call-with-input-file f fast-read-json)])
                             (if own (own published r) published)))))
                  (txcache-displays txcache) (txcache-value-sets txcache)
                  (lambda () search-parameters)
                  ;; a value set's codes: the server's answer the run kept, else expanded here
                  (make-expander (txcache-expansions txcache) definitions)
                  ;; a value set as expanded for its page: the server's answer the run kept, else
                  ;; composed from the answers for its includes, as the IG Publisher composes it
                  (make-page-expander (txcache-expanded-value-sets txcache) definitions
                                      #:parts (txcache-include-expansions txcache))
                  ;; the narrative written into a resource: the one the official run published (this
                  ;; toolkit does not generate narratives yet)
                  (lambda (r)
                    (define f (build-path run "output" (format "~a-~a.json" (hash-ref r 'resourceType) (hash-ref r 'id))))
                    (and (file-exists? f)
                         (hash-ref (read-fhir-json (open-input-string (regexp-replace #rx"^\uFEFF" (file->string f) ""))) 'text #f)))))
  (define started (current-inexact-milliseconds))
  (define ours (append* (map (lambda (r) (resource-fragments r s)) resources)))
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
