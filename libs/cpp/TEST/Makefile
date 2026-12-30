# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE C++ PORT'S PAGES. The C++ parser stands on the C port's
# ('../../c'); hwut's runner comes from the installed hwut, written into
# 'build/support/cpp' ('adm/support.sh cpp').
CXX      ?= g++
CC       ?= cc
CXXFLAGS ?= -std=c++17 -O1 -Wall -Wextra -Wno-unused-parameter
CFLAGS   ?= -std=c99 -O1 -Wall -Wextra -Wno-unused-parameter
ROOT      = ../../..
HWUCON    = ..
C_HWUCON  = ../../c
SUPPORT   = $(ROOT)/build/support/cpp/cpp
C_SUPPORT = $(ROOT)/build/support/cpp/c
INCLUDE   = -I$(HWUCON) -I$(C_HWUCON) -I$(SUPPORT) -I$(C_SUPPORT)
HEADER    = $(wildcard $(HWUCON)/*.hpp) $(wildcard $(C_HWUCON)/*.h)
C_PART    = $(C_HWUCON)/hwucon.c $(C_SUPPORT)/hwut_runner.c $(C_SUPPORT)/hwut_pytext.c \
            $(C_SUPPORT)/deterministic_random.c
CPP_PART  = $(HWUCON)/hwucon.cpp $(SUPPORT)/hwut_runner.cpp $(SUPPORT)/hwut_pytext.cpp \
            $(SUPPORT)/deterministic_random.cpp

test-%.exe: test-%.cpp $(HWUCON)/hwucon.cpp $(C_HWUCON)/hwucon.c $(HEADER) $(SUPPORT)/hwut_runner.cpp
	rm -rf $@.o.d && mkdir $@.o.d
	for c in $(C_PART); do \
	    $(CC) $(CFLAGS) $(INCLUDE) -c $$c -o $@.o.d/$$(basename $$c .c).o || exit 1; \
	done
	$(CXX) $(CXXFLAGS) $(INCLUDE) -o $@ $< $(CPP_PART) $@.o.d/*.o -lm || { rm -rf $@.o.d; exit 1; }
	rm -rf $@.o.d

$(SUPPORT)/hwut_runner.cpp:
	sh $(ROOT)/adm/support.sh cpp

clean:
	rm -rf *.exe *.o.d

.PHONY: clean
