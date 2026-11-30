#lang racket/base

;;; serve.rkt — experiment B's FHIR R4 server over a session's store.
;;;
;;;   racket serve.rkt STORE RULES.tgz PROFILE_URL PORT     every write of an Observation held to the clinic's profile
;;;   racket serve.rkt STORE - - PORT                        a server that checks nothing (arm G0)
;;;
;;; A store-backed server of Patient and Observation with FHIR's interactions (read, search,
;;; create, update, delete, history). With the rules' package, a create or update of an
;;; Observation is validated as the toolkit's `stage` validates it — the resource's type, and
;;; the clinic's profile claimed for it — on the JSON as sent, and refused with 422 and the
;;; validator's issues (fhir-server's store/validated.rkt). A Bundle POSTed to the base is held the
;;; same way: when any Observation it would create or update breaks the profile, the whole Bundle
;;; is refused and nothing is written. (As first built a Bundle's entries were not validated; the
;;; general arm's tuner found it in its first iteration, and its tuning was run again after this.)
;;; Nothing else is checked.

(require racket/list racket/match racket/string
         fhir/r4/schemas
         (only-in fhir/store/fhir-sqlite open-fhir-store)
         (only-in fhir/store/serve make-store-app)
         (only-in fhir/store/validated write-json-of write-errors validation-outcome)
         (only-in fhir/conformance/validate issue-msg issue-path)
         (only-in fhir/capability/runtime app-repositories app-transaction app make-repository repository-read repository-vread
                  repository-create repository-update repository-delete repository-search repository-history repository-patch)
         (only-in fhir/http/server serve-app)
         (only-in fhir/spec-package spec-package-path))

(provide claiming held bundle-problems held-bundle)

;; claiming : jsexpr url -> jsexpr   the resource with the profile among those it claims
(define (claiming js url)
  (define meta (let ([m (hash-ref js 'meta #f)]) (if (hash? m) m (hasheq))))
  (define claimed (let ([p (hash-ref meta 'profile '())]) (if (list? p) p '())))
  (if (member url claimed) js (hash-set js 'meta (hash-set meta 'profile (append claimed (list url))))))

;; held : repository url packages -> repository   creates and updates validated against the profile
(define (held repo url packages)
  (define (checked write)
    (and write
         (lambda args
           (define js (claiming (write-json-of (last args)) url))
           (define errors (write-errors js packages))
           (if (null? errors) (apply write args) (validation-outcome js errors)))))
  (make-repository #:read (repository-read repo) #:vread (repository-vread repo)
                   #:create (checked (repository-create repo))
                   #:update (checked (repository-update repo))
                   #:delete (repository-delete repo) #:search (repository-search repo)
                   #:history (repository-history repo)
                   #:patch (repository-patch repo)))

;; bundle-problems : jsexpr url packages -> (listof string)   what is wrong with the Observations a
;; Bundle's entries would create or update, each said with its entry
(define (bundle-problems bundle url packages)
  (define entries (let ([es (hash-ref bundle 'entry '())]) (if (list? es) es '())))
  (for*/list ([(e i) (in-parallel entries (in-naturals))]
              #:when (hash? e)
              [r (in-value (hash-ref e 'resource #f))]
              [method (in-value (let ([q (hash-ref e 'request #f)]) (and (hash? q) (hash-ref q 'method #f))))]
              #:when (and (hash? r) (equal? (hash-ref r 'resourceType #f) "Observation") (member method '("POST" "PUT" #f)))
              [issue (in-list (write-errors (claiming r url) packages))])
    (format "Bundle.entry[~a] (Observation): ~a~a" i (if (issue-path issue) (format "~a: " (issue-path issue)) "") (issue-msg issue))))

;; held-bundle : (jsexpr -> jsexpr) url packages -> (jsexpr -> jsexpr)   a Bundle processed only when
;; every Observation it writes conforms
(define ((held-bundle process url packages) bundle)
  (define problems (bundle-problems bundle url packages))
  (unless (null? problems)
    (error (format "the Bundle was refused, and nothing was written: ~a" (string-join problems " | "))))
  (process bundle))

(module+ main
  (match-define (list store-file rules profile port) (vector->list (current-command-line-arguments)))
  (define core (spec-package-path "hl7.fhir.r4.core.tgz"))
  (define plain (make-store-app (open-fhir-store store-file) #:package core #:fhir-version "4.0.1" #:types '(Patient Observation)))
  (define served
    (if (equal? rules "-")
        plain
        (struct-copy app plain
                     [repositories (for/hash ([(type repo) (in-hash (app-repositories plain))])
                                     (values type (if (eq? type 'Observation) (held repo profile (list rules core)) repo)))]
                     [transaction (held-bundle (app-transaction plain) profile (list rules core))])))
  (void (serve-app served #:port (string->number port) #:host "127.0.0.1"))
  (printf "FHIR R4 server on http://127.0.0.1:~a\n" port)
  (flush-output)
  (sync never-evt))

(module+ test
  (require rackunit)
  (check-equal? (claiming (hasheq 'resourceType "Observation") "http://x/p")
                (hasheq 'resourceType "Observation" 'meta (hasheq 'profile '("http://x/p"))))
  (check-equal? (claiming (hasheq 'meta (hasheq 'profile '("http://x/p"))) "http://x/p") (hasheq 'meta (hasheq 'profile '("http://x/p")))))
