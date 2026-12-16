#lang racket/base

;;; tls-proxy.rkt — what a deployment puts in front of the server: TLS ended here, the request passed
;;; on to the plain-HTTP server with RFC 7239's `Forwarded: proto=https` added to its head, and the
;;; answer passed back as it comes. One request a connection, as the server answers.
;;;   racket tls-proxy.rkt <listen-port> <server-port> <cert.pem> <key.pem>
;;; Used to run Inferno's TLS tests against the toolkit's server; nothing in the server depends on it.

(require racket/tcp openssl racket/port)

;; head-end : bytes -> (or/c natural #f)   where the request head's blank line begins
(define (head-end bs)
  (define m (regexp-match-positions #rx#"\r\n\r\n" bs))
  (and m (caar m)))

;; read-head : input-port -> bytes   the bytes up to and including the head's blank line (or all, at EOF)
(define (read-head in)
  (let loop ([acc #""])
    (cond [(head-end acc) acc]
          [else (define b (read-bytes 1 in))
                (if (eof-object? b) acc (loop (bytes-append acc b)))])))

;; with-forwarded : bytes -> bytes   the head with `Forwarded: proto=https` before its blank line
(define (with-forwarded head)
  (define i (head-end head))
  (if i
      (bytes-append (subbytes head 0 i) #"\r\nForwarded: proto=https" (subbytes head i))
      head))

(define (serve-one tls-in tls-out server-port)
  (define-values (in out) (tcp-connect "127.0.0.1" server-port))
  (write-bytes (with-forwarded (read-head tls-in)) out)
  (flush-output out)
  ;; the rest of the request (its body) one way, the answer the other
  (define up (thread (lambda () (copy-port tls-in out) (close-output-port out))))
  (copy-port in tls-out)
  (flush-output tls-out)
  (kill-thread up)
  (close-input-port in)
  (close-output-port tls-out)
  (close-input-port tls-in))

(module+ main
  (define-values (listen-port server-port cert key)
    (apply values (vector->list (current-command-line-arguments))))
  (define ctx (ssl-make-server-context 'auto))
  (ssl-load-certificate-chain! ctx cert)
  (ssl-load-private-key! ctx key)
  (define listener (ssl-listen (string->number listen-port) 64 #t "127.0.0.1" ctx))
  (printf "tls-proxy: https://localhost:~a -> http://localhost:~a\n" listen-port server-port)
  (flush-output)
  (let loop ()
    (with-handlers ([exn:fail? (lambda (e) (eprintf "tls-proxy: ~a\n" (exn-message e)))])
      (define-values (in out) (ssl-accept listener))
      (thread (lambda ()
                (with-handlers ([exn:fail? (lambda (e) (eprintf "tls-proxy: ~a\n" (exn-message e)))])
                  (serve-one in out (string->number server-port))))))
    (loop)))
