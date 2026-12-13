#lang racket/base

;;; apply.rkt — `ActivityDefinition/$apply` and `PlanDefinition/$apply` over other people's plans,
;;; beside the reference engine and beside the guides' own worked examples. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase G.
;;;
;;;   racket ecosystem/apply.rkt ask      the reference engine (cqf-fhir-cr, reference/) over every
;;;                                       case; its answers kept as truth/apply.jsonl.gz
;;;   racket ecosystem/apply.rkt report [CASE…]      this toolkit's operations beside each kept
;;;                                       answer: by guide and kind, the differences by class
;;;   racket ecosystem/apply.rkt unclassed [CASE…]   the facts under no class, most frequent first
;;;   racket ecosystem/apply.rkt worked   this toolkit's answers beside the guide's worked examples
;;;   racket ecosystem/apply.rkt          the cases, and what is kept
;;;
;;; A Case is (acase name kind definition subject guide worked)
;;;   name       : string
;;;   kind       : 'activity | 'plan
;;;   definition : the ActivityDefinition or PlanDefinition (JSON)
;;;   subject    : string   "Patient/<id>"
;;;   guide      : string   the guide whose package holds the definition, its libraries and the
;;;                         subject's data
;;;   worked     : JSON | #f   a resource the guide PUBLISHES as made from this definition for this
;;;                            subject (its `instantiatesCanonical` names the definition): a worked
;;;                            example, the guide's own word on what applying gives
;;;
;;; The cases. Three guides publish plans and activities: Clinical Practice Guidelines (CPG: 36
;;; plans and 50 activities, all as examples of the guide, and 97 patients), CDC's opioid
;;; prescribing rules (13 plans, 4 activities, one patient) and WHO's immunization guide (138 plans,
;;; 3 activities, 2 patients). Every definition is a case with every patient of its guide where the
;;; guide has five or fewer, else with two drawn by a rule (the lowest SHA-1 of definition id and
;;; patient id: the same two on every machine). And every worked example is a case with its own
;;; subject.
;;;
;;; The reference engine is asked each case as it stands in the guide's package (the definitions,
;;; libraries, value sets and the patients' data all loaded from it), a plan twice: as FHIR R4's
;;; operation answers (a CarePlan holding a RequestGroup) and as the engine's `r5` switch answers
;;; (a Bundle, the shape CPG's own operation returns). Its answers are kept whatever they are —
;;; reference/README.md says what to know before trusting one (it does not find CPG's Libraries).
;;; They are kept BEFORE this toolkit has an `$apply`.

(require racket/contract racket/file racket/list racket/match racket/port racket/runtime-path racket/string
         json file/gzip file/gunzip file/sha1
         fhir/r4/schemas fhir/operation fhir/data-source fhir/spec-package fhir/reasoning/operations
         (only-in fhir/sd/sd-index current-sd-packages)
         "guides.rkt" "reference.rkt" "facts.rkt")

(provide (struct-out acase)
         (contract-out
          [cases (-> (listof acase?))]
          [case-named (-> string? acase?)]
          ;; kept-truth : -> (hash name -> answer) | #f   an answer: 'answer (the resource), or
          ;; 'raised; a plan's also 'bundle or 'bundle-raised (the engine's Bundle form)
          [kept-truth (-> (or/c #f (hash/c string? hash?)))]
          [plan-guides (listof string?)]
          ;; applied-here : Case ['r4 | 'bundle] -> resource   this toolkit's `$apply` over the
          ;; guide's package as the data: FHIR's operation (an activity's request; a plan's
          ;; CarePlan), or CPG's for a plan (the Bundle); an OperationOutcome when it is refused
          [applied-here (->* (acase?) ((or/c 'r4 'bundle)) hash?)]
          ;; parts : an answer -> (listof Part)   each resource of it (facts.rkt): the request, or
          ;; the plan's CarePlan, group and requests; messages apart
          [parts (-> (or/c hash? #f) (listof (cons/c string? (listof string?))))]
          [messages (-> (or/c hash? #f) (listof string?))]
          [comparisons (->* () ((or/c #f (listof string?))) (listof comparison?))]
          [report (-> (listof comparison?) void?)]
          [worked-comparisons (-> (listof comparison?))]
          [worked-classes list?]
          [fact-classes list?])
         (struct-out comparison) (struct-out difference))

(struct acase (name kind definition subject guide worked) #:transparent)

(define-runtime-path truth "truth")
(define truth-file (build-path truth "apply.jsonl.gz"))
(define reference-name "cqf-fhir-cr 4.17.0")

(define plan-guides '("hl7.fhir.uv.cpg" "fhir.cdc.opioid-cds-r4" "smart.who.int.immunizations"))
(define short-names (hash "hl7.fhir.uv.cpg" "cpg" "fhir.cdc.opioid-cds-r4" "cdc" "smart.who.int.immunizations" "who"))

(define (of-type g type)
  (sort (for/list ([r (in-list (map cdr (guide-resources g)))] #:when (equal? (hash-ref r 'resourceType #f) type)) r)
        string<? #:key (lambda (r) (hash-ref r 'id ""))))

;; drawn : definition-id (listof patient-id) -> (listof patient-id)   every patient of five or
;; fewer; else the two whose SHA-1 with the definition's id is lowest
(define (drawn definition-id patients)
  (cond [(<= (length patients) 5) patients]
        [else
         (define (rank p) (sha1-bytes (string->bytes/utf-8 (string-append definition-id "|" p))))
         (sort (take (sort patients bytes<? #:key rank) 2) string<?)]))

;; instantiated : resource -> (listof canonical)   without versions
(define (instantiated r)
  (define ic (hash-ref r 'instantiatesCanonical '()))
  (for/list ([c (in-list (if (string? ic) (list ic) ic))]) (car (string-split c "|"))))
(define (subject-of r)
  (define s (or (hash-ref r 'for #f) (hash-ref r 'subject #f)))
  (and (hash? s) (hash-ref s 'reference #f)))

(define (guide-cases name)
  (define g (guide-named name))
  (define short (hash-ref short-names name))
  (define patients (map (lambda (p) (hash-ref p 'id)) (of-type g "Patient")))
  (define worked-types '("Task" "MedicationRequest" "ServiceRequest" "CommunicationRequest" "RequestGroup" "CarePlan"))
  (define worked
    (for*/list ([type (in-list worked-types)] [r (in-list (of-type g type))] #:when (subject-of r) [c (in-list (instantiated r))])
      (list c r)))
  (append*
   (for/list ([kind (in-list '(activity plan))] [type (in-list '("ActivityDefinition" "PlanDefinition"))])
     (append*
      (for/list ([d (in-list (of-type g type))])
        (define url (hash-ref d 'url ""))
        (define id (hash-ref d 'id))
        (define examples (for/list ([w (in-list worked)] #:when (equal? (car w) url)) (cadr w)))
        (append
         (for/list ([p (in-list (drawn id patients))])
           (acase (format "~a-~a-~a-~a" short kind id p) kind d (string-append "Patient/" p) name #f))
         (for/list ([w (in-list examples)])
           (acase (format "~a-worked-~a-~a" short (hash-ref w 'resourceType) (hash-ref w 'id)) kind d (subject-of w) name w))))))))

(define all-cases #f)
(define (cases)
  (unless all-cases
    (set! all-cases (append* (for/list ([name (in-list plan-guides)] #:when (guide-file (guide-named name))) (guide-cases name)))))
  all-cases)

(define (case-named name)
  (or (findf (lambda (c) (equal? (acase-name c) name)) (cases))
      (raise-user-error 'apply "no case named ~a" name)))

;; ---- the reference ---------------------------------------------------------------------------------
(define (command c r5?)
  (define repository (list (path->string (guide-file (guide-named (acase-guide c))))))
  (define url (hash-ref (acase-definition c) 'url))
  (case (acase-kind c)
    [(activity) (hasheq 'op "activitydefinition-apply" 'reuse #t 'repository repository
                        'activityDefinition url 'subject (acase-subject c))]
    [else (hash-set* (hasheq 'op "plandefinition-apply" 'reuse #t 'repository repository
                             'planDefinition url 'subject (acase-subject c))
                     'r5 r5?)]))

(define (ask!)
  (define cs (cases))
  (define plans (filter (lambda (c) (eq? (acase-kind c) 'plan)) cs))
  (define first-answers (ask-reference (for/list ([c (in-list cs)]) (command c #f))))
  (define bundle-answers
    (for/hash ([c (in-list plans)] [a (in-list (ask-reference (for/list ([c (in-list plans)]) (command c #t))))])
      (values (acase-name c) a)))
  (define (said a ok raised)
    (if (hash-ref a 'ok #f) (hasheq ok (hash-ref a 'ok)) (hasheq raised (hash-ref a 'error (hasheq)))))
  (define answers
    (for/list ([c (in-list cs)] [a (in-list first-answers)])
      (define one (said a 'answer 'raised))
      (define two (let ([b (hash-ref bundle-answers (acase-name c) #f)]) (if b (said b 'bundle 'bundle-raised) (hasheq))))
      (cons (acase-name c) (for/fold ([h one]) ([(k v) (in-hash two)]) (hash-set h k v)))))
  (define text
    (with-output-to-string
      (lambda ()
        (write-json (hasheq 'reference reference-name 'cases (length answers))) (newline)
        (for ([a (in-list answers)]) (write-json (hash-set (cdr a) 'name (car a))) (newline)))))
  (make-directory* truth)
  (call-with-output-file truth-file #:exists 'truncate
    (lambda (o) (gzip-through-ports (open-input-string text) o #f 0)))
  (printf "kept ~a answers of ~a in ~a\n" (length answers) reference-name truth-file))

(define (kept-truth)
  (and (file-exists? truth-file)
       (let* ([text (with-output-to-string (lambda () (call-with-input-file truth-file (lambda (in) (gunzip-through-ports in (current-output-port))))))]
              [lines (map string->jsexpr (filter (lambda (l) (not (string=? l ""))) (string-split text "\n")))])
         (for/hash ([l (in-list (cdr lines))]) (values (hash-ref l 'name) (hash-remove l 'name))))))

;; ---- this toolkit's answers ----------------------------------------------------------------------------
;; the guide's whole package is the data: its definitions, Libraries, value sets, and the patients'
;; records (one source and one package list a guide: the definitions' index is kept by the list)
(define sources (make-hash))
(define package-lists (make-hash))
(define (source-of guide)
  (hash-ref! sources guide (lambda () (resources->data-source (map cdr (guide-resources (guide-named guide)))))))
(define (packages-of guide)
  (hash-ref! package-lists guide
             (lambda () (append (guide-packages (guide-named guide)) (list (spec-package-path "hl7.fhir.r4.core.tgz"))))))

(define cpg-plan-apply "http://hl7.org/fhir/uv/cpg/OperationDefinition/cpg-plandefinition-apply")

(define (applied-here c [shape 'r4])
  (parameterize ([current-data-source (source-of (acase-guide c))]
                 [current-sd-packages (packages-of (acase-guide c))])
    (with-handlers ([exn:fail? (lambda (e)
                                 (hasheq 'resourceType "OperationOutcome"
                                         'issue (list (hasheq 'severity "fatal" 'diagnostics (exn-message e)))))])
      (case (acase-kind c)
        [(activity) (apply-operation/outcome "ActivityDefinition/$apply" (acase-definition c) #:subject (acase-subject c))]
        [else
         (if (eq? shape 'bundle)
             (apply-operation/outcome cpg-plan-apply (acase-definition c) #:subject (acase-subject c))
             (apply-operation/outcome "PlanDefinition/$apply" (acase-definition c) #:subject (acase-subject c)))]))))

;; ---- an answer as parts ----------------------------------------------------------------------------------
(define messages-url "http://hl7.org/fhir/StructureDefinition/cqf-messages")

;; resources-of : answer -> (listof resource)   the request; a CarePlan and what it contains; a
;; Bundle's entries (a Parameters' `return` first)
(define (resources-of answer)
  (match answer
    [#f '()]
    [(hash-table ('resourceType "Parameters") _ ...)
     (append* (for/list ([p (in-list (hash-ref answer 'parameter '()))] #:when (hash? (hash-ref p 'resource #f)))
                (resources-of (hash-ref p 'resource))))]
    [(hash-table ('resourceType "Bundle") _ ...)
     (append* (for/list ([e (in-list (hash-ref answer 'entry '()))] #:when (hash? (hash-ref e 'resource #f)))
                (resources-of (hash-ref e 'resource))))]
    [(hash-table ('resourceType _) _ ...)
     (cons (hash-remove answer 'contained)
           (append* (for/list ([r (in-list (let ([c (hash-ref answer 'contained '())]) (if (list? c) c '())))]) (resources-of r))))]
    [_ '()]))

;; parts : the resources that are not messages, each as its facts. Not compared, because each
;; engine's own: a resource's id, and so a reference to a resource of the answer is written by the
;; type it names (`#ServiceRequest`); the narrative; the extension that names the messages. A
;; resource's own extensions are read by url, not by place (`extension.<url>…`): a list's order is
;; whoever wrote it.
(define (parts answer)
  (define all (resources-of answer))
  (define types (for/hash ([r (in-list all)] #:when (hash-ref r 'id #f)) (values (hash-ref r 'id) (hash-ref r 'resourceType "Resource"))))
  (define (local text)
    (cond [(regexp-match #rx"^#(.+)$" text) => (lambda (m) (and (hash-ref types (cadr m) #f) (format "#~a" (hash-ref types (cadr m)))))]
          [(regexp-match #rx"^([A-Za-z]+)/([^/]+)$" text)
           => (lambda (m) (and (equal? (hash-ref types (caddr m) #f) (cadr m)) (format "#~a" (cadr m))))]
          ;; the reference engine's Bundle names an entry by its bare id
          [(hash-ref types text #f) => (lambda (type) (format "#~a" type))]
          [else #f]))
  (define (retold j)
    (cond [(hash? j) (for/hasheq ([(k v) (in-hash j)])
                       (values k (if (and (eq? k 'reference) (string? v)) (or (local v) v) (retold v))))]
          [(list? j) (map retold j)]
          [else j]))
  (define (by-url extensions)
    (define groups (group-by (lambda (e) (hash-ref e 'url "")) extensions))
    (for/hasheq ([g (in-list groups)])
      (define bare (sort (map (lambda (e) (hash-remove e 'url)) g) string<? #:key jsexpr->string))
      (values (string->symbol (hash-ref (car g) 'url "")) (if (null? (cdr bare)) (car bare) bare))))
  (for/list ([r (in-list all)] #:unless (equal? (hash-ref r 'resourceType #f) "OperationOutcome"))
    (define extensions (filter (lambda (e) (and (hash? e) (not (equal? (hash-ref e 'url #f) messages-url))))
                               (let ([e (hash-ref r 'extension '())]) (if (list? e) e '()))))
    (define plain (retold (for/fold ([r r]) ([k (in-list '(resourceType text extension id))]) (hash-remove r k))))
    (cons (hash-ref r 'resourceType)
          (sort (lines (if (null? extensions) plain (hash-set plain 'extension (by-url (retold extensions)))) "") string<?))))

;; messages : what an answer says could not be computed
(define (messages answer)
  (for*/list ([r (in-list (resources-of answer))] #:when (equal? (hash-ref r 'resourceType #f) "OperationOutcome")
              [i (in-list (hash-ref r 'issue '()))])
    (format "~a" (hash-ref i 'diagnostics ""))))

;; ---- beside the reference -----------------------------------------------------------------------------
;; A Difference is (difference side type fact paired? class)   as forms-extract.rkt's
;; A Comparison is (comparison case shape outcome same differences)
;;   shape   : 'r4 | 'bundle
;;   outcome : 'answered | 'refused-here | 'raised-there
;;           | 'undecided-there | 'undecided-here | 'undecided-both
;;     undecided: an applicability condition could not be asked on that side, so the two answers are
;;     of different actions and are not set beside each other. The reference engine lists such an
;;     action with its condition marked unknown and makes nothing for it; this toolkit leaves the
;;     action out and says so.
(struct difference (side type fact paired? class) #:transparent)
(struct comparison (case shape outcome same differences) #:transparent)

;; An About is what a class's rule may read besides the fact: the case, and each side's messages
(struct about (case here there))

(define (first-step fact) (cadr (regexp-match #rx"^([A-Za-z_]+)" fact)))

;; not-computed : (listof message) -> (listof element-name)   the elements whose dynamic value the
;; reference engine says it could not compute
(define (not-computed there)
  (remove-duplicates
   (for*/list ([m (in-list there)] [found (in-value (regexp-match #rx"^DynamicValue resolution for path ([A-Za-z]+)" m))] #:when found)
     (cadr found))))

;; choice-of? : a fact's first step is the element, or a choice member of it (`occurrenceTiming` of `occurrence`)
(define (step-of? fact name)
  (define step (first-step fact))
  (or (equal? step name) (regexp-match? (regexp (string-append "^" (regexp-quote name) "[A-Z]")) step)))

;; the elements of an ActivityDefinition a request takes under another name (FHIR's Request pattern)
(define carried-elements
  '(("priority" "priority") ("location" "location" "locationReference" "locationCode") ("timing" "occurrence" "timing" "scheduled" "effective")
    ("doNotPerform" "doNotPerform") ("bodySite" "bodySite") ("quantity" "quantity" "dispenseRequest") ("dosage" "dosageInstruction" "dosage")))

;; definitions-of : Case -> (listof definition)   the case's definition and, for a plan, the
;; activities and plans its actions name, and theirs (found in the guide)
(define definition-table (make-hash))
(define (definitions-in guide)
  (hash-ref! definition-table guide
             (lambda () (for/hash ([r (in-list (guide-resources (guide-named guide)))]
                                   #:when (member (hash-ref (cdr r) 'resourceType #f) '("ActivityDefinition" "PlanDefinition")))
                          (values (hash-ref (cdr r) 'url "") (cdr r))))))
(define (canonicals-named definition)
  (define (named actions)
    (append* (for/list ([a (in-list actions)] #:when (hash? a))
               (append (let ([c (hash-ref a 'definitionCanonical #f)]) (if c (list (car (string-split c "|"))) '()))
                       (named (let ([below (hash-ref a 'action '())]) (if (list? below) below '())))))))
  (named (let ([actions (hash-ref definition 'action '())]) (if (list? actions) actions '()))))
(define definitions-memo (make-hash))
(define (definitions-of c)
  (hash-ref! definitions-memo (cons (acase-guide c) (hash-ref (acase-definition c) 'url (acase-name c)))
             (lambda ()
               (let loop ([todo (list (acase-definition c))] [seen '()])
                 (cond [(null? todo) (reverse seen)]
                       [(memq (car todo) seen) (loop (cdr todo) seen)]
                       [else (loop (append (cdr todo)
                                           (filter values (for/list ([u (in-list (canonicals-named (car todo)))])
                                                            (hash-ref (definitions-in (acase-guide c)) u #f))))
                                   (cons (car todo) seen))])))))

;; named-twice? : Case -> boolean   some definition is named by two actions of the plan (or of the
;; plans it applies)
(define (named-twice? c)
  (define all (append* (map canonicals-named (definitions-of c))))
  (not (= (length all) (length (remove-duplicates all)))))

(define (dynamic-paths c)
  (define (of j)
    (cond [(hash? j) (append (for/list ([d (in-list (let ([v (hash-ref j 'dynamicValue '())]) (if (list? v) v '())))])
                               (hash-ref d 'path ""))
                             (append* (for/list ([v (in-hash-values j)]) (of v))))]
          [(list? j) (append* (map of j))]
          [else '()]))
  (remove-duplicates (append* (map of (definitions-of c)))))

;; fact-classes : why a fact is stated on one side only: (class side paired? rule words). A rule reads
;; the About, the resource's type and the fact. The first that holds is the fact's class.
(define fact-classes
  (list
   (list 'status-not-draft 'either #t
         (lambda (a type fact)
           (member fact '("status = draft" "status = active" "status = ready")))
         "FHIR: \"Set the status of the target resource to draft\". The reference engine writes `active` (a Task: `ready`), and the CarePlan and RequestGroup `active`, of whose status FHIR says nothing; here they are drafts too")
   (list 'not-an-option 'either #t
         (lambda (a type fact)
           (and (eq? (acase-kind (about-case a)) 'plan) (not (member type '("CarePlan" "RequestGroup" "Goal")))
                (regexp-match? #rx"^intent = " fact)))
         "a request made for a plan's action is an option of its group (FHIR R4: \"Set the status of the target resource to option\", which R5 and CPG correct to the intent). The reference engine leaves the activity's own intent")
   (list 'one-id-there 'here #f
         (lambda (a type fact)
           (and (eq? (acase-kind (about-case a)) 'plan)
                (or (equal? type "Goal") (named-twice? (about-case a)))))
         "the reference engine gives a request its definition's id and every goal the id 1, so of two requests made from one definition, or of a plan's several goals, its answer holds one (two actions then name the same resource)")
   (list 'based-on-group 'there #t
         (lambda (a type fact) (and (equal? type "Task") (regexp-match? #rx"^basedOn\\[[0-9]+\\][.]reference = #RequestGroup$" fact)))
         "the reference engine says a Task made for an action is based on the group; FHIR's steps link the group's action to the request, which is what `action.resource` says")
   (list 'intent-invented 'there #t
         (lambda (a type fact)
           (and (equal? fact "intent = order")
                (not (ormap (lambda (d) (hash-ref d 'intent #f)) (definitions-of (about-case a))))))
         "an activity that states no intent: the reference engine writes `order`, an authorization nobody gave")
   (list 'action-elements-not-carried-there 'here #t
         (lambda (a type fact)
           (and (equal? type "RequestGroup")
                (regexp-match? #rx"^action(\\[[0-9]+\\][.]action)*\\[[0-9]+\\][.](groupingBehavior|selectionBehavior|requiredBehavior|precheckBehavior|cardinalityBehavior)" fact)))
         "FHIR: \"Apply the elements of the action to the corresponding elements of the newly created action in the RequestGroup\". The reference engine leaves an action's behaviours out")
   (list 'software-system 'there 'either
         (lambda (a type fact) (regexp-match? #rx"^extension[.]http://hl7.org/fhir/uv/crmi/StructureDefinition/crmi-softwaresystem" fact))
         "the reference engine names itself on what it makes")
   (list 'definition-extensions 'there 'either
         (lambda (a type fact)
           (and (regexp-match? #rx"^extension[.]" fact) (not (regexp-match? #rx"pertainsToGoal" fact))))
         "the reference engine copies the DEFINITION's extensions onto the request (knowledge capability, part-of, enabled, CPG's collect-with and report-with): they say things of the definition")
   (list 'applicability-carried 'there #t
         (lambda (a type fact) (and (equal? type "RequestGroup") (regexp-match? #rx"^action(\\[[0-9]+\\][.]action)*\\[[0-9]+\\][.]condition\\[" fact)))
         "FHIR: \"Carry any start and stop conditions defined in the plan action forward\". The reference engine carries the applicability conditions too, each with what it evaluated to; none of these plans has a start or stop condition")
   (list 'not-computed-there 'either 'either
         (lambda (a type fact)
           (for/or ([name (in-list (not-computed (about-there a)))]) (step-of? fact name)))
         "a dynamic value the reference engine says it could not compute (it does not find the Library): the element as each side left it")
   (list 'element-not-carried-there 'here 'either
         (lambda (a type fact)
           (for/or ([d (in-list (definitions-of (about-case a)))])
             (for/or ([e (in-list carried-elements)])
               (and (for/or ([k (in-hash-keys d)]) (step-of? (symbol->string k) (car e)))
                    (for/or ([name (in-list (cdr e))]) (step-of? fact name))))))
         "FHIR: \"Apply the structural elements of the ActivityDefinition to the target resource such as code, timing, doNotPerform, product, quantity, dosage, and so on\". An element the definition states that the reference engine does not carry")))

(define (class-of a side paired? type fact)
  (for/first ([k (in-list fact-classes)]
              #:when (memq (cadr k) (list side 'either))
              #:when (memq (caddr k) (list paired? 'either))
              #:when ((cadddr k) a type fact))
    (car k)))

(define (refused? answer)
  (and (hash? answer) (equal? (hash-ref answer 'resourceType #f) "OperationOutcome")))

;; undecided : (listof message) (listof message) -> outcome | #f
(define (undecided here there)
  (define h (ormap (lambda (m) (regexp-match? #rx": its applicability: " m)) here))
  (define t (ormap (lambda (m) (regexp-match? #rx"^Condition expression " m)) there))
  (cond [(and h t) 'undecided-both] [h 'undecided-here] [t 'undecided-there] [else #f]))

;; compared : Case shape answer-here answer-there|#f -> Comparison
(define (compared c shape here there)
  (define here-parts (if (refused? here) #f (parts here)))
  (define there-parts (and there (parts there)))
  (define a (about c (if (refused? here) '() (messages here)) (messages there)))
  (cond
    [(and here-parts there-parts (undecided (about-here a) (about-there a)))
     => (lambda (outcome) (comparison c shape outcome 0 '()))]
    [(and here-parts there-parts)
     (define-values (pairs only-here only-there) (paired here-parts there-parts))
     (define (differences side type paired? facts)
       (for/list ([f (in-list facts)]) (difference side type f paired? (class-of a side paired? type f))))
     (comparison c shape 'answered
                 (for/sum ([p (in-list pairs)]) (shared (cdr (car p)) (cdr (cdr p))))
                 (append
                  (append* (for/list ([p (in-list pairs)]) (differences 'here (car (car p)) #t (minus (cdr (car p)) (cdr (cdr p))))))
                  (append* (for/list ([p (in-list pairs)]) (differences 'there (car (car p)) #t (minus (cdr (cdr p)) (cdr (car p))))))
                  (append* (for/list ([p (in-list only-here)]) (differences 'here (car p) #f (cdr p))))
                  (append* (for/list ([p (in-list only-there)]) (differences 'there (car p) #f (cdr p))))))]
    [there-parts (comparison c shape 'refused-here 0 '())]
    [else (comparison c shape 'raised-there 0 '())]))

;; ---- beside the guide's worked examples ------------------------------------------------------------------
;; CPG publishes requests it says were made from its definitions (`instantiatesCanonical`): 63 of
;; them are cases. They are written by hand, as the scenario needs them at some later moment of the
;; request's life (a Task completed, with its inputs and outputs), so they are held as what an
;; author MEANS by a definition, element by element, and not as an engine's answer.

;; given-by : the elements of a request the definition gives a value (the Request pattern's names
;; for an activity's elements, and the paths its dynamic values name)
(define request-names
  (append carried-elements
          '(("code" "code" "medication") ("intent" "intent") ("profile" "meta") ("description" "description")
            ("product" "medication" "code") ("url" "instantiatesCanonical" "instantiatesUri") ("participant" "performer" "performerType" "owner"))))
(define (given-by-definition? c fact)
  (or (member (first-step fact) '("status" "subject" "for"))
      (for/or ([d (in-list (definitions-of c))])
        (for/or ([k (in-hash-keys d)])
          (for/or ([e (in-list request-names)])
            (and (step-of? (symbol->string k) (car e))
                 (for/or ([name (in-list (cdr e))]) (step-of? fact name))))))
      (for/or ([path (in-list (dynamic-paths c))]) (step-of? fact (car (string-split path "."))))))

(define worked-classes
  (list
   (list 'another-moment 'either
         (lambda (c type fact) (regexp-match? #rx"^(status|intent) = " fact))
         "the example shows the request at another moment of its life (active, completed; a plan or an order): applying makes a draft of the definition's intent")
   (list 'canonical-version 'either
         (lambda (c type fact) (regexp-match? #rx"^instantiatesCanonical" fact))
         "the definition applied is named with its version here (`url|2.0.0`); the examples name the url")
   (list 'product-as-code 'either
         (lambda (c type fact)
           (and (regexp-match? #rx"^code[.]" fact)
                (ormap (lambda (d) (for/or ([k (in-hash-keys d)]) (step-of? (symbol->string k) "product"))) (definitions-of c))))
         "CPG's definitions give the activity's TYPE as `code` (order-service) and the service as `product`; the examples' authors write the product as the request's code. FHIR maps an activity's code to the request's, and a ServiceRequest has no product: the type is the code here, as in the reference engine")
   (list 'not-in-the-example 'here
         (lambda (c type fact) (member (first-step fact) '("doNotPerform" "description" "dosageInstruction" "locationReference" "priority" "meta" "goal" "activity" "action" "code")))
         "an element the definition states (a `doNotPerform` of false, its description, dosage, location, priority, profile; a plan's goals and actions) that the example's author left out")
   (list 'authored 'there
         (lambda (c type fact) (not (given-by-definition? c fact)))
         "an element no element of the definition gives: the example's author wrote it (a Task's inputs and outputs, a reason, a category, an encounter, the date)")
   (list 'authored-otherwise 'there
         (lambda (c type fact) (given-by-definition? c fact))
         "an element the definition gives, with another value in the example (its profile, its dosage)")))

;; worked-comparisons : -> (listof Comparison)   each worked case: this toolkit's answer's resource
;; of the example's type beside the example. What else an answer holds (a plan's requests) is not
;; set beside anything.
(define (worked-comparisons)
  (for/list ([c (in-list (cases))] #:when (acase-worked c))
    (define here (applied-here c))
    (cond
      [(refused? here) (comparison c 'worked 'refused-here 0 '())]
      [else
       (define there-part (car (parts (acase-worked c))))
       (define-values (pairs only-here only-there) (paired (parts here) (list there-part)))
       (define (class-of side type fact)
         (for/first ([k (in-list worked-classes)] #:when (memq (cadr k) (list side 'either)) #:when ((caddr k) c type fact)) (car k)))
       (cond
         [(null? pairs) (comparison c 'worked 'nothing-of-its-type 0 '())]
         [else
          (define p (car pairs))
          (comparison c 'worked 'answered (shared (cdr (car p)) (cdr (cdr p)))
                      (append (for/list ([f (in-list (minus (cdr (car p)) (cdr (cdr p))))]) (difference 'here (car (car p)) f #t (class-of 'here (car (car p)) f)))
                              (for/list ([f (in-list (minus (cdr (cdr p)) (cdr (car p))))]) (difference 'there (car (car p)) f #t (class-of 'there (car (car p)) f)))))])])))

(define (report-worked ks)
  (printf "the guide's worked examples: ~a cases — ~a\n" (length ks)
          (string-join (for/list ([o (in-list '(answered nothing-of-its-type refused-here))] #:when (memf (lambda (k) (eq? (comparison-outcome k) o)) ks))
                         (format "~a ~a" o (count (lambda (k) (eq? (comparison-outcome k) o)) ks)))
                       ", "))
  (printf "  facts: the same ~a, here only ~a, in the example only ~a\n"
          (for/sum ([k (in-list ks)]) (comparison-same k))
          (for/sum ([k (in-list ks)]) (count (lambda (d) (eq? (difference-side d) 'here)) (comparison-differences k)))
          (for/sum ([k (in-list ks)]) (count (lambda (d) (eq? (difference-side d) 'there)) (comparison-differences k))))
  (define tally (make-hash))
  (for* ([k (in-list ks)] [d (in-list (comparison-differences k))])
    (hash-update! tally (cons (difference-class d) (difference-side d)) add1 0))
  (for ([key (in-list (sort (hash-keys tally) string<? #:key (lambda (k) (format "~a" k))))])
    (printf "    ~a (~a): ~a\n" (or (car key) "NO CLASS") (cdr key) (hash-ref tally key)))
  (for ([k (in-list ks)] #:unless (eq? (comparison-outcome k) 'answered))
    (printf "  ~a: ~a\n" (acase-name (comparison-case k)) (comparison-outcome k))))

;; comparisons : every case beside the reference's kept answer, a plan in both shapes
(define (comparisons [only #f])
  (define t (or (kept-truth) (hash)))
  (append*
   (for/list ([c (in-list (cases))] #:when (or (not only) (member (acase-name c) only)))
     (define kept (hash-ref t (acase-name c) #f))
     (cond
       [(not kept) '()]
       [else
        (cons (compared c 'r4 (applied-here c 'r4) (hash-ref kept 'answer #f))
              (if (eq? (acase-kind c) 'plan)
                  (list (compared c 'bundle (applied-here c 'bundle) (hash-ref kept 'bundle #f)))
                  '()))]))))

;; only-named? : both answered, and every fact one side alone states is under a class
(define (only-named? k) (and (eq? (comparison-outcome k) 'answered) (andmap difference-class (comparison-differences k))))

;; report : (listof Comparison) -> void   by guide, kind and shape
(define (report ks)
  (for* ([guide (in-list plan-guides)] [kind (in-list '(activity plan))] [shape (in-list '(r4 bundle))])
    (define mine (filter (lambda (k) (and (equal? (acase-guide (comparison-case k)) guide)
                                          (eq? (acase-kind (comparison-case k)) kind)
                                          (eq? (comparison-shape k) shape)))
                         ks))
    (unless (null? mine)
      (printf "~a ~a~a: ~a cases — nothing but named differences on ~a; ~a\n" (hash-ref short-names guide) kind (if (eq? shape 'bundle) " (as a Bundle)" "")
              (length mine) (count only-named? mine)
              (string-join (for/list ([o (in-list '(answered undecided-there undecided-here undecided-both refused-here raised-there))]
                                      #:when (memf (lambda (k) (eq? (comparison-outcome k) o)) mine))
                             (format "~a ~a" o (count (lambda (k) (eq? (comparison-outcome k) o)) mine)))
                           ", "))
      (printf "  facts where both answer: the same ~a, here only ~a, there only ~a\n"
              (for/sum ([k (in-list mine)]) (comparison-same k))
              (for/sum ([k (in-list mine)]) (count (lambda (d) (eq? (difference-side d) 'here)) (comparison-differences k)))
              (for/sum ([k (in-list mine)]) (count (lambda (d) (eq? (difference-side d) 'there)) (comparison-differences k))))
      (define tally (make-hash))
      (for* ([k (in-list mine)] [d (in-list (comparison-differences k))])
        (hash-update! tally (cons (difference-class d) (difference-side d)) add1 0))
      (for ([key (in-list (sort (hash-keys tally) string<? #:key (lambda (k) (format "~a" k))))])
        (printf "    ~a (~a): ~a\n" (or (car key) "NO CLASS") (cdr key) (hash-ref tally key)))
      (for ([k (in-list mine)] #:when (memq (comparison-outcome k) '(undecided-here refused-here)))
        (printf "  ~a: ~a\n" (acase-name (comparison-case k)) (comparison-outcome k))))))

;; unclassed : (listof Comparison) -> void   the facts under no class, by fact with the case's name
;; taken out (what to read next)
(define (unclassed ks)
  (define tally (make-hash))
  (for* ([k (in-list ks)] [d (in-list (comparison-differences k))] #:unless (difference-class d))
    (define c (comparison-case k))
    (define fact (regexp-replace* #rx"Patient/[A-Za-z0-9.-]+" (difference-fact d) "Patient/…"))
    (hash-update! tally (format "~a ~a~a ~a ~a ~a~a" (hash-ref short-names (acase-guide c)) (acase-kind c) (case (comparison-shape k) [(bundle) "/bundle"] [(worked) "/worked"] [else ""])
                                (if (eq? (difference-side d) 'here) "+" "-") (difference-type d)
                                (let ([f fact]) (substring f 0 (min 110 (string-length f))))
                                (if (difference-paired? d) "" "  (no counterpart)"))
                  add1 0))
  (for ([key (in-list (sort (hash-keys tally) > #:key (lambda (k) (hash-ref tally k))))])
    (printf "~a  ~a\n" (hash-ref tally key) key)))


(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "ask") (ask!)]
    [(list "report" names ...) (report (comparisons (and (pair? names) names)))]
    [(list "unclassed" names ...) (unclassed (comparisons (and (pair? names) names)))]
    [(list "worked") (report-worked (worked-comparisons))]
    [(list "worked" "unclassed") (unclassed (worked-comparisons))]
    [(list)
     (define t (kept-truth))
     (define cs (cases))
     (printf "~a cases\n" (length cs))
     (for ([name (in-list plan-guides)])
       (define mine (filter (lambda (c) (equal? (acase-guide c) name)) cs))
       (define (n kind worked?) (count (lambda (c) (and (eq? (acase-kind c) kind) (eq? (and (acase-worked c) #t) worked?))) mine))
       (printf "  ~a: activities ~a (+~a worked), plans ~a (+~a worked)~a\n" name
               (n 'activity #f) (n 'activity #t) (n 'plan #f) (n 'plan #t)
               (if t
                   (format "; the reference answered ~a, raised on ~a"
                           (count (lambda (c) (hash-ref (hash-ref t (acase-name c) (hasheq)) 'answer #f)) mine)
                           (count (lambda (c) (hash-ref (hash-ref t (acase-name c) (hasheq)) 'raised #f)) mine))
                   "")))]
    [_ (eprintf "usage: apply.rkt [ask | report [CASE…] | unclassed [CASE…]]\n") (exit 2)]))

(module+ test
  (require rackunit)
  (check-equal? (drawn "d" '("a" "b" "c")) '("a" "b" "c"))
  (check-equal? (length (drawn "d" '("a" "b" "c" "d" "e" "f" "g"))) 2)
  (check-equal? (drawn "d" '("a" "b" "c" "d" "e" "f" "g")) (drawn "d" '("g" "f" "e" "d" "c" "b" "a")))
  (check-equal? (instantiated (hasheq 'instantiatesCanonical "http://x/A|1.0")) '("http://x/A"))
  (check-equal? (instantiated (hasheq 'instantiatesCanonical '("http://x/A" "http://x/B|2"))) '("http://x/A" "http://x/B"))
  (when (for/and ([name (in-list plan-guides)]) (guide-file (guide-named name)))
    (check-false (check-duplicates (map acase-name (cases))))
    (define (n guide kind) (count (lambda (c) (and (equal? (acase-guide c) guide) (eq? (acase-kind c) kind) (not (acase-worked c)))) (cases)))
    (check-equal? (n "fhir.cdc.opioid-cds-r4" 'plan) 13)
    (check-equal? (n "smart.who.int.immunizations" 'plan) 276)
    (check-equal? (n "hl7.fhir.uv.cpg" 'activity) 100)))
