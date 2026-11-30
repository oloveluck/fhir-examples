#lang racket/base

;;; author.rkt — experiment C's tasks, written by an agent that has not seen this toolkit.
;;;
;;;   racket author.rkt author OUT [--model m]     the author's session; its files put under tasks/
;;;
;;; value-experiment/PROTOCOL.md, "B and C are run". The author is started in an empty directory
;;; with Python and the file tools, told the clinical setting, the kinds of question and the kinds
;;; of mess, and nothing of this toolkit. What it leaves: a generator, and for each task a
;;; question, its records and each patient's answer.

(require racket/file racket/list racket/string racket/runtime-path json
         (only-in "../../agent-bench/run-agent.rkt" run-item read-json-file))

(provide author-prompt tasks-root authoring-tools builtin task-count development-count)

(define-runtime-path tasks-root "tasks")
(define task-count 75)
(define development-count 15)

(define authoring-tools '("Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep"))
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))

;; author-prompt : -> string
(define (author-prompt)
  (string-append
   "You are writing the material of an experiment in which analysts answer questions about the patients of a clinic "
   "from its records. Some analysts will use a query language and some a general programming language; you do not know "
   "which, and the material must not favour either. Only the files you write count. Work only in this directory; use "
   "python3 (standard library only).\n\n"
   "The setting: a primary-care clinic that follows adults with diabetes, hypertension and chronic kidney disease. Its "
   "records are FHIR R4 resources as a FHIR server exports them: Patient, Observation (laboratory results and vital signs), "
   "and where a question needs them Condition, Encounter and MedicationRequest. Use real LOINC, SNOMED CT and UCUM codes, "
   "with their systems, as a real export would.\n\n"
   (format "Write ~a tasks. A task is:\n" task-count)
   "- a population of 20 to 40 patients and their records (at most 800 resources in all);\n"
   "- ONE question, in words, asked of every patient of the population — of one of three kinds: WHO MEETS A RULE (yes or no "
   "for each patient), THE LATEST VALUE of something (a number with its unit, or none), or A COUNT IN A WINDOW of time (a whole "
   "number). A question names its dates and times itself (\"as of 30 June 2025\", \"between … and …\"): never today or now;\n"
   "- the truth: each patient's answer.\n\n"
   "Your program DECIDES each patient's answer first and then writes records that give that answer, so the truth is known "
   "by construction and not computed from the records afterwards.\n\n"
   "Real records are messy, and the tasks must be too. Five kinds of mess, each of which must be what decides the answer "
   "for at least two patients of every task that has it:\n"
   "1. a Period where a dateTime is usual (an Observation with effectivePeriod, not effectiveDateTime);\n"
   "2. a second unit (the same measurement recorded by some sources in another unit, which must be converted to compare);\n"
   "3. a result entered in error (a record whose status says it must not count);\n"
   "4. a second coding (the same measurement under another code, or a record carrying two codings);\n"
   "5. a time zone at midnight (a time written with an offset, close enough to the edge of a day or of the question's window "
   "that reading it carelessly puts it on the wrong side).\n"
   "A task has one, two or three kinds of mess, or none: each kind is in at least 20 tasks, and about 8 tasks have none. In every "
   "task at least a third of the patients have plain records.\n\n"
   "The question's words must decide every answer. Wherever a careful analyst would have to ask how to read a record — which "
   "codes count as the measurement, how to convert a unit and with which factor, whether a result entered in error counts, "
   "what time a Period stands for, in which time zone a day or a window is taken, what \"latest\" means when two results have "
   "the same time — the task says so: in the question itself, or in a standing CONVENTIONS.md of the clinic (one file, the same "
   "for every task, at most a page) that every analyst is given with every question. Say it as a clinic would say it, not as a "
   "specification. Nothing in the question or the conventions may name FHIR element names or say how to compute.\n\n"
   "Write these files:\n"
   "- CONVENTIONS.md\n"
   "- generate.py — the program that makes every task, deterministic (fixed seeds): running it again writes the same files.\n"
   "- check.py — written AFTER generate.py and apart from it: it reads each task's records and question facts back and works every "
   "patient's answer out from the records alone, by the question and the conventions, and compares it with the truth. Every task "
   "must pass it; where it differs, find which of the two is wrong and fix it.\n"
   "- tasks/NN/ for NN = 01 to " (number->string task-count) ", each holding:\n"
   "    question.md   the question, as an analyst is asked it (a few sentences)\n"
   "    task.json     {\"id\": \"cNN\", \"kind\": \"boolean\" | \"quantity\" | \"count\", \"unit\": <the UCUM code a quantity answer is in, else null>, "
   "\"tolerance\": <how far a quantity answer may be from the truth and still be right: half a unit of the last decimal the question asks for; 0 otherwise>, "
   "\"mess\": [the kinds of mess in it, as numbers 1 to 5]}\n"
   "    data.ndjson   every resource of the population, one JSON object to a line\n"
   "    truth.json    {\"<Patient id>\": <answer>, …} with EVERY patient of the population: true or false; a number, or null for none; a whole number\n\n"
   "The order of the tasks mixes the three kinds of question and the kinds of mess evenly: any 15 tasks in a row hold every kind "
   "of question and every kind of mess. Between them the tasks ask about different things (glycaemic control, blood pressure, "
   "kidney function, lipids, weight, visits, prescriptions …), not one question with the numbers changed.\n\n"
   "For a yes-or-no question between a third and two thirds of a population's answers are yes. Keep values away from a "
   "question's threshold unless the question says which side the threshold is on. Resource ids are opaque (no id says anything "
   "about the answer or the mess). Every resource is valid FHIR R4.\n\n"
   "When every task passes check.py, end with one short line."))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (case (and (pair? args) (car args))
    [("author")
     (define out (cadr args))
     (define work (build-path out "author"))
     (define rec (run-item "author" (author-prompt) work (option "--model" "opus") authoring-tools
                           #:builtin builtin #:timeout 7200 #:max-turns 300))
     (printf "author: ~as, ~a input tokens, ~a turns, status ~a\n" (hash-ref rec 'seconds) (hash-ref rec 'input_tokens)
             (hash-ref rec 'turns) (hash-ref rec 'status))]
    [else (raise-user-error 'author "author.rkt author OUT [--model m]")]))
