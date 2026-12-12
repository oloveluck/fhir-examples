#lang racket/base

;;; guides.rkt — the published guides the ecosystem work is held to (the fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase A): other people's Libraries, plans, forms and measures.
;;;
;;; A Guide is (guide name version what): its package on packages.fhir.org and what it is here for.
;;; The packages are fetched into ig-servers/packages (gitignored) with their dependencies, each
;;; checked against the registry's SHA-1 and recorded in ig-servers/packages.lock (committed):
;;;   racket ecosystem/guides.rkt            fetch what is not here, then list what is
;;; A test that reads a guide skips itself, with a note, when the guide is not fetched.

(require racket/contract racket/list racket/string
         (only-in fhir/package read-package)
         (only-in "../ig-servers/fetch.rkt" fetch-ig! packages-dir))

(provide (struct-out guide)
         (contract-out
          [guides (listof guide?)]
          [guide-named (-> string? guide?)]
          ;; guide-file : Guide -> path|#f   its package, when it is fetched
          [guide-file (-> guide? (or/c path? #f))]
          ;; guide-resources : Guide -> (listof (cons file-name jsexpr))   every resource of the
          ;; package, its definitions and then its examples, read once a process
          [guide-resources (-> guide? (listof (cons/c string? hash?)))]
          ;; guide-packages : Guide -> (listof path)   the package and every package it depends on
          ;; that is fetched, the guide's own first
          [guide-packages (-> guide? (listof path?))]))

(struct guide (name version what) #:transparent)

(define guides
  (list (guide "hl7.fhir.uv.cql" "2.0.0" "Using CQL with FHIR: Library profiles, $evaluate, $cql")
        (guide "hl7.fhir.uv.cpg" "2.0.0" "Clinical Practice Guidelines: plans, activities, worked examples")
        (guide "hl7.fhir.uv.sdc" "4.0.0" "Structured Data Capture: forms, $populate, $extract")
        (guide "fhir.cdc.opioid-cds-r4" "2022.1.0" "CDC's opioid prescribing rules as decision support")
        (guide "smart.who.int.immunizations" "1.0.0" "WHO's immunization guide: every layer in one guide")
        (guide "hl7.fhir.us.cqfmeasures" "5.0.0" "Quality Measures: measures and their libraries")
        (guide "hl7.fhir.uv.subscriptions-backport" "1.1.0" "Subscriptions for R4: topics and notifications")))

(define (guide-named name)
  (or (findf (lambda (g) (equal? (guide-name g) name)) guides)
      (raise-user-error 'guides "no guide named ~a (there are: ~a)" name (string-join (map guide-name guides) ", "))))

(define (package-file name version)
  (define f (build-path (packages-dir) (format "~a-~a.tgz" name version)))
  (and (file-exists? f) f))

(define (guide-file g) (package-file (guide-name g) (guide-version g)))

(define read-resources
  (let ([seen (make-hash)])
    (lambda (file)
      (hash-ref! seen file
                 (lambda ()
                   (define-values (_m rs examples) (read-package file))
                   (for/list ([r (in-list (append rs examples))] #:when (hash-ref (cdr r) 'resourceType #f)) r))))))

(define (guide-resources g)
  (define f (guide-file g))
  (if f (read-resources f) '()))

;; dependencies : path -> (listof (cons name version))
(define (dependencies file)
  (define-values (m _r _e) (read-package file #:select (lambda (_) #f)))
  (define ds (and m (hash-ref m 'dependencies #f)))
  (if (hash? ds) (for/list ([(k v) (in-hash ds)]) (cons (symbol->string k) v)) '()))

(define (guide-packages g)
  (define first-file (guide-file g))
  (if (not first-file)
      '()
      (let loop ([todo (dependencies first-file)] [seen (list first-file)])
        (cond [(null? todo) (reverse seen)]
              [else
               (define f (package-file (caar todo) (cdar todo)))
               (if (and f (not (member f seen)))
                   (loop (append (cdr todo) (dependencies f)) (cons f seen))
                   (loop (cdr todo) seen))]))))

(module+ main
  (for ([g (in-list guides)])
    (unless (guide-file g)
      (printf "fetching ~a ~a\n" (guide-name g) (guide-version g))
      (fetch-ig! (guide-name g) (guide-version g))))
  (for ([g (in-list guides)])
    (printf "~a ~a: ~a resources, ~a packages with its dependencies\n   ~a\n"
            (guide-name g) (guide-version g) (length (guide-resources g)) (length (guide-packages g)) (guide-what g))))

(module+ test
  (require rackunit)
  (check-equal? (guide-version (guide-named "hl7.fhir.uv.sdc")) "4.0.0")
  (check-exn #rx"no guide named" (lambda () (guide-named "nothing"))))
