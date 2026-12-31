# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE SYSTEMVERILOG PORT'S PAGES. The parser stands on the C
# port's ('../../c') through DPI; hwut's runner comes from the installed
# hwut, written into 'build/support/verilog_c_testbench' ('adm/support.sh verilog_c_testbench').
VERILATOR ?= verilator
CC        ?= cc
CFLAGS    ?= -std=c99 -O1 -Wall -Wextra -Wno-unused-parameter
VFLAGS    ?= --binary -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-IMPLICITSTATIC
ROOT       = ../../..
HWUCON     = ..
C_HWUCON   = ../../c
SUPPORT    = $(ROOT)/build/support/verilog_c_testbench/verilog_c_testbench
C_SUPPORT  = $(ROOT)/build/support/verilog_c_testbench/c
VLTSTD     = $(shell $(VERILATOR) --getenv VERILATOR_ROOT)/include/vltstd
SV_PART    = $(SUPPORT)/hwut_pytext.sv $(SUPPORT)/hwut_runner.sv $(SUPPORT)/deterministic_random.sv \
             $(HWUCON)/hwucon.sv
C_PART     = $(SUPPORT)/hwut_pytext_dpi.c $(SUPPORT)/hwut_runner_dpi.c $(C_SUPPORT)/hwut_pytext.c \
             $(HWUCON)/hwucon_dpi.c $(C_HWUCON)/hwucon.c

test-%.exe: test-%.sv $(HWUCON)/hwucon.sv $(HWUCON)/hwucon_dpi.c $(C_HWUCON)/hwucon.c $(SUPPORT)/hwut_runner.sv
	rm -rf $@.obj && mkdir $@.obj
	for c in $(C_PART); do \
	    $(CC) $(CFLAGS) -I$(C_HWUCON) -I$(C_SUPPORT) -I$(VLTSTD) -c $$c -o $@.obj/$$(basename $$c .c).o || exit 1; \
	done
	$(VERILATOR) $(VFLAGS) --Mdir $@.obj -o simulation --top-module $(subst -,_,$(basename $<)) \
	    $(SV_PART) $< $(abspath $@.obj)/*.o > $@.obj/build.log 2>&1 \
	    || { cat $@.obj/build.log; rm -rf $@.obj; exit 1; }
	cp $@.obj/simulation $@
	rm -rf $@.obj

$(SUPPORT)/hwut_runner.sv:
	sh $(ROOT)/adm/support.sh verilog_c_testbench

clean:
	rm -rf *.exe *.exe.obj

.PHONY: clean
