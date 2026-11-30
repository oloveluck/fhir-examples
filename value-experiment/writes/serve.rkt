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
;;; validator's issues (fhir-server's store/validated.rkt). Nothing else is checked.

(require racket/list racket/match
         fhir/r4/schemas
         (only-in fhir/store/fhir-sqlite open-fhir-store)
         (only-in fhir/store/serve make-store-app)
         (only-in fhir/store/validated write-json-of write-errors validation-outcome)
         (only-in fhir/capability/runtime app-repositories app make-repository repository-read repository-vread
                  repository-create repository-update repository-delete repository-search repository-history repository-patch)
         (only-in fhir/http/server serve-app)
         (only-in fhir/spec-package spec-package-path))

(provide claiming held)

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

(module+ main
  (match-define (list store-file rules profile port) (vector->list (current-command-line-arguments)))
  (define core (spec-package-path "hl7.fhir.r4.core.tgz"))
  (define plain (make-store-app (open-fhir-store store-file) #:package core #:fhir-version "4.0.1" #:types '(Patient Observation)))
  (define served
    (if (equal? rules "-")
        plain
        (struct-copy app plain
                     [repositories (for/hash ([(type repo) (in-hash (app-repositories plain))])
                                     (values type (if (eq? type 'Observation) (held repo profile (list rules core)) repo)))])))
  (void (serve-app served #:port (string->number port) #:host "127.0.0.1"))
  (printf "FHIR R4 server on http://127.0.0.1:~a\n" port)
  (flush-output)
  (sync never-evt))

(module+ test
  (require rackunit)
  (check-equal? (claiming (hasheq 'resourceType "Observation") "http://x/p")
                (hasheq 'resourceType "Observation" 'meta (hasheq 'profile '("http://x/p"))))
  (check-equal? (claiming (hasheq 'meta (hasheq 'profile '("http://x/p"))) "http://x/p") (hasheq 'meta (hasheq 'profile '("http://x/p")))))
