import pytest
from mac_graph.comparison import compare


def report(**cases):
    return {"cases": [{"id": key, "passed": passed, "outcome": "done"}
                      for key, passed in cases.items()]}


def test_equal_totals_can_hide_a_regression():
    changes = compare(report(a=True, b=False), report(b=True, a=False), ["a", "b"])
    assert changes == {"a": "regression", "b": "recovery"}


def test_missing_case_is_invalid():
    with pytest.raises(ValueError):
        compare(report(a=True), report(), ["a"])


def test_outage_is_inconclusive():
    after = report(a=False)
    after["cases"][0]["outcome"] = "infrastructure error"
    assert compare(report(a=True), after, ["a"]) == {"a": "inconclusive"}
