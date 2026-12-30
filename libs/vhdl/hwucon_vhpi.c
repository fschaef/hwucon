/* SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: THE VHPIDIRECT FACE OF '../c/hwucon.c' for 'hwucon.vhd'. The C
 *          port parses; this file runs the parse and lets VHDL walk the tree
 *          and the faults through handles: a document, a node, a symbol
 *          table. As SystemVerilog has 'hwucon_dpi.c'.
 *
 * It stands apart from 'hwut_vhpi.c', the glue of hwut's own modules, and
 * takes from it the plumbing alone ('hwut_vhpi.h'): a text in, the one
 * result out, the handle table. Where HWUCON leaves hwut's tree (intend/67
 * o-10) this file and 'hwucon.vhd' go with it; nothing in 'hwut_vhpi.c'
 * names HWUCON.
 *
 * Built into 'libhwut_vhdl.so' beside 'hwut_vhpi.c'; the 'foreign'
 * attributes of 'hwucon.vhd' name the functions below.
 * _____________________________________________________________________________
 */
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hwucon.h"
#include "hwucon_vhpi.h"

/* The kinds of this file's handles: numbers no kind of 'hwut_vhpi.c' has.  */
enum { KIND_HWUCON_DOCUMENT = 100, KIND_HWUCON_NODE, KIND_HWUCON_TABLE };

typedef struct { HwuconNode* document; HwuconFaultList fault; char* file;               /* faults point at 'file' */
                 HwuconNameList triggered, seen; } HwuconDocument;

/* WHAT THE NEXT PARSE READS FOR: the variants and the symbol tables; the
 * parse takes them, and none are left for the one after it.                */
static char**            hwucon_variant;
static size_t            hwucon_variant_n;
static const HwuconNode** hwucon_given;
static size_t            hwucon_given_n;

void hwut_vhpi_hwucon_read_for(const HwuconVhpi_String* names)
/* RETURN: nothing; the next parse reads for the variants 'names', which stand
 *         between ',' -- "" for none -- and no symbol table is handed in.  */
{
    char* copy = strdup(HwuconVhpi_text(0, names));
    char* p;
    while( hwucon_variant_n ) free(hwucon_variant[--hwucon_variant_n]);
    hwucon_given_n = 0;
    for(p = copy; *p; ) {
        size_t n = strcspn(p, ",");
        char   more = p[n];
        p[n] = '\0';
        hwucon_variant = realloc(hwucon_variant, (hwucon_variant_n + 1) * sizeof(char*));
        hwucon_variant[hwucon_variant_n++] = strdup(p);
        p += n + (more != '\0');
    }
    free(copy);
}

void hwut_vhpi_hwucon_hand_in(int h)
/* RETURN: nothing; the symbol table 'h' is handed to the next parse, behind
 *         those handed in before.                                          */
{
    HwuconNode* table = (HwuconNode*)HwuconVhpi_object(h, KIND_HWUCON_TABLE);
    if( ! table ) return;
    hwucon_given = realloc(hwucon_given, (hwucon_given_n + 1) * sizeof(HwuconNode*));
    hwucon_given[hwucon_given_n++] = table;
}

static size_t hwucon_fault_max;

void hwut_vhpi_hwucon_fault_max(int n)
/* RETURN: nothing; the next parse has room for 'n' faults; 0: for all.     */
{ hwucon_fault_max = n > 0 ? (size_t)n : 0; }

int hwut_vhpi_hwucon_parse(const HwuconVhpi_String* text, const HwuconVhpi_String* file)
/* RETURN: the handle of the parsed document -- of the characters of 'text',
 *         EACH ONE BYTE of a text file (UTF-8, or UTF-16 behind its mark),
 *         read for what 'hwut_vhpi_hwucon_read_for', '_hand_in' and
 *         '_fault_max' named. The document is empty where the reading did
 *         not reach the text's end; its faults say why.                    */
{
    HwuconReading     reading;
    HwuconDocument*   document = calloc(1, sizeof(HwuconDocument));
    document->file = strdup(HwuconVhpi_text(1, file));
    HwuconFaultList_init(&document->fault);
    HwuconNameList_init(&document->triggered); HwuconNameList_init(&document->seen);
    memset(&reading, 0, sizeof(reading));
    reading.variant   = (const char* const*)hwucon_variant; reading.variant_n = hwucon_variant_n;
    reading.given     = hwucon_given;                      reading.given_n   = hwucon_given_n;
    reading.triggered = &document->triggered;              reading.seen      = &document->seen;
    reading.fault_max = hwucon_fault_max;
    document->document = Hwucon_parse(text->base, (size_t)text->bounds->length, document->file, &document->fault, &reading);
    while( hwucon_variant_n ) free(hwucon_variant[--hwucon_variant_n]);
    hwucon_given_n = 0; hwucon_fault_max = 0;
    return HwuconVhpi_handle_new(document, KIND_HWUCON_DOCUMENT);
}

static HwuconDocument* _document(int h) { return (HwuconDocument*)HwuconVhpi_object(h, KIND_HWUCON_DOCUMENT); }

int hwut_vhpi_hwucon_root(int h)
/* RETURN: a node handle of the document's root object.                     */
{ return HwuconVhpi_handle_new(_document(h)->document, KIND_HWUCON_NODE); }

void hwut_vhpi_hwucon_free(int h)
/* RETURN: nothing; the document, its faults and EVERY node handle are gone. */
{
    HwuconDocument* d = _document(h);
    if( ! d ) return;
    HwuconVhpi_handles_free(KIND_HWUCON_NODE);
    HwuconNode_free(d->document); HwuconFaultList_free(&d->fault);
    HwuconNameList_free(&d->triggered); HwuconNameList_free(&d->seen);
    free(d->file); free(d);
    HwuconVhpi_handle_free(h);
}

int hwut_vhpi_hwucon_fault_n(int h)
/* RETURN: the number of faults the parse found.                            */
{ return (int)_document(h)->fault.n; }

void hwut_vhpi_hwucon_fault(int h, int i)
/* RETURN: nothing; the result is fault 'i' as Python's str(fault) writes it,
 *         then '\n', its kind ('syntax', 'refused' or 'reading'), its line and column,
 *         each ended by '\n', and its message.                             */
{
    const HwuconFault* f = &_document(h)->fault.fault[i];
    size_t size = strlen(f->message) * 2 + 4096;
    char*  b    = malloc(size);
    char*  t    = malloc(size);
    snprintf(t, size, "%s\n%s\n%d\n%d\n%s", HwuconFault_to_string(f, b, size),
             f->kind == HWUCON_SYNTAX ? "syntax" : f->kind == HWUCON_REFUSED ? "refused" : "reading", f->position.line, f->position.column, f->message);
    HwuconVhpi_result_text(t);
    free(b); free(t);
}

static HwuconNode* _node(int h) { return (HwuconNode*)HwuconVhpi_object(h, KIND_HWUCON_NODE); }

void hwut_vhpi_hwucon_node(int h)
/* RETURN: nothing; the result describes the node, one field per line:
 *         kind ('scalar', 'list', 'object'), line, column, count (items or
 *         entries; 0 for a scalar), Python's type name, the value's repr --
 *         and, for a scalar, its value as text (a str as it stands, a bool
 *         'True'/'False', a number as repr'd, nothing as 'None').          */
{
    const HwuconNode* n = _node(h);
    size_t size = 1 << 16;
    char*  repr = malloc(size);
    char*  t    = malloc(2 * size + 256);
    const char* kind = n->kind == HWUCON_OBJECT ? "object" : n->kind == HWUCON_LIST ? "list" : "scalar";
    size_t count = n->kind == HWUCON_OBJECT ? n->entry_n : n->kind == HWUCON_LIST ? n->item_n : 0;
    int    k = snprintf(t, 2 * size + 256, "%s\n%d\n%d\n%zu\n%s\n%s\n", kind, n->position.line, n->position.column,
                        count, HwuconNode_type_name(n), n->kind == HWUCON_SCALAR ? HwuconNode_value_repr(n, repr, size) : "");
    if( n->kind == HWUCON_SCALAR ) {
        switch( n->value_kind ) {
        case HWUCON_STR:  snprintf(t + k, 2 * size + 256 - (size_t)k, "%s", n->value.s); break;
        case HWUCON_BOOL: snprintf(t + k, 2 * size + 256 - (size_t)k, "%s", n->value.b ? "True" : "False"); break;
        case HWUCON_NULL: snprintf(t + k, 2 * size + 256 - (size_t)k, "None"); break;
        default:         snprintf(t + k, 2 * size + 256 - (size_t)k, "%s", repr); break;
        }
    }
    HwuconVhpi_result_text(t);
    free(repr); free(t);
}

int hwut_vhpi_hwucon_item(int h, int i)
/* RETURN: a node handle of item 'i' of the list node 'h'.                  */
{ return HwuconVhpi_handle_new(_node(h)->item[i], KIND_HWUCON_NODE); }

int hwut_vhpi_hwucon_entry(int h, int i)
/* RETURN: a node handle of entry 'i' of the object node 'h'; the result is
 *         the entry's key line, key column and key, each but the last ended
 *         by '\n'.                                                         */
{
    const HwuconEntry* e = &_node(h)->entry[i];
    size_t size = strlen(e->key) + 64;
    char*  t    = malloc(size);
    snprintf(t, size, "%d\n%d\n%s", e->key_position.line, e->key_position.column, e->key);
    HwuconVhpi_result_text(t);
    free(t);
    return HwuconVhpi_handle_new(e->node, KIND_HWUCON_NODE);
}

static void
_result_names(char* const* name, size_t n)
/* RETURN: nothing; the result is the names, ',' between them.              */
{
    size_t i, size = 1;
    char*  t;
    for(i = 0; i < n; ++i) size += strlen(name[i]) + 1;
    t = malloc(size);
    t[0] = '\0';
    for(i = 0; i < n; ++i) { if( i ) strcat(t, ","); strcat(t, name[i]); }
    HwuconVhpi_result_text(t);
    free(t);
}

void hwut_vhpi_hwucon_triggered(int h)
/* RETURN: nothing; the result is the variants whose section applied.       */
{ _result_names(_document(h)->triggered.name, _document(h)->triggered.n); }

void hwut_vhpi_hwucon_seen(int h)
/* RETURN: nothing; the result is the variants the text holds a section for. */
{ _result_names(_document(h)->seen.name, _document(h)->seen.n); }

static HwuconNode* _table(int h) { return (HwuconNode*)HwuconVhpi_object(h, KIND_HWUCON_TABLE); }

int hwut_vhpi_hwucon_givens(int h)
/* RETURN: the handle of the document's symbol table; 0, it has none.       */
{ HwuconNode* t = Hwucon_givens(_document(h)->document); return t ? HwuconVhpi_handle_new(t, KIND_HWUCON_TABLE) : 0; }

int hwut_vhpi_hwucon_table_new(void)
/* RETURN: the handle of an empty symbol table of plain values.             */
{ return HwuconVhpi_handle_new(Hwucon_symbol_table(), KIND_HWUCON_TABLE); }

void hwut_vhpi_hwucon_table_add(int h, const HwuconVhpi_String* key, const HwuconVhpi_String* kind, const HwuconVhpi_String* value)
/* RETURN: nothing; 'key' names 'value' in the table: the text itself (kind
 *         "str"), or what it spells ("int", "float", "bool": "true").      */
{
    HwuconNode*  t = _table(h);
    const char* k = HwuconVhpi_text(0, key);
    const char* v = HwuconVhpi_text(2, value);
    switch( *HwuconVhpi_text(1, kind) ) {
    case 'i': Hwucon_symbol_int(t, k, strtoll(v, NULL, 10)); break;
    case 'f': Hwucon_symbol_float(t, k, strtod(v, NULL));    break;
    case 'b': Hwucon_symbol_bool(t, k, *v == 't');           break;
    default:  Hwucon_symbol_str(t, k, v);                    break;
    }
}

void hwut_vhpi_hwucon_table_variants(int h)
/* RETURN: nothing; the result is the variants the table declares.          */
{ _result_names(_table(h)->variant, _table(h)->variant_n); }

int hwut_vhpi_hwucon_table_root(int h)
/* RETURN: a node handle of the table, an object; 'hwut_vhpi_hwucon_nodes_free'
 *         gives back it and those below it.                                */
{ return HwuconVhpi_handle_new(_table(h), KIND_HWUCON_NODE); }

void hwut_vhpi_hwucon_nodes_free(void)
/* RETURN: nothing; every node handle is gone.                              */
{ HwuconVhpi_handles_free(KIND_HWUCON_NODE); }

void hwut_vhpi_hwucon_table_free(int h)
/* RETURN: nothing; the symbol table is gone.                               */
{ HwuconNode_free(_table(h)); HwuconVhpi_handle_free(h); }

/* _____________________________________________________________________________
 *
 * THE PLUMBING: how a VHDL string arrives, how a text goes back, the table
 * of handles. COPIED from fschaef/hwut, 26c94baf,
 * 'hwut/support/test_writing/vhdl/hwut_vhpi.c', and RENAMED (ruled
 * 2026-12-27): a test is linked with hwut's runner, which brings its own,
 * and with this parser; one program holds both.
 * _____________________________________________________________________________
 */
#define ARGUMENT_SLOT_N 8
static char*  argument_slot[ARGUMENT_SLOT_N];

static const char*
_text(int slot, const HwuconVhpi_String* s)
/* RETURN: the characters of 's', NUL-terminated, in argument slot 'slot' --
 *         valid until the slot is used again.                              */
{
    size_t n = (size_t)s->bounds->length;
    free(argument_slot[slot]);
    argument_slot[slot] = malloc(n + 1);
    memcpy(argument_slot[slot], s->base, n);
    argument_slot[slot][n] = '\0';
    return argument_slot[slot];
}

static const char*
_optional(int slot, const HwuconVhpi_String* s)
/* RETURN: as '_text'; NULL where 's' is empty -- VHDL's "" for Python's None. */
{ return s->bounds->length ? _text(slot, s) : NULL; }

static char*  result;
static size_t result_n;

static void
_result(const char* text, size_t n)
/* RETURN: nothing; 'n' bytes of 'text' (NULL: none) are the result.        */
{
    free(result);
    result   = malloc(n + 1);
    if( n ) memcpy(result, text, n);
    result[n] = '\0';
    result_n  = n;
}

static void _result_text(const char* text) { _result(text ? text : "", text ? strlen(text) : 0); }

int  hwucon_vhpi_result_n(void)
/* RETURN: the length of the result.                                         */
{ return (int)result_n; }

void hwucon_vhpi_result_get(HwuconVhpi_String* out)
/* RETURN: nothing; 'out' (as long as the result) holds the result.          */
{ if( result_n ) memcpy(out->base, result, result_n); }

#define HANDLE_MAX 4096
static void* handle_object[HANDLE_MAX];
static int   handle_kind[HANDLE_MAX];
enum { KIND_FSM = 1, KIND_SCREEN, KIND_TERMINAL };  /* below 100: 'hwut_vhpi.h' */

static int
_handle_new(void* object, int kind)
/* RETURN: a handle > 0 for 'object'; 0 where the table is full.            */
{
    int h;
    for(h = 1; h < HANDLE_MAX; ++h) {
        if( handle_object[h] ) continue;
        handle_object[h] = object; handle_kind[h] = kind;
        return h;
    }
    return 0;
}

static void*
_object(int h, int kind)
/* RETURN: the object of handle 'h' if it is one of 'kind'; NULL, else.     */
{
    if( h <= 0 || h >= HANDLE_MAX || handle_kind[h] != kind ) return NULL;
    return handle_object[h];
}

static void _handle_free(int h) { if( h > 0 && h < HANDLE_MAX ) { handle_object[h] = NULL; handle_kind[h] = 0; } }

/* THE PLUMBING, FOR A BINDING IN A FILE OF ITS OWN ('hwut_vhpi.h').         */
const char* HwuconVhpi_text(int slot, const HwuconVhpi_String* s) { return _text(slot, s); }
void        HwuconVhpi_result_text(const char* text)            { _result_text(text); }
int         HwuconVhpi_handle_new(void* object, int kind)       { return _handle_new(object, kind); }
void*       HwuconVhpi_object(int h, int kind)                  { return _object(h, kind); }
void        HwuconVhpi_handle_free(int h)                       { _handle_free(h); }
void        HwuconVhpi_handles_free(int kind)
{ int h; for(h = 1; h < HANDLE_MAX; ++h) if( handle_kind[h] == kind ) _handle_free(h); }
