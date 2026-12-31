/* SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
 * _____________________________________________________________________________
 *
 * PURPOSE: THE PLUMBING OF THE VHPIDIRECT GLUE of 'hwucon_vhpi.c': how a VHDL
 *          string arrives, how a text goes back, and the table of handles.
 *          Copied from hwut's 'hwut_vhpi.h' and renamed.
 * _____________________________________________________________________________
 */
#ifndef HWUCON_VHPI_H
#define HWUCON_VHPI_H
#include <stdint.h>

typedef struct { int32_t left, right; int8_t direction; int32_t length; } HwuconVhpi_Bounds;
typedef struct { char* base; HwuconVhpi_Bounds* bounds; } HwuconVhpi_String;

const char* HwuconVhpi_text(int slot, const HwuconVhpi_String* s);
/* RETURN: the characters of 's', NUL-terminated, in argument slot 'slot'
 *         (0..7) -- valid until the slot is used again.                    */
void        HwuconVhpi_result_text(const char* text);
/* RETURN: nothing; 'text' (NULL: the empty text) is the result VHDL fetches. */
int         HwuconVhpi_handle_new(void* object, int kind);
/* RETURN: a handle > 0 for 'object'; 0 where the table is full. 'kind' is
 *         the caller's number for what the object is, below 100 in
 *         'hwut_vhpi.c'.                                                   */
void*       HwuconVhpi_object(int h, int kind);
/* RETURN: the object of handle 'h' if it is one of 'kind'; NULL, else.     */
void        HwuconVhpi_handle_free(int h);
/* RETURN: nothing; handle 'h' names no object.                             */
void        HwuconVhpi_handles_free(int kind);
/* RETURN: nothing; no handle names an object of 'kind' any more.          */

#endif
