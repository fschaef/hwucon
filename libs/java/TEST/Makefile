# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# THE BUILD OF THE JAVA PORT'S PAGES. The parser is this repository's
# ('../hwucon'); hwut's runner comes from the installed hwut, written into
# 'build/support/java' ('adm/support.sh java').
JAVAC       ?= javac
JAVA        ?= java
JAVAC_FLAGS ?= --release 21 --enable-preview -XDsuppressNotes -encoding UTF-8
JAVA_FLAGS  ?= --enable-preview --enable-native-access=ALL-UNNAMED
ROOT         = ../../..
HWUCON       = ..
SUPPORT      = $(ROOT)/build/support/java/java
SOURCE       = $(wildcard $(HWUCON)/hwucon/*.java)

# The class a test file declares: 'test-values' -> 'TestValues'.
class_of = $(shell echo '$(1)' | sed -E 's/(^|[-_])([a-z])/\U\2/g')

%.exe: %.java $(SOURCE) $(SUPPORT)/hwut/HwutRunner.java
	rm -rf $*.classes $@
	$(JAVAC) $(JAVAC_FLAGS) -sourcepath $(HWUCON):$(SUPPORT) -d $*.classes $<
	{ echo '#!/bin/sh'; \
	  echo '# Made by the Makefile: runs $< compiled in $*.classes.'; \
	  echo 'set -f; o=$$JAVA_TOOL_OPTIONS; unset JAVA_TOOL_OPTIONS'; \
	  echo 'exec $(JAVA) $(JAVA_FLAGS) $$o -cp "$$(dirname "$$0")/$*.classes" $(call class_of,$*) "$$@"'; \
	} > $@.tmp
	chmod +x $@.tmp
	mv $@.tmp $@

$(SUPPORT)/hwut/HwutRunner.java:
	sh $(ROOT)/adm/support.sh java

clean:
	rm -rf *.exe *.exe.tmp *.classes

.PHONY: clean
