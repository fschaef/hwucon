/* SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: ONE BUILD OF THE PARSER, for 'test-tailored.c': the Makefile
 *          compiles this file once per set of switches, the parser within,
 *          and leaves one name of each visible, 'tailored_<BUILD>'. Needs no
 *          part that a switch may have taken.
 * _____________________________________________________________________________
 */
#include "../hwucon.c"
#include "tailored.h"
#include <stdio.h>

#define JOINED_(A, B) A##B
#define JOINED(A, B)  JOINED_(A, B)

typedef struct { char* text; size_t n, size; } Out;

static void
say(Out* out, const char* format, ...)
/* RETURN: nothing; the formatted text stands at the end of 'out'.          */
{
    va_list arg;
    int     n;
    va_start(arg, format); n = vsnprintf(NULL, 0, format, arg); va_end(arg);
    if( out->n + (size_t)n + 1 > out->size ) {
        out->size = 2 * (out->n + (size_t)n + 1);
        out->text = realloc(out->text, out->size);
    }
    va_start(arg, format); vsnprintf(out->text + out->n, (size_t)n + 1, format, arg); va_end(arg);
    out->n += (size_t)n;
}

static void
say_node(Out* out, const HwuconNode* node)
/* RETURN: nothing; the values below 'node', no places: '{ a: 1, b: [ "x" ] }'. */
{
    size_t i;
    if( node->kind == HWUCON_LIST ) {
        say(out, "[ ");
        for(i = 0; i < node->item_n; ++i) { say_node(out, node->item[i]); say(out, " "); }
        say(out, "]");
    } else if( node->kind == HWUCON_OBJECT ) {
        say(out, "{ ");
        for(i = 0; i < node->entry_n; ++i) { say(out, "%s: ", node->entry[i].key); say_node(out, node->entry[i].node); say(out, " "); }
        say(out, "}");
    } else switch( node->value_kind ) {
    case HWUCON_NULL:  say(out, "null"); break;
    case HWUCON_BOOL:  say(out, node->value.b ? "true" : "false"); break;
    case HWUCON_INT:   say(out, "%lld", (long long)node->value.i); break;
#   if HWUCON_FLOATS
    case HWUCON_FLOAT: say(out, "%.6gf", (double)node->value.f); break;
#   endif
#   if HWUCON_STRINGS
    case HWUCON_STR:   say(out, "\"%s\"", node->value.s); break;
#   endif
    default:           say(out, "?"); break;
    }
}

void
JOINED(tailored_, BUILD)(const char* text, Tailored* result)
/* RETURN: nothing; '*result' is what this build reads of 'text'; the caller
 *         gives back its two texts.                                        */
{
    HwuconFaultList fault;
    HwuconNode*     document;
    Out             tree = { NULL, 0, 0 }, said = { NULL, 0, 0 };
    size_t          i;
    HwuconFaultList_init(&fault);
    document = Hwucon_parse(text, strlen(text), "text", &fault, NULL);
    say_node(&tree, document);
    say(&said, "%s", "");
    result->refused_n = 0; result->fault_n = (int)fault.n;
    for(i = 0; i < fault.n; ++i) {
        const HwuconFault* f = &fault.fault[i];
        result->refused_n += f->kind == HWUCON_REFUSED;
        say(&said, "%d:%d %s%s%s\n", f->position.line, f->position.column,
            f->kind == HWUCON_SYNTAX ? "SYNTAX" : f->kind == HWUCON_REFUSED ? "REFUSED" : "READING",
            *f->message ? ": " : "", f->message);
    }
    result->tree = tree.text; result->fault = said.text;
    HwuconNode_free(document);
    HwuconFaultList_free(&fault);
}
