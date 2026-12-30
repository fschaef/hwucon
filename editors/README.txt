==============================================================================
HWUCON -- COLOURS IN AN EDITOR
==============================================================================

Four descriptions of HWUCON's syntax, one per family of tools. Each is
written off '../hwucon/grammar.txt'; where one and the grammar differ, the grammar
holds. None of them reads a text the way the parser does: they colour, they
do not judge.

    vim/        Vim, Neovim
    emacs/      Emacs
    vscode/     VS Code and what is built on it (VSCodium, Cursor ...); its
                grammar file is a TextMate grammar, which Sublime Text and
                the JetBrains IDEs read too
    pygments/   Pygments -- Sphinx, MyST, Jupyter, 'pygmentize'
    sample.hwucon   every form once, and below 'FAULTS' eight lines the
                    language refuses: the text to look at a highlighter with


1  WHAT IS COLOURED
______________________________________________________________________________

    a comment               '#' and '//' to the line's end
    a key                   bare, a path, in quotes
    'given', 'variants'     where they are the language's words
    a variant               '@OS', '@OS.WINDOWS'
    a string, a text        with the four escapes of a string
    a template              the '$', and each '{name}' in it
    an expression           '!{', its operators, integers and '{name}'
    a list relation         '~[' and each '{name}' in it
    true, false, null
    a number                decimal, float, 0x, 0b, 0o, 0r, with '_' and sign

MARKED AS WRONG, because the language refuses them by name: '=' and '+='
as a binder, '${', the former '!"..."', and 'yes', 'no', 'nil', 'none',
'nihil' as a value. An escape a string does not have ('\q') is marked by
all but Emacs.

NOT MARKED: a bare word that is no value ('on: maybe'). A variant's name
and a table's column are bare words too, and a false alarm costs more than
a missed one. hwut says it when it reads the text.


2  WHICH FILES
______________________________________________________________________________

By name: '*.hwucon', 'hwut.conf', '.hwut.conf', 'hwut-*.conf', and every
'*.conf' in a directory 'HWUT_ROOT'. '.conf' alone is not claimed: most
files of that name are something else. Any other file by hand:

    Vim        :set filetype=hwucon
    Emacs      M-x hwucon-mode
    VS Code    'Change Language Mode' -> HWUCON

THE '@hwut { }' HEADER OF A TEST is not coloured: it stands inside the
comments of another language, each line behind that language's marker.


3  INSTALL
______________________________________________________________________________

Vim        cp -r vim/syntax vim/ftdetect ~/.vim/
Neovim     cp -r vim/syntax vim/ftdetect ~/.config/nvim/
Emacs      put 'emacs/hwucon-mode.el' on 'load-path';
           (require 'hwucon-mode)
VS Code    cp -r vscode ~/.vscode/extensions/hwut.hwucon-0.1.0
           and restart. (VSCodium: '~/.vscode-oss/extensions'.)
Sublime    copy 'vscode/syntaxes/hwucon.tmLanguage.json' into 'Packages/User'
JetBrains  Settings -> Editor -> TextMate Bundles -> '+' -> the directory
           'vscode'
Pygments   pygmentize -x -l pygments/hwucon_lexer.py:HwuconLexer <file>
Sphinx     in 'conf.py', with 'pygments/' on 'sys.path':
               from hwucon_lexer import HwuconLexer
               def setup(app): app.add_lexer("hwucon", HwuconLexer)


4  HOW THEY WERE MEASURED (2026-12-29)
______________________________________________________________________________

Each with the tool itself -- Vim 9, Emacs, VS Code's own tokenizer
('vscode-textmate' with Oniguruma), Pygments 2.21 -- and its colours read
back as text:

    'sample.hwucon'   above 'FAULTS' no mark of a fault in any of the four;
                      below it each of the eight lines is marked (Emacs:
                      seven, see section 1). The reference parser agrees:
                      no fault above, one in each line below.
    hwut's own tree   130 HWUCON files: no mark of a fault in any of the
                      four.

Sublime and JetBrains were not run: they are named because they read the
same grammar file.

A CHANGE OF THE GRAMMAR IS A CHANGE HERE, in four places. Nothing in this
repository's census holds them: the tools are no part of its toolbox.
