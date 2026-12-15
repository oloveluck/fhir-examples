#lang racket/base
;; If a numeric value, Observation.valueQuantity.code SHALL be selected from UCUM: a valueQuantity
;; with a code has the UCUM system and a code that parses as a UCUM unit expression (the grammar of
;; the UCUM specification, its atoms and prefixes). A valueQuantity with no code decides nothing.
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check ucum-code?)
(define type "Observation")
(define satisfies '("s3631841a" "s80db4fed"))

(define ucum-system "http://unitsofmeasure.org")

(define prefixes
  '("Y" "Z" "E" "P" "T" "G" "M" "k" "h" "da" "d" "c" "m" "u" "n" "p" "f" "a" "z" "y"
    "Ki" "Mi" "Gi" "Ti"))

;; atoms that take a prefix (metric)
(define metric-atoms
  '("m" "s" "g" "rad" "K" "C" "cd" "mol" "sr" "Hz" "N" "Pa" "J" "W" "A" "V" "F" "Ohm" "S" "Wb"
    "Cel" "T" "H" "lm" "lx" "Bq" "Gy" "Sv" "l" "L" "ar" "t" "bar" "u" "eV" "pc" "[c]" "[h]" "[k]"
    "[eps_0]" "[mu_0]" "[e]" "[m_e]" "[m_p]" "[G]" "[g]" "[ly]" "gf" "Ky" "Gal" "dyn" "erg" "P"
    "Bi" "St" "Mx" "G" "Oe" "Gb" "sb" "Lmb" "ph" "Ci" "R" "RAD" "REM" "cal_[15]" "cal_[20]"
    "cal_m" "cal_IT" "cal_th" "cal" "tex" "m[H2O]" "m[Hg]" "eq" "osm" "g%" "kat" "U" "[iU]" "[IU]"
    "mho" "st" "Ao" "b" "att" "B" "B[SPL]" "B[V]" "B[mV]" "B[uV]" "B[10.nV]" "B[W]" "B[kW]" "Np"
    "bit" "By" "Bd" "[p'diop]" "%[slope]" "[pH]" "Ao" "[CCID_50]" "[TCID_50]" "[EID_50]" "[PFU]"
    "[FFU]" "[CFU]" "[BAU]" "[AU]" "[Lf]" "[D'ag'U]" "[FEU]" "[ELU]" "[EU]" "[MET]"
    "[arb'U]" "[USP'U]" "[GPL'U]" "[MPL'U]" "[APL'U]" "[beth'U]" "[anti'Xa'U]" "[todd'U]"
    "[dye'U]" "[smgy'U]" "[bdsk'U]" "[ka'U]" "[knk'U]" "[mclg'U]" "[tb'U]" "[Amb'a'1'U]"
    "[PNU]" "[IR]" "[hp'_X]" "bit_s" "[ppb]"))

;; atoms that take no prefix
(define plain-atoms
  '("10*" "10^" "[pi]" "%" "[ppth]" "[ppm]" "[ppb]" "[pptr]" "mo" "mo_s" "mo_j" "mo_g" "wk" "a" "a_t"
    "a_j" "a_g" "d" "h" "min" "'" "''" "gon" "deg" "circ" "sph" "[in_i]" "[ft_i]" "[yd_i]" "[mi_i]"
    "[fth_i]" "[nmi_i]" "[kn_i]" "[sin_i]" "[sft_i]" "[syd_i]" "[cin_i]" "[cft_i]" "[cyd_i]"
    "[bf_i]" "[cr_i]" "[mil_i]" "[cml_i]" "[hd_i]" "[ft_us]" "[yd_us]" "[in_us]" "[rd_us]"
    "[ch_us]" "[lk_us]" "[rch_us]" "[rlk_us]" "[fth_us]" "[fur_us]" "[mi_us]" "[acr_us]"
    "[srd_us]" "[smi_us]" "[sct]" "[twp]" "[mil_us]" "[in_br]" "[ft_br]" "[rd_br]" "[ch_br]"
    "[lk_br]" "[fth_br]" "[pc_br]" "[yd_br]" "[mi_br]" "[nmi_br]" "[kn_br]" "[acr_br]"
    "[gal_us]" "[bbl_us]" "[qt_us]" "[pt_us]" "[gil_us]" "[foz_us]" "[fdr_us]" "[min_us]"
    "[crd_us]" "[bu_us]" "[gal_wi]" "[pk_us]" "[dqt_us]" "[dpt_us]" "[tbs_us]" "[tsp_us]"
    "[cup_us]" "[foz_m]" "[cup_m]" "[tsp_m]" "[tbs_m]" "[gal_br]" "[pk_br]" "[bu_br]" "[qt_br]"
    "[pt_br]" "[gil_br]" "[foz_br]" "[fdr_br]" "[min_br]" "[gr]" "[lb_av]" "[oz_av]" "[dr_av]"
    "[scwt_av]" "[lcwt_av]" "[ston_av]" "[lton_av]" "[stone_av]" "[pwt_tr]" "[oz_tr]" "[lb_tr]"
    "[sc_ap]" "[dr_ap]" "[oz_ap]" "[lb_ap]" "[oz_m]" "[lne]" "[pnt]" "[pca]" "[pnt_pr]"
    "[pca_pr]" "[pied]" "[pouce]" "[ligne]" "[didot]" "[cicero]" "[degF]" "[degR]" "[degRe]"
    "[Cal]" "[Btu_39]" "[Btu_59]" "[Btu_60]" "[Btu_m]" "[Btu_IT]" "[Btu_th]" "[Btu]" "[HP]"
    "[den]" "[mesh_i]" "[Ch]" "[drp]" "[hnsf'U]" "[HPF]" "[LPF]" "[S]" "[hp'_X]" "[hp'_C]"
    "[hp'_M]" "[hp'_Q]" "[hp_X]" "[hp_C]" "[hp_M]" "[hp_Q]" "[kp_X]" "[kp_C]" "[kp_M]" "[kp_Q]"
    "[diop]" "[car_m]" "[car_Au]" "[smoot]" "[m/s2/Hz^(1/2)]" "[psi]" "atm" "[wood'U]"
    "[iU]" "[IU]" "[MET]" "[g]"))

(define (atom? s)
  (or (member s plain-atoms) (member s metric-atoms)
      (for/or ([p (in-list prefixes)])
        (and (> (string-length s) (string-length p))
             (string-prefix? s p)
             (member (substring s (string-length p)) metric-atoms)
             #t))))

;; simple-unit with an optional exponent: "cm2", "10*3", "s-1", "m[Hg]"
(define (component-ok? s)
  (cond
    [(regexp-match? #px"^[0-9]+$" s) #t]                                   ; a factor
    [else
     ;; trailing exponent, outside brackets
     (define m (regexp-match #px"^(.*?[^0-9+\\-])([+\\-]?[0-9]+)$" s))
     (or (and (atom? s) #t)
         (and m (atom? (cadr m)) #t))]))

;; ucum-code? : string -> boolean   the UCUM grammar: term = ['/'] component (('.'|'/') component)*,
;; component = annotatable [annotation] | annotation | factor | '(' term ')'
(define (ucum-code? code)
  (define n (string-length code))
  (define (printable? c) (let ([i (char->integer c)]) (and (>= i 33) (<= i 126))))
  ;; parse-term : index -> index | #f
  (define (parse-term i)
    (define i1 (if (and (< i n) (char=? (string-ref code i) #\/)) (add1 i) i))
    (let loop ([j (parse-component i1)])
      (cond [(not j) #f]
            [(and (< j n) (memv (string-ref code j) '(#\. #\/))) (loop (parse-component (add1 j)))]
            [else j])))
  (define (parse-annotation i)                  ; at '{'
    (let loop ([j (add1 i)])
      (cond [(>= j n) #f]
            [(char=? (string-ref code j) #\}) (add1 j)]
            [(memv (string-ref code j) '(#\{)) #f]
            [else (loop (add1 j))])))
  (define (parse-component i)
    (cond
      [(>= i n) #f]
      [(char=? (string-ref code i) #\{) (parse-annotation i)]
      [(char=? (string-ref code i) #\()
       (define j (parse-term (add1 i)))
       (and j (< j n) (char=? (string-ref code j) #\)) (add1 j))]
      [else
       ;; read a simple unit: up to . / ( ) { at bracket depth 0
       (define end
         (let loop ([j i] [depth 0])
           (cond [(>= j n) (and (= depth 0) j)]
                 [else
                  (define c (string-ref code j))
                  (cond [(char=? c #\[) (loop (add1 j) (add1 depth))]
                        [(char=? c #\]) (and (> depth 0) (loop (add1 j) (sub1 depth)))]
                        [(and (= depth 0) (memv c '(#\. #\/ #\( #\) #\{ #\}))) j]
                        [else (loop (add1 j) depth)])])))
       (and end (> end i)
            (component-ok? (substring code i end))
            (if (and (< end n) (char=? (string-ref code end) #\{))
                (parse-annotation end)
                end))]))
  (and (> n 0)
       (for/and ([c (in-string code)]) (printable? c))
       (let ([j (parse-term 0)]) (and j (= j n)))))

(define (check target previous records)
  (define q (hash-ref target 'valueQuantity #f))
  (define code (and (hash? q) (hash-ref q 'code #f)))
  (cond
    [(not (string? code)) 'undecided]
    [(and (equal? (hash-ref q 'system #f) ucum-system) (ucum-code? code)) #t]
    [else (format "If a numeric value, valueQuantity.code SHALL be selected from UCUM (http://unitsofmeasure.org): found code ~s~a."
                  code
                  (if (equal? (hash-ref q 'system #f) ucum-system) "" (format " with system ~s" (hash-ref q 'system "none"))))]))

(module+ test
  (require rackunit)
  (for ([c '("mmol/L" "1" "kg" "%" "fL" "g/cm2" "min/d" "mg/dL" "/min" "L/min" "s" "10*6/uL" "kg/m2"
             "10*3/uL" "cm" "d/wk" "ms" "Cel" "g/dL" "mm[Hg]" "{pack-years}" "pg" "/a" "[in_i]" "[lb_av]"
             "kg/(m2.s)" "mL/min/{1.73_m2}" "[degF]" "m[H2O]" "{score}" "[IU]/L" "ug/L" "s-1" "/[HPF]" "%{HemoglobinA1C}")])
    (check-true (ucum-code? c) c))
  (for ([c '("millimoles per liter" "mmHg" "" "mg/" "kg/(m2" "lbs" "{a")])
    (check-false (ucum-code? c) c)))
