# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE VHDL PORT'S PAGES. The parser stands on the C port's
# ('../../c') through VHPIDIRECT, with glue of its own ('hwucon_vhpi.*').
# hwut's runner, and its glue, come from the installed hwut, written into
# 'build/support/vhdl_c_testbench' ('adm/support.sh vhdl_c_testbench'). ONE shared library holds the
# C of both; its name is the one hwut's packages ask for.
GHDL      ?= ghdl
GHDLFLAGS ?= --std=08
CC        ?= cc
CFLAGS    ?= -std=c99 -O1 -Wall -Wextra -Wno-unused-parameter
ROOT       = ../../..
HWUCON     = ..
C_HWUCON   = ../../c
SUPPORT    = $(ROOT)/build/support/vhdl_c_testbench/vhdl_c_testbench
C_SUPPORT  = $(ROOT)/build/support/vhdl_c_testbench/c
PACKAGE    = $(SUPPORT)/hwut_vhpi.vhd $(SUPPORT)/hwut_pytext.vhd $(SUPPORT)/hwut_runner.vhd \
             $(SUPPORT)/deterministic_random.vhd \
             $(HWUCON)/hwucon_vhpi.vhd $(HWUCON)/hwucon.vhd
GLUE       = $(SUPPORT)/hwut_vhpi.c $(C_SUPPORT)/hwut_pytext.c $(C_SUPPORT)/hwut_fsm.c $(C_SUPPORT)/hwut_vterm.c \
             $(HWUCON)/hwucon_vhpi.c $(C_HWUCON)/hwucon.c
OURS       = $(HWUCON)/hwucon.vhd $(HWUCON)/hwucon_vhpi.vhd $(HWUCON)/hwucon_vhpi.c $(HWUCON)/hwucon_vhpi.h \
             $(C_HWUCON)/hwucon.c $(C_HWUCON)/hwucon.h

%.exe: %.vhd $(OURS) $(SUPPORT)/hwut_runner.vhd
	rm -rf $*.work && mkdir $*.work
	$(CC) $(CFLAGS) -fPIC -shared -I$(HWUCON) -I$(C_HWUCON) -I$(SUPPORT) -I$(C_SUPPORT) \
	      -o $*.work/libhwut_vhdl.so $(GLUE) -lm -ldl -lutil
	$(GHDL) -a $(GHDLFLAGS) --workdir=$*.work $(PACKAGE) $<
	printf '#! /bin/sh\nexec sh "$$(dirname "$$0")/%s" "$$(dirname "$$0")/%s" %s "$$@"\n' \
	       "$(SUPPORT)/hwut_launch.sh" "$*.work" "$(subst -,_,$*)" > $@.tmp
	chmod +x $@.tmp && mv $@.tmp $@

$(SUPPORT)/hwut_runner.vhd:
	sh $(ROOT)/adm/support.sh vhdl_c_testbench

clean:
	rm -rf *.exe *.exe.tmp *.work

.PHONY: clean
