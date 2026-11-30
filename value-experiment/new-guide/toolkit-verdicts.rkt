#lang racket/base

;;; toolkit-verdicts.rkt — this toolkit's validator over a directory of records, with a packed
;;; guide in context: what `raco fhir-validate <record> --package <guide.tgz>` decides for each, in
;;; one process (experiment N's scorer asks it once a guide).
;;;
;;;   racket toolkit-verdicts.rkt GUIDE.tgz RECORDS_DIR     prints {"<id>": true|false, …}

(require racket/list racket/string json
         (only-in fhir/r4/schemas)
         (only-in fhir/spec-package spec-package-path)
         (only-in fhir/serialize/read-json read-fhir-json/duplicates)
         (only-in fhir/serialize/to-json node->jsexpr)
         (only-in fhir/sd/sd-index current-sd-packages)
         (only-in fhir/conformance/validate validate-json)
         (only-in fhir/package-set package-set))

;; valid? : path -> boolean   no error issue, the record read as the command reads it
(define (valid? file)
  (define-values (js dups) (call-with-input-file file read-fhir-json/duplicates))
  (define oo (node->jsexpr (validate-json js #:duplicates dups)))
  (not (for/or ([i (in-list (let ([v (hash-ref oo 'issue '())]) (if (list? v) v '())))])
         (member (hash-ref i 'severity #f) '("error" "fatal")))))

(module+ main
  (define args (current-command-line-arguments))
  (define guide (vector-ref args 0))
  (define dir (vector-ref args 1))
  (define context (remove-duplicates (append (package-set guide) (list (spec-package-path "hl7.fhir.r4.core.tgz")))))
  (parameterize ([current-sd-packages context])
    (write-json
     (for/hasheq ([f (in-list (sort (directory-list dir) path<?))] #:when (regexp-match? #rx"[.]json$" (path->string f)))
       (values (string->symbol (regexp-replace #rx"[.]json$" (path->string f) ""))
               (with-handlers ([exn:fail? (lambda (e) (json-null))]) (valid? (build-path dir f))))))
    (newline)))
