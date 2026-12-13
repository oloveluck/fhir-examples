#lang racket/base

;;; hooks.rkt — CDS Hooks over other people's rules: CDC's opioid prescribing decision support,
;;; called through its hooks, beside the responses its authors published. The fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase H.
;;;
;;;   racket ecosystem/hooks.rkt          the cases: how many, by hook and by plan, and what the
;;;                                       material holds that no page lists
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
         json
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
          [cdc-guide string?]))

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
