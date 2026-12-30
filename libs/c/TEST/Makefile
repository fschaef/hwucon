# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE C PORT'S PAGES. One rule: a page is compiled whole, with
# the parser of this repository ('..') and with hwut's runner, which the
# installed hwut wrote into 'build/support/c/c' ('adm/support.sh c').
CC     ?= cc
CFLAGS ?= -std=c99 -O1 -Wall -Wextra -Wno-unused-parameter
ROOT    = ../../..
HWUCON  = ..
SUPPORT = $(ROOT)/build/support/c/c
LIBRARY = $(SUPPORT)/hwut_runner.c $(SUPPORT)/hwut_pytext.c $(SUPPORT)/deterministic_random.c
HEADER  = $(wildcard $(HWUCON)/*.h)

test-%.exe: test-%.c $(HWUCON)/hwucon.c $(HEADER) $(SUPPORT)/hwut_runner.c
	$(CC) $(CFLAGS) -I$(HWUCON) -I$(SUPPORT) -o $@ $< $(HWUCON)/hwucon.c $(LIBRARY) -lm

$(SUPPORT)/hwut_runner.c:
	sh $(ROOT)/adm/support.sh c

clean:
	rm -f *.exe

.PHONY: clean
