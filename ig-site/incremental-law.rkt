#lang racket/base
;;; incremental-law.rkt — the law of building again, held on a real guide.
;;;
;;;   racket ig-site/incremental-law.rkt <run> <scratch> [--jobs n] [edit …]
;;;
;;; <run> is a directory the IG Publisher built a guide in (IPS, here). `raco fhir-site build` keeps
;;; what each fragment read and, built again into the same folder, makes only what a change
;;; reaches. The law: after ANY change to the guide's resources, building again leaves exactly the
;;; files a build from nothing writes — the site's source (pages/) and the site (site/), byte for
;;; byte. This program holds it for a list of single edits, each of a kind an author makes: a value
;;; of an example, a profile's element, title or cardinality, a value set's codes, a resource
;;; added, a resource removed.
;;;
;;; For each edit: the project is a copy of the run's resources beside links to everything else;
;;; the edit is made; the guide is built again into the folder that holds the build before, and
;;; from nothing into another; the two are compared file by file. Then the edit is undone and the
;;; build again must be the first build's. An edit's line says how many fragments and pages the
;;; build again made, its time, the full build's time, and `same` or the files that differ.
;;; With edits named, only those are run.

(require racket/file racket/list racket/string racket/port racket/system racket/path json
         (only-in fhir/serialize/fast-json fast-read-json))

;; ---- the project copy --------------------------------------------------------------------------

;; make-project! : path path -> void   <scratch>/project: the run's resources copied, the rest linked
(define (make-project! run project)
  (delete-directory/files project #:must-exist? #f)
  (make-directory* (build-path project "fsh-generated"))
  (copy-directory/files (build-path run "fsh-generated" "resources") (build-path project "fsh-generated" "resources"))
  (for ([d (in-list '("template" "input-cache" "input" "output" "temp"))])
    (define from (path->complete-path (build-path run d)))
    (when (directory-exists? from) (make-file-or-directory-link from (build-path project d)))))

(define (resource-file project name) (build-path project "fsh-generated" "resources" (string-append name ".json")))
(define (read-resource project name) (call-with-input-file (resource-file project name) fast-read-json))
(define (write-resource! project name j)
  (call-with-output-file (resource-file project name) #:exists 'truncate/replace (lambda (o) (write-json j o))))

;; ---- edits -------------------------------------------------------------------------------------
;; An Edit is (list name (project -> void)): a change made to the project's resources.

;; changed : string (json -> json) -> (project -> void)   one resource rewritten
(define ((changed name f) project) (write-resource! project name (f (read-resource project name))))

;; in-element : json string (json -> json) -> json   a StructureDefinition with one differential
;; element changed
(define (in-element sd id f)
  (hash-update sd 'differential
               (lambda (d) (hash-update d 'element
                                        (lambda (es) (for/list ([e (in-list es)]) (if (equal? (hash-ref e 'id #f) id) (f e) e)))))))

(define edits
  (list
   ;; an example's own value
   (list "example-value"
         (changed "Condition-eumfh-39-07-1" (lambda (j) (hash-set j 'onsetDateTime "2011-03-04"))))
   ;; a patient's name: the narratives generated for the examples that refer to it show it
   (list "referenced-name"
         (changed "Patient-66033"
                  (lambda (j) (hash-set j 'name (list (hasheq 'family "Lux-Renamed" 'given (list "Marie")))))))
   ;; an example claims another profile no longer
   (list "example-profile"
         (changed "Observation-ips-example-imaging-1" (lambda (j) (hash-remove j 'meta))))
   ;; a profile's element says something else
   (list "profile-short"
         (changed "StructureDefinition-Patient-uv-ips"
                  (lambda (j) (in-element j "Patient.birthDate" (lambda (e) (hash-set e 'short "When the patient was born"))))))
   ;; a profile's cardinality
   (list "profile-cardinality"
         (changed "StructureDefinition-Condition-uv-ips"
                  (lambda (j) (in-element j "Condition.code" (lambda (e) (hash-set e 'min 0))))))
   ;; a datatype profile many profiles are built on
   (list "datatype-profile"
         (changed "StructureDefinition-CodeableConcept-uv-ips"
                  (lambda (j) (in-element j "CodeableConcept.text" (lambda (e) (hash-set e 'short "Plain text of the concept"))))))
   ;; a profile's title (every list that names it)
   (list "profile-title"
         (changed "StructureDefinition-Medication-uv-ips" (lambda (j) (hash-set j 'title "Medication (IPS), renamed"))))
   ;; a value set's title, and its codes
   (list "valueset-title"
         (changed "ValueSet-allergy-reaction-uv-ips" (lambda (j) (hash-set j 'title "Allergy or intolerance, renamed"))))
   (list "valueset-description"
         (changed "ValueSet-medication-example-uv-ips" (lambda (j) (hash-set j 'description "Changed for the law."))))
   ;; an actor's title (the obligation tables name it)
   (list "actor-title"
         (changed "ActorDefinition-Creator" (lambda (j) (hash-set j 'title "IPS Creator, renamed"))))
   ;; a Bundle example's entry
   (list "bundle-entry"
         (changed "Bundle-IPS-examples-Bundle-01"
                  (lambda (j) (hash-update j 'entry (lambda (es) (reverse (cdr (reverse es))))))))
   ;; an example removed
   (list "example-removed"
         (lambda (project) (delete-file (resource-file project "Flag-546482"))))
   ;; an example added (a copy under another id)
   (list "example-added"
         (lambda (project)
           (write-resource! project "Specimen-added-by-the-law"
                            (hash-set (read-resource project "Specimen-specimen-example-1") 'id "added-by-the-law"))))
   ;; a profile added: a copy of one under another id, url and name
   (list "profile-added"
         (lambda (project)
           (define j (read-resource project "StructureDefinition-Specimen-uv-ips"))
           (write-resource! project "StructureDefinition-Specimen-law"
                            (hash-set* j 'id "Specimen-law" 'name "SpecimenLaw" 'title "Specimen (law)"
                                       'url (string-append (regexp-replace #rx"/[^/]*$" (hash-ref j 'url) "") "/Specimen-law")))))
   ;; an operation's and a capability statement's words
   (list "operation-description"
         (changed "OperationDefinition-summary" (lambda (j) (hash-set j 'description "Changed for the law."))))
   (list "capability-description"
         (lambda (project)
           (define f (for/first ([f (in-list (directory-list (build-path project "fsh-generated" "resources")))]
                                 #:when (regexp-match? #rx"^CapabilityStatement-" (path->string f)))
                       (regexp-replace #rx"[.]json$" (path->string f) "")))
           ((changed f (lambda (j) (hash-set j 'description "Changed for the law."))) project)))))

;; ---- building and comparing --------------------------------------------------------------------

;; build! : path path natural boolean -> (values string real)   the command's summary, its seconds
(define (build! project out jobs full?)
  (define t0 (current-inexact-milliseconds))
  (define text
    (with-output-to-string
      (lambda ()
        (unless (apply system* (find-executable-path "raco") "fhir-site" "build" (path->string project) "-o" (path->string out)
                       "--jobs" (number->string jobs) (if full? '("--full") '()))
          (error 'incremental-law "the build failed")))))
  (values text (/ (- (current-inexact-milliseconds) t0) 1000.0)))

;; files-under : path -> (hash relative-path -> #t)
(define (files-under dir)
  (for/hash ([f (in-directory dir)] #:when (file-exists? f))
    (values (path->string (find-relative-path (simple-form-path dir) (simple-form-path f))) #t)))

;; differences : path path -> (listof string)   the files of pages/ and site/ that are not the same
;; in two builds
(define (differences a b)
  (append*
   (for/list ([part (in-list '("pages" "site"))])
     (define fa (files-under (build-path a part)))
     (define fb (files-under (build-path b part)))
     (append
      (for/list ([f (in-hash-keys fa)] #:unless (hash-ref fb f #f)) (format "~a/~a: only built again" part f))
      (for/list ([f (in-hash-keys fb)] #:unless (hash-ref fa f #f)) (format "~a/~a: only from nothing" part f))
      (for/list ([f (in-hash-keys fa)]
                 #:when (hash-ref fb f #f)
                 #:unless (equal? (file->bytes (build-path a part f)) (file->bytes (build-path b part f))))
        (format "~a/~a: differs" part f))))))

;; made : string -> string   "N fragments, M pages" of a summary
(define (made text)
  (define f (regexp-match #rx"made here: ([0-9]+) fragments" text))
  (define p (regexp-match #rx"([0-9]+) pages rendered" text))
  (format "~a fragments, ~a pages" (if f (cadr f) "?") (if p (cadr p) "?")))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define-values (jobs rest)
    (let ([m (member "--jobs" args)])
      (if m
          (values (string->number (cadr m)) (append (take args (- (length args) (length m))) (cddr m)))
          (values 4 args))))
  (define run (path->complete-path (first rest)))
  (define scratch (path->complete-path (second rest)))
  (define wanted (cddr rest))
  (define project (build-path scratch "project"))
  (define again (build-path scratch "again"))
  (define nothing (build-path scratch "nothing"))
  (define first-build (build-path scratch "first"))
  (make-directory* scratch)
  (for ([d (in-list (list again nothing first-build))]) (delete-directory/files d #:must-exist? #f))
  (make-project! run project)
  (define-values (text0 seconds0) (build! project again jobs #t))
  (printf "the guide built from nothing: ~a, ~a s\n" (made text0) (real->decimal-string seconds0 1))
  (copy-directory/files again first-build)
  (define failures 0)
  (for ([e (in-list edits)] #:when (or (null? wanted) (member (first e) wanted)))
    ((second e) project)
    (define-values (text seconds) (build! project again jobs #f))
    (delete-directory/files nothing #:must-exist? #f)
    (define-values (full-text full-seconds) (build! project nothing jobs #t))
    (define ds (differences again nothing))
    ;; undone: the build again is the first build's
    (make-project! run project)
    (define-values (back-text back-seconds) (build! project again jobs #f))
    (define back (differences again first-build))
    (printf "~a: built again ~a in ~a s (from nothing ~a s): ~a; undone ~a in ~a s: ~a\n"
            (first e) (made text) (real->decimal-string seconds 1) (real->decimal-string full-seconds 1)
            (if (null? ds) "same" (format "~a files differ" (length ds)))
            (made back-text) (real->decimal-string back-seconds 1)
            (if (null? back) "same" (format "~a files differ" (length back))))
    (for ([d (in-list (take (append ds back) (min 6 (+ (length ds) (length back)))))]) (printf "    ~a\n" d))
    (flush-output)
    (unless (and (null? ds) (null? back)) (set! failures (add1 failures))))
  (printf "~a\n" (if (zero? failures) "the law holds for every edit" (format "the law is broken by ~a edits" failures)))
  (exit (if (zero? failures) 0 1)))
