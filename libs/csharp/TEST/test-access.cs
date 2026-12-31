/* @hwut {
 *     title:      "HWUCON parser: access"
 *     tools:      ["dev.dotnet"]
 *     build      { framework: "make", target: "%.exe" }
 *     execute:    "%( dev.sh ./%.exe )"
 *     choices {
 *         positions { requirements: ["test_writing_support.csharp.hwucon_access"] }
 *         symbol-tables { requirements: ["test_writing_support.csharp.hwucon_access"] }
 *         sources { requirements: ["test_writing_support.csharp.hwucon_access"] }
 *     }
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: The C# port of 'python/TEST/test-access.py', choice for choice,
 *          held against its GOOD files by '.link'.
 * _____________________________________________________________________________
 */
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Hwucon;
using Hwut;
using static Page;

static class TestAccess
{
    /// RETURN: nothing; offsets carried: the same text reported at its place
    ///          in a larger file, as an unwrapped header would be.
    static void CasePositions()
    {
        string text = "hwut {\n" + "    title: \"T\"\n" + "}";
        Run("plain: as its own file", text);
    }

    const string SHARED_TEXT =
        "variants [ @OS [ WINDOWS, LINUX ] ]\n" +
        "given { root: \"/opt/rig\"\n" +
        "        base: 0x4000_0000\n" +
        "        @OS.WINDOWS { root: \"C:/rig\" } }\n" +
        "title: \"shared\"\n";

    const string USING_TEXT =
        "log:   $\"{root}/log\"\n" +
        "hsync: !{ {base} + 0x10 }\n" +
        "run:   $\"{test} {choice}\"\n" +
        "given { base: 7 }\n" +
        "own:   !{ {base} }\n" +
        "shell: \"sh\"\n" +
        "@OS.WINDOWS { shell: \"pwsh\" }\n" +
        "lost:  $\"{nowhere}\"\n";

    /// RETURN: nothing; a text's givens extracted and handed to another parse.
    static void CaseSymbolTables()
    {
        Run("the shared text", SHARED_TEXT);
        foreach (List<string> nameSet in new List<string>[] { [], ["OS.WINDOWS"] })
        {
            ObjectNode table = Parser.Givens(Parser.Parse(SHARED_TEXT, "shared.conf", ReadingFor(nameSet)).Document);
            Banner("its givens, read for " + Joined(nameSet, "no variant"));
            Show(table, 0);
            Console.WriteLine("variants declared: " + string.Join(", ", table.Variants));
            RunFor("handed in, with {test, choice}, read for ", USING_TEXT, nameSet, table,
                   Parser.SymbolTable(new Dictionary<string, object> { ["test"] = "test-a.py", ["choice"] = "fast" }));
        }
        Run("nothing handed in", USING_TEXT);
        Banner("a text without givens");
        Console.WriteLine(Parser.Givens(Parser.Parse("a: 1\n", "f.hocon").Document) == null ? "None" : "a table");
    }

    const string SOURCE_TEXT = "name: \"probe\"\n"
                                    + "city: \"K\u00f6ln \uD83D\uDE00\"\n"
                                    + "port = 7\n"
                                    + "last: [1, 2]\n";

    /// RETURN: string, what 'result' holds: the tree and the faults, as 'Run'
    ///         prints them.
    static string Shown(Result result)
    {
        TextWriter output = Console.Out;
        using var  held   = new StringWriter { NewLine = "\n" };
        Console.SetOut(held);
        Show(result.Document, 0);
        SayFaults(result);
        Console.SetOut(output);
        return held.ToString();
    }

    /// RETURN: nothing; one text in eighteen forms reads alike, and bytes
    ///         that are no text are one fault.
    static void CaseSources()
    {
        Encoding utf8 = new UTF8Encoding(false), le = new UnicodeEncoding(false, false), be = new UnicodeEncoding(true, false);
        byte[]   mark8 = [0xEF, 0xBB, 0xBF], markLe = [0xFF, 0xFE], markBe = [0xFE, 0xFF];
        Banner("the text, lines ended by LF, a string");
        string first = Shown(Parser.Parse(SOURCE_TEXT, "f.hocon"));
        Console.Write(first);
        Banner("the same text in every form");
        foreach (var (end, sign) in new[] { ("LF", "\n"), ("CR LF", "\r\n"), ("CR", "\r") })
        {
            string text = SOURCE_TEXT.Replace("\n", sign);
            var formList = new (string name, Result result)[]
            {
                ("a string",        Parser.Parse(text, "f.hocon")),
                ("UTF-8",           Parser.Parse(utf8.GetBytes(text), "f.hocon")),
                ("UTF-8 with mark", Parser.Parse([.. mark8, .. utf8.GetBytes(text)], "f.hocon")),
                ("UTF-16 LE",       Parser.Parse([.. markLe, .. le.GetBytes(text)], "f.hocon")),
                ("UTF-16 BE",       Parser.Parse([.. markBe, .. be.GetBytes(text)], "f.hocon")),
                ("a stream",        Parser.Parse(new MemoryStream(utf8.GetBytes(text)), "f.hocon")),
            };
            foreach (var (name, result) in formList)
            {
                string answer = Shown(result);
                Console.WriteLine($"{end,-6} {name,-16} {(answer == first ? "as the first" : "DIFFERS:\n" + answer)}");
            }
        }
        Banner("bytes that are no text");
        byte[] noUtf8  = [.. "a: 1\nb: \""u8, 0xFF, .. "\"\n"u8];
        byte[] noUtf16 = [.. markLe, .. le.GetBytes("a: 1\nb"), 0x00, 0xD8, (byte)'c', 0x00];
        foreach (byte[] data in new[] { noUtf8, noUtf16 })
        {
            Result result = Parser.Parse(data, "f.hocon");
            SayFaults(result);
            Console.WriteLine("entries: " + result.Document.EntryList.Count);
        }
    }

    static int Main(string[] args) =>
        new HwutRunner(args, "HWUCON parser: access;")
            .Choice("positions", CasePositions)
            .Choice("symbol-tables", CaseSymbolTables)
            .Choice("sources", CaseSources)
            .Run();
}
