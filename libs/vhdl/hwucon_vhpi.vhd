-- SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
-- _____________________________________________________________________________
--
-- PURPOSE: How a text comes back from the C glue of the parser
--          ('hwucon_vhpi.c'): the C call leaves it, 'result' fetches it.
--          COPIED from fschaef/hwut, 26c94baf, 'hwut_vhpi.vhd', the part the
--          parser needs, and RENAMED: a test holds hwut's package and this
--          one.
-- _____________________________________________________________________________
package hwucon_vhpi is
    impure function result return string;
end package;

package body hwucon_vhpi is
    impure function hwucon_vhpi_result_n return integer;
    attribute foreign of hwucon_vhpi_result_n : function is "VHPIDIRECT libhwut_vhdl.so hwucon_vhpi_result_n";
    impure function hwucon_vhpi_result_n return integer is
    begin assert false severity failure; return 0; end function;

    procedure hwucon_vhpi_result_get(text : inout string);
    attribute foreign of hwucon_vhpi_result_get : procedure is "VHPIDIRECT libhwut_vhdl.so hwucon_vhpi_result_get";
    procedure hwucon_vhpi_result_get(text : inout string) is
    begin assert false severity failure; end procedure;

    impure function result return string is
        -- RETURN: string, the text the last C call of the parser left as its
        --         result -- of its own length, "" for none.
        variable text : string(1 to hwucon_vhpi_result_n);
    begin
        hwucon_vhpi_result_get(text);
        return text;
    end function;
end package body;
