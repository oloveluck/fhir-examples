#lang racket/base

;;; prepare.rkt — the general route of FHIR-AgentBench, prepared and tuned by an agent on its side
;;; (value-experiment/PROTOCOL.md, "A1's untangling").
;;;
;;;   racket prepare.rkt dev > dev-50.json                 every third question of valid-150
;;;   racket prepare.rkt tune RUNS_DIR --roots DIR         five iterations on dev-50.json
;;;   racket prepare.rkt try QUESTION TOOL JSON --arms DIR  one call of one tool, as an agent makes it
;;;   racket prepare.rkt prepared ARM_DIR                   print the FAB_PREPARED directory of an arm
;;;
;;; The arm is `rest-tools` of run.rkt (get, python, answer over a plain FHIR REST server). What
;;; is tuned is an arm directory: prompt.md — the words added to the agents' fixed prompt — and
;;; prepared/, which is on their Python path. The tuner (tuning.rkt, as for experiments B and C)
;;; is given the development questions with their truths and the training material the tables arm
;;; rests on: the train split's questions, queries and recorded answers, the examples directory
;;; made from them, the benchmark's schema.
;;;
;;; Environment: FAB_REST (the server), FAB_REPO (the benchmark's checkout: its split file and its
;;; grader), FAB_EXAMPLES (make-examples' directory).

(require racket/file racket/list racket/string racket/system racket/runtime-path json
         (only-in "../run-agent.rkt" read-json-file write-json-file)
         (only-in "../tool-server.rkt" tool-name tool-run)
         (only-in "../../value-experiment/tuning.rkt" tune! tune-arm!)
         (only-in "make-sample.rkt" read-csv)
         (only-in "rest-server.rkt" rest-tools)
         (only-in "run.rkt" prompt))

(provide every-third prepared-of summary-of)

(define-runtime-path here ".")
(define-runtime-path valid-file "valid-150.json")
(define-runtime-path dev-file "dev-50.json")
(define-runtime-path schema-file "schema.md")
(define-runtime-path arm-dir "arms/rest")
(define-runtime-path score-script "score.sh")
(define-runtime-path prepare-file "prepare.rkt")

;; every-third : (listof X) -> (listof X)   the first, the fourth, the seventh …
(define (every-third xs) (for/list ([x (in-list xs)] [i (in-naturals)] #:when (zero? (modulo i 3))) x))

(define (rest-base) (or (getenv "FAB_REST") "http://localhost:8765"))
(define (repo) (or (getenv "FAB_REPO") (raise-user-error 'prepare "set FAB_REPO to the benchmark's checkout")))

;; split-rows : -> (listof (hash symbol string))   the benchmark's questions with their queries and answers
(define (split-rows)
  (define rows (read-csv (file->string (build-path (repo) "final_dataset" "questions_answers_sql_fhir.csv"))))
  (define header (map string->symbol (car rows)))
  (for/list ([r (in-list (cdr rows))] #:when (= (length r) (length header)))
    (for/hasheq ([k (in-list header)] [v (in-list r)]) (values k v))))

;; prepared-of : path -> (or/c #f path)   an arm directory as FAB_PREPARED: its prepared/ with
;; prompt.md put there as PROMPT.md — or #f when the arm holds nothing (the arm unprepared)
(define (prepared-of arm)
  (define words (let ([f (build-path arm "prompt.md")]) (if (file-exists? f) (file->string f) "")))
  (define dir (build-path arm "prepared"))
  (define files (if (directory-exists? dir) (filter (lambda (p) (not (member (path->string p) '(".keep" "PROMPT.md" "__pycache__")))) (directory-list dir)) '()))
  (cond [(and (string=? (string-trim words) "") (null? files)) #f]
        [else (make-directory* dir)
              (display-to-file words (build-path dir "PROMPT.md") #:exists 'truncate)
              (path->complete-path dir)]))

;; call-with-prepared : path (-> X) -> X   the thunk with FAB_PREPARED naming the arm (or unset)
(define (call-with-prepared arm thunk)
  (define env (environment-variables-copy (current-environment-variables)))
  (define dir (prepared-of arm))
  (if dir
      (environment-variables-set! env #"FAB_PREPARED" (path->bytes dir))
      (environment-variables-set! env #"FAB_PREPARED" #f))
  (parameterize ([current-environment-variables env]) (thunk)))

;; summary-of : (listof jsexpr) (listof jsexpr) -> jsexpr   a scored run: the grader's rows and the sessions' records
(define (summary-of graded records)
  (define (mean xs) (if (null? xs) 0 (exact->inexact (/ (apply + xs) (length xs)))))
  (define (field k) (filter real? (map (lambda (r) (hash-ref r k #f)) records)))
  (hasheq 'tasks (length graded)
          'right (count (lambda (g) (equal? (format "~a" (hash-ref g 'answer_correctness "0")) "1")) graded)
          'input_tokens (mean (field 'input_tokens)) 'output_tokens (mean (field 'output_tokens))
          'calls (mean (field 'turns)) 'seconds (mean (field 'seconds))))

;; run-development : path path natural string -> void   the arm at root/rest on the development
;; questions, graded by the benchmark's own grader, each session given its score for the tuner
(define (run-development root out parallel model)
  (define racket (find-executable-path "racket"))
  (call-with-prepared (build-path root "rest")
    (lambda ()
      (unless (system* racket "-l-" "fhir-examples/agent-bench/fab/run" "--resume" "--parallel" (number->string parallel) "--model" model
                       "rest-tools" (path->string dev-file) (path->string out))
        (error 'prepare "the development run failed"))))
  (unless (directory-exists? (build-path out "eval"))
    (unless (system* (find-executable-path "bash") (path->string score-script) (path->string out) model)
      (error 'prepare "the grader failed")))
  (define graded (read-json-file (build-path out "eval" "agent_results_eval.json")))
  (for ([g (in-list graded)])
    (define dir (build-path out (hash-ref g 'question_id)))
    (when (directory-exists? dir)
      (write-json-file (build-path dir "score.json")
                       (hasheq 'right (equal? (format "~a" (hash-ref g 'answer_correctness "0")) "1")
                               'question (hash-ref g 'question "") 'true_answer (hash-ref g 'true_answer "")
                               'agent_answer (hash-ref g 'agent_answer "")))))
  (define records
    (for/list ([g (in-list graded)] #:when (file-exists? (build-path out (hash-ref g 'question_id) "record.json")))
      (read-json-file (build-path out (hash-ref g 'question_id) "record.json"))))
  (write-json-file (build-path out "summary.json") (summary-of graded records)))

;; development : path -> void   what the tuner is given beside its arm: the development questions
;; with their truths, the agents' fixed prompt, the training material
(define (development dir)
  (define dev (read-json-file dev-file))
  (define rows (split-rows))
  (define by-id (for/hash ([r (in-list rows)]) (values (hash-ref r 'question_id) r)))
  (write-json-file (build-path dir "questions.json")
                   (for/list ([q (in-list dev)])
                     (define r (hash-ref by-id (hash-ref q 'question_id) (hasheq)))
                     (hasheq 'question_id (hash-ref q 'question_id) 'question (hash-ref q 'question) 'assumption (hash-ref q 'assumption)
                             'patient_fhir_id (hash-ref q 'patient_fhir_id)
                             'true_answer (hash-ref r 'true_answer "") 'the_benchmarks_query (hash-ref r 'sql_query ""))))
  (display-to-file (string-append "The prompt an agent is given, for the first development question, before the words of `arm/prompt.md` "
                                  "(which follow it):\n\n"
                                  (call-with-prepared (build-path dir "no-arm")
                                    (lambda () (prompt "rest-tools" (rest-base) (car dev) "<the question's directory>/answer.json"))))
                   (build-path dir "FIXED-PROMPT.md"))
  (define train (build-path dir "train"))
  (make-directory* train)
  (copy-file schema-file (build-path train "schema.md"))
  (copy-directory/files (or (getenv "FAB_EXAMPLES") (raise-user-error 'prepare "set FAB_EXAMPLES")) (build-path train "examples"))
  (write-json-file (build-path train "train.json")
                   (for/list ([r (in-list rows)] #:when (equal? (hash-ref r 'split "") "train"))
                     (for/hasheq ([k (in-list '(question assumption sql_query true_answer patient_fhir_id template))]) (values k (hash-ref r k "")))))
  (display-to-file
   (string-append
    "# The training material\n\n"
    "The questions come from a benchmark whose answers were computed by SQL over a relational export of the same hospital data "
    "(`schema.md` describes that schema). Your agents do not have those tables: they have the FHIR server. The material is here "
    "for what it says about what each kind of question MEANS.\n\n"
    "- `train.json`: the training split, 2,098 questions, each with the SQL that answers it and the recorded answer.\n"
    "- `examples/`: the same split sorted by kind of question (`kinds.md`), a worked example to a kind (`<n>.md`), and how the "
    "questions' time phrases are written in the queries (`phrases.md`).\n"
    "- `schema.md`: the relational schema the queries are written for.\n\n"
    "`../questions.json` holds the development questions, each with its recorded answer and the benchmark's own query. "
    "An answer is judged right by a model comparing it with the recorded answer.\n")
   (build-path train "README.md")))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (case (and (pair? args) (car args))
    [("dev") (write-json (every-third (read-json-file valid-file))) (newline)]
    [("prepared") (let ([d (prepared-of (path->complete-path (cadr args)))]) (when d (displayln (path->string d))))]
    [("try")
     ;; try QUESTION TOOL JSON --arms DIR: one call of one of the arm's tools in a directory kept for the question
     (define arm (build-path (path->complete-path (option "--arms" (path->string arm-dir))) "rest"))
     (define work (build-path (find-system-path 'temp-dir) "fab-try" (cadr args)))
     (make-directory* work)
     (define tools (rest-tools (path->string work) (rest-base) (let ([d (prepared-of arm)]) (and d (path->string d)))))
     (define tool (or (findf (lambda (t) (equal? (tool-name t) (caddr args))) tools) (raise-user-error 'try "no tool ~a" (caddr args))))
     (displayln (with-handlers ([exn:fail? (lambda (e) (string-append "ERROR: " (exn-message e)))])
                  ((tool-run tool) (string->jsexpr (cadddr args)))))]
    [("tune")
     (define runs (path->complete-path (cadr args)))
     (define roots (path->complete-path (option "--roots" (path->string (build-path runs "roots")))))
     (define parallel (string->number (option "--parallel" "4")))
     (define model (option "--model" "sonnet"))
     (define results
       (tune-arm! #:arm "rest" #:route "rest" #:initial arm-dir #:roots roots #:runs runs
                  #:run-development (lambda (root out) (run-development root out parallel model))
                  #:tune (lambda (k from to earlier)
                           (tune! #:work (build-path runs (format "tuner-~a" k)) #:arm "rest" #:from from #:to to
                                  #:placeholders '()
                                  #:prepared-is (string-append
                                                 "a directory on the agent's Python module path (its `python` tool; the environment "
                                                 "variable PREPARED names it): a library, notes, extracts you computed. `arm/prompt.md` "
                                                 "has no placeholders: it is the words that FOLLOW the agent's fixed prompt, which "
                                                 "`dev/FIXED-PROMPT.md` shows (do not write `prepared/PROMPT.md`: it is made from prompt.md). "
                                                 "The training material is in `dev/train/` (read its README)")
                                  #:setting "answer a question about one patient from a hospital's records on a FHIR server"
                                  #:tools (rest-tools (path->string (build-path runs "no-directory")) "http://server" "<the prepared directory>")
                                  #:development development #:runs earlier
                                  #:try (list "racket" (path->string prepare-file) "try")
                                  #:iteration k #:model (option "--tuner" "opus") #:agent-model model #:guides? #f))))
     (for ([r (in-list results)])
       (printf "iter-~a: ~a of ~a right, ~a input tokens\n" (car r) (hash-ref (cdr r) 'right) (hash-ref (cdr r) 'tasks)
               (round (hash-ref (cdr r) 'input_tokens))))]
    [else (raise-user-error 'prepare "prepare.rkt dev | tune RUNS_DIR [--roots DIR] | try QUESTION TOOL JSON [--arms DIR] | prepared ARM_DIR")]))

(module+ test
  (require rackunit)
  (check-equal? (every-third '(a b c d e f g)) '(a d g))
  (check-equal? (summary-of (list (hasheq 'answer_correctness "1") (hasheq 'answer_correctness 0))
                            (list (hasheq 'input_tokens 10 'output_tokens 2 'turns 3 'seconds 1.0) (hasheq 'input_tokens 30 'output_tokens 4 'turns 5 'seconds 3.0)))
                (hasheq 'tasks 2 'right 1 'input_tokens 20.0 'output_tokens 3.0 'calls 4.0 'seconds 2.0))
  ;; an arm that holds nothing is the arm unprepared; one with words or a file is its prepared directory
  (let ([arm (make-temporary-file "arm-~a" 'directory)])
    (make-directory (build-path arm "prepared"))
    (display-to-file "" (build-path arm "prompt.md"))
    (check-false (prepared-of arm))
    (display-to-file "Use `clinic`." (build-path arm "prompt.md") #:exists 'truncate)
    (check-equal? (file->string (build-path (prepared-of arm) "PROMPT.md")) "Use `clinic`.")
    (delete-directory/files arm)))
