#lang fhir/ig guide

;; A program in the language of the guide in ./guide (FHIR Shorthand: two profiles, an extension,
;; a value set). Nothing here was written for this file: `diary-patient`, `home-reading`,
;; `clinicNumber`, `systolic`, `diastolic`, `pulse` and `arm` are the guide's own names, and what
;; the guide fixes (the codes, the units, the category, the status) is not said again.
;;
;;   racket diary.rkt                        the resources, as FHIR JSON
;;   raco make diary.rkt                     builds it: a mistake is an error at its line
;;   raco fhir language guide home-reading   the words a reading may use

(diary-patient
  (id "ann")
  (clinicNumber (value "C-1042"))
  (name (family "Chalmers") (given "Ann"))
  (birthDate "1961-04-12"))

(home-reading
  (id "ann-0105-am")
  (subject (reference "Patient/ann"))
  (effectiveDateTime "2026-01-05T07:30:00+01:00")
  (arm left)
  (systolic (valueQuantity (value 128)))
  (diastolic (valueQuantity (value 84)))
  (pulse (valueQuantity (value 61))))

;; a form with computed values: its words are checked when this file is built, the reading it
;; makes is built and held to the guide when it runs
(define (reading patient when systolic diastolic)
  (home-reading
    (subject (reference ,(string-append "Patient/" patient)))
    (effectiveDateTime ,when)
    (systolic (valueQuantity (value ,systolic)))
    (diastolic (valueQuantity (value ,diastolic)))))

;; a week of evening readings: a list of resources is the module's too
(for/list ([day (in-range 5 8)] [systolic (in-list '(131 127 125))] [diastolic (in-list '(86 83 82))])
  (reading "ann" (format "2026-01-0~aT19:00:00+01:00" day) systolic diastolic))

(provide reading)
