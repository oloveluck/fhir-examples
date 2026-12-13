#lang racket/base

;;; forms-validation.rkt — a QuestionnaireResponse held to its Questionnaire (fhir-validation) beside
;;; HL7's validator, case by case, over the guides' forms (forms.rkt: 41 published responses and
;;; one change to each, 814 cases; HL7's errors kept before this validator was asked). The fhir
;;; repository's docs/ecosystem-alignment-plan.md, phase F.
;;;
;;;   racket ecosystem/forms-validation.rkt [2] [guide …]     the counts, each difference shown
;;;                                                          (`2`: the second set of cases)
;;;
;;; The published responses are mostly NOT valid by HL7's validator (WHO's: 2 of 33), so a verdict
;;; of valid or invalid says little: nearly every changed copy is invalid whatever was changed.
;;; What is compared is WHICH rules each validator says a case breaks.
;;;
;;; A Kind is a rule of a form, named alike for both validators:
;;;   type      an answer's value is not of the item's type
;;;   option    an answer is none of the item's options, or not in its value set
;;;   repeats   more answers, or more items, than an item that does not repeat takes
;;;   unknown   an item the form does not have
;;;   place     an item in another place than the form has it
;;;   order     items out of the form's order
;;;   required  a required item with no answer
;;;   disabled  an answer to an item whose enableWhen does not hold
;;;   group     an answer given to a group; `both`: items beneath an item and its answer (qrs-1)
;;;   code      a code its code system does not have (said of any resource, not of the form)
;;;   other     an error that is none of these
;;; HL7's "Terminology Error: Unable to validate code … because the validator is running without
;;; terminology services" is no Kind: it says the validator could not decide (3,460 of its
;;; messages: every LOINC answer of SDC's forms).
;;;
;;; An Outcome is (outcome guide case there here class): the Kinds HL7's validator reports and this
;;; one, each in name order; class:
;;;   'same          the same Kinds
;;;   'raised-there  HL7's validator raised on the case and says nothing of it
;;;   'undecided-there   this validator says `option` beside HL7's Kinds, of a code HL7's validator
;;;                  says it could not validate (offline: a LOINC code against a value set the form
;;;                  CONTAINS, whose codes the form lists — which is all this validator reads)
;;;   'differs       anything else

(require racket/contract racket/list racket/string racket/match
         fhir/r4/schemas fhir/data-source
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/conformance/validate validate-issues issue-severity issue-msg issue-path issue-location)
         "guides.rkt" "forms.rkt")

(provide (struct-out outcome)
         (contract-out
          ;; guide-outcomes : guide-name -> (listof Outcome) | #f   #f: not fetched, or not labelled
          [guide-outcomes (-> string? (or/c #f (listof outcome?)))]
          [kinds-there (-> (listof string?) (listof symbol?))]
          [kind-here (-> string? symbol?)]))

(struct outcome (guide case there here class) #:transparent)

;; ---- HL7's messages as Kinds --------------------------------------------------------------------------------
;; kind-there : message -> Kind | #f   #f: the validator could not decide
(define (kind-there m)
  (cond
    [(regexp-match? #rx"Terminology Error: Unable to validate code" m) #f]
    [(regexp-match? #rx"is not in the options value set" m) 'option]
    [(regexp-match? #rx"^Answer value must be of the type|An error occurred checking the date|is a string, but answerConstraint" m) 'type]
    [(regexp-match? #rx"^Only one response (answer )?item with" m) 'repeats]
    [(regexp-match? #rx"^LinkId .* not found in questionnaire" m) 'unknown]
    [(regexp-match? #rx"is in the wrong place" m) 'place]
    [(regexp-match? #rx"items are out of order" m) 'order]
    [(regexp-match? #rx"^No response answer found for required item" m) 'required]
    [(regexp-match? #rx"^Item has answer, even though it is not enabled" m) 'disabled]
    [(regexp-match? #rx"should not have answers" m) 'group]
    [(regexp-match? #rx"qrs-1" m) 'both]
    [(regexp-match? #rx"^Unknown code .* in the CodeSystem" m) 'code]
    [else 'other]))
(define (kinds-there errors) (sorted (filter values (map kind-there errors))))

;; ---- this validator's messages as Kinds ------------------------------------------------------------------------
(define (kind-here m)
  (cond
    [(regexp-match? #rx"and the item is of type" m) 'type]
    [(regexp-match? #rx"none of the item's answer options|is not in the item's value set" m) 'option]
    [(regexp-match? #rx"does not repeat|its answers go in one" m) 'repeats]
    [(regexp-match? #rx"the questionnaire has no item with linkId" m) 'unknown]
    [(regexp-match? #rx"is not in this place of the questionnaire" m) 'place]
    [(regexp-match? #rx"comes before an item the questionnaire puts after it" m) 'order]
    [(regexp-match? #rx"is required and has no answer" m) 'required]
    [(regexp-match? #rx"enableWhen for it does not hold" m) 'disabled]
    [(regexp-match? #rx"is a group: it holds items, not an answer|is text to display" m) 'group]
    [(regexp-match? #rx"qrs-1" m) 'both]
    [(regexp-match? #rx"is not a code of|not a code in|Unknown code" m) 'code]
    [else 'other]))

(define (sorted kinds) (sort (remove-duplicates kinds) symbol<? ))

;; ---- asking this validator -----------------------------------------------------------------------------------
;; errors-here : jsexpr -> (listof string)   its error messages for a response, in the guide's
;; context (set by the caller)
(define (errors-here response)
  (for/list ([i (in-list (validate-issues response))] #:when (member (format "~a" (issue-severity i)) '("error" "fatal")))
    (issue-msg i)))

(define (guide-outcomes name)
  (define responses (guide-responses name))
  (define truth (form-truth name))
  (and responses truth
       (let ([g (guide-named name)])
         (parameterize ([current-sd-packages (map path->string (guide-packages g))]
                        [current-data-source (resources->data-source (map cdr (guide-resources g)))])
           (for*/list ([r (in-list responses)] [c (in-list (response-cases r))])
             (define verdict (hash-ref truth (car c)))
             (define here (sorted (map kind-here (errors-here (cdr c)))))
             (cond
               [(hash-has-key? verdict 'raised) (outcome name (car c) '(raised) here 'raised-there)]
               [else
                (define there (kinds-there (hash-ref verdict 'errors)))
                (define undecided? (ormap (lambda (m) (not (kind-there m))) (hash-ref verdict 'errors)))
                (outcome name (car c) there here
                         (cond [(equal? there here) 'same]
                               [(and undecided? (equal? (sorted (cons 'option there)) here)) 'undecided-there]
                               [else 'differs]))]))))))

(module+ main
  ;; forms-validation.rkt [2] [guide …]   `2`: the second set of cases
  (define args (vector->list (current-command-line-arguments)))
  (define second? (and (pair? args) (equal? (car args) "2")))
  (define asked (let ([names (if second? (cdr args) args)]) (if (null? names) form-guides names)))
  (current-form-set (if second? 2 1))
  (for ([name (in-list asked)])
    (define os (guide-outcomes name))
    (cond
      [(not os) (printf "~a: not fetched, or not labelled\n" name)]
      [else
       (define (n class) (count (lambda (o) (eq? (outcome-class o) class)) os))
       (define decided (filter (lambda (o) (not (eq? (outcome-class o) 'raised-there))) os))
       (printf "~a: ~a cases; the same rules ~a, differing ~a; a code HL7's validator could not decide ~a; it raised on ~a\n"
               name (length os) (n 'same) (n 'differs) (n 'undecided-there) (n 'raised-there))
       (printf "  the same verdict (errors or none): ~a of ~a\n"
               (count (lambda (o) (eq? (null? (outcome-there o)) (null? (outcome-here o)))) decided) (length decided))
       ;; the differences by what each side says
       (define by (make-hash))
       (for ([o (in-list os)] #:when (eq? (outcome-class o) 'differs))
         (hash-update! by (cons (outcome-there o) (outcome-here o)) (lambda (l) (cons (outcome-case o) l)) '()))
       (for ([p (in-list (sort (hash->list by) > #:key (lambda (p) (length (cdr p)))))])
         (printf "  ~a  there ~a  here ~a   e.g. ~a\n" (length (cdr p)) (car (car p)) (cdr (car p)) (last (cdr p))))])))

(module+ test
  (require rackunit)
  (check-equal? (kinds-there (list "Answer value must be of the type date not string"
                                   "An error occurred checking the date: Invalid date/time format: \"x\""
                                   "The code 'a' in the system 'b' is not in the options value set (V) specified by the questionnaire. Terminology Error: Unable to validate code 'a' in system 'b' because the validator is running without terminology services"))
                '(type))
  (check-equal? (kinds-there (list "LinkId 'x' not found in questionnaire" "Only one response answer item with this linkId allowed"
                                   "Structural Error: items are out of order" "No response answer found for required item 'a'"))
                '(order repeats required unknown))
  (check-equal? (kind-here "the answer to 'a' is a valueString, and the item is of type date (valueDate)") 'type)
  (check-equal? (kind-here "item 'a' is required and has no answer") 'required)
  (check-equal? (kind-here "something else entirely") 'other))
