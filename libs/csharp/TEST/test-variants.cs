/* @hwut {
 *     title:      "HWUCON parser: variants"
 *     tools:      ["dev.dotnet"]
 *     build      { framework: "make", target: "%.exe" }
 *     execute:    "%( dev.sh ./%.exe )"
 *     choices {
 *         "variants"        { requirements: ["test_writing_support.csharp.hwucon_variants"] }
 *         variant-faults { requirements: ["test_writing_support.csharp.hwucon_variants"] }
 *     }
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: The C# port of 'python/TEST/test-variants.py', choice for
 *          choice, held against its GOOD files by '.link'.
 * _____________________________________________________________________________
 */
using System;
using System.Collections.Generic;
using System.Linq;
using Hwucon;
using Hwut;
using static Page;

static class TestVariants
{
    const string VARIANT_TEXT =
        "variants [\n" +
        "    @OS        [ WINDOWS [ 10 [ SERVER, DESKTOP ], 11 [ SERVER, DESKTOP ] ],\n" +
        "                 LINUX, MACOS, BSD, QNX ]\n" +
        "    @TRANSPORT [ TCP, UDP, CAN, MOST ]\n" +
        "]\n" +
        "# general first, the sections of an object at its end\n" +
        "env { PYTHON:  \"python3\"\n" +
        "      path:    [\"adm/tools\"]\n" +
        "      command: $\"{PYTHON} -m hwut\"\n" +
        "      @OS.WINDOWS { PYTHON: \"python\"\n" +
        "                    @OS.WINDOWS.10 { @OS.WINDOWS.10.SERVER  { PYTHON: \"py -3.9\" }\n" +
        "                                     @OS.WINDOWS.10.DESKTOP { PYTHON: \"py\" } } }\n" +
        "      @OS.LINUX   { path: [\"/usr/local/bin\"] } }\n" +
        "# an object in a section adapts the members it names, no more\n" +
        "greeting { x: \"Hi\", y: \"world\" }\n" +
        "@OS.WINDOWS { greeting { x: \"Hallo\" } }\n" +
        "line: $\"{greeting.x} {greeting.y}\"\n" +
        "# a section above the key it overrides\n" +
        "@OS.BSD { tmp: \"/var/tmp\" }\n" +
        "tmp: \"/tmp\"\n" +
        "log: $\"{tmp}/hwut.log\"\n" +
        "link { port: 5000, retries: 0\n" +
        "       @OS.BSD { @TRANSPORT.TCP { port: 7000 }\n" +
        "                 @TRANSPORT.UDP { port: 7001, retries: 3 } } }\n" +
        "# an object in a list; a given block\n" +
        "step: [ { run: \"make\", @OS.WINDOWS { run: \"nmake\" } }, { run: \"test\" } ]\n" +
        "given { root: \"/opt\"\n" +
        "        @OS.WINDOWS { root: \"C:/hwut\" } }\n" +
        "bin: $\"{root}/bin\"\n";

    const string VARIANT_FAULT_TEXT =
        "variants [ @OS [ WINDOWS [ 10, 11 ], LINUX ], @TRANSPORT [ TCP, UDP ] ]\n" +
        "a: 1\n" +
        "@OS.WINDOWS.12 { a: 2 }\n" +
        "@WINDOWS { a: 2 }\n" +
        "@OS.WINDOWS a: 2\n" +
        "b { x: 0, @TRANSPORT.TCP { x: 1 }\n" +
        "          @OS.WINDOWS    { x: 2 } }\n" +
        "c { x: 0, @OS.LINUX { x: 1 }\n" +
        "          @OS.LINUX { x: 2 } }\n" +
        "d { x: 0, @OS.LINUX { @OS.WINDOWS.10 { x: 1 } } }\n" +
        "e { b { c: 0 }, @OS.WINDOWS { b.c: 1 }\n" +
        "                @OS.LINUX { given { p: 1 } } }\n" +
        "# a variant adapts what stands: no new key, an object as an object\n" +
        "g { x: 1, h { y: 2 } }\n" +
        "@OS.LINUX { g { z: 3, x { q: 1 }, h: 5, h2 { y: 4 } } }\n" +
        "variants [ @X [ Y ] ]\n" +
        "f { variants [ @X [ Y ] ] }\n" +
        "variants: 5\n";

    const string DECLARATION_FAULT_TEXT =
        "variants [ @os [ windows ], OS [ A ], @B, @C [ D, D, @E ] ]\n";

    /// RETURN: nothing; one text read for no variant and three sets.
    static void CaseVariants()
    {
        foreach (List<string> nameSet in new List<string>[] { [], ["OS.WINDOWS"],
                                            ["OS.WINDOWS", "OS.WINDOWS.10", "OS.WINDOWS.10.SERVER"],
                                            ["OS.BSD", "TRANSPORT.UDP"] })
            Console.WriteLine("triggered: " + Joined(RunFor("read for ", VARIANT_TEXT, nameSet).Triggered, "none"));
    }

    /// RETURN: nothing; the faults of sections and declarations, the sets refused.
    static void CaseVariantFaults()
    {
        foreach (List<string> nameSet in new List<string>[] { [], ["OS.LINUX"] })
            RunFor("faults, read for ", VARIANT_FAULT_TEXT, nameSet);
        Run("faults of a declaration", DECLARATION_FAULT_TEXT);
        foreach (List<string> nameSet in new List<string>[] { ["OS.WINDOWS", "OS.LINUX"], ["OS.WINDOWS.12"], ["WINDOWS"] })
        {
            Banner("handed in: " + Joined(nameSet, ""));
            Result refused = Parser.Parse(VARIANT_FAULT_TEXT, "f.hocon", ReadingFor(nameSet));
            SayFaults(refused);
            Console.WriteLine("entries: " + refused.Document.EntryList.Count);
        }
        Banner("a text that declares nothing, read for OS.WINDOWS");
        Reading reading = ReadingFor(["OS.WINDOWS"]);
        Result  result  = Parser.Parse("a: 1\n", "f.hocon", reading);
        Show(result.Document, 0);
        Console.WriteLine("faults: " + result.FaultList.Count + "; triggered: " + Joined(reading.Triggered, "none"));
    }

    static int Main(string[] args) =>
        new HwutRunner(args, "HWUCON parser: variants;")
            .Choice("variants", CaseVariants)
            .Choice("variant-faults", CaseVariantFaults)
            .Run();
}
