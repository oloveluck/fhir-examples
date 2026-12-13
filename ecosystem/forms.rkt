#lang racket/base

;;; forms.rkt — the published guides' forms as material (the fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase F): each Questionnaire a guide holds, the
;;; QuestionnaireResponses the guide publishes for it, and copies of each response with ONE change.
;;; Whether a case is a valid response to its form is a third party's to say: HL7's validator
;;; (validator_cli), asked once and its verdicts kept (truth/forms/<guide>.json).
;;;
;;;   racket ecosystem/forms.rkt                  what there is: forms, responses and cases a guide
;;;   racket ecosystem/forms.rkt write DIR        every case as a file, DIR/<guide>/<case>.json
;;;   racket ecosystem/forms.rkt label DIR JAR    HL7's validator over them; its verdicts kept
;;;   … write DIR 2, … label DIR JAR 2            the same for the second set (current-form-set)
;;;
;;; A Response is (response guide id questionnaire json): a published QuestionnaireResponse whose
;;;   Questionnaire (by the canonical it names, a `|version` left out) is in the same guide.
;;; A Case is (cons name jsexpr): the response as published, named by its id, or changed, named
;;;   "<id>~<kind>-<n>".
;;; A Change is (list kind path jsexpr): what was changed, where (keys and indexes into the
;;;   response), and the changed response. The kinds, each one edit a form's rules may turn on:
;;;     remove    an item that holds an answer, taken out          (is it required?)
;;;     twice     an item's first answer said twice                (does it repeat?)
;;;     type      an answer's value given as another type          (the item's type)
;;;     code      a coded answer's code replaced by one nothing lists   (options, value sets)
;;;     unknown   an item the form does not have, put after an item
;;;     group     an answer given to an item that holds items and no answer
;;;     moved     an item that holds an answer put at the end of the response's top level, or,
;;;               when it is there already, inside the first item that holds items
;;;   Which of them make the response invalid is not decided here.
;;; A Verdict is (hasheq 'valid boolean 'errors (listof string)): HL7's validator's answer for a
;;;   case, its error messages as it wrote them — or (hasheq 'raised message): the validator
;;;   raised on the case and said nothing of it (no verdict).

(require racket/contract racket/list racket/string racket/match racket/file racket/system racket/port racket/runtime-path
         json "guides.rkt")

(provide (struct-out response)
         (contract-out
          [form-guides (listof string?)]
          ;; guide-forms : guide-name -> (listof Questionnaire) | #f   #f: the guide is not fetched
          [guide-forms (-> string? (or/c #f (listof hash?)))]
          [guide-responses (-> string? (or/c #f (listof response?)))]
          [response-cases (-> response? (listof (cons/c string? hash?)))]
          [response-changes (-> response? (listof list?))]
          ;; case-change : Response case-name -> (cons kind path) | #f   #f for the published one
          [case-change (-> response? string? (or/c #f pair?))]
          ;; form-truth : guide-name -> (hash case-name -> Verdict) | #f   #f: not labelled
          [form-truth (-> string? (or/c #f hash?))]
          [current-form-set (parameter/c (or/c 1 2))]))

(struct response (guide id questionnaire json) #:transparent)

(define form-guides '("hl7.fhir.uv.sdc" "smart.who.int.immunizations" "hl7.fhir.uv.cpg"))
(define-runtime-path first-truth "truth/forms")
(define-runtime-path second-truth "truth/forms-2")
;; current-form-set : 1 | 2   which draw of changes the cases are. The first set is each response
;; as published and one draw of changes; the second another draw, of changes the first did not
;; take, and no published response — made after this toolkit's validator had been read against the
;; first, to measure it on cases nobody had read.
(define current-form-set (make-parameter 1))
(define (truth-directory) (if (= (current-form-set) 1) first-truth second-truth))

;; ---- the material ------------------------------------------------------------------------------------------
(define (resources-of name)
  (define g (guide-named name))
  (and (guide-file g) (map cdr (guide-resources g))))
(define (of-type resources type) (filter (lambda (r) (equal? (hash-ref r 'resourceType #f) type)) resources))
(define (by-id rs) (sort rs string<? #:key (lambda (r) (hash-ref r 'id ""))))
(define (unversioned canonical) (car (string-split canonical "|")))

(define (guide-forms name)
  (define rs (resources-of name))
  (and rs (by-id (of-type rs "Questionnaire"))))

(define (guide-responses name)
  (define rs (resources-of name))
  (and rs
       (let ([forms (of-type rs "Questionnaire")])
         (for*/list ([r (in-list (by-id (of-type rs "QuestionnaireResponse")))]
                     [canonical (in-value (hash-ref r 'questionnaire #f))]
                     #:when (string? canonical)
                     [q (in-value (findf (lambda (q) (equal? (hash-ref q 'url #f) (unversioned canonical))) forms))]
                     #:when q)
           (response name (hash-ref r 'id) q r)))))

;; ---- reading and changing a response -------------------------------------------------------------------------
;; A Path is (listof (or symbol index)).
(define (at j path)
  (match path ['() j] [(cons (? symbol? k) rest) (at (hash-ref j k) rest)] [(cons (? number? i) rest) (at (list-ref j i) rest)]))
;; changed : jsexpr Path (jsexpr -> jsexpr) -> jsexpr
(define (changed j path f)
  (match path
    ['() (f j)]
    [(cons (? symbol? k) rest) (hash-set j k (changed (hash-ref j k) rest f))]
    [(cons (? number? i) rest) (for/list ([x (in-list j)] [n (in-naturals)]) (if (= n i) (changed x rest f) x))]))
(define (without l i) (append (take l i) (drop l (add1 i))))
(define (parent path) (reverse (cdr (reverse path))))
(define (last-step path) (last path))
;; item-removed : jsexpr Path -> jsexpr   the response without the item at the path; a holder left
;; with no item has no `item` element (an empty list is no FHIR JSON, whatever the form says)
(define (item-removed r p)
  (changed r (parent (parent p))
           (lambda (holder)
             (define left (without (hash-ref holder 'item) (last-step p)))
             (if (null? left) (hash-remove holder 'item) (hash-set holder 'item left)))))

;; item-paths : jsexpr -> (listof Path)   every item of a response, outermost first: the items of
;; the response, of each item, and of each answer
(define (item-paths response)
  (define (below j path)
    (append*
     (for/list ([item (in-list (hash-ref j 'item '()))] [i (in-naturals)])
       (define here (append path (list 'item i)))
       (cons here
             (append (below item here)
                     (append* (for/list ([a (in-list (hash-ref item 'answer '()))] [k (in-naturals)])
                                (below a (append here (list 'answer k))))))))))
  (below response '()))

(define (answered? item) (pair? (hash-ref item 'answer '())))
(define (holds-items? item) (and (pair? (hash-ref item 'item '())) (not (answered? item))))
(define (value-key answer) (for/first ([k (in-list (sort (hash-keys answer) symbol<?))] #:when (regexp-match? #rx"^value" (symbol->string k))) k))

;; another-type : answer -> answer   the answer with its value given as another type: a text as a
;; boolean, anything else as a text
(define (another-type answer)
  (define k (value-key answer))
  (if (eq? k 'valueString)
      (hash-set (hash-remove answer k) 'valueBoolean #t)
      (hash-set (hash-remove answer k) 'valueString "not-a-value")))

(define stray (hasheq 'linkId "not-an-item" 'answer (list (hasheq 'valueString "x"))))

;; response-changes* : jsexpr -> (listof Change)   every change of every kind
(define (response-changes* r)
  (define paths (item-paths r))
  (define (item p) (at r p))
  (define answered (filter (lambda (p) (answered? (item p))) paths))
  (define top? (lambda (p) (= (length p) 2)))
  (define first-group (findf (lambda (p) (and (top? p) (holds-items? (item p)))) paths))
  (append
   (for/list ([p (in-list answered)])
     (list 'remove p (item-removed r p)))
   (for/list ([p (in-list answered)])
     (list 'twice p (changed r (append p '(answer)) (lambda (as) (cons (car as) as)))))
   (for*/list ([p (in-list answered)] [a (in-value (car (hash-ref (item p) 'answer)))] #:when (value-key a))
     (list 'type p (changed r (append p '(answer 0)) another-type)))
   (for*/list ([p (in-list answered)] [a (in-value (car (hash-ref (item p) 'answer)))]
               #:when (and (hash? (hash-ref a 'valueCoding #f)) (hash-ref (hash-ref a 'valueCoding) 'code #f)))
     (list 'code p (changed r (append p '(answer 0 valueCoding code)) (lambda (_) "not-a-code"))))
   (for/list ([p (in-list paths)])
     (list 'unknown p (changed r (parent p) (lambda (items) (append (take items (add1 (last-step p))) (list stray)
                                                                    (drop items (add1 (last-step p))))))))
   (for/list ([p (in-list paths)] #:when (holds-items? (item p)))
     (list 'group p (changed r p (lambda (g) (hash-set g 'answer (list (hasheq 'valueString "x")))))))
   (for*/list ([p (in-list answered)]
               [to (in-value (cond [(not (top? p)) '(item)]
                                   [(and first-group (not (equal? first-group p))) (append first-group '(item))]
                                   [else #f]))]
               #:when to)
     ;; taken out first; the place it goes to is found again in what is left
     (define moved (item p))
     (define less (item-removed r p))
     (define target
       (cond [(equal? to '(item)) '(item)]
             ;; a top-level item before the group shifts the group's index
             [(< (last-step p) (cadr first-group)) (list 'item (sub1 (cadr first-group)) 'item)]
             [else to]))
     (list 'moved p (changed less (parent target) (lambda (holder) (hash-set holder 'item (append (hash-ref holder 'item '()) (list moved)))))))))

;; ---- which changes are cases -----------------------------------------------------------------------------------
(define kinds '(remove twice type code unknown group moved))
(define changes-kept 4)

;; response-changes : Response -> (listof Change)   for each kind a fixed number, drawn by the
;; response's id (the same cases at every run)
(define (response-changes r)
  (define all (response-changes* (response-json r)))
  ;; drawn : (listof Change) string -> (listof Change)
  (define (drawn from seed)
    (define rng (make-pseudo-random-generator))
    (parameterize ([current-pseudo-random-generator rng])
      (random-seed (for/fold ([h 7]) ([c (in-string seed)]) (modulo (+ (* h 31) (char->integer c)) 2147483647)))
      (append*
       (for/list ([kind (in-list kinds)])
         (define mine (filter (lambda (c) (eq? (car c) kind)) from))
         (take (shuffle mine) (min changes-kept (length mine)))))))
  (define first-draw (drawn all (response-id r)))
  (if (= (current-form-set) 1)
      first-draw
      (drawn (filter (lambda (c) (not (memq c first-draw))) all) (string-append (response-id r) "#2"))))

(define (change-name r c n)
  (if (= (current-form-set) 1)
      (format "~a~~~a-~a" (response-id r) (car c) n)
      (format "~a~~~a-2.~a" (response-id r) (car c) n)))
(define (response-cases r)
  (append (if (= (current-form-set) 1) (list (cons (response-id r) (response-json r))) '())
          (for/list ([c (in-list (response-changes r))] [n (in-naturals 1)]) (cons (change-name r c n) (caddr c)))))
(define (case-change r name)
  (for/first ([c (in-list (response-changes r))] [n (in-naturals 1)] #:when (equal? (change-name r c n) name))
    (cons (car c) (cadr c))))

;; ---- truth: HL7's validator --------------------------------------------------------------------------------------
(define (truth-file name) (build-path (truth-directory) (string-append name ".json")))
(define (form-truth name)
  (define f (truth-file name))
  (and (file-exists? f)
       (for/hash ([(k v) (in-hash (call-with-input-file f read-json))]) (values (symbol->string k) v))))

(define (forms-directory dir name) (build-path dir (string-append name ".forms")))
(define (write-cases! dir)
  (for ([name (in-list form-guides)])
    (define responses (guide-responses name))
    (when responses
      (define d (build-path dir name))
      (when (directory-exists? d) (delete-directory/files d))
      (make-directory* d)
      (for* ([r (in-list responses)] [c (in-list (response-cases r))])
        (call-with-output-file (build-path d (string-append (car c) ".json")) (lambda (o) (write-json (cdr c) o))))
      ;; the forms beside them: a guide may publish a Questionnaire as an EXAMPLE, which a
      ;; validator given the package does not load as a definition
      (define f (forms-directory dir name))
      (when (directory-exists? f) (delete-directory/files f))
      (make-directory* f)
      (for ([q (in-list (remove-duplicates (map response-questionnaire responses)))])
        (call-with-output-file (build-path f (format "Questionnaire-~a.json" (hash-ref q 'id))) (lambda (o) (write-json q o))))
      (printf "~a: ~a cases written\n" name (for/sum ([r (in-list responses)]) (length (response-cases r)))))))

;; label! : dir jar -> void   HL7's validator over each guide's cases, the guide's package and the
;; forms themselves given so that a response's Questionnaire is found, each response held to it
;; (questionnaire mode `required`), no terminology server (none is reachable: a code of a system
;; the packages do not hold is not checked), example urls allowed.
;; It is asked through reference/ValidatorBridge.java, a file at a time: the validator RAISES on
;; some responses (an `enableWhen` whose question was answered with another type: "Expected answer
;; and actual answer have incompatible types"), and run from its command line over a folder it then
;; writes nothing for any file. A case it raises on has the Verdict `raised`. The bridge's answers
;; are the command line's own, error for error, on the 129 SDC cases the command line answers.
(define-runtime-path bridge-source "reference/ValidatorBridge.java")
(define (label! dir jar)
  (make-directory* (truth-directory))
  (define java-jar (path->string (path->complete-path jar)))
  (define classes (build-path dir "bridge"))
  (make-directory* classes)
  (unless (system* (find-executable-path "javac") "-proc:none" "-cp" java-jar "-d" (path->string classes) (path->string bridge-source))
    (raise-user-error 'label "the bridge did not compile"))
  (for ([name (in-list form-guides)])
    (define responses (guide-responses name))
    (when responses
      (define answers (build-path dir (string-append name ".answers.jsonl")))
      (define log (build-path dir (string-append name ".log")))
      (with-output-to-file log #:exists 'truncate
        (lambda ()
          (parameterize ([current-error-port (current-output-port)])
            (system* (find-executable-path "java") "-cp" (string-append java-jar ":" (path->string classes)) "ValidatorBridge"
                     (path->string answers) (path->string (build-path dir name))
                     (path->string (guide-file (guide-named name))) (path->string (forms-directory dir name))))))
      (unless (file-exists? answers) (raise-user-error 'label "HL7's validator wrote no answers for ~a (see ~a)" name log))
      (define verdicts
        (for/hash ([line (in-list (file->lines answers))] #:unless (string=? line ""))
          (define a (string->jsexpr line))
          (values (hash-ref a 'file)
                  (if (hash-has-key? a 'raised)
                      (hasheq 'raised (hash-ref a 'raised))
                      (hasheq 'valid (null? (hash-ref a 'errors)) 'errors (hash-ref a 'errors))))))
      (define names (append* (map (lambda (r) (map car (response-cases r))) responses)))
      (unless (for/and ([n (in-list names)]) (hash-has-key? verdicts n))
        (raise-user-error 'label "HL7's validator answered ~a of ~a cases of ~a (see ~a)" (hash-count verdicts) (length names) name log))
      (call-with-output-file (truth-file name) #:exists 'truncate
        (lambda (o) (write-json (for/hasheq ([n (in-list names)]) (values (string->symbol n) (hash-ref verdicts n))) o)))
      (printf "~a: ~a cases, ~a valid by HL7's validator, ~a it raised on\n" name (length names)
              (count (lambda (n) (hash-ref (hash-ref verdicts n) 'valid #f)) names)
              (count (lambda (n) (hash-has-key? (hash-ref verdicts n) 'raised)) names)))))

(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "write" dir) (write-cases! dir)]
    [(list "label" dir jar) (label! dir jar)]
    [(list "write" dir "2") (parameterize ([current-form-set 2]) (write-cases! dir))]
    [(list "label" dir jar "2") (parameterize ([current-form-set 2]) (label! dir jar))]
    ['()
     (for ([name (in-list form-guides)])
       (define forms (guide-forms name))
       (cond
         [(not forms) (printf "~a: not fetched (racket ecosystem/guides.rkt)\n" name)]
         [else
          (define responses (guide-responses name))
          (define cases (append* (map response-cases responses)))
          (define truth (form-truth name))
          (printf "~a: ~a Questionnaires, ~a responses to them, ~a cases~a\n" name (length forms) (length responses) (length cases)
                  (if truth
                      (format ", ~a valid by HL7's validator, ~a it raised on"
                              (count (lambda (c) (hash-ref (hash-ref truth (car c)) 'valid #f)) cases)
                              (count (lambda (c) (hash-has-key? (hash-ref truth (car c)) 'raised)) cases))
                      " (not labelled)"))
          (for ([kind (in-list kinds)])
            (define mine (for*/list ([r (in-list responses)] [c (in-list (response-changes r))] [n (in-value 0)] #:when (eq? (car c) kind)) c))
            (printf "  ~a ~a\n" (length mine) kind))]))]
    [_ (raise-user-error 'forms "usage: forms.rkt | forms.rkt write DIR [2] | forms.rkt label DIR JAR [2]")]))

(module+ test
  (require rackunit)
  (define r (hasheq 'resourceType "QuestionnaireResponse" 'id "r"
                    'item (list (hasheq 'linkId "a" 'answer (list (hasheq 'valueString "x")))
                                (hasheq 'linkId "g" 'item (list (hasheq 'linkId "g1" 'answer (list (hasheq 'valueCoding (hasheq 'code "c") 'item (list (hasheq 'linkId "g1a" 'answer (list (hasheq 'valueInteger 1))))))))))))
  (check-equal? (item-paths r) '((item 0) (item 1) (item 1 item 0) (item 1 item 0 answer 0 item 0)))
  (define all (response-changes* r))
  (define (of kind) (filter (lambda (c) (eq? (car c) kind)) all))
  (check-equal? (map length (map of kinds)) '(3 3 3 1 4 1 3))
  ;; each change is one edit: the item gone; the answer twice; another type; another code; a stray
  ;; item after; an answer on the group; the item elsewhere
  (check-equal? (map (lambda (i) (hash-ref i 'linkId)) (hash-ref (caddr (car (of 'remove))) 'item)) '("g"))
  (check-equal? (length (hash-ref (at (caddr (car (of 'twice))) '(item 0)) 'answer)) 2)
  (check-equal? (at (caddr (car (of 'type))) '(item 0 answer 0)) (hasheq 'valueBoolean #t))
  (check-equal? (at (caddr (cadr (of 'type))) '(item 1 item 0 answer 0 valueString)) "not-a-value")
  (check-equal? (at (caddr (car (of 'code))) '(item 1 item 0 answer 0 valueCoding code)) "not-a-code")
  (check-equal? (map (lambda (i) (hash-ref i 'linkId)) (hash-ref (caddr (car (of 'unknown))) 'item)) '("a" "not-an-item" "g"))
  (check-true (hash-has-key? (at (caddr (car (of 'group))) '(item 1)) 'answer))
  ;; a top-level item goes into the first group (whose index moved); a nested one to the top level
  (let ([m (caddr (car (of 'moved)))])
    (check-equal? (map (lambda (i) (hash-ref i 'linkId)) (hash-ref m 'item)) '("g"))
    (check-equal? (map (lambda (i) (hash-ref i 'linkId)) (at m '(item 0 item))) '("g1" "a")))
  (let ([m (caddr (cadr (of 'moved)))])
    (check-equal? (map (lambda (i) (hash-ref i 'linkId)) (hash-ref m 'item)) '("a" "g" "g1"))
    (check-false (hash-has-key? (at m '(item 1)) 'item)))
  ;; the same cases at every run, named by their response
  (define resp (response "guide" "r" (hasheq) r))
  (check-equal? (map car (response-cases resp)) (map car (response-cases resp)))
  (check-equal? (car (car (response-cases resp))) "r")
  ;; the second set: other changes than the first's, and no published response
  (let* ([wide (response "guide" "w" (hasheq)
                         (hasheq 'resourceType "QuestionnaireResponse" 'id "w"
                                 'item (for/list ([n (in-range 9)]) (hasheq 'linkId (format "i~a" n) 'answer (list (hasheq 'valueString "x"))))))]
         [first (map caddr (response-changes wide))]
         [second (parameterize ([current-form-set 2]) (response-cases wide))])
    (check-true (pair? second))
    (check-false (member "w" (map car second)))
    (check-true (for/and ([c (in-list second)]) (not (member (cdr c) first)))))
  (check-true (for/and ([c (in-list (cdr (response-cases resp)))]) (pair? (case-change resp (car c)))))
  (check-false (case-change resp "r")))
