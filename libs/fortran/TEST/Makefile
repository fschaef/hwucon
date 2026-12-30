# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE FORTRAN PORT'S PAGES. The parser and its 'hwucon_text' are
# this repository's ('..'); hwut's runner comes from the installed hwut,
# written into 'build/support/fortran' ('adm/support.sh fortran').
FC      ?= gfortran
ifeq ($(origin FC),default)
FC      = gfortran
endif
FFLAGS  ?= -std=f2018 -O1 -Wall -Wno-unused-dummy-argument -Wno-maybe-uninitialized
ROOT     = ../../..
HWUCON   = ..
SUPPORT  = $(ROOT)/build/support/fortran/fortran
BASE     = $(SUPPORT)/hwut_text.f90 $(SUPPORT)/hwut_posix.f90 $(SUPPORT)/hwut_pytext.f90 \
           $(SUPPORT)/hwut_runner.f90 $(SUPPORT)/deterministic_random.f90
PARSER   = $(HWUCON)/hwucon_text.f90 $(HWUCON)/hwucon.f90

test-%.exe: test-%.f90 $(PARSER) $(SUPPORT)/hwut_runner.f90
	rm -rf $@.d && mkdir $@.d
	$(FC) $(FFLAGS) -J$@.d -o $@ $(BASE) $(PARSER) $< || { rm -rf $@.d; exit 1; }
	rm -rf $@.d

$(SUPPORT)/hwut_runner.f90:
	sh $(ROOT)/adm/support.sh fortran

clean:
	rm -rf *.exe *.exe.d

.PHONY: clean
