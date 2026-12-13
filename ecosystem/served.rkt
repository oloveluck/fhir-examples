#lang racket/base

;;; served.rkt — a published guide served whole (the fhir repository's ecosystem plan, phase I).
;;;
;;; A guide is given to `make-ig-server` and read as a server of WHAT IT HOLDS (the capability
;;; "held": WHO's immunization guide and CDC's opioid rules state no server at all; Clinical
;;; Practice Guidelines states one, a patient registry of one type; Structured Data Capture states
;;; four, each a part). Every resource of the package is loaded through validation; then every
;;; definition it holds is asked through the server's HTTP layer (`answer`: the request as a
;;; socket would deliver it, no socket), for the guide's own patients:
;;;
;;;   populate   each Questionnaire, `POST /Questionnaire/<id>/$populate`, a subject a patient
;;;   extract    each QuestionnaireResponse, `POST /QuestionnaireResponse/<id>/$extract`
;;;   plan       each PlanDefinition, `GET /PlanDefinition/<id>/$apply?subject=…`, a patient each
;;;   activity   each ActivityDefinition, the same
;;;   measure    each Measure, `GET /Measure/<id>/$evaluate-measure?periodStart=…&periodEnd=…`
;;;   evaluate   each Library, `GET /Library/<id>/$evaluate?subject=…` for the first patient
;;;
;;; What is held (served-test.rkt): how many resources load and why the others do not; how many of
;;; each kind of call answer 200, every other answer under a cause; and THE LAW of a served guide —
;;; what the server answers over HTTP is what the same operation answers in this process over the
;;; guide's resources in memory, fact for fact (`same-in-process`). The operations themselves are
;;; held to third parties by this folder's other modules; this one holds that serving adds and
;;; loses nothing.
;;;
;;;   racket ecosystem/served.rkt <guide name> [--law] [kind …]   prints a guide's walk (with
;;;   --law, each call's answer beside the in-process operation's)
;;;
;;; DATA
;;;   A Served is (served guide server store dir loaded listed)
;;;     listed : (listof (cons file reason))   what did not validate (a definition of the guide is
;;;              stored as published, its reason saying so; anything else was refused)
;;;   A Call is (call kind what status answer)   what : the definition's id and the patient's
;;;   A Kind is 'populate | 'extract | 'plan | 'activity | 'measure | 'evaluate

(require racket/contract racket/list racket/string racket/file json
         fhir/spec-package fhir/operation fhir/data-source
         (only-in fhir/sd/sd-index current-sd-packages)
         fhir/store/fhir-sqlite fhir/store/fhir-engine fhir/store/ig-server
         (only-in fhir/http/server answer response-status response-body)
         (only-in "../ig-servers/fetch.rkt" packages-dir)
         "guides.rkt" "facts.rkt")

(provide (struct-out served) (struct-out call)
         (contract-out
          [kinds (listof symbol?)]
          [serve-guide (-> string? (or/c served? #f))]
          [close-served! (-> served? void?)]
          [ask (->* (served? string? string?) ((or/c hash? #f)) (values exact-integer? any/c))]
          [stored (-> served? string? (listof hash?))]
          [patients (-> served? (listof string?))]
          [calls (->* (served? symbol?) (#:every exact-positive-integer?) (listof call?))]
          [cause (-> call? string?)]
          [causes (-> (listof call?) (listof (cons/c string? exact-nonnegative-integer?)))]
          [listed-causes (-> served? (listof (list/c string? exact-nonnegative-integer? string?)))]
          [in-process (-> served? call? any/c)]
          [verdict (-> served? call? any/c)]
          [law (-> served? (listof call?) (listof (cons/c symbol? exact-nonnegative-integer?)))]
          [differences (-> any/c any/c (listof string?))]))

(struct served (guide server store dir loaded listed))
(struct call (kind what status answer) #:transparent)

(define kinds '(populate extract plan activity measure evaluate))

;; serve-guide : guide name -> Served | #f   #f when the guide is not fetched
(define (serve-guide name)
  (define g (guide-named name))
  (define tgz (build-path (packages-dir) (format "~a-~a.tgz" (guide-name g) (guide-version g))))
  (cond
    [(not (file-exists? tgz)) #f]
    [else
     (define dir (make-temporary-directory "served-~a"))
     (define store (open-fhir-store (build-path dir "store.db")))
     (parameterize ([current-package-directories (list (packages-dir))])
       (define srv (make-ig-server store tgz #:capability "held"))
       (define-values (loaded listed) (load-ig-examples! srv))
       (served g srv store dir loaded listed))]))

(define (close-served! s) (delete-directory/files (served-dir s)) (void))

;; ask : Served method target [body] -> (values status json|#f)
(define (ask s method target [body #f])
  (define r (parameterize ([current-package-directories (list (packages-dir))])
              (answer (ig-server-app (served-server s)) method target
                      (list (cons "host" "localhost") (cons "content-type" "application/fhir+json"))
                      (if body (jsexpr->string body) ""))))
  (values (response-status r) (with-handlers ([exn:fail? (lambda (_) #f)]) (bytes->jsexpr (response-body r)))))

(define (stored s type)
  (sort (fhir-search (served-store s) type '() #:search-params (ig-server-catalog (served-server s)))
        string<? #:key (lambda (r) (hash-ref r 'id))))

;; patients : Served -> (listof id)   the guide's own, the first two by id (CPG holds 97)
(define (patients s)
  (define ids (map (lambda (p) (hash-ref p 'id)) (stored s "Patient")))
  (take ids (min 2 (length ids))))

(define period "periodStart=2024-01-01&periodEnd=2024-12-31")
(define (subject p) (hasheq 'resourceType "Parameters"
                            'parameter (if p (list (hasheq 'name "subject" 'valueReference (hasheq 'reference (format "Patient/~a" p)))) '())))

;; requests : Served Kind -> (listof (list what method target body))
(define (requests s kind)
  (define ps (patients s))
  (define ps/none (if (null? ps) '(#f) ps))
  (define (each type make) (for*/list ([d (in-list (stored s type))] [r (in-list (make (hash-ref d 'id)))]) r))
  (case kind
    [(populate) (each "Questionnaire"
                      (lambda (id) (for/list ([p (in-list ps/none)])
                                     (list (format "~a ~a" id (or p "")) "POST" (format "/Questionnaire/~a/$populate" id) (subject p)))))]
    [(extract) (each "QuestionnaireResponse"
                     (lambda (id) (list (list id "POST" (format "/QuestionnaireResponse/~a/$extract" id) (subject #f)))))]
    [(plan) (each "PlanDefinition"
                  (lambda (id) (for/list ([p (in-list ps)])
                                 (list (format "~a ~a" id p) "GET" (format "/PlanDefinition/~a/$apply?subject=Patient/~a" id p) #f))))]
    [(activity) (each "ActivityDefinition"
                      (lambda (id) (for/list ([p (in-list ps)])
                                     (list (format "~a ~a" id p) "GET" (format "/ActivityDefinition/~a/$apply?subject=Patient/~a" id p) #f))))]
    [(measure) (each "Measure"
                     (lambda (id) (list (list id "GET" (format "/Measure/~a/$evaluate-measure?~a" id period) #f))))]
    [(evaluate) (each "Library"
                      (lambda (id) (list (let ([p (and (pair? ps) (car ps))])
                                           (list (format "~a ~a" id (or p "")) "GET"
                                                 (format "/Library/~a/$evaluate~a" id (if p (format "?subject=Patient/~a" p) "")) #f)))))]
    [else (raise-argument-error 'calls "a kind of call" kind)]))

;; calls : Served Kind [#:every n] -> (listof Call)   every n-th request of the kind, asked
(define (calls s kind #:every [n 1])
  (for/list ([r (in-list (requests s kind))] [i (in-naturals)] #:when (zero? (remainder i n)))
    (define-values (status js) (ask s (cadr r) (caddr r) (cadddr r)))
    (call kind (car r) status js)))

;; cause : Call -> String   "" for an answer, else the refusal's words with what varies left out
(define (cause c)
  (define js (call-answer c))
  (cond
    [(= (call-status c) 200) ""]
    [else
     (define said
       (if (and (hash? js) (equal? (hash-ref js 'resourceType #f) "OperationOutcome") (pair? (hash-ref js 'issue '())))
           (let ([i (car (hash-ref js 'issue))])
             (or (hash-ref i 'diagnostics #f) (hash-ref (hash-ref i 'details (hasheq)) 'text #f) "no words"))
           "no OperationOutcome"))
     (format "~a ~a" (call-status c)
             (regexp-replace* #rx"`[^`]*`|'[^']*'|\"[^\"]*\"|http[^ ,;:)]*|[0-9]+" (substring said 0 (min 90 (string-length said))) "_"))]))

(define (causes cs)
  (sort (for/list ([g (in-list (group-by cause (filter (lambda (c) (not (= (call-status c) 200))) cs)))])
          (cons (cause (car g)) (length g)))
        > #:key cdr))

;; listed-causes : Served -> (listof (list cause count example))   why resources did not validate
(define (listed-causes s)
  (define (of reason)
    (regexp-replace* #rx"`[^`]*`|'[^']*'|\\(found.*$|[0-9]+"
                     (let ([first (car (string-split reason "; "))]) (substring first 0 (min 110 (string-length first))))
                     "_"))
  (sort (for/list ([g (in-list (group-by (lambda (r) (of (cdr r))) (served-listed s)))])
          (list (of (cdar g)) (length g) (caar g)))
        > #:key cadr))

;; ---- the law: over HTTP is in process -----------------------------------------------------------
;; in-process : Served Call -> json | exn   the same operation applied here, over the guide's
;; stored resources as an in-memory data source (not the store), in the server's package context
(define (in-process s c)
  (define srv (served-server s))
  (define-values (all source) (in-memory s))
  (define words (string-split (call-what c)))
  (define id (car words))
  (define patient (and (pair? (cdr words)) (format "Patient/~a" (cadr words))))
  (define (held type) (findf (lambda (r) (and (equal? (hash-ref r 'resourceType) type) (equal? (hash-ref r 'id) id))) all))
  (with-handlers ([exn:fail? values])
    (parameterize ([current-data-source source]
                   [current-sd-packages (ig-server-sd-packages srv)]
                   [current-package-directories (list (packages-dir))])
      (case (call-kind c)
        [(populate) (if patient
                        (apply-operation "Questionnaire/$populate" (held "Questionnaire") #:subject (hasheq 'reference patient))
                        (apply-operation "Questionnaire/$populate" (held "Questionnaire")))]
        [(extract) (apply-operation "QuestionnaireResponse/$extract" (held "QuestionnaireResponse"))]
        [(plan) (apply-operation "PlanDefinition/$apply" (held "PlanDefinition") #:subject patient)]
        [(activity) (apply-operation "ActivityDefinition/$apply" (held "ActivityDefinition") #:subject patient)]
        [(measure) (apply-operation "Measure/$evaluate-measure" (held "Measure") #:periodStart "2024-01-01" #:periodEnd "2024-12-31")]
        [(evaluate) (if patient
                        (apply-operation "Library/$evaluate" (held "Library") #:subject patient)
                        (apply-operation "Library/$evaluate" (held "Library")))]))))

;; in-memory : Served -> (values resources data-source)   the guide's stored resources read once,
;; as a data source in memory (the same objects at every call: what an engine keeps by a
;; Library's identity is kept)
(define memories (make-weak-hasheq))
(define (in-memory s)
  (define hit
    (hash-ref! memories s
               (lambda ()
                 (define types (remove-duplicates (map ig-resource-type (ig-plan-resources (ig-server-plan (served-server s))))))
                 ;; a stored Bundle is one resource to a server; an in-memory source would unpack
                 ;; it into loose resources (a patient that exists only inside an example Bundle
                 ;; would be counted by a measure), so Bundles are left out of the reference
                 (define all (append* (for/list ([t (in-list types)] #:unless (equal? t "Bundle"))
                                        (with-handlers ([exn:fail? (lambda (_) '())]) (stored s t)))))
                 (cons all (resources->data-source all)))))
  (values (car hit) (cdr hit)))

;; differences : json json -> (listof String)   the facts one side alone states; what is made anew
;; at each run (an id, a time, a urn) masked on both
(define (differences a b)
  (define (masked v)
    (cond [(not (string? v)) v]
          [(regexp-match? #px"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+(Z|[+-][0-9:]+)$" v) "_"]
          [else (regexp-replace* #px"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}" v "_")]))
  (parameterize ([current-mask masked])
    (define la (lines a "")) (define lb (lines b ""))
    (append (map (lambda (l) (string-append "served only: " l)) (minus la lb))
            (map (lambda (l) (string-append "in process only: " l)) (minus lb la)))))

;; verdict : Served Call -> 'same | 'both-refuse | (list 'differs line) | (list 'refused-there cause) | (list 'raised-here message)
;; the law for one call: the served answer beside the in-process one
(define (verdict s c)
  (define here (in-process s c))
  (cond [(and (exn? here) (not (= (call-status c) 200))) 'both-refuse]
        [(exn? here) (list 'raised-here (exn-message here))]
        [(not (= (call-status c) 200)) (list 'refused-there (cause c))]
        [else (define d (differences (call-answer c) here))
              (if (null? d) 'same (list 'differs (car d)))]))

;; law : (listof Call) Served -> (listof (cons verdict-kind count))
(define (law s cs)
  (define vs (for/list ([c (in-list cs)]) (let ([v (verdict s c)]) (if (pair? v) (car v) v))))
  (for/list ([k (in-list '(same both-refuse differs refused-there raised-here))] #:when (memq k vs))
    (cons k (count (lambda (v) (eq? v k)) vs))))

;; ---- the walk, printed ---------------------------------------------------------------------------
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (when (null? args) (eprintf "usage: racket ecosystem/served.rkt <guide name> [--law] [kind …]\n") (exit 2))
  (define s (serve-guide (car args)))
  (unless s (eprintf "~a is not fetched (racket ecosystem/guides.rkt)\n" (car args)) (exit 1))
  (define plan (ig-server-plan (served-server s)))
  (printf "~a: ~a types served; ~a resources stored; ~a did not validate\n" (car args)
          (length (ig-plan-resources plan)) (served-loaded s) (length (served-listed s)))
  (for ([l (in-list (listed-causes s))]) (printf "    ~a x ~a   e.g. ~a\n" (cadr l) (car l) (caddr l)))
  (printf "  patients asked for: ~a\n" (patients s))
  (define law? (member "--law" args))
  (define asked (remove "--law" (cdr args)))
  (for ([k (in-list (if (null? asked) kinds (map string->symbol asked)))])
    (define t (current-inexact-milliseconds))
    (define cs (calls s k))
    (printf "  ~a: ~a of ~a answered 200 (~a ms a call)~a\n" k (count (lambda (c) (= (call-status c) 200)) cs) (length cs)
            (if (null? cs) 0 (round (/ (- (current-inexact-milliseconds) t) (length cs))))
            (if law? (format "; beside the operation in process: ~a" (law s cs)) ""))
    (for ([c (in-list (causes cs))]) (printf "    ~a x ~a\n" (cdr c) (car c))))
  (close-served! s))
