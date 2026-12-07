#lang racket/base

;;; verdicts.rkt — experiment G: does a program in a guide's language compile exactly when HL7's
;;; validator accepts the resource it states? (PROTOCOL.md, "G".)
;;;
;;; The cases and HL7's verdicts are ../verify/profile-cases.rkt's (the guide by PROFILE_GUIDE,
;;; its verdicts by PROFILE_TRUTH; `--all`, `--fresh`, `--third` choose the set). For each case,
;;; claimed as its profile:
;;;   the LANGUAGE'S verdict is 'compiles when `guide-form/how` writes the resource as a form of
;;;   the profile's word and that form, held to the guide as a module's build holds it, has no
;;;   error; 'no-form when the words cannot state the resource; 'error when the form has one.
;;;
;;;   racket verdicts.rkt [--all|--fresh|--third] [--keep FILE]

(require racket/list racket/string racket/cmdline json
         fhir/ig/guide
         "../verify/profile-cases.rkt")

;; A Row is (list profile case hl7-valid? language-verdict validator-valid? note)

;; claimed : Profile jsexpr -> jsexpr   the resource as one that claims the profile alone
(define (claimed p resource)
  (hash-set resource 'meta
            (hash-set (let ([m (hash-ref resource 'meta #f)]) (if (hash? m) m (hasheq))) 'profile (list (profile-url p)))))

;; language-verdict : Guide Profile jsexpr -> (values verdict note)
(define (language-verdict g p resource)
  (define word (string->symbol p))
  (with-handlers ([exn:fail? (lambda (e) (values 'raised (exn-message e)))])
    (define-values (form how) (guide-form/how g (claimed p resource) word))
    (cond [(not form) (values 'no-form "")]
          [else
           (define-values (_json findings) (guide-findings g form))
           (define errors (filter (lambda (f) (member (finding-severity f) '("error" "fatal"))) findings))
           (if (null? errors) (values 'compiles (symbol->string how)) (values 'error (finding-message (car errors))))])))

;; rows : -> (listof Row)
(define (rows)
  (define g (open-guide (path->string guide-package)))
  (for*/list ([p (in-list (profiles))] [t (in-value (truth p))] [c (in-list (cases p))])
    (define-values (verdict note) (language-verdict g p (cdr c)))
    (list p (car c) (hash-ref t (car c)) verdict (toolkit-valid? p (cdr c)) note)))

;; report : (listof Row) -> void
(define (report rs)
  (define (compiles? r) (eq? (cadddr r) 'compiles))
  (define (hl7 r) (caddr r))
  (define (validator r) (list-ref r 4))
  (define n (length rs))
  (define agree (count (lambda (r) (eq? (hl7 r) (compiles? r))) rs))
  (define passed (filter (lambda (r) (and (compiles? r) (not (hl7 r)))) rs))
  (define refused (filter (lambda (r) (and (not (compiles? r)) (hl7 r))) rs))
  (define apart (filter (lambda (r) (not (eq? (validator r) (compiles? r)))) rs))
  (printf "~a cases of ~a profiles; HL7's validator accepts ~a\n" n (length (remove-duplicates (map car rs))) (count hl7 rs))
  (printf "the language's verdict is HL7's on ~a of ~a (~a%)\n" agree n (/ (round (* 1000.0 (/ agree n))) 10))
  (printf "  compiles though HL7 refuses the resource: ~a\n" (length passed))
  (printf "  does not compile though HL7 accepts it:   ~a\n" (length refused))
  (for ([r (in-list refused)]) (printf "    ~a ~a: ~a ~a\n" (car r) (cadr r) (cadddr r) (list-ref r 5)))
  (printf "this toolkit's validator's own verdict is HL7's on ~a\n" (count (lambda (r) (eq? (hl7 r) (validator r))) rs))
  (printf "the language's verdict differs from the validator's on ~a\n" (length apart))
  (for ([r (in-list apart)]) (printf "    ~a ~a: ~a ~a (validator: ~a, HL7: ~a)\n" (car r) (cadr r) (cadddr r) (list-ref r 5) (validator r) (hl7 r)))
  (printf "of the ~a programs that do not compile: no form states the resource ~a, the form has an error ~a~a\n"
          (count (lambda (r) (not (compiles? r))) rs)
          (count (lambda (r) (eq? (cadddr r) 'no-form)) rs) (count (lambda (r) (eq? (cadddr r) 'error)) rs)
          (let ([k (count (lambda (r) (eq? (cadddr r) 'raised)) rs)]) (if (zero? k) "" (format ", raised ~a" k))))
  (printf "of the ~a that compile: in the guide's words ~a, element by element ~a, by type ~a\n"
          (count compiles? rs)
          (count (lambda (r) (and (compiles? r) (equal? (list-ref r 5) "words"))) rs)
          (count (lambda (r) (and (compiles? r) (equal? (list-ref r 5) "plain"))) rs)
          (count (lambda (r) (and (compiles? r) (equal? (list-ref r 5) "type"))) rs)))

(module+ main
  (define keep #f)
  (command-line
   #:once-any
   [("--all") "every profile two examples claim" (current-profile-set 'all)]
   [("--fresh") "the second set" (current-profile-set 'fresh)]
   [("--third") "the third set" (current-profile-set 'third)]
   #:once-each
   [("--keep") file "write every case's verdicts as JSON" (set! keep file)])
  (define rs (rows))
  (report rs)
  (when keep
    (call-with-output-file keep #:exists 'replace
      (lambda (out)
        (write-json (for/list ([r (in-list rs)])
                      (hasheq 'profile (car r) 'case (cadr r) 'hl7 (caddr r) 'language (symbol->string (cadddr r))
                              'validator (list-ref r 4) 'note (list-ref r 5)))
                    out)))))
