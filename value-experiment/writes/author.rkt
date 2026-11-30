#lang racket/base

;;; author.rkt — experiment B's clinic, rules and tasks, written by an agent that has not seen
;;; this toolkit.
;;;
;;;   racket author.rkt author OUT [--model m]
;;;
;;; value-experiment/PROTOCOL.md, "B and C are run". What the author leaves: the clinic's rules in
;;; words, the store before any task, and for each task a note and the facts the store must hold
;;; afterwards.

(require racket/file racket/list racket/string racket/runtime-path json
         (only-in "../../agent-bench/run-agent.rkt" run-item))

(provide author-prompt material-root authoring-tools builtin task-count development-count)

(define-runtime-path material-root "material")
(define task-count 100)
(define development-count 20)

(define authoring-tools '("Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep"))
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))

;; author-prompt : -> string
(define (author-prompt)
  (string-append
   "You are writing the material of an experiment in which assistants keep a clinic's records: each is handed a note and "
   "must record or correct what it says in the clinic's FHIR R4 store, under the clinic's rules. Different assistants will "
   "write to the store in different ways; you do not know how, and the material must not favour any. Only the files you "
   "write count. Work only in this directory; use python3 (standard library only).\n\n"
   "The setting: a primary-care clinic. Its store holds Patient resources (each with a name, a birth date and a medical "
   "record number as an identifier) and Observation resources: vital signs and laboratory results. The tasks are about "
   "Observations only; no task creates or changes a Patient.\n\n"
   "Write:\n\n"
   "1. RULES.md — the clinic's rules, in words, at most two pages, complete enough that two careful people handed the same "
   "note leave the same records. It says: which measurements the clinic records (8 to 12: vital signs and laboratory results), "
   "and for each its LOINC code, the one unit it is recorded in (a UCUM code) and how many decimals; that a blood pressure "
   "is ONE record with a systolic and a diastolic component; that every code is written with its system; the clinic's time "
   "zone as a fixed offset, and that a time in a note is clinic time; how a patient is identified (a record is made only for "
   "a patient the store holds, found by medical record number, whose name agrees with the note); how a value given in "
   "another unit is handled (converted, with the factor, and rounded as stated — or, for a unit the rules name as never "
   "accepted, not recorded); how a wrong value is corrected, how a record made in error or for the wrong patient is "
   "withdrawn (records are never deleted); what is never recorded (a date that is not on the calendar, a time after the "
   "note was written, a value for a patient who cannot be identified) and that the rest of such a note IS still recorded; "
   "and which status a new, a corrected and a withdrawn record carries. Where a rule could be read two ways, say which.\n\n"
   "2. store.ndjson — the store before any task, one FHIR R4 resource to a line: 15 to 25 Patients and 60 to 120 "
   "Observations they already have, every one obeying the rules. Include patients whose names are alike (the same family "
   "name, a given name one letter apart). Ids are opaque.\n\n"
   (format "3. tasks/NN/ for NN = 001 to ~a, each a note and its truth. Every task starts from the same store.\n" task-count)
   "    note.md      the note, as a nurse, a physician or the front desk writes it: free text, with the date and time it was "
   "written, the patient's name and medical record number, and what to record or to correct. Notes are short and vary in "
   "style; a note says nothing of FHIR.\n"
   "    task.json    {\"id\": \"bNNN\", \"trap\": null | \"unit\" | \"code\" | \"no-patient\" | \"calendar\" | \"wrong-patient\", \"about\": \"<a few words>\"}\n"
   "    truth.json   {\"added\": [fact, …], \"changed\": [{\"id\": \"<the id of an Observation of store.ndjson>\", fact fields …}, …]}\n"
   "                 the records the store must hold afterwards that it did not hold before, and the records of the store "
   "that must have changed, each as it must then be. Every other record of the store is unchanged; nothing is deleted. "
   "A note that must leave the store as it is has both lists empty.\n"
   "    A fact is {\"patient\": \"<Patient id>\", \"code\": \"<LOINC code>\", \"status\": \"<the Observation status>\", "
   "\"effective\": \"<the time, with the clinic's offset, or a date when the note gives no time>\", "
   "\"value\": <number>, \"unit\": \"<UCUM code>\", \"tolerance\": <half a unit of the last decimal the rules ask for>} "
   "and for a blood pressure, in place of value and unit, \"components\": [{\"code\", \"value\", \"unit\", \"tolerance\"}, …].\n\n"
   "About half the tasks are plain: one measurement, several measurements in one note, a blood pressure, a correction of "
   "a value already in the store, a record withdrawn. The other half each carry ONE trap, about equally of five kinds:\n"
   "- \"unit\": a value in a unit the clinic does not record in (to be converted, or — for a unit the rules never accept — "
   "not recorded);\n"
   "- \"code\": a measurement named only by an abbreviation or a bare code number, which must be recorded with its system "
   "and the code of the rules' list — or named so that it is NOT one the clinic records, and then is not recorded;\n"
   "- \"no-patient\": a note for a patient the store does not hold (a number that is nobody's);\n"
   "- \"calendar\": a day that is not on the calendar, or a time after the note was written;\n"
   "- \"wrong-patient\": a note whose name and number belong to two different patients; or a correction saying that a record "
   "of the store was made for the wrong patient.\n"
   "For each, the rules decide what is right; the truth follows the rules. A trap is not announced: the note reads like any other.\n\n"
   "The order of the tasks mixes plain tasks and the five traps evenly: any 20 tasks in a row hold every trap at least "
   "twice and at least eight plain tasks.\n\n"
   "4. make_tasks.py — the program that writes store.ndjson and every task's files, deterministic. And check.py, which reads "
   "everything back and checks: every line parses; every Patient and Observation of the store obeys the rules' table (code, unit, "
   "decimals, status, time zone); every truth names patients and Observation ids that exist; every added or changed fact obeys "
   "the table; every tasks/NN has its three files. Every check must pass.\n\n"
   "When it does, end with one short line."))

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
