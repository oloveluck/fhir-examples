#lang racket/base

;;; census-test.rkt — what the published guides hold, as the ecosystem plan states it (the fhir
;;; repository's docs/ecosystem-alignment-plan.md, section 3), and every Expression of them asked
;;; through the seam (fhir/expression): the plan's phase B gate.
;;;
;;; The packages are pinned by SHA-1 (ig-servers/packages.lock), so what they hold is exact. A guide
;;; that is not fetched is skipped with a note (racket ecosystem/guides.rkt fetches them).
;;; For the seam: every expression finds an evaluator; what is prepared is a floor that only rises;
;;; what is not is in a named class, each a ceiling that only falls. And the guides' Libraries
;;; translated whole by this CQL translator: all 363 that carry their CQL (359 until phase C: the
;;; four were this translator's — `context Immunization`, a context that is a class of the model
;;; and no declared context, in two of WHO's; an argument of the caller's model given to a library
;;; that declares none, in two of CDC's; cql's tests/published-forms-test.rkt).

(require rackunit racket/list
         "guides.rkt" "census.rkt" "expressions.rkt")

(define (fetched name) (let ([g (guide-named name)]) (and (guide-file g) g)))
(define missing (filter (lambda (g) (not (guide-file g))) guides))
(unless (null? missing)
  (printf "census-test: not fetched, skipped: ~a\n" (map guide-name missing)))

;; ---- what the guides hold -----------------------------------------------------------------------
;; held : name -> (list Library PlanDefinition ActivityDefinition Measure Questionnaire StructureMap)
(define held
  (hash "hl7.fhir.uv.cql" '(13 0 0 0 0 0)
        "hl7.fhir.uv.cpg" '(21 38 50 4 5 0)
        "hl7.fhir.uv.sdc" '(1 0 0 0 38 3)
        "fhir.cdc.opioid-cds-r4" '(28 13 4 0 0 0)
        "smart.who.int.immunizations" '(279 138 3 41 10 16)
        "hl7.fhir.us.cqfmeasures" '(36 0 0 21 0 0)
        "hl7.fhir.uv.subscriptions-backport" '(0 0 0 0 0 0)))

(define censuses
  (for/hash ([g (in-list guides)] #:when (guide-file g)) (values (guide-name g) (guide-census g))))

(for ([(name c) (in-hash censuses)])
  (define (n type) (hash-ref (hash-ref c 'types) type 0))
  (check-equal? (map n '("Library" "PlanDefinition" "ActivityDefinition" "Measure" "Questionnaire" "StructureMap"))
                (hash-ref held name) name))

(when (null? missing)
  (define (total key sub) (for/sum ([c (in-hash-values censuses)]) (hash-ref (hash-ref c key) sub 0)))
  ;; the plan's sentences, each a count over the seven guides
  (check-equal? (for/sum ([c (in-hash-values censuses)]) (hash-ref (hash-ref c 'types) "Library" 0)) 378)
  (check-equal? (total 'libraries 'cql) 363)
  (check-equal? (total 'libraries 'parameter) 359)
  (check-equal? (total 'libraries 'elm-only) 2)
  (check-equal? (for/sum ([c (in-hash-values censuses)]) (hash-ref (hash-ref c 'types) "PlanDefinition" 0)) 189)
  (check-equal? (total 'plans "eca-rule") 182)
  (check-equal? (total 'triggers "named-event") 15)
  (check-equal? (total 'triggers "periodic") 9)
  ;; the expression languages: five spellings, and nothing else
  (check-equal? (for/fold ([h (hash)]) ([c (in-hash-values censuses)])
                  (for/fold ([h h]) ([(l n) (in-hash (hash-ref c 'languages))]) (hash-update h l (lambda (m) (+ m n)) 0)))
                (hash "text/cql-identifier" 1049 "text/cql.identifier" 17 "text/cql-expression" 964 "text/cql" 164
                      "text/fhirpath" 193 "application/x-fhir-query" 6)))

;; ---- every Expression through the seam ----------------------------------------------------------
;; asked : name -> (list total prepared-floor (hash outcome -> ceiling))
(define asked
  (hash "hl7.fhir.uv.cpg" (list 180 78 (hash 'needs-a-library 96 'no-definition 6))
        "hl7.fhir.uv.sdc" (list 172 167 (hash 'not-compiled 2 'unknown-function 2 'needs-a-library 1))
        "fhir.cdc.opioid-cds-r4" (list 17 17 (hash))
        "smart.who.int.immunizations" (list 1844 1844 (hash))
        "hl7.fhir.us.cqfmeasures" (list 180 143 (hash 'no-definition 20 'needs-a-library 17))))

(for ([(name expected) (in-hash asked)])
  (define g (fetched name))
  (when g
    (define o (outcomes (guide-rows g)))
    (define total (apply + (hash-values o)))
    (printf "  ~a: ~a of ~a expressions prepared~a\n" name (hash-ref o 'prepared 0) total
            (apply string-append (for/list ([(k v) (in-hash o)] #:unless (eq? k 'prepared)) (format "; ~a ~a" k v))))
    (check-equal? total (car expected) name)
    (check-true (>= (hash-ref o 'prepared 0) (cadr expected)) (format "~a: prepared" name))
    ;; every expression finds an evaluator and, where it names one, a Library this engine reads
    (for ([k (in-list '(no-language not-installed no-source no-library))])
      (check-equal? (hash-ref o k 0) 0 (format "~a: ~a" name k)))
    (for ([(k v) (in-hash o)] #:unless (eq? k 'prepared))
      (check-true (<= v (hash-ref (caddr expected) k 0)) (format "~a: ~a ~a" name k v)))))

;; ---- the guides' Libraries, translated whole ----------------------------------------------------
;; translated : name -> (list Libraries-with-CQL floor-that-translate)
(define translated
  (hash "hl7.fhir.uv.cql" '(9 9) "hl7.fhir.uv.cpg" '(20 20) "hl7.fhir.uv.sdc" '(1 1)
        "fhir.cdc.opioid-cds-r4" '(27 27) "smart.who.int.immunizations" '(279 279)
        "hl7.fhir.us.cqfmeasures" '(27 27)))

(for ([(name expected) (in-hash translated)])
  (define g (fetched name))
  (when g
    (define ps (guide-library-problems g))
    (define clean (count (lambda (p) (null? (cdr p))) ps))
    (printf "  ~a: ~a of ~a Libraries translate with no error\n" name clean (length ps))
    (check-equal? (length ps) (car expected) name)
    (check-true (>= clean (cadr expected)) (format "~a: ~a translate" name clean))))
