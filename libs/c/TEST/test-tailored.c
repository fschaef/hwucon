/* @hwut {
 *     title:      "HWUCON parser: built with less"
 *     build      { framework: "make", target: "%.exe" }
 *     choices:    ["forms", "numbers", "same", "memory"]
 *     requirements: ["test_writing_support.c.hwucon_tailored"]
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: A READER TO MEASURE ('hwucon.h', README H-103). The parser is
 *          compiled once per switch ('tailored.c', the Makefile), all builds
 *          stand in this one program.
 *
 * CHOICES: forms    a text per form: which build refuses it, and how; every
 *                   other build reads it as the whole one does.
 *          numbers  the ends of each width, in every radix, and expressions
 *                   that leave them.
 *          same     4000 random texts: a build reads what the whole reader
 *                   reads, or it says a fault. Never another value, never a
 *                   fault less than one.
 *          memory   a reader with memory of the program's own: all of it is
 *                   given back, a small text needs little, and where it ends
 *                   the program decides.
 * _____________________________________________________________________________
 */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hwut_runner.h"
#include "deterministic_random.h"
#include "tailored.h"

typedef struct { const char* name; void (*read)(const char*, Tailored*); } Build;
#define TAILORED_ROW(NAME) { #NAME, tailored_##NAME },
static const Build BUILD[] = { TAILORED_BUILDS(TAILORED_ROW) };
#define BUILD_N (sizeof(BUILD) / sizeof(BUILD[0]))

static void
given_back(Tailored* self)
{ free(self->tree); free(self->fault); }

static int
alike_f(const Tailored* whole, const Tailored* build)
/* RETURN: 1, 'build' reads what 'whole' reads, or says a fault, and is silent
 *         on no text that 'whole' says one of; 0, else.                    */
{
    if( build->fault_n ) return 1;
    return ! whole->fault_n && ! strcmp(whole->tree, build->tree);
}

static void
test_forms(void)
/* RETURN: nothing. Which build refuses which form.                         */
{
    static const char* TEXT[] = {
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
        "a: 1\nb c: 2\nd: 3",
    };
    size_t i, k;
    for(i = 0; i < sizeof(TEXT) / sizeof(TEXT[0]); ++i) {
        Tailored whole;
        printf("\n--- %s\n", TEXT[i]);
        BUILD[0].read(TEXT[i], &whole);
        printf("    whole        %s\n", whole.tree);
        if( whole.fault_n ) printf("                 %s", whole.fault);
        for(k = 1; k < BUILD_N; ++k) {
            Tailored it;
            BUILD[k].read(TEXT[i], &it);
            if( strcmp(it.tree, whole.tree) || strcmp(it.fault, whole.fault) ) {
                char* line;
                printf("    %-12s %s\n", BUILD[k].name, it.tree);
                for(line = strtok(it.fault, "\n"); line; line = strtok(NULL, "\n")) printf("                 %s\n", line);
            }
            given_back(&it);
        }
        printf("    every other build as the whole\n");
        given_back(&whole);
    }
}

static void
test_numbers(void)
/* RETURN: nothing. The ends of each width.                                 */
{
    static const char* TEXT[] = {
        "0", "-0", "127", "128", "-128", "-129", "- 128", "0x7F", "0x80", "-0x80", "0xFF", "0b111_1111", "0o200", "0rCXXVII", "0rCXXVIII",
        "32767", "32768", "-32768", "-32769", "0x7FFF", "0xFFFF", "-0x8000", "0rMMMCMXCIX",
        "2147483647", "2_147_483_648", "-2147483648", "-2147483649", "0x7FFF_FFFF", "0x8000_0000", "0xE000_E010", "-0x8000_0000",
        "9223372036854775807", "9223372036854775808", "-9223372036854775808", "0xFFFF_FFFF_FFFF_FFFF", "0x1_0000_0000_0000_0000",
        "00000000000000000000000000000000000000000000000000000000000000000000000000127",
        "!{ 127 + 1 }", "!{ -128 - 1 }", "!{ 64 * 2 }", "!{ -64 * 2 }", "!{ 181 * 182 }", "!{ 65536 * 32768 }", "!{ -(-128) }", "!{ 3 * 5 - 20 }",
        "0.5", "1e38", "3.5e38", "-1e39", "1e308", "1e309", "0.1", "16777217.0",
    };
    static const char* NAME[] = { "whole", "int32", "int16", "int8", "float32" };
    size_t i, k, b;
    for(i = 0; i < sizeof(TEXT) / sizeof(TEXT[0]); ++i) {
        char text[128];
        snprintf(text, sizeof(text), "a: %s", TEXT[i]);
        printf("\n--- %s\n", TEXT[i]);
        for(k = 0; k < sizeof(NAME) / sizeof(NAME[0]); ++k) for(b = 0; b < BUILD_N; ++b) {
            Tailored it;
            if( strcmp(BUILD[b].name, NAME[k]) ) continue;
            BUILD[b].read(text, &it);
            printf("    %-8s %s%s", NAME[k], it.fault_n ? it.fault : it.tree, it.fault_n ? "" : "\n");
            given_back(&it);
        }
    }
}

static const char* const SEED[] = {
    "variants [ @OS [ WINDOWS, LINUX ], @T [ A, B ] ]\ngiven { base: \"b\", k: 3 }\n"
    "name: \"x\", n: 0x1F, r: 0rIV, f: 1.5e3, neg: - 7, s: \"a\\n\\\"q\"\n"
    "path: $\"{base}/c\", d: !{ {k} * (2 + 1) - {n} }, l: [ 1, 2 ]\nm: ~[ {l}, 9 ]\n"
    "long: \"\"\"\n   a\n     b\n   \"\"\"\n"
    "o { a: 1, b { c: null }, @OS.WINDOWS { a: 2, b { c: 3 } }\n@OS.LINUX : @OS.WINDOWS { a: 5 } }\n"
    "t [ x, y.z, \"q w\" ] { r1: [ 1, 2, 3 ], r2: [ 4, \"u\", true ] }\n"
    "u [ x, y ]: [ [ 1, 2 ], [ 3, $\"{base}\" ] ]\np.q.r: [ { a: 1 }, [ ], \"z\" ]   # comment\ne: false // other\n",
    "a: 1\nb: \"x\"\nc { d: [ 1, 300, -40000 ], e: 5000000000 }\n",
    "a: \"\xC3\xBC\", b: $\"{a}{{}}\"\nk: $\"\"\"\n  {a}\n\"\"\"\n",
    "variants [ @OS [ WINDOWS ] ]\nx [ a ] { k: [ 1 ] }\n@OS.WINDOWS { x { k { a: 2 } } }\n",
    "a: 1, b: !{ {a} + 100 }, c { d: true }\n",
};

static void
random_text(DeterministicStream* stream, char* text, size_t size)
/* RETURN: nothing; 'text' is one of SEED, with none to four places broken. */
{
    static const char SIGN[] = "{}[]\"$!~@:,#\n.-+0 \\";
    int k = (int)DeterministicStream_next_int(stream, 0, 4);
    strcpy(text, SEED[DeterministicStream_next_int(stream, 0, (int)(sizeof(SEED) / sizeof(SEED[0])) - 1)]);
    while( k-- ) {
        size_t n    = strlen(text);
        size_t at   = (size_t)DeterministicStream_next_int(stream, 0, (int64_t)n);
        size_t from = (size_t)DeterministicStream_next_int(stream, 0, (int64_t)n);
        size_t m    = (size_t)DeterministicStream_next_int(stream, 1, 9);
        char   piece[16];
        int    how  = (int)DeterministicStream_next_int(stream, 0, 2);
        if( how == 2 ) { piece[0] = SIGN[DeterministicStream_next_int(stream, 0, (int64_t)sizeof(SIGN) - 2)]; piece[1] = '\0'; }
        else           { if( m > n - from ) m = n - from; memcpy(piece, text + from, m); piece[m] = '\0'; }
        if( how == 0 ) { if( m > n - at ) m = n - at; memmove(text + at, text + at + m, n - at - m + 1); continue; }
        m = strlen(piece);
        if( n + m + 1 > size ) continue;
        memmove(text + at + m, text + at, n - at + 1);
        memcpy(text + at, piece, m);
    }
}

static void
test_same(void)
/* RETURN: nothing. Random texts, each read by every build.                 */
{
    DeterministicStream stream;
    size_t k;
    int    i, clean_n = 0, wrong_n[BUILD_N] = { 0 }, read_n[BUILD_N] = { 0 };
    DeterministicStream_init(&stream, 67);
    for(i = 0; i < 4000; ++i) {
        char     text[4096];
        Tailored whole;
        random_text(&stream, text, sizeof(text));
        BUILD[0].read(text, &whole);
        clean_n += ! whole.fault_n;
        for(k = 1; k < BUILD_N; ++k) {
            Tailored it;
            BUILD[k].read(text, &it);
            read_n[k] += ! it.fault_n;
            if( ! alike_f(&whole, &it) && ! wrong_n[k]++ )
                printf("--- %s\n%s\n    %s\n    %s\n%s", BUILD[k].name, text, whole.tree, it.tree, it.fault);
            given_back(&it);
        }
        given_back(&whole);
    }
    printf("    texts without a fault: some %s, all %s\n", clean_n ? "yes" : "no", clean_n == 4000 ? "yes" : "no");
    for(k = 1; k < BUILD_N; ++k) if( strcmp(BUILD[k].name, "own") )      /* 'own': the whole one, its memory another */
        printf("    %-12s reads %-15s otherwise than the whole: %d\n", BUILD[k].name,
               read_n[k] == clean_n ? "every one of them," : read_n[k] ? "some of them," : "NONE,", wrong_n[k]);
}

/* ------------------------------------------------- the memory of build 'own' */
typedef struct { size_t size; double align; } Head;

static size_t  own_now, own_peak, own_block_n, own_left = (size_t)-1;
static jmp_buf own_end;

void* own_resize(void* block, size_t size);
void  own_out(void);

void*
own_resize(void* block, size_t size)
/* RETURN: as 'HWUCON_RESIZE' asks; NULL once 'own_left' calls are spent.   */
{
    Head* head = block ? (Head*)block - 1 : NULL;
    if( size && own_left != (size_t)-1 && own_left-- == 0 ) { own_left = (size_t)-1; return NULL; }
    if( head ) { own_now -= head->size; --own_block_n; }
    if( ! size ) { free(head); return NULL; }
    head = realloc(head, sizeof(Head) + size);
    head->size = size;
    own_now += size; ++own_block_n;
    if( own_now > own_peak ) own_peak = own_now;
    return head + 1;
}

void
own_out(void)
/* RETURN: never; the reading is left.                                      */
{ longjmp(own_end, 1); }

static void
test_memory(void)
/* RETURN: nothing. A reader with the program's memory.                     */
{
    static const char SMALL[] = "name: \"pump-7\"\nserial: { baud: 115200, parity: \"none\" }\n"
                                "limits { temperature: 85, pressure: 12 }\nchannels: [ 1, 2, 5, 9 ]\n";
    Tailored it;
    size_t   i;
    volatile size_t k, end_n = 0, done_f = 0;
    for(i = 0; i < 2; ++i) {
        own_peak = 0;
        tailored_own(i ? SEED[0] : SMALL, &it);
        printf("    %s text of %d bytes: all given back: %s, below %d KB at its peak: %s\n", i ? "a rich " : "a small", (int)strlen(i ? SEED[0] : SMALL),
               own_now == 0 && own_block_n == 0 ? "True" : "False", i ? 64 : 16, own_peak < (i ? 65536u : 16384u) ? "True" : "False");
        given_back(&it);
    }
    for(k = 0; ! done_f; ++k) {
        own_left = k;
        if( setjmp(own_end) ) { ++end_n; continue; }
        tailored_own(SMALL, &it);
        done_f = 1;
        own_left = (size_t)-1;
        given_back(&it);
    }
    printf("    where the memory ends, whichever request it is: the program was asked %s\n",
           end_n + 1 == k && end_n > 20 ? "each time" : "NOT each time");
}

int
main(int argc, char** argv)
{
    static const HwutRunner_Choice choice_list[] = {
        { "forms", test_forms },
        { "numbers", test_numbers },
        { "same", test_same },
        { "memory", test_memory },
        { NULL, NULL }
    };
    HwutRunner runner;
    HwutRunner_init(&runner, argc, argv, "HWUCON parser: built with less;", choice_list);
    return HwutRunner_run(&runner);
}
