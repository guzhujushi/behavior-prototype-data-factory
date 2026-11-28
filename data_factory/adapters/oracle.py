"""Only the repository-owned two-function oracle is executable in this preparation."""
from pathlib import Path

from behavior_proto import lower
from tests.measure_validator import independent_test

ROOT = Path(__file__).resolve().parents[2]


def fixture_oracle(bundle):
    source = (ROOT / "examples/roundtrip.py").read_text()
    result, observation = independent_test(source, lower(bundle, assume_annotations=True))
    return {"mode": "synthetic-fixture", "result": result, "observation": observation,
            "oracle": "tests/differential_worker.py", "domain": "fixed choose/tally cases",
            "runtime_final": "UNKNOWN"}
