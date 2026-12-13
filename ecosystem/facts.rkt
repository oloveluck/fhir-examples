#lang racket/base

;;; facts.rkt — an answer read as FACTS, for the comparisons of this folder that set this toolkit's
;;; answer beside a third party's resource by resource (forms-extract.rkt, apply.rkt): a resource is
;;; a Part, a line for each of its values by path; two answers' parts are paired by what they share.

(require racket/contract racket/list racket/string)

(provide (contract-out
          ;; current-mask : what is written in place of a leaf's value (ids generated at each run)
          [current-mask (parameter/c (-> any/c any/c))]
          [lines (-> any/c string? (listof string?))]
          [minus (-> list? list? list?)]
          [shared (-> list? list? exact-nonnegative-integer?)]
          [paired (-> (listof pair?) (listof pair?) (values (listof pair?) (listof pair?) (listof pair?)))]))

(define current-mask (make-parameter values))

;; lines : json path -> (listof string)   a line for each leaf
(define (lines j path)
  (cond [(hash? j) (append* (for/list ([k (in-list (sort (hash-keys j) symbol<?))]) (lines (hash-ref j k) (if (string=? path "") (symbol->string k) (format "~a.~a" path k)))))]
        [(list? j) (append* (for/list ([x (in-list j)] [n (in-naturals)]) (lines x (format "~a[~a]" path n))))]
        [(and (real? j) (not (exact-integer? j)) (= j (floor j))) (list (format "~a = ~a" path (inexact->exact (floor j))))]
        [else (list (format "~a = ~a" path ((current-mask) j)))]))

;; minus : (listof x) (listof x) -> (listof x)   as multisets
(define (minus xs ys) (for/fold ([xs xs]) ([y (in-list ys)]) (remove y xs)))
(define (shared xs ys) (- (length xs) (length (minus xs ys))))

;; paired : (listof Part) (listof Part) -> (values (listof (cons Part Part)) (listof Part) (listof Part))
;; each of ours with the reference's resource of its type that shares most facts with it (one at
;; least), the best pairs first; then ours and theirs left over
(define (paired here there)
  (define candidates
    (sort (for*/list ([h (in-list here)] [t (in-list there)]
                      #:when (equal? (car h) (car t))
                      [n (in-value (shared (cdr h) (cdr t)))]
                      #:when (positive? n))
            (list n h t))
          > #:key car))
  (let loop ([cs candidates] [pairs '()] [here here] [there there])
    (cond [(null? cs) (values (reverse pairs) here there)]
          [else
           (define h (cadr (car cs))) (define t (caddr (car cs)))
           (if (and (memq h here) (memq t there))
               (loop (cdr cs) (cons (cons h t) pairs) (remq h here) (remq t there))
               (loop (cdr cs) pairs here there))])))

(module+ test
  (require rackunit)
  (check-equal? (lines (hasheq 'a (list (hasheq 'b 1) (hasheq 'b 2.0)) 'c "x") "") '("a[0].b = 1" "a[1].b = 2" "c = x"))
  (check-equal? (minus '(1 1 2) '(1 3)) '(1 2))
  (check-equal? (shared '(1 1 2) '(1 3)) 1)
  (define-values (pairs here there)
    (paired (list (cons "A" '("x" "y")) (cons "A" '("p" "q")) (cons "B" '("x")))
            (list (cons "A" '("p" "q" "r")) (cons "A" '("x")) (cons "C" '("x")))))
  (check-equal? pairs (list (cons (cons "A" '("p" "q")) (cons "A" '("p" "q" "r"))) (cons (cons "A" '("x" "y")) (cons "A" '("x")))))
  (check-equal? here (list (cons "B" '("x"))))
  (check-equal? there (list (cons "C" '("x")))))
