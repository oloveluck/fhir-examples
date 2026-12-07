#lang racket/base

;;; ips-guide.rkt — IPS 2.0.1 (vendored in fhir-spec) as the guide of the case module
;;; (profile-cases.rkt), said through the environment BEFORE that module is instantiated (require
;;; this module first), as sdc-guide.rkt says SDC: what it depends on in ig-servers/packages,
;;; HL7's validator's verdicts under truth-ips/.

(require racket/runtime-path)
(provide guide-file packages-directory truth-directory)

(define-runtime-path packages-directory "../../ig-servers/packages")
(define-runtime-path truth-directory "truth-ips")
;; the package directories are read when fhir/spec-package is first loaded: said before that
(unless (getenv "FHIR_PACKAGE_PATH") (putenv "FHIR_PACKAGE_PATH" (path->string packages-directory)))
(define guide-file ((dynamic-require 'fhir/spec-package 'spec-package-path) "hl7.fhir.uv.ips.tgz"))

(putenv "PROFILE_GUIDE" (path->string guide-file))
(putenv "PROFILE_TRUTH" (path->string truth-directory))
