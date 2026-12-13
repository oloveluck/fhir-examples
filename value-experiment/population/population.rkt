#lang racket/base

;;; population.rkt — experiment C: one question asked of every patient of a population.
;;;
;;;   racket population.rkt run ARM OUT [--tasks dev|sealed|c01,c02,…] [--parallel k] [--model m] [--resume]
;;;   racket population.rkt score RUN_DIR…          each session held to its task's truth; scores.json
;;;   racket population.rkt try ARM TASK TOOL JSON  one call of an arm's tool on a task (a tuner's own trials)
;;;
;;; PROTOCOL.md, "B and C are run". A task (tasks/NN, written by the author: author.rkt) is a
;;; question, the clinic's conventions, the population's records and each patient's answer. An
;;; arm (tools.rkt) is `general`, `cql` or `sql`; its prompt is arms/<arm>/prompt.md with the
;;; task's words in the places it names, and arms/<arm>/prepared/ holds what a tuner prepared
;;; (general: Python modules and notes on the programs' path; cql, sql: files of the workspace).
;;;
;;; Data definitions.
;;; A Task is a hasheq: id kind unit tolerance mess (task.json), with dir question truth added.
;;; A Truth and an Answer are hashes from a patient's id (string) to a value: #t/#f, a number,
;;;   or the JSON null for none.
;;; A Score is (hasheq 'task id 'right boolean 'patients n 'patients_right n 'missed (listof id)
;;;   'input_tokens n 'output_tokens n 'calls n 'seconds n 'answered boolean).

(require racket/file racket/list racket/string racket/runtime-path racket/math json
         (only-in "../../agent-bench/run-agent.rkt" in-parallel read-json-file write-json-file current-resume?)
         (only-in "../arms.rkt" session make-store! start-server mcp-config transcript)
         (only-in "../tuning.rkt" tune! tune-arm!)
         (only-in "tools.rkt" arm-tools arms)
         (only-in "../../agent-bench/tool-server.rkt" tool-name tool-run))

(provide tasks task-ids development? right-answer? score-session prompt-of answer-sentence absent-answer
         stores-root tasks-root arms-root store-of)

(define-runtime-path tasks-root "tasks")
(define-runtime-path arms-root "arms")
(define-runtime-path tools-file "tools.rkt")
(define-runtime-path serve-store "../../agent-bench/serve-store.rkt")

;; rest-server-command : Task -> (listof string)   the words that start the general arm's server
;; over a task's store; `start-server` appends the port, which serve-store.rkt takes second, so
;; a shell puts it there (its $0)
(define (rest-server-command t)
  (list "sh" "-c"
        (format "exec racket ~a ~a \"$0\" ~a" (path->string serve-store) (path->string (store-of t))
                (string-join (resource-types t) " "))))
(define-runtime-path tuning-root "tuning")
(define-runtime-path population-file "population.rkt")
(define development-count 15)

;; stores-root : where the tasks' stores are made (not in the repository: a store is megabytes)
(define stores-root
  (let ([e (getenv "VALUE_STORES")]) (if e (string->path e) (build-path (find-system-path 'temp-dir) "value-experiment-stores"))))

;; ---- tasks -------------------------------------------------------------------------------------
;; tasks : -> (listof Task)   in the order written
(define (tasks)
  (for/list ([d (in-list (sort (map path->string (directory-list tasks-root)) string<?))]
             #:when (file-exists? (build-path tasks-root d "task.json")))
    (define dir (build-path tasks-root d))
    (hash-set* (read-json-file (build-path dir "task.json"))
               'dir (path->string dir)
               'question (string-trim (file->string (build-path dir "question.md"))))))

(define (task-ids ts) (map (lambda (t) (hash-ref t 'id)) ts))
;; development? : Task (listof Task) -> boolean   one of the first fifteen written
(define (development? t all) (and (memf (lambda (o) (equal? (hash-ref o 'id) (hash-ref t 'id))) (take all (min development-count (length all)))) #t))

;; chosen : (listof Task) string -> (listof Task)   "dev", "sealed", "all", or ids with commas
(define (chosen all which)
  (cond [(equal? which "dev") (filter (lambda (t) (development? t all)) all)]
        [(equal? which "sealed") (filter (lambda (t) (not (development? t all))) all)]
        [(equal? which "all") all]
        [else (define ids (string-split which ","))
              (filter (lambda (t) (member (hash-ref t 'id) ids)) all)]))

(define (truth-of t)
  (for/hash ([(k v) (in-hash (read-json-file (build-path (hash-ref t 'dir) "truth.json")))]) (values (symbol->string k) v)))
(define (conventions) (string-trim (file->string (build-path tasks-root 'up "CONVENTIONS.md"))))
(define (store-of t) (build-path stores-root "c" (string-append (hash-ref t 'id) ".db")))

;; ---- the prompt --------------------------------------------------------------------------------
;; answer-sentence : Task -> string   what an answer is, and what a patient left out is taken as
(define (answer-sentence t)
  (case (hash-ref t 'kind)
    [("boolean") "For each patient the answer is yes or no: `true` or `false`. A patient your answers leave out is taken as no."]
    [("quantity") (format "For each patient the answer is a number, in ~a, or nothing (null) when there is none. A patient your answers leave out is taken as none."
                          (hash-ref t 'unit))]
    [("count") "For each patient the answer is a whole number. A patient your answers leave out is taken as 0."]
    [else (error 'answer-sentence "a task's kind is boolean, quantity or count: ~a" (hash-ref t 'kind))]))

;; prompt-of : arm Task [dir] -> string   the arm's prompt with the task's words in their places
(define (prompt-of arm t [root arms-root])
  (for/fold ([text (file->string (build-path root arm "prompt.md"))])
            ([place (in-list (list (cons "{conventions}" (conventions)) (cons "{question}" (hash-ref t 'question))
                                   (cons "{answer}" (answer-sentence t))))])
    (string-replace text (car place) (cdr place))))

;; ---- scoring -----------------------------------------------------------------------------------
;; absent-answer : kind -> value   what a patient left out is taken as
(define (absent-answer kind) (case kind [("boolean") #f] [("count") 0] [else (json-null)]))

;; number-of : jsexpr -> real | #f   a number as an answer may write one (7.5, "7.5", {value: 7.5})
(define (number-of v)
  (cond [(real? v) v]
        [(string? v) (let ([n (string->number (string-trim v))]) (and (real? n) n))]
        [(hash? v) (number-of (hash-ref v 'value #f))]
        [else #f]))

;; yes? : jsexpr -> boolean   true as JSON, SQL (1) or a word writes it
(define (yes? v)
  (cond [(boolean? v) v]
        [(real? v) (not (zero? v))]
        [(string? v) (and (member (string-downcase (string-trim v)) '("true" "yes" "1" "y")) #t)]
        [else #f]))

;; right-answer? : kind tolerance truth-value answer-value -> boolean
(define (right-answer? kind tolerance truth answer)
  (case kind
    [("boolean") (eq? (yes? truth) (yes? answer))]
    [("count") (let ([a (or (number-of answer) 0)]) (= a truth))]
    [else (define a (number-of answer))
          (if (real? truth)
              (and a (<= (abs (- a truth)) (+ (or tolerance 0) 1e-9)))
              (not a))]))

;; score-session : Task dir -> Score
(define (score-session t dir)
  (define rec (let ([f (build-path dir "record.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
  (define given (let ([a (hash-ref rec 'answer #f)]) (and (hash? a) (hash? (hash-ref a 'answers #f)) (hash-ref a 'answers))))
  (define answers (if given (for/hash ([(k v) (in-hash given)]) (values (symbol->string k) v)) (hash)))
  (define truth (truth-of t))
  (define kind (hash-ref t 'kind))
  (define missed
    (sort (for/list ([(patient value) (in-hash truth)]
                     #:unless (right-answer? kind (hash-ref t 'tolerance 0) value (hash-ref answers patient (absent-answer kind))))
            patient)
          string<?))
  ;; a session that handed nothing in may have left the file its program wrote: whether THAT is
  ;; right is kept beside the score (it does not make the session right)
  (define left
    (let ([f (build-path dir "answers.json")])
      (and (not given) (file-exists? f)
           (let ([js (with-handlers ([exn:fail? (lambda (_) #f)]) (read-json-file f))])
             (and (hash? js)
                  (for/and ([(patient value) (in-hash truth)])
                    (right-answer? kind (hash-ref t 'tolerance 0) value (hash-ref js (string->symbol patient) (absent-answer kind)))))))))
  (hasheq 'task (hash-ref t 'id) 'right (and given (null? missed)) 'answered (and given #t)
          'left_unsent (cond [given (json-null)] [(file-exists? (build-path dir "answers.json")) (if left "right" "wrong")] [else (json-null)])
          'patients (hash-count truth) 'patients_right (if given (- (hash-count truth) (length missed)) 0)
          'missed (if given missed '())
          'input_tokens (hash-ref rec 'input_tokens 0) 'output_tokens (hash-ref rec 'output_tokens 0)
          'calls (let ([n (hash-ref rec 'turns #f)]) (if (real? n) n 0)) 'seconds (hash-ref rec 'seconds 0)))

;; ---- running -----------------------------------------------------------------------------------
;; resource-types : Task -> (listof string)   the types the task's records hold
(define (resource-types t)
  (remove-duplicates
   (for/list ([line (in-list (file->lines (build-path (hash-ref t 'dir) "data.ndjson")))] #:when (non-empty-string? (string-trim line)))
     (hash-ref (string->jsexpr line) 'resourceType))))

(define (ensure-store! t)
  (make-directory* (build-path stores-root "c"))
  (make-store! (build-path (hash-ref t 'dir) "data.ndjson") (store-of t)))

;; prepare-workspace! : arm dir Task [root] -> void   the session's directory as a workspace over the store
(define (prepare-workspace! arm dir t [root arms-root])
  (display-to-file (format "fhirVersion: 4.0.1\ndata: ~a\n" (path->string (store-of t))) (build-path dir "workspace.yaml") #:exists 'truncate)
  (define prepared (build-path root arm "prepared"))
  (when (directory-exists? prepared)
    (for ([f (in-list (directory-list prepared))] #:when (file-exists? (build-path prepared f)))
      (copy-file (build-path prepared f) (build-path dir f) #t))))

;; run-task : arm Task out model [root] -> Record
(define (run-task arm t out model [root arms-root])
  (ensure-store! t)
  (define dir (build-path out (hash-ref t 'id)))
  (define stop #f)
  (define prepared (path->string (path->complete-path (build-path root arm "prepared"))))
  (define-values (base stop-server)
    (if (equal? arm "general")
        (start-server (rest-server-command t))
        (values #f void)))
  (define rec
    (dynamic-wind
     void
     (lambda ()
       (session (hash-ref t 'id) (prompt-of arm t root) dir model "c"
                (mcp-config "c" "racket"
                            (if (equal? arm "general")
                                (list (path->string tools-file) arm "." base prepared)
                                (list (path->string tools-file) arm ".")))
                #:prepare (and (not (equal? arm "general")) (lambda () (prepare-workspace! arm dir t root)))))
     stop-server))
  ;; what a session leaves that nobody reads again
  (for ([f (in-list '(".fhir-mcp"))]) (when (directory-exists? (build-path dir f)) (delete-directory/files (build-path dir f))))
  (define s (score-session t dir))
  (write-json-file (build-path dir "score.json") s)
  (printf "~a ~a ~a ~a/~a patients ~as ~a tokens\n" arm (hash-ref t 'id) (if (hash-ref s 'right) "right" (if (hash-ref s 'answered) "WRONG" "NO ANSWER"))
          (hash-ref s 'patients_right) (hash-ref s 'patients) (hash-ref rec 'seconds) (hash-ref s 'input_tokens))
  (flush-output)
  rec)

;; scores-of : dir -> (listof Score)   a run directory's sessions, by task
(define (scores-of out)
  (for/list ([d (in-list (sort (map path->string (directory-list out)) string<?))]
             #:when (file-exists? (build-path out d "score.json")))
    (read-json-file (build-path out d "score.json"))))

(define (mean xs) (if (null? xs) 0 (/ (apply + xs) (length xs))))
(define (summary scores)
  (hasheq 'tasks (length scores) 'right (count (lambda (s) (hash-ref s 'right)) scores)
          'answered (count (lambda (s) (hash-ref s 'answered)) scores)
          'patients (apply + (map (lambda (s) (hash-ref s 'patients)) scores))
          'patients_right (apply + (map (lambda (s) (hash-ref s 'patients_right)) scores))
          'input_tokens (exact->inexact (mean (map (lambda (s) (hash-ref s 'input_tokens)) scores)))
          'output_tokens (exact->inexact (mean (map (lambda (s) (hash-ref s 'output_tokens)) scores)))
          'calls (exact->inexact (mean (map (lambda (s) (hash-ref s 'calls)) scores)))
          'seconds (exact->inexact (mean (map (lambda (s) (hash-ref s 'seconds)) scores)))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (root) (let ([r (option "--arms" #f)]) (if r (path->complete-path r) arms-root)))
  (case (and (pair? args) (car args))
    [("run")
     (define arm (cadr args))
     (define out (path->complete-path (caddr args)))
     (unless (member arm arms) (raise-user-error 'run "an arm is one of ~a" arms))
     (when (member "--resume" args) (current-resume? #t))
     (define ts (chosen (tasks) (option "--tasks" "dev")))
     (make-directory* out)
     (void (in-parallel (string->number (option "--parallel" "4")) ts
                        (lambda (t) (run-task arm t out (option "--model" "sonnet") (root)))))
     (define s (summary (scores-of out)))
     (write-json-file (build-path out "summary.json") s)
     (printf "~a: ~a of ~a right; ~a of ~a patients; ~a input tokens, ~a calls, ~a s a task\n" arm (hash-ref s 'right) (hash-ref s 'tasks)
             (hash-ref s 'patients_right) (hash-ref s 'patients) (round (hash-ref s 'input_tokens))
             (/ (round (* 10 (hash-ref s 'calls))) 10.0) (/ (round (* 10 (hash-ref s 'seconds))) 10.0))]
    [("score")
     (define all (tasks))
     (for ([out (in-list (cdr args))])
       (for ([d (in-list (directory-list out))] #:when (file-exists? (build-path out d "record.json")))
         (define t (findf (lambda (t) (equal? (hash-ref t 'id) (path->string d))) all))
         (when t (write-json-file (build-path out d "score.json") (score-session t (build-path out d)))))
       (define s (summary (scores-of out)))
       (write-json-file (build-path out "summary.json") s)
       (printf "~a: ~a of ~a right; ~a of ~a patients; ~a input tokens, ~a calls, ~a s a task\n" out (hash-ref s 'right) (hash-ref s 'tasks)
               (hash-ref s 'patients_right) (hash-ref s 'patients) (round (hash-ref s 'input_tokens))
               (/ (round (* 10 (hash-ref s 'calls))) 10.0) (/ (round (* 10 (hash-ref s 'seconds))) 10.0)))]
    [("try")
     ;; one call of an arm's tool on a task, in a directory kept for that arm and task
     (define arm (cadr args))
     (define t (or (findf (lambda (t) (equal? (hash-ref t 'id) (caddr args))) (tasks)) (raise-user-error 'try "no task ~a" (caddr args))))
     (define dir (build-path stores-root "try" arm (hash-ref t 'id)))
     (make-directory* dir)
     (ensure-store! t)
     (define-values (base stop)
       (if (equal? arm "general")
           (start-server (rest-server-command t))
           (begin (prepare-workspace! arm dir t (root)) (values #f void))))
     (define tools (arm-tools arm dir base (path->string (build-path (root) arm "prepared"))))
     (define tool (or (findf (lambda (x) (equal? (tool-name x) (cadddr args))) tools) (raise-user-error 'try "no tool ~a" (cadddr args))))
     (displayln (with-handlers ([exn:fail? (lambda (e) (string-append "ERROR: " (exn-message e)))])
                  ((tool-run tool) (string->jsexpr (list-ref args 4)))))
     (stop)]
    [("tune")
     ;; tune ARM RUNS_DIR: the arm's five iterations (tuning.rkt), roots kept under tuning/<arm>/
     (define arm (cadr args))
     (define runs (path->complete-path (caddr args)))
     (define all (tasks))
     (define dev (chosen all "dev"))
     (define (run-development root out)
       (make-directory* out)
       (void (in-parallel (string->number (option "--parallel" "4")) dev (lambda (t) (run-task arm t out (option "--model" "sonnet") root))))
       (write-json-file (build-path out "summary.json") (summary (scores-of out))))
     (define (development dir)
       (copy-file (build-path tasks-root 'up "CONVENTIONS.md") (build-path dir "CONVENTIONS.md"))
       (for ([t (in-list dev)])
         (copy-directory/files (hash-ref t 'dir) (build-path dir (hash-ref t 'id)))))
     (define results
       (tune-arm! #:arm arm #:route arm #:initial (build-path arms-root arm) #:roots (let ([r (option "--roots" #f)]) (if r (path->complete-path r) (build-path tuning-root arm))) #:runs runs
                  #:run-development run-development
                  #:tune (lambda (k from to earlier)
                           (tune! #:work (build-path runs (format "tuner-~a" k)) #:arm arm #:from from #:to to
                                  #:placeholders '("{conventions}" "{question}" "{answer}")
                                  #:prepared-is (if (equal? arm "general")
                                                    "files on the Python programs' module path (its path is also the environment variable PREPARED): modules to import, notes to read"
                                                    "files copied into the agent's workspace: CQL libraries a query can include by name, views (`<name>.sof`) and tables (`CREATE VIEW <name> AS …` in `.sql` files) a query can read by name, notes")
                                  #:setting "answer one question about every patient of a clinic from its FHIR records"
                                  #:tools (arm-tools arm (build-path runs "no-directory") "http://server" "prepared")
                                  #:development development #:runs earlier
                                  #:try (list "racket" (path->string population-file) "try" arm)
                                  #:iteration k #:model (option "--tuner" "opus") #:agent-model (option "--model" "sonnet")
                                  #:guides? (not (equal? arm "general"))))))
     (for ([r (in-list results)])
       (printf "iter-~a: ~a of ~a right, ~a input tokens\n" (car r) (hash-ref (cdr r) 'right) (hash-ref (cdr r) 'tasks) (round (hash-ref (cdr r) 'input_tokens))))]
    [else (raise-user-error 'population "population.rkt run ARM OUT … | score RUN_DIR… | try ARM TASK TOOL JSON | tune ARM RUNS_DIR")]))

(module+ test
  (require rackunit)
  (check-true (right-answer? "boolean" 0 #t 1))
  (check-true (right-answer? "boolean" 0 #f (json-null)))
  (check-false (right-answer? "boolean" 0 #t "no"))
  (check-true (right-answer? "boolean" 0 #t "Yes"))
  (check-true (right-answer? "quantity" 0.05 7.2 7.24))
  (check-false (right-answer? "quantity" 0.05 7.2 7.3))
  (check-true (right-answer? "quantity" 0.05 7.2 (hasheq 'value 7.2 'unit "%")))
  (check-true (right-answer? "quantity" 0.05 7.2 "7.2"))
  (check-true (right-answer? "quantity" 0 (json-null) (json-null)))
  (check-false (right-answer? "quantity" 0 (json-null) 3))
  (check-false (right-answer? "quantity" 0 3 (json-null)))
  (check-true (right-answer? "count" 0 0 (json-null)))
  (check-true (right-answer? "count" 0 2 2.0))
  (check-false (right-answer? "count" 0 2 3))
  (check-equal? (absent-answer "boolean") #f)
  (check-equal? (absent-answer "count") 0)
  (check-regexp-match #rx"taken as none" (answer-sentence (hasheq 'kind "quantity" 'unit "mg/dL"))))
