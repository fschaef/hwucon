// @hwut {
//     title:      "HWUCON parser: built with less"
//     # 21 parsers, unoptimised: 120 MB on disk, a program of 28 MB.
//     build      { framework: "make", target: "%.exe", caps { disk_mb: 1024, file_size_mb: 64, timeout_sec: 900, cpu_sec: 300 } }
//     caps       { timeout_sec: 300, cpu_sec: 300 }
//     choices:    ["forms", "numbers", "same", "memory"]
//     requirements: ["test_writing_support.rust.hwucon_tailored"]
//     interactive: true
// }
//
// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//______________________________________________________________________________
//
// PURPOSE: A READER TO MEASURE ('Cargo.toml', README H-103). The parser is
//          compiled once per set of features ('tailored.rs', the Makefile),
//          all builds stand in this one program.
//
// CHOICES: forms    a text per form: which build refuses it, and how; every
//                   other build reads it as the whole one does.
//          numbers  the ends of each width, in every radix, and expressions
//                   that leave them.
//          same     4000 random texts: a build reads what the whole reader
//                   reads, or it says a fault. Never another value, never a
//                   fault less than one.
//          memory   all of it is given back, and a small text needs little.
//
// The first three are the C port's, text for text, held against its GOOD files
// by '.link': the two are tailored alike.
//______________________________________________________________________________
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

use hwut::deterministic_random::DeterministicStream;
use hwut::hwut_runner::HwutRunner;
use tailored_whole::Tailored;

struct Build { name: &'static str, read: fn(&[u8]) -> Tailored }

/// RETURN: [Build], a row per crate 'tailored_<name>', 'whole' the first.
macro_rules! build_list { ($($name:ident = $module:ident),*) => { [$(Build { name: stringify!($name), read: |text| {
    let it = $module::read(text);
    Tailored { tree: it.tree, fault: it.fault, fault_f: it.fault_f }
} }),*] } }

const BUILD: [Build; 21] = build_list![
    whole = tailored_whole, variants = tailored_variants, tables = tailored_tables, strings = tailored_strings,
    templates = tailored_templates, expressions = tailored_expressions, joins = tailored_joins, long_texts = tailored_long_texts,
    floats = tailored_floats, roman = tailored_roman, utf16 = tailored_utf16, positions = tailored_positions,
    fault_texts = tailored_fault_texts, stream = tailored_stream, repr = tailored_repr, all = tailored_all,
    int32 = tailored_int32, int16 = tailored_int16, int8 = tailored_int8, float32 = tailored_float32,
    device = tailored_device
];

const FORM_TEXT: [&str; 14] = [
    "a: 1, b: true, c: null, d: [ 1, [ ] ], e { f.g: 0x1F }",
    "a: \"x\", b: 1",
    "a: $\"x\", b: 1",
    "a: !{ 1 + 2 * 3 }, b: 1",
    "a: [ 1, 2 ], b: ~[ {a}, 3 ], c: 1",
    "a: \"\"\"\n   x\n     y }\n   \"\"\"\nb: 1",
    "a: $\"\"\"\n   x }\n   \"\"\"\nb: 1",
    "a: 1.5, b: 1",
    "a: 0rXIV, b: 1",
    "a [ x, y ] { r: [ 1, 2 ]\n s: [ 3, 4 ] }\nb: 1",
    "variants [ @OS [ WINDOWS ] ]\na: 1\n@OS.WINDOWS {\n    a: 2\n}\nb: 1",
    "given { k: 1 }\na: 1",
    "\"a key\": 1, \"b\" { c: 2 }",
    "a: 1\nb c: 2\nd: 3"
];

const NUMBER_TEXT: [&str; 53] = [
    "0", "-0", "127", "128", "-128", "-129", "- 128", "0x7F", "0x80", "-0x80", "0xFF", "0b111_1111", "0o200", "0rCXXVII",
    "0rCXXVIII", "32767", "32768", "-32768", "-32769", "0x7FFF", "0xFFFF", "-0x8000", "0rMMMCMXCIX", "2147483647",
    "2_147_483_648", "-2147483648", "-2147483649", "0x7FFF_FFFF", "0x8000_0000", "0xE000_E010", "-0x8000_0000",
    "9223372036854775807", "9223372036854775808", "-9223372036854775808", "0xFFFF_FFFF_FFFF_FFFF", "0x1_0000_0000_0000_0000",
    "00000000000000000000000000000000000000000000000000000000000000000000000000127", "!{ 127 + 1 }", "!{ -128 - 1 }",
    "!{ 64 * 2 }", "!{ -64 * 2 }", "!{ 181 * 182 }", "!{ 65536 * 32768 }", "!{ -(-128) }", "!{ 3 * 5 - 20 }", "0.5", "1e38",
    "3.5e38", "-1e39", "1e308", "1e309", "0.1", "16777217.0"
];

/// RETURN: nothing. Which build refuses which form.
fn test_forms() {
    for text in FORM_TEXT {
        println!("\n--- {}", text);
        let whole = (BUILD[0].read)(text.as_bytes());
        println!("    whole        {}", whole.tree);
        if whole.fault_f { print!("                 {}", whole.fault); }
        for build in &BUILD[1..] {
            let it = (build.read)(text.as_bytes());
            if it.tree == whole.tree && it.fault == whole.fault { continue; }
            println!("    {:<12} {}", build.name, it.tree);
            for line in it.fault.lines() { println!("                 {}", line); }
        }
        println!("    every other build as the whole");
    }
}

/// RETURN: nothing. The ends of each width.
fn test_numbers() {
    for number in NUMBER_TEXT {
        println!("\n--- {}", number);
        let text = format!("a: {}", number);
        for name in ["whole", "int32", "int16", "int8", "float32"] {
            let build = BUILD.iter().find(|build| build.name == name).expect("a build of that name");
            let it    = (build.read)(text.as_bytes());
            println!("    {:<8} {}", name, if it.fault_f { it.fault.trim_end_matches('\n') } else { &it.tree });
        }
    }
}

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

/// RETURN: nothing. Random texts, each read by every build.
fn test_same() {
    const TEXT_N: usize = 4000;
    let mut stream  = DeterministicStream::new(67);
    let mut clean_n = 0;
    let (mut wrong_n, mut read_n) = ([0; BUILD.len()], [0; BUILD.len()]);
    for _ in 0..TEXT_N {
        let text  = random_text(&mut stream);
        let whole = (BUILD[0].read)(&text);
        if !whole.fault_f { clean_n += 1; }
        for (k, build) in BUILD.iter().enumerate().skip(1) {
            let it = (build.read)(&text);
            if it.fault_f { continue; }
            read_n[k] += 1;
            //  It reads what the whole reader reads, and is silent on no text
            //  that that one says a fault of.
            if !whole.fault_f && whole.tree == it.tree { continue; }
            wrong_n[k] += 1;
            if wrong_n[k] == 1 { println!("--- {}\n{}\n    {}\n    {}", build.name, String::from_utf8_lossy(&text), whole.tree, it.tree); }
        }
    }
    println!("    texts without a fault: some {}, all {}", if clean_n > 0 { "yes" } else { "no" }, if clean_n == TEXT_N { "yes" } else { "no" });
    for (k, build) in BUILD.iter().enumerate().skip(1) {
        println!("    {:<12} reads {:<15} otherwise than the whole: {}", build.name,
                 if read_n[k] == clean_n { "every one of them," } else if read_n[k] > 0 { "some of them," } else { "NONE," }, wrong_n[k]);
    }
}

// ------------------------------------------------ the memory of this program
struct Counted;
static NOW:  AtomicUsize = AtomicUsize::new(0);
static PEAK: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for Counted {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        PEAK.fetch_max(NOW.fetch_add(layout.size(), Relaxed) + layout.size(), Relaxed);
        System.alloc(layout)
    }
    unsafe fn dealloc(&self, block: *mut u8, layout: Layout) { NOW.fetch_sub(layout.size(), Relaxed); System.dealloc(block, layout) }
}

#[global_allocator]
static COUNTED: Counted = Counted;

/// RETURN: nothing. What a text takes, on 64 bits, and that it is given back.
fn test_memory() {
    const SMALL: &str = concat!("name: \"pump-7\"\nserial: { baud: 115200, parity: \"none\" }\n",
                                "limits { temperature: 85, pressure: 12 }\nchannels: [ 1, 2, 5, 9 ]\n");
    let case_list: [(&str, &str, &str, fn(&[u8]), usize); 4] = [
        ("whole",  "a small", SMALL,   tailored_whole::read_alone,  8),
        ("whole",  "a rich",  SEED[0], tailored_whole::read_alone, 48),
        ("device", "a small", SMALL,   tailored_device::read_alone, 4),
        ("device", "a rich",  SEED[0], tailored_device::read_alone, 16),
    ];
    for (name, what, text, read, limit) in case_list {
        let before = NOW.load(Relaxed);
        PEAK.store(before, Relaxed);
        read(text.as_bytes());
        println!("    {:<7} {} text of {} bytes: all given back: {}, below {} KB at its peak: {}", name, what, text.len(),
                 NOW.load(Relaxed) == before, limit, PEAK.load(Relaxed) - before < limit * 1024);
    }
}

fn main() {
    HwutRunner::new(std::env::args().collect(), "HWUCON parser: built with less;", vec![
        ("forms",   test_forms),
        ("numbers", test_numbers),
        ("same",    test_same),
        ("memory",  test_memory),
    ]).exit();
}
