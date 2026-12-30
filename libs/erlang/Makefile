# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE ERLANG PORT: the parser's beam, into 'ebin'. A page asks
# for it by 'hwucon_boot()' ('hwucon_boot.hrl'). Each beam is compiled aside
# and moved into place: several pages ask at once.
ERLC ?= erlc
BEAM  = $(patsubst %.erl,ebin/%.beam,$(wildcard *.erl))

all: $(BEAM)

ebin/%.beam: %.erl $(wildcard *.hrl)
	@mkdir -p ebin
	@d=ebin/.build.$$$$; mkdir -p $$d && $(ERLC) -o $$d $< && mv -f $$d/$*.beam $@; s=$$?; rm -rf $$d; exit $$s

clean:
	rm -rf ebin

.PHONY: all clean
