"""SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: Pygments colours a HWUCON text -- and with it Sphinx, MyST, Jupyter
         and every tool that asks Pygments. Written off 'hwucon/grammar.txt';
         where the two differ, the grammar holds.

    pygmentize -x -l hwucon_lexer.py:HwuconLexer sample.hwucon

In Sphinx' 'conf.py':

    from hwucon_lexer import HwuconLexer
    def setup(app): app.add_lexer("hwucon", HwuconLexer)

and a block is opened by '```hwucon' (MyST) or '.. code-block:: hwucon'.
______________________________________________________________________________
"""
from pygments.lexer import RegexLexer, bygroups, include
from pygments.token import (Comment, Error, Keyword, Name, Number, Operator,
                            Punctuation, String, Text, Whitespace)

__all__ = ["HwuconLexer"]

KEY_CHAR = r"""[^\s$"{}\[\]:=,+#`^?!@*&\\>]"""
KEY      = KEY_CHAR + r"+(?:[ \t]+" + KEY_CHAR + r"+)*"
SIGN     = r"(?:[-+][ \t]*)?"
DIGITS   = r"[0-9](?:_?[0-9])*"
EXPONENT = r"(?:[eE][-+]?" + DIGITS + r")"
END      = r"(?![\w.])"


class HwuconLexer(RegexLexer):
    """The lexer of HWUCON, the configuration language of hwut."""
    name      = "HWUCON"
    aliases   = ["hwucon"]
    filenames = ["*.hwucon", "hwut.conf", ".hwut.conf", "hwut-*.conf"]
    url       = "https://github.com/fschaef/hwucon"

    tokens = {
        "root": [
            (r"\s+", Whitespace),
            (r"#.*$", Comment.Single),
            (r"//.*$", Comment.Single),
            # what the language refuses by name
            (r"\+?=", Error),
            (r"\$\{", Error),
            (r'!(?=")', Error),
            (r"\b(?:yes|no|nil|none|nihil)\b(?=[ \t]*(?:[,}\]#]|//|$))", Error),
            # 'given', 'variants', a variant
            (r"\bgiven\b(?=\.|[ \t]*[:{])", Keyword),
            (r"\bvariants\b(?=[ \t]*[:\[])", Keyword),
            (r"@[A-Z0-9_]+(?:\.[A-Z0-9_]+)*", Name.Decorator),
            # values that open with a sigil
            (r'(\$)(""")', bygroups(Operator, String.Doc), "text-template"),
            (r'(\$)(")', bygroups(Operator, String.Double), "template"),
            (r"!\{", Operator, "expression"),
            (r"~\[", Operator, "relation"),
            # keys: in quotes, bare
            (r'"(?:[^"\\\n]|\\.)+"(?=[ \t]*[:{\[])', Name.Tag),
            (KEY + r"(?=[ \t]*[:{\[])", Name.Tag),
            include("value"),
            (r"[:,]", Punctuation),
            (r"[{}\[\]]", Punctuation),
            (r"[^\s{}\[\]=,:\"#]+", Text),
        ],
        "value": [
            (r'"""', String.Doc, "text"),
            (r'"', String.Double, "string"),
            (r"\b(?:true|false|null)\b", Keyword.Constant),
            (SIGN + r"\b0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*\b", Number.Hex),
            (SIGN + r"\b0[bB][01](?:_?[01])*\b", Number.Bin),
            (SIGN + r"\b0[oO][0-7](?:_?[0-7])*\b", Number.Oct),
            (SIGN + r"\b0[rR][MDCLXVI]+\b", Number.Integer),
            (SIGN + r"(?:\b" + DIGITS + r"\.(?:" + DIGITS + r")?" + EXPONENT + r"?"
                  + r"|\b" + DIGITS + EXPONENT
                  + r"|(?<![\w.])\." + DIGITS + EXPONENT + r"?)" + END, Number.Float),
            (SIGN + r"\b" + DIGITS + r"\b" + END, Number.Integer),
        ],
        "string": [
            (r'\\[nt"\\]', String.Escape),
            (r"\\.", Error),
            (r'"', String.Double, "#pop"),
            (r"\n", Whitespace, "#pop"),
            (r'[^"\\\n]+', String.Double),
        ],
        "text": [
            (r'"""', String.Doc, "#pop"),
            (r'(?:[^"]|"(?!""))+', String.Doc),
        ],
        "field": [
            (r"\}", String.Interpol, "#pop"),
            (r'"(?:[^"\\\n]|\\.)*"', Name.Variable),
            (r"[^}\"\n]+", Name.Variable),
            (r"\n", Whitespace, "#pop"),
        ],
        "template": [
            (r"\{\{|\}\}", String.Escape),
            (r"\{", String.Interpol, "field"),
            (r'\\[nt"\\]', String.Escape),
            (r"\\.", Error),
            (r'"', String.Double, "#pop"),
            (r"\n", Whitespace, "#pop"),
            (r'[^"\\{}\n]+', String.Double),
            (r"\}", String.Double),
        ],
        "text-template": [
            (r"\{\{|\}\}", String.Escape),
            (r"\{", String.Interpol, "field"),
            (r'"""', String.Doc, "#pop"),
            (r'(?:[^"{}]|"(?!""))+', String.Doc),
            (r"\}", String.Doc),
        ],
        "expression": [
            (r"\s+", Whitespace),
            (r"\{", String.Interpol, "field"),
            (r"\}", Operator, "#pop"),
            (r"[-+*]", Operator),
            (r"[()]", Punctuation),
            (r"\b[0-9][0-9A-Za-z_]*\b", Number.Integer),
            (r".", Error),
        ],
        "relation": [
            (r"\s+", Whitespace),
            (r"#.*$", Comment.Single),
            (r"//.*$", Comment.Single),
            (r"\{", String.Interpol, "field"),
            (r"\]", Punctuation, "#pop"),
            (r"\[", Punctuation, "#push"),
            (r"~\[", Operator, "#push"),
            (r'(\$)(""")', bygroups(Operator, String.Doc), "text-template"),
            (r'(\$)(")', bygroups(Operator, String.Double), "template"),
            (r"!\{", Operator, "expression"),
            include("value"),
            (r",", Punctuation),
            (r"[^\s\[\],\"#{}]+", Text),
        ],
    }
