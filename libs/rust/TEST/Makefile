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

#  ONE PROGRAM, THE PARSER IN IT ONCE PER SET OF FEATURES ('../Cargo.toml', README
#  H-103): 'tailored.rs' is compiled per build, each with a parser of its own.
#  '../build.rs' says, as it does to cargo, which switches the features are. A
#  warning in any of them is an error, and so is a number that overflows.
ALL      = variants tables strings templates expressions joins long_texts roman utf16 positions fault_texts stream repr
NUMBERS  = int64 float64
FEATURES_whole       = $(ALL) $(NUMBERS)
FEATURES_strings     = $(filter-out strings templates long_texts,$(ALL)) $(NUMBERS)
FEATURES_floats      = $(ALL) int64
FEATURES_all         = int64
FEATURES_int32       = $(ALL) int32 float64
FEATURES_int16       = $(ALL) int16 float64
FEATURES_int8        = $(ALL) int8  float64
FEATURES_float32     = $(ALL) int64 float32
FEATURES_device      = strings int32 float32
ONE_LESS = variants tables templates expressions joins long_texts roman utf16 positions fault_texts stream repr
$(foreach form,$(ONE_LESS),$(eval FEATURES_$(form) = $(filter-out $(form),$(ALL)) $(NUMBERS)))
BUILDS   = whole strings floats all int32 int16 int8 float32 device $(ONE_LESS)
CHECKED  = --edition 2021 -C debug-assertions=on -C strip=debuginfo -D warnings
AT       = build-tailored

$(AT)/features: $(HWUCON)/build.rs
	mkdir -p $(AT)
	+$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(AT)/libtailored_%.rlib: tailored.rs $(HWUCON)/src/hwucon.rs $(AT)/features Makefile
	env $(foreach feature,$(FEATURES_$*),CARGO_FEATURE_$(shell echo $(feature) | tr a-z A-Z)=1) $(AT)/features > $(AT)/$*.said
	sed -n 's/^cargo:rustc-cfg=/--cfg=/p' $(AT)/$*.said > $(AT)/$*.switches
	+$(RUSTC) $(CHECKED) @$(AT)/$*.switches --crate-type rlib --crate-name hwucon_$* -o $(AT)/libhwucon_$*.rlib $(HWUCON)/src/hwucon.rs
	+$(RUSTC) $(CHECKED) @$(AT)/$*.switches --crate-type rlib --crate-name tailored_$* --extern hwucon=$(AT)/libhwucon_$*.rlib -o $@ tailored.rs

test-tailored.exe: test-tailored.rs $(BUILDS:%=$(AT)/libtailored_%.rlib) $(SUPPORT)/src/lib.rs
	+$(RUSTC) $(RUSTFLAGS) --crate-type rlib --crate-name hwut -o $(AT)/libhwut.rlib $(SUPPORT)/src/lib.rs
	+$(RUSTC) $(RUSTFLAGS) --crate-type bin --extern hwut=$(AT)/libhwut.rlib \
	          $(foreach build,$(BUILDS),--extern tailored_$(build)=$(AT)/libtailored_$(build).rlib) -L $(AT) -o $@ $<

#  A parser whose memory is set aside.
test-room.exe: test-room.rs $(HWUCON)/src/hwucon.rs $(SUPPORT)/src/lib.rs
	mkdir -p build-room
	+$(RUSTC) $(RUSTFLAGS) --crate-type rlib --crate-name hwut -o build-room/libhwut.rlib $(SUPPORT)/src/lib.rs
	+$(RUSTC) $(RUSTFLAGS) -D warnings --cfg hwucon_static_memory --crate-type rlib --crate-name hwucon -o build-room/libhwucon.rlib $(HWUCON)/src/hwucon.rs
	+$(RUSTC) $(RUSTFLAGS) --crate-type bin --extern hwut=build-room/libhwut.rlib --extern hwucon=build-room/libhwucon.rlib -o $@ $<

$(SUPPORT)/src/lib.rs:
	sh $(ROOT)/adm/support.sh rust

clean:
	rm -rf *.exe build-*

.PHONY: clean
