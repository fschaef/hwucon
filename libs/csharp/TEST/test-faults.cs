/* @hwut {
 *     title:      "HWUCON parser: faults"
 *     tools:      ["dev.dotnet"]
 *     build      { framework: "make", target: "%.exe" }
 *     execute:    "%( dev.sh ./%.exe )"
 *     choices {
 *         faults { requirements: ["test_writing_support.csharp.hwucon_faults"] }
 *         fuzz { requirements: ["test_writing_support.csharp.hwucon_faults"] }
 *         room { requirements: ["test_writing_support.csharp.hwucon_faults"] }
 *         refused { requirements: ["test_writing_support.csharp.hwucon_faults"] }
 *         unclosed { requirements: ["test_writing_support.csharp.hwucon_faults"] }
 *     }
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: The C# port of 'python/TEST/test-faults.py', choice for
 *          choice, held against its GOOD files by '.link'. 'fuzz' draws its
 *          3000 mutations from the same seed as Python, draw for draw, and
 *          bounds every parse by 0.5 s on a thread of its own.
 * _____________________________________________________________________________
 */
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Hwucon;
using Hwut;
using static Page;

static class TestFaults
{
    /// RETURN: nothing; the three constructs that do not exist here.
    static void CaseRefused()
    {
        Run("refused, each by name",
            "include \"other.conf\"\n"
            + "\"include\": \"a.conf\"\n"
            + "a: ${outside.value}\n"
            + "b += appended\n"
            + "d: survives\n");
    }

    /// RETURN: nothing; faults accumulate, the parse completes.
    static void CaseFaults()
    {
        Run("faults accumulate",
            "a: 1\n"
            + "a: 2\n"
            + "b: \"unterminated\n"
            + "}\n"
            + "c {\n"
            + "    d: 3\n");
        Run("a fault inside an object on one line: one fault each",
            "a { c++: 1 }\n"
            + "b { c = 1 }\n"
            + "d { e: 1 f: 2 }\n"
            + "g { h: ${x} }\n"
            + "i { j { k: 1 x } }\n"
            + "l: [1, ${y}, 2]\n"
            + "m: 1 }\n"
            + "n: 2\n");
        Run("one mistake, one fault: an unquoted string is one",
            "a: xx 1\n"
            + "b: [1 zz, 2]\n"
            + "c: [k: 1]\n"
            + "d: =1\n"
            + "e:1\n"
            + "f: [1, 2]\n"
            + "g: yes please\n"
            + "h: 99999999999999999999 x\n"
            + "i: [xx yy, 2]\n"
            + "j: 3\n");
    }

    /// RETURN: nothing; a list whose ']' was forgotten ENDS: the brace closes
    ///          the object, the fault is said once.
    static void CaseUnclosed()
    {
        Run("a list closed by the object's brace",
            "\"@hwut\" { title: \"B\", choices: [ }\n"
            + "after: 1\n");
        Run("a stray character in a list",
            "a: [1, ; 2]\n");
    }

    static readonly List<string> FUZZ_SEED_TUPLE = [
        "\"@hwut\" {\n"
        + "    title:    \"T\"\n"
        + "    choices:  [\"a\", \"b\"]\n"
        + "    tolerance { eq_pattern: [\"x.*\"] }\n"
        + "    n:        -1.5e3\n"
        + "    f:        true\n"
        + "}\n",
        "hwut {\n"
        + "    target     { clean: \"./c.sh\" }\n"
        + "    dependency { \"a.py\": [\"b.py one\"] }\n"
        + "    ignore:     [\"x\"]   // comment\n"
        + "    # comment\n"
        + "}\n"];
    //  WHAT A TYPO IS MADE OF: the characters HWUCON gives meaning to, a few
    //  that it refuses by name, and some ordinary ones.
    static readonly string[]     FUZZ_ALPHABET = FuzzAlphabet();
    const int                    FUZZ_INPUT_N  = 3000;
    const int                    FUZZ_BOUND_MS = 60000;    // no parse comes near it: it only ends one that never would

    /// RETURN: string[], every character of Python's alphabet, then its four
    ///         pieces of several.
    static string[] FuzzAlphabet() =>
        [.. "{}[]\",=:#/\\$ \n\t-+.eE0a".Select(c => c.ToString()), "\"\"\"", "${", "//", "+="];

    /// RETURN: string, 'text' edited by one to four random insertions,
    ///         deletions and duplications of a short stretch.
    static string Mutated(DeterministicStream stream, string text)
    {
        int editN = stream.NextInt(1, 4);
        for (int k = 0; k < editN; ++k)
        {
            int i = stream.NextInt(0, text.Length);
            switch (stream.NextInt(0, 2))
            {
                case 0:  text = text[..i] + stream.Select(FUZZ_ALPHABET) + text[i..]; break;
                case 1:  text = text[..i] + text[Math.Min(i + 1, text.Length)..]; break;
                default:
                    int j = stream.NextInt(0, text.Length);
                    text = text[..i] + text[j..Math.Min(j + 5, text.Length)] + text[i..];
                    break;
            }
        }
        return text;
    }

    /// RETURN: string, what became of the parse of 'text': "clean", "with
    ///         faults", "hang" -- its thread is left behind --, "exception";
    ///         'said', the exception's own words, null for the others.
    static string Outcome(string text, out string said)
    {
        Task<Result> parse = Task.Run(() => Parser.Parse(text, "f.hocon"));
        said = null;
        try
        {
            if (!parse.Wait(FUZZ_BOUND_MS)) return "hang";
            return parse.Result.FaultList.Count == 0 ? "clean" : "with faults";
        }
        catch (AggregateException error)
        {
            said = error.InnerException.GetType().Name + ": " + error.InnerException.Message;
            return "exception";
        }
    }

    /// RETURN: nothing; every mutated header ends and answers faults.
    static void CaseFuzz()
    {
        var stream  = new DeterministicStream(4711);
        var tally   = new[] { "clean", "with faults", "hang", "exception" }.ToDictionary(key => key, _ => 0);
        var example = new Dictionary<string, string>();
        for (int k = 0; k < FUZZ_INPUT_N; ++k)
        {
            string text    = Mutated(stream, stream.Select(FUZZ_SEED_TUPLE));
            string outcome = Outcome(text, out string said);
            tally[outcome] += 1;
            if (outcome is "hang" or "exception") example.TryAdd(outcome, said == null ? text : said + "\n" + text);
        }
        Banner(FUZZ_INPUT_N + " mutated headers");
        foreach (var (key, n) in tally) Console.WriteLine("    " + PyText.Ljust(key, 12) + " " + n);
        foreach (var (key, text) in example) Console.WriteLine("FIRST " + key.ToUpperInvariant() + ":\n" + text);
    }

    /// RETURN: nothing; the room for faults is the caller's to give: with
    ///          none given every fault is collected; with N the reading stops
    ///          at the N-th, and there is no document.
    static void CaseRoom()
    {
        string text = "a: 1\n" + "b = 2\n" + "c: yes\n" + "d: [1, ${x}]\n" + "e: 5\n";
        foreach (int room in new int[] { 0, 1, 2, 3, 9 })
        {
            Banner(room == 0 ? "room for every fault" : "room for " + room);
            Result result = Parser.Parse(text, "f.hocon", new Reading { FaultMax = room });
            SayFaults(result);
            Console.WriteLine("entries: " + result.Document.EntryList.Count);
        }
    }

    static int Main(string[] args) =>
        new HwutRunner(args, "HWUCON parser: faults;")
            .Choice("refused", CaseRefused)
            .Choice("unclosed", CaseUnclosed)
            .Choice("fuzz", CaseFuzz)
            .Choice("faults", CaseFaults)
            .Choice("room", CaseRoom)
            .Run();
}
