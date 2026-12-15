#lang racket/base

;;; ig-driven.rkt — experiment I (PROTOCOL.md, "I: an application developed from its guide"): a
;;; small FHIR R4 service built for a use case and kept up through two changes of its
;;; requirements, with the toolkit (arm L: an implementation guide, served) or without it (arm G:
;;; Python by hand), and judged by scenarios of HTTP requests its developers did not see.
;;;
;;;   racket ig-driven.rkt author OUT [--slots a,b] [--model opus]
;;;       an agent that has not seen the toolkit writes each use case: tasks/<slot>/v1…v3
;;;       (REQUIREMENTS.md, CHANGE.md, scenarios.json)
;;;   racket ig-driven.rkt check OUT [--slots a,b] [--model sonnet]
;;;       a second agent, given the requirements and the requests alone, decides every answer
;;;       again; tasks/<slot>/v<k>/dropped.json names each step it decided otherwise
;;;   racket ig-driven.rkt baseline OUT [--slots a,b]
;;;       every held-out step asked of a FHIR server that knows no rule of the use case (a guide
;;;       that only names the resource types): tasks/<slot>/v<k>/plain.json names the steps it
;;;       answers rightly, so that a report can set them apart from the steps the service decides
;;;   racket ig-driven.rkt run OUT [--slots a,b] [--arms L,G] [--lineages 3] [--parallel 3] [--model sonnet] [--resume]
;;;       a lineage is three sessions: the build, then each change over what the one before left
;;;   racket ig-driven.rkt score OUT [--parallel 3]
;;;       each stage's `./serve` started once a held-out scenario and sent its requests: score.json
;;;   racket ig-driven.rkt report|misses PATH      PATH a run's directory, or the file `keep` wrote
;;;   racket ig-driven.rkt keep OUT FILE           the scored run as one JSON file
;;;
;;; Everything that decides a result is here: what is sent (`target`, `send`), what an answer is
;;; held to (`meets?`), which steps count (tasks.rkt's `scenarios`).

(require racket/file racket/list racket/string racket/math racket/port racket/path racket/system racket/tcp json
         net/http-client
         "tasks.rkt" "../implementers.rkt"
         (only-in "../../agent-bench/run-agent.rkt" run-item in-parallel audit current-resume? read-json-file write-json-file session-refusals))

(provide target meets? same-expectation? asks-of author-prompt checker-prompt after-dropped
         ;; what experiment J (given.rkt) shares: a service started and sent a scenario, the
         ;; processes it leaves stopped, and the report's formats
         run-scenario kill-under! outside-requests percent points thousands two padded)

;; ---- a request -----------------------------------------------------------------------------------
;; encoded : string -> string   every byte but letters, digits and - . _ ~ as %XX (what try.py's
;; urllib.parse.quote(…, safe="") writes: the judge and a developer's ./try send the same bytes)
(define (encoded s)
  (apply string-append
         (for/list ([b (in-bytes (string->bytes/utf-8 s))])
           (define c (integer->char b))
           (if (and (< b 128) (or (char-alphabetic? c) (char-numeric? c) (memv c '(#\- #\. #\_ #\~))))
               (string c)
               (string-append "%" (string-upcase (if (< b 16) (string-append "0" (number->string b 16)) (number->string b 16))))))))

;; target : string -> string   a step's path as it is sent: a leading slash, the query's names
;; and values percent-encoded
(define (target path)
  (define p (if (string-prefix? path "/") path (string-append "/" path)))
  (define m (regexp-match #rx"^([^?]*)[?](.*)$" p))
  (cond [(not m) p]
        [else
         (string-append (cadr m) "?"
                        (string-join (for/list ([pair (in-list (string-split (caddr m) "&"))])
                                       (define kv (regexp-match #rx"^([^=]*)=?(.*)$" pair))
                                       (string-append (encoded (cadr kv)) "=" (encoded (caddr kv))))
                                     "&"))]))

;; send : port-number string string (or/c jsexpr #f) -> (values natural (or/c jsexpr #f))
;; the answer's status and its body as JSON (#f when it is none); status 0 when no answer came in 30 s
(define (send port method path body)
  (define ch (make-channel))
  (define t
    (thread
     (lambda ()
       (channel-put
        ch
        (with-handlers ([exn:fail? (lambda (e) (cons 0 #f))])
          (define-values (status-line _headers in)
            (http-sendrecv "127.0.0.1" (target path) #:port port #:method method
                           #:headers (list "Content-Type: application/fhir+json" "Accept: application/fhir+json")
                           #:data (and body (jsexpr->bytes body))))
          (define text (port->bytes in))
          (close-input-port in)
          (cons (let ([m (regexp-match #px#"^HTTP/[0-9.]+ ([0-9]{3})" status-line)]) (if m (string->number (bytes->string/latin-1 (cadr m))) 0))
                (with-handlers ([exn:fail? (lambda (_) #f)]) (bytes->jsexpr text))))))))
  (define got (sync/timeout 30 ch))
  (unless got (kill-thread t))
  (if got (values (car got) (cdr got)) (values 0 #f)))

;; ---- what an answer is held to ---------------------------------------------------------------------
;; json=? : jsexpr jsexpr -> boolean   equal, a number equal to a number of the same value
(define (json=? a b)
  (cond [(and (real? a) (real? b)) (= a b)]
        [(and (list? a) (list? b)) (and (= (length a) (length b)) (andmap json=? a b))]
        [(and (hash? a) (hash? b))
         (and (= (hash-count a) (hash-count b))
              (for/and ([(k v) (in-hash a)]) (and (hash-has-key? b k) (json=? v (hash-ref b k)))))]
        [else (equal? a b)]))

;; at : jsexpr string -> jsexpr | 'nothing   the value at a dotted path with indexes ("name[0].family")
(define (at js path)
  (for/fold ([v js]) ([step (in-list (regexp-match* #px"[^.\\[\\]]+|\\[[0-9]+\\]" path))])
    (cond [(eq? v 'nothing) v]
          [(regexp-match #px"^\\[([0-9]+)\\]$" step)
           => (lambda (m) (let ([i (string->number (cadr m))]) (if (and (list? v) (< i (length v))) (list-ref v i) 'nothing)))]
          [(hash? v) (hash-ref v (string->symbol step) 'nothing)]
          [else 'nothing])))

;; resources-in : jsexpr -> (listof "Type/id")   the resources a Bundle holds, in its order (an
;; OperationOutcome, which says something of the search, is none of them)
(define (resources-in body)
  (if (and (hash? body) (equal? (hash-ref body 'resourceType #f) "Bundle"))
      (for*/list ([e (in-list (let ([es (hash-ref body 'entry '())]) (if (list? es) es '())))]
                  #:when (hash? e)
                  [r (in-value (hash-ref e 'resource #f))]
                  #:when (and (hash? r) (not (equal? (hash-ref r 'resourceType #f) "OperationOutcome"))))
        (format "~a/~a" (hash-ref r 'resourceType "?") (hash-ref r 'id "?")))
      '()))

;; searched-type : string -> string   the resource type a step's path names first
(define (searched-type path) (cadr (regexp-match #rx"^/?([^/?]*)" path)))
(define (of-type ids type) (filter (lambda (i) (string-prefix? i (string-append type "/"))) ids))
(define (same-set? a b) (equal? (sort (remove-duplicates a) string<?) (sort (remove-duplicates b) string<?)))
(define (ok? status) (<= 200 status 299))

;; meets? : Expect natural (or/c jsexpr #f) string -> boolean   does the answer to a step with
;; this path hold everything the expectation says?
(define (meets? expect status body path)
  (define bundle? (and (hash? body) (equal? (hash-ref body 'resourceType #f) "Bundle")))
  (define in (resources-in body))
  (define type (searched-type path))
  (for/and ([(k v) (in-hash expect)])
    (case k
      [(status) (case v
                  [("ok") (ok? status)]
                  [("refused") (<= 400 status 499)]
                  [("absent") (and (memv status '(404 410)) #t)]
                  [else #f])]
      [(ids) (and (ok? status) bundle? (list? v)
                  (if (eq? (hash-ref expect 'ordered #f) #t)
                      (equal? (of-type in type) v)
                      (and (same-set? (of-type in type) v) (= (length (of-type in type)) (length v)))))]
      [(ordered) #t]
      [(included) (and (ok? status) bundle? (list? v) (same-set? (filter (lambda (i) (not (member i (of-type in type)))) in) v))]
      [(total) (and (ok? status) bundle? (real? v) (real? (hash-ref body 'total #f)) (= (hash-ref body 'total) v))]
      [(count) (and (ok? status) bundle? (real? v) (= (length in) v))]
      [(values) (and (ok? status) (hash? body) (hash? v)
                     (for/and ([(p want) (in-hash v)]) (json=? (at body (symbol->string p)) want)))]
      [else #f])))

;; same-expectation? : Expect jsexpr -> boolean   did the second agent decide what the author did?
(define (same-expectation? author checker)
  (and (hash? checker)
       (for/and ([(k v) (in-hash author)])
         (define w (hash-ref checker k 'none))
         (case k
           [(status) (equal? v w)]
           [(ids) (and (list? w) (if (eq? (hash-ref author 'ordered #f) #t) (equal? v w) (same-set? v w)))]
           [(ordered) #t]
           [(included) (and (list? w) (same-set? v w))]
           [(total count) (and (real? w) (= v w))]
           [(values) (and (hash? w) (for/and ([(p want) (in-hash v)]) (json=? want (hash-ref w p 'none))))]
           [else #f]))))

;; asks-of : Expect -> jsexpr   what a step asks, without the answer: the forms, and for `values` the paths
(define (asks-of expect)
  (for/hasheq ([(k v) (in-hash expect)] #:unless (eq? k 'ordered))
    (values k (if (eq? k 'values) (sort (map symbol->string (hash-keys v)) string<?) #t))))

;; after-dropped : (listof Step) (Step -> boolean) -> (listof Step)   the steps to leave out: those
;; `differs?` names, and every step after one of them that writes (the store may not be what the
;; author took it to be)
(define (after-dropped steps differs?)
  (let loop ([steps steps] [doubtful? #f])
    (cond [(null? steps) '()]
          [else
           (define s (car steps))
           (define out? (or doubtful? (differs? s)))
           (define rest (loop (cdr steps) (or doubtful? (and (differs? s) (not (equal? (hash-ref s 'do) "GET"))))))
           (if out? (cons s rest) rest)])))

;; ---- author and checker ----------------------------------------------------------------------------
(define authoring-tools '("Bash(python3:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(grep:*)" "Bash(wc:*)"
                          "Read" "Write" "Edit" "Glob" "Grep"))
(define builtin '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))

;; author-prompt : Slot string -> string
(define (author-prompt slot area)
  (string-append
   "You are writing the material of an experiment in which developers build a small backend service and then keep it "
   "up to date as its requirements change. Only the files you write count. Work only in this directory; you may use "
   "python3 (standard library) to generate and to check files.\n\n"
   "The service: " area ". The clinic's other software talks to it over FHIR R4 REST. Design it as a small real "
   "service would need it: the records it keeps, the rules a record must meet to be accepted, and the questions its "
   "clients ask of it. State it completely enough that two developers working apart build services that answer every "
   "one of your requests alike.\n\n"
   "Write it in three versions, v1 to v3, as it might change over a year:\n"
   "- v1: the service as first agreed.\n"
   "- v2: a new REQUIRED data item is added to one kind of record, and the clients need one new query.\n"
   "- v3: a coded list changes (codes added and one withdrawn); a new rule between two items of a record is added; and "
   "one rule across records is added or changed.\n"
   "Each version keeps everything of the one before except what its change replaces.\n\n"
   "In every version the service has:\n"
   "- three or four kinds of record, each a FHIR R4 resource type, of at least three different resource types, one of "
   "them the Patient (or other record) the others refer to;\n"
   "- for each kind, 5 to 10 data items, each in a named element of the resource (the element as FHIR JSON names it; "
   "for a choice element the one type it takes here, such as valueQuantity), with whether it is required, how many "
   "may be given, and the values it may take;\n"
   "- at least one coded list whose codes are in a code system of the service's own (its url under the contract's "
   "base, every code with its display; no other code is allowed there), and at least one item fixed to a standard "
   "code given as system and code (LOINC, SNOMED CT);\n"
   "- rules of ONE record, numbered R1, R2, …: at least five (this is required when that is given; a number within a "
   "range; this date is not before that one; one of these two and not both; …);\n"
   "- rules ACROSS records, numbered X1, X2, …: at least two and at most four — a write refused because of what the "
   "service already holds or does not hold (a record must refer to a patient the service holds; no second record of a "
   "kind for the same patient and day; a record that has been completed or cancelled cannot be changed back; …);\n"
   "- queries, numbered Q1, Q2, …: at least six FHIR R4 searches the clients run — by patient, by a date range, by a "
   "code, by a status, two of these combined, sorted (`_sort`), a page (`_count`), a count (`_summary=count`), one "
   "with `_include`. Each uses search parameters FHIR R4 defines for that resource type, as FHIR defines them; at "
   "most two may be search parameters of the service's own, which the requirements define by name, type (token, "
   "date, string, number, reference or quantity) and the element read;\n"
   "- the life of a record, numbered L1, L2, …: which kinds may be updated, which deleted, what reading a deleted "
   "record answers, which keep their versions readable (`GET /Type/id/_history`).\n"
   "Nothing may rest on what the contract says is not judged.\n\n"
   "What the service is and how it is judged is fixed by this contract, which the developers are given word for word:\n\n"
   "--- CONTRACT.md ---\n" (contract-text slot) "--- end of CONTRACT.md ---\n\n"
   "For each version write a directory (v1, v2, v3) holding:\n\n"
   "1. REQUIREMENTS.md — complete and self-contained for its version (never \"as before\"), in the words of the "
   "service, for a developer who knows FHIR: what the service is for; each kind of record with its resource type; a "
   "table of its data items (item, element, required or optional, how many, values); the coded lists in full; the "
   "rules R and X, the queries Q and the lives L, numbered. It states requirements: it holds no profile, no FHIR "
   "Shorthand, no StructureDefinition and no code.\n\n"
   "2. CHANGE.md (v2 and v3 only) — what changed since the version before, in a few lines, as a changelog says it.\n\n"
   "3. scenarios.json — at least 16 scenarios for that version, a JSON array of\n"
   "   {\"id\": \"s01\", \"about\": \"<what it tests, a few words>\", \"steps\": [<step>, …]}\n"
   "   where a step is\n"
   "   {\"do\": \"PUT\", \"path\": \"Patient/p1\", \"body\": <the FHIR resource>, \"expect\": {\"status\": \"ok\"}, \"kind\": \"setup\", \"tests\": \"setup\"}\n"
   "   - \"do\" is GET, PUT, POST or DELETE; \"path\" is the path and query after the base url (\"Observation?patient=p1&date=ge2026-01-01\"), "
   "written plainly (the judge percent-encodes it); \"body\" is there for PUT and POST only.\n"
   "   - \"expect\" says what the answer must be, in the contract's terms, with one or more of: \"status\": \"ok\" | \"refused\" | \"absent\"; "
   "\"ids\": [\"Observation/o1\", …] (with \"ordered\": true when the request sorts); \"included\": [\"Patient/p1\"]; \"total\": 3; "
   "\"count\": 2; \"values\": {\"status\": \"final\", \"valueQuantity.value\": 5.5, \"category[0].coding[0].code\": \"x\"}. A write expects a "
   "status; a search expects ids, a total or a count; a read expects a status or values.\n"
   "   - \"kind\" is what the step tests: \"setup\" (a write a later step needs: it meets every requirement and expects ok), "
   "\"rule\" (a write that tests a rule of one record or a data item, accepted or refused), \"across\" (a write that tests "
   "a rule across records), \"query\", or \"life\". \"tests\" is the requirement's number (R3, X1, Q2, L1), a data item's "
   "name, or \"setup\".\n"
   "   - in v2 and v3, a step that a service still built for the version before would answer wrongly has \"change\": true; "
   "at least 20 steps of each of those versions do.\n"
   "   Each scenario starts on an empty service and creates what it needs (with PUT and ids of its own choosing), and "
   "has 6 to 25 steps. Between them the scenarios of a version: have records accepted with every optional item given "
   "and left out and with every code of every list; break every rule R and every rule X at least once, each refused "
   "write breaking ONE requirement and being right in everything else; follow some refused writes with a read or a "
   "search that shows the store is as it was; run every query Q over records that tell the right answer from a "
   "plausible wrong one (records that match beside near misses: another patient's, just outside the date range, "
   "another code or status); and show every life L.\n"
   "   EVERY request body, of an accepted write or a refused one, is valid FHIR R4 for its resource type on its own: "
   "only elements the type has, values of the right JSON shape, the elements FHIR itself requires present, and the "
   "codes of FHIR's own required value sets (a status and the like) right. A fault is against the requirements, never "
   "against FHIR. No body has meta.profile.\n"
   "   Every id an expectation names was created earlier in its scenario by an accepted write and not deleted since. "
   "Order the scenarios so that the kinds are mixed (every fourth scenario is shown to the developers as a sample, "
   "its requests without its expectations).\n\n"
   "Generate the scenarios with a Python script you keep in the directory (make_scenarios.py) that holds a small "
   "model of the requirements and works each expectation out from it, and check that every scenarios.json parses and "
   "its scenario ids are unique. When the three directories are complete, end with one short line."))

;; checker-prompt : -> string
(define (checker-prompt)
  (string-append
   "You are checking test material. This directory holds three versions (v1 to v3) of the requirements of a small "
   "FHIR R4 service. Each version has REQUIREMENTS.md and requests.json: scenarios, each a sequence of requests "
   "sent in order to a newly started service with an empty store. CONTRACT.md says what the service is and how its "
   "answers are judged.\n\n"
   "Each step of requests.json is {\"n\", \"do\", \"path\", \"body\", \"asks\"}. \"asks\" names what must be decided of the "
   "answer, in the contract's terms: \"status\", \"ids\", \"included\", \"total\", \"count\", or \"values\" with the paths "
   "asked for. For every step of every scenario of every version, decide for yourself what a service that meets that "
   "version's requirements exactly must answer, following the scenario's requests in order (a refused write changes "
   "nothing; an accepted one does). Nobody has told you the answers. Use python3 (standard library) where it helps.\n\n"
   "Write, in each version's directory, expected.json: a JSON array with one object for each step,\n"
   "  {\"scenario\": \"s01\", \"n\": 3, \"expect\": {\"status\": \"refused\"}}\n"
   "  {\"scenario\": \"s02\", \"n\": 7, \"expect\": {\"ids\": [\"Observation/o2\", \"Observation/o1\"]}}   (in the answer's order when the request sorts)\n"
   "  {\"scenario\": \"s02\", \"n\": 9, \"expect\": {\"values\": {\"status\": \"final\"}}}\n"
   "  {\"scenario\": \"s03\", \"n\": 2, \"expect\": \"undecided\", \"reason\": \"<why>\"}   when the requirements and the contract do not "
   "decide it, or when the request's body is not valid FHIR R4 on its own.\n"
   "\"status\" is \"ok\", \"refused\" or \"absent\".\n\n"
   "Work only in this directory. When the three expected.json files are written, end with one short line."))

(define (ensure-clean-directory! d) (when (directory-exists? d) (delete-directory/files d)) (make-directory* d))

;; author! : Slot dir model -> void   the agent's three versions, put under tasks/<slot>
(define (author! slot out model)
  (define work (build-path out (format "author-~a" slot)))
  (define rec (run-item (format "author-~a" slot) (author-prompt slot (cdr (assoc slot areas))) work model authoring-tools
                        #:builtin builtin #:timeout 7200 #:max-turns 250))
  (define dest (build-path tasks-root slot))
  (ensure-clean-directory! dest)
  (for ([v (in-list versions)])
    (define from (build-path work (format "v~a" v)))
    (define to (build-path dest (format "v~a" v)))
    (make-directory* to)
    (for ([n (in-list '("REQUIREMENTS.md" "CHANGE.md" "scenarios.json"))] #:when (file-exists? (build-path from n)))
      (copy-file (build-path from n) (build-path to n))))
  (make-directory* (build-path dest "author"))
  (for ([f (in-list (find-files (lambda (p) (regexp-match? #rx"[.]py$" (path->string p))) work))])
    (copy-file f (build-path dest "author" (regexp-replace* #rx"/" (path->string (find-relative-path (simplify-path work) (simplify-path f))) "-")) #t))
  (printf "~a: ~as, ~a input tokens, ~a turns; scenarios ~a\n" slot (hash-ref rec 'seconds) (hash-ref rec 'input_tokens) (hash-ref rec 'turns)
          (for/list ([v (in-list versions)]) (with-handlers ([exn:fail? (lambda (e) 'missing)]) (length (all-scenarios slot v)))))
  (flush-output))

;; check! : Slot dir model -> void   the second agent's answers; tasks/<slot>/v<k>/dropped.json
;; names each step left out: one it decided otherwise or did not decide, and each step after such a write
(define (check! slot out model)
  (define work (build-path out (format "check-~a" slot)))
  (define (prepare)
    (display-to-file (contract-text slot) (build-path work "CONTRACT.md") #:exists 'truncate)
    (for ([v (in-list versions)])
      (define d (build-path work (format "v~a" v)))
      (make-directory* d)
      (display-to-file (requirements slot v) (build-path d "REQUIREMENTS.md") #:exists 'truncate)
      (write-json-file
       (build-path d "requests.json")
       (for/list ([s (in-list (all-scenarios slot v))])
         (hasheq 'id (hash-ref s 'id)
                 'steps (for/list ([step (in-list (hash-ref s 'steps))])
                          (hash-set (for/hasheq ([k (in-list '(n do path body))] #:when (hash-has-key? step k)) (values k (hash-ref step k)))
                                    'asks (asks-of (hash-ref step 'expect)))))))))
  (define rec (run-item (format "check-~a" slot) (checker-prompt) work model authoring-tools
                        #:prepare prepare #:builtin builtin #:timeout 7200 #:max-turns 250))
  (for ([v (in-list versions)])
    (define f (build-path work (format "v~a" v) "expected.json"))
    (define answers (if (file-exists? f) (with-handlers ([exn:fail? (lambda (_) '())]) (read-json-file f)) '()))
    (define by-step (for/hash ([x (in-list (if (list? answers) answers '()))] #:when (hash? x))
                      (values (cons (hash-ref x 'scenario #f) (hash-ref x 'n #f)) x)))
    (define dropped
      (for*/list ([s (in-list (all-scenarios slot v))]
                  [differs? (in-value (lambda (step)
                                        (define x (hash-ref by-step (cons (hash-ref s 'id) (hash-ref step 'n)) #f))
                                        (not (and x (same-expectation? (hash-ref step 'expect) (hash-ref x 'expect #f))))))]
                  [step (in-list (after-dropped (hash-ref s 'steps) differs?))])
        (hasheq 'scenario (hash-ref s 'id) 'n (hash-ref step 'n) 'kind (hash-ref step 'kind "") 'tests (hash-ref step 'tests "")
                'author (hash-ref step 'expect)
                'checker (let ([x (hash-ref by-step (cons (hash-ref s 'id) (hash-ref step 'n)) #f)])
                           (cond [(not x) "no answer"]
                                 [(differs? step) x]
                                 [else "after a step decided otherwise"])))))
    (define dir (build-path tasks-root slot (format "v~a" v)))
    (write-json-file (build-path dir "expected.json") (if (list? answers) answers '()))
    (write-json-file (build-path dir "dropped.json") dropped)
    (printf "~a v~a: ~a steps in ~a scenarios, ~a left out after the second agent\n" slot v
            (for/sum ([s (in-list (all-scenarios slot v))]) (length (hash-ref s 'steps))) (length (all-scenarios slot v)) (length dropped)))
  (printf "~a: checked in ~as, ~a input tokens\n" slot (hash-ref rec 'seconds) (hash-ref rec 'input_tokens))
  (flush-output))

;; ---- run: a lineage's three sessions ----------------------------------------------------------------
;; allowed : Arm -> (listof string)   every command, as both arms' sessions are given them: what a
;; session must not do is held by the audit after it (`forbidden`, `outside-requests`). It was a list
;; of command prefixes until 2026-12-14: Claude Code 2.1 refuses any command that is not one simple
;; command of the list (`cd guide && python3 - <<E …`, a long heredoc), and the first run of "I
;; again" lost 3 to 11 commands a session of arm O, 0 to 5 of arm G — edits a developer then
;; reported as made (PROTOCOL.md, "I again, the guide only: a harness defect")
(define (allowed arm) '("Bash" "Read" "Write" "Edit" "Glob" "Grep"))

;; what a session's commands must not name: the network's tools, where the material came from, and
;; (for G) the toolkit
(define (forbidden arm)
  (append '("pip " "wget" "git clone" "github" "/home/" "fhir-examples" "value-experiment" "ig-driven")
          (if (eq? arm 'G) '("raco " "racket") '())))

;; outside-requests : Record -> (listof string)   the commands that name a url off this machine
(define (outside-requests rec)
  (for/list ([c (in-list (hash-ref rec 'commands '()))]
             #:when (for/or ([u (in-list (regexp-match* #px"https?://[^/\\s\"']+" c))])
                      (not (regexp-match? #px"^https?://(localhost|127[.]0[.]0[.]1|\\$|\\{|example[.]org|loinc[.]org|snomed[.]info|unitsofmeasure[.]org|hl7[.]org|terminology[.]hl7[.]org)" u))))
    c))

;; kill-under! : string -> void   every process whose working directory's path holds `piece`: the
;; servers a session, or a scored stage, left running
(define (kill-under! piece)
  (for ([p (in-list (directory-list "/proc"))] #:when (regexp-match? #px"^[0-9]+$" (path->string p)))
    (define cwd (with-handlers ([exn:fail? (lambda (_) #f)]) (path->string (resolve-path (build-path "/proc" p "cwd")))))
    (when (and cwd (string-contains? cwd piece))
      (system* (find-executable-path "kill") "-9" (path->string p)))))

(define (lineage-id slot arm i) (format "~a-~a-~a" slot arm i))
(define (stage-dir out slot arm i v) (build-path out (lineage-id slot arm i) (format "v~a" v)))

;; run-stage! : dir Slot Arm natural Version model -> void   one session of a lineage
(define (run-stage! out slot arm i v model)
  (define work (stage-dir out slot arm i v))
  (define before (and (> v 1) (stage-dir out slot arm i (sub1 v))))
  (define id (format "~a-v~a" (lineage-id slot arm i) v))
  (define rec
    (run-item id (task-prompt arm v) work model (allowed arm)
              #:prepare (lambda () (prepare-stage! slot arm v work before))
              #:builtin builtin #:timeout 3600 #:max-turns 150))
  (kill-under! (string-append "/" id))
  (kill-under! (path->string (path->complete-path (simplify-path work))))   ; the agent's directory is a link to it
  ;; arm B: the guide as the session left it is compiled once more by the given ./build (its agent
  ;; is called only for what changed since the developer's last ./build)
  (when (eq? arm 'B)
    (for ([f (in-list '("build" "serve"))] [text (in-list (list build-script built-serve))])
      (display-to-file text (build-path work f) #:exists 'truncate)
      (file-or-directory-permissions (build-path work f) #o755))
    (parameterize ([current-directory work])
      (void (system "./build > build-final.txt 2>&1")))
    (kill-under! (path->string (path->complete-path (simplify-path work)))))
  (define bad (append (audit rec (forbidden arm)) (outside-requests rec)))
  (unless (null? bad) (display-lines-to-file bad (build-path work "AUDIT") #:exists 'truncate))
  (printf "~a ~as in ~a out ~a turns ~a~a~a\n" id (hash-ref rec 'seconds) (hash-ref rec 'input_tokens)
          (hash-ref rec 'output_tokens) (hash-ref rec 'turns)
          (if (file-exists? (build-path work "serve")) "" "  NO ./serve") (if (null? bad) "" "  AUDIT"))
  (flush-output))

(define (run-lineage! out slot arm i model)
  (for ([v (in-list versions)]) (run-stage! out slot arm i v model)))

;; lineages : dir -> (listof (list Slot Arm natural))   the lineages a run holds
(define (lineages out)
  (for*/list ([slot (in-list (slots))] [arm (in-list arms)] [i (in-range 1 100)]
              #:when (directory-exists? (build-path out (lineage-id slot arm i))))
    (list slot arm i)))

;; ---- score: each stage's service, sent the held-out scenarios ----------------------------------------
(define (free-port)
  (define l (tcp-listen 0 1 #t "127.0.0.1"))
  (define-values (_h port _rh _rp) (tcp-addresses l #t))
  (tcp-close l)
  port)

;; answer-summary : natural (or/c jsexpr #f) -> string   an answer in a line, for the misses
(define (answer-summary status body)
  (cond [(and (hash? body) (equal? (hash-ref body 'resourceType #f) "Bundle"))
         (format "~a Bundle total ~a: ~a" status (hash-ref body 'total "-") (string-join (resources-in body) " "))]
        [(and (hash? body) (equal? (hash-ref body 'resourceType #f) "OperationOutcome"))
         (define text (string-join (for/list ([i (in-list (let ([is (hash-ref body 'issue '())]) (if (list? is) is '())))] #:when (hash? i))
                                     (format "~a" (hash-ref i 'diagnostics (hash-ref (let ([d (hash-ref i 'details #f)]) (if (hash? d) d (hasheq))) 'text ""))))
                                   "; "))
         (format "~a ~a" status (substring text 0 (min 240 (string-length text))))]
        [(hash? body) (format "~a ~a/~a" status (hash-ref body 'resourceType "?") (hash-ref body 'id "?"))]
        [else (format "~a" status)]))

;; run-scenario : dir Scenario dir -> (values boolean (listof (cons Step (cons boolean string))))
;; the stage's ./serve started in `work` with an empty store and its own temporary directory, the
;; scenario's requests sent in order: whether it started, and each step with whether its answer
;; meets the expectation and the answer in a line
(define (run-scenario work s scratch)
  (define port (free-port))
  (define tmp (build-path scratch (format "tmp-~a" (hash-ref s 'id))))
  (ensure-clean-directory! tmp)
  (define log (build-path scratch (format "~a.log" (hash-ref s 'id))))
  (define serve (build-path work "serve"))
  (define proc
    (and (file-exists? serve)
         (with-handlers ([exn:fail? (lambda (_) #f)])
           (call-with-output-file log #:exists 'truncate
             (lambda (o)
               (define env (environment-variables-copy (current-environment-variables)))
               (environment-variables-set! env #"TMPDIR" (path->bytes (path->complete-path tmp)))
               (define-values (p _o _i _e)
                 (parameterize ([subprocess-group-enabled #t] [current-directory work] [current-environment-variables env])
                   (subprocess o #f 'stdout (path->complete-path serve) (number->string port))))
               p)))))
  (define (stop!)
    (when proc (subprocess-kill proc #t) (sync proc))
    (kill-under! (path->string (path->complete-path (simplify-path work))))
    (when (directory-exists? tmp) (delete-directory/files tmp)))
  (define ready?
    (and proc
         (let wait ([n 0])
           (define-values (status _b) (send port "GET" "metadata" #f))
           (cond [(= status 200) #t]
                 [(or (> n 240) (not (eq? (subprocess-status proc) 'running))) #f]
                 [else (sleep 0.25) (wait (add1 n))]))))
  (define results
    (for/list ([step (in-list (hash-ref s 'steps))])
      (cond [ready?
             (define-values (status body) (send port (hash-ref step 'do) (hash-ref step 'path) (hash-ref step 'body #f)))
             (cons step (cons (and (meets? (hash-ref step 'expect) status body (hash-ref step 'path)) #t) (answer-summary status body)))]
            [else (cons step (cons #f "the service did not start"))])))
  (stop!)
  (values (and ready? #t) results))

;; written : dir -> jsexpr   what a stage's developer left: characters of guide (FSH) and of code
(define (written work)
  (define (size f) (string-length (with-handlers ([exn:fail? (lambda (_) "")]) (file->string f))))
  (define files
    (for/list ([f (in-list (find-files file-exists? work))]
               #:unless (let ([rel (path->string (find-relative-path (simplify-path (path->complete-path work)) (simplify-path (path->complete-path f))))])
                          (or (regexp-match? #px"^(sample|[.]try|[.]score|_outside)/" rel)
                              (regexp-match? #px"(^|/)(__pycache__|[.][^/]+)(/|$)" rel)
                              (member rel '("REQUIREMENTS.md" "CHANGE.md" "CONTRACT.md" "FSH.md" "SERVER.md" "BUILD.md" "build" "build-final.txt"
                                            "build-costs.jsonl" "try" "record.json" "score.json" "AUDIT"))
                              (regexp-match? #px"[.](db|db-wal|db-shm|log|tgz|sqlite|sqlite3|pyc)$" rel))))
      f))
  (define (rel f) (path->string (find-relative-path (simplify-path (path->complete-path work)) (simplify-path (path->complete-path f)))))
  (define guide (filter (lambda (f) (regexp-match? #px"^guide/.*[.]fsh$" (rel f))) files))
  (define serve-text (let ([f (build-path work "serve")]) (if (file-exists? f) (file->string f) "")))
  (define code (filter (lambda (f) (and (not (regexp-match? #px"^guide/" (rel f))) (not (equal? (rel f) "serve")))) files))
  (hasheq 'guide (for/sum ([f (in-list guide)]) (size f))
          'code (+ (for/sum ([f (in-list code)]) (size f)) (string-length serve-text))
          'generated (and (regexp-match? #rx"serve-ig|fhir-server serve app" (string-append serve-text (apply string-append (map (lambda (f) (with-handlers ([exn:fail? (lambda (_) "")]) (file->string f))) code)))) #t)))

;; plain-guide : (listof string) -> string   a guide that states no rule: a server of these
;; resource types with every interaction
(define (plain-guide types)
  (string-append
   "Instance: plain\nInstanceOf: CapabilityStatement\nUsage: #definition\n* status = #active\n* date = \"2026-12-01\"\n"
   "* kind = #requirements\n* fhirVersion = #4.0.1\n* format = #json\n* rest.mode = #server\n"
   (apply string-append
          (for/list ([t (in-list types)])
            (string-append "* rest.resource[+].type = #" t "\n"
                           (apply string-append
                                  (for/list ([i (in-list '("read" "vread" "create" "update" "delete" "search-type" "history-instance"))])
                                    (string-append "* rest.resource[=].interaction[+].code = #" i "\n"))))))))

;; baseline! : dir Slot -> void   each version's held-out steps asked of a plain FHIR server
(define (baseline! out slot)
  (for ([v (in-list versions)])
    (define work (build-path out "_plain" (format "~a-v~a" slot v)))
    (ensure-clean-directory! work)
    (make-directory* (build-path work "guide"))
    (define types (remove-duplicates (for*/list ([s (in-list (all-scenarios slot v))] [step (in-list (hash-ref s 'steps))])
                                       (searched-type (hash-ref step 'path)))))
    (display-to-file (sushi-config slot) (build-path work "guide" "sushi-config.yaml"))
    (display-to-file (plain-guide types) (build-path work "guide" "plain.fsh"))
    (display-to-file generated-serve (build-path work "serve"))
    (file-or-directory-permissions (build-path work "serve") #o755)
    (define scratch (build-path work ".score"))
    (ensure-clean-directory! scratch)
    (define scored
      (for*/list ([s (in-list (held-scenarios slot v))]
                  [r (in-list (let-values ([(ready? results) (run-scenario work s scratch)]) results))]
                  #:when (hash-ref (car r) 'scored #f))
        (list (format "~a.~a" (hash-ref s 'id) (hash-ref (car r) 'n)) (cadr r) (hash-ref (car r) 'kind ""))))
    (write-json-file (build-path tasks-root slot (format "v~a" v) "plain.json") (for/list ([x (in-list scored)] #:when (cadr x)) (car x)))
    (printf "~a v~a: a FHIR server with no rule of the use case answers ~a of ~a held-out steps rightly (~a)\n" slot v
            (count cadr scored) (length scored)
            (string-join (for/list ([k (in-list '("rule" "across" "query" "life"))])
                           (define mine (filter (lambda (x) (equal? (caddr x) k)) scored))
                           (format "~a ~a/~a" k (count cadr mine) (length mine)))
                         ", "))
    (flush-output)))

;; score-stage! : dir Slot Arm natural Version -> void   score.json in the stage's directory. Arm O's
;; service is the generated server over guide/ whatever its developer left in ./serve: the given
;; ./serve is written again before the stage is scored, and the score says whether it had changed
(define (score-stage! out slot arm i v)
  (define work (stage-dir out slot arm i v))
  (define scratch (build-path work ".score"))
  (ensure-clean-directory! scratch)
  (define serve-changed
    (and (memq arm '(O B))
         (let* ([f (build-path work "serve")] [was (and (file-exists? f) (file->string f))]
                [given (if (eq? arm 'B) built-serve generated-serve)])
           (display-to-file given f #:exists 'truncate)
           (file-or-directory-permissions f #o755)
           (not (equal? was given)))))
  (define-values (started cases)
    (for/fold ([started 0] [cases (hasheq)]) ([s (in-list (held-scenarios slot v))])
      (define-values (ready? results) (run-scenario work s scratch))
      (values (+ started (if ready? 1 0))
              (for/fold ([cases cases]) ([r (in-list results)] #:when (hash-ref (car r) 'scored #f))
                (define step (car r))
                (hash-set cases (string->symbol (format "~a.~a" (hash-ref s 'id) (hash-ref step 'n)))
                          (hasheq 'right (cadr r) 'kind (hash-ref step 'kind "") 'tests (hash-ref step 'tests "")
                                  'change (and (hash-ref step 'change #f) #t) 'expect (hash-ref step 'expect) 'got (cddr r)))))))
  (define total (length (held-scenarios slot v)))
  (define plain (plain-right slot v))
  (write-json-file (build-path work "score.json")
                   (hasheq 'slot slot 'arm (symbol->string arm) 'lineage i 'version v
                           'scenarios total 'started started 'written (written work) 'serve-changed serve-changed
                           'cases (for/hasheq ([(id c) (in-hash cases)]) (values id (hash-set c 'plain (and (member (symbol->string id) plain) #t))))))
  (printf "~a v~a: ~a of ~a held-out steps right~a\n" (lineage-id slot arm i) v
          (count (lambda (c) (hash-ref c 'right)) (hash-values cases)) (hash-count cases)
          (if (= started total) "" (format "  (started for ~a of ~a scenarios)" started total)))
  (flush-output))

;; ---- read a scored run ---------------------------------------------------------------------------------
;; A Stage is a jsexpr: a score.json with 'cost, the session's cost, and 'audit.
;; stages : path -> (listof Stage)   a run's directory, or the file kept of one
(define (stages path)
  (cond
    [(directory-exists? path)
     (for*/list ([l (in-list (lineages path))] [v (in-list versions)]
                 [dir (in-value (stage-dir path (car l) (cadr l) (caddr l) v))]
                 #:when (file-exists? (build-path dir "score.json")))
       (define rec (let ([f (build-path dir "record.json")]) (if (file-exists? f) (read-json-file f) (hasheq))))
       (define built (build-cost dir))
       (hash-set* (read-json-file (build-path dir "score.json"))
                  ;; a session's cost, and (arm B) its build agent's sessions in that stage
                  'cost (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns cost_usd))])
                          (values k (+ (let ([x (hash-ref rec k 0)]) (if (real? x) x 0)) (hash-ref built k 0))))
                  'build built
                  'audit (file-exists? (build-path dir "AUDIT"))
                  ;; the session's tool calls its runtime refused (recorded since 2026-12-14; read
                  ;; again from the transcript for a record made before, when it is still here)
                  'refused (let ([r (hash-ref rec 'refused #f)])
                             (if (exact-nonnegative-integer? r) r
                                 (session-refusals (let ([x (hash-ref rec 'session_id #f)]) (and (string? x) x)))))))]
    [else (read-json-file path)]))

;; build-cost : dir -> hash   what arm B's build agent cost in a stage: the sessions its ./build
;; logged in build-costs.jsonl (Claude Code's JSON results, one after another), summed
(define (build-cost dir)
  (define f (build-path dir "build-costs.jsonl"))
  (define results
    (if (file-exists? f)
        (let ([in (open-input-string (file->string f))])
          (let loop ([acc '()])
            (define x (with-handlers ([exn:fail? (lambda (_) eof)]) (read-json in)))
            (if (eof-object? x) (reverse acc) (loop (if (hash? x) (cons x acc) acc)))))
        '()))
  (define (n x) (if (real? x) x 0))
  (for/fold ([h (hasheq 'input_tokens 0 'output_tokens 0 'seconds 0 'turns 0 'cost_usd 0 'sessions 0)]) ([r (in-list results)])
    (define u (let ([u (hash-ref r 'usage (hasheq))]) (if (hash? u) u (hasheq))))
    (hash-set* h
               'input_tokens (+ (hash-ref h 'input_tokens) (n (hash-ref u 'input_tokens 0)) (n (hash-ref u 'cache_creation_input_tokens 0))
                                (n (hash-ref u 'cache_read_input_tokens 0)))
               'output_tokens (+ (hash-ref h 'output_tokens) (n (hash-ref u 'output_tokens 0)))
               'seconds (+ (hash-ref h 'seconds) (/ (n (hash-ref r 'duration_ms 0)) 1000.0))
               'turns (+ (hash-ref h 'turns) (n (hash-ref r 'num_turns 0)))
               'cost_usd (+ (hash-ref h 'cost_usd) (n (hash-ref r 'total_cost_usd 0)))
               'sessions (add1 (hash-ref h 'sessions)))))

;; impls-of : (listof Stage) (Stage Case-jsexpr -> boolean) -> (listof Impl)   the lineages as
;; implementations of their use case over the held-out steps `keep?` takes, cost a session's mean
(define (impls-of stages [keep? (lambda (s c) #t)])
  (define groups (group-by (lambda (s) (list (hash-ref s 'slot) (hash-ref s 'arm) (hash-ref s 'lineage))) stages))
  (for/list ([g (in-list groups)])
    (impl (hash-ref (car g) 'slot) (string->symbol (hash-ref (car g) 'arm))
          (for*/hash ([s (in-list g)] [(id c) (in-hash (hash-ref s 'cases))] #:when (keep? s c))
            (values (format "v~a/~a" (hash-ref s 'version) id)
                    (outcome #f (and (hash-ref c 'right) #t) (list (and (hash-ref c 'right) #t)))))
          (for/hasheq ([k (in-list '(input_tokens output_tokens seconds turns cost_usd))])
            (values k (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) g)))))))

;; ---- report --------------------------------------------------------------------------------------------
(define (percent x) (format "~a%" (/ (round (* 1000.0 x)) 10.0)))
(define (points x) (format "~a~a" (if (negative? x) "" "+") (/ (round (* 1000.0 x)) 10.0)))
(define (thousands x) (format "~ak" (/ (round (/ x 100.0)) 10.0)))
(define (two x) (/ (round (* 100.0 x)) 100.0))
(define (padded s n) (string-append s (make-string (max 1 (- n (string-length s))) #\space)))

;; toolkit-arm : the arm set beside G in a report: O when the run holds it, else L
(define toolkit-arm (make-parameter 'L))

;; compared : string (listof Impl) -> (values real (cons real real))
(define (compared label impls)
  (define t (toolkit-arm))
  (define with (filter (lambda (i) (positive? (hash-count (impl-outcomes i)))) impls))
  (cond
    [(or (null? (of-arm with t)) (null? (of-arm with 'G))) (printf "~a (no such steps)\n" (padded label 36)) (values 0 (cons 0 0))]
    [else
     (define d (difference with t 'G))
     (define ci (bootstrap-difference with t 'G))
     (define p (permutation-p with t 'G))
     (printf "~a ~a ~a, G ~a: ~a − G = ~a points (95% interval ~a to ~a; permutation p ~a)\n" (padded label 36)
             t (percent (share-right (of-arm with t))) (percent (share-right (of-arm with 'G))) t
             (points d) (points (car ci)) (points (cdr ci))
             (if (zero? p) "< 0.0001" (format "= ~a" (exact->inexact (/ (round (* 10000 p)) 10000)))))
     (values d ci)]))

;; rule-class : Stage Case-jsexpr -> (or/c "stateable" "not" #f)   the class tasks/<slot>/stateable.json
;; gives the rule across records a step tests (PROTOCOL.md, "I again: the guide only"), #f for any
;; other step or a use case with no classes
(define (rule-class s c)
  (define f (build-path tasks-root (hash-ref s 'slot) "stateable.json"))
  (and (equal? (hash-ref c 'kind #f) "across") (file-exists? f)
       (let ([classes (hash-ref (read-json-file f) 'classes (hasheq))])
         (hash-ref (hash-ref classes (string->symbol (format "v~a" (hash-ref s 'version))) (hasheq))
                   (string->symbol (format "~a" (hash-ref c 'tests ""))) #f))))

(define kinds '(("rule" . "a rule of one record") ("across" . "a rule across records") ("query" . "a query") ("life" . "the life of a record")))

(define (report stages)
  (define (of arm) (filter (lambda (s) (equal? (hash-ref s 'arm) (symbol->string arm))) stages))
  (parameterize ([toolkit-arm (cond [(pair? (of 'B)) 'B] [(pair? (of 'O)) 'O] [else 'L])]) (report/arm stages of)))

(define (report/arm stages of)
  (define t (toolkit-arm))
  (define impls (impls-of stages))
  (printf "lineages: ~a ~a, ~a G; sessions ~a; flagged by the audit ~a; arm O's ./serve changed by its developer ~a\n"
          (length (of-arm impls t)) t (length (of-arm impls 'G))
          (length stages) (count (lambda (s) (hash-ref s 'audit #f)) stages) (count (lambda (s) (hash-ref s 'serve-changed #f)) stages))
  (printf "held-out steps a lineage is judged on: ~a\n\n"
          (string-join (for/list ([u (in-list (units impls))]) (format "~a ~a" u (hash-count (impl-outcomes (car (filter (lambda (i) (equal? (impl-unit i) u)) impls)))))) ", "))
  (printf "right over the three stages, each lineage\n")
  (for ([u (in-list (units impls))])
    (printf "  ~a\n" u)
    (for ([a (in-list arms)])
      (define mine (of-arm impls a u))
      (unless (null? mine)
        (printf "    ~a ~a   ~a\n" a (string-join (map (lambda (i) (padded (percent (share-right (list i))) 7)) mine) "")
                (padded (percent (share-right mine)) 7)))))
  (newline)
  (define-values (d ci) (compared "every held-out step" impls))
  (for ([v (in-list versions)])
    (compared (format "  v~a~a" v (if (= v 1) ", the build" ", after a change"))
              (impls-of stages (lambda (s c) (= (hash-ref s 'version) v)))))
  (compared "  steps a change decides" (impls-of stages (lambda (s c) (hash-ref c 'change #f))))
  (for ([k (in-list kinds)])
    (compared (format "  ~a" (cdr k)) (impls-of stages (lambda (s c) (equal? (hash-ref c 'kind) (car k))))))
  (compared "  across, stateable by a guide" (impls-of stages (lambda (s c) (equal? (rule-class s c) "stateable"))))
  (compared "  across, not stateable" (impls-of stages (lambda (s c) (equal? (rule-class s c) "not"))))
  (compared "  what a guide can state" (impls-of stages (lambda (s c) (not (equal? (rule-class s c) "not")))))
  (compared "  steps a plain FHIR store gets right" (impls-of stages (lambda (s c) (hash-ref c 'plain #f))))
  (compared "  steps the service's rules decide" (impls-of stages (lambda (s c) (not (hash-ref c 'plain #f)))))
  (compared "  writes that must be accepted" (impls-of stages (lambda (s c) (equal? (hash-ref (hash-ref c 'expect) 'status #f) "ok"))))
  (compared "  writes that must be refused" (impls-of stages (lambda (s c) (equal? (hash-ref (hash-ref c 'expect) 'status #f) "refused"))))
  (newline)
  (define (whole s) (andmap (lambda (c) (hash-ref c 'right)) (hash-values (hash-ref s 'cases))))
  (define (cost a k) (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) (of a))))
  (define (wrote a k) (mean (map (lambda (s) (hash-ref (hash-ref s 'written (hasheq)) k 0)) (of a))))
  (for ([a (in-list arms)] #:unless (null? (of a)))
    (printf "~a services right on every held-out step ~a of ~a; that did not start for some scenario ~a\n" a
            (count whole (of a)) (length (of a)) (count (lambda (s) (< (hash-ref s 'started) (hash-ref s 'scenarios))) (of a)))
    (printf "~a a session: ~a input and ~a output tokens, ~a turns, ~a s, $~a\n" a
            (thousands (cost a 'input_tokens)) (thousands (cost a 'output_tokens)) (two (cost a 'turns)) (exact-round (cost a 'seconds))
            (two (cost a 'cost_usd)))
    (for ([label (in-list '("the build" "a change"))] [build? (in-list '(#t #f))])
      (define mine (filter (lambda (s) (eq? build? (= (hash-ref s 'version) 1))) (of a)))
      (define (m k) (mean (map (lambda (s) (hash-ref (hash-ref s 'cost (hasheq)) k 0)) mine)))
      (printf "~a   ~a: ~a input and ~a output tokens, ~a turns, ~a s, $~a\n" a label (thousands (m 'input_tokens))
              (thousands (m 'output_tokens)) (two (m 'turns)) (exact-round (m 'seconds)) (two (m 'cost_usd))))
    (printf "~a tool calls the runtime refused: ~a a session (~a sessions with any)\n" a
            (two (mean (map (lambda (s) (hash-ref s 'refused 0)) (of a)))) (count (lambda (s) (positive? (hash-ref s 'refused 0))) (of a)))
    (when (eq? a 'B)
      (define (b k) (mean (map (lambda (s) (hash-ref (hash-ref s 'build (hasheq)) k 0)) (of a))))
      (printf "B   of which the build's agent: ~a sessions, ~a input and ~a output tokens, ~a s, $~a a stage\n"
              (two (b 'sessions)) (thousands (b 'input_tokens)) (thousands (b 'output_tokens)) (exact-round (b 'seconds)) (two (b 'cost_usd))))
    (printf "~a what a stage holds: ~a characters of guide, ~a of code; served by the generated server ~a of ~a\n" a
            (exact-round (wrote a 'guide)) (exact-round (wrote a 'code))
            (count (lambda (s) (hash-ref (hash-ref s 'written (hasheq)) 'generated #f)) (of a)) (length (of a))))
  (unless (or (null? (of t)) (null? (of 'G)))
    (define ratio (cost-ratio impls t 'G 'input_tokens))
    (define ratio-ci (cost-ratio-interval impls t 'G 'input_tokens))
    (printf "input tokens: ~a's are ~a of G's (95% interval ~a to ~a); output tokens ~a; seconds ~a; dollars ~a\n" t (two ratio)
            (two (car ratio-ci)) (two (cdr ratio-ci)) (two (cost-ratio impls t 'G 'output_tokens)) (two (cost-ratio impls t 'G 'seconds))
            (two (cost-ratio impls t 'G 'cost_usd)))
    (printf "verdict      ~a\n"
            (cond [(and (> (car ci) 0) (>= d 0.05)) (format "~a is right more often (the protocol's \"significant value\")" t)]
                  [(and (< (cdr ci) 0) (<= d -0.05)) "G is right more often"]
                  [(and (>= (car ci) -0.03) (<= (cdr ratio-ci) 2/3)) (format "~a is not worse and costs two thirds or less (the protocol's \"significant value\")" t)]
                  [(> (car ci) 0) (format "~a is right more often, by less than the protocol's 5 points" t)]
                  [(< (cdr ci) 0) "G is right more often, by less than 5 points"]
                  [else "no difference shown in being right"]))))

;; misses : (listof Stage) -> void   the held-out steps half an arm's lineages or more get wrong,
;; by use case and requirement, with one answer given
(define (misses stages)
  (for* ([a (in-list arms)] [slot (in-list (remove-duplicates (map (lambda (s) (hash-ref s 'slot)) stages)))] [v (in-list versions)])
    (define mine (filter (lambda (s) (and (equal? (hash-ref s 'arm) (symbol->string a)) (equal? (hash-ref s 'slot) slot) (= (hash-ref s 'version) v))) stages))
    (unless (null? mine)
      (define ids (sort (hash-keys (hash-ref (car mine) 'cases)) symbol<?))
      (define missed
        (for/list ([id (in-list ids)]
                   #:when (>= (* 2 (count (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) id (hasheq 'right #t)) 'right))) mine)) (length mine)))
          id))
      (unless (null? missed)
        (printf "~a ~a v~a: ~a of ~a steps missed by half its lineages or more\n" a slot v (length missed) (length ids))
        (for ([id (in-list missed)])
          (define wrong (filter (lambda (s) (not (hash-ref (hash-ref (hash-ref s 'cases) id) 'right))) mine))
          (define c (hash-ref (hash-ref (car wrong) 'cases) id))
          (printf "  ~a [~a ~a] ~a of ~a; expects ~a; one answered ~a\n" id (hash-ref c 'kind) (hash-ref c 'tests) (length wrong) (length mine)
                  (jsexpr->string (hash-ref c 'expect)) (hash-ref c 'got)))))))

;; ---- command line ---------------------------------------------------------------------------------------
(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (define (option name default) (let ([m (member name args)]) (if (and m (pair? (cdr m))) (cadr m) default)))
  (define (usage) (eprintf "usage: racket ig-driven.rkt author|check|baseline|run|score|report|misses|keep OUT …\n") (exit 2))
  (when (< (length args) 2) (usage))
  (define out (cadr args))
  (define chosen (let ([s (option "--slots" #f)]) (and s (string-split s ","))))
  (case (car args)
    [("author")
     (make-directory* out)
     (void (in-parallel 4 (filter (lambda (a) (member (car a) (or chosen pilot-slots))) areas)
                        (lambda (a) (author! (car a) out (option "--model" "opus")))))]
    [("check")
     (void (in-parallel 4 (if chosen (filter (lambda (s) (member s chosen)) (slots)) (slots))
                        (lambda (s) (check! s out (option "--model" "sonnet")))))]
    [("baseline") (for ([s (in-list (or chosen (slots)))]) (baseline! out s))]
    [("run")
     (define n (string->number (option "--lineages" "3")))
     (define of (map string->symbol (string-split (option "--arms" "L,G") ",")))
     (define model (option "--model" "sonnet"))
     (make-directory* out)
     (define todo (for*/list ([i (in-range 1 (add1 n))] [slot (in-list (or chosen (slots)))] [arm (in-list of)]) (list slot arm i)))
     (parameterize ([current-resume? (and (member "--resume" args) #t)])
       (void (in-parallel (string->number (option "--parallel" "3")) todo
                          (lambda (l) (run-lineage! out (car l) (cadr l) (caddr l) model)))))]
    [("score")
     (define todo (for*/list ([l (in-list (lineages out))] [v (in-list versions)]
                              #:when (file-exists? (build-path (stage-dir out (car l) (cadr l) (caddr l) v) "record.json")))
                    (append l (list v))))
     (void (in-parallel (string->number (option "--parallel" "3")) todo
                        (lambda (s) (score-stage! out (car s) (cadr s) (caddr s) (cadddr s)))))]
    ;; report OUT [MORE…]: the stages of several runs or kept files together (a new arm beside the
    ;; arms of a kept run)
    [("report") (report (append* (map stages (cdr args))))]
    [("misses") (misses (append* (map stages (cdr args))))]
    [("keep") (write-json-file (caddr args) (stages out)) (printf "~a stages kept\n" (length (stages out)))]
    [else (usage)]))

(module+ test
  (require rackunit)
  ;; what is sent: the query's names and values encoded as try.py encodes them
  (check-equal? (target "Patient/p1") "/Patient/p1")
  (check-equal? (target "Observation?code=http://loinc.org|8480-6&date=ge2026-01-01T00:00:00+01:00&_sort=-date")
                "/Observation?code=http%3A%2F%2Floinc.org%7C8480-6&date=ge2026-01-01T00%3A00%3A00%2B01%3A00&_sort=-date")
  (check-equal? (target "Patient?name=Ng Ünal&_summary=count") "/Patient?name=Ng%20%C3%9Cnal&_summary=count")
  ;; what an answer is held to
  (define (bundle total . resources)
    (hasheq 'resourceType "Bundle" 'type "searchset" 'total total
            'entry (for/list ([r (in-list resources)])
                     (hasheq 'resource (let ([m (regexp-match #rx"^(.*)/(.*)$" r)]) (hasheq 'resourceType (cadr m) 'id (caddr m)))))))
  (check-true (meets? (hasheq 'status "ok") 201 #f "Patient/p1"))
  (check-false (meets? (hasheq 'status "ok") 422 #f "Patient/p1"))
  (check-true (meets? (hasheq 'status "refused") 422 #f "Patient/p1"))
  (check-false (meets? (hasheq 'status "refused") 500 #f "Patient/p1"))
  (check-true (meets? (hasheq 'status "absent") 410 #f "Patient/p1"))
  (check-false (meets? (hasheq 'status "absent") 400 #f "Patient/p1"))
  (check-true (meets? (hasheq 'ids '("Observation/b" "Observation/a")) 200 (bundle 2 "Observation/a" "Observation/b") "Observation?patient=p1"))
  (check-false (meets? (hasheq 'ids '("Observation/b" "Observation/a") 'ordered #t) 200 (bundle 2 "Observation/a" "Observation/b") "Observation?patient=p1&_sort=date"))
  (check-true (meets? (hasheq 'ids '("Observation/a" "Observation/b") 'ordered #t) 200 (bundle 2 "Observation/a" "Observation/b") "Observation?_sort=date"))
  (check-false (meets? (hasheq 'ids '("Observation/a")) 200 (bundle 2 "Observation/a" "Observation/b") "Observation"))
  (check-false (meets? (hasheq 'ids '()) 400 (hasheq 'resourceType "OperationOutcome") "Observation?x=1"))
  (check-true (meets? (hasheq 'ids '()) 200 (hasheq 'resourceType "Bundle" 'type "searchset" 'total 0) "Observation?x=1"))
  ;; what _include brought is of another type, and an OperationOutcome entry is no resource found
  (check-true (meets? (hasheq 'ids '("Observation/a") 'included '("Patient/p1")) 200 (bundle 1 "Observation/a" "Patient/p1" "OperationOutcome/x") "Observation?_include=Observation:patient"))
  (check-false (meets? (hasheq 'ids '("Observation/a") 'included '()) 200 (bundle 1 "Observation/a" "Patient/p1") "Observation?_include=Observation:patient"))
  (check-true (meets? (hasheq 'total 3) 200 (bundle 3) "Observation?_summary=count"))
  (check-true (meets? (hasheq 'count 2 'total 5) 200 (bundle 5 "Observation/a" "Observation/b") "Observation?_count=2"))
  (check-true (meets? (hasheq 'values (hasheq 'status "final" 'valueQuantity.value 5 '|name[0].given[1]| "B"))
                      200 (hasheq 'resourceType "Observation" 'status "final" 'valueQuantity (hasheq 'value 5.0)
                                  'name (list (hasheq 'given '("A" "B"))))
                      "Observation/a"))
  (check-false (meets? (hasheq 'values (hasheq 'status "final")) 200 (hasheq 'resourceType "Observation" 'status "amended") "Observation/a"))
  (check-false (meets? (hasheq 'values (hasheq 'note "x")) 200 (hasheq 'resourceType "Observation") "Observation/a"))
  (check-false (meets? (hasheq 'colour "red") 200 #f "Observation/a"))
  ;; the second agent's answer beside the author's
  (check-true (same-expectation? (hasheq 'ids '("A/1" "A/2")) (hasheq 'ids '("A/2" "A/1"))))
  (check-false (same-expectation? (hasheq 'ids '("A/1" "A/2") 'ordered #t) (hasheq 'ids '("A/2" "A/1"))))
  (check-false (same-expectation? (hasheq 'status "ok") "undecided"))
  (check-false (same-expectation? (hasheq 'status "ok") (hasheq 'status "refused")))
  (check-true (same-expectation? (hasheq 'values (hasheq 'x 1)) (hasheq 'values (hasheq 'x 1.0 'y 2))))
  (check-equal? (asks-of (hasheq 'ids '("A/1") 'ordered #t)) (hasheq 'ids #t))
  (check-equal? (asks-of (hasheq 'values (hasheq 'b 1 'a 2))) (hasheq 'values '("a" "b")))
  ;; a step decided otherwise is left out, and so is everything after one that writes
  (let ([steps (list (hasheq 'n 1 'do "PUT") (hasheq 'n 2 'do "GET") (hasheq 'n 3 'do "PUT") (hasheq 'n 4 'do "GET"))])
    (check-equal? (map (lambda (s) (hash-ref s 'n)) (after-dropped steps (lambda (s) (= (hash-ref s 'n) 2)))) '(2))
    (check-equal? (map (lambda (s) (hash-ref s 'n)) (after-dropped steps (lambda (s) (= (hash-ref s 'n) 3)))) '(3 4))
    (check-equal? (after-dropped steps (lambda (s) #f)) '()))
  ;; the prompts: the author is given the contract and the area, the checker no answers
  (check-regexp-match #rx"an outpatient clinic" (author-prompt "waitlist" (cdr (assoc "waitlist" areas))))
  (check-regexp-match #rx"http://example.org/fhir/waitlist/CodeSystem/" (author-prompt "waitlist" "x"))
  (check-false (regexp-match? #rx"raco|Shorthand guide|toolkit" (author-prompt "waitlist" "x")))
  (check-regexp-match #rx"Nobody has told you" (checker-prompt))
  ;; lineages as implementations
  (let* ([case (lambda (right kind) (hasheq 'right right 'kind kind 'tests "R1" 'change #f 'expect (hasheq 'status "ok") 'got ""))]
         [stage (lambda (arm v right) (hasheq 'slot "s" 'arm arm 'lineage 1 'version v 'scenarios 1 'started 1 'written (hasheq)
                                             'cases (hasheq 's01.1 (case right "rule") 's01.2 (case #t "query")) 'cost (hasheq 'input_tokens 10)))]
         [all (list (stage "L" 1 #t) (stage "L" 2 #t) (stage "G" 1 #f) (stage "G" 2 #t))])
    (check-equal? (length (impls-of all)) 2)
    (check-equal? (difference (impls-of all) 'L 'G) 1/4)
    (check-equal? (difference (impls-of all (lambda (s c) (equal? (hash-ref c 'kind) "rule"))) 'L 'G) 1/2)))
