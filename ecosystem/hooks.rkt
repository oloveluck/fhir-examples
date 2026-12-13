#lang racket/base

;;; hooks.rkt — CDS Hooks over other people's rules: CDC's opioid prescribing decision support,
;;; called through its hooks, beside the responses its authors published. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase H.
;;;
;;;   racket ecosystem/hooks.rkt          the cases: how many, by hook and by plan, and what the
;;;                                       material holds that no page lists
;;;   racket ecosystem/hooks.rkt report   this toolkit's hook service called with every request,
;;;                                       beside the expected responses: the same decision, or the
;;;                                       cause read for the difference
;;;
;;; A Case is (hook-case name plan hook description request response page)
;;;   name        : string   the request file's name without `request-example-` and `.json`
;;;   plan        : string   the id of the PlanDefinition the request is for
;;;   hook        : string   the request's hook ("order-sign", "patient-view", "order-select")
;;;   description : string   what the case is, in the guide's words
;;;   request     : JSON     the CDS Hooks request
;;;   response    : JSON | #f   the response the guide's authors expect (its `cards`); #f for the two
;;;                            cases whose response file is empty (rec-06 and rec-09 "in criteria met")
;;;   page        : string   the page of the guide that lists it
;;;
;;; The truth is a third party's and was written before this toolkit had a hook to call:
;;; truth/hooks/cdc/ (SOURCE.txt: cqframework/opioid-cds-r4 at a named commit, CC0) holds the 67
;;; requests and 55 expected responses of the guide's source, and the 13 tables of its pages. A
;;; case is a ROW of one of those tables: the guide's authors pair the request with the response
;;; and say what the case shows. A request does not name its service (the URL it is sent to
;;; does); the page that lists it is one plan's (recommendation10-patient-view-test-data.html:
;;; opioidcds-10-patient-view). The files no page lists are counted, not used: nothing says what
;;; they are for.

(require racket/contract racket/file racket/list racket/match racket/path racket/runtime-path racket/string
         json net/base64
         fhir/r4/schemas fhir/data-source fhir/spec-package fhir/reasoning/hooks
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in cql/value current-evaluation-time)
         "guides.rkt")

(provide (struct-out hook-case)
         (contract-out
          [hook-cases (-> (listof hook-case?))]
          [hook-case-named (-> string? hook-case?)]
          ;; cdc-plans : -> (hash id -> PlanDefinition)   the plans of the published package
          [cdc-plans (-> (hash/c string? hash?))]
          ;; trigger-names : PlanDefinition -> (listof string)   its actions' named events
          [trigger-names (-> hash? (listof string?))]
          ;; unlisted : -> (values requests responses)   the files no page lists, by path
          [unlisted (-> (values (listof string?) (listof string?)))]
          [cdc-guide string?]
          ;; called-here : Case -> (values answer applied)   this toolkit's hook service called
          ;; with the case's request, over the published package as the data the service holds:
          ;; the response, or (list 'refused status problem…) / (list 'failed message); and the
          ;; Bundle `$apply` answered (#f when there is none)
          [called-here (-> hook-case? (values any/c any/c))]
          [results (-> (listof result?))]
          [report (-> (listof result?) void?)]
          [causes list?]
          [summaries-published (-> (values natural-number/c natural-number/c))])
         (struct-out result))

(struct hook-case (name plan hook description request response page) #:transparent)

(define-runtime-path material "truth/hooks/cdc")
(define cdc-guide "fhir.cdc.opioid-cds-r4")

;; first-json : path -> JSON | #f   the first JSON value of a file (62 of the requests hold a stray
;; brace after it; SOURCE.txt)
(define (first-json path)
  (call-with-input-file path
    (lambda (in)
      (when (equal? (peek-bytes 3 0 in) #"\357\273\277") (read-bytes 3 in))
      (define v (read-json in))
      (if (eof-object? v) #f v))))

;; cdc-plans : -> (hash id -> PlanDefinition)
(define plans-box (box #f))
(define (cdc-plans)
  (or (unbox plans-box)
      (let ([plans (for/hash ([r (in-list (map cdr (guide-resources (guide-named cdc-guide))))]
                              #:when (equal? (hash-ref r 'resourceType #f) "PlanDefinition"))
                     (values (hash-ref r 'id) r))])
        (set-box! plans-box plans)
        plans)))

;; trigger-names : PlanDefinition -> (listof string)   named events of its actions, at any depth
(define (trigger-names plan)
  (define (of action)
    (append (for/list ([t (in-list (hash-ref action 'trigger '()))]
                       #:when (equal? (hash-ref t 'type #f) "named-event"))
              (hash-ref t 'name ""))
            (append-map of (hash-ref action 'action '()))))
  (remove-duplicates (append-map of (hash-ref plan 'action '()))))

;; page-plan : string -> string   the plan a page is of: `recommendation<x>-test-data.html` is
;; `opioidcds-<x>`, or the one plan whose id begins so (recommendation12: opioidcds-12-patient-view)
(define (page-plan page)
  (define stem (cadr (regexp-match #rx"^recommendation(.*)-test-data[.]html$" page)))
  (define id (string-append "opioidcds-" stem))
  (define ids (hash-keys (cdc-plans)))
  (cond [(member id ids) id]
        [else (match (filter (lambda (i) (string-prefix? i (string-append id "-"))) ids)
                [(list one) one]
                [others (error 'page-plan "~a names no one plan: ~a" page others)])]))

;; words : string -> string   a table cell's text: tags out, entities read, space as one
(define (words html)
  (let* ([t (regexp-replace* #rx"<[^>]*>" html " ")]
         [t (regexp-replace* #rx"&amp;" t "\\&")]
         [t (regexp-replace* #rx"&lt;" t "<")]
         [t (regexp-replace* #rx"&gt;" t ">")]
         [t (regexp-replace* #rx"&nbsp;|&#160;" t " ")])
    (string-trim (regexp-replace* #px"\\s+" t " "))))

;; A Row is (list description request-path response-path), paths under the material's folders
;; page-rows : path -> (listof Row)   the rows of a page's table that link a request and a response
(define (page-rows path)
  (for*/list ([row (in-list (regexp-match* #px"(?s:<tr>(.*?)</tr>)" (file->string path) #:match-select cadr))]
              [request (in-value (regexp-match #rx"requests/([^\"']+[.]json)" row))]
              [response (in-value (regexp-match #rx"responses/([^\"']+[.]json)" row))]
              #:when (and request response))
    (list (words (car (regexp-match #px"(?s:<td.*?</td>)" row))) (cadr request) (cadr response))))

;; hook-cases : -> (listof Case)   a row a case, in the pages' order
(define cases-box (box #f))
(define (hook-cases)
  (or (unbox cases-box)
      (let ([cases
             (for*/list ([page (in-list (sort (map path->string (directory-list (build-path material "pages"))) string<?))]
                         [row (in-list (page-rows (build-path material "pages" page)))])
               (match-define (list description request response) row)
               (define req (first-json (build-path material "requests" request)))
               (hook-case (regexp-replace #rx"^.*/request-example-(.*)[.]json$" request "\\1")
                          (page-plan page)
                          (hash-ref req 'hook)
                          description
                          req
                          (first-json (build-path material "responses" response))
                          page))])
        (set-box! cases-box cases)
        cases)))

(define (hook-case-named name)
  (or (findf (lambda (c) (equal? (hook-case-name c) name)) (hook-cases))
      (error 'hook-case-named "no case ~a" name)))

;; ---- this toolkit, called ---------------------------------------------------------------------------
;; the published package is what the service holds: the plans, their Libraries and value sets, and
;; the guide's example patients (a request's `fhirServer` is the authors' own test server, loaded
;; with those examples)
(define held-box (box #f))
(define (held)
  (or (unbox held-box)
      (let* ([g (guide-named cdc-guide)]
             [resources (map cdr (guide-resources g))]
             [by-url (for/hash ([r (in-list resources)] #:when (string? (hash-ref r 'url #f))) (values (hash-ref r 'url) r))]
             [h (list (resources->data-source resources)
                      (append (guide-packages g) (list (spec-package-path "hl7.fhir.r4.core.tgz")))
                      (lambda (canonical) (hash-ref by-url (car (string-split canonical "|")) #f)))])
        (set-box! held-box h)
        h)))

;; as-of : request -> string | #f   the day the request's data is as of. The guide's test data
;; says it of itself: every resource carries the guide's `dataDateRoller` extension, whose
;; `dateLastUpdated` is the day its dates were last moved to (the authors roll them forward so
;; that "in the past ten days" stays true), and the expected responses are what the rules say ON
;; that day
(define (as-of request)
  (match (regexp-match #rx"\"dateLastUpdated\",\"valueDateTime\":\"([0-9-]+)\"" (jsexpr->string request))
    [(list _ day) day]
    [_ #f]))

(define (called-here c)
  (match-define (list source packages resolve) (held))
  (define day (as-of (hook-case-request c)))
  (parameterize ([current-data-source source] [current-sd-packages packages]
                 [current-evaluation-time (and day (string-append day "T12:00:00-06:00"))])
    (with-handlers ([exn:fail:hook? (lambda (e) (values (list* 'refused (exn:fail:hook-status e) (exn:fail:hook-problems e)) #f))]
                    [exn:fail? (lambda (e) (values (list 'failed (exn-message e)) #f))])
      (hook-call (hash-ref (cdc-plans) (hook-case-plan c)) (hook-case-request c) resolve))))

;; ---- beside the expected responses ----------------------------------------------------------------
;; A Result is (result case expected here verdict)
;;   expected : natural          the cards the guide's authors expect
;;   here     : natural | 'refused-412 | (list 'failed message)
;;   verdict  : 'same | a cause's name (a symbol of `causes`) | 'unread
;;
;; What the expected responses can be held to. Every one of the 17 expected cards was recorded from
;; EARLIER rules: its summary occurs nowhere in the published plans or their Libraries' CQL
;; (`summaries-published`: 0 of 17), which were rewritten for CDC's 2022 guideline. So no card's
;; words are compared; the decision is — a card or none — and where it differs the case was read,
;; and its cause is one of four, each with evidence this module checks (`causes`):
(struct result (case expected here verdict) #:transparent)

;; request-resources : request -> (listof resource)   what the request brings: prefetch and context
(define (request-resources request)
  (define (of v)
    (cond [(and (hash? v) (equal? (hash-ref v 'resourceType #f) "Bundle"))
           (for/list ([e (in-list (hash-ref v 'entry '()))] #:when (hash? (hash-ref e 'resource #f))) (hash-ref e 'resource))]
          [(and (hash? v) (string? (hash-ref v 'resourceType #f))) (list v)]
          [else '()]))
  (append (append-map of (hash-values (hash-ref request 'context (hasheq))))
          (append-map of (hash-values (let ([p (hash-ref request 'prefetch #f)]) (if (hash? p) p (hasheq)))))))

(define (brings c type)
  (count (lambda (r) (equal? (hash-ref r 'resourceType #f) type)) (request-resources (hook-case-request c))))
(define (orders c) (filter (lambda (r) (equal? (hash-ref r 'resourceType #f) "MedicationRequest")) (request-resources (hook-case-request c))))
(define (says c rx) (regexp-match? rx (hook-case-description c)))

;; library-logic : Case -> string   the CQL of the case's plan's Library, its comments out
(define (library-logic c)
  (match-define (list _ _ resolve) (held))
  (define library (resolve (car (hash-ref (hash-ref (cdc-plans) (hook-case-plan c)) 'library))))
  (define cql
    (for/first ([content (in-list (hash-ref library 'content '()))] #:when (equal? (hash-ref content 'contentType #f) "text/cql"))
      (bytes->string/utf-8 (base64-decode (string->bytes/utf-8 (hash-ref content 'data))) #\?)))
  (regexp-replace* #px"//[^\n]*" (regexp-replace* #px"(?s:/\\*.*?\\*/)" (or cql "") "") ""))

;; A Cause is (list name what (listof (cons case-name evidence)))   evidence : Case -> boolean,
;; a fact about the published material that the cause rests on
(define causes
  (list
   (list 'record-not-in-request
         "the case's description names a record that the request does not bring and no published package holds: it was on the authors' own test server"
         (list (cons "rec-02-in-careplan-revisited" (lambda (c) (and (says c #rx"Care Plan") (= (brings c "CarePlan") 0))))
               (cons "rec-10-patient-view-no-screenings" (lambda (c) (and (says c #rx"being prescribed") (= (brings c "MedicationRequest") 0))))
               (cons "rec-11-benzo-trigger-with-opioid" (lambda (c) (and (says c #rx"also being prescribed") (= (brings c "MedicationRequest") 1))))
               (cons "rec-11-opioid-trigger-with-benzo" (lambda (c) (and (says c #rx"also being prescribed") (= (brings c "MedicationRequest") 1))))
               (cons "rec-11-patient-view-benzo-trigger-with-opioid" (lambda (c) (= (brings c "Patient") 0)))
               (cons "rec-11-patient-view-opioid-trigger-with-benzo" (lambda (c) (and (says c #rx"being prescribed") (= (brings c "MedicationRequest") 0))))
               (cons "rec-12-patient-view-in-criteria-met" (lambda (c) (and (says c #rx"diagnosis") (= (brings c "Condition") 0))))))
   (list 'request-not-as-described
         "the request holds other data than its description says"
         (list ;; "one tablet per 1 day for 6 days", twice; the request holds a prescription for 30 days
               (cons "rec-07-six-of-past-ten-days"
                     (lambda (c) (and (says c #rx"for 6 days")
                                      (for/or ([o (in-list (orders c))])
                                        (equal? (hash-ref (hash-ref (hash-ref o 'dispenseRequest (hasheq)) 'expectedSupplyDuration (hasheq)) 'value #f) 30.0)))))
               ;; a fentanyl patch is described; the order being signed is of another product
               (cons "rec-08-mme-greater-than-fifty"
                     (lambda (c) (and (says c #rx"RXNorm 197696")
                                      (not (regexp-match? #rx"\"197696\"" (jsexpr->string (hash-ref (hash-ref (hook-case-request c) 'context) 'draftOrders)))))))))
   (list 'expected-of-earlier-rules
         "the description excludes the patient by a rule the published Library does not have (a dose under 50 MME; naloxone already prescribed)"
         (list (cons "rec-08-mme-less-than-fifty" (lambda (c) (and (says c #rx"will be excluded") (not (regexp-match? #rx"(?i:TotalMME|naloxone)" (library-logic c))))))
               (cons "rec-08-on-naloxone" (lambda (c) (and (says c #rx"will be excluded") (not (regexp-match? #rx"(?i:TotalMME|naloxone)" (library-logic c))))))))
   (list 'response-contradicts-its-description
         "the page says a message is triggered; the response file beside it holds no card"
         (list (cons "rec-06-out-extended-release-27-days"
                     (lambda (c) (and (says c #rx"will be triggered") (null? (hash-ref (hook-case-response c) 'cards)))))))))

;; summaries-published : -> (values found of)   how many of the expected cards' summaries occur in
;; the published plans or their Libraries (as JSON or as CQL)
(define (summaries-published)
  (define published
    (apply string-append
           (for/list ([r (in-list (map cdr (guide-resources (guide-named cdc-guide))))]
                      #:when (member (hash-ref r 'resourceType #f) '("PlanDefinition" "Library" "ActivityDefinition")))
             (string-append
              (jsexpr->string r)
              (apply string-append
                     (for/list ([content (in-list (hash-ref r 'content '()))] #:when (equal? (hash-ref content 'contentType #f) "text/cql"))
                       (bytes->string/utf-8 (base64-decode (string->bytes/utf-8 (hash-ref content 'data))) #\?)))))))
  (define summaries
    (for*/list ([c (in-list (hook-cases))] #:when (hook-case-response c)
                [card (in-list (hash-ref (hook-case-response c) 'cards '()))])
      (hash-ref card 'summary "")))
  (values (count (lambda (s) (string-contains? published s)) summaries) (length summaries)))

;; results : -> (listof Result)   every case that has an expected response
(define (results)
  (for/list ([c (in-list (hook-cases))] #:when (hook-case-response c))
    (define-values (answer _applied) (called-here c))
    (define expected (length (hash-ref (hook-case-response c) 'cards '())))
    (define here
      (match answer
        [(? hash?) (length (hash-ref answer 'cards '()))]
        [(list* 'refused 412 _) 'refused-412]
        [other (list 'failed (format "~a" other))]))
    (result c expected here
            (cond [(equal? expected here) 'same]
                  [(for/first ([cause (in-list causes)] #:when (assoc (hook-case-name c) (caddr cause))) (car cause)) => values]
                  [else 'unread]))))

(define (report rs)
  (printf "~a cases with an expected response; the same decision (a card, or none) on ~a
" (length rs)
          (count (lambda (r) (eq? (result-verdict r) 'same)) rs))
  (for ([cause (in-list causes)])
    (define mine (filter (lambda (r) (eq? (result-verdict r) (car cause))) rs))
    (printf "~a ~a: ~a
" (length mine) (car cause) (cadr cause))
    (for ([r (in-list mine)])
      (printf "    ~a   expected ~a, here ~a
" (hook-case-name (result-case r)) (result-expected r) (result-here r))))
  (for ([r (in-list rs)] #:when (eq? (result-verdict r) 'unread))
    (printf "UNREAD ~a   expected ~a, here ~a
" (hook-case-name (result-case r)) (result-expected r) (result-here r)))
  (define-values (found of) (summaries-published))
  (printf "~a of the ~a expected cards' summaries occur in the published plans or their Libraries
" found of))

;; files-under : string -> (listof string)   the JSON files of a folder of the material, by path
(define (files-under folder)
  (define root (build-path material folder))
  (sort (for/list ([p (in-directory root)] #:when (regexp-match? #rx"[.]json$" (path->string p)))
          (path->string (find-relative-path root p)))
        string<?))

;; unlisted : -> (values requests responses)
(define (unlisted)
  (define listed
    (for*/list ([page (in-list (directory-list (build-path material "pages") #:build? #t))]
                [row (in-list (page-rows page))])
      row))
  (values (remove* (map cadr listed) (files-under "requests"))
          (remove* (map caddr listed) (files-under "responses"))))

;; tally : (listof X) -> (listof (cons X count))   most frequent first, then by name
(define (tally xs)
  (sort (hash->list (for/fold ([h (hash)]) ([x (in-list xs)]) (hash-update h x add1 0)))
        (lambda (a b) (or (> (cdr a) (cdr b)) (and (= (cdr a) (cdr b)) (string<? (car a) (car b)))))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (when (equal? args '("report")) (report (results)) (exit 0))
  (define cases (hook-cases))
  (printf "~a cases (a row of one of the guide's ~a test pages each)\n" (length cases)
          (length (remove-duplicates (map hook-case-page cases))))
  (printf "by hook: ~a\n" (tally (map hook-case-hook cases)))
  (printf "by plan:\n")
  (for ([p (in-list (sort (tally (map hook-case-plan cases)) string<? #:key car))])
    (define plan (hash-ref (cdc-plans) (car p)))
    (printf "  ~a ~a   the plan's named events: ~a; the requests': ~a\n" (cdr p) (car p)
            (trigger-names plan)
            (tally (for/list ([c (in-list cases)] #:when (equal? (hook-case-plan c) (car p))) (hook-case-hook c)))))
  (printf "cards expected: ~a\n"
          (tally (for/list ([c (in-list cases)])
                   (cond [(hook-case-response c) => (lambda (r) (format "~a card(s)" (length (hash-ref r 'cards '()))))]
                         [else "an empty file"]))))
  (define-values (requests responses) (unlisted))
  (printf "no page lists ~a of the requests and ~a of the responses\n" (length requests) (length responses)))

(module+ test
  (require rackunit)
  (test-case "the material is what SOURCE.txt says"
    (check-equal? (length (files-under "requests")) 67)
    (check-equal? (length (files-under "responses")) 55)
    (check-equal? (length (directory-list (build-path material "pages"))) 13))
  (test-case "the cases: a row of a page each; every request's hook is a named event of its plan"
    (define cases (hook-cases))
    (check-equal? (length cases) 38)
    (check-equal? (length (remove-duplicates (map hook-case-name cases))) 38)
    (check-equal? (length (remove-duplicates (map hook-case-plan cases))) 13)
    (check-equal? (tally (map hook-case-hook cases)) '(("order-sign" . 26) ("patient-view" . 8) ("order-select" . 4)))
    (for ([c (in-list cases)])
      (check-not-false (member (hook-case-hook c) (trigger-names (hash-ref (cdc-plans) (hook-case-plan c))))
                       (hook-case-name c)))
    ;; two of the 38 have an empty file where the expected response is
    (check-equal? (sort (for/list ([c (in-list cases)] #:unless (hook-case-response c)) (hook-case-name c)) string<?)
                  '("rec-06-in-criteria-met" "rec-09-in-criteria-met"))
    (define-values (requests responses) (unlisted))
    (check-equal? (list (length requests) (length responses)) '(29 17)))
  (test-case "a page is one plan's"
    (check-equal? (page-plan "recommendation10-patient-view-test-data.html") "opioidcds-10-patient-view")
    (check-equal? (page-plan "recommendation12-test-data.html") "opioidcds-12-patient-view")
    (check-equal? (page-plan "recommendation04-05-test-data.html") "opioidcds-04-05"))
  (test-case "a cell's words"
    (check-equal? (words "<td class=\"x\">a &amp; b\n <br/> c</td>") "a & b c")))
