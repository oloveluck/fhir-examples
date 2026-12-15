#lang racket/base

;;; us-core.rkt — experiment U (PROTOCOL.md, "U: US Core 8.0.0 served, judged by Inferno").
;;;
;;;   racket us-core.rkt load PORT          POST Inferno's reference data to a server on PORT
;;;   racket us-core.rkt score RESULT.json… what Inferno's JSON results say, each file a run
;;;
;;; Data definitions
;;;   A Result is one of Inferno's results (its JSON outputter): a hash with `result` (pass | fail |
;;;   skip | error | omit) and `test_id` for a test (`test_group_id` for a group).
;;;   A Tally is (hash result-string -> count).

(require racket/list racket/string racket/port json net/http-client)
(provide loaded run-tests tally tls-test? score)

(define here (let-values ([(d _n _x) (split-path (syntax-source #'here))]) d))
(define data-files '("uscore_bundle_patient_85.json" "uscore_bundle_patient_355.json"
                     "uscore_bundle_asserted-date.json" "uscore_group_1a.json"))

;; without-stop : jsexpr -> jsexpr   every `stop` key of a Period removed (PROTOCOL.md: entry 266 of
;; patient 355's bundle is the only one; FHIR's Period has start and end)
(define (without-stop js)
  (cond [(hash? js) (for/hasheq ([(k v) (in-hash js)] #:unless (eq? k 'stop)) (values k (without-stop v)))]
        [(list? js) (map without-stop js)]
        [else js]))

;; loaded : string -> jsexpr   a data file as POSTed
(define (loaded name)
  (define js (call-with-input-file (build-path here "data" name) read-json))
  (if (equal? name "uscore_bundle_patient_355.json")
      (hash-update js 'entry (lambda (es) (for/list ([e (in-list es)] [i (in-naturals)])
                                           (if (= i 266) (without-stop e) e))))
      js))

;; post : port path jsexpr -> (values status jsexpr-or-#f)
(define (post port path body)
  (define-values (line _h in)
    (http-sendrecv "127.0.0.1" path #:port port #:method "POST"
                   #:headers '("Content-Type: application/fhir+json" "Accept: application/fhir+json"
                               "Authorization: Bearer SAMPLE_TOKEN")
                   #:data (jsexpr->bytes body)))
  (define text (port->bytes in))
  (values (string->number (cadr (regexp-match #px"^HTTP/[0-9.]+ ([0-9]{3})" (bytes->string/latin-1 line))))
          (with-handlers ([exn:fail? (lambda (_) #f)]) (bytes->jsexpr text))))

;; load! : port -> (listof (list file status entries-2xx))   each file to the server: a Bundle to
;; `/`, a resource created at its type
(define (load! port)
  (for/list ([f (in-list data-files)])
    (define js (loaded f))
    (define type (hash-ref js 'resourceType))
    (define-values (status answer)
      (if (equal? type "Bundle") (post port "/" js) (post port (string-append "/" type) js)))
    (list f status
          (for/sum ([e (in-list (if (hash? answer) (hash-ref answer 'entry '()) '()))])
            (if (regexp-match? #rx"^2" (hash-ref (hash-ref e 'response (hasheq)) 'status "")) 1 0)))))

;; run-tests : (listof Result) -> (listof Result)   the tests, not the groups
(define (run-tests results) (filter (lambda (r) (hash-ref r 'test_id #f)) results))

;; tls-test? : Result -> boolean   a test about TLS (PROTOCOL.md: every arm is served over http)
(define (tls-test? r)
  (regexp-match? #rx"tls" (string-downcase (format "~a ~a" (hash-ref r 'test_id "") (hash-ref r 'result_message "")))))

;; tally : (listof Result) -> Tally
(define (tally rs)
  (for/fold ([t (hash)]) ([r (in-list rs)]) (hash-update t (hash-ref r 'result) add1 0)))

;; score : path -> (values Tally (listof Result))   a run's tests, TLS left out, and the TLS ones
(define (score file)
  (define tests (run-tests (call-with-input-file file read-json)))
  (define-values (tls rest) (partition tls-test? tests))
  (values (tally rest) tls))

(module+ main
  (define args (current-command-line-arguments))
  (case (and (> (vector-length args) 0) (vector-ref args 0))
    [("load") (for ([row (in-list (load! (string->number (vector-ref args 1))))])
                (printf "~a: ~a, ~a entries 2xx\n" (car row) (cadr row) (caddr row)))]
    [("score") (for ([f (in-vector args 1)])
                 (define-values (t tls) (score f))
                 (printf "~a: ~a of ~a passed ~s; ~a TLS test(s) left out\n" f (hash-ref t "pass" 0)
                         (for/sum ([v (in-hash-values t)]) v) t (length tls)))]
    [else (eprintf "usage: racket us-core.rkt load PORT | score RESULT.json…\n") (exit 2)]))

(module+ test
  (require rackunit)
  (define b (loaded "uscore_bundle_patient_355.json"))
  ;; one element, of one entry, removed: nothing else changes
  (define raw (call-with-input-file (build-path here "data" "uscore_bundle_patient_355.json") read-json))
  (check-equal? (length (hash-ref b 'entry)) (length (hash-ref raw 'entry)))
  (check-equal? (for/sum ([e (hash-ref b 'entry)] [r (hash-ref raw 'entry)]) (if (equal? e r) 0 1)) 1)
  (check-false (regexp-match? #rx"\"stop\"" (jsexpr->string (list-ref (hash-ref b 'entry) 266))))
  (check-true (tls-test? (hasheq 'test_id "x" 'result_message "Server did not support any allowed TLS versions.")))
  (check-equal? (tally (list (hasheq 'result "pass") (hasheq 'result "skip") (hasheq 'result "pass")))
                (hash "pass" 2 "skip" 1)))
