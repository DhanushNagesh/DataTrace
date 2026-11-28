import pytest

from datatrace.eval_classifiers import allocate, class_metrics, wilson, with_ci


def test_allocate_is_proportional_with_a_floor_of_one():
    alloc = allocate(10, {"greenhouse": 900, "ashby": 90, "rippling": 10})
    assert sum(alloc.values()) == 10
    assert alloc["rippling"] == 1
    assert alloc["greenhouse"] > alloc["ashby"]


def test_class_metrics_weight_rows_by_inverse_sampling_rate():
    # One correct engineering row standing for 9 postings, one miss standing for 1.
    rows = [
        {"t": "engineering", "p": "engineering", "weight": 9.0},
        {"t": "product", "p": "engineering", "weight": 1.0},
    ]
    m = class_metrics(rows, "t", "p", ["engineering", "product"])
    assert m["precision:engineering"] == pytest.approx(0.9)
    assert m["recall:product"] == 0
    assert m["precision:product"] is None


def test_perfect_score_falls_back_to_wilson_interval():
    lo, hi = wilson(10, 10)
    assert 0.70 < lo < 0.75 and hi == pytest.approx(1.0)
    assert with_ci(1.0, (1.0, 1.0), 10, 10) == "100% (72%–100%†)"
    assert with_ci(0.8, (0.6, 0.95), 8, 10) == "80% (60%–95%)"
