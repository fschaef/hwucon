/* @hwut {
 *     title:      "HWUCON parser: relations"
 *     tools:      ["dev.dotnet"]
 *     build      { framework: "make", target: "%.exe" }
 *     execute:    "%( dev.sh ./%.exe )"
 *     choices {
 *         own-keys { requirements: ["test_writing_support.csharp.hwucon_relations"] }
 *         derived { requirements: ["test_writing_support.csharp.hwucon_relations"] }
 *         template { requirements: ["test_writing_support.csharp.hwucon_relations"] }
 *         relations { requirements: ["test_writing_support.csharp.hwucon_relations"] }
 *         relation-faults { requirements: ["test_writing_support.csharp.hwucon_relations"] }
 *     }
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: The C# port of 'python/TEST/test-relations.py', choice for
 *          choice, held against its GOOD files by '.link'.
 * _____________________________________________________________________________
 */
using System;
using System.Collections.Generic;
using System.Linq;
using Hwucon;
using Hwut;
using static Page;

static class TestRelations
{
    static void CaseTemplate()
    {
        Run("names filled in, from the enclosing object outwards",
            "root: \"/opt/gateway\"\n"
            + "caps {\n"
            + "    log:  $\"{root}/log\"\n"
            + "    deep: $\"{log}/deep\"\n"
            + "}\n"
            + "plain: \"{root} stays as written\"\n"
            + "brace: $\"{{root}} and }}\"\n"
            + "esc:   $\"\\t{root}\\n\"\n"
            + "list:  [$\"{root}/a\", \"{root}\"]\n");
        Run("several lines: laid out first, then filled in",
            "two: \"x\\ny\"\n"
            + "doc: $\"\"\"\n"
            + "    head {two}\n"
            + "      tail {{ok}}\n"
            + "    \"\"\"\n");
        Run("faults: each at its place",
            "port: 8080\n"
            + "a: $\"{a}\"\n"
            + "b: $\"{nowhere}\"\n"
            + "c: $\"port {port}\"\n"
            + "d: $\"lone } brace\"\n"
            + "e: $\"{ root }\"\n"
            + "f: $\"{open\"\n"
            + "g: $\"{}\"\n"
            + "h: $\"{-}\"\n"
            + "$\"k\": 1\n"
            + "later: \"L\"\n"
            + "i: $\"{caps}\"\n"
            + "caps { x: 1 }\n"
            + "j: $\"{caps}\"\n");
    }

    static void CaseDerived()
    {
        Run("computed from keys above",
            "vga_base:  0x4000_1000\n"
            + "adr_hsync: !{ {vga_base} + 0x10 }\n"
            + "adr_vsync: !{ {vga_base} + 0x14 }\n"
            + "stride:    !{ {vga_base} + 4 * (2 + 1) }\n"
            + "seconds:   !{ 5 * 60 * 60 }\n"
            + "negative:  !{ -(1 + 2) * - 0rIII }\n"
            + "pattern:   !{ 0xFFFF_FFFF_FFFF_FFFF + 2 }\n"
            + "list:      [!{ 1 + 1 }, !{ {adr_vsync} - {adr_hsync} }]\n");
        Run("over several lines: a line end is a blank",
            "base: 0x4000_0000\n"
            + "adr:  !{\n"
            + "          {base}\n"
            + "        + 4 * ( 2\n"
            + "              + 1 ) }\n"
            + "next: !{ {\"adr\"} + 1 }, last: 1\n");
        Run("the ends of 64-bit signed: reached, and left",
            "max:  9223372036854775807\n"
            + "a: !{ {max} }\n"
            + "b: !{ {max} + 1 }\n"
            + "c: !{ - {max} - 1 }\n"
            + "d: !{ - {max} - 2 }\n"
            + "e: !{ {max} * 2 }\n"
            + "f: !{ - 0x8000_0000_0000_0000 }\n");
        Run("faults: each at its place",
            "text: \"x\"\n"
            + "flag: true\n"
            + "a: !{ 10 / 2 }\n"
            + "b: !{ 1.5 + 1 }\n"
            + "c: !{ {text} + 1 }\n"
            + "d: !{ {flag} + 1 }\n"
            + "e: !{ {nowhere} }\n"
            + "f: !{}\n"
            + "g: !{ 1 + }\n"
            + "h: !{ (1 + 2 }\n"
            + "i: !{ 1 2 }\n"
            + "j: !{ 0x }\n"
            + "k: !\"1 + 1\"\n"
            + "l: !{ 1 + 1\n"
            + "l: 1\n");
    }

    static void CaseOwnKeys()
    {
        Run("named below; no entry of the object",
            "given {\n"
            + "    root: \"/opt/rig\"\n"
            + "    base: 0x4000_0000\n"
            + "    log:  $\"{root}/log\"\n"
            + "}\n"
            + "title: $\"{root} probe\"\n"
            + "hsync: !{ {base} + 0x10 }\n"
            + "caps { deep: $\"{log}/deep\" }\n");
        Run("an entry of the object stands before its given key",
            "given { x: \"given\" }\n"
            + "x: \"entry\"\n"
            + "y: $\"{x}\"\n");
        Run("seen from inside the object only; stated above only",
            "a: $\"{later}\"\n"
            + "given { later: \"now\" }\n"
            + "inner { given { own: \"mine\" } }\n"
            + "b: $\"{own}\"\n");
        Run("no braces: a fault; a second block describes further keys",
            "given: 5\n"
            + "given { a: \"1\" }\n"
            + "given { b: \"2\" }\n"
            + "c: $\"{a}\"\n"
            + "d: $\"{b}\"\n");
    }

    const string RELATION_TEXT =
        "variants [ @OS [ WINDOWS, LINUX, BSD, MACOS ] ]\n" +
        "base:  [\"-Wall\"]\n" +
        "extra: [\"-g\", \"-O0\"]\n" +
        "all:   ~[ {base}, \"-O2\", {extra} ]\n" +
        "none:  ~[]\n" +
        "tool {\n" +
        "    flags: ~[ {base}, \"-c\" ]\n" +
        "    exe:   \"hwut\"\n" +
        "    @OS.WINDOWS { flags: ~[ {flags}, \"/utf-8\" ], exe: $\"{exe}.exe\" }\n" +
        "    license: \"free\"\n" +
        "    shell:   \"sh\"\n" +
        "    retries: 1\n" +
        "    port:    !{ {retries} * 2 }\n" +
        "    @OS.BSD   { shell: \"csh\", retries: 3, port: !{ {port} + 1 } }\n" +
        "    @OS.LINUX : @OS.BSD { }\n" +
        "    @OS.MACOS : @OS.LINUX { license: \"commercial\" }\n" +
        "}\n" +
        "env { PATH: \"/bin\" }\n" +
        "@OS.WINDOWS { env { PATH: $\"{PATH};C:/rig\" } }\n";

    const string RELATION_FAULT_TEXT =
        "variants [ @OS [ WINDOWS, LINUX, BSD, MACOS, SOLARIS ], @CPU [ ARM ] ]\n" +
        "n: 3\n" +
        "a: ~[ {n} ]\n" +
        "b: ~[ {nowhere} ]\n" +
        "c: ~[ \"x\" \"y\" ]\n" +
        "d: ~[ {d} ]\n" +
        "t { k: 1\n" +
        "    @OS.LINUX : @OS.BSD { k: 2 }\n" +
        "    @OS.BSD { k: 3 }\n" +
        "    @OS.WINDOWS : @CPU.ARM { k: 4 }\n" +
        "    @OS.MACOS : { k: 5 }\n" +
        "    @OS.SOLARIS { k: $\"{k}\", j: $\"{j}\" }\n" +
        "    j: \"late\" }\n";

    /// RETURN: nothing; list and variant relations, read for no variant and each.
    static void CaseRelations()
    {
        foreach (string name in new string[] { "", "OS.WINDOWS", "OS.BSD", "OS.LINUX", "OS.MACOS" })
            RunFor("read for ", RELATION_TEXT, name == "" ? [] : [name]);
    }

    /// RETURN: nothing; the faults of relations, the same for every reading.
    static void CaseRelationFaults()
    {
        foreach (string name in new string[] { "", "OS.LINUX", "OS.WINDOWS", "OS.SOLARIS" })
            RunFor("faults, read for ", RELATION_FAULT_TEXT, name == "" ? [] : [name]);
    }

    static int Main(string[] args) =>
        new HwutRunner(args, "HWUCON parser: relations;")
            .Choice("template", CaseTemplate)
            .Choice("derived", CaseDerived)
            .Choice("own-keys", CaseOwnKeys)
            .Choice("relations", CaseRelations)
            .Choice("relation-faults", CaseRelationFaults)
            .Run();
}
