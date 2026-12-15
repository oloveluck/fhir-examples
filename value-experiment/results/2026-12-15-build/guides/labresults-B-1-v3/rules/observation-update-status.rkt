#lang racket/base
;; sf8e67676: a held cancelled Observation is never updated; a held final or corrected one
;; only to corrected or cancelled.
(require fhir/store/rule-kit)
(provide type satisfies check)
(define type "Observation")
(define satisfies '("sf8e67676"))

(define message
  "An update of an Observation (a PUT to an id the server already holds) SHALL be refused when the Observation the server holds has the status cancelled; and when the held Observation has the status final or corrected, the update SHALL be refused unless its status is corrected or cancelled.")

(define (check target previous records)
  (cond
    [(not previous) #t]
    [else
     (define held (hash-ref previous 'status #f))
     (define new (hash-ref target 'status #f))
     (cond
       [(equal? held "cancelled") message]
       [(member held '("final" "corrected"))
        (if (member new '("corrected" "cancelled")) #t message)]
       [else #t])]))
