#lang racket/base
;; DocumentReference.content repetitions: s32391f59, sf1c4374f, s2baf3172 (they SHALL all represent the
;; same document, in a different format or attachment metadata) and see93b750, sc7284abd, s2fa21294
;; (they SHALL NOT be different versions of the same content).
;;
;; Two repetitions in the same format (same contentType, format and language) can differ only in
;; attachment metadata. Then the same document has the same bytes: a different hash, size or inline
;; data means different content in the same format, which is another version (or another document),
;; never the same document. That is what is refused; repetitions in different formats are accepted.
(require racket/string racket/list fhir/store/rule-kit)
(provide type satisfies check)
(define type "DocumentReference")
(define satisfies '("s32391f59" "sf1c4374f" "s2baf3172" "see93b750" "sc7284abd" "s2fa21294"))

(define msg
  (string-append
   "If there are multiple `DocumentReference.content` element repetitions, these SHALL all represent the same document in different format or attachment metadata. "
   "The content element SHALL NOT contain different versions of the same content."))

;; form : content -> list   what a repetition's format is
(define (form c)
  (define a (hash-ref c 'attachment (hasheq)))
  (define f (hash-ref c 'format #f))
  (list (and (hash? a) (hash-ref a 'contentType #f))
        (and (hash? a) (hash-ref a 'language #f))
        (and (hash? f) (hash-ref f 'system #f))
        (and (hash? f) (hash-ref f 'code #f))))

;; differs? : attachment attachment -> boolean   the two carry different bytes, by what both state
(define (differs? a b)
  (for/or ([k (in-list '(hash size data))])
    (define x (hash-ref a k #f))
    (define y (hash-ref b k #f))
    (and x y (not (equal? x y)))))

(define (check target previous records)
  (define cs (let ([c (hash-ref target 'content '())])
               (if (list? c) (filter (lambda (c) (and (hash? c) (hash? (hash-ref c 'attachment #f)))) c) '())))
  (or (for*/or ([(c i) (in-indexed cs)] [d (in-list (drop cs (add1 i)))])
        (and (equal? (form c) (form d))
             (differs? (hash-ref c 'attachment) (hash-ref d 'attachment))
             msg))
      #t))
