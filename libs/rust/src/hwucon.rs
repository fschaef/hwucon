// SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
//______________________________________________________________________________
//
// PURPOSE: Parse HWUCON, the specification language, into the
//          ANNOTATED TREE -- the port of 'python/hwucon.py'
//          (README-hwucon.txt): every key, every value and every block
//          carries its file-relative position.
//
//     use hwucon::{parse, parse_stream, Node};
//     let (document, fault_list) = parse("a: 1\n", "f.hocon", None);
//     let (document, fault_list) = parse(&std::fs::read("rig.conf")?, "rig.conf", None);
//     let (document, fault_list) = parse_stream(&mut std::io::stdin(), "-", None)?;
//
// 'parse' READS A TEXT OR BYTES, 'parse_stream' A STREAM (README H-67): the
// bytes of a text file -- UTF-8, with or without its mark, or UTF-16 behind
// its mark; a line ends by LF, CR LF or CR. NOTHING IS REFUSED BUT BY A
// FAULT: bytes that are no text are one fault (H-84); a reading that cannot
// be is one of the kind READING, at no place. Then, and where the room for
// faults is full, the document is empty.
//
// VARIANTS AND SYMBOL TABLES (README of 'hwut/hwucon/', sections 5 and 16):
//
//     let mut reading = Reading::of(&["OS.WINDOWS"]);
//     reading.given.push(givens(&other).unwrap());
//     let (document, fault_list) = parse(text, "f.hocon", Some(&mut reading));
//
// THE LANGUAGE, HWUCON ('hwut/hwucon/'): nested objects, lists, numbers
// (every radix, '_' between digits), 'true'/'false', 'null', '#' and '//'
// comments, ':' before a value (or a brace directly after a key), ',' or the
// line's end between two entries. A bare key is HOCON's unquoted text and a
// dot in it a path; a key in quotes is one key. A string value is written in
// double quotes; a text of several lines in
// triple quotes, laid out as Python's 'inspect.cleandoc' lays it out.
// REFUSED BY NAME: 'include', '${...}', '+='.
//
// The parser accumulates faults and recovers at the next line; it never
// panics on any text. A COLUMN COUNTS CHARACTERS (code points), as Python's.
//
// WHERE RUST DIFFERS: a scalar's value is a 'Value' -- Python's type is its
// variant ('Value::type_name' says 'int', 'float', 'str', 'bool',
// 'NoneType'). EVERY INTEGER IS 64 BIT, SIGNED (README H-32): 'Value::Int'
// holds an 'Int', an i64; the reader computes in i128 only to see what lies
// beyond, which is a fault.
//
// A READER TO MEASURE (README H-103). Whoever counts bytes leaves out what his
// texts do not hold, or his program does not ask for. Cargo does it by
// features, which bring in ('Cargo.toml'); 'build.rs' makes of them these
// switches, which leave out -- to be given by hand where 'rustc' is called
// without cargo; a plain 'rustc hwucon.rs' builds the whole reader:
//
//     --cfg hwucon_without_variants     'variants [ ... ]', '@OS.WINDOWS { ... }'
//     --cfg hwucon_without_tables       folded tables, 'pins [ a, b ] { ... }'
//     --cfg hwucon_without_strings      "..." as a value, templates and long
//                                       texts with it; a key may still carry quotes
//     --cfg hwucon_without_templates    '$"..."'
//     --cfg hwucon_without_expressions  '!{ ... }'
//     --cfg hwucon_without_joins        '~[ ... ]'
//     --cfg hwucon_without_long_texts   texts of several lines, """..."""
//     --cfg hwucon_without_floats       1.5
//     --cfg hwucon_without_roman        0rIV
//     --cfg hwucon_without_utf16        texts in UTF-16; UTF-8 is always read
//     --cfg hwucon_without_positions    the places in the TREE; a fault keeps its own
//     --cfg hwucon_without_fault_texts  what a fault says; its kind and place stay
//     --cfg hwucon_without_stream       'parse_stream', and with it 'std': what
//                                       is left needs 'alloc' alone
//     --cfg hwucon_without_repr         'Value::py_repr'
//     --cfg 'hwucon_int_bits="32"'      or "16", "8": an integer, 'Int'
//     --cfg 'hwucon_float_bits="32"'    a float, 'Float'
//
// and one that brings in:
//
//     --cfg hwucon_static_memory        'Memory<N>', an allocator of fixed size:
//                                       no heap, a full one a fault (H-105)
//
// A FORM THAT IS NOT BUILT IN IS A FAULT of the kind REFUSED where a text
// holds it, and an integer beyond the bits is a fault, never cut: WHAT IS
// READ, EVERY READER READS ALIKE -- a 32-bit float as near as it can. The
// memory is the program's: its '#[global_allocator]'.
//______________________________________________________________________________
#![no_std]
extern crate alloc;
#[cfg(not(hwucon_without_stream))]
extern crate std;
use alloc::borrow::Cow;
use alloc::boxed::Box;
use alloc::collections::{BTreeMap, BTreeSet};
#[allow(unused_imports)]                                // what is built in decides
use alloc::format;
use alloc::rc::Rc;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use core::cell::{Cell as Held, RefCell};
use core::fmt;

// --------------------------------------------- what this reader is built with

const VARIANTS:    bool = cfg!(not(hwucon_without_variants));
const TABLES:      bool = cfg!(not(hwucon_without_tables));
const STRINGS:     bool = cfg!(not(hwucon_without_strings));
const TEMPLATES:   bool = cfg!(not(hwucon_without_templates)) && STRINGS;
const EXPRESSIONS: bool = cfg!(not(hwucon_without_expressions));
const JOINS:       bool = cfg!(not(hwucon_without_joins));
const LONG_TEXTS:  bool = cfg!(not(hwucon_without_long_texts)) && STRINGS;
const ROMAN:       bool = cfg!(not(hwucon_without_roman));
const UTF16:       bool = cfg!(not(hwucon_without_utf16));
const FAULT_TEXTS: bool = cfg!(not(hwucon_without_fault_texts));
/// What looks up a name above: a place has a scope where one of them is read.
const RELATIONS:   bool = TEMPLATES || EXPRESSIONS || JOINS;

/// The memory is a 'Memory', and a full one is a fault (README H-105).
const STATIC_MEMORY: bool = cfg!(hwucon_static_memory);

/// RETURN: String, the words of a fault, as 'format!' makes them; "" where the
///         reader is built without them, and then nothing of them is left.
macro_rules! said { ($($word:tt)*) => { if FAULT_TEXTS { words(format_args!($($word)*)) } else { String::new() } } }

/// AN INTEGER OF THIS READER (README H-103): 64 bit, signed -- or 32, 16, 8 by
/// 'hwucon_int_bits'. One beyond is a fault, never cut.
#[cfg(not(any(hwucon_int_bits = "32", hwucon_int_bits = "16", hwucon_int_bits = "8")))]
pub type Int = i64;
#[cfg(hwucon_int_bits = "32")]
pub type Int = i32;
#[cfg(hwucon_int_bits = "16")]
pub type Int = i16;
#[cfg(hwucon_int_bits = "8")]
pub type Int = i8;

/// What an integer is computed in: no step over two of them leaves it, and no
/// pattern of 'Int::BITS'.
#[cfg(not(any(hwucon_int_bits = "32", hwucon_int_bits = "16", hwucon_int_bits = "8")))]
type Wide = i128;
#[cfg(any(hwucon_int_bits = "32", hwucon_int_bits = "16", hwucon_int_bits = "8"))]
type Wide = i64;
const INT_MIN: Wide = Int::MIN as Wide;
const INT_MAX: Wide = Int::MAX as Wide;

/// A FLOAT OF THIS READER: a double, or 'f32' by 'hwucon_float_bits = "32"'.
#[cfg(all(not(hwucon_without_floats), not(hwucon_float_bits = "32")))]
pub type Float = f64;
#[cfg(all(not(hwucon_without_floats), hwucon_float_bits = "32"))]
pub type Float = f32;

// ------------------------------------------------------------- the memory

/// A MEMORY SET ASIDE WHEN THE PROGRAM IS BUILT (README H-105), 'N' bytes of it.
/// The program names it as its allocator, and no heap is needed:
///
///     #[global_allocator]
///     static MEMORY: hwucon::Memory<4096> = hwucon::Memory::new();
///
/// A text that it does not hold is a fault of the kind READING, and the
/// document is empty. What else the program allocates stands in it too, and
/// finds none as with every allocator. IT SERVES NO INTERRUPT.
#[cfg(hwucon_static_memory)]
#[repr(C, align(16))]
pub struct Memory<const N: usize> { room: core::cell::UnsafeCell<[u8; N]> }

#[cfg(hwucon_static_memory)]
mod memory {
    //! Blocks without a gap between them, each behind a word that holds its
    //! length, a multiple of ALIGN, and below that the mark USED.
    use core::alloc::{GlobalAlloc, Layout};
    use core::cell::UnsafeCell;
    use core::ptr::{copy_nonoverlapping, null_mut};
    use core::sync::atomic::{AtomicBool, AtomicPtr, AtomicUsize, Ordering::{Acquire, Relaxed, Release}};

    /// What the reader's own integers ask for; what a program stores, asks no more.
    pub const ALIGN: usize = if core::mem::align_of::<super::Wide>() > 8 { 16 } else { 8 };
    pub const WORD:  usize = core::mem::size_of::<usize>();
    const USED:  usize = 1;

    /// Which memory it is that serves the program: its blocks, and their bytes;
    /// null, none has served yet.
    static BLOCKS: AtomicPtr<u8> = AtomicPtr::new(null_mut());
    static LENGTH: AtomicUsize   = AtomicUsize::new(0);
    /// 'N' of it, as a fault says it.
    pub static SIZE: AtomicUsize = AtomicUsize::new(0);
    /// The parse asked for more than there is ('hold'): it ends.
    static FULL:   AtomicBool    = AtomicBool::new(false);
    /// A symbol table found no room: the next parse says so.
    static SHORT:  AtomicBool    = AtomicBool::new(false);
    static BUSY:   AtomicBool    = AtomicBool::new(false);

    /// RETURN: what 'act' returns, no other thread in the memory meanwhile.
    fn alone<T>(act: impl FnOnce() -> T) -> T {
        #[cfg(target_has_atomic = "8")]
        while BUSY.compare_exchange_weak(false, true, Acquire, Relaxed).is_err() { core::hint::spin_loop(); }
        let result = act();
        BUSY.store(false, Release);
        result
    }

    /// The blocks from 'begin' to 'end'. Every function: 'at' is a block's word.
    #[derive(Clone, Copy)]
    struct Blocks { begin: *mut u8, end: *mut u8 }

    impl Blocks {
        /// RETURN: usize, the bytes that a block for 'size' takes, its word among them.
        fn need(size: usize) -> usize { (size + WORD + ALIGN - 1) / ALIGN * ALIGN }
        unsafe fn word(at: *mut u8) -> usize { (at as *mut usize).read() }
        unsafe fn set(at: *mut u8, word: usize) { (at as *mut usize).write(word) }
        unsafe fn used_f(at: *mut u8) -> bool { Self::word(at) & USED != 0 }
        unsafe fn length(at: *mut u8) -> usize { Self::word(at) & !USED }

        /// RETURN: usize, the length of the free block 'at', the free ones behind
        ///         it now part of it.
        unsafe fn joined(self, at: *mut u8) -> usize {
            let mut n = Self::length(at);
            while at.add(n) < self.end && !Self::used_f(at.add(n)) { n += Self::length(at.add(n)); }
            Self::set(at, n);
            n
        }

        /// RETURN: Some(block, its length), the first free one of 'need' bytes or
        ///         more; None, there is none.
        unsafe fn free(self, need: usize) -> Option<(*mut u8, usize)> {
            let mut at = self.begin;
            while at < self.end {
                if !Self::used_f(at) {
                    let n = self.joined(at);
                    if n >= need { return Some((at, n)); }
                }
                at = at.add(Self::length(at));
            }
            None
        }

        /// RETURN: *mut u8, what the block 'at' holds: its first 'need' of 'length'
        ///         bytes are in use, the others a free block.
        unsafe fn cut(at: *mut u8, length: usize, need: usize) -> *mut u8 {
            if length > need { Self::set(at.add(need), length - need); }
            Self::set(at, need | USED);
            at.add(WORD)
        }

        unsafe fn take(self, need: usize) -> *mut u8 {
            match self.free(need) { Some((at, length)) => Self::cut(at, length, need), None => null_mut() }
        }
    }

    impl<const N: usize> super::Memory<N> {
        /// RETURN: Memory, none of it in use.
        pub const fn new() -> Self { super::Memory { room: UnsafeCell::new([0; N]) } }

        /// RETURN: Blocks, those of this memory; where it is used the first time,
        ///         one free block is all of it.
        fn blocks(&self) -> Blocks {
            //  What stands behind a word is aligned: the first word stands that
            //  much before.
            let skip  = ALIGN - WORD;
            let n     = N.saturating_sub(skip) / ALIGN * ALIGN;
            let begin = unsafe { (self.room.get() as *mut u8).add(skip) };
            if n > 0 && unsafe { Blocks::word(begin) } == 0 { unsafe { Blocks::set(begin, n) } }
            LENGTH.store(n, Relaxed);
            SIZE.store(N, Relaxed);
            BLOCKS.store(begin, Relaxed);
            Blocks { begin, end: unsafe { begin.add(n) } }
        }
    }

    impl<const N: usize> Default for super::Memory<N> { fn default() -> Self { Self::new() } }

    //  One thread at a time is in it ('alone').
    unsafe impl<const N: usize> Sync for super::Memory<N> {}

    unsafe impl<const N: usize> GlobalAlloc for super::Memory<N> {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            if layout.align() > ALIGN || layout.size() > N { return null_mut(); }
            alone(|| self.blocks().take(Blocks::need(layout.size())))
        }

        unsafe fn dealloc(&self, block: *mut u8, _: Layout) {
            alone(|| { let at = block.sub(WORD); Blocks::set(at, Blocks::length(at)); })
        }

        unsafe fn realloc(&self, block: *mut u8, layout: Layout, size: usize) -> *mut u8 {
            if size > N { return null_mut(); }
            alone(|| {
                let (blocks, at, need) = (self.blocks(), block.sub(WORD), Blocks::need(size));
                let mut length = Blocks::length(at);
                if length < need && at.add(length) < blocks.end && !Blocks::used_f(at.add(length)) {
                    let further = blocks.joined(at.add(length));
                    if length + further >= need { length += further; }
                }
                if length >= need { return Blocks::cut(at, length, need); }
                let new = blocks.take(need);
                if !new.is_null() {
                    copy_nonoverlapping(block, new, layout.size());
                    Blocks::set(at, length);
                }
                new
            })
        }
    }

    /// RETURN: bool, 'size' bytes are there in one piece, and so are as many
    ///         smaller ones that together take no more; else the memory is FULL.
    ///         true, where the program has another allocator.
    pub fn hold(size: usize) -> bool {
        if BLOCKS.load(Relaxed).is_null() { drop(core::hint::black_box(alloc::boxed::Box::new(0u8))); }
        alone(|| {
            let begin = BLOCKS.load(Relaxed);
            if begin.is_null() { return true; }
            let blocks = Blocks { begin, end: unsafe { begin.add(LENGTH.load(Relaxed)) } };
            let held_f = size <= LENGTH.load(Relaxed) && unsafe { blocks.free(Blocks::need(size)) }.is_some();
            if !held_f { FULL.store(true, Relaxed); }
            held_f
        })
    }

    pub fn full_f() -> bool { FULL.load(Relaxed) }
    /// RETURN: nothing; what was full is looked at anew.
    pub fn begin() { FULL.store(false, Relaxed); }
    /// RETURN: nothing; a symbol table was not made as a whole.
    pub fn shorten() { FULL.store(false, Relaxed); SHORT.store(true, Relaxed); }
    /// RETURN: bool, one was not, since this was asked last.
    pub fn short_f() -> bool { let f = SHORT.load(Relaxed); SHORT.store(false, Relaxed); f }
}

/// WHO TAKES MEMORY ASKS FIRST: 'room(n)' before what depends on the text -- and
/// what does not, a few boxes of a fixed size between two such questions, is
/// within STEP. So a full 'Memory' is noticed while there is enough left to
/// come to an end; a parse that noticed reads on into nothing and stops.
/// MEASURED 2027-01-02, at most 448 bytes on 64 bits and 305 on 32; that no size
/// of the memory ends in the allocator, 'test-room.rs' shows.
const STEP: usize = if cfg!(target_pointer_width = "64") { 768 } else { 448 };

/// RETURN: bool, 'size' bytes may be taken; always, where the reader is built
///         without 'static_memory'.
#[cfg_attr(hwucon_static_memory, inline(never))]
fn room(size: usize) -> bool {
    #[cfg(hwucon_static_memory)]
    { memory::hold(size + STEP) }
    #[cfg(not(hwucon_static_memory))]
    { let _ = (size, STEP); true }
}

/// RETURN: bool, a question for room was answered with no: the text has ended.
#[inline(always)]
fn full_f() -> bool {
    #[cfg(hwucon_static_memory)]
    { memory::full_f() }
    #[cfg(not(hwucon_static_memory))]
    { false }
}

/// What a block takes beside what it holds, at most.
const BLOCK: usize = 3 * core::mem::size_of::<usize>();

/// RETURN: usize, what an insertion into a map of 'K' to 'V' takes at most: a
///         node of eleven on each of three levels.
const fn mapped<K, V>() -> usize { 3 * (11 * (core::mem::size_of::<K>() + core::mem::size_of::<V>()) + 12 * core::mem::size_of::<usize>() + BLOCK) }

/// RETURN: usize, the bytes that 'list' takes to hold 'n' more; 0, it holds them.
fn growth<T>(list: &Vec<T>, n: usize) -> usize {
    if list.len() + n <= list.capacity() { return 0; }
    (list.capacity() * 2).max(list.len() + n).max(4) * core::mem::size_of::<T>()
}

/// RETURN: bool, 'list' takes 'n' more.
fn grown_by<T>(list: &mut Vec<T>, n: usize) -> bool {
    if !STATIC_MEMORY || list.len() + n <= list.capacity() { return true; }
    if !room(growth(list, n)) { return false; }
    list.reserve(n);
    true
}

/// RETURN: Some(Vec), the last 'n' of 'list', taken from it; None, there is no room.
fn last_of<T>(list: &mut Vec<T>, n: usize) -> Option<Vec<T>> {
    if list.len() < n || !room(n * core::mem::size_of::<T>()) { None } else { Some(list.split_off(list.len() - n)) }
}

/// RETURN: nothing; 'item' stands at the end of 'list' -- nowhere, where there
///         is no room.
fn put<T>(list: &mut Vec<T>, item: T) { if grown_by(list, 1) { list.push(item); } }

/// RETURN: bool, 'n' bytes more go into 'text'.
fn longer(text: &mut String, n: usize) -> bool {
    !STATIC_MEMORY || text.len() + n <= text.capacity() || room((text.capacity() * 2).max(text.len() + n).max(8))
}

/// RETURN: nothing; 'c' stands at the end of 'text', or 'further' does.
fn add(text: &mut String, c: char) { if longer(text, 4) { text.push(c); } }
fn add_str(text: &mut String, further: &str) { if longer(text, further.len()) { text.push_str(further); } }

/// RETURN: String, equal to 'text'; "", where there is no room.
fn copy_of(text: &str) -> String { if room(text.len()) { String::from(text) } else { String::new() } }

/// RETURN: String, the characters 'text'; "", where there is no room.
fn string(text: &[char]) -> String {
    let n = text.iter().map(|c| c.len_utf8()).sum();
    if !room(n) { return String::new(); }
    let mut result = String::with_capacity(n);
    result.extend(text);
    result
}

/// RETURN: Vec<String>, equal to 'list'; empty, where there is no room.
fn copies(list: &[String]) -> Vec<String> {
    if room(list.iter().map(|text| text.len() + BLOCK + core::mem::size_of::<String>()).sum()) { list.to_vec() } else { Vec::new() }
}

/// RETURN: Vec<String>, the parts of 'text' between its dots; one "", where there
///         is no room.
fn parts(text: &str) -> Vec<String> {
    let n = text.split('.').count();
    if !room(text.len() + n * (core::mem::size_of::<String>() + 2 * BLOCK)) { return vec![String::new()]; }
    let mut result = Vec::with_capacity(n);
    result.extend(text.split('.').map(String::from));
    result
}

/// What a fault names many of.
trait Many {
    /// RETURN: Vec<String>, the texts; those that there is room for.
    fn list(self) -> Vec<String>;
}
impl<I: Iterator<Item = String>> Many for I {
    fn list(self) -> Vec<String> {
        let mut result = Vec::new();
        for text in self { put(&mut result, text); }
        result
    }
}

/// RETURN: String, the texts of 'list', 'between' between them.
fn joined(list: &[String], between: &str) -> String {
    if room(list.iter().map(|text| text.len() + between.len()).sum()) { list.join(between) } else { String::new() }
}

/// RETURN: String, what 'said!' makes of a fault's words, in one piece.
fn words(said: fmt::Arguments) -> String {
    struct Count(usize);
    impl fmt::Write for Count { fn write_str(&mut self, s: &str) -> fmt::Result { self.0 += s.len(); Ok(()) } }
    let mut count = Count(0);
    let _ = fmt::write(&mut count, said);
    if !room(count.0) { return String::new(); }
    let mut result = String::with_capacity(count.0);
    let _ = fmt::write(&mut result, said);
    result
}

/// What kind a fault is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EParseFault {
    /// The text does not parse.
    Syntax,
    /// A construct that does not exist here, by name.
    Refused,
    /// What the text was to be read for cannot be; such a fault stands at no
    /// place (line 0).
    Reading,
}

impl EParseFault {
    /// RETURN: &str, the kind's name as Python's enum prints it: 'SYNTAX',
    ///         'REFUSED', 'READING'.
    pub fn name(&self) -> &'static str {
        match self { EParseFault::Syntax => "SYNTAX", EParseFault::Refused => "REFUSED", EParseFault::Reading => "READING" }
    }
}

/// One place in one file; 1-based, as an editor counts.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Position {
    pub line:   u32,
    pub column: u32,
}

/// Where a text begins.
const BEGIN: Position = Position { line: 1, column: 1 };

impl fmt::Display for Position {
    /// RETURN: fmt::Result; 'line:column' was written.
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, "{}:{}", self.line, self.column) }
}

/// A PLACE IN THE TREE: a 'Position' -- or, where the reader is built without
/// them, nothing, of no size: 'line' and 'column' are no fields of it.
#[cfg(not(hwucon_without_positions))]
pub type NodePosition = Position;
#[cfg(hwucon_without_positions)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct NodePosition;

/// RETURN: NodePosition, of 'position'.
#[cfg(not(hwucon_without_positions))]
fn in_tree(position: Position) -> NodePosition { position }
#[cfg(hwucon_without_positions)]
fn in_tree(_: Position) -> NodePosition { NodePosition }

/// One fault of the parse, where it stands and what it is.
#[derive(Clone, Debug, PartialEq)]
pub struct ParseFault {
    pub kind:     EParseFault,
    pub file:     String,
    pub position: Position,
    pub message:  String,
}

impl fmt::Display for ParseFault {
    /// RETURN: fmt::Result; 'file:line:column: KIND: message' was written
    ///         -- 'file: READING: message' for a reading that cannot be.
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        if self.kind == EParseFault::Reading { return write!(f, "{}: READING: {}", self.file, self.message); }
        write!(f, "{}:{}: {}: {}", self.file, self.position, self.kind.name(), self.message)
    }
}

/// One scalar's value, Python's type as the variant.
#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    /// 'null', and an empty value: Python's None.
    Null,
    Bool(bool),
    Int(Int),
    #[cfg(not(hwucon_without_floats))]
    Float(Float),
    #[cfg(not(hwucon_without_strings))]
    Str(String),
}

impl Value {
    /// RETURN: &str, Python's type name of the value: 'NoneType', 'bool',
    ///         'int', 'float', 'str'.
    pub fn type_name(&self) -> &'static str {
        match self {
            Value::Null => "NoneType", Value::Bool(_) => "bool", Value::Int(_) => "int",
            #[cfg(not(hwucon_without_floats))]
            Value::Float(_) => "float",
            #[cfg(not(hwucon_without_strings))]
            Value::Str(_) => "str",
        }
    }
}

//  TEXT AS PYTHON PRINTS IT, what 'Value::py_repr' needs of it: the parser
//  stands alone and takes nothing of hwut's support.
/// RETURN: String, 'x' as Python's 'repr(float)' writes it -- the shortest
///         decimal that reads back to the same double, fixed notation where
///         the decimal point falls in (-4, 16], exponential else ('1e-05',
///         '1e+16'); 'nan', 'inf', '-inf', '-0.0' as Python names them.
#[cfg(not(any(hwucon_without_repr, hwucon_without_floats)))]
fn float_repr(x: Float) -> String {
    if x.is_nan() { return "nan".to_string(); }
    if x.is_infinite() { return if x < 0.0 { "-inf" } else { "inf" }.to_string(); }
    if x == 0.0 { return if x.is_sign_negative() { "-0.0" } else { "0.0" }.to_string(); }
    //  THE SHORTEST CORRECTLY ROUNDED DIGITS THAT READ BACK -- Python's
    //  choice. '{:e}' alone is shortest too, but breaks an exact tie upward
    //  (160141142283143.125 -> '...13'), where Python rounds to even.
    let text = (0..17).map(|p| format!("{:.*e}", p, x))
                      .find(|t| t.parse::<Float>() == Ok(x)).unwrap_or_else(|| format!("{:e}", x));
    let (mantissa, exponent) = text.split_once('e').unwrap();
    let exponent: i32 = exponent.parse().unwrap();
    let (sign, mantissa) = match mantissa.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None       => ("", mantissa),
    };
    let mut digits: String = mantissa.chars().filter(|c| *c != '.').collect();
    while digits.len() > 1 && digits.ends_with('0') { digits.pop(); }
    let n     = digits.len() as i32;
    let point = exponent + 1;                    // value = 0.<digits> * 10^point
    let body = if point > -4 && point <= 16 {
        if point <= 0 {
            format!("0.{}{}", "0".repeat((-point) as usize), digits)
        } else if point >= n {
            format!("{}{}.0", digits, "0".repeat((point - n) as usize))
        } else {
            format!("{}.{}", &digits[..point as usize], &digits[point as usize..])
        }
    } else {
        let e    = point - 1;
        let sign = if e < 0 { '-' } else { '+' };
        if n > 1 { format!("{}.{}e{}{:02}", &digits[..1], &digits[1..], sign, e.abs()) }
        else     { format!("{}e{}{:02}", digits, sign, e.abs()) }
    };
    format!("{}{}", sign, body)
}

/// RETURN: String, 'text' in the quotes Python's repr chooses -- single, or
///         double where it holds a single quote and no double one -- with the
///         backslash, that quote and what does not print escaped; UTF-8
///         from 0x80 on as it stands.
#[cfg(not(any(hwucon_without_repr, hwucon_without_strings)))]
fn str_repr(text: &str) -> String {
    let data     = text.as_bytes();
    let single_f = data.contains(&b'\'');
    let double_f = data.contains(&b'"');
    let quote    = if single_f && !double_f { b'"' } else { b'\'' };
    let mut out: Vec<u8> = Vec::with_capacity(data.len() + 3);
    out.push(quote);
    for &c in data {
        match c {
            b'\\'                => out.extend_from_slice(b"\\\\"),
            _ if c == quote      => { out.push(b'\\'); out.push(quote); }
            b'\n'                => out.extend_from_slice(b"\\n"),
            b'\t'                => out.extend_from_slice(b"\\t"),
            b'\r'                => out.extend_from_slice(b"\\r"),
            _ if c < 0x20 || c == 0x7f
                                 => out.extend_from_slice(format!("\\x{:02x}", c).as_bytes()),
            _                    => out.push(c),
        }
    }
    out.push(quote);
    String::from_utf8_lossy(&out).into_owned()
}

#[cfg(not(hwucon_without_repr))]
impl Value {
    /// RETURN: String, the value as Python's 'repr()' writes it.
    pub fn py_repr(&self) -> String {
        match self {
            Value::Null      => "None".to_string(),
            Value::Bool(b)   => if *b { "True" } else { "False" }.to_string(),
            Value::Int(n)    => n.to_string(),
            #[cfg(not(hwucon_without_floats))]
            Value::Float(x)  => float_repr(*x),
            #[cfg(not(hwucon_without_strings))]
            Value::Str(s)    => str_repr(s),
        }
    }
}

/// One scalar value.
#[derive(Clone, Debug, PartialEq)]
pub struct ScalarNode { pub value: Value, pub position: NodePosition }

impl ScalarNode {
    /// RETURN: Some(u64), the UNSIGNED reading of an integer -- its 64-bit
    ///         two's complement pattern, -1 reads 18446744073709551615
    ///         (intend/61 o-6); None where the value is no integer.
    pub fn as_unsigned64(&self) -> Option<u64> {
        match self.value { Value::Int(n) => Some(n as i64 as u64), _ => None }
    }
}

/// One list of nodes.
#[derive(Clone, Debug, PartialEq)]
pub struct ListNode { pub item_list: Vec<Node>, pub position: NodePosition }

/// What holds nodes: a list, or an object without its 'given'.
enum Nest { List(Vec<Node>), Object(Vec<Entry>) }

impl Nest {
    /// RETURN: Some(Nest), what 'node' holds, one node at least: 'node' is empty
    ///         then, but for an object's 'given'; None, it holds none.
    fn of(node: &mut Node) -> Option<Nest> {
        match node {
            Node::List(list)     if !list.item_list.is_empty()    => Some(Nest::List(core::mem::take(&mut list.item_list))),
            Node::Object(object) if !object.entry_list.is_empty() => Some(Nest::Object(core::mem::take(&mut object.entry_list))),
            _ => None,
        }
    }

    /// RETURN: Some(Node), the last one, taken out; None, there is none left.
    fn pop(&mut self) -> Option<Node> {
        match self { Nest::List(list) => list.pop(), Nest::Object(list) => list.pop().map(|entry| entry.node) }
    }

    /// RETURN: nothing; 'node' stands first, where one was taken out before: no
    ///         memory is needed.
    fn hide(&mut self, node: Node) {
        let position = in_tree(BEGIN);
        match self {
            Nest::List(list)   => { list.push(node); let n = list.len(); list.swap(0, n - 1); }
            Nest::Object(list) => { list.push(Entry { key: String::new(), key_position: position, node }); let n = list.len(); list.swap(0, n - 1); }
        }
    }

    /// RETURN: Node, that holds what this one holds.
    fn node(self) -> Node {
        let position = in_tree(BEGIN);
        match self {
            Nest::List(item_list)    => Node::List(ListNode { item_list, position }),
            Nest::Object(entry_list) => { let mut object = ObjectNode::empty(position); object.entry_list = entry_list; Node::Object(object) }
        }
    }
}

/// RETURN: nothing; what 'nest' holds is given back, however deep: NO CALL PER
///         LEVEL (2026-12-20) AND NO MEMORY. What waits is hidden in what is
///         being given back, in the place of a node that was taken out.
fn dropped_flat(mut nest: Nest) {
    while let Some(mut node) = nest.pop() {
        loop {
            if let Some(mut inner) = Nest::of(&mut node) {
                //  An object's 'given' waits where the object stood.
                if matches!(&node, Node::Object(object) if object.given.is_some()) { nest.hide(node); }
                node = inner.pop().expect("one at least");
                if !matches!(&nest, Nest::List(list) if list.is_empty()) && !matches!(&nest, Nest::Object(list) if list.is_empty()) {
                    inner.hide(nest.node());
                }
                nest = inner;
                continue;
            }
            let given = if let Node::Object(object) = &mut node { object.given.take() } else { None };
            match given { Some(given) => node = Node::Object(*given), None => break }
        }
    }
}

impl Drop for ListNode {
    fn drop(&mut self) { if !self.item_list.is_empty() { dropped_flat(Nest::List(core::mem::take(&mut self.item_list))); } }
}

/// One key with its value inside an object.
#[derive(Clone, Debug, PartialEq)]
pub struct Entry { pub key: String, pub key_position: NodePosition, pub node: Node }

/// One object: ordered entries, duplicate keys refused at parse.
#[derive(Clone, Debug, PartialEq)]
pub struct ObjectNode {
    pub position:   NodePosition,
    pub entry_list: Vec<Entry>,
    /// The object of its 'given { }' block, no entry of it; None, none.
    pub given:      Option<Box<ObjectNode>>,
    /// The variants declared -- "OS", "OS.WINDOWS" --, in the order declared:
    /// the document's and a symbol table's alone.
    #[cfg(not(hwucon_without_variants))]
    pub variants:   Vec<String>,
}

impl Drop for ObjectNode {
    fn drop(&mut self) {
        let mut given = self.given.take();
        if !self.entry_list.is_empty() { dropped_flat(Nest::Object(core::mem::take(&mut self.entry_list))); }
        //  A 'given' in a 'given', one after the other.
        while let Some(mut object) = given { given = object.given.take(); }
    }
}

/// WHAT A TEXT IS READ FOR (README sections 5 and 16): 'variant_set' names the
/// variants, without '@', at most one per namespace; 'given' HANDS IN SYMBOL
/// TABLES -- of 'givens' or of 'symbol_table' --, the first looked at first.
/// 'parse_for' fills in 'triggered', the variants whose section applied, and
/// 'seen', every variant the text holds a section for.
#[derive(Clone, Debug, Default)]
pub struct Reading {
    #[cfg(not(hwucon_without_variants))]
    pub variant_set: BTreeSet<String>,
    pub given:       Vec<ObjectNode>,
    #[cfg(not(hwucon_without_variants))]
    pub triggered:   BTreeSet<String>,
    #[cfg(not(hwucon_without_variants))]
    pub seen:        BTreeSet<String>,
    /// THE ROOM FOR FAULTS: 0, every fault is collected; N, the reading
    /// stops at the N-th fault, and the document is empty.
    pub fault_max:   usize,
}

impl Reading {
    /// RETURN: nothing; what came of an earlier reading is forgotten.
    fn begin(&mut self) {
        #[cfg(not(hwucon_without_variants))]
        { self.triggered.clear(); self.seen.clear(); }
    }

    /// RETURN: nothing; what came of the parse 'p' stands here.
    fn take(&mut self, p: &mut Parse) {
        #[cfg(not(hwucon_without_variants))]
        { self.seen.append(&mut p.seen); self.triggered.append(&mut p.triggered); }
        #[cfg(hwucon_without_variants)]
        let _ = p;
    }

    /// RETURN: Reading, for the variants 'name_list', no table handed in.
    #[cfg(not(hwucon_without_variants))]
    pub fn of(name_list: &[&str]) -> Reading {
        Reading { variant_set: name_list.iter().map(|s| s.to_string()).collect(), ..Reading::default() }
    }
}

impl Value {
    /// RETURN: usize, the bytes of the text that it holds.
    fn text_n(&self) -> usize {
        match self {
            #[cfg(not(hwucon_without_strings))]
            Value::Str(text) => text.len(),
            _ => 0,
        }
    }
}

impl ObjectNode {
    /// RETURN: usize, the bytes that a copy of it takes, at most.
    #[cfg(hwucon_static_memory)]
    fn weight(&self) -> usize {
        let (mut total, mut waiting) = (0, vec![self]);
        fn of<'a>(node: &'a Node, total: &mut usize, waiting: &mut Vec<&'a ObjectNode>) {
            let mut inner: Vec<&Node> = vec![node];
            while let Some(node) = inner.pop() {
                match node {
                    Node::Scalar(scalar) => *total += scalar.value.text_n() + BLOCK,
                    Node::List(list)     => { *total += list.item_list.len() * core::mem::size_of::<Node>() + BLOCK; for item in &list.item_list { put(&mut inner, item); } }
                    Node::Object(object) => put(waiting, object),
                }
            }
        }
        while let Some(object) = waiting.pop() {
            if full_f() { break; }
            total += core::mem::size_of::<ObjectNode>() + 2 * BLOCK;
            for entry in &object.entry_list {
                total += entry.key.len() + BLOCK + core::mem::size_of::<Entry>();
                of(&entry.node, &mut total, &mut waiting);
            }
            if let Some(own) = &object.given { put(&mut waiting, own); }
        }
        total
    }

    /// RETURN: ObjectNode, at 'position', without an entry.
    fn empty(position: NodePosition) -> ObjectNode {
        ObjectNode { position, entry_list: Vec::new(), given: None,
                     #[cfg(not(hwucon_without_variants))]
                     variants: Vec::new() }
    }

    /// RETURN: &[String], the variants declared; none, where the reader is built
    ///         without them.
    #[cfg(not(hwucon_without_variants))]
    fn declared(&self) -> &[String] { &self.variants }
    #[cfg(hwucon_without_variants)]
    fn declared(&self) -> &[String] { &[] }

    /// RETURN: ObjectNode, this one, declaring 'name_list'.
    #[cfg(not(hwucon_without_variants))]
    fn declaring(mut self, name_list: &[String]) -> ObjectNode { self.variants = name_list.to_vec(); self }
    #[cfg(hwucon_without_variants)]
    fn declaring(self, _: &[String]) -> ObjectNode { self }

    /// RETURN: Some(&Entry), the entry named 'key'; None, no such entry.
    pub fn get(&self, key: &str) -> Option<&Entry> { self.entry_list.iter().find(|e| e.key == key) }

    /// RETURN: Vec<&str>, the keys in written order.
    pub fn keys(&self) -> Vec<&str> { self.entry_list.iter().map(|e| e.key.as_str()).collect() }
}

/// A value of the tree: a scalar, a list or an object.
#[derive(Clone, Debug, PartialEq)]
pub enum Node {
    Scalar(ScalarNode),
    List(ListNode),
    Object(ObjectNode),
}

const SIGN_SET: [&str; 2] = ["+", "-"];
const NULL_SET: [&str; 1] = ["null"];
//  WORDS THAT ARE NO VALUE ANY MORE (intend/61 o-10, ruled 2026-12-19): 'yes'
//  and 'no' -- the Norway problem -- and the other spellings of nothing.
const RETIRED_DB: [(&str, &str); 5] = [("yes", "true"), ("no", "false"), ("nil", "null"),
                                       ("none", "null"), ("nihil", "null")];
//  A BARE KEY FOLLOWS HOCON'S UNQUOTED TEXT (intend/61 o-10): none of these
//  characters, no '//', no line end; a blank INSIDE it is part of the key.
const KEY_STOP: &str = "$\"{}[]:=,+#`^?!@*&\\";

/// A CHARACTER THAT LOOKS LIKE A BLANK, OR LIKE NOTHING, IS NONE OF THEM
/// (README H-83, ruled 2026-12-22): it ends a token and is a fault where it
/// stands. One fixed list, the same in every parser, never
/// 'char::is_whitespace'.
const FOREIGN_RANGE_LIST: [(u32, u32); 14] = [
    (0x0001, 0x0008), (0x000B, 0x000C), (0x000E, 0x001F), (0x007F, 0x00A0),
    (0x00AD, 0x00AD), (0x061C, 0x061C), (0x1680, 0x1680), (0x2000, 0x200B),
    (0x200E, 0x200F), (0x2028, 0x202F), (0x205F, 0x2060), (0x2066, 0x2069),
    (0x3000, 0x3000), (0xFEFF, 0xFEFF),
];

/// RETURN: bool, 'c' is one of 'set', whose characters are ASCII.
fn among(c: char, set: &str) -> bool { set.bytes().any(|x| x as u32 == c as u32) }

/// RETURN: bool, 'c' is foreign: no blank, though it looks like one or like
///         nothing.
fn foreign_f(c: char) -> bool { FOREIGN_RANGE_LIST.iter().any(|(a, b)| (*a..=*b).contains(&(c as u32))) }

/// RETURN: String, the fault's message for the foreign character 'c'.
fn foreign_text(c: char) -> String {
    said!("U+{:04X} cannot stand outside quotes and comments: a blank is a space or a tab", c as u32)
}

/// RETURN: usize, the index of the first character at or after 'i' that is
///         neither a blank nor foreign.
fn gap_end(text: &[char], mut i: usize) -> usize {
    while i < text.len() && (text[i] == ' ' || text[i] == '\t' || foreign_f(text[i])) { i += 1; }
    i
}

/// RETURN: Some(usize), the index of the first foreign character in [i, end)
///         that stands in no double quotes; None, none does.
fn foreign_index(text: &[char], mut i: usize, end: usize) -> Option<usize> {
    while i < end {
        if foreign_f(text[i]) { return Some(i); }
        if text[i] == '"' {
            i += 1;
            while i < end && text[i] != '"' { i += if text[i] == '\\' { 2 } else { 1 }; }
        }
        i += 1;
    }
    None
}

/// RETURN: nothing; the foreign character at index 'i' of the line is a fault at
///         its own place -- where the entry being read has named none on this
///         line yet (README H-83).
fn say_foreign(cursor: &Cursor, p: &mut Parse, i: usize) {
    if p.foreign_line == Some(cursor.i_line) { return; }
    if p.mute == 0 { p.foreign_line = Some(cursor.i_line); }
    syntax(p, cursor.at(i), foreign_text(cursor.text()[i]));
}

/// RETURN: bool, a foreign character stood at the cursor, blanks before it
///         passed over: it is named, and the cursor stands behind it, further
///         ones and the blanks among them. Where none did, the cursor stays.
fn step_foreign(cursor: &mut Cursor, p: &mut Parse) -> bool {
    let k = blank_end(cursor.text(), cursor.i_col);
    if !cursor.text().get(k).map_or(false, |c| foreign_f(*c)) { return false; }
    say_foreign(cursor, p, k);
    cursor.i_col = gap_end(cursor.text(), k);
    true
}

/// RETURN: String, the bare key that begins at 'i' -- HOCON's unquoted text:
///         up to the first character of KEY_STOP, a foreign one, a '//' or the line's end,
///         blanks at its end dropped; empty where none begins there.
fn bare_key(text: &[char], i: usize) -> String {
    let i = i.min(text.len());
    let mut k = i;
    while k < text.len() && !among(text[k], KEY_STOP) && !foreign_f(text[k]) && !(text[k] == '/' && text.get(k + 1) == Some(&'/')) { k += 1; }
    while k > i && (text[k - 1] == ' ' || text[k - 1] == '\t') { k -= 1; }
    string(&text[i..k])
}

/// RETURN: bool, true where 'c' is a blank as Python's regex '\s' says.
fn py_isspace(c: char) -> bool { c.is_whitespace() || ('\x1c'..='\x1f').contains(&c) }

/// RETURN: bool, true where 'c' ends a token: '[\s{}\[\]=,:"#]'.
// A BLANK IS ' ' OR TAB, as the grammar says (python hwucon, 2026-12-20).
fn ends_token(c: char) -> bool { c == ' ' || c == '\t' || among(c, "{}[]=,:\"#") || foreign_f(c) }

/// Walks the lines character by character; every position it reports is
/// file-relative through the lines' offsets.
struct Cursor<'a> {
    line_list: &'a [&'a str],
    /// THE CURRENT LINE'S CHARACTERS, and no other's: 'goto' reads them.
    chars:     Vec<char>,
    i_line:    usize,
    i_col:     usize,
    /// Set where the room for faults is full: the text has ended.
    stop:      Rc<Held<bool>>,
}

const EMPTY: &[char] = &[];

impl<'a> Cursor<'a> {
    /// RETURN: Cursor at the first character of 'line_list'.
    fn new(line_list: &'a [&'a str]) -> Cursor<'a> {
        let mut cursor = Cursor { line_list, chars: Vec::new(), i_line: 0, i_col: 0, stop: Rc::new(Held::new(false)) };
        cursor.read_line();
        cursor
    }

    /// RETURN: Place, where the cursor stands, for 'goto'.
    fn place(&self) -> Place { (self.i_line, self.i_col) }

    /// RETURN: nothing; the cursor stands at 'place'.
    fn goto(&mut self, place: Place) {
        if place.0 != self.i_line {
            self.i_line = place.0;
            self.read_line();
        }
        self.i_col = place.1;
    }

    /// RETURN: nothing; 'chars' are those of the line 'i_line'.
    fn read_line(&mut self) {
        self.chars.clear();
        let Some(line) = self.line_list.get(self.i_line) else { return };
        let n = line.chars().count();
        if n > self.chars.capacity() {
            if !room(n * core::mem::size_of::<char>()) { return; }
            self.chars.reserve_exact(n);
        }
        self.chars.extend(line.chars());
    }

    /// RETURN: Position, file-relative, of the character 'i' of the line.
    fn at(&self, i: usize) -> Position { position_of(self.i_line, i) }

    /// RETURN: &[char], the current line's characters ('' beyond the last).
    fn text(&self) -> &[char] { &self.chars }

    /// RETURN: bool, no character remains.
    fn at_end(&self) -> bool { self.i_line >= self.line_list.len() || self.stop.get() || full_f() }

    /// RETURN: Option<char>, the character 'ahead' places from here on this
    ///         line; Some('\n') at this line's end; None beyond the last line
    ///         (Python's '').
    fn peek(&self, ahead: usize) -> Option<char> {
        if self.at_end() { return None; }
        Some(*self.text().get(self.i_col + ahead).unwrap_or(&'\n'))
    }

    /// RETURN: nothing; steps 'n' characters WITHIN the current line.
    fn skip(&mut self, n: usize) { self.i_col += n; }

    /// RETURN: nothing. Steps over what is left of a faulty entry or value:
    /// to the beginning of the next line -- or, where it stands on this line,
    /// to the closer of 'closer_set' that closes what was open before the
    /// fault, outside a string. A fault in 'a { c++: 1 }' so leaves the brace
    /// to its object (reported 2026-12-20). An entry stops at '}' alone,
    /// which a body always takes; a value at ']' too, which its list takes.
    /// RETURN: nothing. Steps over the rest of a bare value that is no value
    /// -- to the ',', the closer, the comment or the line's end that ends
    /// what HOCON would read as ONE unquoted string: 'a: xx 1' and the item
    /// '[1 zz]' say one fault, not two (2026-12-20).
    fn skip_unquoted(&mut self) {
        let text = self.text();
        let n = text.len();
        let (mut k, mut depth) = (self.i_col, 0i64);
        while k < n {
            let c = text[k];
            if c == '"' {
                k += 1;
                while k < n && text[k] != '"' { k += if text[k] == '\\' { 2 } else { 1 }; }
                k += 1;
                continue;
            }
            if c == '#' || (c == '/' && k + 1 < n && text[k + 1] == '/') { break; }
            if c == '{' || c == '[' { depth += 1; }
            else if c == '}' || c == ']' { if depth == 0 { break; } depth -= 1; }
            else if c == ',' && depth == 0 { break; }
            k += 1;
        }
        self.i_col = k.min(n);
    }

    fn skip_entry(&mut self, closer_set: &str) {
        let text = self.text();
        let n = text.len();
        let (mut k, mut depth) = (self.i_col, 0i64);
        while k < n {
            let c = text[k];
            if c == '"' {
                k += 1;
                while k < n && text[k] != '"' { k += if text[k] == '\\' { 2 } else { 1 }; }
                k += 1;
                continue;
            }
            if c == '#' || (c == '/' && k + 1 < n && text[k + 1] == '/') { break; }
            if c == '{' || c == '[' { depth += 1; }
            else if c == '}' || c == ']' {
                if depth == 0 && among(c, closer_set) { self.i_col = k; return; }
                depth -= 1;
            }
            k += 1;
        }
        self.skip_line();
    }

    /// RETURN: nothing; steps to the beginning of the next line.
    fn skip_line(&mut self) { self.goto((self.i_line + 1, 0)); }

    /// RETURN: Position, file-relative, of the character at the cursor.
    fn position(&self) -> Position {
        match self.line_list.last() {
            Some(last) if self.at_end() => position_of(self.line_list.len() - 1, last.chars().count()),
            None                        => position_of(0, 0),
            _                           => self.at(self.i_col),
        }
    }

    /// RETURN: String, the token at the cursor: the run of characters up to
    ///         the first that binds, opens, closes or separates ('' at the
    ///         line's end).
    fn token_at(&self, i: usize) -> String {
        let text = self.text();
        let mut end = i.min(text.len());
        while end < text.len() && !ends_token(text[end]) { end += 1; }
        string(&text[i.min(text.len())..end])
    }
}

/// RETURN: String, 'c' as Python's 'str.strip()' leaves a character: ''
///         for a blank or nothing.
fn stripped(c: Option<char>) -> String {
    match c { Some(c) if !py_isspace(c) => c.to_string(), _ => String::new() }
}

/// THE TREE WHILE IT IS READ: objects stand in an arena, so a later line can
/// describe further members of an object that stands, a path can reach into
/// it, and a name looks up what stands above (intend/61 o-10); the public
/// tree is made from the arena at the end.
#[derive(Clone, Debug)]
enum INode { Scalar(ScalarNode), List(Rc<Vec<INode>>, NodePosition), Object(usize) }

impl INode {
    /// RETURN: usize, the bytes of the text that it holds.
    fn text_n(&self) -> usize { string_of(self).map_or(0, |text| text.len()) }

    /// RETURN: INode, a copy; nothing of worth, where there is no room.
    fn copied(&self) -> INode {
        let n = self.text_n();
        if n > 0 && !room(n) { return INode::Object(0); }
        self.clone()
    }
}

struct IObject { position: NodePosition, entry_list: Vec<(String, NodePosition, INode)>, private: Option<usize> }

/// THE ARENA IS GIVEN BACK FLAT (2026-12-20): lists inside lists would be
/// dropped one call per level. As 'dropped_flat', it needs no memory.
impl Drop for Parse<'_> {
    fn drop(&mut self) {
        for object in self.arena.iter_mut() {
            while let Some((_, _, node)) = object.entry_list.pop() { list_dropped_flat(node); }
        }
    }
}

fn list_dropped_flat(node: INode) {
    let INode::List(mut list, position) = node else { return };
    while let Some(items) = Rc::get_mut(&mut list) {
        let Some(mut node) = items.pop() else { return };
        //  A list that stands elsewhere too is not given back here.
        while let INode::List(inner, _) = &mut node {
            let Some(further) = Rc::get_mut(inner) else { break };
            let Some(next) = further.pop() else { break };
            let INode::List(inner, _) = core::mem::replace(&mut node, next) else { unreachable!() };
            let outer = core::mem::replace(&mut list, inner);
            let items = Rc::get_mut(&mut list).expect("held once");
            if !outer.is_empty() { items.push(INode::List(outer, position)); let n = items.len(); items.swap(0, n - 1); }
        }
    }
}

/// THE OBJECTS AROUND A PLACE, innermost first: where a name of '$"..."',
/// '!{ ... }' or '~[ ... ]' is looked up.
struct Link { seen: Seen, outer: Scope }

/// No call per object around a place.
impl Drop for Link {
    fn drop(&mut self) {
        let mut outer = self.outer.take();
        while let Some(Ok(mut link)) = outer.map(Rc::try_unwrap) { outer = link.outer.take(); }
    }
}

type Scope = Option<Rc<Link>>;
enum Seen {
    /// An object of the text.
    Object(usize),
    /// A symbol table handed in: outermost, behind every object of the text.
    Handed(usize),
    /// The entry of a section read for the key -- '{key}' names its general
    /// value; None, none stands above.
    General(String, Option<INode>),
}

/// RETURN: Scope, 'seen' inside 'outer'.
fn inside(seen: Seen, outer: &Scope) -> Scope { if !RELATIONS { return None; } Some(Rc::new(Link { seen, outer: outer.clone() })) }

/// A place of the text: line index, column index.
type Place = (usize, usize);

/// RETURN: Position, as an editor counts, of the line 'i_line' and its character
///         'i', both from 0.
fn position_of(i_line: usize, i: usize) -> Position { Position { line: i_line as u32 + 1, column: i as u32 + 1 } }

/// THE SECTIONS AROUND A PLACE, innermost first: the variant, whether it
/// applies -- it does where all around it apply --, how many stand here.
struct AroundLink { word: String, applies: bool, depth: usize, outer: Around }
type Around = Option<Rc<AroundLink>>;

/// Where the entry of a section that applies stands: its place, the path of the
/// section's body, how deep it is, the sections around it.
struct Pick { place: Place, body_path: usize, depth: f64, context: Around, cell: Option<Rc<Cell>> }

/// THE ENTRY READ IS A CELL OF A FOLDED TABLE: its key stands in the table's
/// head, 'key', written in quotes or not. All else about it is an entry's
/// affair, a variant that adapts it included (README H-86).
struct Cell { key: String, quoted_f: bool }

/// THE ENTRIES READ ARE THE ROWS OF A FOLDED TABLE: 'cell_list' holds a Cell
/// per column, None for a column whose name is a fault; 'fault_f', the head
/// holds one: no row is held to its count. 'list_f', the rows stand in a list,
/// without names. 'row_set', the path of each row read.
struct Rows { cell_list: Vec<Option<Rc<Cell>>>, fault_f: bool, list_f: bool, row_set: RefCell<BTreeSet<usize>> }

/// What an entry is written as: a cell of a folded table, which begins with
/// its value; a row of one; any other.
#[derive(Clone)]
enum Form { Plain, Cell(Rc<Cell>), Rows(Rc<Rows>) }

/// What a parse for the variants 'name_set' knows: for every member that a
/// section applying states a value of, the entry of the deepest -- found in the
/// first reading, standing in the second ('apply_f').
struct Variation { name_set: BTreeSet<String>, apply_f: bool, pick_db: BTreeMap<usize, Rc<Pick>>, applied: BTreeSet<usize> }

/// Whose sections stand at a place: the object (None: an object in a section)
/// and its path.
type Owner = (Option<usize>, usize);

/// A section being read -- or an object inside one, which adapts the members of
/// the general object of its name. 'record_f': it applies, and its entries are
/// picked.
struct Section { owner_path: usize, body: usize, body_path: usize, depth: f64, context: Around, record_f: bool }

/// THE SECTIONS OF ONE LEVEL (README H-71): the first of them and, by variant,
/// every one -- its place, its body's path, the section it relates to.
#[derive(Default)]
struct Level { first: Option<String>, section_db: BTreeMap<String, (Place, usize, Option<String>)> }
type LevelRef = Option<Rc<RefCell<Level>>>;

/// RETURN: LevelRef, a level without a section; None, where the reader is built
///         without variants.
fn new_level() -> LevelRef { if VARIANTS { Some(Rc::default()) } else { None } }

/// THE PARSE KEEPS ITS OWN STACK (python hwucon, ruled 2026-12-20: "a
/// 'stack' instead of recursion ... so that I would not rely on the call stack
/// size"): what is left to do lies on the heap, innermost last. A function that
/// needs something read first says 'after(p, read, rest)' and returns: 'read'
/// runs next, and 'rest' takes what it left in 'p.done'.
/// MEASURED before: 10 000 nested objects overflowed the stack.
type Task = Box<dyn FnOnce(&mut Cursor, &mut Parse)>;

/// What a path goes on with.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
enum Member { Key(String), Item(usize), Given, Section(String) }

/// The path of what nobody asks the path of.
const NO_PATH: usize = 1;

/// One reading of a text: its faults, and the objects it is made of.
struct Parse<'a> {
    file:         &'a str,
    fault_list:   Vec<ParseFault>,
    /// THE ROOM FOR FAULTS (intend/67 o-17): 'fault_max' of them (0: all);
    /// 'quiet' > 0 while faults are said into a list nobody reads yet;
    /// 'stop' is the cursor's: set, the text has ended.
    fault_max:    usize,
    quiet:        usize,
    stop:         Rc<Held<bool>>,
    arena:        Vec<IObject>,
    shared_f:     bool,                     // an item of one list stands in another too
    scope:        Scope,                    // the objects around the place being read
    stack:        Vec<Task>,
    done:         Option<INode>,            // what was read last
    vary:         Option<Variation>,        // None, read for no variant
    seen:         BTreeSet<String>,
    triggered:    BTreeSet<String>,
    declared:     Vec<String>,              // by the tables handed in, then by the text
    own_declared: BTreeSet<String>,
    declared_f:   bool,                     // the text declared its own
    /// What the objects state GENERALLY -- what a variant may adapt (H-73):
    /// member path -> true for an object, false for a value.
    general_kind: BTreeMap<usize, bool>,
    /// Every key a section states: owner's path, key, whether it holds an
    /// object, its position; checked when the text is read.
    pending:      Vec<(usize, String, bool, Position)>,
    /// AN OBJECT'S PATH IS A NUMBER, kept for the second reading: 0 the
    /// document. NUMBERS ARE GIVEN WHERE SOMETHING ASKS FOR THEM: in a text
    /// that holds an '@' ('paths_f'), and for the rows of a folded table;
    /// else a path is NO_PATH.
    path_db:      BTreeMap<(usize, Member), usize>,
    paths_f:      bool,
    discard:      usize,                    // > 0: a statement read into nothing
    mute:         usize,                    // > 0: a section's text read a second time
    foreign_line: Option<usize>,            // the line whose foreign character the entry read has named (H-83)
    self_value:   Option<(String, Option<INode>)>,   // the general value of the key an entry is read in the place of
    around:       Around,
}

impl Parse<'_> {
    /// RETURN: nothing; the fault is recorded.
    fn fault(&mut self, kind: EParseFault, position: Position, message: String) {
        if self.stop.get() || full_f() { return; }
        let file = copy_of(self.file);
        put(&mut self.fault_list, ParseFault { kind, file, position, message });
        self.room_checked();
    }

    /// RETURN: nothing; where the list has no room for a further fault, the
    ///         reading stops.
    fn room_checked(&mut self) {
        if self.fault_max > 0 && self.quiet == 0 && self.fault_list.len() >= self.fault_max { self.stop.set(true); }
    }

    /// RETURN: usize, a new, empty object at 'position'.
    fn object(&mut self, position: Position) -> usize { self.object_at(in_tree(position)) }
    fn object_at(&mut self, position: NodePosition) -> usize {
        put(&mut self.arena, IObject { position, entry_list: Vec::new(), private: None });
        self.arena.len().max(1) - 1
    }

    /// RETURN: Option<INode>, the entry 'name' of object 'o'.
    fn get(&self, o: usize, name: &str) -> Option<INode> {
        self.arena[o].entry_list.iter().find(|(k, _, _)| k == name).map(|(_, _, n)| n.copied())
    }

    /// RETURN: Option<INode>, the member 'name' of object 'o': an entry of it
    ///         first, then a key of its 'given { }' block.
    fn member(&self, o: usize, name: &str) -> Option<INode> {
        self.get(o, name).or_else(|| self.arena[o].private.and_then(|own| self.get(own, name)))
    }

    /// RETURN: usize, the 'given { }' object of 'o', made where none stands.
    fn private_of(&mut self, o: usize, position: Position) -> usize {
        if let Some(own) = self.arena[o].private { return own; }
        let own = self.object(position);
        self.arena[o].private = Some(own);
        own
    }

    /// RETURN: usize, the path of 'member' of the object at 'path'; NO_PATH,
    ///         where the text asks for none.
    fn child(&mut self, path: usize, member: Member) -> usize {
        if !VARIANTS || !self.paths_f { return NO_PATH; }
        self.numbered(path, member)
    }

    /// RETURN: usize, as 'child', whether the text holds an '@' or not.
    fn numbered(&mut self, path: usize, member: Member) -> usize {
        let next = self.path_db.len() + NO_PATH + 1;
        if !room(mapped::<(usize, Member), usize>()) { return NO_PATH; }
        *self.path_db.entry((path, member)).or_insert(next)
    }

    /// RETURN: nothing; the member 'path' is stated generally, an object or none.
    fn state(&mut self, path: usize, object_f: bool) { if room(mapped::<usize, bool>()) { self.general_kind.insert(path, object_f); } }

    /// RETURN: nothing; the variant 'path' is declared.
    fn declare(&mut self, path: &str) { if !self.declared.iter().any(|v| v == path) { put(&mut self.declared, copy_of(path)); } }

    /// RETURN: usize, a public object -- a symbol table -- put into the arena.
    /// ITS OWN STACK, as 'public_object'.
    fn taken_in(&mut self, table: &ObjectNode) -> usize {
        enum Task<'b> { Visit(&'b Node), List(usize, NodePosition), Object(&'b ObjectNode) }
        fn visit<'b>(object: &'b ObjectNode, task_list: &mut Vec<Task<'b>>) {
            let mut next = Some(object);
            while let Some(object) = next {
                put(task_list, Task::Object(object));
                for entry in object.entry_list.iter().rev() { put(task_list, Task::Visit(&entry.node)); }
                next = object.given.as_deref();
            }
        }
        let mut task_list = Vec::new();
        visit(table, &mut task_list);
        let mut built: Vec<INode> = Vec::new();
        while let Some(task) = task_list.pop() {
            if full_f() { return 0; }
            match task {
                Task::Visit(Node::Scalar(s)) => if room(s.value.text_n()) { put(&mut built, INode::Scalar(s.clone())) },
                Task::Visit(Node::List(list)) => {
                    put(&mut task_list, Task::List(list.item_list.len(), list.position));
                    for item in list.item_list.iter().rev() { put(&mut task_list, Task::Visit(item)); }
                }
                Task::Visit(Node::Object(object)) => visit(object, &mut task_list),
                Task::List(n, position) => {
                    let Some(item_list) = last_of(&mut built, n) else { return 0 };
                    put(&mut built, INode::List(Rc::new(item_list), position));
                }
                Task::Object(object) => {
                    let Some(node_list) = last_of(&mut built, object.entry_list.len()) else { return 0 };
                    let own = if object.given.is_some() { built.pop() } else { None };
                    let o = self.object_at(object.position);
                    let n = object.entry_list.iter().map(|e| e.key.len() + BLOCK + core::mem::size_of::<(String, NodePosition, INode)>()).sum();
                    if full_f() || !room(n) { return 0; }
                    self.arena[o].private = match own { Some(INode::Object(own)) => Some(own), _ => None };
                    self.arena[o].entry_list = object.entry_list.iter().zip(node_list)
                                                     .map(|(e, node)| (e.key.clone(), e.key_position, node)).collect();
                    put(&mut built, INode::Object(o));
                }
            }
        }
        match built.pop() { Some(INode::Object(o)) => o, _ => 0 }
    }

    /// RETURN: ObjectNode, the public tree of object 'o'.
    /// WHAT STANDS ONCE IS MOVED; only where a list relation put an item into
    /// two lists ('shared_f') is a copy taken.
    /// ITS OWN STACK, as the parse's (2026-12-20): the nodes are built
    /// bottom up, a level costing no call.
    fn public_object(&mut self, o: usize) -> ObjectNode {
        enum Task { Visit(INode), List(usize, NodePosition), Object(NodePosition, Vec<(String, NodePosition)>, bool) }
        //  An object is built when its entries are, and behind them the object
        //  of its 'given' block: pushed in the reverse order.
        fn visit(p: &mut Parse, o: usize, task_list: &mut Vec<Task>) {
            let mut next = Some(o);
            while let Some(o) = next {
                let object     = &mut p.arena[o];
                //  The tasks, the keys' list, and where items are shared a copy.
                let n          = object.entry_list.len();
                let copy_n     = if !p.shared_f { 0 } else { object.entry_list.iter().map(|(key, _, node)| key.len() + node.text_n() + 2 * BLOCK).sum::<usize>()
                                                             + n * core::mem::size_of::<(String, NodePosition, INode)>() };
                if !room(copy_n + n * core::mem::size_of::<(String, NodePosition)>() + 2 * BLOCK + growth(task_list, n + 1)) { return; }
                task_list.reserve(n + 1);
                let entry_list = if p.shared_f { object.entry_list.clone() } else { core::mem::take(&mut object.entry_list) };
                next = object.private;
                let at = task_list.len();
                task_list.push(Task::Object(object.position, Vec::new(), next.is_some()));
                let mut key_list = Vec::with_capacity(entry_list.len());
                for (key, key_position, node) in entry_list { key_list.push((key, key_position)); task_list.push(Task::Visit(node)); }
                task_list[at + 1..].reverse();
                if let Task::Object(_, held, _) = &mut task_list[at] { *held = key_list; }
            }
        }
        let mut task_list = Vec::new();
        visit(self, o, &mut task_list);
        let mut built: Vec<Node> = Vec::new();
        while let Some(task) = task_list.pop() {
            if full_f() { break; }
            match task {
                Task::Visit(INode::Scalar(s)) => put(&mut built, Node::Scalar(s)),
                Task::Visit(INode::List(item_list, position)) => {
                    let copy_n = if Rc::strong_count(&item_list) == 1 { 0 } else { item_list.iter().map(|item| item.text_n() + BLOCK + core::mem::size_of::<INode>()).sum() };
                    if !room(copy_n + growth(&task_list, item_list.len() + 1)) { break; }
                    task_list.reserve(item_list.len() + 1);
                    let item_list = Rc::try_unwrap(item_list).unwrap_or_else(|shared| (*shared).clone());
                    let at = task_list.len() + 1;
                    task_list.push(Task::List(item_list.len(), position));
                    task_list.extend(item_list.into_iter().map(Task::Visit));
                    task_list[at..].reverse();
                }
                Task::Visit(INode::Object(o)) => visit(self, o, &mut task_list),
                Task::List(n, position) => {
                    let Some(item_list) = last_of(&mut built, n) else { break };
                    put(&mut built, Node::List(ListNode { item_list, position }));
                }
                Task::Object(position, key_list, given_f) => {
                    let n = key_list.len();
                    let Some(node_list) = last_of(&mut built, n) else { break };
                    if !room(n * core::mem::size_of::<Entry>() + BLOCK) { break; }
                    let given = if !given_f { None } else {
                        match built.pop() { Some(Node::Object(own)) => Some(Box::new(own)), _ => unreachable!() }
                    };
                    let entry_list = key_list.into_iter().zip(node_list).map(|((key, key_position), node)| Entry { key, key_position, node }).collect();
                    let mut object = ObjectNode::empty(position);
                    object.entry_list = entry_list; object.given = given;
                    put(&mut built, Node::Object(object));
                }
            }
        }
        match built.pop() {
            Some(Node::Object(mut object)) if !full_f() => core::mem::replace(&mut object, ObjectNode::empty(in_tree(BEGIN))),
            _ => ObjectNode::empty(in_tree(BEGIN)),
        }
    }
}

/// What 'parse' reads (README H-67): a text, '&str' or 'String', as it
/// stands; bytes, '&[u8]' or 'Vec<u8>', as those of a text file -- UTF-8,
/// with or without its mark, or UTF-16 behind its mark.
pub trait Source {
    /// RETURN: Ok(the text); Err((kind, line, column)), the bytes are no
    ///         text: no "UTF-8" or no "UTF-16" stands at that place.
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)>;
}

impl Source for str {
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)> { Ok(Cow::Borrowed(self)) }
}

impl Source for String {
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)> { Ok(Cow::Borrowed(self)) }
}

impl Source for Vec<u8> {
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)> { self[..].text() }
}

impl<const N: usize> Source for [u8; N] {
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)> { self[..].text() }
}

impl Source for [u8] {
    /// RETURN: Ok(the text the bytes hold), read as their byte order mark
    ///         says: UTF-16 of either order behind its mark, else UTF-8, its
    ///         mark dropped; Err, at the first byte that does not fit.
    fn text(&self) -> Result<Cow<'_, str>, (&'static str, u32, u32)> {
        let wide_f = UTF16 && self.len() >= 2 && ((self[0] == 0xFF && self[1] == 0xFE) || (self[0] == 0xFE && self[1] == 0xFF));
        if !wide_f {
            let data = if self.starts_with(&[0xEF, 0xBB, 0xBF]) { &self[3..] } else { self };
            return match core::str::from_utf8(data) {
                Ok(text)   => Ok(Cow::Borrowed(text)),
                Err(error) => {
                    let before = core::str::from_utf8(&data[..error.valid_up_to()]).unwrap_or("");
                    let (line, column) = place_behind(before);
                    Err(("UTF-8", line, column))
                }
            };
        }
        let big_f = self[0] == 0xFE;
        let unit  = |k: usize| -> u32 { if big_f { (self[k] as u32) << 8 | self[k + 1] as u32 }
                                        else     { (self[k + 1] as u32) << 8 | self[k] as u32 } };
        let mut text = String::new();
        let mut i    = 2;
        while i < self.len() {
            let mut code = if i + 2 <= self.len() { Some(unit(i)) } else { None };
            let mut step = 2;
            if let Some(high) = code {
                if (0xD800..=0xDFFF).contains(&high) {
                    code = None;
                    if high <= 0xDBFF && i + 4 <= self.len() {
                        let low = unit(i + 2);
                        if (0xDC00..=0xDFFF).contains(&low) { code = Some(0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00)); step = 4; }
                    }
                }
            }
            match code.and_then(char::from_u32) {
                Some(c) => add(&mut text, c),
                None    => { let (line, column) = place_behind(&text); return Err(("UTF-16", line, column)); }
            }
            i += step;
        }
        Ok(Cow::Owned(text))
    }
}

/// RETURN: (line, column), the place behind the last character of 'text':
///         every line end is one -- CR LF, CR, LF.
fn place_behind(text: &str) -> (u32, u32) {
    let (mut line, mut column, mut cr_f) = (1, 1, false);
    for c in text.chars() {
        if c == '\n' && cr_f { }
        else if c == '\n' || c == '\r' { line += 1; column = 1; }
        else { column += 1; }
        cr_f = c == '\r';
    }
    (line, column)
}

/// RETURN: Vec<&str>, the lines of 'text', the first its line 1: every line end
///         is one -- CR LF, CR, LF (ruled 2026-12-20).
fn source_lines(text: &str) -> Vec<&str> {
    let bytes = text.as_bytes();
    let n = 1 + (0..bytes.len()).filter(|&i| bytes[i] == b'\n' || (bytes[i] == b'\r' && bytes.get(i + 1) != Some(&b'\n'))).count();
    if !room(n * core::mem::size_of::<&str>()) { return Vec::new(); }
    let (mut result, mut begin) = (Vec::with_capacity(n), 0);
    for (i, c) in text.char_indices() {
        if c == '\n' && i > 0 && text.as_bytes()[i - 1] == b'\r' { begin = i + 1; continue; }
        if c == '\n' || c == '\r' { result.push(&text[begin..i]); begin = i + 1; }
    }
    result.push(&text[begin..]);
    result
}

/// RETURN: (ObjectNode, Vec<ParseFault>), the empty document and the one
///         fault that says why nothing was read.
fn nothing_read(kind: EParseFault, file: &str, position: Position, message: String) -> (ObjectNode, Vec<ParseFault>) {
    (ObjectNode::empty(in_tree(BEGIN)),
     if full_f() { Vec::new() } else { vec![ParseFault { kind, file: file.to_string(), position, message }] })
}

/// RETURN: (ObjectNode, Vec<ParseFault>), the document: every entry of the
///         outermost level, possibly empty; and every fault found, empty on
///         a clean parse. 'file' names the file for the faults; nothing is
///         opened by it. 'reading' says what the text is read for, and takes
///         what came of it; None: for no variant, no symbol table handed in,
///         every fault collected.
///         THE DOCUMENT IS EMPTY where the reading did not reach the text's
///         end: the bytes are no text; 'reading' names no variant, two of
///         one namespace, or one that neither the text nor a symbol table
///         handed in declares (one fault of the kind READING, at no place);
///         or the room for faults is full. A text that declares nothing
///         reads as it stands, whatever is named. So it is where a 'Memory'
///         does not hold the text (one fault of the kind READING).
///
/// 'source' IS WHAT IS READ (README H-67, H-84): '&str', the text; '&[u8]',
/// the bytes of a text file. A line ends by LF, CR LF or CR.
pub fn parse<S: Source + ?Sized>(source: &S, file: &str, reading: Option<&mut Reading>) -> (ObjectNode, Vec<ParseFault>) {
    let mut nothing = Reading::default();
    let reading     = reading.unwrap_or(&mut nothing);
    reading.begin();
    #[cfg(hwucon_static_memory)]
    {
        memory::begin();
        let result = if memory::short_f() { None } else { Some(parse_source(source, file, reading)) };
        if !memory::full_f() { if let Some(result) = result { return result; } } else { drop(result); }
        //  WHAT THE PARSE TOOK IS FREE AGAIN; the fault stands in its place.
        memory::begin();
        reading.begin();
        out_of_memory(file)
    }
    #[cfg(not(hwucon_static_memory))]
    parse_source(source, file, reading)
}

/// RETURN: (ObjectNode, Vec<ParseFault>), the empty document, and the fault that
///         the memory does not hold what was read.
#[cfg(hwucon_static_memory)]
fn out_of_memory(file: &str) -> (ObjectNode, Vec<ParseFault>) {
    nothing_read(EParseFault::Reading, file, Position { line: 0, column: 0 },
                 if FAULT_TEXTS { format!("out of memory: {} bytes are set aside", memory::SIZE.load(core::sync::atomic::Ordering::Relaxed)) } else { String::new() })
}

/// RETURN: (ObjectNode, Vec<ParseFault>), as 'parse'; whatever they are, where
///         'full_f' -- they are thrown away then.
fn parse_source<S: Source + ?Sized>(source: &S, file: &str, reading: &mut Reading) -> (ObjectNode, Vec<ParseFault>) {
    let text = match source.text() {
        Ok(text)                  => text,
        Err((name, line, column)) => return nothing_read(EParseFault::Syntax, file, Position { line, column },
                                                         said!("no {} stands here", name)),
    };
    //  A BYTE ORDER MARK before the text is no part of it (ruled 2026-12-20).
    let owned     = source_lines(text.strip_prefix('\u{feff}').unwrap_or(&text));
    let line_list = &owned[..];
    #[cfg(not(hwucon_without_variants))]
    if !reading.variant_set.is_empty() && !full_f() { return read_for_variants(line_list, file, reading); }
    let (document, mut p) = read(line_list, file, reading, None, BTreeMap::new());
    (document, core::mem::take(&mut p.fault_list))
}

/// RETURN: (ObjectNode, Vec<ParseFault>), as 'parse', of a text read for the
///         variants of 'reading'.
#[cfg(not(hwucon_without_variants))]
fn read_for_variants(line_list: &[&str], file: &str, reading: &mut Reading) -> (ObjectNode, Vec<ParseFault>) {
    let nowhere = Position { line: 0, column: 0 };
    let mut namespace_db: BTreeMap<&str, &str> = BTreeMap::new();
    for name in &reading.variant_set {
        if !room(mapped::<&str, &str>() + 12 * name.len() + 4 * BLOCK) { return nothing_read(EParseFault::Reading, file, nowhere, String::new()); }
        if section_path(&name.chars().collect::<Vec<char>>()) != *name || !name.contains('.') {
            return nothing_read(EParseFault::Reading, file, nowhere,
                                said!("'{}' names no variant: a variant is '<NAMESPACE>.<NAME>', without '@'", name));
        }
        if let Some(other) = namespace_db.insert(namespace_of(name), name) {
            return nothing_read(EParseFault::Reading, file, nowhere,
                                said!("'{}' and '{}' lie in one namespace, '{}': a reading selects one variant of a namespace",
                                        other, name, namespace_of(name)));
        }
    }
    //  TWO READINGS (README H-73): the first finds where the sections that
    //  apply stand; where none does, it is the answer. The second puts each
    //  section's entry where the general one stands, so that every relation
    //  below it reads the variant's value.
    if !room(reading.variant_set.iter().map(|name| name.len() + BLOCK + 2 * core::mem::size_of::<String>()).sum::<usize>() + mapped::<String, ()>()) {
        return nothing_read(EParseFault::Reading, file, nowhere, String::new());
    }
    let vary = Variation { name_set: reading.variant_set.clone(), apply_f: false, pick_db: BTreeMap::new(), applied: BTreeSet::new() };
    let (document, mut p) = read(line_list, file, reading, Some(vary), BTreeMap::new());
    if p.stop.get() || full_f() { return (document, core::mem::take(&mut p.fault_list)); }
    if !p.declared.is_empty() {
        if let Some(lacking) = reading.variant_set.iter().find(|&name| !p.declared.contains(name)) {
            let declared = p.declared.iter().filter(|v| v.contains('.')).map(|v| said!("@{}", v)).list();
            return nothing_read(EParseFault::Reading, file, nowhere,
                                said!("'{}' is not declared by the text or a symbol table handed in; declared: {}",
                                        lacking, joined(&declared, ", ")));
        }
    }
    let mut vary = p.vary.take().expect("read for variants");
    //  A VARIANT ADAPTS WHAT STANDS (H-73): an entry picked for a key that the
    //  object does not state as a value is a fault, and applies nowhere.
    vary.pick_db.retain(|path, _| p.general_kind.get(path) == Some(&false));
    if vary.pick_db.is_empty() { return (document, core::mem::take(&mut p.fault_list)); }
    vary.apply_f = true;
    let path_db = core::mem::take(&mut p.path_db);
    drop(document);
    let (document, mut p) = read(line_list, file, reading, Some(vary), path_db);
    (document, core::mem::take(&mut p.fault_list))
}

/// RETURN: Ok(document, faults), as 'parse' of bytes: of what 'stream' holds
///         from where it stands to its end; it is not closed.
///         Err, the stream cannot be read.
#[cfg(not(hwucon_without_stream))]
pub fn parse_stream<R: std::io::Read + ?Sized>(stream: &mut R, file: &str, reading: Option<&mut Reading>)
                                               -> std::io::Result<(ObjectNode, Vec<ParseFault>)> {
    let mut data = Vec::new();
    #[cfg(hwucon_static_memory)]
    {
        memory::begin();
        loop {
            if !grown_by(&mut data, 128) { drop(data); memory::begin(); return Ok(out_of_memory(file)); }
            let n = data.len();
            data.resize(data.capacity(), 0);
            let got = match stream.read(&mut data[n..]) {
                Err(error) if error.kind() == std::io::ErrorKind::Interrupted => 0,
                Err(error) => return Err(error),
                Ok(0)      => { data.truncate(n); break; }
                Ok(got)    => got,
            };
            data.truncate(n + got);
        }
    }
    #[cfg(not(hwucon_static_memory))]
    stream.read_to_end(&mut data)?;
    Ok(parse(&data[..], file, reading))
}

/// RETURN: (ObjectNode, Parse), the document of one reading, and the parse:
///         its faults, and what it found out about the variants.
fn read<'a>(line_list: &[&str], file: &'a str, reading: &mut Reading, vary: Option<Variation>,
            path_db: BTreeMap<(usize, Member), usize>) -> (ObjectNode, Parse<'a>) {
    let mut cursor = Cursor::new(line_list);
    let mut p = Parse { file, fault_list: Vec::new(), fault_max: reading.fault_max, quiet: 0, stop: cursor.stop.clone(), arena: Vec::new(), shared_f: false, scope: None, stack: Vec::new(), done: None, vary,
                        seen: BTreeSet::new(), triggered: BTreeSet::new(), declared: Vec::new(), own_declared: BTreeSet::new(),
                        declared_f: false, general_kind: BTreeMap::new(), pending: Vec::new(), path_db, paths_f: VARIANTS && line_list.iter().any(|l| l.contains('@')), discard: 0, mute: 0, foreign_line: None,
                        self_value: None, around: None };
    for table in &reading.given { for path in table.declared() { p.declare(path); } }
    let mut outer: Scope = None;
    for table in reading.given.iter().rev() {
        if full_f() || (table.entry_list.is_empty() && table.given.is_none()) { continue; }    // a declaration of variants alone
        let o = p.taken_in(table);
        outer = inside(Seen::Handed(o), &outer);
    }
    let root       = p.object(cursor.position());
    if full_f() { return (ObjectNode::empty(in_tree(BEGIN)), p); }
    parse_body(&mut cursor, &mut p, root, None, &outer, 0, (Some(root), 0), None);
    while let Some(task) = p.stack.pop() {
        if p.stop.get() || full_f() || !room(0) { break; }
        task(&mut cursor, &mut p);
    }
    if full_f() { p.stack.clear(); return (ObjectNode::empty(in_tree(BEGIN)), p); }
    if p.stop.get() {
        //  THE ROOM FOR FAULTS IS FULL (o-17): what stands is of a text cut short.
        p.stack.clear();
        p.fault_list.truncate(p.fault_max);
        reading.take(&mut p);
        return (ObjectNode::empty(in_tree(BEGIN)), p);
    }
    if VARIANTS { check_adapted(&mut p); }
    let document = p.public_object(root);
    let n = p.declared.iter().map(|name| name.len() + BLOCK + core::mem::size_of::<String>()).sum::<usize>();
    if full_f() || !room(n + (p.seen.len() + p.triggered.len() + 2) / 2 * mapped::<String, ()>()) { return (document, p); }
    let document = document.declaring(&p.declared);
    reading.take(&mut p);
    (document, p)
}

/// RETURN: Some(ObjectNode), the SYMBOL TABLE of the text (README H-75): the
///         keys of its outermost 'given { }' block and the variants it
///         declares, for the 'given' of another reading; None, the text states
///         no 'given' block and declares no variant. Where a 'Memory' has no
///         room for it, the next parse says so; so it is with 'symbol_table'.
pub fn givens(document: &ObjectNode) -> Option<ObjectNode> {
    if document.given.is_none() && document.declared().is_empty() { return None; }
    #[cfg(hwucon_static_memory)]
    {
        let own = document.given.as_ref().map_or(0, |own| own.weight());
        memory::begin();
        if !room(own + document.declared().iter().map(|name| name.len() + BLOCK + core::mem::size_of::<String>()).sum::<usize>()) {
            memory::shorten();
            return Some(ObjectNode::empty(document.position));
        }
    }
    Some(match &document.given {
        Some(own) => (**own).clone(),
        None      => ObjectNode::empty(document.position),
    }.declaring(document.declared()))
}

/// RETURN: ObjectNode, a symbol table of plain values, in the order given,
///         every node at 1:1.
pub fn symbol_table(value_list: &[(&str, Value)]) -> ObjectNode {
    let mut table = ObjectNode::empty(in_tree(BEGIN));
    let position  = table.position;
    #[cfg(hwucon_static_memory)]
    {
        memory::begin();
        if !room(value_list.iter().map(|(key, value)| key.len() + value.text_n() + 2 * BLOCK + core::mem::size_of::<Entry>()).sum()) {
            memory::shorten();
            return table;
        }
    }
    table.entry_list = value_list.iter().map(|(key, value)| Entry {
        key: key.to_string(), key_position: position,
        node: Node::Scalar(ScalarNode { value: value.clone(), position }) }).collect();
    table
}

/// RETURN: nothing; 'read' runs next, and 'rest' after it, with what it left in
///         'p.done'.
fn after(p: &mut Parse, read: impl FnOnce(&mut Cursor, &mut Parse) + 'static, rest: impl FnOnce(&mut Cursor, &mut Parse) + 'static) {
    if !room(core::mem::size_of_val(&read) + core::mem::size_of_val(&rest) + 2 * BLOCK + growth(&p.stack, 2)) { return; }
    p.stack.reserve(2);
    p.stack.push(Box::new(rest));
    p.stack.push(Box::new(read));
}

/// RETURN: nothing; a syntax fault is recorded.
fn syntax(p: &mut Parse, position: Position, message: String) { p.fault(EParseFault::Syntax, position, message); }

/// RETURN: &str, the namespace of the variant 'name': what stands before its
///         last dot; all of it, where it has none.
fn namespace_of(name: &str) -> &str { name.rfind('.').map_or(name, |k| &name[..k]) }

/// RETURN: String, the name that begins 'text' -- letters, digits and '_'.
fn variant_name(text: &[char]) -> String {
    string(&text[..text.iter().take_while(|c| c.is_ascii_alphanumeric() || **c == '_').count()])
}

/// RETURN: String, the names parted by dots that begin 'text'; '', none does.
fn section_path(text: &[char]) -> String {
    let word_n = |i: usize| text[i..].iter().take_while(|c| c.is_ascii_alphanumeric() || **c == '_').count();
    let mut n  = word_n(0);
    while n > 0 && text.get(n) == Some(&'.') {
        let further = word_n(n + 1);
        if further == 0 { break; }
        n += 1 + further;
    }
    string(&text[..n])
}

/// RETURN: nothing; what follows an entry on its line is checked -- the
///         entry began on line 'line_before'.
fn after_entry(cursor: &mut Cursor, p: &mut Parse, line_before: usize) {
    if cursor.i_col == 0 && cursor.i_line > line_before { return; }   // it left its line already
    if cursor.at_end() { return; }
    // A '}' BEHIND A VALUE is no separator's business: it closes this
    // object, or the body says "unmatched '}'" itself.
    if step_foreign(cursor, p) {
        if rest_of_line_free(cursor, Some('}')).is_some() { cursor.skip_entry("}"); }
    } else if let Some(found) = rest_of_line_free(cursor, Some('}')) {
        separator_fault(cursor, p, "a value", found);
        cursor.skip_entry("}");
    }
    if p.mute == 0 { p.foreign_line = None; }
}

/// RETURN: nothing; the entries up to 'terminator' ('}', or None, the text's
///         end) are read into object 'o', which is what is 'done'. 'outer' are
///         the objects around it, 'path' names the body from the document,
///         'owner' is whose sections stand here, 'section' the section the
///         body is of.
fn parse_body(cursor: &mut Cursor, p: &mut Parse, o: usize, terminator: Option<char>, outer: &Scope, path: usize, owner: Owner,
              section: Option<Rc<Section>>) {
    parse_rows_body(cursor, p, o, terminator, outer, path, owner, section, None);
}

/// RETURN: nothing; as 'parse_body' -- 'rows': the entries are the rows of that
///         folded table; None, none.
#[allow(clippy::too_many_arguments)]
fn parse_rows_body(cursor: &mut Cursor, p: &mut Parse, o: usize, terminator: Option<char>, outer: &Scope, path: usize, owner: Owner,
                   section: Option<Rc<Section>>, rows: Option<Rc<Rows>>) {
    body_goes_on(cursor, p, o, terminator, inside(Seen::Object(o), outer), path, owner, section, new_level(), rows);
}

#[allow(clippy::too_many_arguments)]
fn body_goes_on(cursor: &mut Cursor, p: &mut Parse, o: usize, terminator: Option<char>, scope: Scope, path: usize, owner: Owner,
                section: Option<Rc<Section>>, level: LevelRef, rows: Option<Rc<Rows>>) {
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { continue; }
        if cursor.at_end() {
            if let Some(t) = terminator { syntax(p, cursor.position(), said!("unterminated object: '{}' missing", t)); }
            p.done = Some(INode::Object(o));
            return;
        }
        let c = cursor.peek(0);
        if c.is_some() && c == terminator { cursor.skip(1); p.done = Some(INode::Object(o)); return; }
        if c != Some('}') { break; }
        syntax(p, cursor.position(), said!("unmatched '}}'"));
        cursor.skip(1);
    }
    let line = cursor.i_line;
    let (scope_in, section_in, level_in) = (scope.clone(), section.clone(), level.clone());
    let form = match &rows { Some(rows) => Form::Rows(rows.clone()), None => Form::Plain };
    after(p,
          move |cursor, p| match section_in.filter(|_| VARIANTS) {
              None          => parse_entry(cursor, p, o, scope_in, path, None, owner, level_in, form),
              Some(section) => parse_section_entry(cursor, p, section, scope_in, path, owner, level_in, form),
          },
          move |cursor, p| {
              after_entry(cursor, p, line);
              body_goes_on(cursor, p, o, terminator, scope, path, owner, section, level, rows);
          });
}

/// RETURN: nothing; one entry of 'section' is read into its body, and its key
///         noted, to be checked against what the object states
///         ('check_adapted'). ITS FAULTS ARE SAID HERE, in every reading. In
///         the first, a value of a section that applies is PICKED for its key
///         where no deeper section picks one.
#[allow(clippy::too_many_arguments)]
fn parse_section_entry(cursor: &mut Cursor, p: &mut Parse, section: Rc<Section>, scope: Scope, path: usize, owner: Owner,
                       level: LevelRef, form: Form) {
    let begin  = cursor.place();
    let cell   = if let Form::Cell(cell) = &form { Some(cell.clone()) } else { None };
    let bare_f = match &cell { Some(cell) => !cell.quoted_f, None => cursor.peek(0) != Some('"') };
    let peeked = match &cell {
        Some(cell) => Some((copy_of(&cell.key), cursor.peek(0) == Some('{'))),
        None       => peeked_key(cursor, p, matches!(form, Form::Rows(_)), false),
    };
    let plain_f = matches!(form, Form::Plain);
    //  ONE MISTAKE, ONE FAULT: a key stated twice in the section, a path
    //  ('a.b') or 'given' -- refused as written -- is not checked too.
    if let Some((key, mut object_f)) = peeked {
        if p.mute == 0 && p.get(section.body, &key).is_none() && !(bare_f && (key.contains('.') || key == "given")) {
            //  The columns of a table behind the key are passed over.
            if plain_f { if let Some((_, with_head_f)) = peeked_key(cursor, p, false, true) { object_f = with_head_f; } }
            put(&mut p.pending, (section.owner_path, key, object_f, cursor.position()));
        }
    }
    let n = p.arena[section.body].entry_list.len();
    let (body, section_in) = (section.body, section.clone());
    after(p,
          move |cursor, p| parse_entry(cursor, p, body, scope, path, Some(section_in), owner, level, form),
          move |_, p| {
              if !section.record_f || p.arena[body].entry_list.len() <= n { return; }
              let key = match p.arena[body].entry_list.last() {
                  Some((_, _, INode::Object(_))) | None => return,
                  Some((key, _, _)) => Member::Key(copy_of(key)),
              };
              let member = p.child(section.owner_path, key);
              let vary   = p.vary.as_mut().expect("read for variants");
              if vary.pick_db.get(&member).map_or(true, |standing| standing.depth < section.depth) && room(mapped::<usize, usize>()) {
                  vary.pick_db.insert(member, Rc::new(Pick { place: begin, body_path: section.body_path, depth: section.depth,
                                                             context: section.context.clone(), cell }));
              }
          });
}

/// RETURN: Some(key, object_f), the key that begins at the cursor, and whether
///         its entry holds an object ('k { }', 'k: { }' -- with 'head_f', a
///         table 'k [ ... ] { }': its columns are passed over -- or a row of
///         one, 'row_f'); None, no key begins there. The cursor stays, no
///         fault is recorded.
fn peeked_key(cursor: &mut Cursor, p: &mut Parse, row_f: bool, head_f: bool) -> Option<(String, bool)> {
    if cursor.peek(0) == Some('@') { return None; }
    let place = cursor.place();
    let loud = core::mem::take(&mut p.fault_list); p.quiet += 1;
    let mut key = parse_key(cursor, p);
    p.fault_list = loud; p.quiet -= 1;
    //  A key that a foreign character parts from no binder is none: the entry
    //  says that alone (H-83).
    let k = gap_end(cursor.text(), cursor.i_col);
    if k != blank_end(cursor.text(), cursor.i_col) && !matches!(cursor.text().get(k), Some(':') | Some('{')) { key = None; }
    cursor.i_col = k;
    if head_f && !row_f && cursor.peek(0) == Some('[') {
        let loud = core::mem::take(&mut p.fault_list); p.quiet += 1;
        parse_head(cursor, p, "");
        p.fault_list = loud; p.quiet -= 1;
    }
    if cursor.peek(0) == Some(':') { cursor.skip(1); cursor.i_col = gap_end(cursor.text(), cursor.i_col); }
    let object_f = row_f || cursor.peek(0) == Some('{');
    cursor.goto(place);
    key.map(|key| (key, object_f))
}

/// RETURN: nothing. A VARIANT ADAPTS WHAT STANDS (ruled 2026-12-21, README
///         H-73): every key a section states must be stated by its object
///         generally, an object as an object and a value as a value; a fault
///         each, else -- the same in every reading.
fn check_adapted(p: &mut Parse) {
    let mut refused: BTreeSet<usize> = BTreeSet::new();       // paths below a key refused: no second fault there
    let mut pending = core::mem::take(&mut p.pending);
    if !room((pending.len() + 8) * core::mem::size_of::<(usize, String, bool, Position)>()) { return; }
    pending.sort_by_key(|(_, _, _, position)| (position.line, position.column));
    for (path, key, object_f, position) in pending {
        if !room(mapped::<usize, ()>()) { return; }
        let member = p.child(path, Member::Key(copy_of(&key)));
        let kind   = p.general_kind.get(&member).copied();
        if refused.contains(&path) { if object_f { refused.insert(member); } continue; }
        if object_f && kind != Some(true) { refused.insert(member); }
        match (kind, object_f) {
            (None, _)            => syntax(p, position, said!("'{}': the object states no '{}'; a variant adapts what stands", key, key)),
            (Some(true), false)  => syntax(p, position, said!("'{}' is an object; a variant adapts its members: '{} {{ ... }}'", key, key)),
            (Some(false), true)  => syntax(p, position, said!("'{}' is a value, not an object; a variant replaces it as a value", key)),
            _ => {}
        }
    }
}

/// RETURN: None, what follows a value on its line is a ',', the line's end,
///         a comment, or 'closer'; Some(c), else -- what stands there. A
///         BLANK NEVER SEPARATES (intend/61 o-10, ruled 2026-12-19).
fn rest_of_line_free(cursor: &Cursor, closer: Option<char>) -> Option<char> {
    let text = cursor.text();
    let k    = blank_end(text, cursor.i_col);
    if k >= text.len() || text[k] == '#' || text[k] == ',' || (text[k] == '/' && text.get(k + 1) == Some(&'/')) { return None; }
    if Some(text[k]) == closer { return None; }
    Some(text[k])
}

/// RETURN: nothing; "after <what> stands ',' or the line's end, not ..." is
///         recorded where the stray text begins.
fn separator_fault(cursor: &Cursor, p: &mut Parse, what: &str, found: char) {
    let at = cursor.position();
    let column = at.column + (blank_end(cursor.text(), cursor.i_col) - cursor.i_col) as u32;
    p.fault(EParseFault::Syntax, Position { line: at.line, column },
            said!("after {} stands ',' or the line's end, not {}", what, what_it_is(&found.to_string())));
}

/// RETURN: bool, nothing but blanks, a comment, or a ',', '}' or ']' follows
///         'i' on the line: a binder stands without its value.
fn value_missing(text: &[char], i: usize) -> bool {
    let k = blank_end(text, i);
    k >= text.len() || among(text[k], "#,}]") || (text[k] == '/' && text.get(k + 1) == Some(&'/'))
}

/// RETURN: Some(usize), the object the member 'name' of object 'o' holds --
///         made, and empty, where none stands yet; None, the member stands
///         and holds no object: the path 'key' cannot describe a member of
///         it (fault recorded).
fn member_object(p: &mut Parse, o: usize, name: &str, quoted_f: bool, key: &str, key_position: &Position) -> Option<usize> {
    if name == "given" && !quoted_f { return Some(p.private_of(o, key_position.clone())); }
    match p.get(o, name) {
        None => {
            let result = p.object(key_position.clone());
            put(&mut p.arena[o].entry_list, (copy_of(name), in_tree(*key_position), INode::Object(result)));
            Some(result)
        }
        Some(INode::Object(standing)) => Some(standing),
        Some(node) => {
            p.fault(EParseFault::Syntax, key_position.clone(),
                    said!("'{}' holds {}; '{}' cannot describe a member of it", name, kind_text(&node), key));
            None
        }
    }
}

/// RETURN: bool, the key is bound: the cursor stands before its value, or at
///         the brace that binds without a sign; false, it is not (fault
///         recorded, the parse recovered). 'key_col': where the key began.
fn bound_f(cursor: &mut Cursor, p: &mut Parse, key: &str, key_col: usize) -> bool {
    match cursor.peek(0) {
        Some(':') => {
            cursor.skip(1);
            let foreign_said_f = step_foreign(cursor, p);
            if value_missing(cursor.text(), cursor.i_col) {
                //  A BINDER WITH NO VALUE (intend/61 o-10): nothing is written 'null'.
                if !foreign_said_f {
                    p.fault(EParseFault::Syntax, cursor.position(),
                            said!("a value is missing after ':'; nothing is written 'null'"));
                }
                let k = blank_end(cursor.text(), cursor.i_col);
                if k < cursor.text().len() && among(cursor.text()[k], ",}]") { cursor.i_col = k; } else { cursor.skip_entry("}"); }
                return false;
            }
            skip_space(cursor);
        }
        Some('{') => {}                                     // a brace binds without a sign
        Some('+') if cursor.peek(1) == Some('=') => {
            p.fault(EParseFault::Refused, cursor.position(), said!("'+=' does not exist here"));
            cursor.skip_entry("}");
            return false;
        }
        Some('=') => {
            //  ONLY ':' BINDS (intend/61 o-10, ruled 2026-12-19).
            p.fault(EParseFault::Refused, cursor.position(), said!("'=' does not exist here: a key is bound with ':'"));
            cursor.skip_entry("}");
            return false;
        }
        Some(c) if c != '\n' && among(c, KEY_STOP) && !among(c, ",}]#") => {
            let written = if !FAULT_TEXTS { String::new() } else {
                let text = &cursor.text()[key_col..];
                let n    = text.iter().take_while(|x| !matches!(x, ':' | '{' | '=')).count();
                let from = blank_end(&text[..n], 0);
                string(&text[from..n - text[from..n].iter().rev().take_while(|c| **c == ' ' || **c == '\t').count()])
            };
            p.fault(EParseFault::Syntax, cursor.position(),
                    said!("'{}' cannot stand in a bare key: a key with it carries quotes: \"{}\"", c, written));
            cursor.skip_entry("}");
            return false;
        }
        _ => {
            p.fault(EParseFault::Syntax, cursor.position(), said!("expected ':' or '{{' after key '{}'", key));
            cursor.skip_entry("}");
            return false;
        }
    }
    true
}

/// RETURN: nothing; one 'key: value' pair -- or a variant section, or the
///         declaration 'variants [ ... ]' -- is read into object 'o', whose
///         path is 'path'; faults recover at the next line. 'section' is the
///         one the entry stands in directly, 'owner' whose sections stand
///         here, 'level' the sections of this level.
#[allow(clippy::too_many_arguments)]
fn parse_entry(cursor: &mut Cursor, p: &mut Parse, mut o: usize, mut scope: Scope, mut path: usize, section: Option<Rc<Section>>,
               owner: Owner, level: LevelRef, form: Form) {
    let cell = match &form { Form::Cell(cell) if TABLES => Some(cell.clone()), _ => None };
    let rows = match &form { Form::Rows(rows) if TABLES => Some(rows.clone()), _ => None };
    let section = if VARIANTS { section } else { None };
    if !VARIANTS && cursor.peek(0) == Some('@') && cell.is_none() {
        absent(p, cursor.position(), ABSENT_SECTION);
        skip_block(cursor, "}]");
        return;
    }
    if VARIANTS && cursor.peek(0) == Some('@') && cell.is_none() {
        match &rows {
            Some(rows) => refused_section(cursor, p, rows),
            None       => parse_section(cursor, p, owner, path, level, scope),
        }
        return;
    }
    let begin        = cursor.place();
    let (entry_scope, entry_path) = (scope.clone(), path);
    let key_position = cursor.position();
    let quoted_f     = match &cell { Some(cell) => cell.quoted_f, None => cursor.peek(0) == Some('"') };
    let key = match &cell {
        Some(cell) => copy_of(&cell.key),
        None       => match parse_key(cursor, p) {
            Some(key) => key,
            None      => { cursor.skip_entry("}"); return; }
        },
    };
    if !quoted_f && key == "include" {
        //  'include' BARE IS REFUSED, IN QUOTES IT IS A KEY (2026-12-20).
        p.fault(EParseFault::Refused, key_position,
                said!("'include' is not supported: a specification refers to nothing outside its file; a key of that name carries quotes: \"include\""));
        cursor.skip_entry("}");
        return;
    }
    //  Blanks only: a comment between a key and its binder leaves the key
    //  without one.
    //  A cell stands where its value begins; no binder is looked for.
    if cell.is_none() { cursor.i_col = blank_end(cursor.text(), cursor.i_col); }
    //  A FOREIGN CHARACTER IS NAMED AND STEPPED OVER: where the binder stands
    //  behind it, the entry is read on (README H-83).
    if cell.is_none() && step_foreign(cursor, p) && !matches!(cursor.peek(0), Some(':') | Some('{'))
       && !(cursor.peek(0) == Some('[') && (quoted_f || key != "given")) {
        cursor.skip_entry("}");
        return;
    }
    if !VARIANTS && !quoted_f && key == "variants" {
        absent(p, key_position, "variants: 'variants [ ... ]'");
        skip_block(cursor, "}]");
        return;
    }
    if VARIANTS && !quoted_f && key == "variants" {
        let top_f = path == 0 && section.is_none() && p.around.is_none() && p.discard == 0;
        declaration(cursor, p, key_position, top_f);
        return;
    }
    //  A FOLDED TABLE (README H-85): the columns stand behind the key.
    let mut head: Option<Rc<Rows>> = None;
    if rows.is_some() {
        if cursor.peek(0) != Some(':') {
            let written = if quoted_f { said!("\"{}\"", key) } else { copy_of(&key) };
            syntax(p, cursor.position(), said!("a row of a table is written '{}: [ ... ]'", written));
            skip_block(cursor, "}");
            return;
        }
    } else if cell.is_none() && cursor.peek(0) == Some('[') && (quoted_f || key != "given") {
        if !TABLES {
            absent(p, key_position, "folded tables: '<key> [ ... ] { ... }'; a list is written '<key>: [ ... ]'");
            skip_block(cursor, "}]");
            return;
        }
        head = parse_head(cursor, p, &key).map(Rc::new);
        if head.is_none() { cursor.skip_entry("}"); return; }
    }
    if cell.is_none() && !bound_f(cursor, p, &key, begin.1) { return; }
    if rows.is_some() && cursor.peek(0) != Some('[') {
        syntax(p, cursor.position(), said!("a row of a table is written '[ ... ]', a cell per column"));
        skip_block(cursor, "}");
        return;
    }
    //  A DOT IN A BARE KEY IS A PATH, as in HOCON (intend/61 o-10): a key in
    //  quotes is one key, dots and all.
    let name_list: Vec<String> = if quoted_f || !key.contains('.') { vec![copy_of(&key)] } else { parts(&key) };
    if name_list.iter().any(|part| part.is_empty()) {
        syntax(p, key_position, said!("'{}' is no path: a name is missing beside a dot", key));
        cursor.skip_entry("}");
        return;
    }
    let last = name_list.len() - 1;
    if section.is_some() && (last > 0 || (!quoted_f && key == "given")) {
        //  A SECTION ADAPTS ITS OBJECT MEMBER BY MEMBER, an object in it the
        //  members of the object of that name: written as the object is.
        syntax(p, key_position, if last == 0 { said!("'given' stands in no variant section") } else {
            said!("a variant section states keys as its object does, not '{}': '{} {{ {}: ... }}'{}",
                    key, joined(&name_list[..last], " { "), name_list[last], if room(2 * last) { " }".repeat(last - 1) } else { String::new() })
        });
        cursor.skip_entry("}");
        return;
    }
    let general_f = VARIANTS && section.is_none() && p.mute == 0;
    let apply_f   = VARIANTS && p.discard == 0 && section.is_none() && p.vary.as_ref().map_or(false, |vary| vary.apply_f);
    let mut k = 0;
    let member = loop {
        let given_f = !quoted_f && name_list[k] == "given";
        let step    = if given_f { Member::Given } else { Member::Key(copy_of(&name_list[k])) };
        let member  = if TABLES && rows.is_some() { p.numbered(path, step) } else { p.child(path, step) };
        if !given_f {
            if general_f && k < last { p.state(member, true); }
            if apply_f && p.vary.as_ref().map_or(false, |vary| vary.pick_db.contains_key(&member)) {
                overridden(cursor, p, begin, entry_scope, entry_path, o, path, member, scope, copies(&name_list[..=k]), form);
                return;
            }
        }
        if k == last { break member; }
        o = match member_object(p, o, &name_list[k], quoted_f, &key, &key_position) {
            Some(o) => o,
            None    => { cursor.skip_entry("}"); return; }
        };
        scope = inside(Seen::Object(o), &scope);
        path  = member;
        k    += 1;
    };
    let name    = copy_of(&name_list[last]);
    let brace_f = cursor.peek(0) == Some('{');
    if name == "given" && !quoted_f {
        //  THE AUTHOR'S OWN KEYS (intend/61 o-7): seen by the templates and
        //  expressions below, part of no result.
        if !brace_f {
            after(p, move |cursor, p| parse_value(cursor, p, false, scope, 0),
                  move |_, p| syntax(p, key_position,
                      said!("'given' holds the keys that templates and expressions name; it is written 'given {{ ... }}'")));
            return;
        }
        let own = p.private_of(o, key_position);
        cursor.skip(1);
        parse_body(cursor, p, own, Some('}'), &scope, member, (Some(own), member), None);
        return;
    }
    if section.is_some() {
        let general = general_value(p, &name, owner, &scope);
        scope = inside(Seen::General(copy_of(&name), general), &scope);
        p.self_value = None;
    }
    //  AN OBJECT, HOWEVER IT IS WRITTEN: '{ }', a table of named rows, a row.
    let object_f = brace_f || rows.is_some();
    if let Some(rows) = &rows {
        if p.discard == 0 && room(mapped::<usize, ()>()) && !rows.row_set.borrow_mut().insert(member) {
            //  ONE MISTAKE, ONE FAULT: a row stated twice is refused whole.
            syntax(p, key_position, said!("duplicate key '{}'; the first stands, this one is refused", key));
            skip_block(cursor, "}");
            return;
        }
    }
    let standing   = p.get(o, &name);
    let standing_f = standing.is_some();
    let stands     = if let Some(INode::Object(standing_o)) = standing { Some(standing_o) } else { None };
    let enter = move |p: &mut Parse, node: INode| {
        if standing_f { syntax(p, key_position, said!("duplicate key '{}'; the first stands, this one is refused", key)); }
        else          { put(&mut p.arena[o].entry_list, (name, in_tree(key_position), node)); }
    };
    if let (Some(section), true) = (&section, object_f) {
        //  AN OBJECT IN A SECTION ADAPTS THE MEMBERS of the general object of
        //  its name (ruled 2026-12-21): read as a section of that object.
        cursor.skip(1);
        let into       = match stands { Some(into) => into, None => p.object(key_position) };
        let owner_path = p.child(section.owner_path, Member::Key(copy_of(&name_list[last])));
        let inner      = Rc::new(Section { owner_path, body: into, body_path: member, depth: section.depth,
                                           context: section.context.clone(), record_f: section.record_f });
        after(p, move |cursor, p| match rows {
                  Some(rows) => parse_row(cursor, p, rows, into, &scope, member, (None, owner_path), Some(inner)),
                  None       => parse_rows_body(cursor, p, into, Some('}'), &scope, member, (None, owner_path), Some(inner), head),
              },
              move |_, p| if stands.is_none() { enter(p, INode::Object(into)) });
        return;
    }
    if general_f { p.state(member, object_f || stands.is_some()); }
    if let (Some(into), true) = (stands, object_f) {
        //  FURTHER MEMBERS OF AN OBJECT THAT STANDS: described, not merged.
        cursor.skip(1);
        match rows {
            Some(rows) => parse_row(cursor, p, rows, into, &scope, member, (Some(into), member), None),
            None       => parse_rows_body(cursor, p, into, Some('}'), &scope, member, (Some(into), member), None, head),
        }
        return;
    }
    let cell_f = cell.is_some();
    after(p, move |cursor, p| {
              if TABLES && head.is_some() && !object_f { parse_row_list(cursor, p, head.expect("a head"), scope, member); }
              else if TABLES && (head.is_some() || rows.is_some()) {
                  cursor.skip(1);
                  let o = p.object(cursor.position());
                  match rows {
                      Some(rows) => parse_row(cursor, p, rows, o, &scope, member, (Some(o), member), None),
                      None       => parse_rows_body(cursor, p, o, Some('}'), &scope, member, (Some(o), member), None, head),
                  }
              }
              else { parse_value(cursor, p, cell_f, scope, member); }
          },
          move |_, p| if let Some(node) = p.done.take() {      // None: the value parser has recovered already
              if general_f { p.state(member, matches!(node, INode::Object(_))); }
              enter(p, node);
          });
}

// ------------------------------------------------------------ folded tables

/// RETURN: Some(Rows), the columns of the folded table 'key'; the cursor stands
///         on the '{' or ':' that opens its rows. None, no table stands here
///         (fault recorded). A column is a key, written as a key. A COLUMN
///         THAT IS NONE is a fault, and the rows are read all the same: one
///         mistake, one fault. Its faults are said only where rows follow:
///         '[ 1, 2 ]' behind a key is a list whose ':' was forgotten.
fn parse_head(cursor: &mut Cursor, p: &mut Parse, key: &str) -> Option<Rows> {
    let said = core::mem::take(&mut p.fault_list); p.quiet += 1;
    let mut cell_list: Vec<Option<Rc<Cell>>> = Vec::new();
    let mut column_list: Vec<(String, Vec<String>)> = Vec::new();
    cursor.skip(1);
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { continue; }
        if cursor.at_end() {
            p.fault_list = said; p.quiet -= 1;
            syntax(p, cursor.position(), said!("unterminated columns of '{}': ']' missing", key));
            return None;
        }
        if cursor.peek(0) == Some(']') { cursor.skip(1); break; }
        let position = cursor.position();
        let quoted_f = cursor.peek(0) == Some('"');
        let name = match parse_key(cursor, p) {
            Some(name) => name,
            None       => { put(&mut cell_list, None); cursor.skip_entry("]"); continue; }
        };
        let stray = rest_of_line_free(cursor, Some(']'));
        if step_foreign(cursor, p) {
            if rest_of_line_free(cursor, Some(']')).is_some() { cursor.skip_unquoted(); }
        } else if let Some(found) = stray {
            separator_fault(cursor, p, "a column", found);
            cursor.i_col = blank_end(cursor.text(), cursor.i_col);
            cursor.skip_unquoted();
        }
        let name_path: Vec<String> = if quoted_f { vec![copy_of(&name)] } else { parts(&name) };
        match column_refused(&name, &name_path, quoted_f, &mut column_list) {
            Some(message) => { syntax(p, position, message); put(&mut cell_list, None); }
            None          => put(&mut cell_list, Some(Rc::new(Cell { key: name, quoted_f }))),
        }
    }
    cursor.i_col = blank_end(cursor.text(), cursor.i_col);
    let text  = cursor.text();
    let mut k = cursor.i_col;
    if text.get(k) == Some(&':')      { k = blank_end(text, k + 1); }
    else if text.get(k) == Some(&'[') { k = text.len(); }
    let opener = text.get(k).copied();
    if opener != Some('{') && opener != Some('[') {
        p.fault_list = said; p.quiet -= 1;
        syntax(p, cursor.position(),
               said!("behind the columns of '{}' stand its rows, '{{' or ': ['; a list is written '{}: [ ... ]'", key, key));
        return None;
    }
    if cell_list.is_empty() { syntax(p, cursor.position(), said!("a table has a column")); }
    let mut found = core::mem::replace(&mut p.fault_list, said);
    let fault_f   = !found.is_empty();
    if grown_by(&mut p.fault_list, found.len()) { p.fault_list.append(&mut found); }
    p.quiet -= 1;
    p.room_checked();
    Some(Rows { cell_list, fault_f, list_f: opener == Some('['), row_set: RefCell::new(BTreeSet::new()) })
}

/// RETURN: Some(String), why the key 'name', the path 'name_path', is no column
///         beside those of 'column_list' -- name and path of each; None, it is
///         one, and 'column_list' has taken it.
fn column_refused(name: &str, name_path: &[String], quoted_f: bool, column_list: &mut Vec<(String, Vec<String>)>) -> Option<String> {
    if !quoted_f && ["given", "variants", "include"].contains(&name_path[0].as_str()) {
        return Some(said!("'{}' is no column; a key of that name carries quotes: \"{}\"", name, name));
    }
    if name_path.iter().any(|part| part.is_empty()) { return Some(said!("'{}' is no path: a name is missing beside a dot", name)); }
    if column_list.iter().any(|(_, path)| path.as_slice() == name_path) { return Some(said!("column '{}' stands twice", name)); }
    //  THE FIRST COLUMN THAT LEADS THROUGH ITS PATH -- or, where none does, the
    //  one whose path is the shortest beginning of it.
    let other = column_list.iter().find(|(_, path)| path.starts_with(name_path))
                .or_else(|| column_list.iter().filter(|(_, path)| name_path.starts_with(path)).min_by_key(|(_, path)| path.len()));
    if let Some((other, _)) = other { return Some(said!("column '{}' and column '{}' state the same member", name, other)); }
    put(column_list, (copy_of(name), copies(name_path)));
    None
}

/// RETURN: nothing; the rows of a folded table up to ']', an object each, are
///         read: the list is 'p.done'. The cursor stands on the '['.
fn parse_row_list(cursor: &mut Cursor, p: &mut Parse, rows: Rc<Rows>, scope: Scope, path: usize) {
    let position = cursor.position();
    cursor.skip(1);
    row_list_goes_on(cursor, p, rows, position, Vec::new(), scope, path);
}

fn row_list_goes_on(cursor: &mut Cursor, p: &mut Parse, rows: Rc<Rows>, position: Position, mut row_list: Vec<INode>, scope: Scope,
                    path: usize) {
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { continue; }
        if cursor.at_end() || cursor.peek(0) == Some('}') {
            syntax(p, cursor.position(), said!("unterminated table: ']' missing{}", if cursor.at_end() { "" } else { " before '}'" }));
            break;
        }
        if cursor.peek(0) == Some(']') { cursor.skip(1); break; }
        if cursor.peek(0) == Some('@') { refused_section(cursor, p, &rows); continue; }
        if cursor.peek(0) != Some('[') {
            syntax(p, cursor.position(), said!("a row of a table is written '[ ... ]', a cell per column"));
            skip_block(cursor, "]");
            continue;
        }
        cursor.skip(1);
        let line     = cursor.i_line;
        let o        = p.object(cursor.position());
        let row_path = p.child(path, Member::Item(row_list.len()));
        let (rows_in, scope_in) = (rows.clone(), scope.clone());
        after(p, move |cursor, p| parse_row(cursor, p, rows_in, o, &scope_in, row_path, (Some(o), row_path), None),
              move |cursor, p| {
                  if let Some(row) = p.done.take() { put(&mut row_list, row); }
                  if !cursor.at_end() && !(cursor.i_col == 0 && cursor.i_line > line) {
                      if let Some(found) = rest_of_line_free(cursor, Some(']')) {
                          if found != '}' && !foreign_f(found) {
                              separator_fault(cursor, p, "a row", found);
                              cursor.i_col = blank_end(cursor.text(), cursor.i_col);
                              cursor.skip_unquoted();
                          }
                      }
                  }
                  row_list_goes_on(cursor, p, rows, position, row_list, scope, path);
              });
        return;
    }
    p.done = Some(INode::List(Rc::new(row_list), in_tree(position)));
}

/// What a row knows while its cells are read: how many are, whether the count
/// is held against it no more, the line of the cell read last.
#[derive(Clone, Copy)]
struct RowState { n: usize, fault_f: bool, line: usize }

/// RETURN: nothing; the cells up to ']' are read as the members of object 'o'
///         that the columns name; 'o' is what is 'done'. The cursor stands
///         behind the '['. A CELL IS READ BY 'parse_entry', its column as the
///         key: only so does a variant reach it (README H-86). 'owner',
///         'section': as 'parse_body' takes them.
#[allow(clippy::too_many_arguments)]
fn parse_row(cursor: &mut Cursor, p: &mut Parse, rows: Rc<Rows>, o: usize, outer: &Scope, path: usize, owner: Owner,
             section: Option<Rc<Section>>) {
    let at    = cursor.position();
    let begin = Position { line: at.line, column: at.column - 1 };
    let state = RowState { n: 0, fault_f: rows.fault_f, line: cursor.i_line };
    row_goes_on(cursor, p, rows, o, begin, inside(Seen::Object(o), outer), path, owner, section, new_level(), state);
}

/// RETURN: nothing; a cell of a row is read: what follows it on its line is
///         checked -- it began at 'before', 'fault_n' faults stood then.
fn cell_read(cursor: &mut Cursor, p: &mut Parse, state: &mut RowState, before: Place, fault_n: usize) {
    state.n += 1;
    if cursor.place() == before { cursor.skip(1); }
    else if p.fault_list.len() == fault_n && !cursor.at_end() {
        let found = rest_of_line_free(cursor, Some(']'));
        if step_foreign(cursor, p) {
            if !matches!(rest_of_line_free(cursor, Some(']')), None | Some('}')) { cursor.skip_unquoted(); }
        } else if let Some(found) = found {
            if found != '}' {
                separator_fault(cursor, p, "a cell", found);
                cursor.i_col = blank_end(cursor.text(), cursor.i_col);
                cursor.skip_unquoted();
            }
        }
    }
    if p.fault_list.len() > fault_n { state.fault_f = true; }
}

#[allow(clippy::too_many_arguments)]
fn row_goes_on(cursor: &mut Cursor, p: &mut Parse, rows: Rc<Rows>, o: usize, begin: Position, scope: Scope, path: usize, owner: Owner,
               section: Option<Rc<Section>>, level: LevelRef, mut state: RowState) {
    let cell_n = rows.cell_list.len();
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { continue; }
        if cursor.peek(0) == Some(']') { cursor.skip(1); break; }
        let lost_f = cursor.i_line > state.line && row_begins(cursor, p, state.fault_f || state.n >= cell_n);
        if cursor.at_end() || cursor.peek(0) == Some('}') || lost_f {
            //  THE NEXT ROW, or what holds the table, begins: the ']' is
            //  missing -- said once, and never where a fault ate it.
            if !(lost_f && state.fault_f && !rows.fault_f) { syntax(p, begin, said!("unterminated row: ']' missing")); }
            if lost_f { cursor.i_col = 0; }
            state.fault_f = true;
            break;
        }
        let fault_n = p.fault_list.len();
        let before  = cursor.place();
        state.line  = cursor.i_line;
        let cell    = rows.cell_list.get(state.n).cloned().flatten();
        if cursor.peek(0) == Some('@') {
            refused_section(cursor, p, &rows);
            cell_read(cursor, p, &mut state, before, fault_n);
            continue;
        }
        let (scope_in, section_in, level_in) = (scope.clone(), section.clone(), level.clone());
        match cell {
            None => {
                if state.n >= cell_n && !state.fault_f {
                    syntax(p, cursor.position(), said!("the row has more cells than the table columns ({})", cell_n));
                }
                let loud = core::mem::take(&mut p.fault_list); p.quiet += 1;
                after(p, move |cursor, p| parse_value(cursor, p, true, scope_in, 0),
                      move |cursor, p| {
                          p.done       = None;
                          p.fault_list = loud; p.quiet -= 1;
                          cell_read(cursor, p, &mut state, before, fault_n);
                          row_goes_on(cursor, p, rows, o, begin, scope, path, owner, section, level, state);
                      });
            }
            Some(cell) => {
                after(p, move |cursor, p| match section_in {
                          None          => parse_entry(cursor, p, o, scope_in, path, None, owner, level_in, Form::Cell(cell)),
                          Some(section) => parse_section_entry(cursor, p, section, scope_in, path, owner, level_in, Form::Cell(cell)),
                      },
                      move |cursor, p| {
                          cell_read(cursor, p, &mut state, before, fault_n);
                          row_goes_on(cursor, p, rows, o, begin, scope, path, owner, section, level, state);
                      });
            }
        }
        return;
    }
    if state.n < cell_n && !state.fault_f {
        let lacking: Vec<String> = rows.cell_list[state.n..].iter().flatten().map(|cell| said!("'{}'", cell.key)).list();
        syntax(p, begin, said!("the row lacks {}; a cell that holds nothing is written 'null'", joined(&lacking, ", ")));
    }
    p.done = Some(INode::Object(o));
}

/// RETURN: bool, what begins at the cursor is the table's next row and no cell:
///         'key: [' -- or a bare '[' where 'bare_f' says that no cell is due:
///         behind a fault, behind the last column. The cursor stays.
fn row_begins(cursor: &mut Cursor, p: &mut Parse, bare_f: bool) -> bool {
    match cursor.peek(0) {
        Some('[')       => return bare_f,
        None | Some('\n') => return false,
        Some(c) if among(c, "]}@$!~{") => return false,
        _ => {}
    }
    let place = cursor.place();
    let loud  = core::mem::take(&mut p.fault_list); p.quiet += 1;
    let key   = parse_key(cursor, p);
    p.fault_list = loud; p.quiet -= 1;
    let text = cursor.text();
    let k    = blank_end(text, cursor.i_col);
    let result = key.is_some() && text.get(k) == Some(&':') && text.get(blank_end(text, k + 1)) == Some(&'[');
    cursor.goto(place);
    result
}

/// RETURN: nothing. A variant section stands inside the folded table of 'rows':
///         a fault that names the form that adapts it, and the section is
///         stepped over (README H-86).
fn refused_section(cursor: &mut Cursor, p: &mut Parse, rows: &Rows) {
    let text  = cursor.text();
    let n     = text[cursor.i_col + 1..].iter().take_while(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || **c == '_' || **c == '.').count();
    let named = string(&text[cursor.i_col..cursor.i_col + 1 + n]);
    if !VARIANTS { absent(p, cursor.position(), ABSENT_SECTION); }
    else { syntax(p, cursor.position(), if rows.list_f {
        said!("a table holds rows only; a variant adapts the list of rows from outside, as a whole: '{} {{ <table> [ ... ]: [ ... ] }}'", named)
    } else {
        said!("a table holds rows only; a variant adapts a cell from outside: '{} {{ <table> {{ <row> {{ <column>: ... }} }} }}'", named)
    }); }
    skip_block(cursor, "}]");
}

/// RETURN: nothing. Steps over what is left of a faulty entry as 'skip_entry'
///         does -- and over the '{ }' and '[ ]' it opens, over as many lines as
///         they take, texts and comments passed over.
fn skip_block(cursor: &mut Cursor, closer_set: &str) {
    let mut depth = 0i64;
    while !cursor.at_end() {
        let text = cursor.text();
        let n    = text.len();
        let mut k = cursor.i_col;
        let mut stop: Option<usize> = None;
        while k < n {
            let c = text[k];
            if c == '"' {
                k += 1;
                while k < n && text[k] != '"' { k += if text[k] == '\\' { 2 } else { 1 }; }
            }
            else if c == '#' || (c == '/' && k + 1 < n && text[k + 1] == '/') { break; }
            else if c == '{' || c == '[' { depth += 1; }
            else if c == '}' || c == ']' {
                if depth == 0 && among(c, closer_set) { stop = Some(k); break; }
                depth -= 1;
            }
            else if c == ',' && depth <= 0 { stop = Some(k); break; }
            k += 1;
        }
        if let Some(k) = stop { cursor.i_col = k; return; }
        cursor.skip_line();
        if depth <= 0 { return; }
    }
}

/// RETURN: Option<INode>, the value that '{name}' names in the section's entry
///         for 'name' (ruled 2026-12-21): what the object states generally
///         ABOVE the section (H-23) -- or, where the entry is read in the
///         general key's place, the value standing there; None, none.
fn general_value(p: &Parse, name: &str, owner: Owner, scope: &Scope) -> Option<INode> {
    if let Some((key, held)) = &p.self_value { if key == name { return held.as_ref().map(INode::copied); } }
    let mut stated = owner.0;
    if stated.is_none() {
        //  An object in a section: its general object is the value the
        //  enclosing entry names, the innermost in scope.
        let mut at = scope;
        while let Some(link) = at {
            if let Seen::General(_, general) = &link.seen {
                if let Some(INode::Object(o)) = general { stated = Some(*o); }
                break;
            }
            at = &link.outer;
        }
    }
    stated.and_then(|o| p.get(o, name))
}

/// RETURN: nothing. The entry beginning at 'begin' states the member 'member' of
///         object 'o', at 'path', that a section applying overrides: the
///         statement is read into nothing -- its faults remain faults -- and,
///         where the member is stated the first time, THE ENTRY OF THE DEEPEST
///         SECTION THAT APPLIES IS READ HERE, with the scope of this place:
///         every relation below sees the variant's value (README H-73). Its
///         faults were said where the section stands; here it is read without
///         a word, '{name}' standing for the general value.
#[allow(clippy::too_many_arguments)]
fn overridden(cursor: &mut Cursor, p: &mut Parse, begin: Place, entry_scope: Scope, entry_path: usize, o: usize, path: usize,
              member: usize, scope: Scope, name_list: Vec<String>, form: Form) {
    cursor.goto(begin);
    p.discard += 1;
    let general = p.object(cursor.position());
    after(p, move |cursor, p| parse_entry(cursor, p, general, entry_scope, entry_path, None, (Some(general), entry_path), new_level(), form),
          move |cursor, p| {
        p.discard -= 1;
        let vary = p.vary.as_mut().expect("read for variants");
        if !room(mapped::<usize, ()>()) || !vary.applied.insert(member) { return; }
        let pick = vary.pick_db[&member].clone();
        //  THE GENERAL VALUE: the statement just read into nothing holds it,
        //  perhaps down a path.
        let mut held = Some(INode::Object(general));
        for further in &name_list {
            held = match held { Some(INode::Object(at)) => p.get(at, further), _ => None };
        }
        let behind = cursor.place();
        let around = core::mem::replace(&mut p.around, pick.context.clone());
        let loud   = core::mem::take(&mut p.fault_list); p.quiet += 1;
        cursor.goto(pick.place);
        p.self_value = name_list.last().map(|name| (copy_of(name), held));
        p.mute      += 1;
        let section = Rc::new(Section { owner_path: path, body: general, body_path: pick.body_path, depth: pick.depth,
                                        context: pick.context.clone(), record_f: false });
        let picked = match &pick.cell { Some(cell) => Form::Cell(cell.clone()), None => Form::Plain };
        after(p, move |cursor, p| parse_entry(cursor, p, o, scope, pick.body_path, Some(section), (Some(o), path), new_level(), picked),
              move |cursor, p| {
            p.mute      -= 1;
            p.self_value = None;
            p.fault_list = loud; p.quiet -= 1;
            p.around     = around;
            cursor.goto(behind);
        });
    });
}

/// RETURN: String, the variant named behind the '@' at the cursor, '' where
///         none is; it is stepped over, and the blanks behind it -- foreign
///         characters too, behind the '@' only where it is no relation's
///         ('base_f'): 'foreign_said_f' is true then.
fn section_word(cursor: &mut Cursor, p: &mut Parse, base_f: bool, foreign_said_f: &mut bool) -> String {
    cursor.skip(1);
    if !base_f && step_foreign(cursor, p) { *foreign_said_f = true; }
    let word = section_path(cursor.text().get(cursor.i_col..).unwrap_or(EMPTY));
    cursor.i_col = blank_end(cursor.text(), cursor.i_col + word.len());
    if step_foreign(cursor, p) { *foreign_said_f = true; }
    word
}

/// RETURN: Some(String), what is wrong with a section for the variant 'word' at
///         this place; None, nothing.
fn section_fault(p: &Parse, word: &str, level: &Level) -> Option<String> {
    if word.is_empty() { return Some(said!("'@' alone names no variant: a section is '@<NAMESPACE>.<VARIANT> {{ ... }}'")); }
    let namespace = namespace_of(word);
    if namespace == word {
        let full: Vec<String> = p.declared.iter().filter(|v| v.strip_suffix(word).is_some_and(|rest| rest.ends_with('.'))).map(|v| said!("'@{}'", v)).list();
        return Some(said!("'@{}' names no variant: a section names a variant with its namespace, {}", word,
                            if full.is_empty() { said!("'@<NAMESPACE>.{}'", word) } else { joined(&full, " or ") }));
    }
    if !p.declared.iter().any(|v| v == word) {
        let member: Vec<String> = p.declared.iter().filter(|v| v.contains('.') && namespace_of(v) == namespace)
                                                   .map(|v| said!("@{}", v)).list();
        return Some(if member.is_empty() {
            said!("'@{}' is not declared: 'variants [ ... ]' above declares no namespace '{}'", word, namespace)
        } else {
            said!("'@{}' is not declared; '{}' has {}", word, namespace, joined(&member, ", "))
        });
    }
    if let Some(first) = level.first.as_ref().filter(|first| namespace_of(first) != namespace) {
        return Some(said!("'@{}' stands beside '@{}': the sections of one level select within one namespace", word, first));
    }
    if level.section_db.contains_key(word) { return Some(said!("'@{}' stands twice at this level", word)); }
    let mut at = &p.around;
    while let Some(around) = at {
        if around.word.split('.').next() == word.split('.').next() {
            if word.strip_prefix(around.word.as_str()).is_some_and(|rest| rest.starts_with('.')) { return None; }
            return Some(said!("'@{}' inside '@{}' can never apply", word, around.word));
        }
        at = &around.outer;
    }
    None
}

/// RETURN: nothing; the variant section '@NAMESPACE.NAME { ... }' at the cursor
///         is read, at the level 'level' of the body 'path'; its entries
///         belong to 'owner'. It applies where its variant is read for and
///         every section around it applies; every section is read for its
///         faults in every reading (README H-70 .. H-74).
fn parse_section(cursor: &mut Cursor, p: &mut Parse, owner: Owner, path: usize, level: LevelRef, scope: Scope) {
    let level    = level.expect("read for variants");
    let position = cursor.position();
    let mut foreign_said_f = false;
    let word     = section_word(cursor, p, false, &mut foreign_said_f);
    //  A VARIANT RELATION (ruled 2026-12-21): '@OS.MACOS : @OS.BSD { ... }' --
    //  here MACOS reads as BSD does, and as its own entries say.
    let (mut base, mut base_position) = (None, position);
    if cursor.peek(0) == Some(':') {
        cursor.skip(1);
        cursor.i_col  = blank_end(cursor.text(), cursor.i_col);
        if step_foreign(cursor, p) { foreign_said_f = true; }
        base_position = cursor.position();
        base          = Some(if cursor.peek(0) == Some('@') { section_word(cursor, p, true, &mut foreign_said_f) } else { String::new() });
    }
    if cursor.peek(0) != Some('{') {
        let shown = if word.is_empty() { "<NAMESPACE>.<VARIANT>" } else { &word };
        if !foreign_said_f { syntax(p, cursor.position(), said!("a variant section is written '@{} {{ ... }}'", shown)); }
        cursor.skip_entry("}");
        return;
    }
    cursor.skip(1);
    let place = cursor.place();
    let fault = section_fault(p, &word, &level.borrow());
    let ok_f  = fault.is_none();
    if let Some(message) = fault { syntax(p, position, message); base = None; }
    if let Some(named) = &base {
        let wrong = if named.is_empty() {
            Some(said!("'@{} :' relates to a section: '@{} : @<NAMESPACE>.<VARIANT> {{ ... }}'", word, word))
        } else if namespace_of(named) != namespace_of(&word) {
            Some(said!("'@{}' lies in another namespace than '@{}': a variant relates to one of its own namespace", named, word))
        } else if !level.borrow().section_db.contains_key(named) {
            Some(said!("'@{} : @{}': no section '@{}' stands above at this level; a variant relates to one stated before it",
                         word, named, named))
        } else { None };
        if let Some(message) = wrong { syntax(p, base_position, message); base = None; }
    }
    let body_path = p.child(path, Member::Section(copy_of(&word)));
    let word_n = word.len() + BLOCK;
    if ok_f && room(mapped::<String, (Place, usize, Option<String>)>() + 2 * mapped::<String, ()>() + 4 * word_n + base.as_ref().map_or(0, |b| 2 * b.len() + 2 * BLOCK)) {
        let mut level = level.borrow_mut();
        if level.first.is_none() { level.first = Some(word.clone()); }
        level.section_db.insert(word.clone(), (place, body_path, base.clone()));
        p.seen.insert(word.clone());
    }
    let applies = ok_f && p.discard == 0 && p.vary.as_ref().map_or(false, |vary| vary.name_set.contains(&word))
                  && p.around.as_ref().map_or(true, |around| around.applies);
    let record_f = applies && !p.vary.as_ref().map_or(false, |vary| vary.apply_f);
    if applies && !full_f() { p.triggered.insert(word.clone()); }
    let outer = p.around.clone();
    let depth = outer.as_ref().map_or(0, |around| around.depth) + 1;
    p.around  = Some(Rc::new(AroundLink { word, applies, depth, outer: outer.clone() }));
    //  THE SECTIONS IT RELATES TO apply here as well, beneath it.
    let base  = if record_f { base } else { None };
    let scope_in = scope.clone();
    after(p, move |cursor, p| related(cursor, p, base, 1, Some(level), scope_in, owner, position),
          move |cursor, p| {
        cursor.goto(place);
        let body    = p.object(position);
        let section = Rc::new(Section { owner_path: owner.1, body, body_path, depth: depth as f64, context: p.around.clone(), record_f });
        after(p, move |cursor, p| parse_body(cursor, p, body, Some('}'), &scope, body_path, owner, Some(section)),
              move |_, p| p.around = outer);
    });
}

/// RETURN: nothing; the section 'base', and those it relates to in turn, are
///         read again in silence, picking, each a step shallower than the one
///         that names it ('k'-th).
#[allow(clippy::too_many_arguments)]
fn related(cursor: &mut Cursor, p: &mut Parse, base: Option<String>, k: usize, level: LevelRef, scope: Scope, owner: Owner,
           position: Position) {
    let base = match base { Some(base) => base, None => return };
    if !room(2 * base.len() + 64 * core::mem::size_of::<usize>()) { return; }
    let (place, body_path, further) = level.as_ref().expect("a section has one").borrow().section_db[&base].clone();
    let loud    = core::mem::take(&mut p.fault_list); p.quiet += 1;
    let (into, body) = (p.object(position), p.object(position));
    let depth   = p.around.as_ref().map_or(0, |around| around.depth) as f64 - k as f64 / 1000.0;
    let section = Rc::new(Section { owner_path: owner.1, body, body_path, depth, context: p.around.clone(), record_f: true });
    cursor.goto(place);
    p.mute += 1;
    let scope_in = scope.clone();
    after(p, move |cursor, p| parse_body(cursor, p, into, Some('}'), &scope_in, body_path, owner, Some(section)),
          move |cursor, p| {
        p.mute      -= 1;
        p.fault_list = loud; p.quiet -= 1;
        related(cursor, p, further, k + 1, level, scope, owner, position);
    });
}

/// RETURN: nothing; 'variants [ ... ]' is read at the cursor (behind the key) --
///         a tree of names, '@' before each namespace -- into 'p.declared'
///         where it is the text's one declaration at its outermost level
///         ('top_f'); read for its faults alone, else (README H-70).
fn declaration(cursor: &mut Cursor, p: &mut Parse, key_position: Position, top_f: bool) {
    if cursor.peek(0) == Some(':') {
        cursor.skip(1);
        cursor.i_col = blank_end(cursor.text(), cursor.i_col);
        step_foreign(cursor, p);
    }
    if cursor.peek(0) != Some('[') {
        syntax(p, key_position, said!("'variants' declares the variants of a text: 'variants [ @OS [ WINDOWS, LINUX ] ]'"));
        cursor.skip_entry("}");
        return;
    }
    if !top_f            { syntax(p, key_position, said!("'variants' is declared at the outermost level of a text")); }
    else if p.declared_f { syntax(p, key_position, said!("'variants' is declared once in a text")); }
    let keep_f = top_f && !p.declared_f;
    if keep_f { p.declared_f = true; }
    cursor.skip(1);
    /// A name just read: its path; refused, and so is what its '[' holds.
    #[derive(Clone)]
    enum Named { Path(String), Refused }
    //  THE LISTS OPEN, innermost last: what they declare members of.
    let mut open: Vec<Named> = vec![Named::Path(String::new())];
    let mut last: Option<Named> = None;
    let mut bare: Option<(String, Position)> = None;             // a namespace whose '[' has not come yet
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { continue; }
        if cursor.at_end() { syntax(p, cursor.position(), said!("unterminated declaration: ']' missing")); return; }
        let (c, position) = (cursor.peek(0), cursor.position());
        if c != Some('[') {
            if let Some((name, at)) = bare.take() { syntax(p, at, said!("'@{}' declares no variant: '@{} [ <NAME>, ... ]'", name, name)); }
        }
        if c == Some(']') {
            cursor.skip(1);
            open.pop();
            last = None;
            if open.is_empty() { return; }
            continue;
        }
        if c == Some('[') {
            cursor.skip(1);
            if last.is_none() { syntax(p, position, said!("'[' follows a name: '<NAME> [ ... ]'")); }
            put(&mut open, last.take().unwrap_or(Named::Refused));
            bare = None;
            continue;
        }
        let at_f = c == Some('@');
        if at_f { cursor.skip(1); step_foreign(cursor, p); }
        let word = variant_name(cursor.text().get(cursor.i_col..).unwrap_or(EMPTY));
        if word.is_empty() {
            syntax(p, position, said!("{} cannot stand in 'variants [ ... ]'", what_it_is(&stripped(cursor.peek(0)))));
            cursor.skip(1);
            last = None;
            continue;
        }
        cursor.skip(word.len());
        last = Some(Named::Refused);
        if let Some(Named::Path(prefix)) = open.last() { if !room(4 * (prefix.len() + word.len() + BLOCK) + mapped::<String, ()>()) { return; } }
        match open.last().cloned() {
            Some(Named::Path(prefix)) => {
                if word.chars().any(|c| c.is_ascii_lowercase()) {
                    syntax(p, position, said!("'{}': a variant is written in capitals, digits and '_'", word));
                } else if prefix.is_empty() && !at_f {
                    syntax(p, position, said!("'{}': a namespace is written '@{}'", word, word));
                } else if !prefix.is_empty() && at_f {
                    syntax(p, position, said!("'@{}': a member is written without '@'", word));
                } else {
                    let path = if prefix.is_empty() { word.clone() } else { [&prefix[..], &word].join(".") };
                    //  A NAME A TABLE HANDED IN DECLARES TOO is the same name: the
                    //  declarations meet, they do not collide.
                    if keep_f && !p.own_declared.insert(path.clone()) { syntax(p, position, said!("'@{}' is declared twice", path)); }
                    else if keep_f { p.declare(&path); }
                    last = Some(Named::Path(path));
                    if prefix.is_empty() { bare = Some((word, position)); }
                }
            }
            _ => {}                                              // inside a list already refused
        }
        let k = blank_end(cursor.text(), cursor.i_col);
        let rest = cursor.text().get(k).copied();
        if let Some(c) = rest.filter(|c| !among(*c, ",[]#") && !foreign_f(*c) && !(*c == '/' && cursor.text().get(k + 1) == Some(&'/'))) {
            syntax(p, position, said!("after a name stands ',', '[', ']' or the line's end, not {}", what_it_is(&c.to_string())));
            cursor.i_col = k;
            cursor.skip_unquoted();
        }
    }
}

/// RETURN: Some(key); None where no key stands here (fault recorded).
fn parse_key(cursor: &mut Cursor, p: &mut Parse) -> Option<String> {
    if cursor.peek(0) == Some('"') {
        let begin = cursor.position();
        if cursor.peek(1) == Some('"') && cursor.peek(2) == Some('"') {
            p.fault(EParseFault::Syntax, begin,
                    said!("a text of several lines is no key: a key stands in one pair of double quotes"));
            return None;
        }
        let key = parse_quoted(cursor, p, false);
        if key.as_deref() == Some("") {
            p.fault(EParseFault::Syntax, begin, said!("a key is not empty"));
            return None;
        }
        return key;
    }
    let text = bare_key(cursor.text(), cursor.i_col);
    if text.is_empty() || all_in(&text, OPERATOR_SET) || text == "$" {
        let shown = if FAULT_TEXTS && text.is_empty() { stripped(cursor.peek(0)) } else { text };
        p.fault(EParseFault::Syntax, cursor.position(), said!("expected a key, found {}", what_it_is(&shown)));
        return None;
    }
    cursor.skip(text.chars().count());
    Some(text)
}

/// What a value is here: read, or the beginning of an object, of a list, or of
/// a list relation.
enum ValueStep { Read(Option<INode>), Object, List(Position), Joined(Position) }

/// RETURN: ValueStep::Read(Some(node)), the value here -- a scalar; Read(None),
///         nothing usable stands here (fault recorded); Object, List or
///         Joined, a '{', '[' or '~[' opens one, stepped over.
fn value_begin(cursor: &mut Cursor, p: &mut Parse, in_list_f: bool) -> ValueStep {
    skip_space(cursor);
    let position = cursor.position();
    ValueStep::Read(match cursor.peek(0) {
        Some('{') => { cursor.skip(1); return ValueStep::Object; }
        Some('[') => { cursor.skip(1); return ValueStep::List(position); }
        Some('~') if cursor.peek(1) == Some('[') => {
            if JOINS { cursor.skip(2); return ValueStep::Joined(position); }
            absent(p, position, "list relations: '~[ ... ]'");
            skip_block(cursor, "}]");
            None
        }
        Some('"') if !STRINGS => { absent(p, position, "strings"); skip_text(cursor, p); None }
        Some('"') if cursor.peek(1) == Some('"') && cursor.peek(2) == Some('"') => {
            if LONG_TEXTS { parse_triple_quoted(cursor, p).map(|text| string_node(text, position)) }
            else { absent(p, position, "texts of several lines"); skip_text(cursor, p); None }
        }
        Some('"') => {
            parse_quoted(cursor, p, false).map(|text| string_node(text, position))
        }
        Some('$') if cursor.peek(1) == Some('"') => {
            if TEMPLATES { parse_template(cursor, position, p) } else {
                absent(p, position, "templates: '$\"...\"'");
                cursor.skip(1);
                if cursor.peek(1) == Some('"') && cursor.peek(2) == Some('"') { skip_text(cursor, p); } else { skip_block(cursor, "}]"); }
                None
            }
        }
        Some('!') if !EXPRESSIONS && matches!(cursor.peek(1), Some('{') | Some('"')) => {
            absent(p, position, "expressions: '!{ ... }'");
            skip_block(cursor, "}]");
            None
        }
        Some('!') if EXPRESSIONS && cursor.peek(1) == Some('{') => parse_derived(cursor, position, p),
        Some('!') if EXPRESSIONS && cursor.peek(1) == Some('"') => {
            //  '!"..."', the expression's former spelling: refused, naming the
            //  one it has now (ruled 2026-12-21).
            let text  = cursor.text();
            let mut k = cursor.i_col + 2;
            while k < text.len() && text[k] != '"' {
                if text[k] == '{' {
                    match reference_end(text, k) { Some(close) => k = close, None => { k = text.len(); break; } }
                }
                k += 1;
            }
            p.fault(EParseFault::Syntax, position, said!("an expression is written '!{{ ... }}', not '!\"...\"'"));
            cursor.i_col = if k < text.len() { k + 1 } else { text.len() };
            None
        }
        Some('$') if cursor.peek(1) == Some('{') => {
            p.fault(EParseFault::Refused, position,
                    said!("substitutions '${{...}}' do not exist here: a specification refers to nothing outside its file"));
            cursor.skip_entry("}]");
            None
        }
        _ => parse_bare(cursor, position, p, in_list_f),
    })
}

/// RETURN: nothing; the value here is read, 'p.done' -- None where nothing
///         usable stands here (fault recorded). It is the member at 'path'.
fn parse_value(cursor: &mut Cursor, p: &mut Parse, in_list_f: bool, scope: Scope, path: usize) {
    p.scope = scope.clone();
    match value_begin(cursor, p, in_list_f) {
        ValueStep::Read(node)       => p.done = node,
        ValueStep::Object           => {
            let o = p.object(cursor.position());
            parse_body(cursor, p, o, Some('}'), &scope, path, (Some(o), path), None);
        }
        ValueStep::List(position)   => parse_list(cursor, p, position, Vec::new(), scope, path),
        ValueStep::Joined(position) => if JOINS { parse_joined(cursor, p, position, Vec::new(), scope, path, false) },
    }
}

/// RETURN: None, an item stands here; Some(true), the list ends, its ']'
///         stepped over; Some(false), it ends without one (fault recorded).
///         'foreign_said_f' is true where a foreign character was stepped over.
fn list_end(cursor: &mut Cursor, p: &mut Parse, foreign_said_f: &mut bool) -> Option<bool> {
    loop {
        skip_blank(cursor);
        if step_foreign(cursor, p) { *foreign_said_f = true; continue; }
        match cursor.peek(0) {
            None      => { syntax(p, cursor.position(), said!("unterminated list: ']' missing")); return Some(false); }
            Some(']') => { cursor.skip(1); return Some(true); }
            Some(',') => cursor.skip(1),
            Some('}') => {
                //  A BRACE CLOSES THE OBJECT AROUND THE LIST: said once, the
                //  brace left to its owner.
                syntax(p, cursor.position(), said!("unterminated list: ']' missing before '}}'"));
                return Some(false);
            }
            _ => return None,
        }
    }
}

/// RETURN: bool, what follows an item on its line may; false, not: one fault,
///         the junk stepped over to the next ',', closer or line end (python
///         hwucon, 2026-12-20).
fn item_end_f(cursor: &mut Cursor, p: &mut Parse) -> bool {
    if cursor.at_end() { return true; }
    if step_foreign(cursor, p) {
        if !matches!(rest_of_line_free(cursor, Some(']')), None | Some('}')) { cursor.skip_unquoted(); }
        return false;
    }
    match rest_of_line_free(cursor, Some(']')) {
        None | Some('}') => true,
        Some(found) => {
            separator_fault(cursor, p, "an item", found);
            cursor.i_col = blank_end(cursor.text(), cursor.i_col);
            cursor.skip_unquoted();
            false
        }
    }
}

/// RETURN: nothing; the list's items from here on are read behind 'item_list';
///         the list is 'p.done'.
fn parse_list(cursor: &mut Cursor, p: &mut Parse, position: Position, mut item_list: Vec<INode>, scope: Scope, path: usize) {
    if list_end(cursor, p, &mut false).is_some() { p.done = Some(INode::List(Rc::new(item_list), in_tree(position))); return; }
    let before = cursor.place();
    let member = p.child(path, Member::Item(item_list.len()));
    let scope_in = scope.clone();
    after(p, move |cursor, p| parse_value(cursor, p, true, scope_in, member), move |cursor, p| {
        match p.done.take() {
            Some(item) => { put(&mut item_list, item); item_end_f(cursor, p); }
            //  NO VALUE READ AND NOTHING CONSUMED: step over the character.
            None if cursor.place() == before => cursor.skip(1),
            None => {}
        }
        parse_list(cursor, p, position, item_list, scope, path);
    });
}

/// RETURN: nothing; the LIST RELATION '~[ ... ]' is read from here on (ruled
///         2026-12-21): its items in the order written, every '{name}' replaced
///         by the items of the LIST the key 'name' holds above. 'p.done' is
///         the list; None, it is faulty (faults recorded). It joins, and
///         nothing else.
fn parse_joined(cursor: &mut Cursor, p: &mut Parse, position: Position, mut item_list: Vec<INode>, scope: Scope, path: usize,
                mut faulty_f: bool) {
    loop {
        if let Some(closed_f) = list_end(cursor, p, &mut faulty_f) {
            p.done = if faulty_f || !closed_f { None } else { Some(INode::List(Rc::new(item_list), in_tree(position))) };
            return;
        }
        if cursor.peek(0) != Some('{') { break; }
        let at   = cursor.position();
        let i_line = cursor.i_line;
        let (name, next) = name_at(cursor.text(), cursor.i_col, &|i| position_of(i_line, i), p);
        cursor.i_col = next;
        p.scope = scope.clone();
        match name {
            None => faulty_f = true,
            Some(name) => match lookup(&name, p) {
                Some(INode::List(further, _)) => { p.shared_f = true; if room(growth(&item_list, further.len()) + further.iter().map(|item| item.text_n() + BLOCK).sum::<usize>()) { item_list.extend(further.iter().cloned()); } }
                None => { let m = not_found(&name, p); syntax(p, at, m); faulty_f = true; }
                Some(node) => {
                    syntax(p, at, said!("'{{{}}}' holds {}; a list relation joins lists only", name.shown, kind_text(&node)));
                    faulty_f = true;
                }
            },
        }
        if !item_end_f(cursor, p) { faulty_f = true; }
    }
    let before = cursor.place();
    let member = p.child(path, Member::Item(item_list.len()));
    let scope_in = scope.clone();
    after(p, move |cursor, p| parse_value(cursor, p, true, scope_in, member), move |cursor, p| {
        match p.done.take() {
            Some(item) => { put(&mut item_list, item); if !item_end_f(cursor, p) { faulty_f = true; } }
            None       => { faulty_f = true; if cursor.place() == before { cursor.skip(1); } }
        }
        parse_joined(cursor, p, position, item_list, scope, path, faulty_f);
    });
}

/// RETURN: Some(text) between three double quotes and the next three, over
///         as many lines as it takes, AS WRITTEN (no escape resolved), laid
///         out by 'cleandoc'; None where no closing three quotes stand before
///         the text's end (fault recorded).
fn parse_triple_quoted(cursor: &mut Cursor, p: &mut Parse) -> Option<String> {
    let begin = cursor.position();
    cursor.skip(3);
    let mut whole = String::new();
    while !cursor.at_end() {
        let text = cursor.text();
        let from = cursor.i_col.min(text.len());
        if let Some(end) = triple_index(text, from) {
            for c in &text[from..end] { add(&mut whole, *c); }
            cursor.i_col = end + 3;
            return Some(cleandoc(&whole));
        }
        for c in &text[from..] { add(&mut whole, *c); }
        add(&mut whole, '\n');
        cursor.skip_line();
    }
    p.fault(EParseFault::Syntax, begin,
            said!("unterminated triple-quoted string: closing '\"\"\"' missing"));
    None
}

/// RETURN: Some(content) of the string at the cursor, escapes resolved
///         ('\n', '\t', '\"', '\\'; any other escaped character stands for
///         itself); None where it is unterminated at its line's end (fault
///         recorded).
fn parse_quoted(cursor: &mut Cursor, p: &mut Parse, reference_f: bool) -> Option<String> {
    //  With 'reference_f' (a template) what stands between '{' and its '}' is
    //  taken AS WRITTEN: there a double quote opens a key and ends no string.
    let begin = cursor.position();
    let (piece, end) = quoted(cursor, p, begin, reference_f);
    cursor.i_col = end;
    piece
}

/// RETURN: (as 'parse_quoted', the index behind the string); the cursor stays.
fn quoted(cursor: &Cursor, p: &mut Parse, begin: Position, reference_f: bool) -> (Option<String>, usize) {
    let text  = cursor.text();
    let mut i = cursor.i_col + 1;                           // past the opening quote
    let mut piece    = String::new();
    let mut faulty_f = false;
    loop {
        if i >= text.len() {
            p.fault(EParseFault::Syntax, begin, said!("unterminated string"));
            return (None, i);
        }
        match text[i] {
            '"' => return (if faulty_f { None } else { Some(piece) }, i + 1),
            '\\' => {
                match text.get(i + 1) {
                    Some('n')  => add(&mut piece, '\n'),
                    Some('t')  => add(&mut piece, '\t'),
                    Some('"')  => add(&mut piece, '"'),
                    Some('\\') => add(&mut piece, '\\'),
                    Some(c)    => {
                        //  NO ESCAPE: '\q', '\u00e9', 'C:\data' (intend/61 #1).
                        p.fault(EParseFault::Syntax, cursor.at(i), said!("'\\{}' is no escape; a backslash is written '\\\\'", c));
                        faulty_f = true;
                    }
                    None       => {}                          // at the line's end: unterminated
                }
                i += 2;
            }
            '{' if reference_f && text.get(i + 1) != Some(&'{') => {
                match reference_end(text, i) {
                    None => {
                        p.fault(EParseFault::Syntax, cursor.at(i), said!("'{{' opens no name: '}}' missing; a brace is written '{{{{'"));
                        return (None, text.len());
                    }
                    Some(end) => { for c in &text[i..=end] { add(&mut piece, *c); } i = end + 1; }
                }
            }
            '{' if reference_f => { add_str(&mut piece, "{{"); i += 2; }
            c => { add(&mut piece, c); i += 1; }
        }
    }
}

/// RETURN: Some(ScalarNode) of the bare token here -- a boolean, a number,
///         a spelling of nothing, or null for an empty value; None where
///         the token is none of those (fault recorded): a string value is
///         written in double quotes.
fn parse_bare(cursor: &mut Cursor, position: Position, p: &mut Parse, _in_list_f: bool) -> Option<INode> {
    let mut raw = cursor.token_at(cursor.i_col);
    //  A SIGN STANDING APART from its digits: '- 0.12'.
    if SIGN_SET.contains(&raw.as_str()) {
        let start = blank_end(cursor.text(), cursor.i_col + 1);
        let after = cursor.token_at(start);
        //  The two must make ONE number: '- -1.5e3' does not (python hwucon).
        if !after.is_empty() && number(&after).is_some() {
            let both = if room(raw.len() + after.len()) { [&raw[..], &after].concat() } else { String::new() };
            if let Some(value) = number(&both) {
                cursor.i_col = start + after.chars().count();
                return match value {
                    Ok(value)    => Some(INode::Scalar(ScalarNode { value, position: in_tree(position) })),
                    Err(why)     => { let (kind, message) = why.fault(&both); p.fault(kind, position, message); None }
                };
            }
        }
    }
    if raw.as_bytes().starts_with(b"${") {
        p.fault(EParseFault::Refused, cursor.position(), said!("substitutions '${{...}}' do not exist here"));
        cursor.skip_entry("}]");
        return None;
    }
    if let Some(i) = raw.as_bytes().windows(2).position(|two| two == b"//") { raw.truncate(i); }
    let begin = cursor.i_col;
    cursor.skip(raw.chars().count());
    if raw.is_empty() {
        // NO VALUE STANDS HERE, in a list or behind a key: an empty value is
        // no 'null' (python hwucon, 2026-12-20).
        let found: String = cursor.peek(0).map(|c| c.to_string()).unwrap_or_default();
        p.fault(EParseFault::Syntax, position, said!("expected a value, found {}", what_it_is(&found)));
        cursor.skip_unquoted();
        return None;
    }
    if let Some((_, remedy)) = RETIRED_DB.iter().find(|(word, _)| *word == raw) {
        p.fault(EParseFault::Syntax, position, said!("'{}' is no value here: write {}", raw, remedy));
        cursor.skip_unquoted();
        return None;
    }
    match interpret(&raw) {
        Some(Ok(value))    => Some(INode::Scalar(ScalarNode { value, position: in_tree(position) })),
        Some(Err(why))     => { let (kind, message) = why.fault(&raw); p.fault(kind, position, message); cursor.skip_unquoted(); None }
        None => {
            // WHAT HOCON READS AS ONE UNQUOTED STRING is one fault, named whole.
            cursor.skip_unquoted();
            if let Some(k) = foreign_index(cursor.text(), begin, cursor.i_col) { say_foreign(cursor, p, k); return None; }
            p.fault(EParseFault::Syntax, position, said!("a string is written in double quotes: \"{}\"",
                    string(&cursor.text()[begin..cursor.i_col]).trim_end_matches(|c| c == ' ' || c == '\t')));
            None
        }
    }
}

/// RETURN: Some(Ok(Value)), what the bare text says -- Null for
///         'null', a Bool, an Int or a Float; Some(Err(fault
///         message)), a number no value holds; None where it is no bare
///         token at all (an unquoted string, which this language lacks).
fn interpret(raw: &str) -> Option<Result<Value, ENoValue>> {
    if NULL_SET.contains(&raw) { return Some(Ok(Value::Null)); }
    match raw {
        "true"  => Some(Ok(Value::Bool(true))),
        "false" => Some(Ok(Value::Bool(false))),
        _              => number(raw),
    }
}

/// Why a number is none that this reader's values hold.
#[allow(dead_code)]                                   // what is built in decides which are met
enum ENoValue { Integer, Bits, Float, WithoutFloats, WithoutRoman }

impl ENoValue {
    /// RETURN: (EParseFault, String), the fault of the number 'raw'.
    fn fault(&self, raw: &str) -> (EParseFault, String) {
        match self {
            ENoValue::Integer       => (EParseFault::Syntax, said!("'{}' lies beyond the {}-bit signed integers ({} .. {})", raw, Int::BITS, Int::MIN, Int::MAX)),
            ENoValue::Bits          => (EParseFault::Syntax, said!("'{}' has more than 64 bits", raw)),
            ENoValue::Float         => (EParseFault::Syntax, said!("'{}' lies beyond the range of {}", raw,
                                                                   if cfg!(hwucon_float_bits = "32") { "a 32-bit float" } else { "a float" })),
            ENoValue::WithoutFloats => (EParseFault::Refused, said!("'{}' is a float: this reader is built without floats", raw)),
            ENoValue::WithoutRoman  => (EParseFault::Refused, said!("'{}' is a roman numeral: this reader is built without them", raw)),
        }
    }
}

/// RETURN: Some(Ok(Value::Int | Value::Float)), the number the text spells,
///         in whatever radix ('0x', '0b', '0o', '0r' roman, decimal); '_' is
///         a visual helper and enters no value. Some(Err(why)), a number no
///         value of this reader holds: an integer beyond 'Int', a pattern of
///         more than 64 bits, a float beyond 'Float' (intend/61, H-103); one
///         that the reader is built without. None where it spells none.
fn number(raw: &str) -> Option<Result<Value, ENoValue>> {
    let (body, minus_f) = match raw.as_bytes().first() {
        Some(b'+') => (&raw[1..], false),
        Some(b'-') => (&raw[1..], true),
        _          => (raw, false),
    };
    let radix = match body.as_bytes().get(..2) {
        Some(b"0r" | b"0R") if !ROMAN => return Some(Err(ENoValue::WithoutRoman)),
        Some(b"0r" | b"0R")           => return roman(&body[2..]).map(|v| signed(v, minus_f)),
        Some(b"0x" | b"0X") => 16,
        Some(b"0b" | b"0B") => 2,
        Some(b"0o" | b"0O") => 8,
        _                   => 10,
    };
    if radix != 10 {
        let digit = &body[2..];
        if !digits_f(digit, radix) { return None; }
        if Int::BITS < 64 {
            //  FEWER BITS HOLD FEWER PATTERNS, never another value: 0xFFFF_FFFF
            //  is 4294967295 in every reader (README H-103).
            return Some(signed(magnitude(digit, radix, INT_MAX + 2), minus_f));
        }
        //  A 64-BIT PATTERN, two's complement: 0xFFFF_FFFF_FFFF_FFFF is -1.
        let pattern = magnitude(digit, radix, PATTERN_END);
        if pattern == PATTERN_END { return Some(Err(ENoValue::Bits)); }
        return Some(signed(if pattern > INT_MAX { pattern - PATTERN_END } else { pattern }, minus_f));
    }
    if !decimal_f(raw) { return None; }
    if raw.contains(['.', 'e', 'E']) { return Some(float(raw)); }
    Some(signed(magnitude(body, 10, INT_MAX + 2), minus_f))
}

/// One beyond the greatest pattern of 64 bits; asked for by a 64-bit reader alone.
const PATTERN_END: Wide = if Int::BITS < 64 { 0 } else { (INT_MAX + 1) * 2 };

/// RETURN: Ok(Value::Float), the float 'raw' spells; Err, it lies beyond, or the
///         reader is built without them.
#[cfg(not(hwucon_without_floats))]
fn float(raw: &str) -> Result<Value, ENoValue> {
    if !room(raw.len()) { return Ok(Value::Null); }
    let mut plain = String::with_capacity(raw.len());
    plain.extend(raw.chars().filter(|c| *c != '_'));
    let value = plain.parse::<Float>().unwrap_or(Float::NAN);
    if value.is_infinite() { Err(ENoValue::Float) } else { Ok(Value::Float(value)) }
}
#[cfg(hwucon_without_floats)]
fn float(_: &str) -> Result<Value, ENoValue> { Err(ENoValue::WithoutFloats) }

/// RETURN: Wide, what the digits of 'text' spell in that 'radix', each '_' passed
///         over; 'limit', where it is that or more. 'limit' times 'radix' is a 'Wide'.
fn magnitude(text: &str, radix: u32, limit: Wide) -> Wide {
    let mut value: Wide = 0;
    for d in text.chars().filter_map(|c| c.to_digit(radix)) {
        value = value * radix as Wide + d as Wide;
        if value >= limit { return limit; }
    }
    value
}

/// RETURN: Ok(Value::Int), 'value' -- or '-value' -- where an 'Int' holds it; Err else.
fn signed(value: Wide, minus_f: bool) -> Result<Value, ENoValue> {
    let value = if minus_f { -value } else { value };
    if value < INT_MIN || value > INT_MAX { Err(ENoValue::Integer) } else { Ok(Value::Int(value as Int)) }
}

const OPERATOR_SET:  &str = "+-*/!%&|^~<>=";
const DELIMITER_SET: &str = ",:;[]{}()";

/// RETURN: bool, 'text' is not empty and every character is in 'set'.
fn all_in(text: &str, set: &str) -> bool { !text.is_empty() && text.chars().all(|c| among(c, set)) }

/// RETURN: nothing. A FORM THAT THIS READER IS BUILT WITHOUT IS REFUSED where it
///         stands, and stepped over whole by the caller: never read as
///         something else, never passed over in silence (README H-103).
fn absent(p: &mut Parse, position: Position, form: &str) {
    p.fault(EParseFault::Refused, position, said!("this reader is built without {}", form));
}

const ABSENT_SECTION: &str = "variants: '@<NAMESPACE>.<VARIANT> { ... }'";

/// RETURN: nothing; the text at the cursor, in double quotes or in three, is
///         stepped over -- to the text's end, where three never close.
fn skip_text(cursor: &mut Cursor, p: &mut Parse) {
    if cursor.peek(1) != Some('"') || cursor.peek(2) != Some('"') {
        parse_quoted(cursor, p, false);
        return;
    }
    cursor.skip(3);
    while !cursor.at_end() {
        match triple_index(cursor.text(), cursor.i_col) {
            Some(end) => { cursor.i_col = end + 3; return; }
            None      => cursor.skip_line(),
        }
    }
}

/// RETURN: Some(usize), the index of the first three double quotes at or after
///         'i'; None, none stand there.
fn triple_index(text: &[char], i: usize) -> Option<usize> {
    (i.min(text.len())..text.len().saturating_sub(2)).find(|&i| text[i] == '"' && text[i + 1] == '"' && text[i + 2] == '"')
}

/// RETURN: INode, the string 'text', read at 'position'.
#[cfg(not(hwucon_without_strings))]
fn string_node(text: String, position: Position) -> INode { INode::Scalar(ScalarNode { value: Value::Str(text), position: in_tree(position) }) }
#[cfg(hwucon_without_strings)]
fn string_node(_: String, _: Position) -> INode { unreachable!() }

/// RETURN: Some(&str), the text a string node holds; None, it is none.
#[cfg(not(hwucon_without_strings))]
fn string_of(node: &INode) -> Option<&str> { match node { INode::Scalar(ScalarNode { value: Value::Str(s), .. }) => Some(s), _ => None } }
#[cfg(hwucon_without_strings)]
fn string_of(_: &INode) -> Option<&str> { None }

/// RETURN: String, 'text' named as what it is where a key was expected.
fn what_it_is(text: &str) -> String {
    if !FAULT_TEXTS                   { return String::new(); }
    if text == "$"                    { return said!("the template sign '$'"); }
    if all_in(text, OPERATOR_SET)     { return said!("the operator '{}'", text); }
    if all_in(text, DELIMITER_SET)    { return said!("the delimiter '{}'", text); }
    said!("'{}'", text)
}

// ------------------------------------------- '$"..."' and '!{ ... }' (intend/61)

/// What stands between the braces of a reference: 'shown' as written, 'path'
/// the keys it names, outermost first.
struct Name { shown: String, path: Vec<String> }

impl Name {
    /// RETURN: String, the key the name stands for, as a fault says it.
    fn key(&self) -> String { joined(&self.path, ".") }
}

/// RETURN: Some(INode), the value of the key the name stands for, stated
///         ABOVE this place, looked up from the innermost object outwards --
///         THE FIRST NAME decides where the path begins; None where none.
fn lookup(name: &Name, p: &Parse) -> Option<INode> {
    let mut at = &p.scope;
    while let Some(link) = at {
        at = &link.outer;
        let o = match &link.seen {
            Seen::Object(o) | Seen::Handed(o) => *o,
            //  In a section's entry '{key}' of its own key: the GENERAL value.
            Seen::General(key, general) => if name.path.len() == 1 && name.path[0] == *key { return general.as_ref().map(INode::copied); } else { continue },
        };
        let mut node = match p.member(o, &name.path[0]) { Some(node) => node, None => continue };
        for further in &name.path[1..] {
            node = match node { INode::Object(inner) => p.member(inner, further)?, _ => return None };
        }
        return Some(node);
    }
    None
}

/// RETURN: String, the fault for the name 'name' that no key answers, naming the
///         symbol tables handed in where the parse has any.
fn not_found(name: &Name, p: &Parse) -> String {
    if !FAULT_TEXTS { return String::new(); }
    let mut handed_f = false;
    let mut at = &p.scope;
    while let Some(link) = at { handed_f = handed_f || matches!(link.seen, Seen::Handed(_)); at = &link.outer; }
    said!("'{{{}}}': no key '{}' stands above, in this file{}", name.shown, name.key(),
            if handed_f { ", nor in the symbol tables handed in" } else { "" })
}

/// RETURN: &str, what a node holds, as a fault names it.
fn kind_text(node: &INode) -> &'static str {
    match node {
        INode::Object(_)  => "an object",
        INode::List(_, _) => "a list",
        INode::Scalar(s)  => match s.value {
            Value::Null => "nothing", Value::Bool(_) => "a boolean", Value::Int(_) => "an integer",
            #[cfg(not(hwucon_without_floats))]
            Value::Float(_) => "a float",
            #[cfg(not(hwucon_without_strings))]
            Value::Str(_) => "a string",
        },
    }
}

/// RETURN: Some(usize), the index of the '}' that closes the '{' at 'i';
///         inside the braces a double quote opens a KEY in quotes, which
///         runs to its own closing quote. None, it never closes.
fn reference_end(text: &[char], i: usize) -> Option<usize> {
    let (mut k, n) = (i + 1, text.len());
    if k < n && text[k] == '"' {
        k += 1;
        while k < n && text[k] != '"' { k += if text[k] == '\\' { 2 } else { 1 }; }
        if k >= n { return None; }
        k += 1;
    }
    while k < n && text[k] != '}' {
        if text[k] == '"' { return None; }
        k += 1;
    }
    if k < n { Some(k) } else { None }
}

/// RETURN: Some(String), 'text' with a string's escapes resolved; None, it
///         holds a backslash that is no escape, or a double quote.
fn unescaped(text: &[char]) -> Option<String> {
    let mut out = String::new();
    let mut k = 0;
    while k < text.len() {
        match text[k] {
            '"'  => return None,
            '\\' => {
                add(&mut out, match text.get(k + 1) { Some('n') => '\n', Some('t') => '\t', Some('"') => '"', Some('\\') => '\\', _ => return None });
                k += 2;
            }
            c => { add(&mut out, c); k += 1; }
        }
    }
    Some(out)
}

/// RETURN: (Some(Name) | None, next) -- the key named between '{' at 'i' and
///         its '}' (None: none stands there, fault recorded) and the index
///         behind the '}', the text's end where it never closes. A NAME IS A
///         KEY, WRITTEN AS A KEY IS WRITTEN (intend/61, ruled 2026-12-19).
fn name_at(text: &[char], i: usize, place_of: &dyn Fn(usize) -> Position, p: &mut Parse) -> (Option<Name>, usize) {
    let end = match reference_end(text, i) {
        Some(end) => end,
        None => {
            p.fault(EParseFault::Syntax, place_of(i), said!("'{{' opens no name: '}}' missing; a brace is written '{{{{'"));
            return (None, text.len());
        }
    };
    if let Some(k) = foreign_index(text, i + 1, end) {
        syntax(p, place_of(k), foreign_text(text[k]));
        return (None, end + 1);
    }
    let shown_chars = &text[i + 1..end];
    let shown: String = string(shown_chars);
    let mut path = None;
    if shown_chars.len() >= 2 && shown_chars[0] == '"' && shown_chars[shown_chars.len() - 1] == '"' {
        if let Some(key) = unescaped(&shown_chars[1..shown_chars.len() - 1]) {
            if !key.is_empty() { path = Some(vec![key]); }
        }
    } else if !shown.is_empty() && shown_chars[0] != ' ' && shown_chars[0] != '\t' && bare_key(shown_chars, 0) == shown
              && !all_in(&shown, OPERATOR_SET) && shown.split('.').all(|part| !part.is_empty()) {
        path = Some(parts(&shown));
    }
    match path {
        Some(path) => (Some(Name { shown, path }), end + 1),
        None => {
            p.fault(EParseFault::Syntax, place_of(i),
                    said!("'{{{}}}' names no key: between the braces stands a key and nothing else", shown));
            (None, end + 1)
        }
    }
}

/// RETURN: Some(Node), the string '$"..."' or '$"""..."""' spells, every
///         '{name}' replaced by the STRING the key 'name' holds above; None
///         where faulty (fault recorded). '{{' and '}}' are one brace.
fn parse_template(cursor: &mut Cursor, position: Position, p: &mut Parse) -> Option<INode> {
    let (begin_line, begin_col) = cursor.place();
    cursor.skip(1);
    let mut raw_f = false;
    let text = if cursor.peek(1) == Some('"') && cursor.peek(2) == Some('"') {
        if LONG_TEXTS { parse_triple_quoted(cursor, p) }
        else { absent(p, position, "texts of several lines"); skip_text(cursor, p); None }
    } else {
        let before = p.fault_list.len();
        let text = parse_quoted(cursor, p, true);
        raw_f = matches!(&text, Some(t) if p.fault_list.len() == before && cursor.i_line == begin_line
                                           && cursor.i_col - begin_col - 3 == t.chars().count());
        text
    }?;
    let place_of = move |i: usize| if raw_f {
        position_of(begin_line, begin_col + 2 + i)
    } else { position };
    let n = text.chars().count();
    if !room(n * core::mem::size_of::<char>()) { return None; }
    let mut chars: Vec<char> = Vec::with_capacity(n);
    chars.extend(text.chars());
    drop(text);
    let (mut out, mut faulty_f, mut i) = (String::new(), false, 0);
    while i < chars.len() {
        let c = chars[i];
        let twice = i + 1 < chars.len() && chars[i + 1] == c;
        if c == '{' && twice { add(&mut out, '{'); i += 2; continue; }
        if c == '}' && twice { add(&mut out, '}'); i += 2; continue; }
        if c == '}' {
            p.fault(EParseFault::Syntax, place_of(i), said!("a lone '}}': a brace is written '}}}}'"));
            faulty_f = true; i += 1; continue;
        }
        if c != '{' { add(&mut out, c); i += 1; continue; }
        let (name, next) = name_at(&chars, i, &place_of, p);
        match name {
            None => faulty_f = true,
            Some(name) => match lookup(&name, p) {
                None => {
                    let m = not_found(&name, p);
                    p.fault(EParseFault::Syntax, place_of(i), m);
                    faulty_f = true;
                }
                Some(node) => if let Some(text) = string_of(&node) { add_str(&mut out, text); } else {
                    p.fault(EParseFault::Syntax, place_of(i),
                            said!("'{{{}}}' holds {}; a template fills in strings only", name.shown, kind_text(&node)));
                    faulty_f = true;
                }
            },
        }
        i = next;
    }
    if faulty_f { None } else { Some(string_node(out, position)) }
}

/// RETURN: Some(Node), the INTEGER '!{ ... }' computes -- '+', '-', '*' and
///         parentheses over integer literals of any radix and '{name}' of
///         integer keys above, 64-bit signed at every step; None where
///         faulty (fault recorded). There is no division.
fn parse_derived(cursor: &mut Cursor, position: Position, p: &mut Parse) -> Option<INode> {
    //  THE BRACES BOUND IT (ruled 2026-12-21): it closes at the first '}' that
    //  closes no name, on this line or a later one; a line end inside is a
    //  blank.
    let mut i_line = cursor.i_line;
    let mut k      = cursor.i_col + 2;
    let mut joined: Vec<char> = Vec::new();
    let mut piece_list: Vec<(usize, usize, usize)> = Vec::new(); // (at, the line and column where it begins)
    loop {
        if i_line >= cursor.line_list.len() {
            p.fault(EParseFault::Syntax, position, said!("unterminated expression: '}}' missing"));
            cursor.goto((i_line, 0));
            return None;
        }
        cursor.goto((i_line, k));
        let text  = cursor.text();
        let start = k;
        let mut end = None;
        while k < text.len() {
            if text[k] == '}' { end = Some(k); break; }
            if text[k] == '{' {
                match reference_end(text, k) {
                    Some(close) => k = close,
                    None => {
                        p.fault(EParseFault::Syntax, cursor.at(k), said!("'{{' opens no name: '}}' missing"));
                        cursor.skip_line();
                        return None;
                    }
                }
            }
            k += 1;
        }
        put(&mut piece_list, (joined.len(), i_line, start));
        if !grown_by(&mut joined, text.len() + 1) { return None; }
        joined.extend_from_slice(&text[start..end.unwrap_or(text.len())]);
        if let Some(end) = end { cursor.i_col = end + 1; break; }
        put(&mut joined, '\n');
        i_line += 1; k = 0;
    }
    let place_of = move |i: usize| {
        let mut piece = piece_list[0];
        for q in piece_list.iter() { if q.0 <= i { piece = *q; } }
        position_of(piece.1, piece.2 + (i - piece.0))
    };
    let mut d = Derived { text: joined, i: 0, faulty_f: false };
    d.blank();
    if d.i >= d.text.len() { d.fault(d.i, "an expression is empty", &place_of, p); return None; }
    let value = d.expression(&place_of, p)?;
    d.blank();
    if d.i < d.text.len() { d.unexpected(&place_of, p); return None; }
    Some(INode::Scalar(ScalarNode { value: Value::Int(value as Int), position: in_tree(position) }))
}

/// The expression of '!{ ... }', read by recursive descent:
///     expression = term   { ("+" | "-") term }
///     term       = factor { "*" factor }
///     factor     = ("+" | "-") factor | "(" expression ")" | "{" name "}" | integer
struct Derived { text: Vec<char>, i: usize, faulty_f: bool }

type PlaceOf<'a> = dyn Fn(usize) -> Position + 'a;

impl Derived {
    /// RETURN: None; the expression's first fault recorded; where a foreign
    ///         character stands at 'at', that is the fault (H-83).
    fn fault(&mut self, at: usize, message: &str, place_of: &PlaceOf, p: &mut Parse) -> Option<Wide> {
        let message = match self.text.get(at) {
            Some(c) if foreign_f(*c) => foreign_text(*c),
            _                        => said!("{}", message),
        };
        if !self.faulty_f { p.fault(EParseFault::Syntax, place_of(at), message); }
        self.faulty_f = true;
        None
    }

    /// RETURN: None; the character here has no place.
    fn unexpected(&mut self, place_of: &PlaceOf, p: &mut Parse) -> Option<Wide> {
        match self.text.get(self.i) {
            None      => self.fault(self.i, "the expression ends too early", place_of, p),
            Some('/') => self.fault(self.i, "'/' does not exist here: there is no division", place_of, p),
            Some(c)   => { let m = said!("'{}' has no place in an expression", c); self.fault(self.i, &m, place_of, p) }
        }
    }

    fn blank(&mut self) { while self.i < self.text.len() && (self.text[self.i] == ' ' || self.text[self.i] == '\t' || self.text[self.i] == '\n') { self.i += 1; } }

    /// RETURN: Some(value) where it lies in 64-bit signed; None else.
    fn checked(&mut self, at: usize, value: Wide, place_of: &PlaceOf, p: &mut Parse) -> Option<Wide> {
        if value >= INT_MIN && value <= INT_MAX { return Some(value); }
        let m = said!("the expression leaves the {}-bit signed integers ({} .. {})", Int::BITS, Int::MIN, Int::MAX);
        self.fault(at, &m, place_of, p)
    }

    /// THE EXPRESSION KEEPS ITS OWN STACK (python hwucon, ruled
    /// 2026-12-20): one frame per rule the descent would call -- a sum, a
    /// product, a sign, a bracket -- on the heap, so that brackets nest as
    /// deep as memory allows. The order of the steps, and so the fault said
    /// first, is the descent's.
    fn expression(&mut self, place_of: &PlaceOf, p: &mut Parse) -> Option<Wide> {
        enum Rule { Sum, Product, Sign(char, usize), Bracket }
        struct Frame { rule: Rule, phase: u8, op: char, at: usize, value: Wide }
        let fresh = |rule| Frame { rule, phase: 0, op: ' ', at: 0, value: 0 };
        let mut stack = vec![fresh(Rule::Sum)];
        let mut v: Wide = 0;                    // what the frame that ended computed
        loop {
            if full_f() { return None; }
            let Some(f) = stack.last_mut() else { return Some(v) };
            let factor_f = match f.rule {
                Rule::Sum | Rule::Product => {
                    let product_f = matches!(f.rule, Rule::Product);
                    if f.phase == 0 {
                        f.phase = 1;
                        if !product_f { put(&mut stack, fresh(Rule::Product)); continue; }
                        true
                    } else {
                        if f.phase == 1 { f.value = v; }
                        else {
                            let r = if product_f { f.value * v } else if f.op == '+' { f.value + v } else { f.value - v };
                            let at = f.at;
                            f.value = self.checked(at, r, place_of, p)?;
                        }
                        self.blank();
                        let next = self.text.get(self.i).copied();
                        let goes_on = if product_f { next == Some('*') } else { next == Some('+') || next == Some('-') };
                        if !goes_on { v = f.value; stack.pop(); continue; }
                        f.at = self.i; f.op = next.unwrap(); self.i += 1; f.phase = 2;
                        if !product_f { put(&mut stack, fresh(Rule::Product)); continue; }
                        true
                    }
                }
                Rule::Sign(c, at) => {
                    stack.pop();
                    if c == '-' { v = self.checked(at, -v, place_of, p)?; }
                    false
                }
                Rule::Bracket => {
                    stack.pop();
                    self.blank();
                    if self.text.get(self.i) != Some(&')') { return self.fault(self.i, "'(' is not closed: ')' missing", place_of, p); }
                    self.i += 1;
                    false
                }
            };
            if !factor_f { continue; }
            //  A FACTOR: '+' or '-' and a factor, '(' a sum ')', or a leaf.
            loop {
                self.blank();
                let at = self.i;
                let c = match self.text.get(at) { Some(c) => *c, None => return self.unexpected(place_of, p) };
                if c == '+' || c == '-' { self.i += 1; put(&mut stack, fresh(Rule::Sign(c, at))); continue; }
                if c == '(' { self.i += 1; put(&mut stack, fresh(Rule::Bracket)); put(&mut stack, fresh(Rule::Sum)); break; }
                v = self.leaf(c, at, place_of, p)?;
                break;
            }
        }
    }

    /// RETURN: Some(value), the factor at 'at' that is no sign and no '(' --
    ///         a '{name}' or an integer literal; None, faulty (recorded).
    fn leaf(&mut self, c: char, at: usize, place_of: &PlaceOf, p: &mut Parse) -> Option<Wide> {
        if c == '{' {
            let (name, next) = name_at(&self.text, at, place_of, p);
            self.i = next;
            let name = match name { Some(name) => name, None => { self.faulty_f = true; return None; } };
            return match lookup(&name, p) {
                None => { let m = not_found(&name, p); self.fault(at, &m, place_of, p) }
                Some(INode::Scalar(ScalarNode { value: Value::Int(n), .. })) => Some(n as Wide),
                Some(node) => {
                    let m = said!("'{{{}}}' holds {}; an expression computes with integers only", name.shown, kind_text(&node));
                    self.fault(at, &m, place_of, p)
                }
            };
        }
        let mut end = at;
        while end < self.text.len() && (self.text[end].is_ascii_alphanumeric() || self.text[end] == '_' || self.text[end] == '.') { end += 1; }
        if end == at { return self.unexpected(place_of, p); }
        let raw: String = string(&self.text[at..end]);
        self.i = end;
        match number(&raw) {
            None                       => { let m = said!("'{}' is no integer", raw); self.fault(at, &m, place_of, p) }
            Some(Err(why)) => {
                let (kind, message) = why.fault(&raw);
                if !self.faulty_f { p.fault(kind, place_of(at), message); }
                self.faulty_f = true;
                None
            }
            Some(Ok(Value::Int(n)))    => Some(n as Wide),
            Some(Ok(_))                => { let m = said!("'{}' is a float; an expression computes with integers only", raw); self.fault(at, &m, place_of, p) }
        }
        }
}

/// RETURN: usize, the end of the digits '[0-9](_?[0-9])*' that begin at
///         'i' of 'c'; 'i' where none begins there.
fn digits_end(c: &[char], i: usize) -> usize {
    if i >= c.len() || !c[i].is_ascii_digit() { return i; }
    let mut k = i + 1;
    loop {
        if k < c.len() && c[k].is_ascii_digit() { k += 1; }
        else if k + 1 < c.len() && c[k] == '_' && c[k + 1].is_ascii_digit() { k += 2; }
        else { return k; }
    }
}

/// RETURN: bool, 'raw' is a decimal number whole:
///         [-+]? (D (\.D?)? | \.D) ([eE][-+]?D)?  with D = [0-9](_?[0-9])*
fn decimal_f(raw: &str) -> bool {
    if !room(raw.len() * core::mem::size_of::<char>()) { return false; }
    let c: Vec<char> = raw.chars().collect();
    let mut i = 0;
    if i < c.len() && (c[i] == '+' || c[i] == '-') { i += 1; }
    let k = digits_end(&c, i);
    if k > i {
        i = k;
        if i < c.len() && c[i] == '.' { i = digits_end(&c, i + 1); }
    } else if i < c.len() && c[i] == '.' {
        let k = digits_end(&c, i + 1);
        if k == i + 1 { return false; }
        i = k;
    } else {
        return false;
    }
    if i < c.len() && (c[i] == 'e' || c[i] == 'E') {
        let mut j = i + 1;
        if j < c.len() && (c[j] == '+' || c[j] == '-') { j += 1; }
        let k = digits_end(&c, j);
        if k > j { i = k; }
    }
    i == c.len()
}

/// RETURN: bool, 'text' is digits of that 'radix', each '_' between two of them.
fn digits_f(text: &str, radix: u32) -> bool {
    let mut last = '_';
    for c in text.chars() {
        if !(c.is_digit(radix) || (c == '_' && last != '_')) { return false; }
        last = c;
    }
    last != '_'
}

/// RETURN: Some(number) the roman numeral spells; None where the text is no
///         roman numeral of the strict form -- 'IIII' and 'VX' among them,
///         and the empty text.
/// A NUMBER HAS ONE SPELLING: the greatest sign that fits, again and again. A
/// text read so that is not the spelling of what was read is none.
fn roman(text: &str) -> Option<Wide> {
    const SIGN: [(&str, Wide); 13] = [("M", 1000), ("CM", 900), ("D", 500), ("CD", 400), ("C", 100), ("XC", 90), ("L", 50), ("XL", 40),
                                      ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1)];
    let (mut total, mut rest) = (0, text);
    for (sign, value) in SIGN { while let Some(behind) = rest.strip_prefix(sign) { total += value; rest = behind; } }
    if total == 0 || total > 3999 || !rest.is_empty() { return None; }
    let (mut left, mut rest) = (total, text);
    for (sign, value) in SIGN { while left >= value { left -= value; rest = rest.strip_prefix(sign)?; } }
    Some(total)
}

/// RETURN: usize, the index of the first character at or after 'i' that is
///         no blank (' ' or tab).
fn blank_end(text: &[char], mut i: usize) -> usize {
    while i < text.len() && (text[i] == ' ' || text[i] == '\t') { i += 1; }
    i
}

/// RETURN: nothing; blanks and a comment on the current line are skipped.
fn skip_space(cursor: &mut Cursor) {
    let text = cursor.text();
    let i = blank_end(text, cursor.i_col);
    let comment_f = i < text.len() && (text[i] == '#' || (text[i] == '/' && text.get(i + 1) == Some(&'/')));
    cursor.i_col = i;
    if comment_f { cursor.skip_line(); }
}

/// RETURN: nothing; blanks, line ends, commas and comments are skipped.
fn skip_blank(cursor: &mut Cursor) {
    while !cursor.at_end() {
        let text = cursor.text();
        let mut i = cursor.i_col;
        while i < text.len() && (text[i] == ' ' || text[i] == '\t' || text[i] == ',') { i += 1; }
        if i >= text.len() { cursor.skip_line(); continue; }
        let comment_f = text[i] == '#' || (text[i] == '/' && text.get(i + 1) == Some(&'/'));
        cursor.i_col = i;
        if comment_f { cursor.skip_line(); continue; }
        return;
    }
}

/// RETURN: String, 'text' laid out as Python 3.13's 'inspect.cleandoc': tabs
///         expanded (to 8), the blank indentation common to the lines after
///         the first removed, the first line's leading blanks removed, empty
///         lines at both ends dropped.
fn cleandoc(text: &str) -> String {
    //  The lines are looked at where they stand; a tab is written as blanks.
    let mut expanded = String::new();
    let mut column = 0;
    for c in text.chars() {
        match c {
            '\t' => { let n = 8 - column % 8; for _ in 0..n { add(&mut expanded, ' '); } column += n; }
            '\n' | '\r' => { add(&mut expanded, c); column = 0; }
            _ => { add(&mut expanded, c); column += 1; }
        }
    }
    let blank_n = |line: &str| line.bytes().take_while(|c| *c == b' ').count();
    let margin  = expanded.split('\n').skip(1).filter(|line| blank_n(line) < line.len()).map(blank_n).min().unwrap_or(0);
    let mut out = String::new();
    if !longer(&mut out, expanded.len()) { return out; }
    for (i, line) in expanded.split('\n').enumerate() {
        if i > 0 { out.push('\n'); }
        out.push_str(&line[if i == 0 { blank_n(line) } else { margin.min(blank_n(line)) }..]);
    }
    //  Empty lines at both ends are dropped.
    out.truncate(out.trim_end_matches('\n').len());
    let n = out.len() - out.trim_start_matches('\n').len();
    out.drain(..n);
    out
}
