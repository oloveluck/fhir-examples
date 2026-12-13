#lang racket/base

;;; apply.rkt — `ActivityDefinition/$apply` and `PlanDefinition/$apply` over other people's plans,
;;; beside the reference engine and beside the guides' own worked examples. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase G.
;;;
;;;   racket ecosystem/apply.rkt ask      the reference engine (cqf-fhir-cr, reference/) over every
;;;                                       case; its answers kept as truth/apply.jsonl.gz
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
         "guides.rkt" "reference.rkt")

(provide (struct-out acase)
         (contract-out
          [cases (-> (listof acase?))]
          [case-named (-> string? acase?)]
          ;; kept-truth : -> (hash name -> answer) | #f   an answer: 'answer (the resource), or
          ;; 'raised; a plan's also 'bundle or 'bundle-raised (the engine's Bundle form)
          [kept-truth (-> (or/c #f (hash/c string? hash?)))]
          [plan-guides (listof string?)]))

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

(module+ main
  (match (vector->list (current-command-line-arguments))
    [(list "ask") (ask!)]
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
    [_ (eprintf "usage: apply.rkt [ask]\n") (exit 2)]))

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
