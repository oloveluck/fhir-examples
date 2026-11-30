#lang racket/base

;;; arms.rkt — what the arms of experiments B and C share (PROTOCOL.md, "B and C are run").
;;;
;;; Every arm is one process of tools (agent-bench/tool-server.rkt) and nothing else: no shell, no
;;; built-in tool, a system prompt of one sentence, the session ended by a hook when the arm's
;;; `finish` has answered a line that begins "done:". Here: the workspace's own verbs as a
;;; procedure (the language arms call them as the product ships them), a store made from records,
;;; a FHIR server as a process, an MCP configuration and the hook, and a session's calls and
;;; answers read back from its transcript (what a tuner is shown).

(require racket/contract racket/file racket/list racket/string racket/port racket/system racket/runtime-path racket/tcp json
         (only-in "../agent-bench/run-agent.rkt" run-item read-json-file write-json-file))

(provide
 (contract-out
  ;; workspace-verbs : dir -> (values hub (name args -> string))   the workspace in dir opened, and
  ;; its verbs by name: the text a verb answers; what the caller got wrong is raised (exn:fail:user)
  [workspace-verbs (-> path-string? (values any/c (-> string? hash? string?)))]
  ;; make-store! : file store -> void   the records of an .ndjson file loaded into a new store
  ;; (FHIR R4, indexed with the core search parameters); nothing when the store is there
  [make-store! (-> path-string? path-string? void?)]
  ;; free-port : -> port number   one nothing listens on now
  [free-port (-> exact-positive-integer?)]
  ;; start-server : (listof string) -> (values base stop)   a FHIR server started by the command's
  ;; words (the last being its port's place: the port is appended), ready when its banner is out
  [start-server (-> (listof string?) (values string? (-> void?)))]
  ;; mcp-config : name command (listof string) -> string   an MCP configuration of one server
  [mcp-config (-> string? string? (listof string?) string?)]
  ;; stop-settings : name -> string   settings whose hook ends the session when the server's
  ;; `finish` tool answers "done:"
  [stop-settings (-> string? string?)]
  ;; session : id prompt dir model server-name mcp [#:prepare] [#:env] -> Record   one agent, the
  ;; server's tools alone, at most `max-calls` calls of the model
  [session (->* (string? string? path-string? string? string? string?)
                (#:prepare (or/c #f (-> any)) #:env (listof (cons/c string? string?)))
                hash?)]
  ;; transcript : session-id -> (listof (cons call answer))   each tool call of a session as text
  ;; with what it answered (cut at 3,000 characters)
  [transcript (-> (or/c string? #f) (listof (cons/c string? string?)))]
  [max-calls exact-positive-integer?]
  [one-sentence string?]))

(define max-calls 40)
(define one-sentence "You carry out one task in a clinic's records with the tools you are given, following the instructions you are given with it.")

(define (workspace-verbs dir)
  (define open-hub (dynamic-require 'fhir/mcp/workspace 'open-hub))
  (define with-hub (dynamic-require 'fhir/mcp/workspace 'with-hub))
  (define workspace-tools (dynamic-require 'fhir/mcp/verbs 'workspace-tools))
  (define tool->jsexpr (dynamic-require 'fhir/mcp/tools 'tool->jsexpr))
  (define call-tool (dynamic-require 'fhir/mcp/tools 'call-tool))
  (define h (parameterize ([current-directory dir]) (open-hub dir)))
  (define tools (for/hash ([t (in-list (workspace-tools h))]) (values (hash-ref (tool->jsexpr t) 'name) t)))
  (values h
          (lambda (name args)
            (define-values (answered error?)
              (parameterize ([current-directory dir]) (with-hub h (lambda () (call-tool (hash-ref tools name) args)))))
            (if error? (raise-user-error answered) answered))))

(define (make-store! records store)
  (unless (file-exists? store)
    (define dir (make-temporary-directory "records-~a"))
    (copy-file records (build-path dir "records.ndjson"))
    (define out (with-output-to-string
                  (lambda ()
                    (parameterize ([current-error-port (current-output-port)])
                      (system* (find-executable-path "raco") "fhir-server" "load" (path->string (path->complete-path store))
                               (path->string dir) "--fhir-version" "4.0.1")))))
    (delete-directory/files dir)
    (unless (file-exists? store) (error 'make-store! "no store was made from ~a: ~a" records out))))

(define (free-port)
  (define l (tcp-listen 0 1 #t "127.0.0.1"))
  (define-values (_h port _rh _rp) (tcp-addresses l #t))
  (tcp-close l)
  port)

(define (start-server words)
  (define port (free-port))
  (define log (make-temporary-file "server-~a.log"))
  (define-values (proc _o _i _e)
    (call-with-output-file log #:exists 'truncate
      (lambda (out)
        (parameterize ([subprocess-group-enabled #t])
          (apply subprocess out #f 'stdout (find-executable-path (car words)) (append (cdr words) (list (number->string port))))))))
  (define (stop) (subprocess-kill proc #t) (sync proc) (when (file-exists? log) (delete-file log)))
  (let wait ([n 0])
    (cond [(regexp-match? #rx"http://" (file->string log)) (void)]
          [(or (> n 600) (not (eq? (subprocess-status proc) 'running)))
           (define said (file->string log))
           (stop)
           (error 'start-server "the server did not start: ~a" said)]
          [else (sleep 0.05) (wait (add1 n))]))
  (values (format "http://127.0.0.1:~a" port) stop))

(define (mcp-config name command args)
  (jsexpr->string (hasheq 'mcpServers (hasheq (string->symbol name) (hasheq 'command command 'args args)))))

(define-runtime-path stop-hook "stop-when-done.sh")
(define (stop-settings name)
  (jsexpr->string
   (hasheq 'hooks (hasheq 'PostToolUse (list (hasheq 'matcher (format "mcp__~a__finish" name)
                                                      'hooks (list (hasheq 'type "command" 'command (path->string stop-hook)))))))))

(define (session id prompt dir model name mcp #:prepare [prepare #f] #:env [env '()])
  (run-item id prompt dir model (list (format "mcp__~a" name))
            #:prepare prepare #:env env #:builtin '() #:mcp mcp #:settings (stop-settings name)
            #:system one-sentence #:max-turns max-calls #:timeout 900))

;; transcript-file : session-id -> path | #f
(define (transcript-file session)
  (define projects (build-path (find-system-path 'home-dir) ".claude" "projects"))
  (and session (directory-exists? projects)
       (for*/first ([d (in-list (directory-list projects #:build? #t))]
                    [f (in-value (build-path d (string-append session ".jsonl")))]
                    #:when (file-exists? f))
         f)))

(define answer-limit 3000)
(define (cut text) (if (> (string-length text) answer-limit) (string-append (substring text 0 answer-limit) " … (cut)") text))

;; block-text : jsexpr -> string   a tool result's content as text
(define (block-text c)
  (cond [(string? c) c]
        [(list? c) (string-join (for/list ([b (in-list c)] #:when (hash? b)) (hash-ref b 'text "")) "\n")]
        [else ""]))

(define (transcript session)
  (define file (transcript-file session))
  (cond
    [(not file) '()]
    [else
     (define blocks
       (for*/list ([line (in-list (file->lines file))]
                   [e (in-value (with-handlers ([exn:fail? (lambda (_) #f)]) (string->jsexpr line)))]
                   #:when (hash? e)
                   [c (in-value (let ([m (hash-ref e 'message #f)]) (and (hash? m) (hash-ref m 'content #f))))]
                   #:when (list? c)
                   [b (in-list c)]
                   #:when (hash? b))
         b))
     (define answers
       (for/hash ([b (in-list blocks)] #:when (equal? (hash-ref b 'type #f) "tool_result"))
         (values (hash-ref b 'tool_use_id #f) (block-text (hash-ref b 'content "")))))
     (for/list ([b (in-list blocks)] #:when (equal? (hash-ref b 'type #f) "tool_use"))
       (cons (format "~a ~a" (regexp-replace #rx"^mcp__[^_]+__" (hash-ref b 'name "") "") (jsexpr->string (hash-ref b 'input (hasheq))))
             (cut (hash-ref answers (hash-ref b 'id #f) "(no answer recorded)"))))]))

(module+ test
  (require rackunit)
  (check-regexp-match #rx"mcp__c__finish" (stop-settings "c"))
  (check-equal? (hash-ref (hash-ref (hash-ref (string->jsexpr (mcp-config "c" "racket" '("a" "b"))) 'mcpServers) 'c) 'args) '("a" "b"))
  (check-true (> (free-port) 1024))
  (check-equal? (block-text (list (hasheq 'type "text" 'text "a") (hasheq 'type "text" 'text "b"))) "a\nb")
  (check-equal? (transcript #f) '()))
