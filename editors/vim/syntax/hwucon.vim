" SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
" ____________________________________________________________________________
"
" PURPOSE: Vim and Neovim colour a HWUCON text. Written off
"          'hwucon/grammar.txt'; where the two differ, the grammar holds.
"
" INSTALL: copy 'syntax/' and 'ftdetect/' into '~/.vim' (Neovim:
"          '~/.config/nvim'), or add this directory to 'runtimepath'.
"          In any file: ':set filetype=hwucon'.
" ____________________________________________________________________________
if exists("b:current_syntax")
    finish
endif
let s:cpo_save = &cpo
set cpo&vim

syn case match
syn sync fromstart
setlocal commentstring=#\ %s

" What may stand in a bare key (grammar section 2).
let s:kc = '[^ \t$"{}\[\]:=,+#`^?!@*&\\>]'

" -- bare values ----------------------------------------------------------------
" A bare run that is none of these is a fault by the grammar. It is left
" uncoloured: a variant's name and a table's column are bare too, and a
" false alarm costs more than a missed one.
syn match   hwuconNumber    "\%([-+]\s*\)\=\<\d\%(_\=\d\)*\>"
syn match   hwuconFloat     "\%([-+]\s*\)\=\<\d\%(_\=\d\)*\.\%(\d\%(_\=\d\)*\)\=\%([eE][-+]\=\d\%(_\=\d\)*\)\=\%(\w\)\@!"
syn match   hwuconFloat     "\%([-+]\s*\)\=\<\d\%(_\=\d\)*[eE][-+]\=\d\%(_\=\d\)*\>"
syn match   hwuconFloat     "\%([-+]\s*\)\=\.\d\%(_\=\d\)*\%([eE][-+]\=\d\%(_\=\d\)*\)\=\>"
syn match   hwuconNumber    "\%([-+]\s*\)\=\<0[xX]\x\%(_\=\x\)*\>"
syn match   hwuconNumber    "\%([-+]\s*\)\=\<0[bB][01]\%(_\=[01]\)*\>"
syn match   hwuconNumber    "\%([-+]\s*\)\=\<0[oO]\o\%(_\=\o\)*\>"
syn match   hwuconNumber    "\%([-+]\s*\)\=\<0[rR][MDCLXVI]\+\>"
syn keyword hwuconBoolean   true false
syn keyword hwuconNull      null

" -- comments -----------------------------------------------------------------
syn match   hwuconComment   "#.*$"   contains=@Spell
syn match   hwuconComment   "//.*$"  contains=@Spell

" -- keys: a bare key, a path, a key in quotes --------------------------------
exe 'syn match hwuconKey "' . s:kc . '\+\%([ \t]\+' . s:kc . '\+\)*\ze[ \t]*[:{\[]" contains=hwuconKeyDot'
syn match   hwuconKeyDot    "\." contained
syn match   hwuconKey       +"\%([^"\\]\|\\.\)\+"\ze[ \t]*[:{\[]+
syn match   hwuconKeyword   "\<given\>\ze\%(\.\|[ \t]*[:{]\)"
syn match   hwuconKeyword   "\<variants\>\ze[ \t]*[:\[]"

" -- variants -----------------------------------------------------------------
syn match   hwuconVariant   "@[A-Z0-9_]\+\%(\.[A-Z0-9_]\+\)*"

" -- strings, texts, templates ------------------------------------------------
syn match   hwuconEscape    +\\[nt"\\]+ contained
syn match   hwuconBadEscape +\\[^nt"\\]+ contained
syn region  hwuconString    start=+"+ skip=+\\.+ end=+"+ end=+$+ oneline contains=hwuconEscape,hwuconBadEscape,@Spell
syn region  hwuconText      start=+"""+ end=+"""+ contains=@Spell
syn region  hwuconField     matchgroup=hwuconFieldBrace start="{" end="}" contained oneline
syn match   hwuconBraces    "{{\|}}" contained
syn region  hwuconTemplate  matchgroup=hwuconSigil start=+\$"+ skip=+\\.+ matchgroup=hwuconString end=+"+ end=+$+ oneline contains=hwuconEscape,hwuconBadEscape,hwuconBraces,hwuconField
syn region  hwuconTextTemplate matchgroup=hwuconSigil start=+\$"""+ matchgroup=hwuconText end=+"""+ contains=hwuconBraces,hwuconField

" -- expression and list relation ---------------------------------------------
syn region  hwuconExpression matchgroup=hwuconSigil start="!{" end="}" contains=hwuconField,hwuconExprOp,hwuconExprInt,hwuconExprParen
syn match   hwuconExprOp    "[-+*()]" contained
syn match   hwuconExprInt   "\<[0-9][0-9A-Za-z_]*\>" contained
syn region  hwuconRelation  matchgroup=hwuconSigil start="\~\[" matchgroup=hwuconDelimiter end="\]" contains=hwuconField,hwuconString,hwuconText,hwuconTemplate,hwuconList,hwuconComment,hwuconNumber,hwuconFloat,hwuconBoolean,hwuconNull

" -- what the language refuses by name ----------------------------------------
syn match   hwuconError     "+\=="
syn match   hwuconError     "\${"
syn match   hwuconError     +!"+
syn match   hwuconError     "\<\%(yes\|no\|nil\|none\|nihil\)\>\ze[ \t]*\%([,}\]#]\|//\|$\)"
syn match   hwuconError     "^\s*\zsinclude\>\ze\s\+[^:{\[ \t]"

hi def link hwuconComment       Comment
hi def link hwuconKey           Identifier
hi def link hwuconKeyDot        Delimiter
hi def link hwuconKeyword       Keyword
hi def link hwuconVariant       PreProc
hi def link hwuconString        String
hi def link hwuconText          String
hi def link hwuconTemplate      String
hi def link hwuconTextTemplate  String
hi def link hwuconEscape        SpecialChar
hi def link hwuconBadEscape     Error
hi def link hwuconBraces        SpecialChar
hi def link hwuconField         Identifier
hi def link hwuconFieldBrace    Special
hi def link hwuconSigil         Special
hi def link hwuconDelimiter     Delimiter
hi def link hwuconExprOp        Operator
hi def link hwuconExprInt       Number
hi def link hwuconNumber        Number
hi def link hwuconFloat         Float
hi def link hwuconBoolean       Boolean
hi def link hwuconNull          Constant
hi def link hwuconError         Error

let b:current_syntax = "hwucon"
let &cpo = s:cpo_save
unlet s:cpo_save
