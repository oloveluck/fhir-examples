#lang racket/base

;;; forms-populate.rkt — `Questionnaire/$populate` (the fhir repository's fhir/questionnaire/populate)
;;; over published forms, beside the reference engine. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase F.
;;;
;;;   racket ecosystem/forms-populate.rkt ask     ask the reference engine every question and keep
;;;                                               its answers (truth/forms-populate.jsonl.gz)
;;;   racket ecosystem/forms-populate.rkt         this toolkit's answers beside the kept ones
;;;
;;; A Question is (question guide form): one Questionnaire of a guide, populated for the patient of
;;; forms-data/population.json (`Patient/ann`, with the launch contexts `patient` and `user` given)
;;; over that Bundle's data. No guide publishes what a populated form should hold, so the data is
;;; written here: a patient with two names, two addresses and identifiers, related persons (one of
;;; another patient), observations chosen to turn the observation-based rules (an older value, a
;;; later preliminary one, one with a focus, one of another patient, one in another unit),
;;; a condition, medication requests and an immunization.
;;;
;;; The reference engine (cqf-fhir-cr 4.17.0) is a WEAK reference for forms, and is used as one
;;; (reference/README.md, note 4): it compiles FHIRPath as CQL and never runs a query. An answer it
;;; gives is evidence; one it lacks is not. So a population is read answer by answer:
;;;
;;; An Answered is (answered path value): a question's answer in a response — `path` the items
;;;   from the top, each (cons linkId n), n the index of its repetition among the items of that
;;;   linkId beside it; `value` the answer's value[x] as (cons key json). `path-text` writes a
;;;   path ("grp.0 > meds.1 > med-name.0"), `path-links` is its linkIds.
;;;
;;; A Finding is (finding question path class cause here there)
;;;   class : 'same             both give the answer
;;;         | 'here-only        this toolkit answers, the reference does not
;;;         | 'there-only       the reference answers, this toolkit does not
;;;         | 'differs          both answer the item, otherwise
;;;   cause : for 'here-only, the mechanism that answered here, read from the form (`mechanism-of`):
;;;           'initial-expression 'population-context 'observation 'calculated 'initial;
;;;           for 'there-only and 'differs, a name from `named` (a difference read and decided) or
;;;           #f — and a finding with no cause fails the test.
;;;
;;; Beside the reference: the guide's own example of StructureMap-based population
;;; (`map-outcome`: its map over its published Bundle of query results, against the response it
;;; publishes), and `Questionnaire/$populate` asked as an operation over a store.

(require racket/contract racket/date racket/file racket/format racket/list racket/match racket/port racket/runtime-path racket/string
         json file/gzip file/gunzip
         fhir/r4/schemas fhir/data-source fhir/operation fhir/spec-package
         fhir/questionnaire/operations fml/operations
         fhir/kernel/extension-definition fhir/questionnaire/sdc/extensions
         fhir/store/fhir-sqlite fhir/store/fhir-engine fhir/store/ig-params fhir/store/data-source
         "guides.rkt" "forms.rkt" "reference.rkt")

(provide (struct-out question) (struct-out answered) (struct-out finding)
         (contract-out
          [questions (-> (listof question?))]
          [population-data (-> (listof hash?))]
          [kept-truth (-> (or/c #f (hash/c question? any/c)))]
          [answers-of (-> hash? (listof answered?))]
          [path-links (-> list? (listof string?))]
          [path-text (-> list? string?)]
          ;; populated : -> (hash Question -> (cons response issues))   this toolkit's answers
          [populated (-> (hash/c question? pair?))]
          ;; findings : -> (listof Finding) | #f   #f when the reference's answers are not kept
          [findings (-> (or/c #f (listof finding?)))]
          ;; map-outcome : -> (list same here-only there-only differs) | #f   the guide's own
          ;; example of map-based population, answer by answer; #f when SDC is not fetched
          [map-outcome (-> (or/c #f (list/c list? list? list? list?)))]
          [map-through-operation (-> (or/c #f (list/c list? list? list?)))]))

(struct question (guide form) #:transparent)
(struct answered (path value) #:transparent)
(struct finding (question path class cause here there) #:transparent)

(define-runtime-path truth-file "truth/forms-populate.jsonl.gz")
(define-runtime-path data-file "forms-data/population.json")

(define subject "Patient/ann")
(define user "Practitioner/drew")

;; population-data : -> (listof resource)
(define (population-data)
  (for/list ([e (in-list (hash-ref (call-with-input-file data-file read-json) 'entry))]) (hash-ref e 'resource)))

;; questions : -> (listof Question)   every Questionnaire of the form guides that are fetched
(define (questions)
  (for*/list ([name (in-list form-guides)] [q (in-list (guide-forms name))])
    (question name (hash-ref q 'id))))

;; form-of : Question -> Questionnaire
(define (form-of q)
  (findf (lambda (f) (equal? (hash-ref f 'id) (question-form q))) (guide-forms (question-guide q))))

;; ---- answers, flattened ---------------------------------------------------------------------------
;; answers-of : QuestionnaireResponse -> (listof Answered)   in document order
(define (answers-of response)
  (define (value-of a) (for/first ([(k v) (in-hash a)] #:when (regexp-match? #rx"^value" (symbol->string k))) (cons k v)))
  (define (items-at items prefix)
    (define seen (make-hash))
    (append*
     (for/list ([i (in-list (if (list? items) items '()))] #:when (hash? i))
       (define id (hash-ref i 'linkId "?"))
       (define n (hash-ref seen id 0))
       (hash-set! seen id (add1 n))
       (define here (append prefix (list (cons id n))))
       (append
        (append*
         (for/list ([a (in-list (let ([as (hash-ref i 'answer '())]) (if (list? as) as '())))] #:when (hash? a))
           (append (let ([v (value-of a)]) (if v (list (answered here v)) '()))
                   (items-at (hash-ref a 'item '()) here))))
        (items-at (hash-ref i 'item '()) here)))))
  (items-at (hash-ref response 'item '()) '()))

;; path-links : path -> (listof linkId) ; path-text : path -> String
(define (path-links path) (map car path))
(define (path-text path) (string-join (for/list ([step (in-list path)]) (format "~a.~a" (car step) (cdr step))) " > "))

;; ---- the reference's answers ----------------------------------------------------------------------
;; context-parameters : -> Parameters   the launch contexts, as the operation's `context` entries
(define (context-parameters)
  (hasheq 'resourceType "Parameters"
          'parameter
          (for/list ([nc (in-list (list (cons "patient" subject) (cons "user" user)))])
            (hasheq 'name "context"
                    'part (list (hasheq 'name "name" 'valueString (car nc))
                                (hasheq 'name "content" 'valueReference (hasheq 'reference (cdr nc))))))))

(define (ask!)
  (define qs (questions))
  (define answers
    (ask-reference
     (for/list ([q (in-list qs)])
       (hasheq 'op "questionnaire-populate" 'reuse #t
               'repository (list (path->string (guide-file (guide-named (question-guide q)))))
               'questionnaire (form-of q) 'subject subject
               'context (context-parameters) 'dataBundle (path->string data-file)))))
  (define text
    (with-output-to-string
      (lambda ()
        (write-json (hasheq 'engine "org.opencds.cqf.fhir:cqf-fhir-cr 4.17.0" 'questions (length qs)
                            'subject subject 'data "forms-data/population.json"))
        (newline)
        (for ([q (in-list qs)] [a (in-list answers)])
          (write-json (hasheq 'guide (question-guide q) 'form (question-form q) 'answer (hash-remove a 'id)))
          (newline)))))
  (call-with-output-file truth-file #:exists 'truncate
    (lambda (out) (gzip-through-ports (open-input-string text) out "forms-populate.jsonl" 0)))
  (printf "~a questions asked, kept in ~a (~a bytes)\n" (length qs) truth-file (file-size truth-file)))

;; kept-truth : -> (hash Question -> answer) | #f
(define (kept-truth)
  (and (file-exists? truth-file)
       (let* ([text (with-output-to-string
                      (lambda () (call-with-input-file truth-file (lambda (in) (gunzip-through-ports in (current-output-port))))))]
              [lines (map string->jsexpr (filter (lambda (l) (not (string=? l ""))) (string-split text "\n")))])
         (for/hash ([l (in-list (cdr lines))])
           (values (question (hash-ref l 'guide) (hash-ref l 'form)) (hash-ref l 'answer))))))

;; ---- this toolkit's answers -------------------------------------------------------------------------
;; A server that holds the patient's data and the guide's definitions (its forms, maps, code
;; systems, value sets and libraries), asked `Questionnaire/$populate` for each form.
(define definition-types '("Questionnaire" "StructureMap" "CodeSystem" "ValueSet" "Library" "ConceptMap"))

;; call-with-guide-store : guide-name (DataSource -> A) -> A
(define (call-with-guide-store name proc)
  (define dir (make-temporary-file "forms-populate-~a" 'directory))
  (dynamic-wind
   void
   (lambda ()
     (define store (open-fhir-store (build-path dir "store.db")))
     (define catalog (search-params-from-package (spec-package-path "hl7.fhir.r4.core.tgz")))
     (for ([r (in-list (population-data))]) (fhir-update! store r #:search-params catalog))
     (for ([r (in-list (map cdr (guide-resources (guide-named name))))]
           #:when (and (member (hash-ref r 'resourceType #f) definition-types) (string? (hash-ref r 'id #f))))
       (fhir-update! store r #:search-params catalog))
     (proc (store->data-source store #:search-params catalog)))
   (lambda () (delete-directory/files dir #:must-exist? #f))))

(define (populated)
  (for*/hash ([name (in-list (remove-duplicates (map question-guide (questions))))]
              [qa (in-list
                   (call-with-guide-store
                    name
                    (lambda (source)
                      (parameterize ([current-data-source source])
                        (for/list ([q (in-list (questions))] #:when (equal? (question-guide q) name))
                          (define out
                            (apply-operation/outcome "Questionnaire/$populate" (form-of q)
                                                     #:subject (hasheq 'reference subject)
                                                     #:context (hash-ref (context-parameters) 'parameter)))
                          (define (part name)
                            (for/first ([p (in-list (hash-ref out 'parameter '()))] #:when (equal? (hash-ref p 'name #f) name))
                              (hash-ref p 'resource)))
                          (cons q (if (equal? (hash-ref out 'resourceType #f) "Parameters")
                                      (cons (part "response")
                                            (let ([i (part "issues")])
                                              (if i (map (lambda (x) (hash-ref x 'diagnostics "")) (hash-ref i 'issue '())) '())))
                                      (cons (hasheq) (list (format "REFUSED: ~a" (hash-ref (car (hash-ref out 'issue)) 'diagnostics "?")))))))))))])
    (values (car qa) (cdr qa))))

;; ---- reading a difference --------------------------------------------------------------------------
;; mechanism-of : Questionnaire path -> Symbol | #f   which of the guide's mechanisms answers the
;; item the path ends at, read off the form: its own extensions, else those above it
(define (mechanism-of form path)
  (define links (path-links path))
  (define (has? j def) (pair? (extensions-of j def)))
  (let walk ([items (hash-ref form 'item '())] [links links]
             [period? (has? form ext:sdc-questionnaire-observationLinkPeriod)] [context? #f])
    (define item (and (pair? links) (findf (lambda (i) (equal? (hash-ref i 'linkId #f) (car links))) (if (list? items) items '()))))
    (cond
      [(not item) #f]
      [(pair? (cdr links))
       (walk (hash-ref item 'item '()) (cdr links)
             (or period? (has? item ext:sdc-questionnaire-observationLinkPeriod))
             (or context? (has? item ext:sdc-questionnaire-itemPopulationContext)))]
      [(has? item ext:sdc-questionnaire-calculatedExpression) 'calculated]
      [(and (has? item ext:sdc-questionnaire-initialExpression) context?) 'population-context]
      [(has? item ext:sdc-questionnaire-initialExpression) 'initial-expression]
      [(and (pair? (hash-ref item 'code '())) (or period? (has? item ext:sdc-questionnaire-observationLinkPeriod))) 'observation]
      [(pair? (hash-ref item 'initial '())) 'initial]
      [else #f])))

;; named : the differences read and decided, by form: (form class) -> cause
;;   'map-precedence   the form names a StructureMap, and "StructureMap-based population takes
;;                     precedence over all other mechanisms. If a StructureMap is present, any
;;                     observation-based or expression-based population expectations are ignored
;;                     entirely" (the guide). The reference engine ignores the map and answers two
;;                     items by their expressions. (The form's own queries are not FHIRPath as
;;                     published — `{{%37patient.id}}` —, so the map is given empty results.)
(define named
  (hash '("questionnaire-sdc-test-fhirpath-prepop-source-query" there-only) 'map-precedence))

;; on-the-day : (listof Answered) String -> (listof Answered)   a date answered that is the day the
;; form was populated (`today()`) is read as that day, whichever it was: the reference's answers
;; were asked on another day than this toolkit's (its response's `authored` says which)
(define (on-the-day as day)
  (for/list ([a (in-list as)])
    (if (equal? (answered-value a) (cons 'valueDate day))
        (answered (answered-path a) (cons 'valueDate 'the-day-populated))
        a)))
;; day-of : String -> String   the date part of a dateTime
(define (day-of s) (if (>= (string-length s) 10) (substring s 0 10) s))

(define (findings)
  (define today (let ([d (seconds->date (current-seconds))])
                  (format "~a-~a-~a" (date-year d) (~r (date-month d) #:min-width 2 #:pad-string "0")
                          (~r (date-day d) #:min-width 2 #:pad-string "0"))))
  (define truth (kept-truth))
  (and truth
       (let ([ours (populated)])
         (append*
          (for/list ([q (in-list (questions))])
            (define form (form-of q))
            (define here (on-the-day (answers-of (car (hash-ref ours q))) today))
            (define there (let ([a (hash-ref truth q (hasheq))])
                            (if (hash? (hash-ref a 'ok #f))
                                (on-the-day (answers-of (hash-ref a 'ok)) (day-of (hash-ref (hash-ref a 'ok) 'authored "")))
                                '())))
            (define (values-at as path) (for/list ([a (in-list as)] #:when (equal? (answered-path a) path)) (answered-value a)))
            (for/list ([path (in-list (remove-duplicates (map answered-path (append here there))))])
              (define h (values-at here path))
              (define t (values-at there path))
              (define class (cond [(equal? h t) 'same] [(null? t) 'here-only] [(null? h) 'there-only] [else 'differs]))
              (finding q path class
                       (case class
                         [(same) #f]
                         [(here-only) (mechanism-of form path)]
                         [else (hash-ref named (list (question-form q) class) #f)])
                       h t)))))))

;; ---- the guide's own example of map-based population -----------------------------------------------
(define (map-outcome)
  (define sdc (guide-named "hl7.fhir.uv.sdc"))
  (and (guide-file sdc)
       (let* ([rs (map cdr (guide-resources sdc))]
              [resource (lambda (type id) (findf (lambda (r) (and (equal? (hash-ref r 'resourceType #f) type) (equal? (hash-ref r 'id #f) id))) rs))]
              [out (parameterize ([current-data-source (resources->data-source rs)])
                     (apply-operation "StructureMap/$transform" (resource "Bundle" "map-population-example")
                                      #:source (hash-ref (resource "StructureMap" "QuestionnairePopulationTransform") 'url)))]
              [here (answers-of out)]
              [there (answers-of (resource "QuestionnaireResponse" "map-populate-out"))]
              [paths (remove-duplicates (map answered-path (append here there)))]
              [at (lambda (as path) (for/list ([a (in-list as)] #:when (equal? (answered-path a) path)) (answered-value a)))])
         (for/fold ([same '()] [here-only '()] [there-only '()] [differs '()] #:result (map reverse (list same here-only there-only differs)))
                   ([path (in-list paths)])
           (define h (at here path))
           (define t (at there path))
           (cond [(equal? h t) (values (cons path same) here-only there-only differs)]
                 [(null? t) (values same (cons path here-only) there-only differs)]
                 [(null? h) (values same here-only (cons path there-only) differs)]
                 [else (values same here-only there-only (cons path differs))])))))

;; map-through-operation : -> (list direct through issues) | #f   the same example end to end: the
;; resources of the published Bundle of query results in a store, the form — its queries with
;; `%patient` where the published text has `%37patient` — asked `Questionnaire/$populate`; the
;; answers the map gives over the published Bundle directly, the answers the operation gives, and
;; its issues. Answers as sorted (path . value) pairs: a search's order is the server's.
(define (map-through-operation)
  (define sdc (guide-named "hl7.fhir.uv.sdc"))
  (and (guide-file sdc)
       (let* ([rs (map cdr (guide-resources sdc))]
              [resource (lambda (type id) (findf (lambda (r) (and (equal? (hash-ref r 'resourceType #f) type) (equal? (hash-ref r 'id #f) id))) rs))]
              [published (resource "Bundle" "map-population-example")]
              [held (for*/list ([e (in-list (hash-ref published 'entry))]
                                [inner (in-list (hash-ref (hash-ref e 'resource) 'entry '()))])
                      (hash-ref inner 'resource))]
              [patient (findf (lambda (r) (equal? (hash-ref r 'resourceType) "Patient")) held)]
              [form (let ([f (resource "Questionnaire" "questionnaire-sdc-test-fhirpath-prepop-source-query")])
                      (string->jsexpr (string-replace (jsexpr->string f) "%37patient" "%patient")))]
              [pairs (lambda (response) (sort (for/list ([a (in-list (answers-of response))]) (format "~a ~s" (string-join (path-links (answered-path a)) " > ") (answered-value a))) string<?))]
              [direct (parameterize ([current-data-source (resources->data-source rs)])
                        (apply-operation "StructureMap/$transform" published
                                         #:source (hash-ref (resource "StructureMap" "QuestionnairePopulationTransform") 'url)))]
              [dir (make-temporary-file "forms-map-~a" 'directory)])
         (dynamic-wind
          void
          (lambda ()
            (define store (open-fhir-store (build-path dir "store.db")))
            (define catalog (search-params-from-package (spec-package-path "hl7.fhir.r4.core.tgz")))
            (for ([r (in-list (append held (filter (lambda (r) (equal? (hash-ref r 'resourceType #f) "StructureMap")) rs)))])
              (fhir-update! store r #:search-params catalog))
            (define out
              (parameterize ([current-data-source (store->data-source store #:search-params catalog)])
                (apply-operation "Questionnaire/$populate" form
                                 #:subject (hasheq 'reference (format "Patient/~a" (hash-ref patient 'id)))
                                 #:context (hasheq 'name "context"
                                                   'part (list (hasheq 'name "name" 'valueString "patient")
                                                               (hasheq 'name "content" 'resource patient))))))
            (define (part name) (for/first ([p (in-list (hash-ref out 'parameter))] #:when (equal? (hash-ref p 'name) name)) (hash-ref p 'resource)))
            (list (pairs direct) (pairs (part "response"))
                  (let ([i (part "issues")]) (if i (map (lambda (x) (hash-ref x 'diagnostics "")) (hash-ref i 'issue)) '()))))
          (lambda () (delete-directory/files dir #:must-exist? #f))))))

(module+ main
  (match (current-command-line-arguments)
    [(vector "ask") (ask!)]
    [_
     (define fs (findings))
     (define ours (populated))
     (define (tally key) (sort (hash->list (for/fold ([h (hash)]) ([f (in-list fs)]) (hash-update h (key f) add1 0)))
                               string<? #:key (lambda (p) (format "~a" (car p)))))
     (printf "~a forms populated; ~a answers here, ~a by the reference engine\n" (length (questions))
             (for/sum ([(q r) (in-hash ours)]) (length (answers-of (car r))))
             (count (lambda (f) (pair? (finding-there f))) fs))
     (for ([p (in-list (tally finding-class))]) (printf "  ~a ~a\n" (car p) (cdr p)))
     (printf "the answers only here, by the mechanism that gave them:\n")
     (for ([p (in-list (tally (lambda (f) (and (eq? (finding-class f) 'here-only) (finding-cause f)))))] #:when (car p))
       (printf "  ~a ~a\n" (car p) (cdr p)))
     (for ([f (in-list fs)] #:when (memq (finding-class f) '(there-only differs)))
       (printf "  ~a ~a ~a: ~a here ~s there ~s\n" (finding-class f) (question-form (finding-question f)) (path-text (finding-path f))
               (or (finding-cause f) "NO CAUSE") (finding-here f) (finding-there f)))
     (when (member "-v" (vector->list (current-command-line-arguments)))
       (for ([q (in-list (questions))] #:when (pair? (cdr (hash-ref ours q))))
         (printf "~a:\n" (question-form q))
         (for ([i (in-list (cdr (hash-ref ours q)))]) (printf "    issue: ~a\n" (substring i 0 (min 160 (string-length i)))))))
     (define m (map-outcome))
     (when m
       (printf "the guide's example of map-based population: ~a answers the same, ~a only here, ~a only published, ~a otherwise\n"
               (length (car m)) (length (cadr m)) (length (caddr m)) (length (cadddr m)))
       (define t (map-through-operation))
       (printf "the same through $populate over a store: ~a answers, ~a the map's own over the published results~a\n"
               (length (cadr t)) (if (equal? (car t) (cadr t)) "all" "NOT all")
               (if (null? (caddr t)) "" (format "; issues: ~a" (caddr t)))))]))

(module+ test
  (require rackunit)
  (check-equal?
   (answers-of (hasheq 'item (list (hasheq 'linkId "g" 'item (list (hasheq 'linkId "a" 'answer (list (hasheq 'valueString "x")))))
                                   (hasheq 'linkId "g" 'item (list (hasheq 'linkId "a" 'answer (list (hasheq 'valueInteger 1 'item (list (hasheq 'linkId "b" 'answer (list (hasheq 'valueBoolean #f))))))))))))
   (list (answered '(("g" . 0) ("a" . 0)) '(valueString . "x")) (answered '(("g" . 1) ("a" . 0)) '(valueInteger . 1))
         (answered '(("g" . 1) ("a" . 0) ("b" . 0)) '(valueBoolean . #f))))
  (check-equal? (path-text '(("g" . 1) ("/a" . 0))) "g.1 > /a.0")
  (check-equal? (length (population-data)) 22))
