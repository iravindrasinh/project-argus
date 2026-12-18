"""Reproducible fictional transactions, training and an out-of-time evaluation."""

from datetime import datetime, timedelta
from random import Random

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from .features import FEATURES, INDIA, build_features


def training_payments():
    """Simulate two overlapping kinds of activity, including ordinary busy days."""
    rng = Random(42)
    start = datetime(2025, 1, 1, tzinfo=INDIA)
    rows = []
    for sender in range(80):
        normal_amount = rng.uniform(500, 14000)
        for day in range(40):
            review = rng.random() < 0.09
            late = rng.random() < (0.38 if review else 0.055)
            hour = rng.randrange(5) if late else rng.randrange(6, 23)
            first = start + timedelta(days=day, hours=hour, minutes=rng.randrange(30))
            count = rng.randint(1, 7) if review else rng.choice([1, 1, 1, 1, 2, 2, 3, 5])
            for offset in range(count):
                new = rng.random() < (0.72 if review else 0.15)
                receiver = f"new-{len(rows)}" if new else f"regular-{rng.randrange(5)}"
                multiplier = rng.lognormvariate(1.5 if review else 0, 1.05)
                rows.append({
                    "timestamp": first + timedelta(minutes=offset * 5),
                    "sender": sender,
                    "receiver": receiver,
                    "amount": round(normal_amount * multiplier, 2),
                    "review": int(review),
                })
    return sorted(rows, key=lambda row: row["timestamp"])


def evaluate(model, features, labels):
    scores = model.predict_proba(features)[:, 1]
    alerts = scores >= 0.5
    return {
        "precision": round(float(precision_score(labels, alerts)), 4),
        "recall": round(float(recall_score(labels, alerts)), 4),
        "f1": round(float(f1_score(labels, alerts)), 4),
        "roc_auc": round(float(roc_auc_score(labels, scores)), 4),
    }


def train():
    rows = training_payments()
    cutoff = rows[0]["timestamp"].date() + timedelta(days=32)
    split = sum(row["timestamp"].date() < cutoff for row in rows)
    features = np.asarray(build_features(rows), dtype=np.float32)
    labels = np.array([row["review"] for row in rows])
    baseline = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))
    model = XGBClassifier(
        n_estimators=75, max_depth=4, learning_rate=0.08, min_child_weight=5,
        random_state=42, n_jobs=1, tree_method="hist",
    )
    metrics = {}
    for name, estimator in [("baseline", baseline), ("xgboost", model)]:
        estimator.fit(features[:split], labels[:split])
        metrics[name] = evaluate(estimator, features[split:], labels[split:])

    info = {
        "model": "XGBoost",
        "baseline": "Logistic regression",
        "dataset": "Synthetic payments, first 32 days for training and final 8 days for testing",
        "train_count": split,
        "test_count": len(rows) - split,
        "review_count": int(labels[split:].sum()),
        "threshold": 0.5,
        "features": list(FEATURES),
        "metrics": metrics,
    }
    return model, baseline, info
