#lang racket/base

;;; subscriptions.rkt — topic-based subscription notifications beside the ones the Subscriptions R5
;;; Backport guide publishes (hl7.fhir.uv.subscriptions-backport.r4 1.1.0; the fhir repository's
;;; docs/ecosystem-alignment-plan.md, phase H).
;;;
;;;   racket ecosystem/subscriptions.rkt     each published notification beside the one this
;;;                                          toolkit builds for the same scenario
;;;
;;; The truth is the guide's package (fhir-spec/inputs/, in the fhir repository before any
;;; notification was built): its seven R4 notification Bundles — handshake, heartbeat, an event
;;; with empty, id-only and full-resource content, an error, an event with a second resource — and
;;; its three example Subscriptions.
;;;
;;; A Scenario is read OFF each published Bundle: the subscription, the notification's type, the
;;; events since the subscription started, each event (number, time, focus) and the resources that
;;; follow. This toolkit's `notification` (fhir/subscriptions/notification) is asked for that
;;; scenario, and the two Bundles are set beside each other fact by fact (facts.rkt). What the
;;; comparison holds is therefore the SHAPE — which parameters, in which order, under which keys;
;;; which entries, with which request and response — not a decision: the decision (which
;;; resource is an event) is a server's, and has no published oracle.
;;;
;;; Not compared, on both sides alike: a Bundle's and a Parameters' own `id` and the status
;;; entry's `fullUrl` (a uuid made at each notification), and narrative.

(require racket/contract racket/list racket/match racket/string
         fhir/package fhir/spec-package fhir/subscriptions/notification
         "facts.rkt")

(provide (contract-out
          ;; published-notifications : -> (listof (cons name Bundle))   the guide's R4 examples
          [published-notifications (-> (listof (cons/c string? hash?)))]
          [published-subscriptions (-> (listof (cons/c string? hash?)))]
          ;; built-for : Bundle -> Bundle   this toolkit's notification for the published one's scenario
          [built-for (-> hash? hash?)]
          ;; compared : -> (listof (list name same only-here only-there))   facts
          [compared (-> (listof (list/c string? exact-nonnegative-integer? (listof string?) (listof string?))))]
          [backport-package (-> path?)]))

(define (backport-package) (spec-package-path "inputs/hl7.fhir.uv.subscriptions-backport.r4-1.1.0.tgz"))

(define examples-box (box #f))
(define (examples)
  (or (unbox examples-box)
      (let-values ([(_manifest _resources examples) (read-package (backport-package))])
        (set-box! examples-box (sort examples string<? #:key car))
        (unbox examples-box))))

(define (named rx)
  (for/list ([e (in-list (examples))] #:when (regexp-match? rx (car e)))
    (cons (cadr (regexp-match #rx"([^/]+)[.]json$" (car e))) (cdr e))))
(define (published-notifications) (named #rx"Bundle-r4-notification-"))
(define (published-subscriptions) (named #rx"Subscription-"))

;; ---- a published Bundle's scenario --------------------------------------------------------------------
(define (parameters-of bundle) (hash-ref (hash-ref (car (hash-ref bundle 'entry)) 'resource) 'parameter))
(define (value p) (for/first ([(k v) (in-hash p)] #:when (regexp-match? #rx"^value" (symbol->string k))) v))
(define (parameter ps name) (for/first ([p (in-list ps)] #:when (equal? (hash-ref p 'name) name)) (value p)))

(define (built-for bundle)
  (define ps (parameters-of bundle))
  (define subscription (hash-ref (parameter ps "subscription") 'reference))
  (match-define (list _ base id) (regexp-match #rx"^(.*)/Subscription/([^/]+)$" subscription))
  (define resources
    (for/list ([e (in-list (cdr (hash-ref bundle 'entry)))] #:when (hash? (hash-ref e 'resource #f))) e))
  (define events
    (for/list ([p (in-list ps)] #:when (equal? (hash-ref p 'name) "notification-event"))
      (define parts (hash-ref p 'part))
      (define focus (let ([f (parameter parts "focus")]) (and f (hash-ref f 'reference))))
      ;; the event's resource: the entry the focus names, else a resource of that type and id alone
      (define entry (and focus (findf (lambda (e) (equal? (hash-ref e 'fullUrl #f) focus)) resources)))
      ;; what the event sends beside its focus: the entries its `additional-context` parts name
      (define additional
        (for*/list ([part (in-list parts)] #:when (equal? (hash-ref part 'name) "additional-context")
                    [e (in-value (findf (lambda (e) (equal? (hash-ref e 'fullUrl #f) (hash-ref (value part) 'reference))) resources))]
                    #:when e)
          (hash-ref e 'resource)))
      (event (string->number (parameter parts "event-number"))
             (parameter parts "timestamp")
             (cond [entry (hash-ref entry 'resource)]
                   [focus (match (regexp-match #rx"/([A-Za-z]+)/([^/]+)$" focus)
                            [(list _ type rid) (hasheq 'resourceType type 'id rid)])]
                   [else (hasheq 'resourceType "Resource" 'id "none")])
             (if (and entry (equal? (hash-ref (hash-ref entry 'request (hasheq)) 'method #f) "PUT")) 'update 'create)
             additional)))
  (define content
    (cond [(pair? resources) 'full-resource]
          [(for/or ([p (in-list ps)]) (and (equal? (hash-ref p 'name) "notification-event") (parameter (hash-ref p 'part) "focus"))) 'id-only]
          [else 'empty]))
  (notification (subscribed id (parameter ps "topic") '() (parameter ps "status") "rest-hook" #f '() #f content #f #f #f)
                (string->symbol (parameter ps "type"))
                #:base base
                #:timestamp (hash-ref bundle 'timestamp)
                #:events events
                #:events-since (string->number (parameter ps "events-since-subscription-start"))
                #:error (parameter ps "error")
                #:id (hash-ref (hash-ref (car (hash-ref bundle 'entry)) 'resource) 'id #f)))

;; ---- the two beside each other ----------------------------------------------------------------------
;; facts : Bundle -> (listof string)   without what is not compared
(define (facts bundle)
  (define (bare r) (if (hash? r) (hash-remove (hash-remove r 'text) 'id) r))
  (define entries
    (for/list ([e (in-list (hash-ref bundle 'entry))] [i (in-naturals)])
      (let* ([e (if (zero? i) (hash-remove e 'fullUrl) e)]
             [e (if (hash? (hash-ref e 'resource #f)) (hash-set e 'resource (if (zero? i) (bare (hash-ref e 'resource)) (hash-remove (hash-ref e 'resource) 'text))) e)])
        e)))
  (lines (hash-set (bare bundle) 'entry entries) "Bundle"))

(define (compared)
  (for/list ([p (in-list (published-notifications))])
    (define there (facts (cdr p)))
    (define here (facts (built-for (cdr p))))
    (list (car p) (shared here there) (minus here there) (minus there here))))

(module+ main
  (for ([c (in-list (compared))])
    (match-define (list name same only-here only-there) c)
    (printf "~a: ~a facts the same, ~a only here, ~a only there\n" name same (length only-here) (length only-there))
    (for ([f (in-list only-here)]) (printf "    here   ~a\n" (if (> (string-length f) 150) (substring f 0 150) f)))
    (for ([f (in-list only-there)]) (printf "    there  ~a\n" (if (> (string-length f) 150) (substring f 0 150) f)))))
