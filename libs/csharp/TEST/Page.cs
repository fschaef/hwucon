// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//_____________________________________________________________________________
//
// PURPOSE: WHAT THE PAGES OF THE C# PORT SHARE: a text is parsed, its annotated
//          tree and its faults are printed as the reference's pages print them.
//_____________________________________________________________________________
using System;
using System.Collections.Generic;
using System.Linq;
using Hwucon;
using Hwut;

static class Page
{
    /// RETURN: nothing; the section heading is printed.
    public static void Banner(string label) => Console.WriteLine("\n--- " + label + " ---");

    /// RETURN: string, 'text' 'n' times.
    public static string Repeat(string text, int n) => string.Concat(Enumerable.Repeat(text, n));

    /// RETURN: string, the names sorted, ', ' between them; 'none' for none.
    public static string Joined(IEnumerable<string> nameSet, string none)
    {
        string text = string.Join(", ", nameSet.Order(StringComparer.Ordinal));
        return text == "" ? none : text;
    }

    /// RETURN: nothing; the annotated tree printed, positions included.
    public static void Show(Node node, int indent)
    {
        string pad = new(' ', 4 * indent);
        switch (node)
        {
            case ObjectNode stated:
                Console.WriteLine(pad + "{ at " + stated.Position);
                foreach (Entry entry in stated.EntryList)
                {
                    Console.WriteLine($"{pad}  key '{entry.Key}' at {entry.KeyPosition} ->");
                    Show(entry.Node, indent + 1);
                }
                Console.WriteLine(pad + "}");
                break;
            case ListNode list:
                Console.WriteLine(pad + "[ at " + list.Position);
                foreach (Node item in list.ItemList) Show(item, indent + 1);
                Console.WriteLine(pad + "]");
                break;
            case ScalarNode scalar:
                Console.WriteLine($"{pad}{PyText.Repr(scalar.Value)} ({TypeName(scalar.Value)}) at {scalar.Position}");
                break;
        }
    }

    /// RETURN: string, the name Python has for the type of 'value'.
    static string TypeName(object value) =>
        value switch { null => "NoneType", bool => "bool", long => "int", double => "float", _ => "str" };

    /// RETURN: nothing; the faults of 'result', one per line.
    public static void SayFaults(Result result)
    {
        foreach (ParseFault fault in result.FaultList) Console.WriteLine("FAULT " + fault);
    }

    /// RETURN: Reading, for the variants 'nameSet', with the tables 'given'.
    public static Reading ReadingFor(IReadOnlyList<string> nameSet, params ObjectNode[] given) =>
        new() { Variants = nameSet, Given = given };

    /// RETURN: nothing; 'text' parsed, tree and faults printed.
    public static void Run(string label, string text)
    {
        Banner(label);
        Result result = Parser.Parse(text, "f.hocon");
        Show(result.Document, 0);
        SayFaults(result);
    }

    /// RETURN: Reading, 'text' read for the variants 'nameSet' and with the
    ///          tables 'given'; tree and faults printed as 'Run' does.
    public static Reading RunFor(string label, string text, IReadOnlyList<string> nameSet, params ObjectNode[] given)
    {
        Reading reading = ReadingFor(nameSet, given);
        Banner(label + Joined(nameSet, "no variant"));
        Result result = Parser.Parse(text, "f.hocon", reading);
        Show(result.Document, 0);
        SayFaults(result);
        return reading;
    }
}
