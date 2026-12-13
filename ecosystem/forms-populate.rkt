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
;;; An Answered is (answered path value): a question's answer in a response — `path` the linkIds
;;;   from the top, each with the index of its repetition among the items of that linkId
;;;   ("grp.0/meds.1/med-name.0"), `value` the answer's value[x] as (cons key json).
;;;
;;; A Finding is (finding question path class here there)
;;;   class : 'same             both engines give the answer
;;;         | 'here-only        this toolkit answers, the reference does not
;;;         | 'there-only       the reference answers, this toolkit does not
;;;         | 'differs          both answer the item, otherwise
;;;   and each 'here-only / 'there-only / 'differs has a CAUSE read from the form (`cause-of`).

(require racket/contract racket/list racket/match racket/port racket/runtime-path racket/string
         json file/gzip file/gunzip
         "guides.rkt" "forms.rkt" "reference.rkt")

(provide (struct-out question) (struct-out answered)
         (contract-out
          [questions (-> (listof question?))]
          [population-data (-> (listof hash?))]
          [kept-truth (-> (or/c #f (hash/c question? any/c)))]
          [answers-of (-> hash? (listof answered?))]))

(struct question (guide form) #:transparent)
(struct answered (path value) #:transparent)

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
       (define here (string-append prefix (if (string=? prefix "") "" "/") (format "~a.~a" id n)))
       (append
        (append*
         (for/list ([a (in-list (let ([as (hash-ref i 'answer '())]) (if (list? as) as '())))] #:when (hash? a))
           (append (let ([v (value-of a)]) (if v (list (answered here v)) '()))
                   (items-at (hash-ref a 'item '()) here))))
        (items-at (hash-ref i 'item '()) here)))))
  (items-at (hash-ref response 'item '()) ""))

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

(module+ main
  (match (current-command-line-arguments)
    [(vector "ask") (ask!)]
    [_ (define truth (kept-truth))
       (for ([(q a) (in-hash truth)])
         (define r (hash-ref a 'ok #f))
         (printf "~a ~a: ~a\n" (question-guide q) (question-form q)
                 (cond [(not r) (format "ERROR ~a" (hash-ref (hash-ref a 'error (hasheq)) 'message "?"))]
                       [else (format "~a answers" (length (answers-of r)))])))]))

(module+ test
  (require rackunit)
  (check-equal?
   (answers-of (hasheq 'item (list (hasheq 'linkId "g" 'item (list (hasheq 'linkId "a" 'answer (list (hasheq 'valueString "x")))))
                                   (hasheq 'linkId "g" 'item (list (hasheq 'linkId "a" 'answer (list (hasheq 'valueInteger 1 'item (list (hasheq 'linkId "b" 'answer (list (hasheq 'valueBoolean #f))))))))))))
   (list (answered "g.0/a.0" '(valueString . "x")) (answered "g.1/a.0" '(valueInteger . 1)) (answered "g.1/a.0/b.0" '(valueBoolean . #f))))
  (check-equal? (length (population-data)) 22))
