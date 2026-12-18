"""Score payments, explain each prediction and separately flag behavioral rules."""

from functools import lru_cache
from threading import Lock

import numpy as np
import shap
from xgboost import DMatrix

from .features import FEATURES, build_features
from .training import train


_training_lock = Lock()
_trained = lru_cache(maxsize=1)(train)


def models():
    # Concurrent first requests should share one training run.
    with _training_lock:
        return _trained()


def model_info():
    return models()[2]


def check_rules(features):
    amount, transfers, recipients, new, late, ratio = features
    rules = []
    if amount >= 100000:
        rules.append({"name": "Large transfer", "detail": f"INR {amount:,.2f} meets the INR 100,000 threshold."})
    if transfers >= 3:
        rules.append({"name": "Rapid transfers", "detail": f"{transfers} earlier payments in the past hour."})
    if recipients >= 3:
        rules.append({"name": "Multiple recipients", "detail": f"{recipients} distinct recipients in the past hour."})
    if new and amount >= 25000:
        rules.append({"name": "New beneficiary", "detail": "First observed payment to this recipient, at least INR 25,000."})
    if late:
        rules.append({"name": "Late hours", "detail": "Sent between midnight and 06:00 IST."})
    if ratio >= 4:
        rules.append({"name": "Amount spike", "detail": f"{ratio:.1f} times the sender's previous average."})
    return rules


def display_values(features):
    amount, transfers, recipients, new, late, ratio = features
    return [
        f"INR {amount:,.2f}", str(transfers), str(recipients),
        "Yes" if new else "No", "Yes" if late else "No",
        f"{ratio:.2f}x" if ratio else "No prior payments",
    ]


def analyze(rows):
    if not rows:
        return []
    model, baseline, _ = models()
    features = build_features(rows)
    matrix = np.asarray(features, dtype=np.float32)
    scores = model.predict_proba(matrix)[:, 1]
    baseline_scores = baseline.predict_proba(matrix)[:, 1]

    # XGBoost's native TreeSHAP returns one contribution per feature plus the
    # bias term. The sum is the model's raw margin, measured in log-odds.
    raw = model.get_booster().predict(DMatrix(matrix, nthread=1), pred_contribs=True)
    explanation = shap.Explanation(
        values=raw[:, :-1], base_values=raw[:, -1],
        data=matrix, feature_names=list(FEATURES),
    )
    results = []
    for index, values in enumerate(features):
        effects = [
            {"feature": name, "value": value, "impact": round(float(impact), 6)}
            for name, value, impact in zip(FEATURES, display_values(values), explanation.values[index])
        ]
        effects.sort(key=lambda item: abs(item["impact"]), reverse=True)
        results.append({
            "score": round(float(scores[index]) * 100, 2),
            "baseline_score": round(float(baseline_scores[index]) * 100, 2),
            "rules": check_rules(values),
            "explanations": effects,
            "base_value": round(float(explanation.base_values[index]), 6),
        })
    return results
