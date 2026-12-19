#lang racket/base
;;; xlsx-compare.rkt — this toolkit's spreadsheets held to the IG Publisher's, workbook by workbook.
;;;
;;;   racket ig-site/xlsx-compare.rkt <official output> <our site> [n]
;;;
;;; Every `.xlsx` the IG Publisher wrote at the top of its output is set beside the one a build of
;;; this toolkit wrote (`raco fhir-site build <run> -o <out>`, then <out>/site). Two workbooks are the
;;; same when they have the same sheets in the same order and, in each sheet, the same rows (each
;;; row's hidden flag and every cell's value, a shared string read through the string table), the
;;; same columns hidden, the same sheet XML apart from its column widths and its data, the same
;;; styles and the same defined names. Column WIDTHS are measured apart: POI sizes a column by the
;;; font metrics of the machine it runs on, this toolkit by Calibri's (fhir/site/xlsx); the report
;;; says how many are the same and how much wider or narrower the others are. Up to n differences
;;; of each workbook are printed (4).

(require racket/list racket/string racket/port racket/math file/unzip xml)

;; A Workbook is (workbook (listof string) (hash string Sheet) (hash string string))
;;   sheet names in order, each sheet by name, and the extras: styles, defined names and each
;;   sheet's XML without its columns and data, by a name of their own.
;; A Sheet is (sheet (listof Row) (listof Col)).
;; A Row is (list reference hidden (hash reference value)).
;; A Col is (list min max width hidden).
(struct workbook (names sheets extras))
(struct sheet (rows cols))

;; zip-entries : path -> (hash string bytes)   every entry of an archive
(define (zip-entries p)
  (define out (make-hash))
  (call-with-input-file p
    (lambda (in)
      (unzip in (lambda (name dir? port)
                  (unless dir? (hash-set! out (bytes->string/utf-8 name) (port->bytes port)))))))
  out)

;; parsed : bytes -> xexpr   an XML part, whitespace between elements dropped
(define (parsed b)
  (parameterize ([collapse-whitespace #f] [xexpr-drop-empty-attributes #f])
    (xml->xexpr (document-element (read-xml (open-input-bytes b))))))

;; local : symbol -> symbol   an element's name without its prefix
(define (local n) (string->symbol (last (string-split (symbol->string n) ":"))))

;; kids : xexpr symbol -> (listof xexpr)   the child elements of a name
(define (kids x name)
  (if (pair? x)
      (for/list ([k (in-list (cddr x))] #:when (and (pair? k) (eq? (local (car k)) name))) k)
      '()))
(define (kid x name) (let ([ks (kids x name)]) (and (pair? ks) (car ks))))
(define (attr x name) (and (pair? x) (let ([a (assq name (cadr x))]) (and a (cadr a)))))

;; text-of : xexpr -> string   the text an element holds, at any depth
(define (text-of x)
  (cond [(string? x) x]
        [(pair? x) (apply string-append (map text-of (cddr x)))]
        [(exact-integer? x) (string (integer->char x))]
        [(symbol? x) (case x [(amp) "&"] [(lt) "<"] [(gt) ">"] [(quot) "\""] [(apos) "'"] [else ""])]
        [else ""]))

;; load : path -> Workbook
(define (load p)
  (define z (zip-entries p))
  (define strings
    (let ([b (hash-ref z "xl/sharedStrings.xml" #f)])
      (if b
          (for/vector ([si (in-list (kids (parsed b) 'si))])
            (apply string-append (for/list ([t (in-list (deep si 't))]) (text-of t))))
          (vector))))
  (define wb-text (bytes->string/utf-8 (hash-ref z "xl/workbook.xml")))
  (define names (for/list ([s (in-list (kids (kid (parsed (hash-ref z "xl/workbook.xml")) 'sheets) 'sheet))])
                  (attr s 'name)))
  (define sheets
    (for/hash ([n (in-list names)] [i (in-naturals 1)])
      (define x (parsed (hash-ref z (format "xl/worksheets/sheet~a.xml" i))))
      (define rows
        (for/list ([r (in-list (kids (kid x 'sheetData) 'row))])
          (list (attr r 'r) (attr r 'hidden)
                (for/hash ([c (in-list (kids r 'c))])
                  (define v (kid c 'v))
                  (values (attr c 'r)
                          (and v (let ([t (text-of v)])
                                   (if (equal? (attr c 't) "s") (vector-ref strings (string->number t)) t))))))))
      (define cols (for/list ([c (in-list (kids (kid x 'cols) 'col))])
                     (list (attr c 'min) (attr c 'max) (attr c 'width) (attr c 'hidden))))
      (values n (sheet rows cols))))
  (define extras
    (for/fold ([h (hash "styles" (bytes->string/utf-8 (hash-ref z "xl/styles.xml"))
                        "definedNames" (let ([m (regexp-match #rx"<definedNames>.*</definedNames>" wb-text)]) (if m (car m) "")))])
              ([i (in-range 1 (add1 (length names)))])
      (define t (bytes->string/utf-8 (hash-ref z (format "xl/worksheets/sheet~a.xml" i))))
      (hash-set h (format "sheet~a" i)
                (regexp-replace #rx"<sheetData>.*</sheetData>"
                                (regexp-replace #rx"<cols>.*?</cols>" t "") ""))))
  (workbook names sheets extras))

;; deep : xexpr symbol -> (listof xexpr)   every element of a name, at any depth
(define (deep x name)
  (if (pair? x)
      (append (if (eq? (local (car x)) name) (list x) '())
              (append-map (lambda (k) (deep k name)) (cddr x)))
      '()))

;; differences : Workbook Workbook -> (listof list)
(define (differences a b)
  (append
   (if (equal? (workbook-names a) (workbook-names b)) '() (list (list 'sheets (workbook-names a) (workbook-names b))))
   (for*/list ([n (in-list (workbook-names a))]
               #:when (hash-ref (workbook-sheets b) n #f)
               [d (in-list (sheet-differences n (hash-ref (workbook-sheets a) n) (hash-ref (workbook-sheets b) n)))])
     d)
   (for/list ([(k v) (in-hash (workbook-extras a))]
              #:unless (equal? v (hash-ref (workbook-extras b) k #f)))
     (list 'xml k))))

;; sheet-differences : string Sheet Sheet -> (listof list)
(define (sheet-differences n a b)
  (append
   (if (= (length (sheet-rows a)) (length (sheet-rows b))) '()
       (list (list n 'rows (length (sheet-rows a)) (length (sheet-rows b)))))
   (for*/list ([(x y) (in-parallel (sheet-rows a) (sheet-rows b))]
               [d (in-list
                   (append
                    (if (equal? (second x) (second y)) '() (list (list n 'hidden (first x) (second x) (second y))))
                    (for/list ([k (in-list (remove-duplicates (append (hash-keys (third x)) (hash-keys (third y)))))]
                               #:unless (equal? (hash-ref (third x) k 'none) (hash-ref (third y) k 'none)))
                      (list n k (hash-ref (third x) k 'none) (hash-ref (third y) k 'none)))))])
     d)
   (let ([fa (map (lambda (c) (list (first c) (fourth c))) (sheet-cols a))]
         [fb (map (lambda (c) (list (first c) (fourth c))) (sheet-cols b))])
     (if (equal? fa fb) '() (list (list n 'cols fa fb))))))

;; width-ratios : Workbook Workbook -> (listof real)   ours / theirs for each column of both
(define (width-ratios a b)
  (for*/list ([n (in-list (workbook-names a))]
              #:when (hash-ref (workbook-sheets b) n #f)
              [(x y) (in-parallel (sheet-cols (hash-ref (workbook-sheets a) n))
                                  (sheet-cols (hash-ref (workbook-sheets b) n)))]
              #:when (and (third x) (third y) (equal? (first x) (first y))))
    (/ (string->number (third y)) (string->number (third x)))))

;; median : (listof real) -> real
(define (median xs)
  (define v (sort xs <))
  (define n (length v))
  (if (even? n) (/ (+ (list-ref v (sub1 (quotient n 2))) (list-ref v (quotient n 2))) 2) (list-ref v (quotient n 2))))

(module+ main
  (define args (current-command-line-arguments))
  (define off (vector-ref args 0))
  (define ours (vector-ref args 1))
  (define shown (if (> (vector-length args) 2) (string->number (vector-ref args 2)) 4))
  (define names (sort (for/list ([f (in-list (directory-list off))]
                                 #:when (regexp-match? #rx"[.]xlsx$" (path->string f)))
                        (path->string f))
                      string<?))
  (define-values (same ratios)
    (for/fold ([same 0] [ratios '()]) ([nm (in-list names)])
      (define b (build-path ours nm))
      (cond
        [(not (file-exists? b)) (printf "== ~a missing\n" nm) (values same ratios)]
        [else
         (define wa (load (build-path off nm)))
         (define wb (load b))
         (define ds (differences wa wb))
         (unless (null? ds)
           (printf "== ~a ~a\n" nm (length ds))
           (for ([d (in-list (take ds (min shown (length ds))))])
             (define t (format "~s" d))
             (printf "   ~a\n" (substring t 0 (min 400 (string-length t))))))
         (values (if (null? ds) (add1 same) same) (append (width-ratios wa wb) ratios))])))
  (printf "same ~a of ~a\n" same (length names))
  (define exact (count (lambda (r) (= r 1)) ratios))
  (define others (filter (lambda (r) (not (= r 1))) ratios))
  (printf "column widths: ~a compared, ~a the same" (length ratios) exact)
  (unless (null? others)
    (printf "; the others ~a% wider on median (from ~a% to ~a%)"
            (real->decimal-string (* 100 (- (median others) 1)) 1)
            (real->decimal-string (* 100 (- (apply min others) 1)) 1)
            (real->decimal-string (* 100 (- (apply max others) 1)) 1)))
  (newline))
