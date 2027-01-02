"""SPDX-License: MIT; Project HWUT; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: WHAT HWUCON OFFERS A PROGRAM. The names below are the contract;
         whoever uses HWUCON takes them from here, the package, and from no
         module inside it. A name that is not listed may change without a
         word.

         hwut takes ten of them, through its one door
         'hwut/auxiliary/hwucon_facade.py'. The page 'TEST/test-contract.py'
         holds the list and holds hwut to it: a name hwut needs cannot go
         unnoticed, and hwut cannot reach past the list.

    reading     parse -- a text, bytes or a stream; nothing else reads
    the tree    ObjectNode, Entry, ScalarNode, ListNode, Position
    its keys    key_text, key_place, path_written
    givens      givens, symbol_table
    a value     as_unsigned64
    a spec      parse_spec -- what a text may hold, said in a text (README
                section 19); Spec, SpecFault, place_of, UNASKED; Quantity,
                the number that a 'quantity(km/s)' gives
______________________________________________________________________________
"""
from .parser import (parse,
                     ObjectNode, Entry, ScalarNode, ListNode, Position,
                     key_text, key_place, path_written,
                     givens, symbol_table,
                     as_unsigned64)
from .spec   import parse_spec, Spec, SpecFault, place_of, UNASKED
from .units  import Quantity

__all__ = ["parse",
           "ObjectNode", "Entry", "ScalarNode", "ListNode", "Position",
           "key_text", "key_place", "path_written",
           "givens", "symbol_table",
           "as_unsigned64",
           "parse_spec", "Spec", "SpecFault", "place_of", "UNASKED", "Quantity"]
