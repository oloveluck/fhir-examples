#lang racket/base

;;; given-guide.rkt — which guide experiment J is about, said to the case module through the
;;; environment BEFORE that module is instantiated (require this module first): AU Core 2.0.0,
;;; its dependencies beside it in ig-servers/packages, its verdicts under given-truth/aucore.

(require racket/runtime-path)
(provide guide-file packages-directory truth-directory guide-name)

(define-runtime-path packages-directory "../../ig-servers/packages")
(define-runtime-path truth-directory "given-truth/aucore")
(define guide-name "AU Core 2.0.0")
(define guide-file (build-path packages-directory "hl7.fhir.au.core-2.0.0.tgz"))

(putenv "PROFILE_GUIDE" (path->string guide-file))
(putenv "PROFILE_TRUTH" (path->string truth-directory))
(unless (getenv "FHIR_PACKAGE_PATH") (putenv "FHIR_PACKAGE_PATH" (path->string packages-directory)))
