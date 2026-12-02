#lang racket/base

;;; sdc-guide.rkt — SDC 4.0.0 as the guide of the case module (verify/profile-cases.rkt), said
;;; through the environment BEFORE that module is instantiated (require this module first), as
;;; ../ig-driven/given-guide.rkt says AU Core: the package and what it depends on in
;;; ig-servers/packages, HL7's validator's verdicts under truth-sdc/.

(require racket/runtime-path)
(provide guide-file packages-directory truth-directory)

(define-runtime-path packages-directory "../../ig-servers/packages")
(define-runtime-path truth-directory "truth-sdc")
(define guide-file (build-path packages-directory "hl7.fhir.uv.sdc-4.0.0.tgz"))

(putenv "PROFILE_GUIDE" (path->string guide-file))
(putenv "PROFILE_TRUTH" (path->string truth-directory))
(unless (getenv "FHIR_PACKAGE_PATH") (putenv "FHIR_PACKAGE_PATH" (path->string packages-directory)))
