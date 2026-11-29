def contains_sku(sku: str, skus: list[str]) -> bool:
    for candidate in skus:
        if candidate == sku:
            return True
    return False
