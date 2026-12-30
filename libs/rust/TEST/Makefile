# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE RUST PORT'S PAGES. The parser is the crate 'hwucon' of this
# repository ('../src/hwucon.rs'); hwut's runner is the crate 'hwut' of the
# installed hwut, written into 'build/support/rust' ('adm/support.sh rust').
# Plain 'rustc', no cargo: nothing is fetched.
RUSTC      ?= rustc
RUSTFLAGS  ?= --edition 2021 -O -C strip=debuginfo
ROOT        = ../../..
HWUCON      = ..
SUPPORT     = $(ROOT)/build/support/rust/rust

%.exe: %.rs $(HWUCON)/src/hwucon.rs $(SUPPORT)/src/lib.rs
	mkdir -p build-$*
	+$(RUSTC) $(RUSTFLAGS) --crate-type rlib --crate-name hwut   -o build-$*/libhwut.rlib   $(SUPPORT)/src/lib.rs
	+$(RUSTC) $(RUSTFLAGS) --crate-type rlib --crate-name hwucon -o build-$*/libhwucon.rlib $(HWUCON)/src/hwucon.rs
	+$(RUSTC) $(RUSTFLAGS) --crate-type bin --extern hwut=build-$*/libhwut.rlib \
	          --extern hwucon=build-$*/libhwucon.rlib -L build-$* -o $@ $<

$(SUPPORT)/src/lib.rs:
	sh $(ROOT)/adm/support.sh rust

clean:
	rm -rf *.exe build-*

.PHONY: clean
