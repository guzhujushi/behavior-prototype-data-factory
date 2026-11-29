def order_total(amounts: list[int]) -> int:
    total = 0
    for item in amounts:
        total = total + item
    if total < 0:
        return 0
    return total
