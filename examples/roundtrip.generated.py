def choose(n, divisor):
    if n:
        return n and 12 // divisor or -3
    return n and 12 // divisor

def tally(items):
    total = 0
    for item in items:
        total = total + item
    return total
