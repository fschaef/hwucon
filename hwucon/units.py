"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: QUANTITIES WITH UNITS IN A SPEC (README section 19, H-102):

             speed: "quantity(km/s): this > 1 c"

         The text states '"3e8 m/s"', the program gets the number 300000.0,
         in km/s. A law compares and calculates with the units.

WHAT READS THEM IS 'pint', which is not part of this package: 'pip install
"hwucon[units]"'. It is asked for when a spec names a unit, not before; where
it is missing, the spec has a fault that says so.

WHICH UNITS THERE ARE, and how each is spelled, is hwut's decision and the
same there ('hwut/auxiliary/units.py'; its RATIONALE, E-191 to E-206): pint's
own, with information as a dimension, 'kb', 'Mb', 'Gb' as bits, and a few
added. It calculates as physics does, and converts nothing in silence.
______________________________________________________________________________
"""
import functools
import keyword
import math
import re

#  'quantity(time)': a name for a dimension, and the unit its numbers are in.
UNIT_TYPE_DB = {
    "acceleration": "m/s**2",  "amount":      "mol",      "angle":      "radian",
    "area":         "m**2",    "capacitance": "F",        "charge":     "C",
    "current":      "A",       "data":        "byte",     "density":    "kg/m**3",
    "energy":       "J",       "force":       "N",        "frequency":  "Hz",
    "genetic_distance": "cM",  "inductance":  "H",        "length":     "m",
    "luminosity":   "cd",      "mass":        "kg",       "power":      "W",
    "pressure":     "Pa",      "resistance":  "ohm",      "sequence_length": "bp",
    "speed":        "m/s",     "temperature": "K",
    "temperature_difference": "delta_degC",               "time":       "s",
    "voltage":      "V",       "volume":      "m**3",
}

_PART_SRC    = r"[A-Za-zµμΩ°%s][A-Za-z0-9µμΩ°%s_]*(?:(?:\*\*|\^)-?\d+)?"
_NUMERAL_SRC = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?![eE][-+]?\d)"
#  IN A TEXT '%' is a unit; in a law it calculates.
_TEXT_UNIT_SRC = r"%s(?:[/*]%s)*" % ((_PART_SRC % ("%", "%"),) * 2)
_LAW_UNIT_SRC  = r"%s(?:[/*]%s)*" % ((_PART_SRC % ("", ""),) * 2)
_TEXT_RE    = re.compile(r"([-+]?%s)\s*(%s)" % (_NUMERAL_SRC, _TEXT_UNIT_SRC))
_LITERAL_RE = re.compile(r"""(?P<string>'[^']*'|"[^"]*")|(?<![\w.])(?P<numeral>%s)"""
                         r"(?P<gap>\s*)(?P<unit>%s)" % (_NUMERAL_SRC, _LAW_UNIT_SRC))
_CALL_RE    = re.compile(r"quantity\('([^']*)'\)")

#  TWO VALUES THAT A CONVERSION ALONE SETS APART ARE EQUAL: 300 us are
#  0.00029999999999999997 s.
_ROUNDING = 1e-12


class UnitError(TypeError):
    """Two things that do not go together by their units."""


class Nothing(int):
    """The sum of an empty list: a zero that goes with every unit."""


class Quantity(float):
    """What a program gets for a 'quantity(km/s)': the number, in that unit.
    'unit' is its name, 'stated' what stands in the text: '3e8 m/s'."""
    __slots__ = ("unit", "stated")

    def __new__(cls, value, unit="", stated=""):
        """RETURN: Quantity, the number 'value'."""
        result = super().__new__(cls, value)
        result.unit, result.stated = unit, stated
        return result


# --- the units --------------------------------------------------------------

#  WHERE THE REGISTRY DIFFERS FROM PINT'S: (pattern, replacement, the line),
#  each found once in pint's 'default_en.txt'.
_CHANGE_TUPLE = (
    (r"(?m)^(\s*)bit\s*=\s*\[\]",                r"\1bit = [information]", "'bit'"),
    (r"(?m)^(\s*point\s*=.*?)\s*=\s*bp\s*$",     r"\1", "the point, 'bp'"),
    (r"(?m)^(\s*gilbert\s*=.*?)\s*=\s*Gb\s*$",   r"\1", "the gilbert, 'Gb'"),
)
_ADDED = """
base_pair = [sequence_length] = bp
morgan = [genetic_distance]
centimorgan = 0.01 * morgan = cM
kilobit = 1e3 * bit = kb
megabit = 1e6 * bit = Mb
gigabit = 1e9 * bit = Gb
ppb = 1e-9
pood = 16.3804964 * kilogram
euro           = [currency_EUR] = EUR
us_dollar      = [currency_USD] = USD
pound_sterling = [currency_GBP] = GBP
swiss_franc    = [currency_CHF] = CHF
yen            = [currency_JPY] = JPY
"""


@functools.lru_cache(maxsize=1)
def _registry():
    """
    RETURN: [0] pint.UnitRegistry, the one that knows the units; None, there
                is none.
            [1] str, why not, and what to do; None, there is one.
    """
    try: import pint
    except ImportError:
        return None, "a unit needs the Python module 'pint' => pip install \"hwucon[units]\""
    import os
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory(prefix="hwucon_units_") as target:
        source = os.path.dirname(pint.__file__)
        for name in os.listdir(source):              # 'default_en.txt' imports others
            if name.endswith(".txt"): shutil.copy(os.path.join(source, name), target)
        path = os.path.join(target, "default_en.txt")
        with open(path, encoding="utf-8") as stream: text = stream.read()
        for pattern, replacement, what in _CHANGE_TUPLE:
            text, n = re.subn(pattern, replacement, text)
            if n != 1:
                return None, "pint %s does not define %s as expected => pint 0.24 to 0.26" \
                             % (pint.__version__, what)
        with open(path, "w", encoding="utf-8") as stream: stream.write(text + _ADDED)
        registry = pint.UnitRegistry(path, autoconvert_offset_to_baseunit=False)
        registry.Unit("m")                           # read now, while the files stand
    return registry, None


@functools.lru_cache(maxsize=4096)
def _unit(name):
    """RETURN: pint.Unit, the one of that 'name'; None, there is none."""
    try: return _registry()[0].Unit(name)
    except Exception: return None                    # pint raises what it likes


def unit_of(name):
    """
    RETURN: [0] str, the unit that 'quantity(<name>)' gives its numbers in:
                'name' itself, or that of the type it names; None, a fault.
            [1] str, the fault; None, there is none.
    """
    name = name.strip()
    registry, why = _registry()
    if registry is None: return None, why
    if name in UNIT_TYPE_DB: return UNIT_TYPE_DB[name], None
    if re.fullmatch(_TEXT_UNIT_SRC, name) and _unit(name) is not None: return name, None
    return None, "'%s' is no unit => quantity(km/s), or a type: %s" \
                 % (name, ", ".join("quantity(%s)" % each for each in ("time", "length", "data")))


@functools.lru_cache(maxsize=4096)
def _measure(text):
    """RETURN: pint.Quantity, what 'text' states: '3e8 m/s', '5ms'; None, it
    is no number with its unit."""
    match = _TEXT_RE.fullmatch(text.strip())
    unit  = match and _unit(match.group(2))
    return _registry()[0].Quantity(float(match.group(1)), unit) if unit is not None else None


def quantity(text, unit):
    """
    RETURN: Quantity, what 'text' states, in the 'unit'.
            None, it states no number with a unit, or one of another
                  dimension: '3 kg' where the unit is 'km/s'; or a difference
                  of temperatures for a temperature, '5 delta_degC' for 'K'.
    """
    measure, own = _measure(text), _unit(unit)
    if measure is None or measure.dimensionality != own.dimensionality \
       or _difference_f(measure.units) and not _difference_f(own): return None
    try: value = measure.to(own).magnitude
    except Exception: return None
    #  A CONVERSION'S ROUNDING IS NOT THE PROGRAM'S: 300 us are 0.0003 s, and
    #  280 K, where a zero lies between, 6.85 degC.
    digit_n = 12 if own.dimensionality == _unit("K").dimensionality else 15
    return Quantity(value if measure.units == own else float("%.*g" % (digit_n, value)),
                    unit, text)


def _difference_f(unit):
    """RETURN: bool, True where 'unit' is that of a temperature difference."""
    return str(unit).startswith("delta_")


# --- in a law ---------------------------------------------------------------

def _no_unit_f(gap, word):
    """RETURN: bool, True where the 'word' behind a numeral, 'gap' between
    them, is the language's own: '5 in', '0x1F', '5j'."""
    return keyword.iskeyword(re.match(r"\w*", word).group()) \
           or not gap and re.match(r"[xXoObB]\d|[jJ]\Z", word) is not None


def with_units(text):
    """
    RETURN: [0] str, the law 'text' with each quantity as a call: 'this > 1 c'
                -> "this > quantity('1 c')"; None, a fault.
            [1] str, the fault; None, there is none.
    """
    why_list = []
    def called(match):
        """RETURN: str, what stands for the 'match'."""
        numeral, gap, unit = match.group("numeral"), match.group("gap"), match.group("unit")
        if numeral is None or _no_unit_f(gap, unit): return match.group()
        if _registry()[0] is None:
            why_list.append(_registry()[1])
            return match.group()
        #  THE LONGEST UNIT; what is behind it is the law's: '2 m*len(this)'.
        rest = ""
        while _unit(unit) is None or text[match.end():match.end() + 1] == "(" and not rest:
            cut = max(unit.rfind("*"), unit.rfind("/"))
            while cut > 0 and unit[cut - 1] == "*": cut -= 1
            if cut <= 0:
                why_list.append("'%s' is no unit" % match.group("unit"))
                return match.group()
            unit, rest = unit[:cut], unit[cut:] + rest
        return "quantity('%s %s')%s" % (numeral, unit, rest)
    source = _LITERAL_RE.sub(called, text)
    return (None, why_list[0]) if why_list else (source, None)


def as_written(source):
    """RETURN: str, the law 'source' as its author wrote it: "quantity('1 c')"
    -> '1 c'."""
    return _CALL_RE.sub(r"\1", source)


def literal(text):
    """RETURN: pint.Quantity, the one that 'text' states.
    RAISES: UnitError, it states none."""
    measure = _measure(text) if isinstance(text, str) and _registry()[0] else None
    if measure is None: raise UnitError("%r is no quantity" % (text,))
    return measure


def _pint_f(value):
    """RETURN: bool, True where 'value' is a quantity that was calculated."""
    return hasattr(value, "magnitude") and hasattr(value, "units")


def quantity_f(*value_list):
    """RETURN: bool, True where one of the values is a quantity, or a list that
    holds one."""
    return any(isinstance(each, Quantity) or _pint_f(each)
               or isinstance(each, (tuple, list)) and quantity_f(*each) for each in value_list)


def _lifted(value, other=None):
    """RETURN: pint.Quantity, 'value' to calculate with: a quantity as it was
    stated, a number as one without a unit.
    RAISES: UnitError, it is neither."""
    if _pint_f(value):              return value
    if isinstance(value, Quantity): return _measure(value.stated)
    if isinstance(value, Nothing):  return _registry()[0].Quantity(0.0, other and other.units or "")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _registry()[0].Quantity(value, "")
    raise UnitError("%s is no quantity" % said(value))


def _pair(left, right):
    """RETURN: tuple of two pint.Quantity. RAISES: UnitError, one is none."""
    left  = _lifted(left, None if isinstance(right, Nothing) else
                          _lifted(right) if isinstance(left, Nothing) else None)
    return left, _lifted(right, left)


def said(value):
    """RETURN: str, 'value' as a law or a text writes it."""
    if isinstance(value, Quantity): return value.stated
    if _pint_f(value):
        number = "%.15g" % value.magnitude
        return "%s %s" % (number, format(value.units, "~").replace(" ", "")) \
               if str(value.units) != "dimensionless" else number
    return repr(value)


def _refused(left, right, error):
    """RETURN: UnitError, why 'left' and 'right' do not go together."""
    if type(error).__name__ == "OffsetUnitCalculusError":
        return UnitError("a temperature is not calculated with => a difference, "
                         "in delta_degC, or K")
    if any(each.dimensionless and str(each.units) == "dimensionless" for each in (left, right)):
        return UnitError("a number without a unit meets a quantity => write its unit")
    return UnitError("%s and %s do not go together"
                     % tuple(format(each.units, "~").replace(" ", "") for each in (left, right)))


def aligned(left, right):
    """RETURN: tuple of two float, both in the unit of 'left': they compare as
    the quantities do.
    RAISES: UnitError, they do not compare."""
    left, right = _pair(left, right)
    try:
        if left.units == right.units: return left.magnitude, right.magnitude
        if math.isclose(left.to_root_units().magnitude, right.to_root_units().magnitude,
                        rel_tol=_ROUNDING) and left.dimensionality == right.dimensionality:
            right.to(left.units)
            return left.magnitude, left.magnitude
        return left.magnitude, right.to(left.units).magnitude
    except Exception as error: raise _refused(left, right, error) from None


def same(left, right):
    """RETURN: bool, True where both are the same quantity, or lists of the
    same. RAISES: UnitError, they do not compare."""
    if isinstance(left, (tuple, list)) or isinstance(right, (tuple, list)):
        return isinstance(left, (tuple, list)) and isinstance(right, (tuple, list)) \
               and len(left) == len(right) and all(map(same, left, right))
    left, right = aligned(left, right)
    return left == right


def calculated(function, left, right):
    """RETURN: pint.Quantity, what the 'function' of two values comes to.
    RAISES: UnitError, they do not go together."""
    left, right = _pair(left, right)
    try: return function(left, right)
    except ArithmeticError: raise
    except Exception as error: raise _refused(left, right, error) from None


def power(value, exponent):
    """RETURN: pint.Quantity, 'value' to the 'exponent', a plain number.
    RAISES: UnitError, it is none, or 'value' is a temperature."""
    if quantity_f(exponent): raise UnitError("an exponent has no unit")
    value = _lifted(value)
    try: return value ** exponent
    except ArithmeticError: raise
    except Exception as error: raise _refused(value, value, error) from None


def negative(value):
    """RETURN: pint.Quantity, '-value'."""
    return -_lifted(value)


def _listed(argument_list):
    """RETURN: list, the values that a function is given: one by one, or as
    the one list."""
    if len(argument_list) == 1 and isinstance(argument_list[0], (tuple, list)):
        return list(argument_list[0])
    return list(argument_list)


def _ordered(argument_list):
    """RETURN: list, the values by size. RAISES: UnitError, they do not
    compare."""
    item_list = _listed(argument_list)
    return sorted(item_list, key=lambda each: aligned(item_list[0], each)[1])


#  THE FUNCTIONS OF A LAW THAT TAKE QUANTITIES, and give one.
FUNCTION_DB = {
    "abs":    lambda value: abs(_lifted(value)),
    "round":  lambda value, digit_n=0: round(_lifted(value), digit_n),
    "sqrt":   lambda value: power(value, 0.5),
    "min":    lambda *argument_list: _ordered(argument_list)[0],
    "max":    lambda *argument_list: _ordered(argument_list)[-1],
    "sorted": lambda *argument_list: tuple(_ordered(argument_list)),
    "sum":    lambda item_list: functools.reduce(
                  lambda a, b: calculated(lambda x, y: x + y, a, b), item_list),
}


def function_of(name):
    """RETURN: function, the one of that 'name' that takes quantities.
    RAISES: UnitError, there is none."""
    if name in FUNCTION_DB: return FUNCTION_DB[name]
    raise UnitError("'%s' takes no quantity => %s" % (name, ", ".join(FUNCTION_DB)))


def plain_number(value):
    """RETURN: object, what a function of the program is given for 'value':
    for a quantity that was calculated the number, in the unit it has."""
    return float(value.magnitude) if _pint_f(value) else value
