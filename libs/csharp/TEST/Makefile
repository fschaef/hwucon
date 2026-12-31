# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE C# PORT'S PAGES. The parser is this repository's
# ('../Hwucon.cs'); hwut's runner and its 'csc.sh' come from the installed
# hwut, written into 'build/support/csharp' ('adm/support.sh csharp').
ROOT    = ../../..
SUPPORT = $(ROOT)/build/support/csharp/csharp
OWN     = ../Hwucon.cs Page.cs

%.exe: %.cs $(OWN) $(SUPPORT)/csc.sh
	sh $(SUPPORT)/csc.sh $@ $< $(OWN) $(SUPPORT)/*.cs

$(SUPPORT)/csc.sh:
	sh $(ROOT)/adm/support.sh csharp

clean:
	rm -rf *.exe *.exe.tmp *.out

.PHONY: clean
