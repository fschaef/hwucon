/* @hwut {
 *     title:      "HWUCON parser: values"
 *     tools:      ["dev.dotnet"]
 *     build      { framework: "make", target: "%.exe" }
 *     execute:    "%( dev.sh ./%.exe )"
 *     choices {
 *         escapes { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         operators { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         range { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         numbers { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         quoting { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         scalars { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *         triple { requirements: ["test_writing_support.csharp.hwucon_values"] }
 *     }
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: The C# port of 'python/TEST/test-values.py', choice for choice,
 *          held against its GOOD files by '.link'.
 * _____________________________________________________________________________
 */
using System;
using System.Collections.Generic;
using System.Linq;
using Hwucon;
using Hwut;
using static Page;

static class TestValues
{
    /// RETURN: nothing; every scalar shape.
    static void CaseScalars()
    {
        Run("scalars",
            "a: bare\n"
            + "b: \"quoted \\\"x\\\" and \\n\"\n"
            + "c: 42\n"
            + "d: -3.14\n"
            + "e: 1e-6\n"
            + "f: true\n"
            + "g: no\n"
            + "h: make %.exe\n"
            + "i: \"colon-bound\"\n"
            + "j: null\n"
            + "k: nihil\nm: True\nn: NULL\n"
            + "l: \n");
    }

    /// RETURN: nothing; every radix, the helper, and the split sign.
    static void CaseNumbers()
    {
        Run("decimal, with sign and exponent",
            "a: 42\n"
            + "b: -0.12\n"
            + "c: +7e212\n"
            + "d: 6.02e23\n"
            + "e: .5\n");
        Run("the visual helper enters no value",
            "a: 1_000\n"
            + "b: 7_000.5_5\n");
        Run("hexadecimal, binary, octal",
            "a: 0xDEAD_BEEF\n"
            + "b: 0b0111_11_01\n"
            + "c: 0o3124\n"
            + "d: 0XFF\n"
            + "e: -0b1010\n");
        Run("roman",
            "a: 0rIV\n"
            + "b: 0rMCMLXXXIV\n"
            + "c: -0rX\nd: 0rMMMCMXCIX\n");
        Run("a sign standing apart from its digits",
            "a: - 0.12\n"
            + "b: + 7\n"
            + "c: - 0xFF\n"
            + "d: - -1.5e3\n");
        Run("what spells no number is a string, and carries quotes",
            "a: 1.2.3\n"
            + "b: 0x\n"
            + "c: 0b012\n"
            + "d: 1__0\n"
            + "e: 0rIIII\n"
            + "f: 0rVX\ng: 0rMMMM\n");
        Run("no arithmetic: this language computes nothing",
            "a: 5 - 1\n");
    }

    /// RETURN: nothing; the quoted string, and the unquoted word.
    static void CaseQuoting()
    {
        Run("quoted: blanks, comment markers and binders are content",
            "a: \"make %.exe\"\n"
            + "b: \"not # a comment\"\n"
            + "c: \"x = y\"\n"
            + "d: \"yes\"\n");
        Run("unquoted: refused, and shown in the quotes it wants",
            "a: make\n"
            + "b: strip.pype\n"
            + "c: [one, two]\n"
            + "d: 1\n");
    }

    /// RETURN: nothing; the text of several lines.
    static void CaseTriple()
    {
        Run("several lines: indentation and blank ends go",
            "doc: \"\"\"\n"
            + "    First line.\n"
            + "\n"
            + "      indented more\n"
            + "    last line\n"
            + "    \"\"\"\n"
            + "after: 1\n");
        Run("on one line; beside another entry; in a list",
            "a: \"\"\"one line\"\"\", b: 2\n"
            + "c: [\"\"\"x\"\"\", \"y\"]\n");
        Run("as written: a quote, a backslash-n, a comment marker",
            "a: \"\"\"says \"no\" \\n # not a comment\"\"\"\n");
        Run("never closed: a fault, at its beginning",
            "a: 1\n"
            + "b: \"\"\"open\n"
            + "c: 2\n");
    }

    static void CaseRange()
    {
        Run("decimal: the ends of 64-bit signed, and one beyond each",
            "a: 9223372036854775807\n"
            + "b: -9223372036854775808\n"
            + "c: - 9223372036854775808\n"
            + "d: 9223372036854775808\n"
            + "e: -9223372036854775809\n");
        Run("hexadecimal, binary, octal: a 64-bit pattern, two's complement",
            "a: 0xFFFF_FFFF_FFFF_FFFF\n"
            + "b: 0x8000_0000_0000_0000\n"
            + "c: 0x7FFF_FFFF_FFFF_FFFF\n"
            + "d: - 0xFFFF_FFFF_FFFF_FFFF\n"
            + "e: 0b1111111111111111111111111111111111111111111111111111111111111111\n"
            + "f: 0o1777777777777777777777\n"
            + "g: 0x1_0000_0000_0000_0000\n"
            + "h: 0o2000000000000000000000\n"
            + "i: -0x8000_0000_0000_0000\n");
        Run("float: beyond a double is a fault, never inf",
            "a: 1.7976931348623157e308\n"
            + "b: 1e999\n"
            + "c: -1e999\n"
            + "d: 1e-999\n");
        Banner("the unsigned reading");
        Result result = Parser.Parse("a: -1\n"
                                              + "b: 0x8000_0000_0000_0000\n"
                                              + "c: 42\n"
                                              + "d: 0\n"
                                              + "e: 9223372036854775807\n"
                                              + "f: 1.5\n"
                                              + "g: true\n"
                                              + "h: \"7\"\n", "f.hocon");
        foreach (Entry entry in result.Document.EntryList)
        {
            Object     value = ((ScalarNode) entry.Node).Value;
            ulong? u = Parser.AsUnsigned64(value);
            Console.WriteLine("    " + entry.Key + "  " + PyText.Repr(value) + " -> " + (u?.ToString() ?? "None"));
        }
    }

    static void CaseEscapes()
    {
        Run("the four escapes",
            "a: \"tab\\there\"\n"
            + "b: \"line\\nbreak\"\n"
            + "c: \"say \\\"so\\\"\"\n"
            + "d: \"back\\\\slash\"\n"
            + "e: \"C:\\\\temp\"\n");
        Run("no escape: a fault at the backslash, the string refused",
            "a: \"C:\\data\"\n"
            + "b: \"x\\qy\"\n"
            + "c: \"\\u00e9\"\n"
            + "d: \"two \\a and \\b\"\n"
            + "e: \"survives\"\n");
        Run("in a key",
            "\"a\\qb\": 1\n"
            + "c: 2\n");
    }

    static void CaseOperators()
    {
        Run("operator signs are no key",
            "a: 5 - 1\n"
            + "b: 5 - = 1\n"
            + "c: 2 * 3\n"
            + "+: 1\n"
            + "--: 1\n"
            + "d: 4\n");
        Run("a delimiter where a key stands",
            ": 1\n"
            + "= 2\n"
            + "e: 5\n");
        Run("a key may hold such signs among others",
            "a-b: 1\n"
            + "\"x+\": 2\n"
            + "\"-\": 3\n");
    }

    static int Main(string[] args) =>
        new HwutRunner(args, "HWUCON parser: values;")
            .Choice("scalars", CaseScalars)
            .Choice("numbers", CaseNumbers)
            .Choice("quoting", CaseQuoting)
            .Choice("triple", CaseTriple)
            .Choice("range", CaseRange)
            .Choice("escapes", CaseEscapes)
            .Choice("operators", CaseOperators)
            .Run();
}
