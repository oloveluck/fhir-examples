#lang racket/base

;;; subscriptions-test.rkt — notifications as the Subscriptions R5 Backport guide publishes them
;;; (subscriptions.rkt). What is held:
;;;   - for the scenario read off each of the guide's seven R4 notification Bundles, this toolkit's
;;;     `notification` states the same facts, every one (as first measured six of the seven: the
;;;     seventh sends a second resource beside the focus, "additional context", not built then);
;;;   - what it builds is valid against the guide's own profiles of the notification Bundle and of
;;;     the status Parameters, by this toolkit's validator in the guide's package — and so are the
;;;     seven published Bundles (the validator refuses nothing of the guide's own);
;;;   - what the guide's three example Subscriptions ask for is read by the generated definitions
;;;     of its extensions.

(module+ test
  (require rackunit racket/list
           fhir/r4/schemas fhir/spec-package fhir/sd/sd-index fhir/conformance/validate
           fhir/subscriptions/notification
           (only-in fhir/subscriptions/backport/profiles
                    profile:backport-subscription-notification-r4 profile:backport-subscription-status-r4
                    profile:backport-subscription)
           "subscriptions.rkt")

  (define context (list (backport-package) (spec-package-path "hl7.fhir.r4.core.tgz")))
  ;; errors : resource profile-url -> (listof string)
  (define (errors resource profile)
    (parameterize ([current-sd-packages context])
      (for/list ([i (in-list (validate-issues resource #:profiles (list (resolve-sd-raw profile))))]
                 #:when (equal? (format "~a" (issue-severity i)) "error"))
        (format "~a: ~a" (issue-path i) (issue-msg i)))))

  (test-case "the seven published notifications, fact for fact"
    (check-equal? (for/list ([c (in-list (compared))]) (list (car c) (cadr c) (length (caddr c)) (length (cadddr c))))
                  '(("Bundle-r4-notification-empty" 24 0 0)
                    ("Bundle-r4-notification-error" 22 0 0)
                    ("Bundle-r4-notification-full-resource" 37 0 0)
                    ("Bundle-r4-notification-handshake" 19 0 0)
                    ("Bundle-r4-notification-heartbeat" 19 0 0)
                    ("Bundle-r4-notification-id-only" 26 0 0)
                    ("Bundle-r4-notification-multi-resource" 50 0 0))))

  (test-case "valid by the guide's own profiles: what is built, and what is published"
    (for ([p (in-list (published-notifications))])
      (define built (built-for (cdr p)))
      (check-equal? (errors built profile:backport-subscription-notification-r4) '() (car p))
      (check-equal? (errors (hash-ref (car (hash-ref built 'entry)) 'resource) profile:backport-subscription-status-r4) '() (car p))
      (check-equal? (errors (cdr p) profile:backport-subscription-notification-r4) '() (format "published ~a" (car p)))))

  (test-case "what the guide's example Subscriptions ask for"
    (define asked
      (for/list ([p (in-list (published-subscriptions))])
        (define s (subscribed-of (cdr p)))
        (check-true (backport-subscription? (cdr p)) (car p))
        (check-equal? (errors (cdr p) profile:backport-subscription) '() (car p))
        (list (car p) (subscribed-topic s) (subscribed-filters s) (subscribed-channel s) (subscribed-content s)
              (subscribed-heartbeat s) (subscribed-timeout s) (subscribed-max-count s))))
    (check-equal? (assoc "Subscription-subscription-admission" asked)
                  '("Subscription-subscription-admission" "http://hl7.org/SubscriptionTopic/admission"
                    ("Encounter?patient=Patient/123") "rest-hook" id-only 86400 60 20))
    (check-equal? (length asked) 3)))
