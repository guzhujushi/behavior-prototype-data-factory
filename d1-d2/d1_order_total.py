"""D1 reference implementation: order total over exact integer amounts.

Only uses seed Primitives that already exist in
behavior_proto/data/primitives.json:
  - list.int_sum        : Sum all items of an exact integer list
  - int.clamp_nonnegative : Clamp a negative integer to zero

No new Primitive is invented for this task.
"""


def order_total(amounts: list[int]) -> int:
    total = sum(amounts)
    if total < 0:
        total = 0
    return total
