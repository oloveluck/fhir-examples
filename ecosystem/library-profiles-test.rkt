#lang racket/base

;;; library-profiles-test.rkt — the Library a published Library's own CQL computes to
;;; (cql/expression `library-computed`: its ELM beside its CQL, its parameters, what it depends on,
;;; the data it retrieves) held to the profiles a Library is published under: the CQL IG's
;;; cql-library, cql-module and elm-json-library, and CRMI's computable and shareable Library.
;;; The fhir repository's docs/ecosystem-alignment-plan.md, phase C.
;;;
;;; Three things are held, over every Library of the seven guides that carries its CQL:
;;;   1. nothing this toolkit writes is an error: no error of the computed Library is at
;;;      `content`, `parameter`, `relatedArtifact` or `dataRequirement`, or below one;
;;;   2. the computed Library holds exactly one `text/cql` and one `application/elm+json` content
;;;      (the profiles' clb-1 and ejl-1), as 75 of the 363 published ones do (WHO's carry no ELM JSON);
;;;   3. no fewer computed Libraries than published ones have no error at all: 59 against 50 (the
;;;      errors left are the published resources' own: a title or description a shareable Library
;;;      requires, and WHO's 279 that state knowledge capabilities without `shareable` and
;;;      `publishable`).
;;; Each Library is validated once against the five profiles together, in the package context of
;;; the CQL IG and CRMI. A guide that is not fetched is skipped.

(module+ test
  (require rackunit racket/list racket/string racket/runtime-path
           fhir/r4/schemas fhir/sd/sd-index fhir/conformance/validate fhir/context
           (only-in fhir/spec-package spec-package-path)
           (only-in cql/expression library-computed)
           "guides.rkt" "expressions.rkt" "libraries.rkt")

  (define profile-urls
    '("http://hl7.org/fhir/uv/cql/StructureDefinition/cql-library"
      "http://hl7.org/fhir/uv/cql/StructureDefinition/cql-module"
      "http://hl7.org/fhir/uv/cql/StructureDefinition/elm-json-library"
      "http://hl7.org/fhir/uv/crmi/StructureDefinition/crmi-computablelibrary"
      "http://hl7.org/fhir/uv/crmi/StructureDefinition/crmi-shareablelibrary"))

  ;; CRMI 2.0.0 is fetched with the guides (ig-servers/packages.lock pins it)
  (define-runtime-path crmi "../ig-servers/packages/hl7.fhir.uv.crmi-2.0.0.tgz")
  (define context
    (remove-duplicates
     (append (guide-packages (guide-named "hl7.fhir.uv.cql"))
             (if (file-exists? crmi) (list crmi) '())
             (list (spec-package-path "hl7.fhir.r4.core.tgz")))))
  (define profiles
    (parameterize ([current-sd-packages context])
      (filter values (map resolve-sd-raw profile-urls))))

  ;; errors : Library -> (listof (cons path message))
  (define (errors library)
    (parameterize ([current-sd-packages context])
      (for/list ([i (in-list (validate-issues library #:profiles profiles))]
                 #:when (equal? (format "~a" (issue-severity i)) "error"))
        (cons (format "~a" (issue-path i)) (issue-msg i)))))
  ;; ours? : path -> boolean   at or below an element this toolkit writes
  (define (ours? path)
    (regexp-match? #rx"^(Library[.](content|parameter|relatedArtifact|dataRequirement)|Attachment|ParameterDefinition|RelatedArtifact|DataRequirement)" path))
  (define (contents-of library type)
    (count (lambda (c) (string-prefix? (hash-ref c 'contentType "") type)) (hash-ref library 'content '())))

  (cond
    [(< (length profiles) (length profile-urls)) (printf "  the CQL IG and CRMI are not fetched: skipped\n")]
    [else
     (define-values (libraries published-clean computed-clean one-of-each published-one-of-each at-ours)
       (for*/fold ([n 0] [pc 0] [cc 0] [one 0] [pone 0] [bad '()])
                  ([g (in-list guides)] #:when (guide-file g)
                   [ctx (in-value (guide-content g))]          ; a guide's content is built once
                   [pub (in-list (libraries-of g))])
         (define-values (computed _errors) (library-computed ctx (or (hash-ref pub 'url #f) (hash-ref pub 'name))))
         (define (one-of-each? l) (and (= (contents-of l "text/cql") 1) (= (contents-of l "application/elm+json") 1)))
         (define before (errors pub))
         (define after (errors computed))
         (values (add1 n)
                 (+ pc (if (null? before) 1 0))
                 (+ cc (if (null? after) 1 0))
                 (+ one (if (one-of-each? computed) 1 0))
                 (+ pone (if (one-of-each? pub) 1 0))
                 (append (for/list ([e (in-list after)] #:when (ours? (car e)))
                           (format "~a ~a: ~a" (hash-ref pub 'name "?") (car e) (cdr e)))
                         bad))))
     (printf "  ~a Libraries held to ~a profiles: with no error ~a as published, ~a as computed; one CQL and one ELM content ~a as published, ~a as computed\n"
             libraries (length profiles) published-clean computed-clean published-one-of-each one-of-each)
     (test-case "every Library that carries its CQL is computed"
       (check-true (>= libraries 363)))
     (test-case "nothing this toolkit writes is an error"
       (check-equal? at-ours '()))
     (test-case "one text/cql and one application/elm+json content, in every computed Library"
       (check-equal? one-of-each libraries))
     (test-case "no fewer Libraries without an error than as published"
       (check-true (>= computed-clean published-clean))
       (check-true (>= computed-clean 59)))]))
