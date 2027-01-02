/* @hwut {
 *     title:      "HWUCON parser: memory set aside"
 *     build      { framework: "make", target: "%.exe" }
 *     choices:    ["sizes", "random", "again", "caller"]
 *     requirements: ["test_writing_support.c.hwucon_static_memory"]
 *     interactive: true
 * }
 *
 * SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 *______________________________________________________________________________
 *
 * PURPOSE: NO HEAP (README H-105): 'HWUCON_STATIC_BYTES' are set aside when the
 *          parser is built, and a text that they do not hold is a fault, never
 *          an abort and never half a document.
 *
 * THE PARSER IS A PART OF THIS FILE, so that the test may say fewer bytes than
 * are there ('HWUCON_ROOM_BYTES') and look at the blocks.
 *
 * CHOICES: sizes   five texts, read at every size from plenty down to none: the
 *                  whole document, or the fault and an empty one; what was taken
 *                  is given back.
 *          random  the same with 150 random texts, at less sizes.
 *          again   one memory, 2000 texts one after the other.
 *          caller  what is the caller's stands as it did: faults of an earlier
 *                  text, names seen, a symbol table that found no room.
 *____________________________________________________________________________*/
#include <stddef.h>
static size_t room_bytes;
#define HWUCON_STATIC_BYTES 262144
#define HWUCON_ROOM_BYTES   room_bytes
#include "hwucon.c"
#include "deterministic_random.h"
#include "hwut_runner.h"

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

static size_t
taken(void)
/* RETURN: the bytes of the blocks in use; the blocks reach from end to end. */
{
    unsigned char* head = _room_begin();
    unsigned char* end  = _room_end();
    size_t         n    = 0;
    for(; head < end; head += HWUCON_LENGTH(head)) {
        if( HWUCON_MARK(head) & HWUCON_USED )  n += HWUCON_LENGTH(head);
        if( HWUCON_MARK(head) & HWUCON_FRESH ) printf("    A BLOCK OF A PARSE THAT IS OVER\n");
    }
    if( head != end ) printf("    THE BLOCKS DO NOT REACH THE END\n");
    return n;
}

static void
emptied(size_t size)
/* RETURN: nothing; the room has 'size' bytes, none of them in use.         */
{ memset(_room, 0, sizeof(_room)); room_bytes = size; }

static int
full_f(const HwuconFaultList* fault)
/* RETURN: 1, the last fault says that the room is full.                    */
{ return fault->n && fault->fault[fault->n - 1].kind == HWUCON_READING && ! strncmp(fault->fault[fault->n - 1].message, "out of memory", 13); }

static unsigned long
number_of(const HwuconNode* node, unsigned long h)
/* RETURN: a number that another tree does not have: its keys, its values.  */
{
    const char* c;
    size_t      i;
    h = h * 31 + (unsigned long)node->kind;
    if( node->kind == HWUCON_SCALAR ) {
        h = h * 31 + (unsigned long)node->value_kind;
        if( node->value_kind == HWUCON_INT ) h = h * 31 + (unsigned long)node->value.i;
        if( node->value_kind == HWUCON_STR ) for(c = node->value.s; *c; ++c) h = h * 31 + (unsigned char)*c;
    } else if( node->kind == HWUCON_LIST ) {
        for(i = 0; i < node->item_n; ++i) h = number_of(node->item[i], h);
    } else {
        for(i = 0; i < node->entry_n; ++i) {
            for(c = node->entry[i].key; *c; ++c) h = h * 31 + (unsigned char)*c;
            h = number_of(node->entry[i].node, h);
        }
        if( node->given ) h = number_of(node->given, h * 7);
    }
    return h;
}

typedef struct { int whole_f, full_f, wrong_n, lost_n; size_t least; } Sizes;

static Sizes
read_at_sizes(const char* text, int variant_f, size_t most, size_t step)
/* RETURN: what came of 'text', read at every size from 'most' down to 0.    */
{
    static const char* const WINDOWS[] = { "OS.WINDOWS" };
    HwuconReading reading;
    unsigned long want = 0;
    size_t        want_n = 0, size = sizeof(_room);
    Sizes         result;
    memset(&result, 0, sizeof(result));
    memset(&reading, 0, sizeof(reading));
    if( variant_f ) { reading.variant = WINDOWS; reading.variant_n = 1; }
    for(;;) {
        HwuconFaultList fault;
        HwuconNode*     document;
        emptied(size);
        HwuconFaultList_init(&fault);
        document = Hwucon_parse(text, strlen(text), "text", &fault, &reading);
        if( size == sizeof(_room) )       { want = number_of(document, 1); want_n = fault.n; result.least = size; }
        else if( full_f(&fault) )         { result.full_f = 1; if( fault.n != 1 || document->entry_n ) ++result.wrong_n; }
        else if( fault.n != want_n || number_of(document, 1) != want ) ++result.wrong_n;
        else                              { result.whole_f = 1; result.least = size; }
        HwuconNode_free(document);
        HwuconFaultList_free(&fault);
        if( taken() ) ++result.lost_n;
        if( size == sizeof(_room) ) size = most; else if( size < step ) break; else size -= step;
    }
    return result;
}

static void
test_sizes(void)
/* RETURN: nothing. Each text at every size.                                */
{
    static const char SMALL[] = "name: \"pump-7\"\nserial: { baud: 115200, parity: \"none\" }\n"
                                "limits { temperature: 85, pressure: 12 }\nchannels: [ 1, 2, 5, 9 ]\n";
    size_t          i;
    HwuconFaultList fault;
    char            line[128];
    for(i = 0; i <= sizeof(SEED) / sizeof(SEED[0]); ++i) {
        const char* text = i ? SEED[i - 1] : SMALL;
        Sizes       it   = read_at_sizes(text, i % 2, 32768, 8);
        printf("%.*s ...\n", (int)strcspn(text, "\n"), text);
        printf("    read whole, or 'out of memory' and an empty document: %s\n", it.whole_f && it.full_f && ! it.wrong_n ? "always" : "NOT ALWAYS");
        printf("    given back: %s\n", it.lost_n ? "NOT ALL" : "all of it");
        if( ! i ) printf("    8 KB hold it: %s\n", it.least <= 8192 ? "yes" : "NO");
    }
    emptied(1024);
    HwuconFaultList_init(&fault);
    HwuconNode_free(Hwucon_parse(SEED[0], strlen(SEED[0]), "rig.conf", &fault, NULL));
    printf("%s\n", HwuconFault_to_string(&fault.fault[0], line, sizeof(line)));
}

static void
test_random(void)
/* RETURN: nothing. Random texts, faulty ones among them.                   */
{
    DeterministicStream stream;
    int                 i, wrong_n = 0, lost_n = 0, whole_n = 0;
    DeterministicStream_init(&stream, 67);
    for(i = 0; i < 150; ++i) {
        char  text[4096];
        Sizes it;
        random_text(&stream, text, sizeof(text));
        it = read_at_sizes(text, i % 2, 12288, 104);
        wrong_n += it.wrong_n; lost_n += it.lost_n; whole_n += it.whole_f;
        if( it.wrong_n ) printf("--- text %d\n%s\n", i, text);
    }
    printf("    neither whole nor 'out of memory': %d\n    not given back: %d\n    some were read whole: %s\n", wrong_n, lost_n, whole_n ? "yes" : "no");
}

static void
test_again(void)
/* RETURN: nothing. Texts that fit and texts that do not, in one memory.    */
{
    DeterministicStream stream;
    int                 i, full_n = 0, whole_n = 0;
    DeterministicStream_init(&stream, 68);
    emptied(9216);
    for(i = 0; i < 2000; ++i) {
        char            text[4096];
        HwuconFaultList fault;
        random_text(&stream, text, sizeof(text));
        HwuconFaultList_init(&fault);
        HwuconNode_free(Hwucon_parse(text, strlen(text), "text", &fault, NULL));
        if( full_f(&fault) ) ++full_n; else ++whole_n;
        HwuconFaultList_free(&fault);
    }
    printf("    some did not fit: %s, some did: %s\n    in use behind them: %d bytes\n", full_n ? "yes" : "no", whole_n ? "yes" : "no", (int)taken());
}

static void
say(const char* when, HwuconNode* document, const HwuconFaultList* fault)
/* RETURN: nothing; the faults are written, and how many entries were read.  */
{
    size_t i;
    char   line[256];
    printf("%s: %d entries\n", when, (int)document->entry_n);
    for(i = 0; i < fault->n; ++i) printf("    %s\n", HwuconFault_to_string(&fault->fault[i], line, sizeof(line)));
    HwuconNode_free(document);
}

static void
test_caller(void)
/* RETURN: nothing. What stood before a parse stands behind one that found the
 *         room full.                                                       */
{
    static const char* const WINDOWS[] = { "OS.WINDOWS" };
    static const char        FAULTY[]  = "a: x\nb: 1\n";
    static const char        NAMED[]   = "word: $\"{handed}\"\n";
    HwuconFaultList   fault;
    HwuconNameList    seen;
    HwuconReading     reading;
    HwuconNode*       table;
    const HwuconNode* given[1];
    char              key[32];
    size_t            i;

    emptied(6144);
    HwuconFaultList_init(&fault); HwuconNameList_init(&seen);
    memset(&reading, 0, sizeof(reading));
    say("one fault", Hwucon_parse(FAULTY, strlen(FAULTY), "first", &fault, NULL), &fault);
    say("behind it a text that is too big", Hwucon_parse(SEED[0], strlen(SEED[0]), "second", &fault, NULL), &fault);
    say("behind it one that is not", Hwucon_parse(FAULTY, strlen(FAULTY), "third", &fault, NULL), &fault);
    HwuconFaultList_free(&fault);

    emptied(sizeof(_room));
    reading.variant = WINDOWS; reading.variant_n = 1; reading.seen = &seen;
    HwuconNode_free(Hwucon_parse(SEED[3], strlen(SEED[3]), "named", &fault, &reading));
    printf("seen: %d, %s\n", (int)seen.n, seen.name[0]);
    for(i = 9000; i > 100; i -= 8) {
        emptied(i);
        HwuconFaultList_init(&fault); HwuconNameList_init(&seen);
        HwuconNode_free(Hwucon_parse(SEED[3], strlen(SEED[3]), "named", &fault, &reading));
        if( full_f(&fault) && seen.n ) { printf("A NAME OF A PARSE THAT IS OVER\n"); break; }
        HwuconNameList_free(&seen); HwuconFaultList_free(&fault);
        if( taken() ) { printf("NOT GIVEN BACK\n"); break; }
    }

    emptied(6144);
    HwuconFaultList_init(&fault);
    memset(&reading, 0, sizeof(reading));
    table = Hwucon_symbol_table();
    Hwucon_symbol_str(table, "handed", "text");
    given[0] = table; reading.given = given; reading.given_n = 1;
    say("a table that has room", Hwucon_parse(NAMED, strlen(NAMED), "named", &fault, &reading), &fault);
    for(i = 0; i < 200; ++i) { snprintf(key, sizeof(key), "key_%d", (int)i); Hwucon_symbol_int(table, key, (HwuconInt)i); }
    say("one that has none for all its keys", Hwucon_parse("", 0, "empty", &fault, NULL), &fault);
    HwuconNode_free(table);
    HwuconFaultList_free(&fault);
    printf("in use behind it all: %d bytes\n", (int)taken());
}


int
main(int argc, char** argv)
{
    static const HwutRunner_Choice choice_list[] = {
        { "sizes", test_sizes },
        { "random", test_random },
        { "again", test_again },
        { "caller", test_caller },
        { NULL, NULL }
    };
    HwutRunner runner;
    HwutRunner_init(&runner, argc, argv, "HWUCON parser: memory set aside;", choice_list);
    return HwutRunner_run(&runner);
}
