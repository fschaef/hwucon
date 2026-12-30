# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE GO PORT'S PAGES. The parser is this module's package
# 'hwucon'; hwut's runner is the module of the installed hwut, which
# '../go.mod' finds in 'build/support/go' ('adm/support.sh go'). Nothing is
# fetched: the toolchain is the local one.
GO ?= go
export GOTOOLCHAIN = local
export GOFLAGS     = -mod=mod
ROOT     = ../../..
SUPPORT  = $(ROOT)/build/support/go/go

# A BUILD CACHE THAT CAN BE WRITTEN: where the home directory cannot (the
# development container), it stands here.
ifeq ($(GOCACHE),)
ifneq ($(shell test -w "$$HOME" && echo writable),writable)
export GOCACHE = $(CURDIR)/.gocache
endif
endif

%.exe: %.go $(SUPPORT)/go.mod FORCE
	$(GO) build -o $@ $<

$(SUPPORT)/go.mod:
	sh $(ROOT)/adm/support.sh go

clean:
	rm -f *.exe
	rm -rf .gocache

FORCE:

.PHONY: clean FORCE
