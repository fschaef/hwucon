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

#  ONE PROGRAM, THE PARSER IN IT ONCE PER SET OF SWITCHES ('hwucon.h', A READER
#  TO MEASURE): 'tailored.c' is compiled per build, and of each but one name
#  stays visible. A warning in any of them is an error.
FLAGS_variants    = -DHWUCON_WITHOUT_VARIANTS
FLAGS_tables      = -DHWUCON_WITHOUT_TABLES
FLAGS_strings     = -DHWUCON_WITHOUT_STRINGS
FLAGS_templates   = -DHWUCON_WITHOUT_TEMPLATES
FLAGS_expressions = -DHWUCON_WITHOUT_EXPRESSIONS
FLAGS_joins       = -DHWUCON_WITHOUT_JOINS
FLAGS_long_texts  = -DHWUCON_WITHOUT_LONG_TEXTS
FLAGS_floats      = -DHWUCON_WITHOUT_FLOATS
FLAGS_roman       = -DHWUCON_WITHOUT_ROMAN
FLAGS_utf16       = -DHWUCON_WITHOUT_UTF16
FLAGS_positions   = -DHWUCON_WITHOUT_POSITIONS
FLAGS_fault_texts = -DHWUCON_WITHOUT_FAULT_TEXTS
FLAGS_stream      = -DHWUCON_WITHOUT_STREAM
FLAGS_repr        = -DHWUCON_WITHOUT_REPR
FLAGS_all         = -DHWUCON_WITHOUT_ALL
FLAGS_int32       = -DHWUCON_INT_BITS=32
FLAGS_int16       = -DHWUCON_INT_BITS=16
FLAGS_int8        = -DHWUCON_INT_BITS=8
FLAGS_float32     = -DHWUCON_FLOAT_BITS=32
FLAGS_device      = -DHWUCON_WITHOUT_ALL -DHWUCON_WITH_STRINGS -DHWUCON_WITH_FLOATS -DHWUCON_INT_BITS=32 -DHWUCON_FLOAT_BITS=32
FLAGS_own         = -DHWUCON_RESIZE=own_resize '-DHWUCON_OUT_OF_MEMORY()=own_out()' '-include' own.h
BUILDS  = whole variants tables strings templates expressions joins long_texts floats roman utf16 positions fault_texts stream repr all int32 int16 int8 float32 device own
OBJCOPY ?= objcopy

tailored-%.o: tailored.c tailored.h own.h $(HWUCON)/hwucon.c $(HEADER) Makefile
	$(CC) $(CFLAGS) -Werror $(FLAGS_$*) -DBUILD=$* -I$(HWUCON) -c -o $@ tailored.c
	$(OBJCOPY) --keep-global-symbol=tailored_$* $@

test-tailored.exe: test-tailored.c $(BUILDS:%=tailored-%.o) $(SUPPORT)/hwut_runner.c
	$(CC) $(CFLAGS) -I$(HWUCON) -I$(SUPPORT) -o $@ test-tailored.c $(BUILDS:%=tailored-%.o) $(LIBRARY) -lm

#  The parser is a part of this page ('#include "hwucon.c"').
test-room.exe: test-room.c $(HWUCON)/hwucon.c $(HEADER) $(SUPPORT)/hwut_runner.c
	$(CC) $(CFLAGS) -Wno-clobbered -I$(HWUCON) -I$(SUPPORT) -o $@ test-room.c $(LIBRARY) -lm

$(SUPPORT)/hwut_runner.c:
	sh $(ROOT)/adm/support.sh c

clean:
	rm -f *.exe tailored-*.o

.PHONY: clean
