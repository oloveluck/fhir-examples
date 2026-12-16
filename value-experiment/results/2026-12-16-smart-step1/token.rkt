#lang racket/base
;; token.rkt PORT: a Backend Services token for client "inferno", the assertion signed with the ES384
;; key of Inferno's own (published) test JWK Set; prints the token response
(require json net/url net/uri-codec fhir/auth/jose)
(define port (vector-ref (current-command-line-arguments) 0))
(define keys (hash-ref (call-with-input-file (getenv "INFERNO_JWKS") read-json) 'keys))
(define key (for/first ([k keys] #:when (and (hash-ref k 'd #f) (equal? (hash-ref k 'alg #f) "ES384"))) k))
(define token-url (format "http://localhost:~a/token" port))
(define assertion (jws-sign (hasheq 'iss "inferno" 'sub "inferno" 'aud token-url 'exp (+ (current-seconds) 240)
                                    'jti (number->string (random 1000000000)))
                            key #:alg "ES384" #:kid (hash-ref key 'kid)))
(define in (post-pure-port (string->url token-url)
                           (string->bytes/utf-8 (alist->form-urlencoded (list (cons 'grant_type "client_credentials")
                                                                               (cons 'client_assertion_type "urn:ietf:params:oauth:client-assertion-type:jwt-bearer")
                                                                               (cons 'client_assertion assertion) (cons 'scope "system/*.rs"))))
                           '("Content-Type: application/x-www-form-urlencoded")))
(write-json (read-json in))
