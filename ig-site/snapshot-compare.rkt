#lang racket/base
;;; snapshot-compare.rkt — this toolkit's snapshots (fhir/sd/snapshot) held to the IG Publisher's.
;;;
;;;   racket ig-site/snapshot-compare.rkt [--package <file.tgz>]… <run> [profile-id …]
;;;
;;; <run> is a directory the IG Publisher built a guide in: each StructureDefinition of
;;; fsh-generated/resources (the differential SUSHI wrote) is given to `generate-snapshot`, and the
;;; elements are set beside the snapshot the publisher wrote into output/. The publisher pins a
;;; canonical's version when the guide asks (`pin-canonicals`), and a core package states some
;;; (a binding's value set, `|4.0.1`); which canonicals carry a version is the published
;;; resource's, not the snapshot's, so a `|version` is taken off both sides before they are compared. Reported: profiles whose element ids are the same in
;;; the same order, elements the same on every key, and the keys that differ (with an example each).
;;; With profile ids named, every difference of those is shown. The definitions in context are the R4
;;; core package, each package given (the run's dependencies as the publisher's cache held them:
;;; the extensions package, say), and the guide's own definitions, packed for the run.

(require racket/list racket/string racket/match racket/file racket/path json file/tar
         fhir/sd/snapshot fhir/sd/sd-index fhir/spec-package)

;; unpinned : json -> json   every string `<url>|<version>` as `<url>`
(define (unpinned j)
  (cond
    [(hash? j) (for/hasheq ([(k v) (in-hash j)]) (values k (unpinned v)))]
    [(list? j) (map unpinned j)]
    [(and (string? j) (regexp-match #px"^(https?://[^|\\s]+)\\|[0-9][0-9A-Za-z.-]*$" j)) => cadr]
    [else j]))

(define (sds dir)
  (for/list ([f (in-list (sort (directory-list dir #:build? #t) path<?))]
             #:when (regexp-match? #rx"/StructureDefinition-[^/]*[.]json$" (path->string f)))
    (call-with-input-file f read-json)))

(define (ids l) (map (lambda (e) (hash-ref e 'id #f)) l))

;; own-package : Path -> Path   the guide's own definitions as a package file (a temporary one)
(define (own-package dir)
  (define work (make-temporary-directory))
  (for ([f (in-list (directory-list dir #:build? #t))] #:when (regexp-match? #rx"[.]json$" (path->string f)))
    (copy-file f (build-path work (file-name-from-path f))))
  (define tgz (make-temporary-file "guide~a.tgz"))
  (delete-file tgz)
  (parameterize ([current-directory work])
    (apply tar-gzip tgz (map path->string (directory-list work)) #:path-prefix "package"))
  tgz)

(module+ main
  (define-values (given args)
    (let loop ([as (vector->list (current-command-line-arguments))] [ps '()])
      (match as
        [(list* "--package" p rest) (loop rest (cons p ps))]
        [_ (values (reverse ps) as)])))
  (define run (car args))
  (define only (cdr args))
  (define by-key (make-hash))      ; key -> (count . example)
  (define profiles 0) (define same-order 0) (define elements 0) (define same-elements 0)
  (define missing 0) (define extra 0)
  (define started (current-inexact-milliseconds))
  (define own (own-package (build-path run "fsh-generated" "resources")))
  (parameterize ([current-sd-packages (append (list (path->string own)) given
                                              (list (spec-package-path "hl7.fhir.r4.core.tgz")))])
    (for ([sd (in-list (sds (build-path run "fsh-generated" "resources")))]
          #:when (or (null? only) (member (hash-ref sd 'id) only)))
      (define id (hash-ref sd 'id))
      (define off-file (build-path run "output" (format "StructureDefinition-~a.json" id)))
      (when (file-exists? off-file)
        (set! profiles (add1 profiles))
        (define off (unpinned (hash-ref (hash-ref (call-with-input-file off-file read-json) 'snapshot) 'element)))
        (define ours (unpinned (with-handlers ([exn:fail? (lambda (e) (printf "~a: raised ~a\n" id (exn-message e)) '())])
                                 (generate-snapshot sd))))
        (cond
          [(equal? (ids ours) (ids off)) (set! same-order (add1 same-order))]
          [(pair? only)
           (printf "~a: ours only ~a\n  official only ~a\n" id (remove* (ids off) (ids ours)) (remove* (ids ours) (ids off)))
           (for ([a (ids ours)] [b (ids off)] [i (in-naturals)] #:unless (equal? a b) #:final #t)
             (printf "  first out of order at ~a: ours ~a, official ~a\n" i a b))])
        (define ob (for/hash ([e (in-list off)]) (values (hash-ref e 'id) e)))
        (define ourb (for/hash ([e (in-list ours)]) (values (hash-ref e 'id) e)))
        (set! missing (+ missing (length (remove* (ids ours) (ids off)))))
        (set! extra (+ extra (length (remove* (ids off) (ids ours)))))
        (for ([e (in-list ours)])
          (define o (hash-ref ob (hash-ref e 'id) #f))
          (when o
            (set! elements (add1 elements))
            (define bad (for/list ([k (in-list (remove-duplicates (append (hash-keys e) (hash-keys o))))]
                                   #:unless (equal? (hash-ref e k 'absent) (hash-ref o k 'absent)))
                          k))
            (if (null? bad) (set! same-elements (add1 same-elements))
                (for ([k (in-list bad)])
                  (hash-update! by-key k (lambda (p) (cons (add1 (car p)) (cdr p)))
                                (cons 0 (list (hash-ref e 'id) (hash-ref e k 'absent) (hash-ref o k 'absent))))
                  (when (pair? only)
                    (printf "  ~a ~a:\n    ours     ~a\n    official ~a\n" (hash-ref e 'id) k
                            (jsexpr->string (hash-ref e k 'absent) #:indent #f) (jsexpr->string (hash-ref o k 'absent)))))))))))
  (printf "~a profiles in ~a ms: the same element ids in the same order ~a; elements compared ~a, the same on every key ~a; official elements not made ~a, made and not official ~a\n"
          profiles (round (- (current-inexact-milliseconds) started)) same-order elements same-elements missing extra)
  (for ([p (in-list (sort (hash->list by-key) > #:key cadr))])
    (define ex (cddr p))
    (printf "  ~a: ~a  (e.g. ~a)\n" (car p) (cadr p) (car ex))))
