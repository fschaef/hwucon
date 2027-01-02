/* SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 *
 * THE BUILDS that 'test-tailored.c' compares; their switches stand in the
 * Makefile, 'FLAGS_<BUILD>'.                                               */
#ifndef TAILORED_H
#define TAILORED_H

typedef struct {
    char* tree;                      /* the values, no places               */
    char* fault;                     /* a line per fault                    */
    int   fault_n, refused_n;        /* of them, those of a form left out   */
} Tailored;

#define TAILORED_BUILDS(X) \
    X(whole)       X(variants)  X(tables)    X(strings)   X(templates)  X(expressions) \
    X(joins)       X(long_texts) X(floats)   X(roman)     X(utf16)      X(positions)   \
    X(fault_texts) X(stream)    X(repr)      X(all)       X(int32)      X(int16)       \
    X(int8)        X(float32)   X(device)    X(own)

#define TAILORED_DECLARED(NAME) void tailored_##NAME(const char* text, Tailored* result);
TAILORED_BUILDS(TAILORED_DECLARED)
#undef TAILORED_DECLARED
#endif
