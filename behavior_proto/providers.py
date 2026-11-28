"""Seed providers with exact builtin input domains declared in the L0 catalog."""
import operator

IMPLEMENTATIONS = {
    "int.clamp_nonnegative": lambda value: max(0, value),
    "int.absolute": abs,
    "int.increment": lambda value: value + 1,
    "str.strip": str.strip,
    "str.upper": str.upper,
    "str.length": len,
    "int.to_text": str,
    "list.int_count": len,
    "list.int_sum": sum,
    "int.checked_divide": operator.floordiv,
}
