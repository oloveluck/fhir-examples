#lang racket/base

;;; served-test.rkt — four published guides served whole (served.rkt; the fhir repository's
;;; ecosystem plan, phase I). For each guide that is fetched:
;;;   - how many of its resources are stored, and why the others did not validate (a definition
;;;     of the guide is stored as published; the causes were each asked of HL7's validator, which
;;;     refuses the same resources — see the fhir repository's notes);
;;;   - how many calls of each kind answer 200 through the server's HTTP layer, every other
;;;     answer under a cause;
;;;   - THE LAW: each answer is, fact for fact, what the operation answers in this process over
;;;     the guide's resources in memory. One call differs, named: a form whose population runs a
;;;     query (the store searches; the in-memory reference cannot, and says so in other words).
;;; A guide that is not fetched is skipped with a note (racket ecosystem/guides.rkt fetches them).

(module+ test
  (require rackunit racket/list racket/string "served.rkt")

  ;; expected : guide -> stored, listed, and per kind (answered asked law)
  (define expected
    (list
     (list "smart.who.int.immunizations" 748 47
           '((populate 20 20 ((same . 20)))
             (extract 31 33 ((same . 31) (both-refuse . 2)))
             (plan 276 276 ((same . 276)))
             (activity 6 6 ((same . 6)))
             (measure 41 41 ((same . 41)))
             (evaluate 279 279 ((same . 279)))))
     (list "fhir.cdc.opioid-cds-r4" 131 1
           '((populate 0 0 ()) (extract 0 0 ())
             (plan 13 13 ((same . 13)))
             (activity 4 4 ((same . 4)))
             (measure 0 0 ())
             (evaluate 27 28 ((same . 27) (both-refuse . 1)))))
     (list "hl7.fhir.uv.cpg" 572 2
           '((populate 10 10 ((same . 10)))
             (extract 3 3 ((same . 3)))
             (plan 76 76 ((same . 76)))
             (activity 100 100 ((same . 100)))
             (measure 4 4 ((same . 4)))
             (evaluate 20 21 ((same . 20) (both-refuse . 1)))))
     (list "hl7.fhir.uv.sdc" 201 0
           '((populate 38 38 ((same . 37) (differs . 1)))
             (extract 5 8 ((same . 5) (both-refuse . 3)))
             (plan 0 0 ()) (activity 0 0 ()) (measure 0 0 ())
             (evaluate 1 1 ((same . 1)))))))

  ;; refusals : guide -> the causes its calls may be refused for, each a pattern of `cause`
  (define refusals
    (hash "smart.who.int.immunizations" '(#rx"^422 the form's map .*QRToBundle")           ; WHO's map: a Quantity into a number
          "fhir.cdc.opioid-cds-r4" '(#rx"^400 .evaluate: Library .*FHIR-ModelInfo holds neit") ; a ModelInfo: no logic
          "hl7.fhir.uv.cpg" '(#rx"^400 .evaluate: Library .*asset-collectio")                ; an asset collection: no logic
          "hl7.fhir.uv.sdc" '(#rx"^404 .extract: the Questionnaire ")))                       ; a form the guide does not publish

  (for ([e (in-list expected)])
    (define name (car e))
    (define s (serve-guide name))
    (cond
      [(not s) (printf "served-test: ~a is not fetched: skipped\n" name)]
      [else
       (test-case (format "~a: stored" name)
         (check-equal? (served-loaded s) (cadr e))
         (check-equal? (length (served-listed s)) (caddr e))
         ;; what did not validate and is stored all the same is a definition of the guide; an
         ;; example that is no definition is refused (CPG's two RequestGroups)
         (for ([l (in-list (served-listed s))])
           (check-true (or (regexp-match? #rx"^stored as published: " (cdr l))
                           (regexp-match? #rx"^RequestGroup-" (car l)))
                       (car l))))
       (for ([k (in-list (cadddr e))])
         (define kind (car k))
         (define cs (calls s kind))
         (test-case (format "~a: ~a" name kind)
           (check-equal? (list (count (lambda (c) (= (call-status c) 200)) cs) (length cs)) (list (cadr k) (caddr k)))
           (check-equal? (law s cs) (cadddr k))
           ;; every refusal is one this guide is known for
           (for ([c (in-list cs)] #:unless (= (call-status c) 200))
             (check-true (for/or ([rx (in-list (hash-ref refusals name '()))]) (regexp-match? rx (cause c)))
                         (format "~a: ~a" (call-what c) (cause c))))
           ;; the one difference: a query's refusal, worded by who was asked
           (for ([c (in-list cs)])
             (define v (verdict s c))
             (when (and (pair? v) (eq? (car v) 'differs))
               (check-equal? (list name kind (car (string-split (call-what c)))) (list "hl7.fhir.uv.sdc" 'populate "demographics"))
               (check-true (andmap (lambda (l) (regexp-match? #rx"RelatedPerson[?]patient=[{][{]%patient.id[}][}]" l))
                                   (differences (call-answer c) (in-process s c))))))))
       (close-served! s)])))
