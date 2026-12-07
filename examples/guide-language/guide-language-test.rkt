#lang racket/base

;;; guide-language-test.rkt — a guide written new (./guide, FHIR Shorthand) and a program in the
;;; language derived from it (./diary.rkt, `#lang fhir/ig guide`), held to four things:
;;;
;;;   1. the program builds, and its resources hold what the guide fixes without the program
;;;      saying it (codes, units, the category, the claim);
;;;   2. every resource it makes is written back in the guide's words and built again is itself;
;;;      and the same guide READ: a CQL library (./Diary.cql) over the CQL data model derived from
;;;      the guide retrieves the readings by their profile and reads the slices by their names;
;;;   3. the built program's dependencies are the guide's files;
;;;   4. A CHANGE TO THE GUIDE BREAKS THE PROGRAM AT ITS LINE: the guide is edited three ways (a
;;;      slice renamed, an element made required, a code taken out of a value set), the program is
;;;      built again by the compilation manager — which sees the guide changed — and each time the
;;;      build fails at the piece of the program the change is about.

(module+ test
  (require rackunit racket/file racket/string racket/runtime-path racket/list
           (submod fhir/lang/kept testing)
           fhir/ig/guide)

  (define-runtime-path here ".")
  (define work (make-temporary-directory "guide-language-~a"))
  (copy-directory/files (build-path here "guide") (build-path work "guide"))
  (copy-file (build-path here "diary.rkt") (build-path work "diary.rkt"))
  (define diary (build-path work "diary.rkt"))
  (define fsh (build-path work "guide" "homebp.fsh"))
  (define original (file->string fsh))

  ;; guide! : string -> void   the guide's FSH replaced, as a later edit (the manager compares times)
  (define tick 0)
  (define (guide! text)
    (set! tick (+ tick 2))
    (display-to-file text fsh #:exists 'replace)
    (file-or-directory-modify-seconds fsh (+ (current-seconds) tick)))
  ;; edited : string string -> string   the original guide with one line changed
  (define (edited from to)
    (unless (string-contains? original from) (error 'edited "the guide has no line ~s" from))
    (string-replace original from to))
  (define (build-error) (with-handlers ([exn:fail? values]) (build! diary) #f))
  ;; where : exn -> (list line column)   the place a build error names (columns from 1); the build
  ;; runs in a namespace of its own, so the error is read by its message
  (define (where e)
    (define m (regexp-match #px"^[^\n]*?:([0-9]+):([0-9]+): fhir/ig build error" (exn-message e)))
    (and m (list (string->number (cadr m)) (string->number (caddr m)))))
  (define (build-error? e) (and (exn:fail? e) (where e) #t))
  ;; line-of : string -> natural   the program's line that holds the text
  (define (line-of text)
    (for/first ([l (in-list (file->lines diary))] [n (in-naturals 1)] #:when (string-contains? l text)) n))

  ;; ---- 1. it builds, and holds what the guide fixes ----------------------------------------------
  (check-false (build-error))
  (define resources (in-new-namespace (lambda () (dynamic-require diary 'resources))))
  (check-equal? (map (lambda (r) (hash-ref r 'resourceType)) resources) '("Patient" "Observation" "Observation" "Observation" "Observation"))
  (define reading (cadr resources))
  (check-equal? (hash-ref reading 'status) "final")
  (check-equal? (hash-ref reading 'code) (hasheq 'coding (list (hasheq 'system "http://loinc.org" 'code "85354-9"))))
  (check-equal? (for/list ([c (in-list (hash-ref reading 'component))])
                  (list (hash-ref (car (hash-ref (hash-ref c 'code) 'coding)) 'code)
                        (hash-ref (hash-ref c 'valueQuantity) 'value) (hash-ref (hash-ref c 'valueQuantity) 'code)))
                '(("8480-6" 128 "mm[Hg]") ("8462-4" 84 "mm[Hg]") ("8867-4" 61 "/min")))
  (check-equal? (hash-ref reading 'extension) (list (hasheq 'url "http://example.org/homebp/StructureDefinition/arm" 'valueCode "left")))
  (check-equal? (hash-ref (car (hash-ref (car resources) 'identifier)) 'system) "http://example.org/homebp/clinic-number")
  (check-equal? (hash-ref (hash-ref (last resources) 'meta) 'profile) '("http://example.org/homebp/StructureDefinition/home-reading"))

  ;; ---- 2. each resource in the guide's words, and built again itself -----------------------------
  (define g (open-guide (path->string (build-path work "guide"))))
  (for ([r (in-list resources)])
    (define-values (form how) (guide-form/how g r))
    (check-equal? how 'words (hash-ref r 'id "a computed reading")))
  (check-equal? (guide-form-text g reading)
                (string-join '("(home-reading"
                               "  (id \"ann-0105-am\")"
                               "  (arm left)"
                               "  (subject (reference \"Patient/ann\"))"
                               "  (effectiveDateTime \"2026-01-05T07:30:00+01:00\")"
                               "  (systolic (valueQuantity (value 128)))"
                               "  (diastolic (valueQuantity (value 84)))"
                               "  (pulse (valueQuantity (value 61))))")
                             "\n"))

  ;; ---- 2b. the same guide read: its CQL data model, and a library in its words ---------------------
  ;; (cql's model/guide-package: a class a profile; a slice, an extension by its name)
  (let ()
    (local-require (only-in cql/model/guide-package guide->form) (only-in cql/model/modelinfo form->model register-model!)
                   (only-in cql/parser/parse parse-cql) (only-in cql/run load-runtime-library resources->data bundled-library)
                   (only-in cql/interp rlib-value) (only-in fhir/result/result ok-value))
    (register-model! (form->model (guide->form (guide-file g) "HomeBP")))
    (define library (ok-value (parse-cql (file->string (build-path here "Diary.cql")))))
    (define rl (load-runtime-library library #:resolver bundled-library #:data (resources->data resources)))
    (check-equal? (rlib-value rl "Clinic Number") "C-1042")
    (check-equal? (length (rlib-value rl "Readings")) 4)
    ;; one reading is above 130: the evening of the 5th (131)
    (check-regexp-match #rx"2026 1 5 19 0" (format "~a" (rlib-value rl "High Readings")))
    (check-equal? (length (rlib-value rl "High Readings")) 1)
    (check-equal? (rlib-value rl "Arms Used") '("left")))

  ;; ---- 2b. the same entries in FHIR Shorthand (fsh-examples/, checked in the guide's context) ----
  ;; an Instance that writes a pressure's number has the unit the slice fixes, as the form in
  ;; diary.rkt has: the FSH compiler did not fill it until 2026-12-07, and the validator refused
  ;; the example for the three elements the profile requires
  (let ()
    (define check-fsh-project (dynamic-require 'fsh/check 'check-fsh-project))
    (define report (check-fsh-project (build-path here "fsh-examples") #:context (list (build-path here "guide"))))
    (define diagnostics ((dynamic-require 'fsh/check 'check-report-diagnostics) report))
    (check-equal? diagnostics '())
    (check-equal? ((dynamic-require 'fsh/check 'check-report-examples) report) 2))

  ;; ---- 3. the guide's files are what the program was built from ----------------------------------
  (check-true (for/or ([d (in-list (external-dependencies diary))]) (regexp-match? #rx"homebp[.]fsh" d)))
  (check-true (for/or ([d (in-list (external-dependencies diary))]) (regexp-match? #rx"sushi-config[.]yaml" d)))

  ;; ---- 4. a change to the guide breaks the program at its line -----------------------------------
  ;; a slice renamed: the program's word is no word any more
  (guide! (string-replace original "systolic" "upper"))
  (let ([e (build-error)])
    (check-true (build-error? e))
    (check-equal? (where e) (list (line-of "(systolic (valueQuantity (value 128)))") 4))
    (check-regexp-match #rx"HomeReading has no element or slice `systolic`" (exn-message e)))
  ;; an element made required: the patient that lacks it, at its form
  (guide! (edited "* birthDate 1..1 MS" "* birthDate 1..1 MS\n* telecom 1..* MS"))
  (let ([e (build-error)])
    (check-true (build-error? e))
    (check-equal? (where e) (list (line-of "(diary-patient") 1))
    (check-regexp-match #rx"Patient.telecom: minimum required = 1, but found 0" (exn-message e)))
  ;; a code taken out of the value set: the program's code, at the word
  (guide! (edited "* #left \"Left arm\"\n" ""))
  (let ([e (build-error)])
    (check-true (build-error? e))
    (check-equal? (where e) (list (line-of "(arm left)") 8))
    (check-regexp-match #rx"`valueCode` is \"left\", which is not one of its codes: right" (exn-message e)))
  ;; the guide as it was: the program builds again
  (guide! original)
  (check-false (build-error))

  (delete-directory/files work))
