"""Optional local matcher learning with organization-separated evaluation."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_score, recall_score
from sklearn.model_selection import GroupShuffleSplit

from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI
from backend.engines.matcher import compare_pair, normalize_name


FEATURES = ["name", "street", "city", "state", "zip", "website", "email_domain",
            "phone", "address", "matching_path", "suite_conflict", "specialty_conflict", "acronym_match"]


def feature_vector(assessment: dict) -> list[float]:
    scores = assessment["scores"]
    return [float(scores.get(name) or 0) / 100 for name in FEATURES[:10]] + [
        float(bool(assessment[name])) for name in FEATURES[10:]]


def train_model(database: Path, manifest: Path, reviews: list[dict], model_path: Path) -> dict:
    source = TrainingAPI(database)
    scenarios = json.loads(Path(manifest).read_text(encoding="utf-8"))
    account_rows = []
    for offset in range(0, source.count("Account"), 1000):
        account_rows.extend(source.query("Account", OBJECTS["Account"][1], limit=1000, offset=offset))
    accounts = {row["id"]: row for row in account_rows}
    samples: dict[tuple[str, str], tuple[list[float], int, str]] = {}
    for scenario in scenarios:
        if scenario["tool"] != "Account Matcher" or scenario["expected_result"] == "Medium / Review needed":
            continue
        left_id, right_id = scenario["input_ids"][0], scenario["related_record_ids"][0]
        assessment = compare_pair(accounts[left_id], accounts[right_id])
        samples[(left_id, right_id)] = (feature_vector(assessment),
                                        int(scenario["expected_result"] == "High"),
                                        normalize_name(accounts[left_id]["name"]))
    review_count = 0
    for review in reviews:
        left_id, right_id = review["incoming_key"], review["candidate_id"]
        if left_id not in accounts or right_id not in accounts or review["decision"] == "Skip":
            continue
        assessment = compare_pair(accounts[left_id], accounts[right_id])
        if assessment["hard_conflicts"] and review["decision"] == "Confirm match":
            continue
        samples[(left_id, right_id)] = (feature_vector(assessment),
                                        int(review["decision"] == "Confirm match"),
                                        normalize_name(accounts[left_id]["name"]))
        review_count += 1
    vectors = [item[0] for item in samples.values()]
    labels = [item[1] for item in samples.values()]
    groups = [item[2] for item in samples.values()]
    if len(vectors) < 50 or len(set(labels)) < 2 or len(set(groups)) < 10:
        raise ValueError("Insufficient diverse synthetic labels to train matcher model")
    indices = list(range(len(vectors)))
    first = GroupShuffleSplit(n_splits=1, test_size=.4, random_state=271828)
    train_idx, remainder_idx = next(first.split(indices, labels, groups))
    second = GroupShuffleSplit(n_splits=1, test_size=.5, random_state=271829)
    local_val, local_test = next(second.split(remainder_idx, [labels[i] for i in remainder_idx],
                                              [groups[i] for i in remainder_idx]))
    val_idx = [remainder_idx[i] for i in local_val]
    test_idx = [remainder_idx[i] for i in local_test]
    assert not set(groups[i] for i in train_idx) & set(groups[i] for i in val_idx + test_idx)
    assert not set(groups[i] for i in val_idx) & set(groups[i] for i in test_idx)
    model = LogisticRegression(max_iter=500, class_weight="balanced", random_state=271828)
    model.fit([vectors[i] for i in train_idx], [labels[i] for i in train_idx])

    def metrics(subset) -> dict:
        truth = [labels[i] for i in subset]
        predicted = model.predict([vectors[i] for i in subset])
        return {"samples": len(subset), "accuracy": round(accuracy_score(truth, predicted), 3),
                "precision": round(precision_score(truth, predicted, zero_division=0), 3),
                "recall": round(recall_score(truth, predicted, zero_division=0), 3)}

    report = {"samples": len(samples), "synthetic_labels": len(samples) - review_count,
              "review_labels": review_count, "classes": dict(Counter(labels)),
              "train": metrics(train_idx), "validation": metrics(val_idx), "held_out_test": metrics(test_idx),
              "grouping": "Normalized incoming organization name; no group appears in multiple splits",
              "safety": "Advisory only; hard conflicts always remain No Match"}
    model_path = Path(model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": FEATURES, "report": report}, model_path)
    return report


def model_suggestion(model_path: Path, assessment: dict, saved_model: dict | None = None) -> dict | None:
    if assessment["hard_conflicts"] or assessment["confidence"] != "Medium / Review needed":
        return None
    model_path = Path(model_path)
    if not model_path.is_file():
        return None
    saved = saved_model if saved_model is not None else joblib.load(model_path)
    if saved.get("features") != FEATURES:
        return None
    probability = float(saved["model"].predict_proba([feature_vector(assessment)])[0][1])
    suggestion = "Likely duplicate" if probability >= .9 else "Likely distinct" if probability <= .1 else "Uncertain"
    return {"suggestion": suggestion, "probability": round(probability, 3),
            "note": "Local model advice only; reviewer decision and hard rules control the result"}
