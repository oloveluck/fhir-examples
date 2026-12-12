#lang racket/base

;;; ecqm.rkt — the 2024 eCQMs written against QI-Core, as other people's measures with other
;;; people's expected results (the fhir repository's docs/ecosystem-alignment-plan.md, phase E):
;;; cqframework/ecqm-content-qicore-2024 (CC0), 71 measures and the test cases MADiE exported with
;;; them — every kind of scoring a published measure uses (proportion, ratio, continuous variable,
;;; cohort), patient- and episode-based, several groups, stratifiers, supplemental data.
;;;
;;;   racket ecosystem/ecqm.rkt          fetch the content if it is not here (git, the pinned
;;;                                      commit, the four folders read: about 350 MB), then say
;;;                                      what it holds
;;;
;;; The content is NOT committed (ecosystem/content/ is ignored); a test that reads it skips itself
;;; with a note when it is not fetched. The cql repository vendors four of these measures with
;;; their cases (its tests/vendor/qicore-2024, the same commit).
;;;
;;; A Measure's cases are read two ways, both MADiE's own export:
;;;   - a Case: one directory a patient (its id), the patient's resources and the expected
;;;     individual MeasureReport — resource ids as the author wrote them (two patients may share
;;;     an Encounter id);
;;;   - the measure directory's loose files: the same cases with every resource id made unique, so
;;;     they load into one repository (what a summary report is computed over).

(require racket/contract racket/list racket/string racket/file racket/port racket/runtime-path json)

(provide (struct-out ecqm-case)
         (contract-out
          [ecqm-commit string?]
          [ecqm-root (-> path?)]
          [ecqm-ready? (-> boolean?)]
          [ecqm-fetch! (-> void?)]
          ;; ecqm-measures : -> (listof name)   every measure, in name order
          [ecqm-measures (-> (listof string?))]
          [ecqm-measure (-> string? hash?)]
          ;; ecqm-cases : name -> (listof Case)   in id order
          [ecqm-cases (-> string? (listof ecqm-case?))]
          ;; ecqm-period : name -> (values start end)   the period every case of a measure reports
          [ecqm-period (-> string? (values string? string?))]
          ;; ecqm-flat : name -> (listof jsexpr)   the measure's cases with ids made unique
          [ecqm-flat (-> string? (listof hash?))]
          [ecqm-flat-directory (-> string? path?)]
          [ecqm-library-directory (-> path?)]
          [ecqm-cql-directory (-> path?)]
          [ecqm-valueset-directory (-> path?)]
          [ecqm-measure-file (-> string? path?)]))

;; A Case is (ecqm-case measure id name directory report patient): the case's id (its directory),
;; the name MADiE's README gives it, where its resources are, its expected MeasureReport, and its
;; patient's id (the directory's name, but for thirteen cases).
(struct ecqm-case (measure id name directory report patient) #:transparent)

(define ecqm-commit "b982bfa6131ce3c69524beb0c85aa474056ccc23")
(define repository "https://github.com/cqframework/ecqm-content-qicore-2024.git")
(define folders '("input/cql" "input/resources" "input/vocabulary/valueset/external" "input/tests/measure"))

(define-runtime-path here ".")
(define (ecqm-root) (simplify-path (build-path here "content" "ecqm-content-qicore-2024")))
(define (in . parts) (apply build-path (ecqm-root) "input" parts))
(define (ecqm-library-directory) (in "resources" "library"))
(define (ecqm-cql-directory) (in "cql"))
(define (ecqm-valueset-directory) (in "vocabulary" "valueset" "external"))
(define (ecqm-measure-file name) (in "resources" "measure" (string-append name ".json")))
(define (ecqm-flat-directory name) (in "tests" "measure" name))

(define (ecqm-ready?)
  (and (directory-exists? (in "tests" "measure")) (directory-exists? (in "cql"))
       (file-exists? (build-path (ecqm-root) ".fetched"))
       (equal? (string-trim (file->string (build-path (ecqm-root) ".fetched"))) ecqm-commit)))

;; ecqm-fetch! : the pinned commit's four folders, by git (a commit is its own checksum)
(define (ecqm-fetch!)
  (define root (ecqm-root))
  (define git (or (find-executable-path "git") (raise-user-error 'ecqm "git is not on the PATH")))
  (define (run . args)
    (define-values (p out in err) (apply subprocess (current-output-port) #f (current-error-port) git "-C" (path->string root) args))
    (close-output-port in)
    (subprocess-wait p)
    (unless (zero? (subprocess-status p)) (raise-user-error 'ecqm "git ~a failed" (string-join args " "))))
  (unless (ecqm-ready?)
    (make-directory* root)
    (unless (directory-exists? (build-path root ".git"))
      (run "init" "-q")
      (run "remote" "add" "origin" repository))
    (apply run "sparse-checkout" "set" "--no-cone" (map (lambda (f) (string-append "/" f "/")) folders))
    (run "fetch" "-q" "--depth" "1" "--filter=blob:none" "origin" ecqm-commit)
    (run "checkout" "-q" "FETCH_HEAD")
    (call-with-output-file (build-path root ".fetched") #:exists 'truncate (lambda (o) (write-string ecqm-commit o))))
  (void))

(define (read-file f) (call-with-input-file f read-json))

(define (ecqm-measures)
  (sort (for/list ([f (in-list (directory-list (in "resources" "measure")))]
                   #:when (regexp-match? #rx"[.]json$" (path->string f)))
          (path->string (path-replace-extension f #"")))
        string<?))

(define (ecqm-measure name) (read-file (ecqm-measure-file name)))

;; case-names : README path -> (hash case-id -> name)   "uuid = DENEXPass FrailtyDxOverlapsMP"
(define (case-names f)
  (if (file-exists? f)
      (for*/hash ([l (in-list (file->lines f))] [m (in-value (regexp-match #px"^(\\S+) = (.*)$" (string-trim l)))] #:when m)
        (values (cadr m) (caddr m)))
      (hash)))

(define (ecqm-cases name)
  (define dir (ecqm-flat-directory name))
  (define names (case-names (build-path dir "README.txt")))
  (for*/list ([c (in-list (sort (map path->string (directory-list dir)) string<?))]
              #:when (directory-exists? (build-path dir c))
              [report (in-value (for/first ([f (in-list (directory-list (build-path dir c) #:build? #t))]
                                            #:when (regexp-match? #rx"^MeasureReport" (let-values ([(_b n _d) (split-path f)]) (path->string n))))
                                  (read-file f)))]
              #:when report)
    (define patient
      (for/first ([f (in-list (directory-list (build-path dir c) #:build? #t))]
                  #:when (regexp-match? #rx"^Patient" (let-values ([(_b n _d) (split-path f)]) (path->string n))))
        (hash-ref (read-file f) 'id)))
    (ecqm-case name c (hash-ref names c c) (build-path dir c) report (or patient c))))

(define (ecqm-period name)
  (define c (car (ecqm-cases name)))
  (define p (hash-ref (ecqm-case-report c) 'period))
  (values (hash-ref p 'start) (hash-ref p 'end)))

(define (ecqm-flat name)
  (define dir (ecqm-flat-directory name))
  (for/list ([f (in-list (sort (map path->string (directory-list dir)) string<?))]
             #:when (regexp-match? #rx"[.]json$" f))
    (read-file (build-path dir f))))

(module+ main
  (ecqm-fetch!)
  (define ms (ecqm-measures))
  (printf "~a at ~a\n~a measures, ~a cases\n" repository ecqm-commit (length ms)
          (for/sum ([m (in-list ms)]) (length (ecqm-cases m)))))

(module+ test
  (require rackunit)
  (cond
    [(not (ecqm-ready?)) (printf "ecqm.rkt: the eCQM content is not fetched (racket ecosystem/ecqm.rkt), skipped\n")]
    [else
     (check-equal? (length (ecqm-measures)) 71)
     (check-equal? (for/sum ([m (in-list (ecqm-measures))]) (length (ecqm-cases m))) 3509)
     ;; the loose files are the cases again: a Patient a case
     (for ([m (in-list '("CMS871HHHyperFHIR" "ColonCancerScreeningFHIR"))])
       (check-equal? (count (lambda (r) (equal? (hash-ref r 'resourceType #f) "Patient")) (ecqm-flat m))
                     (length (ecqm-cases m))))]))
