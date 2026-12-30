;;; hwucon-mode.el --- Major mode for HWUCON, the configuration language of hwut  -*- lexical-binding: t; -*-

;; SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
;; Version: 0.1.0
;; Package-Requires: ((emacs "25.1"))
;; Keywords: languages

;;; Commentary:

;; Emacs colours a HWUCON text.  Written off 'hwucon/grammar.txt'; where
;; the two differ, the grammar holds.
;;
;; INSTALL: put this file on `load-path' and (require 'hwucon-mode).
;; Files named '*.hwucon', 'hwut.conf', '.hwut.conf', 'hwut-*.conf' and
;; any '*.conf' in a directory 'HWUT_ROOT' open in it; elsewhere
;; M-x hwucon-mode.

;;; Code:

(defconst hwucon--key-char "[^] \t\n$\"{}:=,+#`^?!@*&\\\\>[]"
  "One character a bare key may hold (grammar section 2).")

(defvar hwucon-mode-syntax-table
  (let ((table (make-syntax-table)))
    (modify-syntax-entry ?#  "<"    table)
    (modify-syntax-entry ?/  ". 12" table)
    (modify-syntax-entry ?\n ">"    table)
    (modify-syntax-entry ?\" "\""   table)
    (modify-syntax-entry ?\\ "\\"   table)
    (modify-syntax-entry ?_  "w"    table)
    (modify-syntax-entry ?.  "."    table)
    (modify-syntax-entry ?-  "."    table)
    (modify-syntax-entry ?@  "_"    table)
    (modify-syntax-entry ?$  "'"    table)
    (modify-syntax-entry ?{  "(}"   table)
    (modify-syntax-entry ?}  "){"   table)
    (modify-syntax-entry ?\[ "(]"   table)
    (modify-syntax-entry ?\] ")["   table)
    table)
  "Syntax table of `hwucon-mode': '#' and '//' open a comment.")

(defun hwucon--syntax-propertize (start end)
  "Mark between START and END each text of several lines as one string.
A text stands between three double quotes and knows no escape."
  (goto-char start)
  (let ((inside (nth 3 (syntax-ppss))))
    (when (eq inside t)
      (when (search-forward "\"\"\"" end 'move)
        (put-text-property (1- (point)) (point) 'syntax-table (string-to-syntax "|"))))
    (while (re-search-forward "\"\"\"" end t)
      (let ((open (match-beginning 0)))
        (unless (save-excursion (nth 8 (syntax-ppss open)))
          (put-text-property open (1+ open) 'syntax-table (string-to-syntax "|"))
          (put-text-property (1+ open) (+ open 3) 'syntax-table (string-to-syntax "."))
          (when (search-forward "\"\"\"" end 'move)
            (put-text-property (- (point) 3) (- (point) 1) 'syntax-table (string-to-syntax "."))
            (put-text-property (1- (point)) (point) 'syntax-table (string-to-syntax "|"))))))))

(defun hwucon--in-code-p (position)
  "RETURN: non-nil where POSITION stands in no string and no comment."
  (not (nth 8 (save-excursion (syntax-ppss position)))))

(defun hwucon--match-code (regexp limit)
  "RETURN: non-nil after a match of REGEXP before LIMIT outside strings
and comments; the match data is that match's.  nil, where none is left."
  (let (found)
    (while (and (not found) (re-search-forward regexp limit t))
      (when (hwucon--in-code-p (match-beginning 0)) (setq found t)))
    found))

(defun hwucon--in-relation-p (position)
  "RETURN: non-nil where POSITION stands inside an expression '!{ }' or a
list relation '~[ ]', where no key is stated."
  (let ((found nil))
    (dolist (open (nth 9 (save-excursion (syntax-ppss position))) found)
      (when (memq (char-before open) '(?! ?~)) (setq found t)))))

(defun hwucon--match-key (limit)
  "RETURN: non-nil after a bare key before LIMIT; group 1 is the key.
nil, where none is left."
  (let (found)
    (while (and (not found)
                (hwucon--match-code
                 (concat "\\(" hwucon--key-char "+\\(?:[ \t]+" hwucon--key-char "+\\)*\\)[ \t]*[:{[]")
                 limit))
      (if (or (save-match-data (hwucon--in-relation-p (match-beginning 1)))
              (equal (match-string 1) "~"))
          (goto-char (match-end 1))
        (setq found t)))
    found))

(defun hwucon--match-field (limit)
  "RETURN: non-nil after a '{name}' before LIMIT inside a template, an
expression or a list relation; group 1 is the name.  nil, where none is left."
  (let (found)
    (while (and (not found) (re-search-forward "{\\([^{}\n]+\\)}" limit t))
      (let* ((open (match-beginning 0))
             (state (save-excursion (syntax-ppss open)))
             (string-start (and (nth 3 state) (nth 8 state))))
        (when (save-match-data
                (or (and string-start (eq (char-before string-start) ?$)
                         (not (eq (char-before open) ?{)))
                    (and (not (nth 8 state)) (hwucon--in-relation-p open))))
          (setq found t))))
    found))

(defconst hwucon--number
  (concat "\\(?:[-+][ \t]*\\)?\\(?:\\_<\\(?:"
          "0[xX][0-9a-fA-F]\\(?:_?[0-9a-fA-F]\\)*"
          "\\|0[bB][01]\\(?:_?[01]\\)*"
          "\\|0[oO][0-7]\\(?:_?[0-7]\\)*"
          "\\|0[rR][MDCLXVI]+"
          "\\|[0-9]\\(?:_?[0-9]\\)*\\(?:\\.\\(?:[0-9]\\(?:_?[0-9]\\)*\\)?\\)?\\(?:[eE][-+]?[0-9]\\(?:_?[0-9]\\)*\\)?"
          "\\)\\|\\.[0-9]\\(?:_?[0-9]\\)*\\(?:[eE][-+]?[0-9]\\(?:_?[0-9]\\)*\\)?"
          "\\)\\_>")
  "A number by grammar section 5, its sign included.")

(defvar hwucon-font-lock-keywords
  `(;; what the language refuses by name
    ((lambda (limit) (hwucon--match-code "\\+?=" limit)) 0 font-lock-warning-face)
    ((lambda (limit) (hwucon--match-code "\\${" limit)) 0 font-lock-warning-face)
    ((lambda (limit) (hwucon--match-code "!\\(?:\"\\)" limit)) 0 font-lock-warning-face t)
    ((lambda (limit) (hwucon--match-code
                      "\\_<\\(?:yes\\|no\\|nil\\|none\\|nihil\\)\\_>[ \t]*\\(?:[],}#]\\|//\\|$\\)" limit))
     0 font-lock-warning-face)
    ;; a variant: @OS.WINDOWS
    ((lambda (limit) (hwucon--match-code "@[A-Z0-9_]+\\(?:\\.[A-Z0-9_]+\\)*" limit))
     0 font-lock-preprocessor-face)
    ;; a key in quotes, a bare key
    ("\\(\"\\(?:[^\"\\\\\n]\\|\\\\.\\)+\"\\)[ \t]*[:{[]" 1 font-lock-variable-name-face t)
    (hwucon--match-key 1 font-lock-variable-name-face)
    ;; 'given', 'variants'
    ((lambda (limit)
       (let (found)
         (while (and (not found) (hwucon--match-code "\\_<given\\_>" limit))
           (setq found (looking-at-p "\\.\\|[ \t]*[:{]")))
         found))
     0 font-lock-keyword-face t)
    ((lambda (limit) (hwucon--match-code "\\_<\\(variants\\)[ \t]*[:[]" limit))
     1 font-lock-keyword-face t)
    ;; the sigils: $"  !{  ~[
    ("\\(\\$\\)\"" 1 font-lock-builtin-face t)
    ((lambda (limit) (hwucon--match-code "!{\\|~\\[" limit)) 0 font-lock-builtin-face)
    ;; a field: {name}
    (hwucon--match-field 1 font-lock-variable-name-face t)
    ;; an escape in a string
    ("\\\\[nt\"\\\\]" 0 font-lock-constant-face prepend)
    ;; true, false, null, numbers
    ((lambda (limit) (hwucon--match-code "\\_<\\(?:true\\|false\\|null\\)\\_>" limit))
     0 font-lock-constant-face)
    ((lambda (limit) (hwucon--match-code ,hwucon--number limit)) 0 font-lock-constant-face))
  "What `hwucon-mode' colours beyond strings and comments.")

;;;###autoload
(define-derived-mode hwucon-mode prog-mode "HWUCON"
  "Major mode for HWUCON, the configuration language of hwut."
  :syntax-table hwucon-mode-syntax-table
  (setq-local comment-start "# ")
  (setq-local comment-start-skip "\\(?:#+\\|//+\\)[ \t]*")
  (setq-local comment-end "")
  (setq-local indent-tabs-mode nil)
  (setq-local syntax-propertize-function #'hwucon--syntax-propertize)
  (setq-local font-lock-multiline t)
  (setq-local font-lock-defaults '(hwucon-font-lock-keywords nil nil nil nil)))

;;;###autoload
(dolist (pattern '("\\.hwucon\\'" "/\\.?hwut\\.conf\\'" "/hwut-[^/]*\\.conf\\'"
                   "/HWUT_ROOT/[^/]*\\.conf\\'"))
  (add-to-list 'auto-mode-alist (cons pattern 'hwucon-mode)))

(provide 'hwucon-mode)

;;; hwucon-mode.el ends here
