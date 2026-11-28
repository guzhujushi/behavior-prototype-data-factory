def mutate() -> list[int]:
    a = []
    b = a
    b.append(1)
    b = [2]
    return a
