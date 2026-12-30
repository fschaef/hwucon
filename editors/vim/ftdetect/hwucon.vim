" SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
" HWUCON by the name of the file: '*.hwucon', and what hwut reads.
autocmd BufNewFile,BufRead *.hwucon                      setfiletype hwucon
autocmd BufNewFile,BufRead hwut.conf,.hwut.conf          setfiletype hwucon
autocmd BufNewFile,BufRead hwut-root.conf,hwut-*.conf    setfiletype hwucon
autocmd BufNewFile,BufRead */HWUT_ROOT/*.conf            setfiletype hwucon
