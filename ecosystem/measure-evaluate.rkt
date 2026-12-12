#lang racket/base

;;; measure-evaluate.rkt — Measure evaluation (cql/measure) held to the reference engine, question
;;; by question. The fhir repository's docs/ecosystem-alignment-plan.md, phase E.
;;;
;;;   racket ecosystem/measure-evaluate.rkt ask     ask the reference engine every question and KEEP
;;;                                                 its answers (truth/measure-evaluate.jsonl.gz);
;;;                                                 done once, before this toolkit was asked
;;;
;;; Two sets of questions:
;;;   ecqm   the 71 eCQMs of ecqm-content-qicore-2024 (ecqm.rkt) over their own test patients, the
;;;          cases loaded together with ids made unique: each patient's individual report, and for
;;;          each measure the summary ("population") and the subject list
;;;   who    WHO's 41 immunization indicators over the guide's example patients, the same three ways
;;; A Question is (question set measure type subject): type is "subject" | "subject-list" |
;;; "population"; subject a Patient's id, or #f.
;;;
;;; The kept truth is one JSON line a question: the engine's answer as the bridge printed it, a
;;; MeasureReport without its `evaluatedResource` list (the engine names every resource it read) —
;;; or the engine's error.
;;; (MADiE's expected individual reports for the same patients are the other third party: they are
;;; the content's own, read from it.)

(require racket/contract racket/list racket/string racket/match racket/port racket/runtime-path
         json file/gzip file/gunzip
         "guides.rkt" "ecqm.rkt" "reference.rkt")

(provide (struct-out question)
         (contract-out
          [questions (-> (listof question?))]
          ;; kept-truth : -> (hash Question -> Answer) | #f
          [kept-truth (-> (or/c #f hash?))]))

(struct question (set measure type subject) #:transparent)

(define-runtime-path truth-file "truth/measure-evaluate.jsonl.gz")
(define who-guide "smart.who.int.immunizations")
(define who-period '("2024-01-01" . "2024-12-31"))

(define (who) (findf (lambda (g) (equal? (guide-name g) who-guide)) guides))

(define (ids-of resources type)
  (sort (for/list ([r (in-list resources)] #:when (equal? (hash-ref r 'resourceType #f) type)) (hash-ref r 'id)) string<?))

;; questions : -> (listof Question)   what is fetched, in a fixed order
(define (questions)
  (append
   (if (ecqm-ready?)
       (for*/list ([m (in-list (ecqm-measures))]
                   [q (in-list (append (for/list ([p (in-list (ids-of (ecqm-flat m) "Patient"))]) (question "ecqm" m "subject" p))
                                       (list (question "ecqm" m "population" #f) (question "ecqm" m "subject-list" #f))))])
         q)
       '())
   (if (and (who) (guide-file (who)))
       (let* ([rs (map cdr (guide-resources (who)))] [patients (ids-of rs "Patient")])
         (for*/list ([m (in-list (ids-of rs "Measure"))]
                     [q (in-list (append (for/list ([p (in-list patients)]) (question "who" m "subject" p))
                                         (list (question "who" m "population" #f) (question "who" m "subject-list" #f))))])
           q))
       '())))

;; ---- the reference's answers --------------------------------------------------------------------
;; command : Question -> Command   the sources are the same for every question of a measure, so the
;; engine keeps its repository and its compiled libraries between them (`reuse`)
(define (command q)
  (match-define (question set m type subject) q)
  (define-values (sources start end)
    (cond [(equal? set "ecqm")
           (let-values ([(s e) (ecqm-period m)])
             (values (map path->string (list (ecqm-library-directory) (ecqm-measure-file m) (ecqm-valueset-directory)
                                             (ecqm-flat-directory m)))
                     s e))]
          [else (values (list (path->string (guide-file (who)))) (car who-period) (cdr who-period))]))
  (define base (hasheq 'op "measure-evaluate" 'repository sources 'reuse #t 'measure (string-append "Measure/" m)
                       'periodStart start 'periodEnd end 'reportType type))
  (if subject (hash-set base 'subject (string-append "Patient/" subject)) base))

;; reduced : Answer -> Answer   what is kept of it
(define (reduced a)
  (define r (hash-ref a 'ok #f))
  (cond [(hash? r) (hasheq 'ok (for/hasheq ([(k v) (in-hash r)] #:unless (memq k '(evaluatedResource text))) (values k v)))]
        [else (hasheq 'error (hash-ref a 'error (hasheq 'message "no answer")))]))

(define (question->json q)
  (hasheq 'set (question-set q) 'measure (question-measure q) 'type (question-type q) 'subject (or (question-subject q) (json-null))))
(define (json->question j)
  (question (hash-ref j 'set) (hash-ref j 'measure) (hash-ref j 'type)
            (let ([s (hash-ref j 'subject)]) (and (string? s) s))))

(define (ask!)
  (define qs (questions))
  (define by-measure (group-by (lambda (q) (cons (question-set q) (question-measure q))) qs))
  (define out (open-output-bytes))
  (for ([group (in-list by-measure)] [i (in-naturals 1)])
    (define t0 (current-inexact-milliseconds))
    (define answers (ask-reference (map command group)))
    (eprintf "~a/~a ~a: ~a questions, ~a s\n" i (length by-measure) (question-measure (car group)) (length group)
             (quotient (round (inexact->exact (- (current-inexact-milliseconds) t0))) 1000))
    (for ([q (in-list group)] [a (in-list answers)])
      (write-json (hasheq 'question (question->json q) 'answer (reduced a)) out)
      (newline out)))
  (define bytes (get-output-bytes out))
  (call-with-output-file truth-file #:exists 'truncate
    (lambda (o) (gzip-through-ports (open-input-bytes bytes) o #f (current-seconds))))
  (printf "~a questions asked and kept in ~a (~a bytes)\n" (length qs) truth-file (file-size truth-file)))

(define (kept-truth)
  (and (file-exists? truth-file)
       (let ([text (open-output-bytes)])
         (call-with-input-file truth-file (lambda (i) (gunzip-through-ports i text)))
         (for/hash ([line (in-lines (open-input-bytes (get-output-bytes text)))] #:unless (equal? line ""))
           (define j (string->jsexpr line))
           (values (json->question (hash-ref j 'question)) (hash-ref j 'answer))))))

(module+ main
  (require racket/cmdline)
  (define mode (command-line #:args ([mode "report"]) mode))
  (cond
    [(equal? mode "ask") (ask!)]
    [else (printf "~a questions; ~a kept answers\n" (length (questions)) (let ([t (kept-truth)]) (if t (hash-count t) 0)))]))
