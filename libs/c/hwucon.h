/* SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: PARSE HWUCON, THE SPECIFICATION LANGUAGE, INTO THE
 *          ANNOTATED TREE -- the port of 'python/hwucon.py': every key,
 *          every value and every block carries its file-relative position.
 *
 *     const char      text[] = "a: 1\nb: \"x\"\n";
 *     HwuconFaultList fault;
 *     HwuconNode*     document;
 *     HwuconFaultList_init(&fault);
 *     document = Hwucon_parse(text, strlen(text), "f.hocon", &fault, NULL);
 *     ... HwuconNode_get(document, "a")->node->value.i ...
 *     HwuconNode_free(document); HwuconFaultList_free(&fault);
 *
 * 'Hwucon_parse' READS A TEXT, 'Hwucon_parse_stream' AN OPEN FILE (README
 * H-67): the bytes of a text file as they stand -- UTF-8, with or without
 * its mark, or UTF-16 behind its mark; a line ends by LF, CR LF or CR.
 * Bytes that are no such text are one fault, and the document is empty
 * (H-84). NOTHING IS REFUSED BUT BY A FAULT: a reading that cannot be is a
 * fault of the kind HWUCON_READING, at no place.
 *
 * THE LANGUAGE, HWUCON ('hwut/hwucon/'), word for word Python's: nested
 * objects, lists, numbers in every radix (with '_' as a visual helper, and
 * roman '0rIV'), 'true'/'false', 'null', '#' and '//' comments, ':' before a
 * value (or a brace directly after a key), ',' or the line's end between two
 * entries. A bare key is HOCON's unquoted text and a dot in it a path; a key
 * in quotes is one key.
 * A STRING VALUE IS WRITTEN IN DOUBLE QUOTES; a text of several lines in
 * triple quotes, laid out as 'inspect.cleandoc' lays it out. 'include',
 * '${...}' and '+=' are refused by name. Every integer is 64-bit signed;
 * hexadecimal, binary and octal are 64-bit patterns (0xFFFF_FFFF_FFFF_FFFF is
 * -1). '$"..."' fills in the strings of keys above, '!{ ... }' computes an
 * integer from them (intend/61), '~[ ... ]' joins lists. '@OS.WINDOWS { }'
 * adapts its object where the text is read for that variant.
 *
 * The parser accumulates faults and recovers at the next line; it never
 * fails. The fault messages are Python's, character for character.
 * _____________________________________________________________________________
 */
#ifndef HWUT_HWUCON_H
#define HWUT_HWUCON_H

/* A READER TO MEASURE (README H-103). Whoever counts bytes leaves out what his
 * texts do not hold, or his program does not ask for. Each of these, defined
 * for 'hwucon.c' AND for every file that includes this one ('-D...'), takes
 * one thing away, and its memory:
 *
 *     HWUCON_WITHOUT_VARIANTS     'variants [ ... ]', '@OS.WINDOWS { ... }'
 *     HWUCON_WITHOUT_TABLES       folded tables, 'pins [ a, b ] { ... }'
 *     HWUCON_WITHOUT_STRINGS      "..." as a value, templates and long texts
 *                                 with it; a key may still carry quotes
 *     HWUCON_WITHOUT_TEMPLATES    '$"..."'
 *     HWUCON_WITHOUT_EXPRESSIONS  '!{ ... }'
 *     HWUCON_WITHOUT_JOINS        '~[ ... ]'
 *     HWUCON_WITHOUT_LONG_TEXTS   texts of several lines, """..."""
 *     HWUCON_WITHOUT_FLOATS       1.5 -- and 'strtod' of the C library
 *     HWUCON_WITHOUT_ROMAN        0rIV
 *     HWUCON_WITHOUT_UTF16        texts in UTF-16; UTF-8 is always read
 *     HWUCON_WITHOUT_POSITIONS    the places in the TREE; a fault keeps its own
 *     HWUCON_WITHOUT_FAULT_TEXTS  what a fault says; its kind and place stay
 *     HWUCON_WITHOUT_STREAM       'Hwucon_parse_stream', and with it <stdio.h>
 *     HWUCON_WITHOUT_REPR         'HwuconNode_value_repr'
 *
 *     HWUCON_INT_BITS=64          64, 32, 16 or 8: an integer, 'HwuconInt'
 *     HWUCON_FLOAT_BITS=64        64 or 32: a float, 'HwuconFloat'
 *
 * HWUCON_WITHOUT_ALL takes all of them; HWUCON_WITH_<...> beside it gives one
 * back. A FORM THAT IS NOT BUILT IN IS A FAULT where a text holds it, of the
 * kind HWUCON_REFUSED, and an integer beyond the bits is one, never cut:
 * WHAT IS READ, EVERY READER READS ALIKE -- a 32-bit float as near as it can.
 *
 * THE MEMORY. 'HWUCON_RESIZE' names a function of the program's in place of
 * 'realloc' and 'free': 'void* f(void* block, size_t size)', 'block' NULL for
 * new memory, 'size' 0 to give it back. 'HWUCON_OUT_OF_MEMORY()' is what is
 * done where it gives none: 'abort()', if the program says nothing else; it
 * must not return.
 *
 * NO HEAP (README H-105): 'HWUCON_STATIC_BYTES', say 4096, are set aside when
 * 'hwucon.c' is built, and neither 'realloc', 'free' nor 'abort' is called. The
 * functions below are the same, the trees and faults stand in those bytes till
 * they are given back. A TEXT THAT THEY DO NOT HOLD is one fault of the kind
 * HWUCON_READING, 'out of memory: 4096 bytes are set aside', and an empty
 * document. One thread at a time, and no interrupt.                        */
#ifdef HWUCON_WITHOUT_ALL
#   if ! defined(HWUCON_WITH_VARIANTS) && ! defined(HWUCON_WITHOUT_VARIANTS)
#       define HWUCON_WITHOUT_VARIANTS
#   endif
#   if ! defined(HWUCON_WITH_TABLES) && ! defined(HWUCON_WITHOUT_TABLES)
#       define HWUCON_WITHOUT_TABLES
#   endif
#   if defined(HWUCON_WITH_TEMPLATES) || defined(HWUCON_WITH_LONG_TEXTS)
#       define HWUCON_WITH_STRINGS                     /* both are strings  */
#   endif
#   if ! defined(HWUCON_WITH_STRINGS) && ! defined(HWUCON_WITHOUT_STRINGS)
#       define HWUCON_WITHOUT_STRINGS
#   endif
#   if ! defined(HWUCON_WITH_TEMPLATES) && ! defined(HWUCON_WITHOUT_TEMPLATES)
#       define HWUCON_WITHOUT_TEMPLATES
#   endif
#   if ! defined(HWUCON_WITH_EXPRESSIONS) && ! defined(HWUCON_WITHOUT_EXPRESSIONS)
#       define HWUCON_WITHOUT_EXPRESSIONS
#   endif
#   if ! defined(HWUCON_WITH_JOINS) && ! defined(HWUCON_WITHOUT_JOINS)
#       define HWUCON_WITHOUT_JOINS
#   endif
#   if ! defined(HWUCON_WITH_LONG_TEXTS) && ! defined(HWUCON_WITHOUT_LONG_TEXTS)
#       define HWUCON_WITHOUT_LONG_TEXTS
#   endif
#   if ! defined(HWUCON_WITH_FLOATS) && ! defined(HWUCON_WITHOUT_FLOATS)
#       define HWUCON_WITHOUT_FLOATS
#   endif
#   if ! defined(HWUCON_WITH_ROMAN) && ! defined(HWUCON_WITHOUT_ROMAN)
#       define HWUCON_WITHOUT_ROMAN
#   endif
#   if ! defined(HWUCON_WITH_UTF16) && ! defined(HWUCON_WITHOUT_UTF16)
#       define HWUCON_WITHOUT_UTF16
#   endif
#   if ! defined(HWUCON_WITH_POSITIONS) && ! defined(HWUCON_WITHOUT_POSITIONS)
#       define HWUCON_WITHOUT_POSITIONS
#   endif
#   if ! defined(HWUCON_WITH_FAULT_TEXTS) && ! defined(HWUCON_WITHOUT_FAULT_TEXTS)
#       define HWUCON_WITHOUT_FAULT_TEXTS
#   endif
#   if ! defined(HWUCON_WITH_STREAM) && ! defined(HWUCON_WITHOUT_STREAM)
#       define HWUCON_WITHOUT_STREAM
#   endif
#   if ! defined(HWUCON_WITH_REPR) && ! defined(HWUCON_WITHOUT_REPR)
#       define HWUCON_WITHOUT_REPR
#   endif
#endif

#ifdef HWUCON_WITHOUT_STRINGS
#   ifndef HWUCON_WITHOUT_TEMPLATES
#       define HWUCON_WITHOUT_TEMPLATES
#   endif
#   ifndef HWUCON_WITHOUT_LONG_TEXTS
#       define HWUCON_WITHOUT_LONG_TEXTS
#   endif
#endif

#ifndef HWUCON_INT_BITS
#   define HWUCON_INT_BITS 64
#endif
#if HWUCON_INT_BITS != 64 && HWUCON_INT_BITS != 32 && HWUCON_INT_BITS != 16 && HWUCON_INT_BITS != 8
#   error "HWUCON_INT_BITS is 64, 32, 16 or 8"
#endif
#ifdef HWUCON_WITHOUT_FLOATS
#   undef  HWUCON_FLOAT_BITS
#   define HWUCON_FLOAT_BITS 0
#elif ! defined(HWUCON_FLOAT_BITS)
#   define HWUCON_FLOAT_BITS 64
#elif HWUCON_FLOAT_BITS != 64 && HWUCON_FLOAT_BITS != 32
#   error "HWUCON_FLOAT_BITS is 64 or 32"
#endif

/* A PROGRAM AND A READER BUILT DIFFERENTLY DO NOT LINK: where the tree looks
 * otherwise, the function that makes it has another name.                  */
#if HWUCON_INT_BITS != 64 || HWUCON_FLOAT_BITS == 32 || defined(HWUCON_WITHOUT_STRINGS) \
    || defined(HWUCON_WITHOUT_POSITIONS) || defined(HWUCON_WITHOUT_VARIANTS)
#   ifdef HWUCON_WITHOUT_STRINGS
#       define HWUCON_TAG_S _no_strings
#   else
#       define HWUCON_TAG_S
#   endif
#   ifdef HWUCON_WITHOUT_POSITIONS
#       define HWUCON_TAG_P _no_positions
#   else
#       define HWUCON_TAG_P
#   endif
#   ifdef HWUCON_WITHOUT_VARIANTS
#       define HWUCON_TAG_V _no_variants
#   else
#       define HWUCON_TAG_V
#   endif
#   define HWUCON_NAMED_(NAME, I, F, S, P, V) NAME##_int##I##_float##F##S##P##V
#   define HWUCON_NAMED(NAME, I, F, S, P, V)  HWUCON_NAMED_(NAME, I, F, S, P, V)
#   define Hwucon_parse \
        HWUCON_NAMED(Hwucon_parse,        HWUCON_INT_BITS, HWUCON_FLOAT_BITS, HWUCON_TAG_S, HWUCON_TAG_P, HWUCON_TAG_V)
#   define Hwucon_parse_stream \
        HWUCON_NAMED(Hwucon_parse_stream, HWUCON_INT_BITS, HWUCON_FLOAT_BITS, HWUCON_TAG_S, HWUCON_TAG_P, HWUCON_TAG_V)
#endif

#include <stddef.h>
#include <stdint.h>
#ifndef HWUCON_WITHOUT_STREAM
#   include <stdio.h>
#endif

#if HWUCON_INT_BITS == 64
typedef long long HwuconInt;
#   define HWUCON_INT_MAX 9223372036854775807LL
#elif HWUCON_INT_BITS == 32
typedef int32_t   HwuconInt;
#   define HWUCON_INT_MAX INT32_MAX
#elif HWUCON_INT_BITS == 16
typedef int16_t   HwuconInt;
#   define HWUCON_INT_MAX INT16_MAX
#else
typedef int8_t    HwuconInt;
#   define HWUCON_INT_MAX INT8_MAX
#endif
#define HWUCON_INT_MIN (-HWUCON_INT_MAX - 1)
#if HWUCON_FLOAT_BITS == 32
typedef float     HwuconFloat;
#elif HWUCON_FLOAT_BITS == 64
typedef double    HwuconFloat;
#endif

typedef struct { int line; int column; } HwuconPosition;

/* HWUCON_READING: what the text was to be read for cannot be -- a variant
 * that is none; its fault stands at no place ('position.line' is 0).       */
typedef enum { HWUCON_SYNTAX, HWUCON_REFUSED, HWUCON_READING } HwuconFaultKind;

typedef struct {
    HwuconFaultKind kind;
    const char*    file;            /* as given to 'Hwucon_parse'           */
    HwuconPosition  position;
    char*          message;         /* "" HWUCON_WITHOUT_FAULT_TEXTS        */
} HwuconFault;

typedef struct { HwuconFault* fault; size_t n, capacity; } HwuconFaultList;

typedef enum { HWUCON_SCALAR, HWUCON_LIST, HWUCON_OBJECT } HwuconNodeKind;

/* A scalar's value; HWUCON_NOT_A_TOKEN only where Python's parser, too, binds
 * its '_NOT_A_TOKEN' marker into a node (a sign before a signed number).   */
typedef enum { HWUCON_NULL, HWUCON_BOOL, HWUCON_INT, HWUCON_FLOAT, HWUCON_STR, HWUCON_NOT_A_TOKEN } HwuconValueKind;

struct HwuconNode;
typedef struct {
    char*              key;
#ifndef HWUCON_WITHOUT_POSITIONS
    HwuconPosition     key_position;
#endif
    struct HwuconNode* node;
} HwuconEntry;

/* A NODE ENDS WITH WHAT ITS KIND HOLDS: a scalar with 'value', a list with its
 * items. Look at 'kind' first; what stands behind is not there, and nodes are
 * made by the functions below, never by 'malloc(sizeof(HwuconNode))'.      */
typedef struct HwuconNode {
    HwuconNodeKind  kind;
    HwuconValueKind value_kind;      /* of a scalar                        */
#ifndef HWUCON_WITHOUT_POSITIONS
    HwuconPosition  position;
#endif
    /* HWUCON_SCALAR */
    union {
        HwuconInt   i;
#if HWUCON_INT_BITS < 32
        signed char b;
#else
        int         b;
#endif
#ifndef HWUCON_WITHOUT_FLOATS
        HwuconFloat f;
#endif
#ifndef HWUCON_WITHOUT_STRINGS
        char*       s;
#endif
    } value;
    /* HWUCON_LIST */
    struct HwuconNode** item;   size_t item_n, item_capacity;
    /* HWUCON_OBJECT */
    HwuconEntry*       entry;  size_t entry_n, entry_capacity;
    struct HwuconNode*  given;   /* its 'given { }' block, no entry of it; NULL, none */
#ifndef HWUCON_WITHOUT_VARIANTS
    /* THE VARIANTS DECLARED, the document's and a symbol table's: paths
     * without '@' -- "OS", "OS.WINDOWS" -- in the order declared.          */
    char**             variant;  size_t variant_n;
#endif
} HwuconNode;

/* Names, sorted, each once.                                                */
typedef struct { char** name; size_t n; } HwuconNameList;

/* WHAT A TEXT IS READ FOR (README sections 5 and 16); all zero, nothing.
 * 'variant' names the variants the caller reads for, without '@', at most one
 * per namespace: { "OS.WINDOWS", "TRANSPORT.TCP" }. 'given' HANDS IN SYMBOL
 * TABLES, the first looked at first: 'Hwucon_givens' of another text, or
 * 'Hwucon_symbol_table' of plain values; they stay the caller's and are no
 * part of the tree. 'triggered', where not NULL, takes the variants whose
 * section applied, 'seen' every variant the text holds a section for.
 * 'fault_max' IS THE ROOM FOR FAULTS: 0, every fault is collected; N, the
 * reading stops at the N-th fault, and the document is empty.
 * 'allocator' is where the memory comes from: NULL, the C library's.       */
typedef struct {
    /* RETURN: memory of 'size' bytes holding what 'block' held ('block'
     *         NULL: new memory); NULL where 'size' is 0, 'block' given back.*/
    void* (*resize)(void* context, void* block, size_t size);
    void*   context;
} HwuconAllocator;

typedef struct {
#ifndef HWUCON_WITHOUT_VARIANTS
    const char* const*      variant;   size_t variant_n;
#endif
    const HwuconNode* const* given;     size_t given_n;
#ifndef HWUCON_WITHOUT_VARIANTS
    HwuconNameList*         triggered;
    HwuconNameList*         seen;
#endif
    size_t                  fault_max;
    const HwuconAllocator*  allocator;
} HwuconReading;

void        HwuconNameList_init(HwuconNameList* self);
void        HwuconNameList_free(HwuconNameList* self);

void        HwuconFaultList_init(HwuconFaultList* self);
void        HwuconFaultList_free(HwuconFaultList* self);
#ifndef HWUCON_WITHOUT_FAULT_TEXTS
char*       HwuconFault_to_string(const HwuconFault* self, char* buffer, size_t size);
char*       HwuconPosition_to_string(HwuconPosition self, char* buffer, size_t size);
#endif

HwuconNode*  Hwucon_parse(const char* text, size_t text_n, const char* file, HwuconFaultList* fault,
                         const HwuconReading* reading);
#ifndef HWUCON_WITHOUT_STREAM
HwuconNode*  Hwucon_parse_stream(FILE* stream, const char* file, HwuconFaultList* fault,
                                const HwuconReading* reading);
#endif
HwuconNode*  Hwucon_givens(const HwuconNode* document);
HwuconNode*  Hwucon_symbol_table(void);
#ifndef HWUCON_WITHOUT_STRINGS
void        Hwucon_symbol_str(HwuconNode* table, const char* key, const char* value);
#endif
void        Hwucon_symbol_int(HwuconNode* table, const char* key, HwuconInt value);
#ifndef HWUCON_WITHOUT_FLOATS
void        Hwucon_symbol_float(HwuconNode* table, const char* key, HwuconFloat value);
#endif
void        Hwucon_symbol_bool(HwuconNode* table, const char* key, int value);
void        HwuconNode_free(HwuconNode* self);
HwuconEntry* HwuconNode_get(HwuconNode* self, const char* key);
const char* HwuconNode_type_name(const HwuconNode* self);
#ifndef HWUCON_WITHOUT_REPR
char*       HwuconNode_value_repr(const HwuconNode* self, char* buffer, size_t size);
#endif


/* THE UNSIGNED READING of a 64-bit integer (intend/61 o-6): its two's
 * complement pattern, 0 .. 2^64-1; -1 reads 18446744073709551615. Defined
 * for every value -- the conversion to 'unsigned long long' is.            */
unsigned long long Hwucon_as_unsigned64(long long value);

#endif
