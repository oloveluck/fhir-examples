#lang racket/base
;;; profile-tables-compare.rkt — this toolkit's profile tables held to the IG Publisher's, line by
;;; line.
;;;
;;;   racket ig-site/profile-tables-compare.rkt <run> [profile-id …]
;;;
;;; <run> is a directory the IG Publisher built a guide in. Each StructureDefinition the run
;;; published is drawn by fhir/site/profile-table from the snapshot the run published, and set
;;; beside the official temp/pages/_includes/StructureDefinition-<id>-snapshot.xhtml. The
;;; definitions are the run's (its output, its ActorDefinitions as SUSHI wrote them), the R4 core
;;; package and the extensions and terminology packages from the publisher's own cache
;;; (~/.fhir/packages). A code's display and a value set the publisher fetched from its terminology
;;; server are read from the run's input-cache/txcache, which stands in for that server. With
;;; profile ids named, every differing line of those is shown.
;;;
;;; IPS 2.0.1, IG Publisher 3.0.11: 32 of 32 tables, 15,647 of 15,647 lines the same (2026-12-17).
(require racket/file racket/list racket/string json file/gunzip file/untar
         fhir/site/profile-table fhir/site/txcache fhir/site/definitions fhir/site/xhtml fhir/spec-package fhir/package)
(module+ main
  (define-values (run only)
    (let ([args (vector->list (current-command-line-arguments))])
      (when (null? args)
        (eprintf "usage: racket ig-site/profile-tables-compare.rkt <run> [profile-id …]\n")
        (exit 2))
      (values (car args) (cdr args))))

  (define (package-file-json tgz name)
    (define found #f)
    (define-values (pin pout) (make-pipe (* 1024 1024)))
    (thread (lambda () (call-with-input-file tgz (lambda (gz) (gunzip-through-ports gz pout))) (close-output-port pout)))
    (untar pin #:handle-entry (lambda (kind n content size attribs)
                                 (define bs (if (eq? kind 'file) (read-bytes size content) #""))
                                 (when (and (eq? kind 'file) (equal? (path->string n) name)) (set! found (bytes->jsexpr (regexp-replace #rx#"^\357\273\277" bs #"")))) '()))
    found)
  (define defs-rx #rx"^(StructureDefinition|ValueSet|CodeSystem)-")
  (define core (spec-package-path "hl7.fhir.r4.core.tgz"))
  (define core-pkg
    (let-values ([(m rs ex) (read-package core #:select (lambda (f) (regexp-match? defs-rx f)))])
      (list (package-file-json core "package/package.json") (package-file-json core "other/spec.internals")
            (for/hash ([e (in-list rs)]) (values (hash-ref (cdr e) 'url) (cdr e))))))
  (define (dir-pkg d)
    (list (call-with-input-file (build-path d "package.json") read-json)
          (call-with-input-file (build-path d "other" "spec.internals") read-json)
          (for/hash ([f (in-list (directory-list d #:build? #t))] #:when (regexp-match? #rx"/(StructureDefinition|ValueSet|CodeSystem)-[^/]*[.]json$" (path->string f)))
            (define j (call-with-input-file f read-json)) (values (hash-ref j 'url) j))))
  (define home (find-system-path 'home-dir))
  (define ext-pkg (dir-pkg (build-path home ".fhir" "packages" "hl7.fhir.uv.extensions.r4#5.3.0" "package")))
  (define tho-pkg (dir-pkg (build-path home ".fhir" "packages" "hl7.terminology.r4#7.5.0" "package")))
  (define ig (call-with-input-file (build-path run "template" "onGenerate-ig-working.json") read-json))
  (define out (build-path run "output"))
  (define displays (txcache-displays (build-path run "input-cache" "txcache")))
  (define fetched (txcache-value-sets (build-path run "input-cache" "txcache")))
  (define resources
    (for/list ([f (in-list (directory-list out #:build? #t))]
               #:when (regexp-match? #rx"/(StructureDefinition|ValueSet|CodeSystem)-[^/]*[.]json$" (path->string f)))
      (call-with-input-file f read-json)))
  (define actors
    (for/list ([f (in-list (directory-list (build-path run "fsh-generated" "resources") #:build? #t))]
               #:when (regexp-match? #rx"/ActorDefinition-[^/]*[.]json$" (path->string f)))
      (call-with-input-file f read-json)))
  (define defs (definition-index (append resources actors) ig #:packages (list core-pkg ext-pkg tho-pkg)))
  (define incl (build-path run "temp" "pages" "_includes"))
  (define (rows s) (string-split (regexp-replace* #rx"{% (end)?raw %}" s "") "\r\n"))

  (define total 0) (define same 0) (define files-same 0) (define files 0)
  (for ([sd (in-list resources)] #:when (and (equal? (hash-ref sd 'resourceType) "StructureDefinition")
                                             (or (null? only) (member (hash-ref sd 'id) only))))
    (define f (build-path incl (format "StructureDefinition-~a-snapshot.xhtml" (hash-ref sd 'id))))
    (when (file-exists? f)
      (set! files (add1 files))
      (define official (rows (file->string f)))
      (define ours (rows (compose-xhtml (profile-table sd defs "http://hl7.org/fhir/R4/" #:prefix "s" #:id-suffix "S" #:code-display displays #:fetched-value-set fetched))))
      (define n (for/sum ([a official] [b ours]) (if (equal? a b) 1 0)))
      (set! total (+ total (length official))) (set! same (+ same n))
      (when (equal? official ours) (set! files-same (add1 files-same)))
      (printf "~a: ~a of ~a rows (ours ~a)\n" (hash-ref sd 'id) n (length official) (length ours))
      (unless (null? only)
        (for ([a official] [b (append ours (make-list (max 0 (- (length official) (length ours))) ""))] [i (in-naturals)] #:unless (equal? a b))
          (printf "~a\n off: ~a\n our: ~a\n" i a b)))))
  (printf "files the same ~a of ~a; rows the same ~a of ~a\n" files-same files same total))
