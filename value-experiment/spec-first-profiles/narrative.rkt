#lang racket/base

;;; narrative.rkt — the words a guide publishes for a profile, taken from its page by a rule
;;; (value-experiment/PROTOCOL.md, S2).
;;;
;;;   racket narrative.rkt extract PAGES_DIR    PAGES_DIR/<profile>.html -> narrative/<profile>.md
;;;
;;; THE RULE. A profile's page in an implementation guide (the IG Publisher's layout) is its title,
;;; an introduction in words, and then the "Formal Views of Profile Content": the definition
;;; rendered as tables. The narrative is the page's text from its title (`<h2 id="root">`) to where
;;; the formal views begin (`<h3 id="profile">`), with the tags removed: a heading as a `#` line,
;;; a list item as a `- ` line, a table's cells between ` | `, everything else its text.

(require racket/file racket/list racket/string racket/runtime-path)

(provide narrative-of page-narrative narrative-file)

(define-runtime-path narrative-dir "narrative")

;; narrative-file : Profile -> path   the committed text for a profile (its id)
(define (narrative-file p) (build-path narrative-dir (string-append p ".md")))

;; narrative-of : Profile -> string
(define (narrative-of p) (file->string (narrative-file p)))

;; entities : the named character references the pages use
(define entities
  (hash "amp" "&" "lt" "<" "gt" ">" "quot" "\"" "apos" "'" "nbsp" " " "sect" "§" "ndash" "–" "mdash" "—"
        "lsquo" "‘" "rsquo" "’" "ldquo" "“" "rdquo" "”" "hellip" "…" "copy" "©" "reg" "®"))

;; unescaped : string -> string   character references as their characters
(define (unescaped s)
  (regexp-replace* #px"&(#[0-9]+|#x[0-9a-fA-F]+|[a-zA-Z]+);" s
                   (lambda (all name)
                     (cond [(regexp-match? #rx"^#x" name) (string (integer->char (string->number (substring name 2) 16)))]
                           [(regexp-match? #rx"^#" name) (string (integer->char (string->number (substring name 1))))]
                           [else (hash-ref entities name all)]))))

;; tag-text : string -> string   what a tag becomes in the text
(define (tag-text tag)
  (define name (let ([m (regexp-match #px"^</?([a-zA-Z0-9]+)" tag)]) (and m (string-downcase (cadr m)))))
  (define closing? (regexp-match? #rx"^</" tag))
  (cond [(not name) ""]
        [closing? ""]
        [(member name '("h2" "h3" "h4")) (string-append "\n\n" (make-string (string->number (substring name 1)) #\#) " ")]
        [(equal? name "li") "\n- "]
        [(member name '("p" "div" "table" "ul" "ol")) "\n\n"]
        [(member name '("tr" "br")) "\n"]
        [(member name '("td" "th")) " | "]
        [else ""]))

;; page-narrative : string -> string   the rule above, of a page's HTML
(define (page-narrative html)
  (define from (car (or (regexp-match-positions #rx"<h2 id=\"root\">" html) (error 'narrative "the page has no title"))))
  (define to (car (or (regexp-match-positions #rx"<h3 id=\"profile\">" html) (error 'narrative "the page has no formal views"))))
  (define part (substring html (car from) (car to)))
  (define no-code
    (regexp-replace* #px"(?is:<(script|style)[^>]*>.*?</\\1>)" (regexp-replace* #px"(?s:<!--.*?-->)" part "") ""))
  ;; text and tags in turn: the text's white space made one space, a tag its mark
  (define pieces
    (let loop ([s no-code] [acc '()])
      (define m (regexp-match-positions #rx"<[^>]*>" s))
      (cond [(not m) (reverse (cons (regexp-replace* #px"\\s+" s " ") acc))]
            [else (loop (substring s (cdar m))
                        (list* (tag-text (substring s (caar m) (cdar m)))
                               (regexp-replace* #px"\\s+" (substring s 0 (caar m)) " ")
                               acc))])))
  (define text (unescaped (string-append* pieces)))
  (string-append
   (string-trim (regexp-replace* #px"\n{3,}" (regexp-replace* #px"[ \t]+\n" text "\n") "\n\n"))
   "\n"))

(module+ main
  (define args (vector->list (current-command-line-arguments)))
  (unless (and (= 2 (length args)) (equal? (car args) "extract"))
    (eprintf "usage: racket narrative.rkt extract PAGES_DIR\n") (exit 2))
  (for ([f (in-list (sort (directory-list (cadr args)) path<?))] #:when (regexp-match? #rx"[.]html$" (path->string f)))
    (define p (regexp-replace #rx"[.]html$" (path->string f) ""))
    (define text (page-narrative (file->string (build-path (cadr args) f))))
    (display-to-file text (narrative-file p) #:exists 'truncate)
    (printf "~a: ~a characters\n" p (string-length text))))

(module+ test
  (require rackunit)
  (define page
    (string-append
     "<html><h1>x</h1><h2 id=\"root\">Resource Profile: A  Profile</h2><p>It <b>must</b>\n have:</p>"
     "<ul><li>a name &amp; an id</li><li>a code&nbsp;(&#167;)</li></ul><script>var x = '<p>';</script>"
     "<table><tr><td>a</td><td>b</td></tr></table><!-- a > b --><h3 id=\"guide\">Guidance</h3><p>None.</p>"
     "<h3 id=\"profile\">Formal Views of Profile Content</h3><p>tables</p></html>"))
  (check-equal? (page-narrative page)
                "## Resource Profile: A Profile\n\nIt must have:\n\n- a name & an id\n- a code (§)\n\n | a | b\n\n### Guidance\n\nNone.\n")
  (check-exn #rx"no formal views" (lambda () (page-narrative "<h2 id=\"root\">x</h2>")))
  ;; the six committed texts are there, each begins at its title and holds none of the formal views
  (for ([f (in-list (directory-list narrative-dir))] #:when (regexp-match? #rx"[.]md$" (path->string f)))
    (define text (file->string (build-path narrative-dir f)))
    (check-regexp-match #rx"^## Resource Profile: US Core " text)
    (check-false (regexp-match? #rx"Formal Views of Profile Content\n" text))
    (check-regexp-match #rx"Mandatory and Must Support Data Elements" text)))
