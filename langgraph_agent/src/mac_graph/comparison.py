"""Compare paired golden reports without treating missing cases as passes."""
import json
import sys
from pathlib import Path

HERE = Path("evals")


def index(report, ids):
    rows = {row["id"]: row for row in report["cases"]}
    if set(rows) != set(ids) or len(rows) != len(report["cases"]):
        raise ValueError("Missing, duplicate or unknown case IDs")
    if any(type(row["passed"]) is not bool for row in rows.values()):
        raise ValueError("Every case requires a Boolean verdict")
    return rows


def compare(before, after, ids):
    a, b = index(before, ids), index(after, ids)
    changes = {}
    for key in ids:
        if any(r[key]["outcome"] == "infrastructure error" for r in (a, b)):
            changes[key] = "inconclusive"
        else:
            changes[key] = {(True, False): "regression", (False, True): "recovery",
                            (True, True): "both pass", (False, False): "both fail"}[
                                a[key]["passed"], b[key]["passed"]]
    return changes


if __name__ == "__main__":
    ids = [case["id"] for case in json.loads((HERE / "golden.json").read_text())]
    baseline, candidate = [json.loads(Path(p).read_text()) for p in sys.argv[1:]]
    print(baseline["model"], "->", candidate["model"])
    changes = compare(baseline, candidate, ids)
    for key, change in changes.items():
        print(f"{key}: {change}")
    sys.exit(int(any(v in {"regression", "inconclusive"} for v in changes.values())))
