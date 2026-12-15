#lang racket/base
;; s3631841a (us-core-observation-clinical-result), s80db4fed (us-core-observation-lab):
;; "If a numeric value, valueQuantity.code SHALL be selected from UCUM."
;; A valueQuantity whose system is UCUM (or that names no system) and gives a code: the code is a
;; UCUM expression. UCUM's codes are decided by its grammar (UCUM §2, "The Unified Code for Units
;; of Measure", Backus-Naur form), which this parses: terms of components joined by `.` and `/`,
;; components being a simple unit with optional exponent, an annotation `{...}`, an integer
;; factor, or a parenthesized term. Atoms are checked by their characters, not against UCUM's
;; table of atoms. A record that gives no code is left to the profile.
(require racket/list racket/string fhir/store/rule-kit)
(provide type satisfies check ucum-code?)
(define type "Observation")
(define satisfies '("s3631841a" "s80db4fed"))

(define ucum "http://unitsofmeasure.org")

;; ucum-code? : string -> boolean   the string parses as a UCUM <main-term>
(define (ucum-code? s)
  (define n (string-length s))
  (define (ch i) (and (< i n) (string-ref s i)))
  (define (printable? c) (and c (char<=? #\! c #\~)))          ; ASCII 33..126
  (define (digit? c) (and c (char<=? #\0 c #\9)))
  (define (digits i) (let loop ([j i]) (if (digit? (ch j)) (loop (add1 j)) j)))
  ;; annotation: "{" chars 33..126 except braces "}" -> index after, or #f
  (define (annotation i)
    (and (eqv? (ch i) #\{)
         (let loop ([j (add1 i)])
           (define c (ch j))
           (cond [(not c) #f]
                 [(eqv? c #\}) (add1 j)]
                 [(or (eqv? c #\{) (not (printable? c))) #f]
                 [else (loop (add1 j))]))))
  ;; an atom character outside brackets
  (define (atom-char? c)
    (and (printable? c) (not (memv c '(#\. #\/ #\( #\) #\{ #\} #\[ #\] #\+ #\- #\=)))))
  ;; simple unit (prefix+atom, lexically one run): chars and [..] groups, not ending in a digit
  ;; run that is the exponent. Answers the index after the unit and its exponent, or #f.
  (define (annotatable i)
    (define end
      (let loop ([j i])
        (define c (ch j))
        (cond [(eqv? c #\[)
               (let b ([k (add1 j)])
                 (define d (ch k))
                 (cond [(not d) #f]
                       [(eqv? d #\]) (loop (add1 k))]
                       [(or (eqv? d #\[) (not (printable? d))) #f]
                       [else (b (add1 k))]))]
              [(atom-char? c) (loop (add1 j))]
              [else j])))
    (and end (> end i)
         (let* ([unit (substring s i end)]
                ;; a trailing digit run (after a non-digit) is the exponent, as is a signed one after
                [core (regexp-replace #px"(?<=[^0-9])[0-9]+$" unit "")])
           (cond
             ;; "10*" and "10^" are atoms that begin with digits; otherwise an atom does not
             [(regexp-match? #px"^[0-9]" core)
              (and (regexp-match? #px"^10[*^]" core) end)]
             [(not (regexp-match? #px"[^0-9]" core)) #f]
             [(and (memv (ch end) '(#\+ #\-)) (digit? (ch (add1 end))))
              (digits (add1 end))]
             [else end]))))
  (define (component i)
    (define c (ch i))
    (cond
      [(eqv? c #\() (let ([j (term (add1 i))]) (and j (eqv? (ch j) #\)) (add1 j)))]
      [(eqv? c #\{) (annotation i)]
      [(digit? c)
       (define j (digits i))
       ;; a factor, unless the run begins an atom such as 10*
       (if (memv (ch j) '(#\* #\^))
           (let ([k (annotatable i)]) (and k (if (eqv? (ch k) #\{) (annotation k) k)))
           (and (not (atom-char? (ch j))) (not (eqv? (ch j) #\[)) j))]
      [else (let ([j (annotatable i)]) (and j (if (eqv? (ch j) #\{) (annotation j) j)))]))
  (define (term i)
    (let loop ([j (component i)])
      (cond [(not j) #f]
            [(memv (ch j) '(#\. #\/)) (loop (component (add1 j)))]
            [else j])))
  (and (> n 0)
       (let ([j (term (if (eqv? (ch 0) #\/) 1 0))])
         (and j (= j n)))))

(define (bad-quantity? q)
  (and (hash? q)
       (let ([sys (hash-ref q 'system #f)] [code (hash-ref q 'code #f)])
         (and (string? code)
              (or (not sys) (equal? sys ucum))
              (not (ucum-code? code))))))

(define (check target previous records)
  (if (bad-quantity? (hash-ref target 'valueQuantity #f))
      "If a numeric value, valueQuantity.code SHALL be selected from [UCUM](http://unitsofmeasure.org)."
      #t))

(module+ test
  (require rackunit)
  (for ([c '("mg/dL" "10*6/uL" "10*3/uL" "%" "g/cm2" "1" "/a" "/min" "mm[Hg]" "kg/m2" "{pack-years}"
             "min/d" "d/wk" "Cel" "L/min" "mg/dL{measured}" "g/cm2{measured}" "[in_i]" "m.s-2"
             "mmol/L" "fL" "pg" "ms" "s" "kg.m/s2" "(kg.m)/s2" "[iU]/L" "10.L/(min.m2)" "[degF]" "'" "/[HPF]")])
    (check-true (ucum-code? c) c))
  (for ([c '("units per something" "" "mg//dL" "mg/" "(mg" "{a" "mg dL" "123abc" "kg/m 2")])
    (check-false (ucum-code? c) c)))
