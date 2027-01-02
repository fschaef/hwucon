// @hwut {
//     title:      "HWUCON parser: memory set aside"
//     build      { framework: "make", target: "%.exe" }
//     choices:    ["sizes", "random", "again", "caller"]
//     requirements: ["test_writing_support.rust.hwucon_static_memory"]
//     interactive: true
// }
//
// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//______________________________________________________________________________
//
// PURPOSE: NO HEAP (README H-105): a 'hwucon::Memory' of fixed size is the
//          program's allocator, and a text that it does not hold is a fault,
//          never an abort and never half a document.
//
// WHAT THE PARSE MAY TAKE is set by a block that the test holds: it leaves as
// many bytes as a case says.
//
// CHOICES: sizes   five texts, read at every size from plenty down to little:
//                  the whole document, or the fault and an empty one; what was
//                  taken is given back.
//          random  the same with 150 random texts, at less sizes.
//          again   one memory, 2000 texts one after the other.
//          caller  a symbol table that found no room, a stream that is too long.
//
// The first three are the C port's, text for text, held against its GOOD files
// by '.link'.
//______________________________________________________________________________
use hwucon::{parse, parse_stream, symbol_table, EParseFault, Memory, ObjectNode, ParseFault, Reading, Value};
use hwut::deterministic_random::DeterministicStream;
use hwut::hwut_runner::HwutRunner;

const SIZE: usize = 262144;

#[global_allocator]
static MEMORY: Memory<SIZE> = Memory::new();

/// Below it the fault itself finds no place, and the allocator ends the program.
const LEAST: usize = 256;

const SEED: [&str; 5] = [
    concat!("variants [ @OS [ WINDOWS, LINUX ], @T [ A, B ] ]\ngiven { base: \"b\", k: 3 }\n",
            "name: \"x\", n: 0x1F, r: 0rIV, f: 1.5e3, neg: - 7, s: \"a\\n\\\"q\"\n",
            "path: $\"{base}/c\", d: !{ {k} * (2 + 1) - {n} }, l: [ 1, 2 ]\nm: ~[ {l}, 9 ]\n",
            "long: \"\"\"\n   a\n     b\n   \"\"\"\n",
            "o { a: 1, b { c: null }, @OS.WINDOWS { a: 2, b { c: 3 } }\n@OS.LINUX : @OS.WINDOWS { a: 5 } }\n",
            "t [ x, y.z, \"q w\" ] { r1: [ 1, 2, 3 ], r2: [ 4, \"u\", true ] }\n",
            "u [ x, y ]: [ [ 1, 2 ], [ 3, $\"{base}\" ] ]\np.q.r: [ { a: 1 }, [ ], \"z\" ]   # comment\ne: false // other\n"),
    "a: 1\nb: \"x\"\nc { d: [ 1, 300, -40000 ], e: 5000000000 }\n",
    "a: \"ü\", b: $\"{a}{{}}\"\nk: $\"\"\"\n  {a}\n\"\"\"\n",
    "variants [ @OS [ WINDOWS ] ]\nx [ a ] { k: [ 1 ] }\n@OS.WINDOWS { x { k { a: 2 } } }\n",
    "a: 1, b: !{ {a} + 100 }, c { d: true }\n"
];

/// RETURN: Vec<u8>, one of SEED, with none to four places broken -- drawn as
///         C's 'random_text' draws it.
fn random_text(stream: &mut DeterministicStream) -> Vec<u8> {
    const SIGN: &[u8] = b"{}[]\"$!~@:,#\n.-+0 \\";
    let k = stream.next_int(0, 4);
    let mut text = SEED[stream.next_int(0, SEED.len() as i64 - 1) as usize].as_bytes().to_vec();
    for _ in 0..k {
        let n     = text.len();
        let at    = stream.next_int(0, n as i64) as usize;
        let from  = stream.next_int(0, n as i64) as usize;
        let m     = stream.next_int(1, 9) as usize;
        let how   = stream.next_int(0, 2);
        let piece = if how == 2 { vec![SIGN[stream.next_int(0, SIGN.len() as i64 - 1) as usize]] }
                    else        { text[from..(from + m).min(n)].to_vec() };
        if how == 0 { text.drain(at..(at + m.min(n - from)).min(n)); continue; }
        text.splice(at..at, piece);
    }
    text
}

/// RETURN: usize, the bytes of the longest block that is free.
fn longest() -> usize {
    let (mut held, mut not) = (0, SIZE);
    while held + 1 < not {
        let n = (held + not) / 2;
        let mut block: Vec<u8> = Vec::new();
        if block.try_reserve_exact(n).is_ok() { held = n; } else { not = n; }
    }
    held
}

/// RETURN: Vec<u8>, a block that leaves 'size' bytes of the longest.
fn all_but(size: usize) -> Vec<u8> {
    let mut block = Vec::new();
    block.try_reserve_exact(longest() - size).expect("more is free");
    block
}

/// RETURN: bool, the last fault says that the memory is full.
fn full_f(fault_list: &[ParseFault]) -> bool {
    fault_list.last().is_some_and(|it| it.kind == EParseFault::Reading && it.message.starts_with("out of memory"))
}

#[derive(Default)]
struct Sizes { whole_f: bool, full_f: bool, wrong_n: usize, lost_n: usize, least: usize }

/// RETURN: Sizes, what came of 'text', read at every size from 'most' down.
fn read_at_sizes(text: &[u8], variant_f: bool, most: usize, step: usize) -> Sizes {
    let reading = || if variant_f { Reading::of(&["OS.WINDOWS"]) } else { Reading::default() };
    let (want, want_fault_list) = parse(text, "text", Some(&mut reading()));
    let mut result = Sizes { least: SIZE, ..Sizes::default() };
    let mut size   = most;
    while size >= LEAST + step {
        let mut given = reading();
        let free      = longest();
        let held      = all_but(size);
        let (document, fault_list) = parse(text, "text", Some(&mut given));
        drop(held);
        if full_f(&fault_list) {
            result.full_f = true;
            if fault_list.len() != 1 || !document.entry_list.is_empty() || !given.seen.is_empty() { result.wrong_n += 1; }
        }
        else if fault_list != want_fault_list || document != want { result.wrong_n += 1; }
        else { result.whole_f = true; result.least = size; }
        drop((document, fault_list, given));
        if longest() < free { result.lost_n += 1; }
        size -= step;
    }
    result
}

/// RETURN: nothing. Each text at every size.
fn test_sizes() {
    const SMALL: &str = concat!("name: \"pump-7\"\nserial: { baud: 115200, parity: \"none\" }\n",
                                "limits { temperature: 85, pressure: 12 }\nchannels: [ 1, 2, 5, 9 ]\n");
    for (i, text) in std::iter::once(&SMALL).chain(SEED.iter()).enumerate() {
        let it = read_at_sizes(text.as_bytes(), i % 2 == 1, 32768, 24);
        println!("{} ...", text.lines().next().unwrap());
        println!("    read whole, or 'out of memory' and an empty document: {}", if it.whole_f && it.full_f && it.wrong_n == 0 { "always" } else { "NOT ALWAYS" });
        println!("    given back: {}", if it.lost_n > 0 { "NOT ALL" } else { "all of it" });
        if i == 0 { println!("    8 KB hold it: {}", if it.least <= 8192 { "yes" } else { "NO" }); }
    }
    let held = all_but(1024);
    let (_, fault_list) = parse(SEED[0], "rig.conf", None);
    drop(held);
    println!("{}", fault_list[0]);
}

/// RETURN: nothing. Random texts, faulty ones among them.
fn test_random() {
    let mut stream = DeterministicStream::new(67);
    let (mut wrong_n, mut lost_n, mut whole_f) = (0, 0, false);
    for i in 0..150 {
        let text = random_text(&mut stream);
        let it   = read_at_sizes(&text, i % 2 == 1, 12288, 104);
        wrong_n += it.wrong_n; lost_n += it.lost_n; whole_f |= it.whole_f;
        if it.wrong_n > 0 { println!("--- text {}\n{}", i, String::from_utf8_lossy(&text)); }
    }
    println!("    neither whole nor 'out of memory': {}\n    not given back: {}\n    some were read whole: {}", wrong_n, lost_n, if whole_f { "yes" } else { "no" });
}

/// RETURN: nothing. Texts that fit and texts that do not, in one memory.
fn test_again() {
    let mut stream = DeterministicStream::new(68);
    let (mut full_n, mut whole_n) = (0, 0);
    let held = all_but(9216);
    let free = longest();
    for _ in 0..2000 {
        let text = random_text(&mut stream);
        let (_, fault_list) = parse(&text, "text", None);
        if full_f(&fault_list) { full_n += 1; } else { whole_n += 1; }
    }
    let taken = free - longest();
    drop(held);
    println!("    some did not fit: {}, some did: {}", if full_n > 0 { "yes" } else { "no" }, if whole_n > 0 { "yes" } else { "no" });
    println!("    in use behind them: {} bytes", taken);
}

/// RETURN: nothing; the faults are written, and how many entries were read.
fn say(when: &str, read: (ObjectNode, Vec<ParseFault>)) {
    println!("{}: {} entries", when, read.0.entry_list.len());
    for it in &read.1 { println!("    {}", it); }
}

/// RETURN: nothing. What has no fault list of its own says so to the next parse.
fn test_caller() {
    let name_list: Vec<String>         = (0..200).map(|i| format!("key_{}", i)).collect();
    let value_list: Vec<(&str, Value)> = name_list.iter().map(|name| (&name[..], Value::Int(1))).collect();
    let named    = "word: !{ {key_7} + 1 }";
    let long     = " ".repeat(9000);
    let mut read: Vec<(&str, (ObjectNode, Vec<ParseFault>))> = Vec::with_capacity(8);
    read.push(("a table that has room", parse(named, "named", Some(&mut Reading { given: vec![symbol_table(&value_list)], ..Reading::default() }))));
    let held  = all_but(6144);
    let table = symbol_table(&value_list);
    println!("a table without: {} entries", table.entry_list.len());
    read.push(("the next parse", parse("a: 1", "next", None)));
    read.push(("the one behind it", parse("a: 1", "behind", None)));
    read.push(("a stream that is too long", parse_stream(&mut long.as_bytes(), "long", None).unwrap()));
    read.push(("one that is not", parse_stream(&mut "a: 1, b: 2".as_bytes(), "short", None).unwrap()));
    drop(held);
    for (when, it) in read { say(when, it); }
}

fn main() {
    HwutRunner::new(std::env::args().collect(), "HWUCON parser: memory set aside;", vec![
        ("sizes",  test_sizes),
        ("random", test_random),
        ("again",  test_again),
        ("caller", test_caller),
    ]).exit();
}
