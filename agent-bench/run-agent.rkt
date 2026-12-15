#lang racket/base

;;; run-agent.rkt — one benchmark item, one fresh headless Claude Code agent, and what it cost.
;;;
;;; The agent starts in an empty directory of its own (no CLAUDE.md, no repository notes), gets the
;;; item's prompt and the arm's tools, and writes its answer to `answer.json` there. Recorded per item
;;; (record.json beside it): the answer, the agent's last message, tokens, cost, turns, wall time and
;;; every shell command it ran (read from its session transcript), so a run can be audited for reads of
;;; the benchmark's own answers.
;;;
;;; The agent is run through files, not pipes (model.rkt's rule: a `system` with string ports once hung
;;; for 90 minutes after the model exited), with its arguments passed directly — prompts are full of
;;; quotes — and its process group killed past the timeout.

(require racket/contract racket/file racket/list racket/string racket/port racket/system json)

;; A Record is a hasheq:
;;   id answer final_message status error seconds turns cost_usd input_tokens output_tokens
;;   session_id commands — the keys the reports read, as the JSON says them
(provide session-refusals
 (contract-out
  ;; run-item : id prompt workdir model tools -> Record
  ;; #:builtin: the built-in tools the agent has at all (`--tools`; #f = Claude Code's default set,
  ;; whose definitions are most of every turn's context); #:mcp: an MCP configuration (JSON text),
  ;; its servers the only ones the agent sees; #:system: a system prompt in place of Claude Code's
  ;; own (about 1.5k tokens in every call, written for someone working in a code base)
  ;; prompt: the text, or a function of the directory the agent works in (a short one, see
  ;; agent-directory) when the prompt names a path there
  [run-item (->* (string? (or/c string? (-> path? string?)) path-string? string? (listof string?))
                 (#:prepare (or/c #f (-> any)) #:timeout real? #:max-turns exact-positive-integer?
                  #:env (listof (cons/c string? string?))
                  #:builtin (or/c #f (listof string?)) #:mcp (or/c #f string?) #:settings (or/c #f string?)
                  #:system (or/c #f string?) #:effort (or/c #f string?))
                 hash?)]
  ;; claude-turn : dir text model [session] -> (values reply session cost)   one turn of a conversation
  ;; with no tools (the model only writes text), resumed when a session is given
  [claude-turn (->* (path-string? string? string?) ((or/c #f string?)) (values string? string? real?))]
  ;; audit : Record (listof string) -> (listof string)   the commands that touched a forbidden path
  [audit (-> hash? (listof string?) (listof string?))]
  ;; in-parallel : k items (item -> result) -> (listof result)   k at a time (threads: each waits on a
  ;; process), results in the items' order
  [in-parallel (-> exact-positive-integer? list? (-> any/c any/c) list?)]
  [read-json-file (-> path-string? any/c)]
  [read-answer (-> path? any/c)]
  [write-json-file (-> path-string? any/c void?)]
  ;; reading-card : -> string   the workspace's one page on reading a store (`raco fhir guide data`),
  ;; as the product ships it: what the workspace arms are given where the rest arms get curl lines
  [reading-card (-> string?)]
  ;; workspace-mcp : dir -> string   an MCP configuration: the workspace in dir as the agent's server
  [workspace-mcp (-> path-string? string?)]
  ;; builtin-tools : every arm's built-in tools
  [builtin-tools (listof string?)]
  ;; current-resume? : when true, an item whose directory already holds its record is not run
  ;; again (a run killed with the container is resumed; a link left by a killed item is no record)
  [current-resume? (parameter/c boolean?)]))
(define current-resume? (make-parameter #f))

(define builtin-tools '("Bash" "Read" "Write"))
(define card #f)
(define (reading-card)
  (unless card
    (define text (string-trim (with-output-to-string (lambda () (system* (find-executable-path "raco") "fhir" "guide" "data")))))
    (when (string=? text "") (error 'reading-card "raco fhir guide data printed nothing"))
    (set! card text))
  card)
;; The benchmarks only read through the workspace (a POST is `./mab post`, an answer a file), so the
;; server offers the two reading verbs: every tool definition is in every turn's context, and the
;; nine cost ~3.2k tokens a turn where these two cost ~0.9k (`raco fhir-mcp --verbs`).
(define mcp-verbs "query,describe")
(define (workspace-mcp work)
  (jsexpr->string (hasheq 'mcpServers (hasheq 'fhir (hasheq 'command "raco" 'args (list "fhir-mcp" "--workspace" (path->string (path->complete-path work))
                                                                                          "--verbs" mcp-verbs))))))

(define disallowed '("Task" "Agent" "WebFetch" "WebSearch" "NotebookEdit"))
;; what the agent's environment must not carry over from this session. The last three are a
;; hosted session's own identity: with them an agent started from inside such a session takes
;; itself for part of it — every call of the model then carries that session's reminders (how to
;; attribute its commits, where its scratch files go: 816 tokens, measured on a session that says
;; one word) and the agent reports its events there (1.3 s of a session). An agent started from
;; a terminal has none of the three, so withholding them changes nothing there.
;; AGENT_BENCH_KEEP_SESSION=1 leaves them in, to measure what they cost.
(define withheld
  (append '("CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD" "PLTADDONDIR" "FHIR_MCP_DAEMON")
          (if (getenv "AGENT_BENCH_KEEP_SESSION")
              '()
              '("CLAUDE_CODE_REMOTE" "CLAUDE_CODE_REMOTE_SESSION_ID" "CLAUDE_CODE_ENTRYPOINT"))))

(define (in-parallel k items f)
  (define results (make-vector (length items) #f))
  (define work (make-channel))
  (define workers
    (for/list ([_ (in-range k)])
      (thread (lambda ()
                (let loop ()
                  (define job (channel-get work))
                  (when job
                    ;; an item that fails is said and recorded; the worker goes on to the next
                    (vector-set! results (car job)
                                 (with-handlers ([exn:fail? (lambda (e)
                                                              (eprintf "item ~a failed: ~a\n" (car job) (exn-message e))
                                                              e)])
                                   (f (cdr job))))
                    (loop)))))))
  (for ([x (in-list items)] [i (in-naturals)]) (channel-put work (cons i x)))
  (for ([_ (in-list workers)]) (channel-put work #f))
  (for-each thread-wait workers)
  (vector->list results))

(define (read-json-file f) (call-with-input-file f read-json))

;; read-answer : dir -> jsexpr | #f   the item's answer.json — also where an agent that mistyped its own
;; directory put it: agents have written `/tmp/x/-home-user-abc/…` for `/tmp/x/-home-user/abc/…` (the
;; form of Claude Code's project-directory names), one `/` turned into a `-`, so those paths are tried
(define (read-answer work)
  (for/or ([dir (in-list (cons (path->string work) (slip-variants (path->string work))))])
    (define f (build-path dir "answer.json"))
    (and (file-exists? f) (with-handlers ([exn:fail? (lambda (_) #f)]) (read-json-file f)))))

;; slip-variants : string -> (listof string)   the path with one of its `/` (not the first) made `-`
(define (slip-variants p)
  (for/list ([i (in-range 1 (string-length p))] #:when (char=? (string-ref p i) #\/))
    (string-append (substring p 0 i) "-" (substring p (add1 i)))))
(define (write-json-file f v)
  (call-with-output-file f #:exists 'truncate (lambda (o) (write-json v o))))

;; The agent works in a SHORT directory of its own (agent-directory), not in the item's directory of
;; the run: under a scratch path like `/tmp/x/-home-user/abc/…` (the shape of Claude Code's own
;; project-directory names) agents wrote files to `/tmp/x/-home-user-abc/…`, then could not read them
;; (8 of 300 MedAgentBench workspace tasks, 21 of 300 MCP ones, a turn or more each). While it runs,
;; the item's directory is a link to it; afterwards the directory is moved into the run.
(define work-root (or (getenv "AGENT_BENCH_WORK") "/tmp/agent-bench"))
;; agent-directory : id -> path   a new, empty, short directory named for the item
(define (agent-directory id)
  (make-directory* work-root)
  (define d (build-path (make-temporary-directory "~a" #:base-dir work-root) id))
  (make-directory* d)
  d)
;; settle! : real work -> void   the agent's directory moved to the item's place in the run. What
;; an agent wrote BESIDE its directory (`../t.py`: one did, and the item failed on the directory
;; that was not empty) is kept with the item, apart, under `_outside/`.
(define (settle! real work)
  (when (link-exists? work) (delete-file work))
  (rename-file-or-directory real work)
  (define parent (let-values ([(parent _n _d) (split-path real)]) parent))
  (define strays (directory-list parent))
  (unless (null? strays)
    (make-directory* (build-path work "_outside"))
    (for ([s (in-list strays)]) (rename-file-or-directory (build-path parent s) (build-path work "_outside" s))))
  (delete-directory parent))

(define (run-item id prompt workdir model tools
                  #:prepare [prepare #f] #:timeout [timeout 1200] #:max-turns [max-turns 60] #:env [env-extra '()]
                  #:builtin [builtin #f] #:mcp [mcp #f] #:settings [settings #f] #:system [system #f]
                  #:effort [effort #f])
  (define work (path->complete-path workdir))
  (define kept (build-path work "record.json"))
  (if (and (current-resume?) (not (link-exists? work)) (file-exists? kept))
      (read-json-file kept)
      (run-item/fresh id prompt work model tools prepare timeout max-turns env-extra builtin mcp settings system effort)))

;; run-item/fresh : … -> Record   the item run by a new agent
(define (run-item/fresh id prompt work model tools prepare timeout max-turns env-extra builtin mcp settings system [effort #f])
  (when (or (link-exists? work) (file-exists? work)) (delete-file work))
  (when (directory-exists? work) (delete-directory/files work))
  (make-directory* (let-values ([(parent _n _d) (split-path work)]) parent))
  (define real (agent-directory id))
  (make-file-or-directory-link real work)
  (when prepare (prepare))
  (define-values (status seconds out err)
    (dynamic-wind void
                  (lambda () (run-claude real (if (procedure? prompt) (prompt real) prompt) model tools timeout max-turns env-extra builtin mcp settings system effort))
                  ;; the workspace's warm process, if a call started one, ends with the item
                  (lambda () (void (system* (find-executable-path "pkill") "-f" (format "mcp-daemon.*~a" real))))))
  (settle! real work)
  (define meta (with-handlers ([exn:fail? (lambda (_) (hasheq))]) (string->jsexpr out)))
  (define answer (read-answer work))
  (define usage (if (hash? meta) (hash-ref meta 'usage (hasheq)) (hasheq)))
  (define (u k) (hash-ref usage k 0))
  (define session (and (hash? meta) (hash-ref meta 'session_id #f)))
  (define rec
    (hasheq 'id id
            'answer (or answer (json-null))
            'final_message (if (hash? meta) (hash-ref meta 'result (json-null)) (json-null))
            'status status
            'error (if (and (eqv? status 0) answer) (json-null)
                       (let ([e (if (string=? err "") "no answer.json" err)]) (substring e (max 0 (- (string-length e) 500)))))
            'seconds (/ (round (* 10 seconds)) 10.0)
            'turns (if (hash? meta) (hash-ref meta 'num_turns (json-null)) (json-null))
            'cost_usd (if (hash? meta) (hash-ref meta 'total_cost_usd (json-null)) (json-null))
            'input_tokens (+ (u 'input_tokens) (u 'cache_read_input_tokens) (u 'cache_creation_input_tokens))
            'output_tokens (u 'output_tokens)
            'session_id (or session (json-null))
            'commands (session-commands session)
            'refused (session-refusals session)))
  (write-json-file (build-path work "record.json") rec)
  rec)

(define (claude-turn work text model [session #f])
  (define-values (status _s out err)
    (claude work text (append (list "-p" "--model" model "--output-format" "json" "--max-turns" "1" "--tools" "")
                              (if session (list "--resume" session) '()))
            600 '()))
  (define meta (with-handlers ([exn:fail? (lambda (_) (error 'claude-turn "no answer (~a): ~a" status err))])
                 (string->jsexpr out)))
  (values (hash-ref meta 'result "") (hash-ref meta 'session_id) (let ([c (hash-ref meta 'total_cost_usd 0)]) (if (real? c) c 0))))

;; run-claude : dir prompt model tools timeout max-turns env -> (values status seconds stdout stderr)
;; `settings` is Claude Code settings as JSON text (hooks, for one), given beside the user's own;
;; `system` a system prompt in place of the runtime's
(define (run-claude work prompt model tools timeout max-turns env-extra [builtin #f] [mcp #f] [settings #f] [system #f] [effort #f])
  (claude work prompt (append (list "-p" "--model" model "--output-format" "json"
                                    "--max-turns" (number->string max-turns))
                              (if effort (list "--effort" effort) '())
                              (if builtin (list "--tools" (string-join builtin ",")) '())
                              (if mcp (list "--mcp-config" mcp "--strict-mcp-config") '())
                              (if settings (list "--settings" settings) '())
                              (if system (list "--system-prompt" system) '())
                              (list "--allowedTools") tools (list "--disallowedTools") disallowed)
          timeout env-extra))

;; claude : dir prompt args timeout env -> (values status seconds stdout stderr)   the CLI in `work`, the
;; prompt on its stdin: an argument is limited to 128 KB (MAX_ARG_STRLEN), and the official protocol's
;; turns carry whole GET responses ("Argument list too long" ended a run)
(define (claude work prompt args timeout env-extra)
  ;; outside the agent's directory: it lists what is there
  (define in-file (make-temporary-file "claude-in-~a"))
  (display-to-file prompt in-file #:exists 'truncate)
  (define out-file (make-temporary-file "claude-out-~a"))
  (define err-file (make-temporary-file "claude-err-~a"))
  (define env (environment-variables-copy (current-environment-variables)))
  (for ([k (in-list withheld)]) (environment-variables-set! env (string->bytes/utf-8 k) #f))
  (for ([kv (in-list env-extra)])
    (environment-variables-set! env (string->bytes/utf-8 (car kv)) (string->bytes/utf-8 (cdr kv))))
  (define start (current-inexact-milliseconds))
  (define proc
    (call-with-output-file out-file #:exists 'truncate
      (lambda (out)
        (call-with-output-file err-file #:exists 'truncate
          (lambda (err)
            (call-with-input-file in-file
              (lambda (in)
                (define-values (p _o _i _e)
                  (parameterize ([subprocess-group-enabled #t] [current-directory work]
                                 [current-environment-variables env])
                    (apply subprocess out in err (find-executable-path "claude") args)))
                p)))))))
  (define done (sync/timeout timeout proc))
  (unless done (subprocess-kill proc #t) (sync proc))
  (define seconds (/ (- (current-inexact-milliseconds) start) 1000.0))
  (begin0 (values (if done (subprocess-status proc) -1) seconds
                  (file->string out-file) (if done (file->string err-file) "timeout"))
    (for-each delete-file (list in-file out-file err-file))))

;; session-commands : session-id -> (listof string)   every Bash command, from the transcript
;; (~/.claude/projects/<the directory, mangled>/<id>.jsonl)
;; session-file : (or/c string #f) -> (or/c path #f)   a session's transcript
(define (session-file session)
  (define projects (build-path (find-system-path 'home-dir) ".claude" "projects"))
  (and session (directory-exists? projects)
       (for*/first ([d (in-list (directory-list projects #:build? #t))]
                    [f (in-value (build-path d (string-append session ".jsonl")))]
                    #:when (file-exists? f))
         f)))

;; session-refusals : (or/c string #f) -> natural   the tool calls of a session the runtime refused
;; for want of permission (a command the allowed list does not cover, one it cannot parse): an
;; item whose calls were refused did not do what it may say it did
(define refusal-words #px"requires approval|Parser aborted|can't be checked before it runs|obfuscation|permission to use|haven't granted")
(define (session-refusals session)
  (define file (session-file session))
  (if (not file) 0
      (for*/sum ([line (in-list (file->lines file))]
                 [e (in-value (with-handlers ([exn:fail? (lambda (_) #f)]) (string->jsexpr line)))]
                 #:when (hash? e)
                 [c (in-value (let ([m (hash-ref e 'message (hasheq))]) (and (hash? m) (hash-ref m 'content #f))))]
                 #:when (list? c)
                 [b (in-list c)]
                 #:when (and (hash? b) (equal? (hash-ref b 'type #f) "tool_result") (eq? (hash-ref b 'is_error #f) #t)))
        (define t (let ([x (hash-ref b 'content "")]) (if (string? x) x (jsexpr->string x))))
        (if (regexp-match? refusal-words (substring t 0 (min 400 (string-length t)))) 1 0))))

(define (session-commands session)
  (define file (session-file session))
  (if (not file) '()
      (for*/list ([line (in-list (file->lines file))]
                  [e (in-value (with-handlers ([exn:fail? (lambda (_) #f)]) (string->jsexpr line)))]
                  #:when (hash? e)
                  [c (in-value (hash-ref (hash-ref e 'message (hasheq)) 'content #f))]
                  #:when (list? c)
                  [b (in-list c)]
                  #:when (and (hash? b) (equal? (hash-ref b 'type #f) "tool_use")
                              (or (equal? (hash-ref b 'name #f) "Bash") (regexp-match? #rx"^mcp__" (hash-ref b 'name "")))))
        ;; an MCP call is recorded as the shell call it stands for: `mcp__fhir__query {…}`
        (if (equal? (hash-ref b 'name #f) "Bash")
            (hash-ref (hash-ref b 'input (hasheq)) 'command "")
            (format "~a ~a" (hash-ref b 'name) (jsexpr->string (hash-ref b 'input (hasheq))))))))

(define (audit rec forbidden)
  (for/list ([c (in-list (hash-ref rec 'commands '()))]
             #:when (for/or ([f (in-list forbidden)]) (string-contains? c f)))
    c))

(module+ test
  (require rackunit)
  (check-equal? (audit (hasheq 'commands '("curl x" "cat /a/refsol.py")) '("refsol")) '("cat /a/refsol.py"))
  (check-equal? (session-commands #f) '())
  (check-equal? (slip-variants "/a/b/c") '("/a-b/c" "/a/b-c"))
  (check-equal? (in-parallel 3 '(1 2 3 4 5) (lambda (x) (sleep (* 0.01 (- 6 x))) (* x x))) '(1 4 9 16 25)))
