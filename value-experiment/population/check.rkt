#lang racket/base

;;; check.rkt — experiment C's tasks checked without choosing a route (PROTOCOL.md, "B and C are
;;; run": checked without choosing a route).
;;;
;;;   racket check.rkt check OUT [--model m] [--parallel k]   a checker works every answer out again
;;;   racket check.rkt disputes OUT                           where it differs from the truth
;;;   racket check.rkt adjudicate OUT [--model m]             an adjudicator decides each difference
;;;   racket check.rkt decide OUT                             the tasks kept and dropped -> kept.json
;;;
;;; The CHECKER is given each task's question, the conventions and the records — not the truth,
;;; and not which kinds of mess a task holds — and answers for every patient. Where it differs
;;; from the truth, the ADJUDICATOR is given the question, the conventions, that patient's records
;;; and the two answers unlabelled, and says which the question's words support, or neither. A
;;; task is dropped when any of its patients is decided against the truth or "neither".
;;; Neither agent has any part in an arm, and neither is told of this toolkit.

(require racket/file racket/list racket/string racket/runtime-path json
         (only-in file/sha1 sha1-bytes)
         (only-in "../../agent-bench/run-agent.rkt" run-item in-parallel read-json-file write-json-file)
         (only-in "population.rkt" tasks right-answer? absent-answer tasks-root))

(provide disputes-of a-first? kept-file)

(define-runtime-path kept-file "kept.json")
(define authoring-tools '("Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep"))
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))
(define batch 15)

(define (conventions-file) (build-path tasks-root 'up "CONVENTIONS.md"))

;; shown : Task -> jsexpr   a task's facts as a checker is told them: without the kinds of mess
(define (shown t) (hasheq 'id (hash-ref t 'id) 'kind (hash-ref t 'kind) 'unit (hash-ref t 'unit (json-null)) 'tolerance (hash-ref t 'tolerance 0)))

(define (checker-prompt)
  (string-append
   "You are checking the material of an experiment. This directory holds CONVENTIONS.md (a clinic's standing conventions for "
   "reading its records) and, under tasks/, one directory for each task: question.md (a question asked of every patient of a "
   "population), task.json (the kind of answer: \"boolean\" — yes or no; \"quantity\" — a number in the unit given, or none; "
   "\"count\" — a whole number) and data.ndjson (the population's records: FHIR R4 resources, one JSON object to a line).\n\n"
   "For every task, work out the answer for EVERY patient of its population from the records, by the question and the "
   "conventions. Nobody has told you the answers. Records are messy on purpose: read the question and the conventions closely, "
   "and look at what the records actually hold before you compute. Use python3 (standard library only).\n\n"
   "Write answers/<task id>.json for each task: one JSON object from each Patient id to its answer — true or false; a number, "
   "or null for none; a whole number. Work only in this directory. When every task has its answers file, end with one short line."))

(define (adjudicator-prompt)
  (string-append
   "You are settling disagreements in the material of an experiment. This directory holds CONVENTIONS.md (a clinic's standing "
   "conventions for reading its records), question.md (a question asked of every patient of a population), task.json (the kind "
   "of answer and its unit) and, under patients/, one directory for each patient in dispute: records.ndjson (every record of "
   "that patient: FHIR R4 resources, one to a line) and answers.json ({\"A\": …, \"B\": …}: two answers given for that patient "
   "by two parties; you are not told who gave which).\n\n"
   "For each patient, work out from the records, the question and the conventions what the answer is, and decide: is A right, "
   "is B right, or does the wording of the question and the conventions NOT decide between them (or support neither)? Read "
   "the records themselves; you may use python3 (standard library) to compute.\n\n"
   "Write verdicts.json: one JSON object from each patient id to {\"verdict\": \"A\" | \"B\" | \"neither\", \"reason\": \"<one or two "
   "sentences: what in the records and the words decides it>\"}. Work only in this directory. End with one short line."))

;; ---- the checker -------------------------------------------------------------------------------
(define (check! out model parallel)
  (define all (tasks))
  (define groups (let loop ([ts all]) (if (null? ts) '() (cons (take ts (min batch (length ts))) (loop (drop ts (min batch (length ts))))))))
  (void
   (in-parallel parallel (for/list ([g (in-list groups)] [i (in-naturals 1)]) (cons i g))
                (lambda (job)
                  (define work (build-path out (format "checker-~a" (car job))))
                  (define (prepare)
                    (define dir (resolve-path work))
                    (copy-file (conventions-file) (build-path dir "CONVENTIONS.md"))
                    (make-directory* (build-path dir "answers"))
                    (for ([t (in-list (cdr job))])
                      (define to (build-path dir "tasks" (hash-ref t 'id)))
                      (make-directory* to)
                      (copy-file (build-path (hash-ref t 'dir) "question.md") (build-path to "question.md"))
                      (copy-file (build-path (hash-ref t 'dir) "data.ndjson") (build-path to "data.ndjson"))
                      (write-json-file (build-path to "task.json") (shown t))))
                  (define rec (run-item (format "checker-~a" (car job)) (checker-prompt) work model authoring-tools
                                        #:prepare prepare #:builtin builtin #:timeout 7200 #:max-turns 300))
                  (printf "checker ~a: ~as, ~a turns\n" (car job) (hash-ref rec 'seconds) (hash-ref rec 'turns))
                  (flush-output)))))

;; checker-answers : out Task -> hash | #f   patient id -> answer
(define (checker-answers out t)
  (for/or ([d (in-list (directory-list out #:build? #t))] #:when (regexp-match? #rx"checker-[0-9]+$" (path->string d)))
    (define f (build-path d "answers" (string-append (hash-ref t 'id) ".json")))
    (and (file-exists? f)
         (let ([read (with-handlers ([exn:fail? (lambda (_) #f)]) (read-json-file f))])
           (and (hash? read) (for/hash ([(k v) (in-hash read)]) (values (symbol->string k) v)))))))

;; disputes-of : Task truth answers -> (listof (list patient truth-value checker-value))
(define (disputes-of t truth answers)
  (define kind (hash-ref t 'kind))
  (sort (for/list ([(patient value) (in-hash truth)]
                   #:unless (right-answer? kind (hash-ref t 'tolerance 0) value (hash-ref answers patient (absent-answer kind))))
          (list patient value (hash-ref answers patient (absent-answer kind))))
        string<? #:key car))

(define (truth-of t)
  (for/hash ([(k v) (in-hash (read-json-file (build-path (hash-ref t 'dir) "truth.json")))]) (values (symbol->string k) v)))

;; all-disputes : out -> (listof (cons Task disputes))   the tasks with any, and those the checker left unanswered
(define (all-disputes out)
  (for*/list ([t (in-list (tasks))]
              [answers (in-value (checker-answers out t))]
              [ds (in-value (if answers (disputes-of t (truth-of t) answers) 'unanswered))]
              #:unless (null? ds))
    (cons t ds)))

;; ---- the adjudicator ---------------------------------------------------------------------------
;; a-first? : task-id patient-id -> boolean   whether the truth's answer is shown as A (by the two
;; ids, so the same every time and unknown to the adjudicator)
(define (a-first? task patient) (even? (bytes-ref (sha1-bytes (string->bytes/utf-8 (string-append task "/" patient))) 0)))

;; patient-records : Task patient -> (listof string)   the lines of the task's records about one patient
(define (patient-records t patient)
  (for/list ([line (in-list (file->lines (build-path (hash-ref t 'dir) "data.ndjson")))]
             #:when (regexp-match? (regexp-quote patient) line))
    line))

(define (adjudicate! out model parallel)
  (void
   (in-parallel parallel (filter (lambda (d) (list? (cdr d))) (all-disputes out))
                (lambda (d)
                  (define t (car d))
                  (define id (hash-ref t 'id))
                  (define work (build-path out (format "adjudicator-~a" id)))
                  (define (prepare)
                    (define dir (resolve-path work))
                    (copy-file (conventions-file) (build-path dir "CONVENTIONS.md"))
                    (copy-file (build-path (hash-ref t 'dir) "question.md") (build-path dir "question.md"))
                    (write-json-file (build-path dir "task.json") (shown t))
                    (for ([p (in-list (cdr d))])
                      (define to (build-path dir "patients" (car p)))
                      (make-directory* to)
                      (display-lines-to-file (patient-records t (car p)) (build-path to "records.ndjson"))
                      (write-json-file (build-path to "answers.json")
                                       (if (a-first? id (car p)) (hasheq 'A (cadr p) 'B (caddr p)) (hasheq 'A (caddr p) 'B (cadr p))))))
                  (define rec (run-item (format "adjudicator-~a" id) (adjudicator-prompt) work model authoring-tools
                                        #:prepare prepare #:builtin builtin #:timeout 3600 #:max-turns 150))
                  (printf "adjudicator ~a: ~a patients, ~as\n" id (length (cdr d)) (hash-ref rec 'seconds))
                  (flush-output)))))

;; verdicts : out Task disputes -> (listof (list patient 'truth | 'checker | 'neither reason))
(define (verdicts out t ds)
  (define f (build-path out (format "adjudicator-~a" (hash-ref t 'id)) "verdicts.json"))
  (define read (if (file-exists? f) (with-handlers ([exn:fail? (lambda (_) (hasheq))]) (read-json-file f)) (hasheq)))
  (for/list ([p (in-list ds)])
    (define v (hash-ref read (string->symbol (car p)) (hasheq)))
    (define said (and (hash? v) (hash-ref v 'verdict #f)))
    (list (car p)
          (cond [(member said '("A" "B")) (if (eq? (equal? said "A") (a-first? (hash-ref t 'id) (car p))) 'truth 'checker)]
                [else 'neither])
          (if (hash? v) (hash-ref v 'reason "") ""))))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define out (and (>= (length args) 2) (path->complete-path (cadr args))))
  (case (and (pair? args) (car args))
    [("check") (check! out (option "--model" "opus") (string->number (option "--parallel" "5")))]
    [("disputes")
     (define ds (all-disputes out))
     (printf "~a tasks; ~a with a difference between the checker and the truth; ~a patients in dispute\n" (length (tasks)) (length ds)
             (for/sum ([d (in-list ds)]) (if (list? (cdr d)) (length (cdr d)) 0)))
     (for ([d (in-list ds)]) (printf "  ~a: ~a\n" (hash-ref (car d) 'id) (if (list? (cdr d)) (length (cdr d)) "no answers from the checker")))]
    [("adjudicate") (adjudicate! out (option "--model" "opus") (string->number (option "--parallel" "4")))]
    [("decide")
     (define all (tasks))
     (define ds (all-disputes out))
     (define decided
       (for/list ([d (in-list ds)])
         (define vs (if (list? (cdr d)) (verdicts out (car d) (cdr d)) '()))
         (list (hash-ref (car d) 'id)
               (and (list? (cdr d)) (for/and ([v (in-list vs)]) (eq? (cadr v) 'truth)))
               (for/list ([v (in-list vs)]) (hasheq 'patient (car v) 'for (symbol->string (cadr v)) 'reason (caddr v))))))
     (define dropped (for/list ([d (in-list decided)] #:unless (cadr d)) (car d)))
     (write-json-file kept-file
                      (hasheq 'tasks (length all)
                              'kept (for/list ([t (in-list all)] #:unless (member (hash-ref t 'id) dropped)) (hash-ref t 'id))
                              'dropped dropped
                              'disputed (for/hasheq ([d (in-list decided)]) (values (string->symbol (car d)) (caddr d)))))
     (printf "~a tasks: ~a disputed by the checker, ~a upheld, ~a dropped (~a)\n" (length all) (length decided)
             (count cadr decided) (length dropped) (string-join dropped ", "))]
    [else (raise-user-error 'check "check.rkt check|disputes|adjudicate|decide OUT")]))

(module+ test
  (require rackunit)
  (check-equal? (disputes-of (hasheq 'kind "boolean" 'tolerance 0) (hash "a" #t "b" #f "c" #t) (hash "a" #t "b" #t))
                '(("b" #f #t) ("c" #t #f)))
  (check-equal? (disputes-of (hasheq 'kind "quantity" 'tolerance 0.05) (hash "a" 7.2 "b" (json-null)) (hash "a" 7.23 "b" (json-null))) '())
  (check-true (boolean? (a-first? "c01" "p1"))))
