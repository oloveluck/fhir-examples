#lang racket/base

;;; tuning.rkt — an arm tuned by an agent whose only goal is that arm (PROTOCOL.md, point 6 and
;;; "B and C are run").
;;;
;;; An arm is a directory: prompt.md (the prompt, with the task's words at its placeholders) and
;;; prepared/ (what its agents are given beside the prompt). A tuner is shown the development
;;; tasks with their truths, the arm's sessions on them so far — every tool call with its answer,
;;; tokens, what was missed — and the arm's tools; it may rewrite the prompt and fill prepared/,
;;; and try the arm's tools on a development task. It cannot change a tool and sees no sealed
;;; task. One call of `tune!` is one iteration: the arm's directory after it is what the tuner left.

(require racket/contract racket/file racket/list racket/string json
         (only-in "../agent-bench/run-agent.rkt" run-item read-json-file write-json-file)
         (only-in "../agent-bench/tool-server.rkt" tool-name tool-description tool-schema)
         (only-in "arms.rkt" transcript))

(provide
 (contract-out
  ;; tune! : … -> Record   the tuner's session; `to` is then the arm's directory it left
  [tune! (-> #:work path-string? #:arm string? #:from path-string? #:to path-string?
             #:placeholders (listof string?) #:prepared-is string? #:setting string?
             #:tools list? #:development (-> path? void?) #:runs (listof (cons/c string? path-string?))
             #:try (listof string?) #:iteration exact-positive-integer? #:model string? #:agent-model string?
             #:guides? boolean?
             hash?)]
  [tune-arm! (-> #:arm string? #:route string? #:initial path-string? #:roots path-string? #:runs path-string?
                 #:run-development (-> path? path? any) #:tune (-> exact-positive-integer? path? path? list? any)
                 list?)]
  ;; session-page : run-dir task-id -> string   one session as a tuner reads it
  [session-page (-> path-string? string? string?)]))

(define iterations 5)

;; tune-arm! : … -> (listof (cons k summary))
;; The whole of an arm's tuning: the development tasks run with the arm as first written
;; (iteration 0), then five times a tuner's session and a run with what it left. Roots are
;; `roots/iter-K/<route>/` (an arms root, as the runners take with --arms), runs `runs/iter-K/`.
;; A step already done (its root, or its run's summary.json, is there) is not done again.
(define (tune-arm! #:arm arm #:route route #:initial initial #:roots roots #:runs runs
                   #:run-development run-development #:tune tune)
  (define (root k) (build-path roots (format "iter-~a" k)))
  (define (run k) (build-path runs (format "iter-~a" k)))
  (for/list ([k (in-range (add1 iterations))])
    (unless (file-exists? (build-path (root k) route "prompt.md"))
      (make-directory* (root k))
      (if (zero? k)
          (copy-directory/files initial (build-path (root k) route))
          (tune k (build-path (root (sub1 k)) route) (build-path (root k) route)
                (for/list ([j (in-range k)]) (cons (format "iter-~a" j) (run j))))))
    (unless (file-exists? (build-path (run k) "summary.json")) (run-development (root k) (run k)))
    (define s (read-json-file (build-path (run k) "summary.json")))
    (printf "~a iteration ~a: ~a\n" arm k (jsexpr->string s))
    (flush-output)
    (cons k s)))

;; tools-page : (listof Tool) -> string
(define (tools-page tools)
  (string-join
   (for/list ([t (in-list tools)])
     (format "## ~a\n\n~a\n\nInput schema: `~a`\n" (tool-name t) (tool-description t) (jsexpr->string (tool-schema t))))
   "\n"))

(define (session-page run id)
  (define dir (build-path run id))
  (define rec (let ([f (build-path dir "record.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
  (define score (let ([f (build-path dir "score.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
  (string-append
   (format "# ~a\n\nScore: `~a`\n\nInput tokens ~a, output tokens ~a, calls of the model ~a, seconds ~a.\n\nThe agent's last message: ~a\n\n"
           id (jsexpr->string score) (hash-ref rec 'input_tokens "?") (hash-ref rec 'output_tokens "?") (hash-ref rec 'turns "?")
           (hash-ref rec 'seconds "?") (hash-ref rec 'final_message ""))
   (string-join
    (for/list ([step (in-list (transcript (let ([s (hash-ref rec 'session_id #f)]) (and (string? s) s))))] [i (in-naturals 1)])
      (format "## call ~a\n\n~a\n\nanswered:\n\n~a\n" i (car step) (cdr step)))
    "\n")))

(define (goal arm placeholders prepared-is setting iteration agent-model guides?)
  (string-append
   "You are tuning ONE arm of an experiment that compares ways for an AI agent to " setting ". Several arms are given the same "
   "tasks; each has its own tools. Your arm is `" arm "`. Your only goal: that this arm's agents are RIGHT on more tasks than any "
   "other arm's, and, being as right, spend fewer input tokens. You are not asked to be fair to the other arms.\n\n"
   "What decides is a sealed set of tasks you cannot see, written by the same author as the development tasks here and of the same "
   "kinds. So what you do must hold for tasks like these, not for these alone.\n\n"
   "An agent of your arm (the model `" agent-model "`) is started for one task with nothing but: the prompt, which is `arm/prompt.md` "
   "with the task's words put at its placeholders (" (string-join placeholders ", ") "); the tools described in TOOLS.md; and what is "
   "in `arm/prepared/` — " prepared-is ". It has at most 40 calls of the model. Every call re-reads the whole prompt and everything "
   "before it, so a long prompt costs tokens in every call.\n\n"
   "You may: rewrite `arm/prompt.md` (keep each placeholder, exactly as written, exactly once) and write, change or delete files in "
   "`arm/prepared/`. You may NOT change the tools, and nothing outside `arm/` counts.\n\n"
   "Read NOTHING outside this directory: not the experiment's code, not other arms, not other tasks, not what `./try` runs. Every "
   "tool call you make is checked afterwards, and a session that names a path outside this directory (under /home or /root) is "
   "thrown away with everything it did. Two things about how an agent's session runs, so that you need not look for them: it ends "
   "by itself as soon as `finish` has answered `done: …`, and one message of the agent may hold several tool calls.\n\n"
   "This directory holds:\n"
   "- `arm/` — the arm as it is now.\n"
   "- `TOOLS.md` — the arm's tools, as the agent sees them.\n"
   "- `dev/` — the development tasks, each with its truth, and the material every task shares.\n"
   "- `runs/` — the arm's sessions on the development tasks so far, newest last: for each task a page with its score, what was "
   "missed, its cost and every tool call with what it answered; and each run's summary.json.\n"
   "- `./try <task id> <tool> '<JSON arguments>'` — one call of one of the arm's tools on a development task, as an agent would "
   "make it (with `arm/prepared/` as it is now). Use it to see what the tools answer and to test what you prepare.\n"
   (if guides? "- `raco fhir guide` lists the toolkit's guides and `raco fhir guide <topic>` prints one: what the tools' languages are and how they are written.\n" "")
   "\n"
   (format "This is iteration ~a of ~a. When you finish, the development tasks are run once with the arm as you leave it, and the next "
           iteration iterations)
   "iteration (a new session, which sees this one's results but not its conversation) goes on from there. Read the sessions: where an "
   "agent was wrong, find why; where it spent calls it did not need, find what would have saved them. Leave a short `arm/NOTES.md` "
   "for the next iteration: what you changed and why, what you tried that did not help. (NOTES.md is not shown to the agents.)\n\n"
   "When you are done, end with one short line."))

;; outside-paths : (listof string) -> (listof string)   of a session's tool calls (name and
;; arguments as text), the paths under /home or /root they name — its own transcript directory aside
(define (outside-paths calls)
  (remove-duplicates
   (for*/list ([call (in-list calls)]
               [p (in-list (regexp-match* #rx"/(?:home|root)/[^\"\\\\ ';)|]*" call))]
               #:unless (regexp-match? #rx"^/root/[.]claude/projects/" p))
     p)))

(define (tune! #:work work #:arm arm #:from from #:to to #:placeholders placeholders #:prepared-is prepared-is #:setting setting
               #:tools tools #:development development #:runs runs #:try try-words #:iteration iteration #:model model
               #:agent-model agent-model #:guides? guides?)
  (define id (format "tune-~a-~a" arm iteration))
  (define (prepare dir)
    (copy-directory/files from (build-path dir "arm"))
    (make-directory* (build-path dir "arm" "prepared"))
    (display-to-file (tools-page tools) (build-path dir "TOOLS.md"))
    (make-directory* (build-path dir "dev"))
    (development (build-path dir "dev"))
    (for ([run (in-list runs)])
      (define to-run (build-path dir "runs" (car run)))
      (make-directory* to-run)
      (when (file-exists? (build-path (cdr run) "summary.json")) (copy-file (build-path (cdr run) "summary.json") (build-path to-run "summary.json")))
      (for ([d (in-list (directory-list (cdr run)))] #:when (file-exists? (build-path (cdr run) d "record.json")))
        (display-to-file (session-page (cdr run) (path->string d)) (build-path to-run (string-append (path->string d) ".md")))))
    (display-to-file (format "#!/bin/sh\n# one call of one of the arm's tools on a development task\nexec ~a \"$@\" --arms \"$(dirname \"$0\")/arms-root\"\n"
                             (string-join try-words " "))
                     (build-path dir "try"))
    (file-or-directory-permissions (build-path dir "try") #o755)
    ;; the tools read the arm at <root>/<arm>: a link, so a trial uses the arm as it is now
    (make-directory* (build-path dir "arms-root"))
    (make-file-or-directory-link (build-path 'up "arm") (build-path dir "arms-root" arm)))
  ;; one-session : natural -> (values Record (listof string) path)   a tuner's session, the paths it
  ;; named outside its directory, and where it worked
  (define (one-session attempt)
    (define at (if (zero? attempt) work (build-path (let-values ([(base _n _d) (split-path work)]) base) (format "~a-again-~a" id attempt))))
    (define rec
      (run-item (if (zero? attempt) id (format "~a-again-~a" id attempt))
                (goal arm placeholders prepared-is setting iteration agent-model guides?) at model
                (append '("Bash(./try:*)" "Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep")
                        (if guides? '("Bash(raco fhir guide:*)") '()))
                #:prepare (lambda () (prepare (resolve-path at)))
                #:builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep") #:timeout 5400 #:max-turns 250))
    (values rec (outside-paths (map car (transcript (hash-ref rec 'session_id #f)))) at))
  ;; the first session that kept to its directory, of three at most
  (define-values (rec outside work-used thrown)
    (let loop ([attempt 0] [thrown '()])
      (define-values (rec outside at) (one-session attempt))
      (cond [(null? outside) (values rec outside at (reverse thrown))]
            [else
             (printf "tuner ~a iteration ~a: a session named ~a outside its directory and is thrown away\n" arm iteration (car outside))
             (flush-output)
             (if (< attempt 2) (loop (add1 attempt) (cons outside thrown)) (values rec outside at (reverse (cons outside thrown))))])))
  ;; what the tuner left, taken only when it kept to its directory and its prompt still has every placeholder once
  (define left (build-path work-used "arm"))
  (define prompt (and (file-exists? (build-path left "prompt.md")) (file->string (build-path left "prompt.md"))))
  (define sound? (and prompt (null? outside) (for/and ([p (in-list placeholders)]) (= 1 (length (regexp-match* (regexp-quote p) prompt))))))
  (when (directory-exists? to) (delete-directory/files to))
  (copy-directory/files (if sound? left from) to)
  (write-json-file (build-path to "tuner.json")
                   (hasheq 'iteration iteration 'kept sound? 'session_id (hash-ref rec 'session_id (json-null)) 'thrown_away thrown
                           'seconds (hash-ref rec 'seconds) 'input_tokens (hash-ref rec 'input_tokens)
                           'output_tokens (hash-ref rec 'output_tokens) 'turns (hash-ref rec 'turns) 'final_message (hash-ref rec 'final_message)))
  (printf "tuner ~a iteration ~a: ~as, ~a turns; ~a\n" arm iteration (hash-ref rec 'seconds) (hash-ref rec 'turns)
          (cond [sound? "its arm taken"]
                [(pair? outside) "three sessions read outside their directory: the arm before it kept"]
                [else "its prompt lost a placeholder: the arm before it kept"]))
  (flush-output)
  rec)

(module+ test
  (require rackunit)
  (check-equal? (outside-paths (list "Bash {\"command\":\"./try c01 python '{}'; ls /tmp/x\"}"
                                     "Read {\"file_path\":\"/tmp/agent-bench/1/tune-cql-1/arm/prompt.md\"}"
                                     "Write {\"file_path\":\"/root/.claude/projects/-tmp-x/memory/a.md\"}"))
                '())
  (check-equal? (outside-paths (list "Bash {\"command\":\"ls /home/user/fhir-examples/value-experiment/; wc -l /home/user/x.py\"}"
                                     "Read {\"file_path\":\"/root/notes.md\"}"))
                '("/home/user/fhir-examples/value-experiment/" "/home/user/x.py" "/root/notes.md")))
