// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//_____________________________________________________________________________
//
// PURPOSE: HWUCON, THE CONFIGURATION LANGUAGE, PARSED INTO THE ANNOTATED TREE
//          -- the port of 'hwucon/parser.py': every key, every value and every
//          block carries its position in the file.
//
//     using Hwucon;
//     Result r = Parser.Parse("a: 1\n", "f.conf");
//     r.Document     the outermost object, entries in written order
//     r.FaultList    every fault; empty on a clean parse -- no text makes it throw
//
// 'Parse' READS A TEXT, BYTES OR A STREAM (README H-67): a string as it stands;
// a 'byte[]' or a 'Stream' as the bytes of a text file -- UTF-8, with or without
// its mark, or UTF-16 behind its mark; a line ends by LF, CR LF or CR. NOTHING IS
// REFUSED BUT BY A FAULT: bytes that are no text are one fault (H-84); a reading
// that cannot be is one of the kind READING, at no place. Then, and where the
// room for faults is full, the document is empty.
//
// VARIANTS AND SYMBOL TABLES (README, sections 5 and 16):
//
//     var reading = new Reading { Variants = ["OS.WINDOWS"], Given = [Parser.Givens(other)] };
//     Parser.Parse(text, "f.conf", reading);
//     reading.Triggered
//
// A SCALAR'S VALUE is what Python's would be: string, bool, long (every integer
// is 64-bit signed), double, or null. A column counts CHARACTERS (code points),
// as Python's does.
//
// NOTHING BUT .NET ITSELF IS NEEDED. The language is described in the README of
// the package 'hwucon' and in its 'grammar.txt'; this file reads what they say.
//_____________________________________________________________________________
#nullable disable
using System;
using System.Collections;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text;
using System.Text.RegularExpressions;

namespace Hwucon
{
    /// WHAT A FAULT IS -- Python's 'E_ParseFault'.
    public enum FaultKind
    {
        SYNTAX,     // the text does not parse
        REFUSED,    // a construct that does not exist here, by name
        READING     // what the text was to be read for cannot be; at no place
    }

    /// One place in one file; 1-based, as an editor counts.
    public sealed record Position(int Line, int Column)
    {
        /// RETURN: string, 'line:column'.
        public override string ToString() => FormattableString.Invariant($"{Line}:{Column}");
    }

    /// One fault of the parse, where it stands and what it is. A fault of the kind
    /// READING stands at no place: its 'Position' is null.
    public sealed record ParseFault(FaultKind Kind, string File, Position Position, string Message)
    {
        /// RETURN: string, 'file:line:column: KIND: message'; 'file: KIND: message'
        ///         for a fault at no place.
        public override string ToString() => File + (Position == null ? "" : ":" + Position) + ": " + Kind + ": " + Message;
    }

    /// A node of the annotated tree: a ScalarNode, a ListNode or an ObjectNode.
    public interface Node
    {
        /// Where the node begins.
        Position Position { get; }
    }

    /// One scalar value: string, bool, long, double, or null.
    public sealed record ScalarNode(object Value, Position Position) : Node;

    /// One list of nodes.
    public sealed record ListNode(IReadOnlyList<Node> ItemList, Position Position) : Node;

    /// One key with its value inside an object.
    public sealed record Entry(string Key, Position KeyPosition, Node Node);

    /// One object: ordered entries, duplicate keys refused at parse.
    public sealed class ObjectNode : Node
    {
        private  readonly List<Entry>               entryList = new();
        private  readonly Dictionary<string, Entry> entryDb   = new();    // key -> its entry, the first of it
        /// The object of its 'given { }' block, no entry of it; null, none.
        internal ObjectNode            privateKeys;
        internal IReadOnlyList<string> variantList = [];

        /// RETURN: ObjectNode at 'position', without entries.
        internal ObjectNode(Position position) => Position = position;

        /// Where the object begins.
        public Position Position { get; }

        /// The entries in written order.
        public IReadOnlyList<Entry> EntryList => entryList;

        /// The keys in written order.
        public IEnumerable<string> Keys => entryList.Select(entry => entry.Key);

        /// The variants declared -- "OS", "OS.WINDOWS" -- in the order declared;
        /// empty for an object that is no document and no symbol table, or where
        /// none is.
        public IReadOnlyList<string> Variants => variantList;

        /// RETURN: Entry, the entry named 'key'; null where there is none.
        public Entry Get(string key) => entryDb.GetValueOrDefault(key);

        /// RETURN: nothing; 'entry' is the object's last.
        internal void Take(Entry entry)
        {
            entryList.Add(entry);
            entryDb.TryAdd(entry.Key, entry);
        }

        /// The value named 'key'; null where there is none.
        public Node this[string key] => Get(key)?.Node;
    }

    /// What 'Parser.Parse' returns: the document and every fault.
    public sealed record Result(ObjectNode Document, IReadOnlyList<ParseFault> FaultList);

    /// WHAT A TEXT IS READ FOR (README sections 5 and 16). The parse fills in which
    /// variants 'Triggered' -- their section applied -- and which the text holds a
    /// section for ('Seen').
    public sealed class Reading
    {
        /// The variants read for, without '@', at most one per namespace.
        public IReadOnlyCollection<string>     Variants { get; init; } = [];
        /// The symbol tables handed in -- of 'Parser.Givens', of
        /// 'Parser.SymbolTable' --, the first looked at first.
        public IReadOnlyList<ObjectNode>       Given    { get; init; } = [];
        /// ROOM FOR SO MANY FAULTS: the reading stops at the last of them, and the
        /// document is empty; 0, every fault is collected.
        public int                             FaultMax { get; init; }

        /// The variants read for whose section applied, sorted.
        public IReadOnlyCollection<string>     Triggered => triggered;
        /// Every variant the text holds a section for, sorted.
        public IReadOnlyCollection<string>     Seen      => seen;

        internal readonly SortedSet<string> triggered = new(StringComparer.Ordinal), seen = new(StringComparer.Ordinal);
    }

    public static class Parser
    {
        /// One line as the parser reads it, tied to where it stands in the text;
        ///  'columnOffset' counts what was removed before 'text' begins. An inner
        ///  name: 'parse' makes the lines.
        internal sealed record SourceLine(string Text, int Line, int ColumnOffset);

        /// THE FAULTS OF ONE READING, with room for 'room' of them (0: for all).
        ///  Where it is full, the cursor stands at the text's end, and nothing
        ///  more is taken: the reading stops there (intend/67 o-17).
        internal sealed class FaultRoom : Collection<ParseFault>
        {
            internal readonly Cursor cursor;
            internal readonly int    room;

            internal FaultRoom(Cursor cursor, int room) { this.cursor = cursor; this.room = room; }

            /// RETURN: nothing; 'fault' is taken while there is room.
            protected override void InsertItem(int index, ParseFault fault)
            {
                if (cursor.stoppedF) return;
                base.InsertItem(index, fault);
                if (room > 0 && Count >= room) cursor.Stop();
            }
        }

        //  VARIANTS (ruled 2026-12-20, README section 16): '@' and a path of names
        //  opens a section -- '@OS.WINDOWS'.
        private static readonly Regex SECTION_PATH_RE    = new("\\G[A-Za-z0-9_]+(?:\\.[A-Za-z0-9_]+)*");
        private static readonly Regex VARIANT_NAME_RE    = new("\\G[A-Za-z0-9_]+");
        private static readonly Regex VARIANT_WRITTEN_RE = new("\\A(?:[A-Z0-9_]+)\\z");
        private static readonly Regex HANDED_NAME_RE     = new("\\A(?:[A-Za-z0-9_]+(?:\\.[A-Za-z0-9_]+)+)\\z");

        private static readonly Dictionary<string, bool> BOOL_DB = new() { ["true"] = true, ["false"] = false };
        private static readonly HashSet<string> NULL_SET = ["null"];
        //  WORDS THAT ARE NO VALUE ANY MORE (intend/61 o-10, ruled 2026-12-19):
        //  'yes' and 'no' -- the Norway problem -- and the other spellings of nothing.
        private static readonly Dictionary<string, string> RETIRED_DB = new() {
            ["yes"] = "true", ["no"] = "false", ["nil"] = "null", ["none"] = "null", ["nihil"] = "null" };
        //  A BARE KEY FOLLOWS HOCON'S UNQUOTED TEXT (intend/61 o-10): none of these
        //  characters, no '//', no line end; a blank INSIDE it is part of the key.
        private static readonly string               KEY_STOP = "$\"{}[]:=,+#`^?!@*&\\";

        private static readonly Regex DECIMAL_RE = new(
            "\\A(?:[-+]?(?:[0-9](?:_?[0-9])*(?:\\.(?:[0-9](?:_?[0-9])*)?)?|\\.[0-9](?:_?[0-9])*)(?:[eE][-+]?[0-9](?:_?[0-9])*)?)\\z");
        private static readonly Regex ROMAN_RE   = new("\\A(?:M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3}))\\z");
        //  A TOKEN -- a key, or a bare value -- runs to the first character that
        //  binds, opens, closes or separates; blanks end it too.
        /// A CHARACTER THAT LOOKS LIKE A BLANK, OR LIKE NOTHING, IS NONE OF THEM
        ///  (README H-83, ruled 2026-12-22): it ends a token and is a fault where
        ///  it stands. One fixed list, the same in every parser, never
        ///  'Character.isWhitespace'.
        private static readonly (int first, int last)[] FOREIGN_RANGE_LIST = [
            (0x0001, 0x0008), (0x000B, 0x000C), (0x000E, 0x001F), (0x007F, 0x00A0),
            (0x00AD, 0x00AD), (0x061C, 0x061C), (0x1680, 0x1680), (0x2000, 0x200B),
            (0x200E, 0x200F), (0x2028, 0x202F), (0x205F, 0x2060), (0x2066, 0x2069),
            (0x3000, 0x3000), (0xFEFF, 0xFEFF)
        ];
        private static readonly Regex TOKEN_RE   = new("\\G[^ \t{}\\[\\]=,:\"#" + ForeignSet() + "]*");   // A BLANK IS ' ' OR TAB (2026-12-20)
        private static readonly Regex QUOTED_PLAIN_RE = new("\\G([^\"\\\\\\n]*)\"");

        //  Returned where a bare token is none of the known forms.
        private static readonly object NOT_A_TOKEN = new();

        private static readonly string TRIPLE_QUOTE = "\"\"\"";

        //  EVERY INTEGER IS 64-BIT SIGNED (intend/61): a decimal is a VALUE in the
        //  range; hexadecimal, binary and octal are 64-BIT PATTERNS in two's
        //  complement (0xFFFF_FFFF_FFFF_FFFF is -1); a float beyond a double is a
        //  fault, never Infinity.
        private static readonly BigInteger INT64_MIN   = long.MinValue;
        private static readonly BigInteger INT64_MAX   = long.MaxValue;
        private static readonly BigInteger UINT64_TOP  = BigInteger.One << 64;
        private static readonly string     OPERATOR_SET  = "+-*/!%&|^~<>=";
        private static readonly string     DELIMITER_SET = ",:;[]{}()";
        private static readonly string     RANGE_TEXT    = "(" + long.MinValue + " .. " + long.MaxValue + ")";

        /// A number no value holds, with the fault's message.
        internal sealed record OutOfRange(string Message);

        /// RETURN: ulong, the UNSIGNED reading of a 64-bit integer -- its two's
        ///          complement pattern, -1 reads 18446744073709551615 (intend/61
        ///          o-6); null where 'value' is no integer.
        public static ulong? AsUnsigned64(object value)
        {
            return value is long l ? unchecked((ulong)l) : null;
        }

        /// RETURN: bool, 'text' is not empty and every character is in 'set'.
        private static bool AllIn(string text, string set)
        {
            if (text.Length == 0) return false;
            for (int i = 0; i < text.Length; ++i) if (set.IndexOf(text[i]) < 0) return false;
            return true;
        }

        /// RETURN: string, 'text' named as what it is where a key was expected.
        private static string WhatItIs(string text)
        {
            if (text == "$")             return "the template sign '$'";
            if (AllIn(text, OPERATOR_SET))    return "the operator '" + text + "'";
            if (AllIn(text, DELIMITER_SET))   return "the delimiter '" + text + "'";
            return "'" + text + "'";
        }

        /// RETURN: object, 'value' as a Long where it lies in 64-bit signed;
        ///          OutOfRange else.
        private static object Signed(string raw, BigInteger value)
        {
            if (value >= INT64_MIN && value <= INT64_MAX) return (long)value;
            return new OutOfRange("'" + raw + "' lies beyond the 64-bit signed integers " + RANGE_TEXT);
        }

        /// RETURN: Position of character index 'i' of line 'lineIndex' -- columns
        ///          in code points.
        private static Position PlaceAt(Cursor cursor, int lineIndex, int i)
        {
            SourceLine line = cursor.lineList[lineIndex];
            return new Position(line.Line, line.ColumnOffset + CodePointCount(line.Text, 0, Math.Min(i, line.Text.Length)) + 1);
        }

        /// Walks the SourceLines character by character; every position it
        ///  reports is file-relative through the lines' offsets.
        internal sealed class Cursor
        {
            internal List<SourceLine> lineList;
            internal int              lineN;
            internal int                    iLine, iCol;
            internal string                 text;
            internal int                    mute;                // > 0: a section's text read a second time
            internal int                    foreignLine = -1;    // the line whose foreign character the entry read has named (H-83)
            internal bool                stoppedF;            // the room for faults is full: the text has ended

            internal Cursor(List<SourceLine> lineList)
            {
                this.lineList = lineList;
                this.lineN    = lineList.Count;
                this.text     = lineList.Count == 0 ? "" : lineList[0].Text;
            }

            /// RETURN: bool, true where no character remains.
            internal bool AtEnd() { return iLine >= lineN; }

            /// RETURN: nothing; the cursor stands behind the last line, for good:
            ///          the room for faults is full.
            internal void Stop() { stoppedF = true; iLine = lineN; iCol = 0; text = ""; }

            /// RETURN: string, the character 'ahead' places from here on this
            ///          line; "\n" at this line's end; "" beyond the last line.
            internal string Peek(int ahead)
            {
                if (iLine >= lineN) return "";
                int i = iCol + ahead;
                return i < text.Length ? text[i].ToString() : "\n";
            }

            /// RETURN: string, 'peek(0)'.
            internal string Peek() { return Peek(0); }

            /// RETURN: string, the whole character (code point) here, as a fault
            ///          message shows it; "\n" at the line's end, "" at the end.
            internal string PeekCharacter()
            {
                if (iLine >= lineN) return "";
                return iCol < text.Length ? CharacterAt(text, iCol) : "\n";
            }

            /// RETURN: Place, where the cursor stands, for 'restore'.
            internal Place Saved() { return new Place(iLine, iCol); }

            /// RETURN: nothing; the cursor stands at 'place'.
            internal void Restore(Place place)
            {
                if (stoppedF) return;
                iLine = place.ILine;
                iCol  = place.ICol;
                text  = iLine < lineN ? lineList[iLine].Text : "";
            }

            /// RETURN: nothing; 'n' characters skipped WITHIN the current line.
            internal void Skip(int n) { iCol += n; }

            /// RETURN: nothing. Steps over the rest of a bare value that is no
            ///  value -- to the ',', the closer, the comment or the line's end that
            ///  ends what HOCON would read as ONE unquoted string: 'a: xx 1' and
            ///  the item '[1 zz]' say one fault, not two (2026-12-20).
            internal void SkipUnquoted()
            {
                int k = iCol, depth = 0, n = text.Length;
                while (k < n)
                {
                    char c = text[k];
                    if (c == '"')
                    {
                        for (++k; k < n && text[k] != '"'; k += text[k] == '\\' ? 2 : 1) {}
                        ++k;
                        continue;
                    }
                    if (c == '#' || StandsAt(text, "//", k)) break;
                    if (c == '{' || c == '[') ++depth;
                    else if (c == '}' || c == ']') { if (depth == 0) break; --depth; }
                    else if (c == ',' && depth == 0) break;
                    ++k;
                }
                iCol = Math.Min(k, n);
            }

            /// RETURN: nothing. Steps over what is left of a faulty entry or
            ///  value: to the beginning of the next line -- or, where it stands on
            ///  this line, to the closer of 'closerSet' that closes what was open
            ///  before the fault, outside a string. A fault in 'a { c++: 1 }' so
            ///  leaves the brace to its object (reported 2026-12-20). An entry
            ///  stops at '}' alone, which a body always takes; a value at ']'
            ///  too, which its list takes.
            internal void SkipEntry(string closerSet)
            {
                int k = iCol, depth = 0, n = text.Length;
                while (k < n)
                {
                    char c = text[k];
                    if (c == '"')
                    {
                        for (++k; k < n && text[k] != '"'; k += text[k] == '\\' ? 2 : 1) {}
                        ++k;
                        continue;
                    }
                    if (c == '#' || StandsAt(text, "//", k)) break;
                    if (c == '{' || c == '[') ++depth;
                    else if (c == '}' || c == ']')
                    {
                        if (depth == 0 && closerSet.IndexOf(c) >= 0) { iCol = k; return; }
                        --depth;
                    }
                    ++k;
                }
                SkipLine();
            }

            /// RETURN: nothing; the cursor stands at the next line's beginning.
            internal void SkipLine()
            {
                iLine += 1;
                iCol   = 0;
                text   = iLine < lineN ? lineList[iLine].Text : "";
            }

            /// RETURN: Position, file-relative, of the character at the cursor;
            ///          past the last line, the place behind its last character.
            internal Position Position { get
            {
                if (iLine >= lineN)
                {
                    if (lineList.Count == 0) return new Position(1, 1);
                    SourceLine last = lineList[lineN - 1];
                    return new Position(last.Line, last.ColumnOffset + CodePointCount(last.Text, 0, last.Text.Length) + 1);
                }
                SourceLine line = lineList[iLine];
                return new Position(line.Line, line.ColumnOffset + CodePointCount(text, 0, iCol) + 1);
            } }
        }


        private static readonly Regex LINE_END_RE = new("\\r\\n|\\r|\\n");

        /// RETURN: Result -- the document, every entry of the outermost level, possibly
        ///         none; and every fault found, empty on a clean parse. Never throws on
        ///         any text. 'file' names the file for faults; nothing is opened by it.
        ///         THE DOCUMENT IS EMPTY where the reading did not reach the text's end:
        ///         the bytes are no text; 'reading' names no variant, two of one
        ///         namespace, or one that neither the text nor a symbol table handed in
        ///         declares (one fault of the kind READING, at no place); or the room for
        ///         faults is full.
        ///
        /// 'source' is the text; 'reading' null: for no variant, with no table. A text
        /// that declares nothing reads as it stands, whatever is named.
        public static Result Parse(string source, string file, Reading reading = null)
        {
            reading ??= new Reading();
            //  A BYTE ORDER MARK before the text is no part of it (ruled 2026-12-20).
            if (source.StartsWith('\uFEFF')) source = source[1..];
            List<SourceLine> lineList = LINE_END_RE.Split(source).Select((text, i) => new SourceLine(text, i + 1, 0)).ToList();
            var variantSet  = new SortedSet<string>(reading.Variants, StringComparer.Ordinal);
            var namespaceDb = new Dictionary<string, string>();
            foreach (string name in variantSet)
            {
                if (!HANDED_NAME_RE.IsMatch(name))
                    return Refused(file, "'" + name + "' names no variant: a variant is '<NAMESPACE>.<NAME>', without '@'");
                if (!namespaceDb.TryAdd(NamespaceOf(name), name))
                    return Refused(file, "'" + namespaceDb[NamespaceOf(name)] + "' and '" + name + "' lie in one namespace, '" + NamespaceOf(name)
                                         + "': a reading selects one variant of a namespace");
            }
            reading.triggered.Clear();
            reading.seen.Clear();
            Variation vary   = variantSet.Count == 0 ? null : new Variation(variantSet);
            var       first  = new Pass(lineList, file, reading, vary);
            Result    result = first.Result();
            if (vary == null) return result;
            //  TWO READINGS (README H-73): the first finds where the sections that
            //  apply stand; where none does, it is the answer. The second puts each
            //  section's entry where the general one stands, so that every relation
            //  below it reads the variant's value.
            if (first.declared.Count > 0)
                foreach (string name in variantSet)
                    if (!first.declared.Contains(name))
                        return Refused(file, "'" + name + "' is not declared by the text or a symbol table handed in; declared: "
                            + string.Join(", ", first.declared.Where(v => v.Contains('.')).Select(v => "@" + v)));
            //  A VARIANT ADAPTS WHAT STANDS (H-73): an entry picked for a key that
            //  the object does not state as a value is a fault, and applies nowhere.
            foreach (int path in vary.pickDb.Keys.Where(path => first.generalKind.GetValueOrDefault(path, true)).ToList()) vary.pickDb.Remove(path);
            if (vary.pickDb.Count == 0) return result;
            vary.applyF = true;
            return new Pass(lineList, file, reading, vary).Result();
        }

        /// RETURN: Result, as 'Parse' of a string: of the bytes of a text file, which
        ///         are read as their byte order mark says -- UTF-16 of either order
        ///         behind its mark, else UTF-8, its mark dropped.
        public static Result Parse(byte[] source, string file, Reading reading = null)
        {
            bool     bigF  = source.AsSpan().StartsWith(new byte[] { 0xFE, 0xFF });
            bool     wideF = bigF || source.AsSpan().StartsWith(new byte[] { 0xFF, 0xFE });
            int      begin = wideF ? 2 : source.AsSpan().StartsWith(new byte[] { 0xEF, 0xBB, 0xBF }) ? 3 : 0;
            int      bad   = wideF ? FirstNoUtf16(source, begin, bigF) : FirstNoUtf8(source, begin);
            Encoding form  = !wideF ? Encoding.UTF8 : bigF ? Encoding.BigEndianUnicode : Encoding.Unicode;
            if (bad < 0) return Parse(form.GetString(source, begin, source.Length - begin), file, reading);
            string[] before = LINE_END_RE.Split(form.GetString(source, begin, bad - begin));
            return new Result(new ObjectNode(new Position(1, 1)),
                              [new ParseFault(FaultKind.SYNTAX, file, new Position(before.Length, CodePointCount(before[^1], 0, before[^1].Length) + 1),
                                              "no " + (wideF ? "UTF-16" : "UTF-8") + " stands here")]);
        }

        /// RETURN: Result, as 'Parse' of bytes: of what 'source' holds from where it
        ///         stands to its end; it is not closed. THROWS: what the stream throws
        ///         where it cannot be read.
        public static Result Parse(Stream source, string file, Reading reading = null)
        {
            using var held = new MemoryStream();
            source.CopyTo(held);
            return Parse(held.ToArray(), file, reading);
        }


        /// RETURN: int, the index of the first byte of 'data' from 'i' on that is
        ///          no UTF-8 -- a byte that begins no code point, a sequence cut
        ///          short, one longer than its value needs, half a surrogate pair,
        ///          a value beyond U+10FFFF; -1, every byte fits.
        private static int FirstNoUtf8(byte[] data, int i)
        {
            int[] least = { 0, 0, 0x80, 0x800, 0x10000 };
            while (i < data.Length)
            {
                int lead = data[i] & 0xFF;
                if (lead < 0x80) { i += 1; continue; }
                int length = (lead & 0xE0) == 0xC0 ? 2 : (lead & 0xF0) == 0xE0 ? 3 : (lead & 0xF8) == 0xF0 ? 4 : 0;
                if (length == 0 || i + length > data.Length) return i;
                int code = lead & (0xFF >> (length + 1));
                for (int k = 1; k < length; ++k)
                {
                    if ((data[i + k] & 0xC0) != 0x80) return i;
                    code = (code << 6) | (data[i + k] & 0x3F);
                }
                if (code < least[length] || code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF)) return i;
                i += length;
            }
            return -1;
        }

        /// RETURN: int, the index of the first byte of 'data' from 'i' on that is
        ///          no UTF-16 of the byte order 'bigF' says -- half a unit, half a
        ///          surrogate pair; -1, every byte fits.
        private static int FirstNoUtf16(byte[] data, int i, bool bigF)
        {
            while (i < data.Length)
            {
                if (i + 2 > data.Length) return i;
                int high = UnitAt(data, i, bigF);
                if (high < 0xD800 || high > 0xDFFF) { i += 2; continue; }
                if (high > 0xDBFF || i + 4 > data.Length) return i;
                int low = UnitAt(data, i + 2, bigF);
                if (low < 0xDC00 || low > 0xDFFF) return i;
                i += 4;
            }
            return -1;
        }

        /// RETURN: int, the unit of UTF-16 at the index 'i' of 'data'.
        private static int UnitAt(byte[] data, int i, bool bigF)
        {
            return bigF ? ((data[i] & 0xFF) << 8) | (data[i + 1] & 0xFF) : ((data[i + 1] & 0xFF) << 8) | (data[i] & 0xFF);
        }

        /// RETURN: Result, the empty document and the one fault that says why the
        ///          reading cannot be: of the kind READING, at no place.
        private static Result Refused(string file, string message)
        {
            return new Result(new ObjectNode(new Position(1, 1)), [new ParseFault(FaultKind.READING, file, null, message)]);
        }

        /// RETURN: ObjectNode, the SYMBOL TABLE of the text (README H-75): the keys of its
        ///         outermost 'given { }' block and the variants it declares, for
        ///         'Reading.Given' of another parse; null, the text states no 'given'
        ///         block and declares no variant.
        public static ObjectNode Givens(ObjectNode document)
        {
            ObjectNode block = document.privateKeys;
            if (block == null && document.variantList.Count == 0) return null;
            var table = new ObjectNode((block ?? document).Position) { privateKeys = block?.privateKeys, variantList = document.variantList };
            if (block != null) foreach (Entry entry in block.EntryList) table.Take(entry);
            return table;
        }

        /// RETURN: ObjectNode, a symbol table of 'valueDb' -- of strings, integers, floats,
        ///         bools, null, lists and dictionaries, in the dictionary's order -- every
        ///         node at 1:1. THROWS: ArgumentException, a value of another type.
        public static ObjectNode SymbolTable(IDictionary valueDb) => (ObjectNode)SymbolNode(valueDb, new Position(1, 1));

        private static Node SymbolNode(object value, Position position)
        {
            switch (value)
            {
                case IDictionary db:
                    var result = new ObjectNode(position);
                    foreach (DictionaryEntry e in db) result.Take(new Entry(Convert.ToString(e.Key, CultureInfo.InvariantCulture), position, SymbolNode(e.Value, position)));
                    return result;
                case null or string or bool or long or double: return new ScalarNode(value, position);
                case int or short or sbyte or byte or ushort or uint: return new ScalarNode(Convert.ToInt64(value, CultureInfo.InvariantCulture), position);
                case float x:          return new ScalarNode((double)x, position);
                case IEnumerable list: return new ListNode(list.Cast<object>().Select(v => SymbolNode(v, position)).ToList(), position);
            }
            throw new ArgumentException("a symbol table holds no " + value.GetType().Name);
        }


        /// RETURN: bool, 'what' stands in 'text' at the index 'i'.
        private static bool StandsAt(string text, string what, int i) => i <= text.Length && string.CompareOrdinal(text, i, what, 0, what.Length) == 0;

        /// RETURN: int, the characters (code points) of 'text' from the index 'i' up to 'end'.
        private static int CodePointCount(string text, int i, int end)
        {
            int n = end - i;
            for (; i + 1 < end; ++i) if (char.IsHighSurrogate(text[i]) && char.IsLowSurrogate(text[i + 1])) { n -= 1; ++i; }
            return n;
        }

        /// RETURN: string, the whole character (code point) of 'text' at the index 'i'.
        private static string CharacterAt(string text, int i) => char.IsSurrogatePair(text, i) ? text.Substring(i, 2) : text[i].ToString();


        /// RETURN: string, the namespace of the variant 'name': what stands before
        ///          its last dot; all of it, where it has none.
        private static string NamespaceOf(string name) { return name.Contains(".") ? name[..name.LastIndexOf('.')] : name; }

        /// A place of the text to come back to.
        internal sealed record Place(int ILine, int ICol);

        /// A section around a place: its variant, and whether it applies.
        internal sealed record Around(string Word, bool Applies);

        /// Where the entry of a section that applies stands: its place, the path of
        ///  the section's body, how deep it is, the sections around it.
        internal sealed record Pick(Place Place, int BodyPath, double Depth, List<Around> Context, Cell Cell);

        /// THE ENTRY READ IS A CELL OF A FOLDED TABLE: its key stands in the table's
        ///  head, 'key', written in quotes or not. All else about it is an entry's
        ///  affair, a variant that adapts it included (README H-86).
        internal sealed record Cell(string Key, bool QuotedF);

        /// THE ENTRIES READ ARE THE ROWS OF A FOLDED TABLE: 'cellList' holds a Cell
        ///  per column, null for a column whose name is a fault; 'faultF', the head
        ///  holds one: no row is held to its count. 'listF', the rows stand in a
        ///  list, without names. 'rowSet', the path of each row read.
        internal sealed class Rows
        {
            internal List<Cell>   cellList;
            internal bool      faultF, listF;
            internal HashSet<int> rowSet = new();
            internal Rows(List<Cell> cellList, bool faultF, bool listF) { this.cellList = cellList; this.faultF = faultF; this.listF = listF; }
        }

        /// A member's name below an object's path; it begins with what it is: 'k' a
        ///  key, 'i' a list's index, 'g' the 'given' block, '@' a section.
        internal sealed record PathName(int Path, string Name);

        /// What a parse for the variants 'nameSet' knows: for every member that a
        ///  section applying states a value of, the entry of the deepest -- found in
        ///  the first reading, standing in the second ('applyF').
        internal sealed class Variation
        {
            internal SortedSet<string>         nameSet;
            internal bool                      applyF  = false;
            internal Dictionary<int, Pick>     pickDb  = new();
            internal HashSet<int>           applied = new();
            internal Dictionary<PathName, int> pathDb  = new();     // both readings'
            internal Variation(SortedSet<string> nameSet) { this.nameSet = nameSet; }
        }

        /// THE OBJECTS AROUND A PLACE, innermost first: where a name of '$"..."',
        ///  '!{ ... }' or '~[ ... ]' is looked up (intend/61), then the symbol tables
        ///  handed in ('handedF'). A chain, not a list copied per level: a level
        ///  costs one link. With 'selfKey', no object: the entry of a section read
        ///  for that key -- '{selfKey}' names its general value 'node'; null, none
        ///  stands above.
        internal sealed record Scope(Node Node, Scope Outer, string SelfKey, bool HandedF)
        {
            internal Scope(ObjectNode stated, Scope outer) : this(stated, outer, null, false) {}
        }

        /// RETURN: nothing; what follows an entry on its line is checked -- the
        ///          entry began on line 'lineBefore'.
        private static void AfterEntry(Cursor cursor, string file, Collection<ParseFault> faultList, int lineBefore)
        {
            if (cursor.iCol == 0 && cursor.iLine > lineBefore) return;   // it left its line already
            if (cursor.iLine >= cursor.lineN) return;
            /* A '}' BEHIND A VALUE is no separator's business: it closes this
             * object, or the body says "unmatched '}'" itself.                  */
            string found = RestOfLineFree(cursor, "}");
            if (StepForeign(cursor, file, faultList))
            {
                if (RestOfLineFree(cursor, "}") != null) cursor.SkipEntry("}");
            }
            else if (found != null)
            {
                SeparatorFault(cursor, file, faultList, "a value", found);
                cursor.SkipEntry("}");
            }
            if (cursor.mute == 0) cursor.foreignLine = -1;
        }

        /// The object whose sections stand here, and its path; the object is null
        ///  for an object in a section.
        internal sealed record Owner(ObjectNode Target, int Path);

        /// A section being read -- or an object inside one, which adapts the members
        ///  of the general object of its name. 'recordF': it applies, and its entries
        ///  are picked.
        internal sealed record Section(int OwnerPath, ObjectNode Body, int BodyPath, double Depth, List<Around> Context, bool RecordF);

        /// THE SECTIONS OF ONE LEVEL: the first of them, and every one (H-71).
        internal sealed class Level
        {
            internal string                          first = null;
            internal Dictionary<string, LevelSection> sectionDb = new();
        }
        internal sealed record LevelSection(Place Place, int Path, string RelatedTo);

        /// A key a section states, checked when the text is read (H-73).
        internal sealed record Pending(int Path, string Key, bool ObjectF, Position Position);

        /// ONE READING OF A TEXT.
        ///
        ///  THE PARSE KEEPS ITS OWN STACK (python hwucon, ruled 2026-12-20: "a
        ///  'stack' instead of recursion ... so that I would not rely on the call
        ///  stack size"): what is left to do lies on the heap, innermost last. A
        ///  method that needs something read first says 'after(read, rest)' and
        ///  returns: 'read' runs next, and 'rest' takes what it left in 'done'.
        ///  MEASURED before: 1000 nested objects threw StackOverflowError.
        internal sealed class Pass
        {
            internal Cursor                    cursor;
            internal string                    file;
            internal Reading                   reading;
            internal Variation                 vary;                       // null, read for no variant
            internal List<Action<Node>> stack     = new();
            internal Node                            done      = null;
            internal Collection<ParseFault>          faultList;
            internal Collection<ParseFault>                faults;                     // where faults are said; a list nobody reads, else
            internal Scope                           handed    = null;
            internal List<string>               declared    = new();       // each once, in the order declared
            internal HashSet<string>               ownDeclared = new();
            internal bool                         declaredF = false;          // the text declared its own
            //  What the objects state GENERALLY -- what a variant may adapt (H-73):
            //  member path -> true for an object, false for a value.
            internal Dictionary<int, bool>     generalKind = new();
            internal List<Pending>             pending     = new();
            internal Dictionary<PathName, int>    pathDb;                     // AN OBJECT'S PATH IS A NUMBER
            internal int                             discard   = 0;              // > 0: a statement read into nothing
            internal Scope                           selfValue = null;           // the general value of the key an entry is read in the place of
            internal List<Around>                    around    = new();      // THE SECTIONS AROUND, outermost first

            internal Pass(List<SourceLine> lineList, string file, Reading reading, Variation vary)
            {
                this.cursor  = new Cursor(lineList);
                this.faultList = new FaultRoom(cursor, reading.FaultMax);
                this.faults  = faultList;
                this.file    = file;
                this.reading = reading;
                this.vary    = vary;
                this.pathDb  = vary == null ? new() : vary.pathDb;
                for (int i = reading.Given.Count - 1; i >= 0; --i)
                {
                    ObjectNode table = reading.Given[i];
                    if (table.EntryList.Count == 0 && table.privateKeys == null) continue;   // a declaration of variants alone
                    handed = new Scope(table, handed, null, true);
                }
                foreach (ObjectNode table in reading.Given) foreach (string name in table.variantList) Declare(name);
            }

            /// RETURN: Result, the document -- every entry up to the text's end -- and
            ///          every fault.
            internal Result Result()
            {
                ObjectNode document = new ObjectNode(cursor.Position);
                Body(document, null, handed, 0, new Owner(document, 0), null);
                while (stack.Count > 0)
                {
                    Action<Node> next = stack[^1];
                    stack.RemoveAt(stack.Count - 1);
                    next(done);
                }
                document.variantList = declared.ToList();
                CheckAdapted();
                //  THE ROOM FOR FAULTS IS FULL: what stands is of a text cut short.
                if (cursor.stoppedF) return new Result(new ObjectNode(new Position(1, 1)), faultList);
                return new Result(document, faultList);
            }

            /// RETURN: nothing; the variant 'name' is declared, where it is not yet.
            internal void Declare(string name) { if (!declared.Contains(name)) declared.Add(name); }

            /// RETURN: nothing; 'read' runs next, then 'rest' with what it read.
            internal void After(Action read, Action<Node> rest) { stack.Add(rest); stack.Add(_ => read()); }

            /// RETURN: nothing; a syntax fault is said at 'position'.
            internal void Fault(Position position, string message) { faults.Add(new ParseFault(FaultKind.SYNTAX, file, position, message)); }

            /// RETURN: int, the path of the member 'name' of the object at 'path'
            ///          ('PathName').
            internal int Child(int path, string name)
            {
                var member = new PathName(path, name);
                if (!pathDb.TryGetValue(member, out int number)) pathDb[member] = number = pathDb.Count + 1;
                return number;
            }

            /// RETURN: nothing; the entries up to 'terminator' ("}", or null, the
            ///          text's end) are read into 'node', which is what is 'done'.
            ///          'outer' are the objects around it, 'path' names the body from
            ///          the document, 'owner' is whose sections stand here, 'section'
            ///          the section the body is of (null: none).
            internal void Body(ObjectNode node, string terminator, Scope outer, int path, Owner owner, Section section)
            {
                Body(node, terminator, outer, path, owner, section, null);
            }

            /// RETURN: nothing; as 'body' -- 'rows': the entries are the rows of that
            ///          folded table (null: none).
            internal void Body(ObjectNode node, string terminator, Scope outer, int path, Owner owner, Section section, Rows rows)
            {
                BodyGoesOn(node, terminator, new Scope(node, outer), path, owner, section, new Level(), rows);
            }

            internal void BodyGoesOn(ObjectNode node, string terminator, Scope scope, int path, Owner owner, Section section,
                                    Level level, Rows rows)
            {
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, faults)) continue;
                    if (cursor.AtEnd())
                    {
                        if (terminator != null) Fault(cursor.Position, "unterminated object: '" + terminator + "' missing");
                        done = node;
                        return;
                    }
                    string c = cursor.Peek();
                    if (c == terminator) { cursor.Skip(1); done = node; return; }
                    if (c != "}") break;
                    Fault(cursor.Position, "unmatched '}'");
                    cursor.Skip(1);
                }
                int line = cursor.iLine;
                After(() => {
                          if (section == null) Entry(node, scope, path, null, owner, level, rows);
                          else                 SectionEntry(section, scope, path, owner, level, rows);
                      },
                      _ => {
                          AfterEntry(cursor, file, faults, line);
                          BodyGoesOn(node, terminator, scope, path, owner, section, level, rows);
                      });
            }

            /// RETURN: nothing; one entry of 'section' is read into its body, and its
            ///          key noted, to be checked against what the object states
            ///          ('checkAdapted'). ITS FAULTS ARE SAID HERE, in every reading.
            ///          In the first, a value of a section that applies is PICKED for
            ///          its key where no deeper section picks one.
            internal void SectionEntry(Section section, Scope scope, int path, Owner owner, Level level, object form)
            {
                Place      begin = cursor.Saved();
                ObjectNode body  = section.Body;
                Cell       cell  = form is Cell c ? c : null;
                string     key   = cell != null ? cell.Key : PeekedKey();
                bool    bareF = cell != null ? !cell.QuotedF : cursor.Peek() != "\"";
                //  ONE MISTAKE, ONE FAULT: a key stated twice in the section, a path
                //  ('a.b') or 'given' -- refused as written -- is not checked too.
                if (key != null && cursor.mute == 0 && body.Get(key) == null && !(bareF && (key.Contains(".") || key == "given")))
                    pending.Add(new Pending(section.OwnerPath, key, PeekedObjectF(form), cursor.Position));
                int n = body.EntryList.Count;
                After(() => Entry(body, scope, path, section, owner, level, form),
                      _ => {
                          if (!section.RecordF || body.EntryList.Count <= n) return;
                          Entry last = body.EntryList[body.EntryList.Count - 1];
                          if (last.Node is ObjectNode) return;
                          int member = Child(section.OwnerPath, "k" + last.Key);
                              if (!vary.pickDb.TryGetValue(member, out Pick standing) || standing.Depth < section.Depth)
                                  vary.pickDb[member] = new Pick(begin, section.BodyPath, section.Depth, section.Context, cell);
                      });
            }

            /// RETURN: string, the key that begins at the cursor; null, none does. The
            ///          cursor stays.
            internal string PeekedKey()
            {
                if (cursor.Peek() == "@") return null;
                Place  place = cursor.Saved();
                string key   = ParseKey(cursor, file, new());
                //  A key that a foreign character parts from no binder is none: the
                //  entry says that alone (H-83).
                int k = GapEnd(cursor.text, cursor.iCol);
                if (key != null && k != BlankEnd(cursor.text, cursor.iCol)
                    && (k >= cursor.text.Length || ":{".IndexOf(cursor.text[k]) < 0)) key = null;
                cursor.Restore(place);
                return key;
            }

            /// RETURN: bool, the entry at the cursor holds an object ('k { }',
            ///          'k: { }', a table 'k [ ... ] { }', a row of one). The cursor
            ///          stays. 'form': as 'entry' takes it.
            internal bool PeekedObjectF(object form)
            {
                if (form is Rows) return true;
                if (form is Cell) return cursor.Peek() == "{";
                Place place = cursor.Saved();
                ParseKey(cursor, file, new());
                cursor.iCol = GapEnd(cursor.text, cursor.iCol);
                if (cursor.Peek() == "[") ParseHead("", new());
                if (cursor.Peek() == ":") { cursor.Skip(1); cursor.iCol = GapEnd(cursor.text, cursor.iCol); }
                bool objectF = cursor.Peek() == "{";
                cursor.Restore(place);
                return objectF;
            }

            /// RETURN: nothing. A VARIANT ADAPTS WHAT STANDS (ruled 2026-12-21, README
            ///          H-73): every key a section states must be stated by its object
            ///          generally, an object as an object and a value as a value; a
            ///          fault each, else -- the same in every reading.
            internal void CheckAdapted()
            {
                HashSet<int> refused = new();        // paths below a key refused: no second fault there
                                foreach (Pending p in pending.OrderBy(p => p.Position.Line).ThenBy(p => p.Position.Column))
                {
                    int member = Child(p.Path, "k" + p.Key);
                    if (refused.Contains(p.Path)) { if (p.ObjectF) refused.Add(member); continue; }
                    bool? kind = generalKind.TryGetValue(member, out bool objectF) ? objectF : null;
                    if (p.ObjectF && kind != true) refused.Add(member);
                    if (kind == null)
                        Fault(p.Position, "'" + p.Key + "': the object states no '" + p.Key + "'; a variant adapts what stands");
                    else if (kind == true && !p.ObjectF)
                        Fault(p.Position, "'" + p.Key + "' is an object; a variant adapts its members: '" + p.Key + " { ... }'");
                    else if (kind == false && p.ObjectF)
                        Fault(p.Position, "'" + p.Key + "' is a value, not an object; a variant replaces it as a value");
                }
            }

            /// RETURN: nothing; one 'key: value' pair -- or a variant section, or the
            ///          declaration 'variants [ ... ]' -- is read into 'object', whose
            ///          path is 'path'; faults recover at the next line. 'section' is
            ///          the one the entry stands in directly, 'owner' whose sections
            ///          stand here, 'level' the sections of this level.
            internal void Entry(ObjectNode target, Scope scope, int path, Section section, Owner owner, Level level)
            {
                Entry(target, scope, path, section, owner, level, null);
            }

            /// RETURN: nothing; as 'entry' -- 'form': a Cell, the entry is a cell of a
            ///          folded table and begins with its value; a Rows, it is a row of
            ///          one; null, any other.
            internal void Entry(ObjectNode target, Scope scope, int path, Section section, Owner owner, Level level, object form)
            {
                Cell cell = form is Cell c ? c : null;
                Rows rows = form is Rows w ? w : null;
                if (cursor.Peek() == "@" && cell == null)
                {
                    if (rows != null) RefusedSection(rows);
                    else              Section(owner, path, level, scope);
                    return;
                }
                Place    begin       = cursor.Saved();
                Position keyPosition = cursor.Position;
                bool  quotedF     = cell != null ? cell.QuotedF : cursor.Peek() == "\"";
                int      keyCol      = cursor.iCol;
                string   key         = cell != null ? cell.Key : ParseKey(cursor, file, faults);
                if (key == null) { cursor.SkipEntry("}"); return; }
                if (!quotedF && key == "include")
                {
                    //  'include' BARE IS REFUSED, IN QUOTES IT IS A KEY (2026-12-20).
                    faults.Add(new ParseFault(FaultKind.REFUSED, file, keyPosition,
                                              "'include' is not supported: a specification refers to nothing outside its file; a key of that name carries quotes: \"include\""));
                    cursor.SkipEntry("}");
                    return;
                }
                //  Blanks only: a comment between a key and its binder leaves the
                //  key without one.
                //  A cell stands where its value begins; no binder is looked for.
                if (cell == null) cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                //  A FOREIGN CHARACTER IS NAMED AND STEPPED OVER: where the binder
                //  stands behind it, the entry is read on (README H-83).
                if (cell == null && StepForeign(cursor, file, faults) && cursor.Peek() != ":" && cursor.Peek() != "{"
                    && !(cursor.Peek() == "[" && (quotedF || key != "given")))
                {
                    cursor.SkipEntry("}");
                    return;
                }
                if (!quotedF && key == "variants")
                {
                    Declaration(keyPosition, path == 0 && section == null && around.Count == 0 && discard == 0);
                    return;
                }
                //  A FOLDED TABLE (README H-85): the columns stand behind the key.
                Rows head = null;
                if (rows != null)
                {
                    if (cursor.Peek() != ":")
                    {
                        Fault(cursor.Position, "a row of a table is written '" + (quotedF ? "\"" + key + "\"" : key) + ": [ ... ]'");
                        SkipBlock("}");
                        return;
                    }
                }
                else if (cell == null && cursor.Peek() == "[" && (quotedF || key != "given"))
                {
                    head = ParseHead(key, faults);
                    if (head == null) { cursor.SkipEntry("}"); return; }
                }
                if (cell == null && !BoundF(cursor, key, keyCol, file, faults)) return;
                if (rows != null && cursor.Peek() != "[")
                {
                    Fault(cursor.Position, "a row of a table is written '[ ... ]', a cell per column");
                    SkipBlock("}");
                    return;
                }
                //  A DOT IN A BARE KEY IS A PATH, as in HOCON (intend/61 o-10): a key
                //  in quotes is one key, dots and all.
                List<string> nameList = quotedF || key.IndexOf('.') < 0 ? new() { key } : key.Split('.').ToList();
                if (nameList.Contains(""))
                {
                    Fault(keyPosition, "'" + key + "' is no path: a name is missing beside a dot");
                    cursor.SkipEntry("}");
                    return;
                }
                int last = nameList.Count - 1;
                if (section != null && (last > 0 || (!quotedF && key == "given")))
                {
                    //  A SECTION ADAPTS ITS OBJECT MEMBER BY MEMBER, an object in it the
                    //  members of the object of that name: written as the object is.
                    Fault(keyPosition, last == 0 ? "'given' stands in no variant section"
                          : "a variant section states keys as its object does, not '" + key + "': '"
                            + string.Join(" { ", nameList.GetRange(0, last)) + " { " + nameList[last] + ": ... }'" + string.Concat(Enumerable.Repeat(" }", last - 1)));
                    cursor.SkipEntry("}");
                    return;
                }
                bool    generalF = section == null && cursor.mute == 0;
                bool    applyF   = vary != null && vary.applyF && discard == 0 && section == null;
                ObjectNode holder   = target;
                Scope      seen     = scope;
                int        member;
                for (int k = 0, at = path; ; ++k)
                {
                    bool givenF = !quotedF && nameList[k] == "given";
                    member = Child(at, givenF ? "g" : "k" + nameList[k]);
                    if (!givenF)
                    {
                        if (generalF && k < last) generalKind[member] = true;
                        if (applyF && vary.pickDb.ContainsKey(member))
                        {
                            Overridden(begin, scope, path, holder, at, member, seen, nameList.GetRange(0, k + 1), form);
                            return;
                        }
                    }
                    if (k == last) break;
                    holder = MemberObject(holder, nameList[k], quotedF, key, keyPosition, file, faults);
                    if (holder == null) { cursor.SkipEntry("}"); return; }
                    seen = new Scope(holder, seen);
                    at   = member;
                }
                Stated(holder, nameList[last], key, quotedF, keyPosition, seen, member, section, owner, generalF, cell, rows, head);
            }

            /// RETURN: nothing; the value of 'name' -- a member of 'object', at the path
            ///          'member' -- is read and entered. The cursor stands before it.
            internal void Stated(ObjectNode target, string name, string key, bool quotedF, Position keyPosition, Scope scope,
                                int member, Section section, Owner owner, bool generalF, Cell cell, Rows rows, Rows head)
            {
                //  AN OBJECT, HOWEVER IT IS WRITTEN: '{ }', a table of named rows, a row.
                bool braceF = cursor.Peek() == "{" || rows != null;
                if (!quotedF && name == "given")
                {
                    //  THE AUTHOR'S OWN KEYS (intend/61 o-7): seen by the templates and
                    //  expressions below, part of no result.
                    if (cursor.Peek() != "{")
                    {
                        After(() => Value(false, scope, 0),
                              _ => Fault(keyPosition, "'given' holds the keys that templates and expressions name; it is written 'given { ... }'"));
                        return;
                    }
                    if (target.privateKeys == null) target.privateKeys = new ObjectNode(keyPosition);
                    cursor.Skip(1);
                    Body(target.privateKeys, "}", scope, member, new Owner(target.privateKeys, member), null);
                    return;
                }
                Entry      standing = target.Get(name);
                ObjectNode stands   = standing != null && standing.Node is ObjectNode o ? o : null;
                Action<Node> enter = node => {
                    if (standing != null) Fault(keyPosition, "duplicate key '" + key + "'; the first stands, this one is refused");
                    else                  target.Take(new Entry(name, keyPosition, node));
                };
                Scope seen = scope;
                if (section != null)
                {
                    seen      = new Scope(GeneralValue(name, owner, scope), scope, name, false);
                    selfValue = null;
                }
                if (rows != null && discard == 0 && !rows.rowSet.Add(member))
                {
                    //  ONE MISTAKE, ONE FAULT: a row stated twice is refused whole.
                    Fault(keyPosition, "duplicate key '" + key + "'; the first stands, this one is refused");
                    SkipBlock("}");
                    return;
                }
                if (section != null && braceF)
                {
                    //  AN OBJECT IN A SECTION ADAPTS THE MEMBERS of the general object of
                    //  its name (ruled 2026-12-21): read as a section of that object.
                    cursor.Skip(1);
                    ObjectNode into  = stands != null ? stands : new ObjectNode(keyPosition);
                    Section    inner = new Section(Child(section.OwnerPath, "k" + name), into, member, section.Depth, section.Context, section.RecordF);
                    Scope      inside = seen;
                    After(() => {
                              if (rows != null) Row(rows, into, inside, member, new Owner(null, inner.OwnerPath), inner);
                              else              Body(into, "}", inside, member, new Owner(null, inner.OwnerPath), inner, head);
                          },
                          _ => { if (stands != into) enter(into); });
                    return;
                }
                if (generalF) generalKind[member] = braceF || stands != null;
                if (braceF && stands != null)
                {
                    //  FURTHER MEMBERS OF AN OBJECT THAT STANDS: described, not merged.
                    cursor.Skip(1);
                    if (rows != null) Row(rows, stands, seen, member, new Owner(stands, member), null);
                    else              Body(stands, "}", seen, member, new Owner(stands, member), null, head);
                    return;
                }
                Scope at = seen;
                After(() => {
                          if (head != null && !braceF) RowList(head, at, member);
                          else if (head != null || rows != null)
                          {
                              cursor.Skip(1);
                              ObjectNode node = new ObjectNode(cursor.Position);
                              if (rows != null) Row(rows, node, at, member, new Owner(node, member), null);
                              else              Body(node, "}", at, member, new Owner(node, member), null, head);
                          }
                          else Value(cell != null, at, member);
                      },
                      node => {
                          if (node == null) return;              // the value parser has recovered already
                          if (generalF) generalKind[member] = node is ObjectNode;
                          enter(node);
                      });
            }

            /* ---------------------------------------------------- folded tables */
            /// RETURN: Rows, the columns of the folded table 'key'; the cursor stands
            ///          on the '{' or ':' that opens its rows. null, no table stands
            ///          here (fault recorded in 'said'). A column is a key, written as
            ///          a key. A COLUMN THAT IS NONE is a fault, and the rows are read
            ///          all the same: one mistake, one fault.
            internal Rows ParseHead(string key, Collection<ParseFault> said)
            {
                Collection<ParseFault>   foundList  = new();   // said only where rows follow: '[ 1, 2 ]' behind
                List<Cell>         cellList   = new();   // a key is a list whose ':' was forgotten
                List<List<string>> columnList = new();   // name, then path, of every column that is one
                cursor.Skip(1);
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, foundList)) continue;
                    if (cursor.AtEnd())
                    {
                        said.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position, "unterminated columns of '" + key + "': ']' missing"));
                        return null;
                    }
                    if (cursor.Peek() == "]") { cursor.Skip(1); break; }
                    Position position = cursor.Position;
                    bool  quotedF  = cursor.Peek() == "\"";
                    string   name     = ParseKey(cursor, file, foundList);
                    if (name == null) { cellList.Add(null); cursor.SkipEntry("]"); continue; }
                    string found = RestOfLineFree(cursor, "]");
                    if (StepForeign(cursor, file, foundList))
                    {
                        if (RestOfLineFree(cursor, "]") != null) cursor.SkipUnquoted();
                    }
                    else if (found != null)
                    {
                        cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                        foundList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                                     "after a column stands ',' or the line's end, not " + WhatItIs(found)));
                        cursor.SkipUnquoted();
                    }
                    List<string> namePath = quotedF ? new() { name } : name.Split('.').ToList();
                    string       message  = ColumnRefused(name, namePath, quotedF, columnList);
                    if (message != null) foundList.Add(new ParseFault(FaultKind.SYNTAX, file, position, message));
                    cellList.Add(message == null ? new Cell(name, quotedF) : null);
                }
                string text = cursor.text;
                int    k    = cursor.iCol = BlankEnd(text, cursor.iCol);
                if (k < text.Length && text[k] == ':')      k = BlankEnd(text, k + 1);
                else if (k < text.Length && text[k] == '[') k = text.Length;
                if (k >= text.Length || (text[k] != '{' && text[k] != '['))
                {
                    said.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                            "behind the columns of '" + key + "' stand its rows, '{' or ': ['; a list is written '" + key + ": [ ... ]'"));
                    return null;
                }
                if (cellList.Count == 0) foundList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position, "a table has a column"));
                foreach (ParseFault fault in foundList) said.Add(fault);
                return new Rows(cellList, foundList.Count > 0, text[k] == '[');
            }

            /// RETURN: bool, the path 'shorter' is the beginning of the path
            ///          'longer', or the whole of it.
            internal bool Begins(List<string> longer, List<string> shorter)
            {
                return shorter.Count <= longer.Count && longer.Take(shorter.Count).SequenceEqual(shorter);
            }

            /// RETURN: string, why the key 'name', the path 'namePath', is no column
            ///          beside those of 'columnList' -- the name, then the path, of
            ///          each; null, it is one, and 'columnList' has taken it.
            internal string ColumnRefused(string name, List<string> namePath, bool quotedF, List<List<string>> columnList)
            {
                if (!quotedF && namePath[0] is "given" or "variants" or "include")
                    return "'" + name + "' is no column; a key of that name carries quotes: \"" + name + "\"";
                if (namePath.Contains("")) return "'" + name + "' is no path: a name is missing beside a dot";
                List<string> other = null;
                foreach (List<string> each in columnList)
                {
                    List<string> path = each.GetRange(1, each.Count - 1);
                    if (path.SequenceEqual(namePath)) return "column '" + name + "' stands twice";
                    //  THE FIRST COLUMN THAT LEADS THROUGH ITS PATH ...
                    if (other == null && Begins(path, namePath)) other = each;
                }
                if (other == null)
                    //  ... or, where none does, the one whose path is the shortest
                    //  beginning of it.
                    foreach (List<string> each in columnList)
                        if (Begins(namePath, each.GetRange(1, each.Count - 1)) && (other == null || each.Count < other.Count)) other = each;
                if (other != null) return "column '" + name + "' and column '" + other[0] + "' state the same member";
                List<string> column = new();
                column.Add(name);
                column.AddRange(namePath);
                columnList.Add(column);
                return null;
            }

            /// RETURN: nothing; the rows of a folded table up to ']', an object each,
            ///          are the ListNode 'done'. The cursor stands on the '['.
            internal void RowList(Rows rows, Scope scope, int path)
            {
                Position position = cursor.Position;
                cursor.Skip(1);
                RowListGoesOn(rows, position, new(), scope, path);
            }

            internal void RowListGoesOn(Rows rows, Position position, List<Node> rowList, Scope scope, int path)
            {
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, faults)) continue;
                    if (cursor.AtEnd() || cursor.Peek() == "}")
                    {
                        Fault(cursor.Position, "unterminated table: ']' missing" + (cursor.AtEnd() ? "" : " before '}'"));
                        break;
                    }
                    if (cursor.Peek() == "]") { cursor.Skip(1); break; }
                    if (cursor.Peek() == "@") { RefusedSection(rows); continue; }
                    if (cursor.Peek() != "[")
                    {
                        Fault(cursor.Position, "a row of a table is written '[ ... ]', a cell per column");
                        SkipBlock("]");
                        continue;
                    }
                    cursor.Skip(1);
                    int        line    = cursor.iLine;
                    ObjectNode node    = new ObjectNode(cursor.Position);
                    int        rowPath = Child(path, "i" + rowList.Count);
                    After(() => Row(rows, node, scope, rowPath, new Owner(node, rowPath), null),
                          read => {
                              rowList.Add(read);
                              if (cursor.iLine < cursor.lineN && !(cursor.iCol == 0 && cursor.iLine > line))
                              {
                                  string found = RestOfLineFree(cursor, "]");
                                  if (found != null && found != "}" && !ForeignF(cursor.text, BlankEnd(cursor.text, cursor.iCol)))
                                  {
                                      cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                                      Fault(cursor.Position, "after a row stands ',' or the line's end, not " + WhatItIs(found));
                                      cursor.SkipUnquoted();
                                  }
                              }
                              RowListGoesOn(rows, position, rowList, scope, path);
                          });
                    return;
                }
                done = new ListNode((rowList), position);
            }

            /// RETURN: nothing; the cells up to ']' are read as the members of 'node'
            ///          that the columns name; 'node' is what is 'done'. The cursor
            ///          stands behind the '['. A CELL IS READ BY 'entry', its column as
            ///          the key: only so does a variant reach it (README H-86).
            ///          'owner', 'section': as 'body' takes them.
            internal void Row(Rows rows, ObjectNode node, Scope outer, int path, Owner owner, Section section)
            {
                Position at = cursor.Position;
                //  state: the cells read; 1, the count is not held against the row;
                //  the line of the cell read last.
                RowGoesOn(rows, node, new Position(at.Line, at.Column - 1), new Scope(node, outer), path, owner, section, new Level(),
                          new int[] { 0, rows.faultF ? 1 : 0, cursor.iLine });
            }

            internal void RowGoesOn(Rows rows, ObjectNode node, Position begin, Scope scope, int path, Owner owner, Section section,
                                   Level level, int[] state)
            {
                List<Cell> cellList = rows.cellList;
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, faults)) continue;
                    if (cursor.Peek() == "]") { cursor.Skip(1); break; }
                    bool lostF = cursor.iLine > state[2] && RowBegins(state[1] != 0 || state[0] >= cellList.Count);
                    if (cursor.AtEnd() || cursor.Peek() == "}" || lostF)
                    {
                        //  THE NEXT ROW, or what holds the table, begins: the ']' is
                        //  missing -- said once, and never where a fault ate it.
                        if (!(lostF && state[1] != 0 && !rows.faultF)) Fault(begin, "unterminated row: ']' missing");
                        if (lostF) cursor.Restore(new Place(cursor.iLine, 0));
                        state[1] = 1;
                        break;
                    }
                    Collection<ParseFault> said   = faults;
                    int              faultN = said.Count;
                    Place            before = cursor.Saved();
                    state[2] = cursor.iLine;
                    Cell     cell = state[0] < cellList.Count ? cellList[state[0]] : null;
                    Action read = () => {
                        state[0] += 1;
                        if (cursor.Saved() == before) cursor.Skip(1);
                        else if (said.Count == faultN && cursor.iLine < cursor.lineN)
                        {
                            string found = RestOfLineFree(cursor, "]");
                            if (StepForeign(cursor, file, faults))
                            {
                                string again = RestOfLineFree(cursor, "]");
                                if (again != null && again != "}") cursor.SkipUnquoted();
                            }
                            else if (found != null && found != "}")
                            {
                                cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                                Fault(cursor.Position, "after a cell stands ',' or the line's end, not " + WhatItIs(found));
                                cursor.SkipUnquoted();
                            }
                        }
                        if (said.Count > faultN) state[1] = 1;
                    };
                    if (cursor.Peek() == "@") { RefusedSection(rows); read(); continue; }
                    if (cell == null)
                    {
                        if (state[0] >= cellList.Count && state[1] == 0)
                            Fault(cursor.Position, "the row has more cells than the table columns (" + cellList.Count + ")");
                        faults = new();
                        After(() => Value(true, scope, 0),
                              _ => { faults = said; read(); RowGoesOn(rows, node, begin, scope, path, owner, section, level, state); });
                        return;
                    }
                    After(() => {
                              if (section == null) Entry(node, scope, path, null, owner, level, cell);
                              else                 SectionEntry(section, scope, path, owner, level, cell);
                          },
                          _ => { read(); RowGoesOn(rows, node, begin, scope, path, owner, section, level, state); });
                    return;
                }
                if (state[0] < cellList.Count && state[1] == 0)
                {
                    List<string> lacking = new();
                    foreach (Cell cell in cellList.GetRange(state[0], cellList.Count - state[0])) lacking.Add("'" + cell.Key + "'");
                    Fault(begin, "the row lacks " + string.Join(", ", lacking) + "; a cell that holds nothing is written 'null'");
                }
                done = node;
            }

            /// RETURN: bool, what begins at the cursor is the table's next row and
            ///          no cell: 'key: [' -- or a bare '[' where 'bareF' says that no
            ///          cell is due: behind a fault, behind the last column. The cursor
            ///          stays.
            internal bool RowBegins(bool bareF)
            {
                string c = cursor.Peek();
                if (c == "[") return bareF;
                if (c.Length == 0 || c == "\n" || "]}@$!~{".Contains(c)) return false;
                Place  place = cursor.Saved();
                string key   = ParseKey(cursor, file, new());
                string text  = cursor.text;
                int    k     = BlankEnd(text, cursor.iCol);
                cursor.Restore(place);
                if (key == null || k >= text.Length || text[k] != ':') return false;
                k = BlankEnd(text, k + 1);
                return k < text.Length && text[k] == '[';
            }

            internal static readonly Regex SECTION_NAMED_RE = new("\\G@[A-Z0-9_.]*");

            /// RETURN: nothing. A variant section stands inside the folded table of
            ///          'rows': a fault that names the form that adapts it, and the
            ///          section is stepped over (README H-86).
            internal void RefusedSection(Rows rows)
            {
                Match match = SECTION_NAMED_RE.Match(cursor.text, cursor.iCol);
                string  named = match.Success ? match.Value : "@";
                Fault(cursor.Position, "a table holds rows only; a variant adapts "
                      + (rows.listF ? "the list of rows from outside, as a whole: '" + named + " { <table> [ ... ]: [ ... ] }'"
                                    : "a cell from outside: '" + named + " { <table> { <row> { <column>: ... } } }'"));
                SkipBlock("}]");
            }

            /// RETURN: nothing. Steps over what is left of a faulty entry as
            ///          'skipEntry' does -- and over the '{ }' and '[ ]' it opens, over
            ///          as many lines as they take, texts and comments passed over.
            internal void SkipBlock(string closerSet)
            {
                int depth = 0;
                while (!cursor.AtEnd())
                {
                    string text = cursor.text;
                    int    k    = cursor.iCol, n = text.Length;
                    while (k < n)
                    {
                        char c = text[k];
                        if (c == '"') { for (++k; k < n && text[k] != '"'; k += text[k] == '\\' ? 2 : 1) {} }
                        else if (c == '#' || StandsAt(text, "//", k)) break;
                        else if (c == '{' || c == '[') ++depth;
                        else if (c == '}' || c == ']')
                        {
                            if (depth == 0 && closerSet.IndexOf(c) >= 0) { cursor.iCol = k; return; }
                            --depth;
                        }
                        else if (c == ',' && depth <= 0) { cursor.iCol = k; return; }
                        ++k;
                    }
                    cursor.SkipLine();
                    if (depth <= 0) return;
                }
            }

            /// RETURN: Node, the value that '{name}' names in the section's entry for
            ///          'name' (ruled 2026-12-21): what the object states generally
            ///          ABOVE the section (H-23) -- or, where the entry is read in the
            ///          general key's place, the value standing there; null, none.
            internal Node GeneralValue(string name, Owner owner, Scope scope)
            {
                if (selfValue != null && selfValue.SelfKey == name) return selfValue.Node;
                ObjectNode stated = owner.Target;
                if (stated == null)
                {
                    //  An object in a section: its general object is the value the
                    //  enclosing entry names, the innermost in scope.
                    while (scope != null && scope.SelfKey == null) scope = scope.Outer;
                    if (scope != null && scope.Node is ObjectNode o) stated = o;
                }
                Entry entry = stated == null ? null : stated.Get(name);
                return entry == null ? null : entry.Node;
            }

            /// RETURN: nothing. The entry beginning at 'begin' states the member
            ///          'member' of 'object', at 'path', that a section applying
            ///          overrides: the statement is read into nothing -- its faults
            ///          remain faults -- and, where the member is stated the first time,
            ///          THE ENTRY OF THE DEEPEST SECTION THAT APPLIES IS READ HERE, with
            ///          the scope of this place: every relation below sees the variant's
            ///          value (README H-73). Its faults were said where the section
            ///          stands; here it is read without a word, '{name}' standing for
            ///          the general value.
            internal void Overridden(Place begin, Scope entryScope, int entryPath, ObjectNode target, int path, int member,
                                    Scope scope, List<string> nameList, object form)
            {
                cursor.Restore(begin);
                discard += 1;
                ObjectNode general = new ObjectNode(cursor.Position);
                After(() => Entry(general, entryScope, entryPath, null, new Owner(general, entryPath), new Level(), form), _ => {
                    discard -= 1;
                    if (!vary.applied.Add(member)) return;
                    //  THE GENERAL VALUE: the statement just read into nothing holds it,
                    //  perhaps down a path.
                    Node held = general;
                    foreach (string further in nameList)
                    {
                        Entry e = held is ObjectNode o ? o.Get(further) : null;
                        held = e == null ? null : e.Node;
                    }
                    Pick             pick    = vary.pickDb[member];
                    Place            behind  = cursor.Saved();
                    List<Around>     outer   = around;
                    Collection<ParseFault> loud    = faults;
                    Section          section = new Section(path, null, pick.BodyPath, pick.Depth, pick.Context, false);
                    cursor.Restore(pick.Place);
                    around    = pick.Context;
                    selfValue = new Scope(held, null, nameList[nameList.Count - 1], false);
                    faults    = new();
                    cursor.mute     += 1;
                    After(() => Entry(target, scope, pick.BodyPath, section, new Owner(target, path), new Level(), pick.Cell), _ => {
                        cursor.mute     -= 1;
                        faults    = loud;
                        selfValue = null;
                        around    = outer;
                        cursor.Restore(behind);
                    });
                });
            }

            /// RETURN: string, the variant named behind the '@' at the cursor, "" where
            ///          none is; it is stepped over, and the blanks behind it --
            ///          foreign characters too, behind the '@' only where it is no
            ///          relation's ('baseF'): 'sectionForeignF' is true then.
            internal bool sectionForeignF;
            internal string SectionWord(bool baseF)
            {
                cursor.Skip(1);
                if (!baseF && StepForeign(cursor, file, faults)) sectionForeignF = true;
                Match match = SECTION_PATH_RE.Match(cursor.text, Math.Min(cursor.iCol, cursor.text.Length));
                string  word  = match.Success ? match.Value : "";
                cursor.iCol = BlankEnd(cursor.text, cursor.iCol + word.Length);
                if (StepForeign(cursor, file, faults)) sectionForeignF = true;
                return word;
            }

            /// RETURN: string, what is wrong with a section for the variant 'word' at
            ///          this place; null, nothing.
            internal string SectionFault(string word, Level level)
            {
                if (word.Length == 0) return "'@' alone names no variant: a section is '@<NAMESPACE>.<VARIANT> { ... }'";
                string space = NamespaceOf(word);
                if (space == word)
                {
                    List<string> full = declared.Where(v => v.EndsWith("." + word, StringComparison.Ordinal)).Select(v => "'@" + v + "'").ToList();
                    return "'@" + word + "' names no variant: a section names a variant with its namespace, "
                           + (full.Count == 0 ? "'@<NAMESPACE>." + word + "'" : string.Join(" or ", full));
                }
                if (!declared.Contains(word))
                {
                    List<string> member = declared.Where(v => v.Contains(".") && NamespaceOf(v) == space).Select(v => "@" + v).ToList();
                    return "'@" + word + "' is not declared"
                           + (member.Count == 0 ? ": 'variants [ ... ]' above declares no namespace '" + space + "'"
                                               : "; '" + space + "' has " + string.Join(", ", member));
                }
                if (level.first != null && NamespaceOf(level.first) != space)
                    return "'@" + word + "' stands beside '@" + level.first + "': the sections of one level select within one namespace";
                if (level.sectionDb.ContainsKey(word)) return "'@" + word + "' stands twice at this level";
                for (int i = around.Count - 1; i >= 0; --i)
                {
                    string outer = around[i].Word;
                    if (outer.Split('.')[0] != word.Split('.')[0]) continue;
                    return word.StartsWith(outer + ".", StringComparison.Ordinal) ? null : "'@" + word + "' inside '@" + outer + "' can never apply";
                }
                return null;
            }

            /// RETURN: nothing; the variant section '@NAMESPACE.NAME { ... }' at the
            ///          cursor is read, at the level 'level' of the body 'path'; its
            ///          entries belong to 'owner'. It applies where its variant is read
            ///          for and every section around it applies; every section is read
            ///          for its faults in every reading (README H-70 .. H-74).
            internal void Section(Owner owner, int path, Level level, Scope scope)
            {
                Position position = cursor.Position, basePosition = null;
                sectionForeignF = false;
                string   word = SectionWord(false), relatedTo = null;
                //  A VARIANT RELATION (ruled 2026-12-21): '@OS.MACOS : @OS.BSD { ... }' --
                //  here MACOS reads as BSD does, and as its own entries say.
                if (cursor.Peek() == ":")
                {
                    cursor.Skip(1);
                    cursor.iCol  = BlankEnd(cursor.text, cursor.iCol);
                    if (StepForeign(cursor, file, faults)) sectionForeignF = true;
                    basePosition = cursor.Position;
                    relatedTo         = cursor.Peek() == "@" ? SectionWord(true) : "";
                }
                if (cursor.Peek() != "{")
                {
                    if (!sectionForeignF) Fault(cursor.Position, "a variant section is written '@" + (word.Length == 0 ? "<NAMESPACE>.<VARIANT>" : word) + " { ... }'");
                    cursor.SkipEntry("}");
                    return;
                }
                cursor.Skip(1);
                Place  place = cursor.Saved();
                string wrong = SectionFault(word, level);
                if (wrong != null) { Fault(position, wrong); relatedTo = null; }
                else if (relatedTo != null)
                {
                    string faulty = relatedTo.Length == 0 ? "'@" + word + " :' relates to a section: '@" + word + " : @<NAMESPACE>.<VARIANT> { ... }'"
                        : NamespaceOf(relatedTo) != NamespaceOf(word)
                        ? "'@" + relatedTo + "' lies in another namespace than '@" + word + "': a variant relates to one of its own namespace"
                        : !level.sectionDb.ContainsKey(relatedTo)
                        ? "'@" + word + " : @" + relatedTo + "': no section '@" + relatedTo + "' stands above at this level; a variant relates to one stated before it"
                        : null;
                    if (faulty != null) { Fault(basePosition, faulty); relatedTo = null; }
                }
                int bodyPath = Child(path, "@" + word);
                if (wrong == null)
                {
                    if (level.first == null) level.first = word;
                    level.sectionDb[word] = new LevelSection(place, bodyPath, relatedTo);
                    reading.seen.Add(word);
                }
                bool applies = wrong == null && vary != null && discard == 0 && vary.nameSet.Contains(word)
                                  && around.All(a => a.Applies);
                if (applies) reading.triggered.Add(word);
                List<Around> outer   = around;
                List<Around> context = new(around);
                context.Add(new Around(word, applies));
                around = (context);
                Action own = () => {
                    cursor.Restore(place);
                    ObjectNode body = new ObjectNode(position);
                    After(() => Body(body, "}", scope, bodyPath, owner,
                                     new Section(owner.Path, body, bodyPath, context.Count, context, applies && !vary.applyF)),
                          _ => around = outer);
                };
                if (applies && !vary.applyF) Related(relatedTo, 1, level, scope, owner, position, context, own);
                else                         own();
            }

            /// RETURN: nothing. THE SECTIONS 'base' RELATES TO, and it, apply here as
            ///          well, beneath the one that names them: read again in silence,
            ///          picking, each a step shallower than the one before; then 'rest'.
            internal void Related(string relatedTo, int k, Level level, Scope scope, Owner owner, Position position, List<Around> context,
                                 Action rest)
            {
                if (relatedTo == null) { rest(); return; }
                LevelSection     further = level.sectionDb[relatedTo];
                Collection<ParseFault> loud    = faults;
                cursor.Restore(further.Place);
                faults = new();
                cursor.mute  += 1;
                After(() => Body(new ObjectNode(position), "}", scope, further.Path, owner,
                                 new Section(owner.Path, new ObjectNode(position), further.Path, context.Count - k / 1000.0, context, true)),
                      _ => {
                          cursor.mute  -= 1;
                          faults = loud;
                          Related(further.RelatedTo, k + 1, level, scope, owner, position, context, rest);
                      });
            }

            /// RETURN: nothing; 'variants [ ... ]' is read at the cursor (behind the
            ///          key) -- a tree of names, '@' before each namespace -- into
            ///          'declared' where it is the text's one declaration at its
            ///          outermost level ('topF'); read for its faults alone, else
            ///          (README H-70).
            internal void Declaration(Position keyPosition, bool topF)
            {
                if (cursor.Peek() == ":")
                {
                    cursor.Skip(1);
                    cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                    StepForeign(cursor, file, faults);
                }
                if (cursor.Peek() != "[")
                {
                    Fault(keyPosition, "'variants' declares the variants of a text: 'variants [ @OS [ WINDOWS, LINUX ] ]'");
                    cursor.SkipEntry("}");
                    return;
                }
                if (!topF)          Fault(keyPosition, "'variants' is declared at the outermost level of a text");
                else if (declaredF) Fault(keyPosition, "'variants' is declared once in a text");
                bool keepF = topF && !declaredF;
                if (keepF) declaredF = true;
                cursor.Skip(1);
                //  THE LISTS OPEN, innermost last: the path they declare members of (""
                //  the outermost, FAULTY one whose name was refused or is missing).
                string FAULTY = "?";
                List<string> open = new() { "" };
                string   last = null, bare = null;
                Position barePosition = null;
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, faults)) continue;
                    if (cursor.AtEnd()) { Fault(cursor.Position, "unterminated declaration: ']' missing"); return; }
                    string   c        = cursor.Peek();
                    Position position = cursor.Position;
                    if (c != "[" && bare != null)
                    {
                        Fault(barePosition, "'@" + bare + "' declares no variant: '@" + bare + " [ <NAME>, ... ]'");
                        bare = null;
                    }
                    if (c == "]")
                    {
                        cursor.Skip(1);
                        open.RemoveAt(open.Count - 1);
                        last = null;
                        if (open.Count == 0) return;
                        continue;
                    }
                    if (c == "[")
                    {
                        cursor.Skip(1);
                        if (last == null) Fault(position, "'[' follows a name: '<NAME> [ ... ]'");
                        open.Add(last == null ? FAULTY : last);
                        last = null;
                        bare = null;
                        continue;
                    }
                    string  prefix = open[open.Count - 1];
                    bool atF    = c == "@";
                    if (atF) { cursor.Skip(1); StepForeign(cursor, file, faults); }
                    Match match = VARIANT_NAME_RE.Match(cursor.text, Math.Min(cursor.iCol, cursor.text.Length));
                    if (!match.Success)
                    {
                        string found = cursor.PeekCharacter();
                        Fault(position, WhatItIs(found.Trim()) + " cannot stand in 'variants [ ... ]'");
                        cursor.Skip(Math.Max(1, found.Length));
                        last = null;
                        continue;
                    }
                    string word = match.Value;
                    cursor.Skip(word.Length);
                    last = FAULTY;
                    if (prefix == FAULTY)
                    {
                        //  inside a list already refused
                    }
                    else if (!VARIANT_WRITTEN_RE.IsMatch(word))
                        Fault(position, "'" + word + "': a variant is written in capitals, digits and '_'");
                    else if (prefix.Length == 0 && !atF)
                        Fault(position, "'" + word + "': a namespace is written '@" + word + "'");
                    else if (prefix.Length > 0 && atF)
                        Fault(position, "'@" + word + "': a member is written without '@'");
                    else
                    {
                        last = prefix.Length == 0 ? word : prefix + "." + word;
                        if (keepF && !ownDeclared.Add(last)) Fault(position, "'@" + last + "' is declared twice");
                        //  A NAME A TABLE HANDED IN DECLARES TOO is the same name: the
                        //  declarations meet, they do not collide.
                        else if (keepF) Declare(last);
                        if (prefix.Length == 0) { bare = word; barePosition = position; }
                    }
                    int k = BlankEnd(cursor.text, cursor.iCol);
                    if (k < cursor.text.Length && ",[]#".IndexOf(cursor.text[k]) < 0 && !ForeignF(cursor.text, k)
                        && !StandsAt(cursor.text, "//", k))
                    {
                        Fault(position, "after a name stands ',', '[', ']' or the line's end, not "
                                        + WhatItIs(CharacterAt(cursor.text, k)));
                        cursor.iCol = k;
                        cursor.SkipUnquoted();
                    }
                }
            }

            /// RETURN: nothing; the value here is read, 'done' -- null where nothing
            ///          usable stands here (fault recorded). It is the member at 'path';
            ///          'inListF': an empty value has no key it could belong to.
            internal void Value(bool inListF, Scope scope, int path)
            {
                ValueBegin v = ValueBegun(cursor, file, faults, inListF, scope);
                switch (v.Step)
                {
                    case VALUE_OBJECT:
                        ObjectNode node = new ObjectNode(cursor.Position);
                        Body(node, "}", scope, path, new Owner(node, path), null);
                        break;
                    case VALUE_LIST:   List(v.Position, new(), scope, path); break;
                    case VALUE_JOINED: Joined(v.Position, new(), scope, path, false); break;
                    default:           done = v.Node; break;
                }
            }

            /// RETURN: string, "]" or "" where the list ends here -- its ']' stepped
            ///          over, or missing (fault recorded); null, an item stands here.
            internal bool listForeignF;                 // it stepped over a foreign character
            internal string ListEnd()
            {
                listForeignF = false;
                while (true)
                {
                    SkipBlank(cursor);
                    if (StepForeign(cursor, file, faults)) { listForeignF = true; continue; }
                    if (cursor.AtEnd()) { Fault(cursor.Position, "unterminated list: ']' missing"); return ""; }
                    string c = cursor.Peek();
                    if (c == "]") { cursor.Skip(1); return c; }
                    //  A BRACE CLOSES THE OBJECT AROUND THE LIST: the ']' was forgotten.
                    //  Said once, the brace left to its owner.
                    if (c == "}") { Fault(cursor.Position, "unterminated list: ']' missing before '}'"); return ""; }
                    if (c != ",") return null;
                    cursor.Skip(1);
                }
            }

            /// RETURN: nothing; the list's items from here on are read behind
            ///          'itemList', the ListNode 'done'.
            internal void List(Position position, List<Node> itemList, Scope scope, int path)
            {
                if (ListEnd() != null) { done = new ListNode((itemList), position); return; }
                Place before = cursor.Saved();
                After(() => Value(true, scope, Child(path, "i" + itemList.Count)), item => {
                    if (item != null) { itemList.Add(item); ItemEndF(); }
                    //  NO VALUE READ AND NOTHING CONSUMED: step over the character the
                    //  value refused, or the loop never ends.
                    else if (cursor.Saved() == before) cursor.Skip(1);
                    List(position, itemList, scope, path);
                });
            }

            /// RETURN: bool, what follows an item on its line may; false, not: one
            ///          fault, the junk stepped over to the next ',', closer or line end
            ///          (python hwucon, 2026-12-20).
            internal bool ItemEndF()
            {
                if (cursor.iLine >= cursor.lineN) return true;
                if (StepForeign(cursor, file, faults))
                {
                    string rest = RestOfLineFree(cursor, "]");
                    if (rest != null && rest != "}") cursor.SkipUnquoted();
                    return false;
                }
                string found = RestOfLineFree(cursor, "]");
                if (found == null || found == "}") return true;
                SeparatorFault(cursor, file, faults, "an item", found);
                cursor.iCol = BlankEnd(cursor.text, cursor.iCol);
                cursor.SkipUnquoted();
                return false;
            }

            /// RETURN: nothing; the LIST RELATION '~[ ... ]' is read from here on (ruled
            ///          2026-12-21): its items in the order written, every '{name}'
            ///          replaced by the items of the LIST the key 'name' holds above.
            ///          'done' the ListNode; null, faulty (faults recorded). It joins,
            ///          and nothing else.
            internal void Joined(Position position, List<Node> itemList, Scope scope, int path, bool faultyF)
            {
                while (true)
                {
                    string end = ListEnd();
                    if (listForeignF) faultyF = true;
                    if (end != null)
                    {
                        done = faultyF || end.Length == 0 ? null : new ListNode((itemList), position);
                        return;
                    }
                    if (cursor.Peek() != "{") break;
                    Position at    = cursor.Position;
                    int      iLine = cursor.iLine;
                    object[] found = NameAt(cursor.text, cursor.iCol, file, i => PlaceAt(cursor, iLine, i), faults);
                    Name     name  = (Name) found[0];
                    Node     node  = name == null ? null : Lookup(name, scope);
                    cursor.iCol = (int) found[1];
                    if (node is ListNode list) itemList.AddRange(list.ItemList);
                    else
                    {
                        faultyF = true;
                        if (name != null)
                            Fault(at, node == null ? NotFound(name, scope)
                                      : "'{" + name + "}' holds " + KindText(node) + "; a list relation joins lists only");
                    }
                    if (!ItemEndF()) faultyF = true;
                }
                Place   before = cursor.Saved();
                bool soFar  = faultyF;
                After(() => Value(true, scope, Child(path, "i" + itemList.Count)), item => {
                    bool okF = item != null;
                    if (okF) { itemList.Add(item); okF = ItemEndF(); }
                    else if (cursor.Saved() == before) cursor.Skip(1);
                    Joined(position, itemList, scope, path, soFar || !okF);
                });
            }
        }

        /// RETURN: string, the bare key that begins at 'i' -- HOCON's unquoted
        ///          text: up to the first character of KEY_STOP, a foreign one, a '//' or the
        ///          line's end, blanks at its end dropped; empty where none.
        private static string BareKey(string text, int i)
        {
            int k = Math.Min(i, text.Length);
            while (k < text.Length && KEY_STOP.IndexOf(text[k]) < 0 && !ForeignF(text, k) && !StandsAt(text, "//", k)) ++k;
            int e = k;
            while (e > i && (text[e - 1] == ' ' || text[e - 1] == '\t')) --e;
            return i < e ? text[i..e] : "";
        }

        /// RETURN: string, null where what follows a value on its line is a ',',
        ///          the line's end, a comment, or 'closer'; else what stands there.
        ///          A BLANK NEVER SEPARATES (intend/61 o-10, ruled 2026-12-19).
        private static string RestOfLineFree(Cursor cursor, string closer)
        {
            string text = cursor.text;
            int    k    = BlankEnd(text, cursor.iCol);
            if (k >= text.Length || text[k] == '#' || text[k] == ',' || StandsAt(text, "//", k)) return null;
            string c = CharacterAt(text, k);
            if (closer != null && c == closer) return null;
            return c;
        }

        private static void SeparatorFault(Cursor cursor, string file, Collection<ParseFault> faultList, string what, string found)
        {
            Position at = cursor.Position;
            faultList.Add(new ParseFault(FaultKind.SYNTAX, file,
                                         new Position(at.Line, at.Column + BlankEnd(cursor.text, cursor.iCol) - cursor.iCol),
                                         "after " + what + " stands ',' or the line's end, not " + WhatItIs(found)));
        }

        /// RETURN: bool, nothing but blanks, a comment, or a ',', '}' or ']'
        ///          follows 'i' on the line: a binder stands without its value.
        private static bool ValueMissing(string text, int i)
        {
            int k = BlankEnd(text, i);
            return k >= text.Length || "#,}]".IndexOf(text[k]) >= 0 || StandsAt(text, "//", k);
        }

        /// RETURN: objectNode, the object the member 'name' of 'objectNode'
        ///          holds -- made, and empty, where none stands yet; null, the
        ///          member stands and holds no object (fault recorded).
        private static ObjectNode MemberObject(ObjectNode objectNode, string name, bool quotedF, string key,
                                               Position keyPosition, string file, Collection<ParseFault> faultList)
        {
            if (name == "given" && !quotedF)
            {
                if (objectNode.privateKeys == null) objectNode.privateKeys = new ObjectNode(keyPosition);
                return objectNode.privateKeys;
            }
            Entry standing = objectNode.Get(name);
            if (standing == null)
            {
                ObjectNode result = new ObjectNode(keyPosition);
                objectNode.Take(new Entry(name, keyPosition, result));
                return result;
            }
            if (standing.Node is ObjectNode o) return o;
            faultList.Add(new ParseFault(FaultKind.SYNTAX, file, keyPosition,
                                         "'" + name + "' holds " + KindText(standing.Node) + "; '" + key + "' cannot describe a member of it"));
            return null;
        }

        /// RETURN: bool, the key is bound: the cursor stands before its value, or
        ///          at the brace that binds without a sign; false, it is not (fault
        ///          recorded, the parse recovered). 'keyCol': where the key began.
        private static bool BoundF(Cursor cursor, string key, int keyCol, string file, Collection<ParseFault> faultList)
        {
            string c = cursor.Peek();
            if (c == ":")
            {
                cursor.Skip(1);
                bool foreignF = StepForeign(cursor, file, faultList);
                if (ValueMissing(cursor.text, cursor.iCol))
                {
                    //  A BINDER WITH NO VALUE (intend/61 o-10): nothing is written 'null'.
                    if (!foreignF) faultList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                                 "a value is missing after ':'; nothing is written 'null'"));
                    int k = BlankEnd(cursor.text, cursor.iCol);
                    if (k < cursor.text.Length && ",}]".IndexOf(cursor.text[k]) >= 0) cursor.iCol = k;
                    else cursor.SkipEntry("}");
                    return false;
                }
                SkipSpace(cursor);
            }
            else if (c == "{")
            {
                // a brace binds without a sign
            }
            else if (c == "+" && cursor.Peek(1) == "=")
            {
                faultList.Add(new ParseFault(FaultKind.REFUSED, file, cursor.Position, "'+=' does not exist here"));
                cursor.SkipEntry("}");
                return false;
            }
            else if (c == "=")
            {
                //  ONLY ':' BINDS (intend/61 o-10, ruled 2026-12-19).
                faultList.Add(new ParseFault(FaultKind.REFUSED, file, cursor.Position,
                                             "'=' does not exist here: a key is bound with ':'"));
                cursor.SkipEntry("}");
                return false;
            }
            else if (c.Length > 0 && c != "\n" && KEY_STOP.Contains(c) && !",}]#".Contains(c))
            {
                string written = cursor.text[keyCol..].Split(':', '{', '=')[0].Trim(' ', '\t');
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                             "'" + c + "' cannot stand in a bare key: a key with it carries quotes: \"" + written + "\""));
                cursor.SkipEntry("}");
                return false;
            }
            else
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                             "expected ':' or '{' after key '" + key + "'"));
                cursor.SkipEntry("}");
                return false;
            }
            return true;
        }

        /// RETURN: string, the key here; null where no key stands here (fault
        ///          recorded).
        private static string ParseKey(Cursor cursor, string file, Collection<ParseFault> faultList)
        {
            if (cursor.Peek() == "\"")
            {
                Position begin = cursor.Position;
                if (StandsAt(cursor.text, TRIPLE_QUOTE, cursor.iCol))
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, begin,
                                                 "a text of several lines is no key: a key stands in one pair of double quotes"));
                    return null;
                }
                string key = ParseQuoted(cursor, file, faultList);
                if (key != null && key.Length == 0)
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, begin, "a key is not empty"));
                    return null;
                }
                return key;
            }
            string text = BareKey(cursor.text, cursor.iCol);
            if (text.Length == 0 || AllIn(text, OPERATOR_SET) || text == "$")
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, cursor.Position,
                                             "expected a key, found " + WhatItIs(text.Length == 0 ? cursor.PeekCharacter().Trim() : text)));
                return null;
            }
            cursor.Skip(text.Length);
            return text;
        }

        /// What a value is here: read, or the beginning of an object, a list, or a
        ///  list relation.
        private const int VALUE_READ = 0, VALUE_OBJECT = 1, VALUE_LIST = 2, VALUE_JOINED = 3;
        internal sealed record ValueBegin(int Step, Node Node, Position Position);

        /// RETURN: ValueBegin -- VALUE_READ with the value here, a scalar, or
        ///          null where nothing usable stands here (fault recorded);
        ///          VALUE_OBJECT, VALUE_LIST or VALUE_JOINED, a '{', '[' or '~[' opens
        ///          one, stepped over: the caller reads it. 'inListF': an empty value
        ///          has no key it could belong to.
        private static ValueBegin ValueBegun(Cursor cursor, string file, Collection<ParseFault> faultList, bool inListF,
                                             Scope scope)
        {
            SkipSpace(cursor);
            Position position = cursor.Position;
            string   c        = cursor.Peek();
            Node     node;
            if (c == "{")
            {
                cursor.Skip(1);
                return new ValueBegin(VALUE_OBJECT, null, position);
            }
            else if (c == "[")
            {
                cursor.Skip(1);
                return new ValueBegin(VALUE_LIST, null, position);
            }
            else if (c == "~" && cursor.Peek(1) == "[")
            {
                cursor.Skip(2);
                return new ValueBegin(VALUE_JOINED, null, position);
            }
            else if (c == "$" && cursor.Peek(1) == "\"")
            {
                node = ParseTemplate(cursor, position, file, faultList, scope);
            }
            else if (c == "!" && cursor.Peek(1) == "{")
            {
                node = ParseDerived(cursor, position, file, faultList, scope);
            }
            else if (c == "!" && cursor.Peek(1) == "\"")
            {
                //  '!"..."', the expression's former spelling: refused, naming
                //  the one it has now (ruled 2026-12-21).
                int k = cursor.iCol + 2;
                while (k < cursor.text.Length && cursor.text[k] != '"')
                {
                    if (cursor.text[k] == '{')
                    {
                        int close = ReferenceEnd(cursor.text, k);
                        if (close == -1) { k = cursor.text.Length; break; }
                        k = close;
                    }
                    ++k;
                }
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position,
                                             "an expression is written '!{ ... }', not '!\"...\"'"));
                cursor.iCol = k < cursor.text.Length ? k + 1 : cursor.text.Length;
                node = null;
            }
            else if (c == "\"" && cursor.Peek(1) == "\"" && cursor.Peek(2) == "\"")
            {
                string value = ParseTripleQuoted(cursor, file, faultList);
                node = value == null ? null : new ScalarNode(value, position);
            }
            else if (c == "\"")
            {
                string value = ParseQuoted(cursor, file, faultList);
                node = value == null ? null : new ScalarNode(value, position);
            }
            else if (c == "$" && cursor.Peek(1) == "{")
            {
                faultList.Add(new ParseFault(FaultKind.REFUSED, file, position,
                                             "substitutions '${...}' do not exist here: a specification refers to nothing outside its file"));
                cursor.SkipEntry("}]");
                node = null;
            }
            else
            {
                node = ParseBare(cursor, position, file, faultList, inListF);
            }
            return new ValueBegin(VALUE_READ, node, position);
        }

        /// RETURN: string, the text between three double quotes and the next
        ///          three, over as many lines as it takes, AS WRITTEN (no escape
        ///          resolved), laid out as a docstring ('cleandoc'); null where no
        ///          closing three quotes stand before the end (fault recorded).
        private static string ParseTripleQuoted(Cursor cursor, string file, Collection<ParseFault> faultList)
        {
            Position begin = cursor.Position;
            cursor.Skip(3);
            List<string> pieceList = new();
            while (!cursor.AtEnd())
            {
                string text = cursor.text;
                int    end  = cursor.iCol <= text.Length ? text.IndexOf(TRIPLE_QUOTE, cursor.iCol, StringComparison.Ordinal) : -1;
                if (end >= 0)
                {
                    pieceList.Add(text[cursor.iCol..end]);
                    cursor.iCol = end + 3;
                    return Cleandoc(string.Join("\n", pieceList));
                }
                pieceList.Add(cursor.iCol <= text.Length ? text[cursor.iCol..] : "");
                cursor.SkipLine();
            }
            faultList.Add(new ParseFault(FaultKind.SYNTAX, file, begin,
                                         "unterminated triple-quoted string: closing '\"\"\"' missing"));
            return null;
        }

        /// RETURN: string, the quoted string's content, escapes ('\n', '\t',
        ///          '\"', '\\'; any other character stands for itself) resolved;
        ///          null where it is unterminated at its line's end (fault
        ///          recorded, the cursor at the line's end).
        private static string ParseQuoted(Cursor cursor, string file, Collection<ParseFault> faultList)
        {
            return ParseQuoted(cursor, file, faultList, false);
        }

        /// RETURN: as above -- with 'referenceF' (a template) what stands between
        ///          '{' and its '}' AS WRITTEN: there a double quote opens a key
        ///          and ends no string (intend/61, ruled 2026-12-19).
        private static string ParseQuoted(Cursor cursor, string file, Collection<ParseFault> faultList, bool referenceF)
        {
            Position begin = cursor.Position;
            string   text  = cursor.text;
            int      i     = cursor.iCol + 1;                    // past the opening quote
            Match    plain = QUOTED_PLAIN_RE.Match(text, Math.Min(i, text.Length));
            if (plain.Success && !(referenceF && plain.Groups[1].Value.Contains('{')))
            {
                cursor.iCol = plain.Index + plain.Length;
                return plain.Groups[1].Value;
            }
            StringBuilder piece   = new StringBuilder();
            bool       faultyF = false;
            while (true)
            {
                if (i >= text.Length)
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, begin, "unterminated string"));
                    cursor.iCol = i;
                    return null;
                }
                char c = text[i];
                if (c == '"')
                {
                    cursor.iCol = i + 1;
                    return faultyF ? null : piece.ToString();
                }
                else if (c == '\\' && i + 1 < text.Length)
                {
                    string escaped = CharacterAt(text, i + 1);
                    switch (escaped)
                    {
                        case "n": piece.Append('\n'); break;
                        case "t": piece.Append('\t'); break;
                        case "\"": piece.Append('"'); break;
                        case "\\": piece.Append('\\'); break;
                        default:
                            //  NO ESCAPE: '\q', '\u00e9', 'C:\data' (intend/61 #1).
                            faultList.Add(new ParseFault(FaultKind.SYNTAX, file, PlaceAt(cursor, cursor.iLine, i),
                                                         "'\\" + escaped + "' is no escape; a backslash is written '\\\\'"));
                            faultyF = true; break;
                    }
                    i += 1 + escaped.Length;
                }
                else if (c == '\\')
                {
                    i += 1;                                  // at the line's end: unterminated
                }
                else if (c == '{' && referenceF && !StandsAt(text, "{{", i))
                {
                    int end = ReferenceEnd(text, i);
                    if (end == -1)
                    {
                        faultList.Add(new ParseFault(FaultKind.SYNTAX, file, PlaceAt(cursor, cursor.iLine, i),
                                                     "'{' opens no name: '}' missing; a brace is written '{{'"));
                        cursor.iCol = text.Length;
                        return null;
                    }
                    piece.Append(text, i, end + 1 - i);
                    i = end + 1;
                }
                else if (c == '{' && referenceF)
                {
                    piece.Append("{{");
                    i += 2;
                }
                else
                {
                    piece.Append(c);
                    i += 1;
                }
            }
        }

        /// RETURN: ScalarNode, the bare token here -- a boolean, a number, or a
        ///          spelling of nothing; null where it is none of those (fault
        ///          recorded): a string value is written in double quotes.
        private static ScalarNode ParseBare(Cursor cursor, Position position, string file, Collection<ParseFault> faultList,
                                            bool inListF)
        {
            string raw = Token(cursor.text, cursor.iCol);
            //  A SIGN STANDING APART from its digits: '- 0.12'; where nothing but
            //  blanks lies between it and a number, the two are one number.
            if (raw == "+" || raw == "-")
            {
                string text  = cursor.text;
                int    start = BlankEnd(text, cursor.iCol + 1);
                string after = Token(text, start);
                //  The two must make ONE number: '- -1.5e3' does not (python hwucon).
                if (after.Length > 0 && Number(after) != NOT_A_TOKEN && Number(raw + after) != NOT_A_TOKEN)
                {
                    cursor.iCol = start + after.Length;
                    object joined = Number(raw + after);
                    if (joined is OutOfRange beyond)
                    {
                        faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position, beyond.Message));
                        return null;
                    }
                    return new ScalarNode(joined, position);
                }
            }
            if (raw.StartsWith("${", StringComparison.Ordinal))
            {
                faultList.Add(new ParseFault(FaultKind.REFUSED, file, cursor.Position, "substitutions '${...}' do not exist here"));
                cursor.SkipEntry("}]");
                return null;
            }
            int comment = raw.IndexOf("//", StringComparison.Ordinal);
            if (comment != -1) raw = raw[..comment];
            int begin = cursor.iCol;
            cursor.Skip(raw.Length);
            if (raw.Length == 0)
            {
                //  NO VALUE STANDS HERE, in a list or behind a key: an empty value
                //  is no 'null' (python hwucon, 2026-12-20).
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position,
                                             "expected a value, found " + WhatItIs(cursor.PeekCharacter())));
                cursor.SkipUnquoted();
                return null;
            }
            if (RETIRED_DB.ContainsKey(raw))
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position,
                                             "'" + raw + "' is no value here: write " + RETIRED_DB[raw]));
                cursor.SkipUnquoted();
                return null;
            }
            object value = Interpret(raw);
            if (value == NOT_A_TOKEN)
            {
                //  WHAT HOCON READS AS ONE UNQUOTED STRING is one fault, named whole.
                cursor.SkipUnquoted();
                int k = ForeignIndex(cursor.text, begin, cursor.iCol);
                if (k != -1) { SayForeign(cursor, k, file, faultList); return null; }
                string shown = cursor.text[begin..cursor.iCol].TrimEnd(' ', '\t');
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position,
                                             "a string is written in double quotes: \"" + shown + "\""));
                return null;
            }
            if (value is OutOfRange r)
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position, r.Message));
                cursor.SkipUnquoted();
                return null;
            }
            return new ScalarNode(value, position);
        }

        /// RETURN: object, what the bare text says -- null for the spellings of
        ///          nothing, Boolean, an integer or Double; NOT_A_TOKEN where it is
        ///          no bare token at all (an unquoted string).
        private static object Interpret(string raw)
        {
            if (NULL_SET.Contains(raw)) return null;
            if (BOOL_DB.ContainsKey(raw)) return BOOL_DB[raw];
            return Number(raw);
        }

        /// RETURN: object, the number the text spells, in whatever radix -- Long
        ///          (BigInteger beyond 64 bits) or Double; '_' enters no value;
        ///          NOT_A_TOKEN where it spells no number.
        private static object Number(string raw)
        {
            bool signF = raw.StartsWith("+", StringComparison.Ordinal) || raw.StartsWith("-", StringComparison.Ordinal);
            string  body  = signF ? raw[1..] : raw;
            bool minus = raw.StartsWith("-", StringComparison.Ordinal);
            string  head  = body.Length >= 2 ? body[..2] : body;
            if (head == "0r" || head == "0R")
            {
                BigInteger? value = Roman(body[2..]);
                //  A refusal is a refusal: it must not be signed.
                return value == null ? NOT_A_TOKEN : IntegerOf(minus ? -value.Value : value.Value);
            }
            int radix = head switch { "0x" or "0X" => 16, "0b" or "0B" => 2, "0o" or "0O" => 8, _ => 0 };
            if (radix != 0)
            {
                string digitText = WithoutHelper(body[2..], radix);
                if (digitText == null) return NOT_A_TOKEN;
                BigInteger pattern = 0;
                foreach (char c in digitText) pattern = pattern * radix + Convert.ToInt32(c.ToString(), 16);
                if (pattern >= UINT64_TOP) return new OutOfRange("'" + raw + "' has more than 64 bits");
                if (pattern > INT64_MAX) pattern = pattern - UINT64_TOP;     // two's complement
                return Signed(raw, minus ? -pattern : pattern);
            }
            if (!DECIMAL_RE.IsMatch(raw)) return NOT_A_TOKEN;
            string text = raw.Replace("_", "");
            if (text.Contains(".") || text.Contains("e") || text.Contains("E"))
            {
                double value = double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);
                if (double.IsInfinity(value)) return new OutOfRange("'" + raw + "' lies beyond the range of a float");
                return value;
            }
            return Signed(raw, BigInteger.Parse(text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture));
        }

        /// RETURN: object, 'value' as a Long (a roman numeral fits always).
        private static object IntegerOf(BigInteger value) { return (long)value; }

        // ---------------------------------------- '$"..."' and '!{ ... }' (intend/61)

        /// What stands between the braces of a reference: 'shown' as written,
        ///  'path' the keys it names, outermost first.
        internal sealed record Name(string Shown, List<string> Path)
        {
            internal string Key { get { return string.Join(".", Path); } }
            public override string ToString() { return Shown; }
        }

        /// RETURN: string, the fault for the name 'name' that no key answers, naming
        ///          the symbol tables handed in where the parse has any.
        private static string NotFound(Name name, Scope scope)
        {
            bool handedF = false;
            for (; scope != null; scope = scope.Outer) handedF |= scope.HandedF;
            return "'{" + name + "}': no key '" + name.Key + "' stands above, in this file"
                   + (handedF ? ", nor in the symbol tables handed in" : "");
        }

        /// RETURN: Entry, the member 'name' of 'objectNode' -- an entry of it
        ///          first, then a key of its 'given { }' block; null, neither.
        private static Entry Member(ObjectNode objectNode, string name)
        {
            Entry entry = objectNode.Get(name);
            if (entry == null && objectNode.privateKeys != null) entry = objectNode.privateKeys.Get(name);
            return entry;
        }

        /// RETURN: Node, the value of the key the name stands for, stated ABOVE
        ///          this place, looked up from the innermost object outwards --
        ///          THE FIRST NAME decides where the path begins; null where none.
        private static Node Lookup(Name name, Scope scope)
        {
            for (; scope != null; scope = scope.Outer)
            {
                if (scope.SelfKey != null)
                {
                    //  In a section's entry '{key}' of its own key: the GENERAL value.
                    if (name.Path.Count == 1 && name.Path[0] == scope.SelfKey) return scope.Node;
                    continue;
                }
                Entry entry = Member((ObjectNode) scope.Node, name.Path[0]);
                if (entry == null) continue;
                foreach (string further in name.Path.GetRange(1, name.Path.Count - 1))
                {
                    if (!(entry.Node is ObjectNode o)) return null;
                    entry = Member(o, further);
                    if (entry == null) return null;
                }
                return entry.Node;
            }
            return null;
        }

        /// RETURN: string, what a node holds, as a fault names it.
        private static string KindText(Node node)
        {
            if (node is ObjectNode) return "an object";
            if (node is ListNode)   return "a list";
            object v = ((ScalarNode) node).Value;
            if (v == null)            return "nothing";
            if (v is bool) return "a boolean";
            if (v is long)    return "an integer";
            if (v is double)  return "a float";
            return "a string";
        }

        /// The place of an index of a template's or expression's text.
        internal delegate Position PlaceOf(int i);

        /// RETURN: int, the index of the '}' that closes the '{' at 'i'; inside the
        ///          braces a double quote opens a KEY in quotes, which runs to its
        ///          own closing quote. -1, it never closes.
        private static int ReferenceEnd(string text, int i)
        {
            int k = i + 1, n = text.Length;
            if (k < n && text[k] == '"')
            {
                ++k;
                while (k < n && text[k] != '"') k += text[k] == '\\' ? 2 : 1;
                if (k >= n) return -1;
                ++k;
            }
            while (k < n && text[k] != '}')
            {
                if (text[k] == '"') return -1;
                ++k;
            }
            return k < n ? k : -1;
        }

        /// RETURN: string, 'text' with a string's escapes resolved; null, it
        ///          holds a backslash that is no escape, or a double quote.
        private static string Unescaped(string text)
        {
            StringBuilder laid = new StringBuilder();
            int k = 0, n = text.Length;
            while (k < n)
            {
                char c = text[k];
                if (c == '"') return null;
                if (c != '\\') { laid.Append(c); ++k; continue; }
                if (k + 1 >= n) return null;
                switch (text[k + 1])
                {
                    case 'n': laid.Append('\n'); break;
                    case 't': laid.Append('\t'); break;
                    case '"': laid.Append('"'); break;
                    case '\\': laid.Append('\\'); break;
                    default: return null;
                }
                k += 2;
            }
            return laid.ToString();
        }

        /// RETURN: object[] { Name | null, next } -- the key named between '{' at
        ///          'i' and its '}' (null: none stands there, fault recorded) and
        ///          the index behind the '}', the text's end where it never
        ///          closes. A NAME IS A KEY, WRITTEN AS A KEY IS WRITTEN.
        private static object[] NameAt(string text, int i, string file, PlaceOf placeOf, Collection<ParseFault> faultList)
        {
            int end = ReferenceEnd(text, i);
            if (end < 0)
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(i),
                                             "'{' opens no name: '}' missing; a brace is written '{{'"));
                return new object[] { null, text.Length };
            }
            string       shown = text[(i + 1)..end];
            List<string> path  = null;
            int          k     = ForeignIndex(text, i + 1, end);
            if (k != -1)
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(k), ForeignText(text[k])));
                return new object[] { null, end + 1 };
            }
            if (shown.Length >= 2 && shown.StartsWith("\"", StringComparison.Ordinal) && shown.EndsWith("\"", StringComparison.Ordinal))
            {
                string key = Unescaped(shown[1..(shown.Length - 1)]);
                if (key != null && key.Length > 0) path = new() { key };
            }
            else if (shown.Length > 0 && shown[0] != ' ' && shown[0] != '\t'
                       && BareKey(shown, 0) == shown && !AllIn(shown, OPERATOR_SET))
            {
                List<string> parts = shown.Split('.').ToList();
                if (parts.All(p => p.Length > 0)) path = parts;
            }
            if (path == null)
            {
                faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(i),
                                             "'{" + shown + "}' names no key: between the braces stands a key and nothing else"));
                return new object[] { null, end + 1 };
            }
            return new object[] { new Name(shown, path), end + 1 };
        }

        /// RETURN: ScalarNode, the string '$"..."' or '$"""..."""' spells, every
        ///          '{name}' replaced by the STRING the key 'name' holds above;
        ///          null where faulty (fault recorded). '{{' and '}}' are one brace.
        private static ScalarNode ParseTemplate(Cursor cursor, Position position, string file, Collection<ParseFault> faultList,
                                                Scope scope)
        {
            int     beginLine = cursor.iLine, beginCol = cursor.iCol;
            string  text;
            PlaceOf placeOf   = i => position;
            cursor.Skip(1);
            if (cursor.Peek(1) == "\"" && cursor.Peek(2) == "\"")
            {
                text = ParseTripleQuoted(cursor, file, faultList);
            }
            else
            {
                int before = faultList.Count;
                text = ParseQuoted(cursor, file, faultList, true);
                if (text != null && faultList.Count == before && cursor.iLine == beginLine
                    && cursor.iCol - beginCol - 3 == text.Length)
                    placeOf = i => PlaceAt(cursor, beginLine, beginCol + 2 + i);
            }
            if (text == null) return null;
            StringBuilder laid     = new StringBuilder();
            bool       faultyF = false;
            int           i       = 0;
            while (i < text.Length)
            {
                char c = text[i];
                if (c == '{' && StandsAt(text, "{{", i)) { laid.Append('{'); i += 2; continue; }
                if (c == '}' && StandsAt(text, "}}", i)) { laid.Append('}'); i += 2; continue; }
                if (c == '}')
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(i), "a lone '}': a brace is written '}}'"));
                    faultyF = true; i += 1; continue;
                }
                if (c != '{') { laid.Append(c); i += 1; continue; }
                object[] found = NameAt(text, i, file, placeOf, faultList);
                Name     name  = (Name) found[0];
                int      next  = (int) found[1];
                if (name == null) { faultyF = true; i = next; continue; }
                Node node = Lookup(name, scope);
                if (node == null)
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(i),
                                                 NotFound(name, scope)));
                    faultyF = true;
                }
                else if (!(node is ScalarNode s) || !(s.Value is string))
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(i),
                                                 "'{" + name + "}' holds " + KindText(node) + "; a template fills in strings only"));
                    faultyF = true;
                }
                else
                {
                    laid.Append((string) s.Value);
                }
                i = next;
            }
            return faultyF ? null : new ScalarNode(laid.ToString(), position);
        }

        /// RETURN: ScalarNode, the INTEGER '!{ ... }' computes -- '+', '-', '*'
        ///          and parentheses over integer literals of any radix and
        ///          '{name}' of integer keys above, 64-bit signed at every step;
        ///          null where faulty (fault recorded). There is no division.
        ///          THE BRACES BOUND IT (ruled 2026-12-21): it closes at the
        ///          first '}' that closes no name, on this line or a later one;
        ///          a line end inside is a blank.
        private static ScalarNode ParseDerived(Cursor cursor, Position position, string file, Collection<ParseFault> faultList,
                                               Scope scope)
        {
            int           iLine  = cursor.iLine, k = cursor.iCol + 2;
            StringBuilder joined = new StringBuilder();
            List<int[]>   pieceList = new();      // { at, line index, column index }
            while (true)
            {
                if (iLine >= cursor.lineN)
                {
                    faultList.Add(new ParseFault(FaultKind.SYNTAX, file, position, "unterminated expression: '}' missing"));
                    cursor.iLine = iLine; cursor.iCol = 0; cursor.text = "";
                    return null;
                }
                string text = cursor.lineList[iLine].Text;
                int    start = k, end = -1;
                for (; k < text.Length; ++k)
                {
                    if (text[k] == '}') { end = k; break; }
                    if (text[k] == '{')
                    {
                        int close = ReferenceEnd(text, k);
                        if (close == -1)
                        {
                            faultList.Add(new ParseFault(FaultKind.SYNTAX, file, PlaceAt(cursor, iLine, k),
                                                         "'{' opens no name: '}' missing"));
                            cursor.iLine = iLine + 1; cursor.iCol = 0;
                            cursor.text  = cursor.iLine < cursor.lineN ? cursor.lineList[cursor.iLine].Text : "";
                            return null;
                        }
                        k = close;
                    }
                }
                pieceList.Add(new int[] { joined.Length, iLine, start });
                joined.Append(text, start, (end >= 0 ? end : text.Length) - start);
                if (end >= 0)
                {
                    cursor.iLine = iLine; cursor.iCol = end + 1; cursor.text = text;
                    break;
                }
                joined.Append('\n');
                iLine += 1; k = 0;
            }
            Derived    self  = new Derived(joined.ToString(), scope, file, faultList, i => {
                int[] piece = pieceList[0];
                foreach (int[] p in pieceList) if (p[0] <= i) piece = p;
                return PlaceAt(cursor, piece[1], piece[2] + (i - piece[0]));
            });
            BigInteger? value = self.Result();
            return value == null ? null : new ScalarNode((long)value.Value, position);
        }

        /// The expression of '!{ ... }', read by recursive descent:
        ///      expression = term   { ("+" | "-") term }
        ///      term       = factor { "*" factor }
        ///      factor     = ("+" | "-") factor | "(" expression ")" | "{" name "}" | integer
        internal sealed class Derived
        {
            internal string text; Scope scope; string file;
            internal Collection<ParseFault> faultList; PlaceOf placeOf;
            internal int i = 0; bool faultyF = false;

            internal Derived(string text, Scope scope, string file, Collection<ParseFault> faultList, PlaceOf placeOf)
            {
                this.text = text; this.scope = scope; this.file = file; this.faultList = faultList; this.placeOf = placeOf;
            }

            /// RETURN: BigInteger, the whole expression's value; null, faulty.
            internal BigInteger? Result()
            {
                Blank();
                if (i >= text.Length) return Fault(i, "an expression is empty");
                BigInteger? value = Expression();
                if (value == null) return null;
                Blank();
                if (i < text.Length) return Unexpected();
                return value;
            }

            /// RETURN: null; the expression's first fault recorded; where a foreign
            ///          character stands at 'at', that is the fault (H-83).
            internal BigInteger? Fault(int at, string message)
            {
                if (ForeignF(text, at)) message = ForeignText(text[at]);
                if (!faultyF) faultList.Add(new ParseFault(FaultKind.SYNTAX, file, placeOf(at), message));
                faultyF = true;
                return null;
            }

            /// RETURN: null; the character here has no place.
            internal BigInteger? Unexpected()
            {
                if (i >= text.Length) return Fault(i, "the expression ends too early");
                string c = CharacterAt(text, i);
                if (c == "/") return Fault(i, "'/' does not exist here: there is no division");
                return Fault(i, "'" + c + "' has no place in an expression");
            }

            internal void Blank() { while (i < text.Length && (text[i] == ' ' || text[i] == '\t' || text[i] == '\n')) i += 1; }

            /// RETURN: 'value' where it lies in 64-bit signed; null else.
            internal BigInteger? Checked(int at, BigInteger? value)
            {
                if (value >= INT64_MIN && value <= INT64_MAX) return value;
                return Fault(at, "the expression leaves the 64-bit signed integers " + RANGE_TEXT);
            }

            /// THE EXPRESSION KEEPS ITS OWN STACK (python hwucon, ruled
            ///  2026-12-20): one frame per rule the descent would call -- a sum, a
            ///  product, a sign, a bracket -- on the heap, so that brackets nest as
            ///  deep as memory allows. The order of the steps, and so the fault
            ///  said first, is the descent's.
            internal const int SUM = 0, PRODUCT = 1, SIGN = 2, BRACKET = 3;
            internal sealed class Step(int rule, char op, int at)
            {
                internal readonly int rule = rule;
                internal int          phase, at = at;
                internal char         op = op;
                internal BigInteger?  value;
            }

            /// RETURN: BigInteger, a sum of terms; null, faulty.
            internal BigInteger? Expression()
            {
                List<Step> stack = new();
                stack.Add(new Step(SUM, ' ', 0));
                BigInteger? v = null;                // what the frame that ended computed
                while (stack.Count > 0)
                {
                    Step    f       = stack[stack.Count - 1];
                    bool factorF = false;
                    if (f.rule == SUM || f.rule == PRODUCT)
                    {
                        bool productF = f.rule == PRODUCT;
                        if (f.phase == 0)
                        {
                            f.phase = 1;
                            if (!productF) { stack.Add(new Step(PRODUCT, ' ', 0)); continue; }
                            factorF = true;
                        }
                        else
                        {
                            if (f.phase == 1) f.value = v;
                            else
                            {
                                f.value = Checked(f.at, productF ? f.value * v
                                                        : f.op == '+' ? f.value + v : f.value - v);
                                if (f.value == null) return null;
                            }
                            Blank();
                            char    next    = i < text.Length ? text[i] : '\0';
                            bool goesOnF = productF ? next == '*' : next == '+' || next == '-';
                            if (!goesOnF) { v = f.value; stack.RemoveAt(stack.Count - 1); continue; }
                            f.at = i; f.op = next; i += 1; f.phase = 2;
                            if (!productF) { stack.Add(new Step(PRODUCT, ' ', 0)); continue; }
                            factorF = true;
                        }
                    }
                    else if (f.rule == SIGN)
                    {
                        stack.RemoveAt(stack.Count - 1);
                        if (f.op == '-') { v = Checked(f.at, -v); if (v == null) return null; }
                    }
                    else
                    {
                        stack.RemoveAt(stack.Count - 1);
                        Blank();
                        if (i >= text.Length || text[i] != ')') return Fault(i, "'(' is not closed: ')' missing");
                        i += 1;
                    }
                    if (!factorF) continue;
                    //  A FACTOR: '+' or '-' and a factor, '(' a sum ')', or a leaf.
                    while (true)
                    {
                        Blank();
                        if (i >= text.Length) return Unexpected();
                        int  at = i;
                        char c  = text[i];
                        if (c == '+' || c == '-') { i += 1; stack.Add(new Step(SIGN, c, at)); continue; }
                        if (c == '(') { i += 1; stack.Add(new Step(BRACKET, ' ', at)); stack.Add(new Step(SUM, ' ', 0)); break; }
                        v = Leaf(c, at);
                        if (v == null) return null;
                        break;
                    }
                }
                return v;
            }

            /// RETURN: BigInteger, the factor at 'at' that is no sign and no '(' --
            ///          a '{name}' or an integer literal; null, faulty (recorded).
            internal BigInteger? Leaf(char c, int at)
                    {
                if (c == '{')
                {
                    object[] found = NameAt(text, at, file, placeOf, faultList);
                    Name     name  = (Name) found[0];
                    i = (int) found[1];
                    if (name == null) { faultyF = true; return null; }
                    Node node = Lookup(name, scope);
                    if (node == null) return Fault(at, NotFound(name, scope));
                    if (!(node is ScalarNode s) || !(s.Value is long l))
                        return Fault(at, "'{" + name + "}' holds " + KindText(node) + "; an expression computes with integers only");
                    return (BigInteger)l;
                }
                int end = i;
                while (end < text.Length && (text[end] < 0x80 && char.IsLetterOrDigit(text[end]) || text[end] == '_' || text[end] == '.')) end += 1;
                if (end == i) return Unexpected();
                string raw = text[i..end];
                i = end;
                object value = Number(raw);
                if (value == NOT_A_TOKEN)              return Fault(at, "'" + raw + "' is no integer");
                if (value is OutOfRange r)     return Fault(at, r.Message);
                if (value is double)           return Fault(at, "'" + raw + "' is a float; an expression computes with integers only");
                return (BigInteger)(long)value;
                    }
        }

        /// RETURN: string, 'text' with every '_' removed; null where it carries
        ///          no digit, a character that is no digit of 'radix', or an '_'
        ///          that separates nothing.
        private static string WithoutHelper(string text, int radix)
        {
            if (text.Length == 0 || text.StartsWith("_", StringComparison.Ordinal) || text.EndsWith("_", StringComparison.Ordinal)) return null;
            if (text.Contains("__"))                                           return null;
            string stripped = text.Replace("_", "");
            if (stripped.Length == 0) return null;
            string digitSet = radix switch { 16 => "0123456789abcdefABCDEF", 2 => "01", _ => "01234567" };
            for (int i = 0; i < stripped.Length; ++i) if (digitSet.IndexOf(stripped[i]) < 0) return null;
            return stripped;
        }

        /// RETURN: BigInteger, the number the roman numeral spells; null where
        ///          the text is no roman numeral of the strict form ('IIII', 'VX'
        ///          are none).
        private static BigInteger? Roman(string text)
        {
            if (text.Length == 0 || !ROMAN_RE.IsMatch(text)) return null;
            int total = 0, previous = 0;
            for (int i = text.Length - 1; i >= 0; --i)
            {
                int value = text[i] switch { 'I' => 1, 'V' => 5, 'X' => 10, 'L' => 50, 'C' => 100, 'D' => 500, _ => 1000 };
                total    = value < previous ? total - value : total + value;
                previous = Math.Max(previous, value);
            }
            return total;
        }

        /// RETURN: string, the ranges of FOREIGN_RANGE_LIST as a pattern's class
        ///          writes them.
        private static string ForeignSet()
        {
            StringBuilder result = new StringBuilder();
            foreach (var range in FOREIGN_RANGE_LIST) result.Append(CultureInfo.InvariantCulture, $"\\u{range.first:X4}-\\u{range.last:X4}");
            return result.ToString();
        }

        /// RETURN: bool, the character at 'i' of 'text' is foreign: no blank,
        ///          though it looks like one or like nothing.
        private static bool ForeignF(string text, int i)
        {
            if (i >= text.Length) return false;
            char c = text[i];
            foreach (var range in FOREIGN_RANGE_LIST) if (c >= range.first && c <= range.last) return true;
            return false;
        }

        /// RETURN: string, the fault's message for the foreign character 'c'.
        private static string ForeignText(char c)
        {
            return $"U+{(int)c:X4} cannot stand outside quotes and comments: a blank is a space or a tab";
        }

        /// RETURN: int, the index of the first character at or after 'i' that is
        ///          neither a blank nor foreign.
        private static int GapEnd(string text, int i)
        {
            while (i < text.Length && (text[i] == ' ' || text[i] == '\t' || ForeignF(text, i))) ++i;
            return i;
        }

        /// RETURN: int, the index of the first foreign character in [i, end) that
        ///          stands in no double quotes; -1, none.
        private static int ForeignIndex(string text, int i, int end)
        {
            for (; i < end; ++i)
            {
                if (ForeignF(text, i)) return i;
                if (text[i] == '"') for (++i; i < end && text[i] != '"'; i += text[i] == '\\' ? 2 : 1) { }
            }
            return -1;
        }

        /// RETURN: nothing; the foreign character at index 'i' of the line is a
        ///          fault at its own place -- where the entry being read has named
        ///          none on this line yet (README H-83).
        private static void SayForeign(Cursor cursor, int i, string file, Collection<ParseFault> faultList)
        {
            if (cursor.foreignLine == cursor.iLine) return;
            if (cursor.mute == 0) cursor.foreignLine = cursor.iLine;
            faultList.Add(new ParseFault(FaultKind.SYNTAX, file, PlaceAt(cursor, cursor.iLine, i), ForeignText(cursor.text[i])));
        }

        /// RETURN: bool, a foreign character stood at the cursor, blanks before
        ///          it passed over: it is named, and the cursor stands behind it,
        ///          further ones and the blanks among them. Where none did, the
        ///          cursor stays.
        private static bool StepForeign(Cursor cursor, string file, Collection<ParseFault> faultList)
        {
            if (cursor.iLine >= cursor.lineN) return false;
            int k = BlankEnd(cursor.text, cursor.iCol);
            if (!ForeignF(cursor.text, k)) return false;
            SayForeign(cursor, k, file, faultList);
            cursor.iCol = GapEnd(cursor.text, k);
            return true;
        }

        /// RETURN: string, the token that begins at 'i' in 'text' (possibly
        ///          empty; empty also where 'i' is past the end).
        private static string Token(string text, int i)
        {
            if (i > text.Length) return "";
            return TOKEN_RE.Match(text, i).Value;
        }

        /// RETURN: int, the index of the first character at or after 'i' that
        ///          is no blank (' ' or '\t').
        private static int BlankEnd(string text, int i)
        {
            int n = text.Length;
            while (i < n && (text[i] == ' ' || text[i] == '\t')) ++i;
            return i;
        }

        /// RETURN: nothing; blanks skipped on the current line; a comment ('#'
        ///          or '//') skips the rest of the line.
        private static void SkipSpace(Cursor cursor)
        {
            string text = cursor.text;
            int    n    = text.Length;
            int    i    = cursor.iCol;
            while (i < n && (text[i] == ' ' || text[i] == '\t')) ++i;
            cursor.iCol = i;
            if (i < n && (text[i] == '#' || StandsAt(text, "//", i))) cursor.SkipLine();
        }

        /// RETURN: nothing; blanks, line ends, commas and comments skipped.
        private static void SkipBlank(Cursor cursor)
        {
            while (cursor.iLine < cursor.lineN)
            {
                string text = cursor.text;
                int    n    = text.Length;
                int    i    = cursor.iCol;
                while (i < n && (text[i] == ' ' || text[i] == '\t' || text[i] == ',')) ++i;
                if (i >= n)
                {
                    cursor.SkipLine();
                    continue;
                }
                cursor.iCol = i;
                char c = text[i];
                if (c == '#' || (c == '/' && StandsAt(text, "//", i)))
                {
                    cursor.SkipLine();
                    continue;
                }
                return;
            }
        }

        /// RETURN: string, 'doc' laid out as Python's 'inspect.cleandoc' (3.13)
        ///          lays out a docstring: tabs expanded to columns of 8, the first
        ///          line's leading blanks removed, the blanks common to the
        ///          following non-blank lines removed from each of them, blank
        ///          lines at the beginning and the end dropped.
        private static string Cleandoc(string doc)
        {
            List<string> lines = ExpandTabs(doc).Split('\n').ToList();
            int margin = int.MaxValue;
            for (int i = 1; i < lines.Count; ++i)
            {
                string line    = lines[i];
                int    content = line.Length - LeadingBlanks(line);
                if (content > 0) margin = Math.Min(margin, line.Length - content);
            }
            if (lines.Count > 0) lines[0] = lines[0][(LeadingBlanks(lines[0]))..];
            if (margin < int.MaxValue)
                for (int i = 1; i < lines.Count; ++i)
                {
                    string line = lines[i];
                    lines[i] = line[(Math.Min(margin, line.Length))..];
                }
            while (lines.Count > 0 && lines[^1].Length == 0) lines.RemoveAt(lines.Count - 1);
            while (lines.Count > 0 && lines[0].Length == 0) lines.RemoveAt(0);
            return string.Join("\n", lines);
        }

        /// RETURN: int, the number of ' ' at the beginning of 'line'.
        private static int LeadingBlanks(string line)
        {
            int i = 0;
            while (i < line.Length && line[i] == ' ') ++i;
            return i;
        }

        /// RETURN: string, 'text' with every tab replaced by the blanks up to the
        ///          next column of 8 -- columns counted from each '\n' or '\r'
        ///          (Python's 'str.expandtabs()').
        private static string ExpandTabs(string text)
        {
            StringBuilder laid = new StringBuilder();
            int column = 0;
            for (int i = 0; i < text.Length; )
            {
                int c = (char.IsSurrogatePair(text, i) ? char.ConvertToUtf32(text, i) : text[i]);
                i += (c > 0xFFFF ? 2 : 1);
                if (c == '\t')                 { int n = 8 - column % 8; laid.Append(' ', n); column += n; }
                else if (c == '\n' || c == '\r') { laid.Append((char) c); column = 0; }
                else                           { laid.Append(char.ConvertFromUtf32(c)); column += 1; }
            }
            return laid.ToString();
        }
    }
}
