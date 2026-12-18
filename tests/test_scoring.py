from datetime import datetime, timedelta, timezone
from math import exp

import pytest

from backend.features import FEATURES, build_features
from backend.scoring import analyze, model_info


def payment(minute, receiver, amount):
    return {
        "id": f"{receiver}-{minute}",
        "timestamp": datetime(2025, 5, 1, 9, tzinfo=timezone.utc) + timedelta(minutes=minute),
        "sender": "A", "receiver": receiver, "amount": amount,
    }


def test_out_of_order_rows_only_use_earlier_payments():
    rows = [payment(61, "B", 1000), payment(1, "B", 50), payment(0, "B", 150), payment(1, "C", 100)]
    latest, second, first, same_time = build_features(rows)
    assert first == (150, 0, 0, True, False, 0)
    assert second[1:4] == (1, 1, False)
    assert same_time[1:4] == (1, 1, True)
    assert latest == (1000, 2, 2, False, False, 10)


def test_predictions_explained_by_signed_tree_shap():
    rows = [payment(i, f"account-{i}", 1000) for i in range(4)]
    rows.append(payment(4, "new", 200000))
    results = analyze(rows)
    assert results[-1]["score"] > results[0]["score"]
    assert {rule["name"] for rule in results[-1]["rules"]} >= {
        "Rapid transfers", "Amount spike", "New beneficiary", "Multiple recipients",
    }
    for result in results:
        effects = result["explanations"]
        assert {effect["feature"] for effect in effects} == set(FEATURES)
        margin = result["base_value"] + sum(effect["impact"] for effect in effects)
        assert 100 / (1 + exp(-margin)) == pytest.approx(result["score"], abs=0.01)
        assert 0 <= result["baseline_score"] <= 100


def test_late_hours_use_indian_local_clock():
    # 18:30 UTC is midnight in India. The late-hours window ends at 06:00 IST.
    late = payment(570, "B", 1000)
    morning = payment(930, "B", 1000)
    first, second = analyze([late, morning])
    assert [rule["name"] for rule in first["rules"]] == ["Late hours"]
    assert second["rules"] == []


def test_out_of_time_metrics_cover_both_models():
    info = model_info()
    assert info["train_count"] > info["test_count"] > info["review_count"] > 0
    for name in ("xgboost", "baseline"):
        assert 0 < info["metrics"][name]["precision"] <= 1
        assert 0 < info["metrics"][name]["recall"] <= 1
