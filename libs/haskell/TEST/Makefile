# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE HASKELL PORT'S PAGES. The parser is this repository's
# ('../Hwucon.hs'); hwut's runner comes from the installed hwut, written into
# 'build/support/haskell' ('adm/support.sh haskell').
GHC      ?= ghc
GHCFLAGS ?= -O0 -v0
ROOT      = ../../..
HWUCON    = ..
SUPPORT   = $(ROOT)/build/support/haskell/haskell
GHC_ALL   = $(GHCFLAGS) -dynamic -package-env - -i$(HWUCON) -i$(SUPPORT)

%.exe: %.hs $(HWUCON)/Hwucon.hs $(SUPPORT)/Hwut/Runner.hs
	$(GHC) $(GHC_ALL) -outputdir build-$* -o $@ $<

$(SUPPORT)/Hwut/Runner.hs:
	sh $(ROOT)/adm/support.sh haskell

clean:
	rm -rf *.exe build-*

.PHONY: clean
