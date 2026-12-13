#lang racket/base

;;; apply-test.rkt — `ActivityDefinition/$apply` and `PlanDefinition/$apply` held three ways (apply.rkt):
;;;   1. to FHIR's steps ("Applying an ActivityDefinition", "Applying a PlanDefinition") and to what a
;;;      guide says its own content means, on published definitions: asserted here, whatever a
;;;      reference answers;
;;;   2. beside the reference engine (cqf-fhir-cr), its answers kept before this toolkit had the
;;;      operations: 538 cases, a plan in FHIR's shape (a CarePlan) and in CPG's (a Bundle). Where
;;;      both decide which actions apply, a floor of facts the same and every fact one side alone
;;;      states under a named class; the cases whose conditions the reference engine cannot ask
;;;      (it does not find CPG's Libraries) are counted and not set beside it;
;;;   3. beside the 63 requests CPG publishes as made from its definitions: what an author means,
;;;      element by element, every difference under a named class.
;;; The guides are fetched by `racket ecosystem/guides.rkt`; without them the test says so and
;;; checks nothing.

(require rackunit racket/list racket/string
         "apply.rkt" "guides.rkt")

(define fetched? (andmap (lambda (g) (pair? (guide-resources (guide-named g)))) plan-guides))

(define (facts-of answer type) (for/list ([p (in-list (parts answer))] #:when (equal? (car p) type)) (cdr p)))
(define (says? facts fact) (and (member fact facts) #t))

(cond
  [(not fetched?) (printf "apply-test: the guides are not fetched (racket ecosystem/guides.rkt): skipped\n")]
  [else
   (test-case "the cases, and the reference's answer kept for each"
     (check-equal? (length (cases)) 538)
     (check-equal? (count (lambda (c) (eq? (acase-kind c) 'plan)) (cases)) 368)
     (check-equal? (count acase-worked (cases)) 63)
     (define kept (kept-truth))
     (check-true (for/and ([c (in-list (cases))]) (hash-has-key? kept (acase-name c)))))

   (test-case "CPG's own scenarios: an action is applied when its condition holds for the patient"
     ;; the guide's Library says which of its scenarios should propose administering the medication:
     ;; 1 (no event, no request) does; 2 (an active proposal), 4, 5 and 6 (an event) do not. A
     ;; patient's Tasks are among their data. (Scenario 3's Task is `in-progress` where the
     ;; Library's comment says a rejected proposal: the guide's data, not asserted.)
     (define base (case-named "cpg-plan-activity-example-administermedication-pd-os-scenario4-patient"))
     (define (applied n) (applied-here (struct-copy acase base [subject (format "Patient/am-scenario~a-patient" n)])))
     (define proposed (applied 1))
     (check-equal? (map car (parts proposed)) '("CarePlan" "RequestGroup" "Task"))
     (define task (car (facts-of proposed "Task")))
     ;; FHIR: of the kind, about the patient, a draft, linked to its definition; in a group, an option
     (for ([fact (in-list '("status = draft" "intent = option" "for.reference = Patient/am-scenario1-patient"
                            "instantiatesCanonical = http://hl7.org/fhir/uv/cpg/ActivityDefinition/activity-example-administermedication-ad|2.0.0"
                            "code.coding[0].code = administer-medication"))])
       (check-true (says? task fact) fact))
     ;; the group's action names the request it made, with the plan action's own title
     (define group (car (facts-of proposed "RequestGroup")))
     (check-true (says? group "action[0].resource.reference = #Task"))
     (check-true (says? group "action[0].title = Collect date of patient last visit"))
     ;; FHIR carries start and stop conditions; the applicability condition is not the group's
     (check-false (ormap (lambda (f) (regexp-match? #rx"condition" f)) group))
     (for ([n (in-list '(2 4 5 6))])
       (check-equal? (map car (parts (applied n))) '("CarePlan" "RequestGroup") (format "scenario ~a" n)))
     ;; a condition that fails when it runs (scenario 7: the Library takes the one of two): the
     ;; action is left out, and the answer says why
     (define failed (applied 7))
     (check-equal? (map car (parts failed)) '("CarePlan" "RequestGroup"))
     (check-true (ormap (lambda (m) (regexp-match? #rx"its applicability: .*more than one element" m)) (messages failed))))

   (test-case "a plan's goals; a prohibition; values computed by the plan's Library"
     ;; "Create goal elements in the CarePlan based on the goal definitions in the plan": the plan's
     ;; own and those of the plans its actions apply
     (define daily (case-named "cpg-plan-chf-daily-management-ri-scenario2-patient"))
     (define plan (applied-here daily))
     (check-equal? (length (hash-ref plan 'goal)) 4)
     (check-equal? (length (facts-of plan "Goal")) 4)
     (check-true (says? (car (facts-of plan "Goal")) "lifecycleStatus = proposed"))
     ;; CPG's Bundle has no CarePlan: each group says the goals it pertains to
     (define bundle (applied-here daily 'bundle))
     (check-equal? (length (facts-of bundle "Goal")) 4)
     (check-equal? (count (lambda (g) (ormap (lambda (f) (regexp-match? #rx"^extension.http://hl7.org/fhir/StructureDefinition/resource-pertainsToGoal" f)) g))
                          (facts-of bundle "RequestGroup"))
                   4)
     ;; a "do not" activity whose request type has no element for it keeps its prohibition
     (define not-collect (applied-here (case-named "cpg-activity-activity-example-donotcollectinformation-ad-di-scenario2-patient")))
     (check-equal? (hash-ref not-collect 'modifierExtension)
                   (list (hasheq 'url "http://hl7.org/fhir/StructureDefinition/request-doNotPerform" 'valueBoolean #t)))
     ;; WHO: the action applies for this patient, and the activity's dynamic values are computed in
     ;; the plan's Library (a status, a category from a Code, the text to say)
     (define who (applied-here (case-named "who-plan-IMMZD2DTBCG-IMMZ.C.Patient.1")))
     (define message (car (facts-of who "CommunicationRequest")))
     (for ([fact (in-list '("status = active" "priority = routine" "category[0].coding[0].code = alert"
                            "subject.reference = Patient/IMMZ.C.Patient.1"))])
       (check-true (says? message fact) fact))
     (check-true (ormap (lambda (f) (regexp-match? #rx"^payload\\[0\\][.]contentString = Recommend the client" f)) message)))

   (test-case "beside the reference engine: floors, and nothing under no class"
     (define ks (comparisons))
     (define (of guide kind shape)
       (filter (lambda (k) (and (regexp-match? (regexp (string-append "^" guide "-" kind)) (acase-name (comparison-case k)))
                                (eq? (comparison-shape k) shape)))
               ks))
     (define (outcomes mine) (for/list ([o (in-list '(answered undecided-there undecided-both undecided-here refused-here raised-there))])
                               (count (lambda (k) (eq? (comparison-outcome k) o)) mine)))
     (define (same mine) (for/sum ([k (in-list mine)]) (comparison-same k)))
     ;; nothing refused here, no condition this toolkit alone cannot ask, no fact under no class
     (check-equal? (count (lambda (k) (memq (comparison-outcome k) '(refused-here undecided-here))) ks) 0)
     (check-equal? (for*/list ([k (in-list ks)] [d (in-list (comparison-differences k))] #:unless (difference-class d))
                     (list (acase-name (comparison-case k)) (difference-fact d)))
                   '())
     ;; an activity alone: every case answered on both sides
     (check-equal? (outcomes (of "cpg" "(activity|worked-(?!PlanDefinition|RequestGroup|CarePlan))" 'r4)) '(160 0 0 0 0 0))
     (check-equal? (outcomes (of "cdc" "activity" 'r4)) '(4 0 0 0 0 0))
     (check-equal? (outcomes (of "who" "activity" 'r4)) '(6 0 0 0 0 0))
     ;; plans: CDC's and WHO's are decided on both sides; of CPG's 79 the reference engine cannot ask
     ;; the conditions of 40, and neither side those of 4 (texts that are no CQL, with no Library)
     (for ([shape (in-list '(r4 bundle))])
       (check-equal? (outcomes (of "who" "plan" shape)) '(276 0 0 0 0 0))
       (check-equal? (outcomes (of "cdc" "plan" shape)) '(13 0 0 0 0 0))
       (check-equal? (outcomes (filter (lambda (k) (eq? (acase-kind (comparison-case k)) 'plan)) (of "cpg" "" shape))) '(35 40 4 0 0 0)))
     ;; the facts both state, as floors
     (check-true (>= (same (filter (lambda (k) (eq? (acase-kind (comparison-case k)) 'activity)) ks)) 1453))
     (check-true (>= (same (filter (lambda (k) (and (eq? (acase-kind (comparison-case k)) 'plan) (eq? (comparison-shape k) 'r4))) ks)) 8512))
     (check-true (>= (same (filter (lambda (k) (eq? (comparison-shape k) 'bundle)) ks)) 7610))
     ;; every class is used: a class no fact is under hides what comes next
     (define used (remove-duplicates (for*/list ([k (in-list ks)] [d (in-list (comparison-differences k))]) (difference-class d))))
     (for ([c (in-list fact-classes)]) (check-not-false (memq (car c) used) (format "~a" (car c)))))

   (test-case "beside the guide's worked examples"
     (define ks (worked-comparisons))
     (check-equal? (length ks) 63)
     (check-true (andmap (lambda (k) (eq? (comparison-outcome k) 'answered)) ks))
     (check-true (>= (for/sum ([k (in-list ks)]) (comparison-same k)) 456))
     (check-equal? (for*/list ([k (in-list ks)] [d (in-list (comparison-differences k))] #:unless (difference-class d))
                     (list (acase-name (comparison-case k)) (difference-fact d)))
                   '())
     (define used (remove-duplicates (for*/list ([k (in-list ks)] [d (in-list (comparison-differences k))]) (difference-class d))))
     (for ([c (in-list worked-classes)]) (check-not-false (memq (car c) used) (format "~a" (car c)))))])
