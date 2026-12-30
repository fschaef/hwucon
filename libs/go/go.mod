module github.com/fschaef/hwucon/libs/go

go 1.24

// THE PARSER NEEDS NOTHING. The pages under 'TEST' are run by hwut and use
// its runner: the module of the installed hwut, which 'adm/support.sh go'
// writes into 'build/support/go'.
require hwut/support/test_writing/go v0.0.0

replace hwut/support/test_writing/go => ../../build/support/go/go
