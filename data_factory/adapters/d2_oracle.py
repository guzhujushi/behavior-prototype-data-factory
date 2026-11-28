"""Independent expectations for the repository-authored D2 case study."""

CASES = (
    ("pending", (True, "cancelled")),
    ("paid", (True, "cancelled")),
    ("shipped", (False, "shipped")),
    ("delivered", (False, "delivered")),
    ("cancelled", (False, "cancelled")),
    ("unrecognized", (False, "unrecognized")),
)


def check_cancellation(cancel):
    results = []
    for status, expected in CASES:
        actual = cancel(status)
        results.append({"input": status, "expected": list(expected), "observed": list(actual),
                        "status": "PASS" if actual == expected else "FAIL"})
    return {"status": "PASS" if all(result["status"] == "PASS" for result in results) else "FAIL",
            "cases": results}
