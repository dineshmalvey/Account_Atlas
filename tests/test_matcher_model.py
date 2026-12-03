import json
from pathlib import Path

from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI
from backend.engines.matcher import compare_pair
from backend.engines.matcher_model import model_suggestion, train_model
from training_data.generate import OUTPUT


def test_local_model_reports_grouped_holdout_and_never_overrides_conflicts(tmp_path: Path):
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    chosen = [item for item in scenarios if item["tool"] == "Account Matcher" and item["family"] in {
        "formatting", "punctuation", "credentials", "fka", "street_abbreviation",
        "different_city", "different_state", "different_zip", "different_building", "shared_phone",
    }]
    assert len(chosen) == 200
    manifest = tmp_path / "subset.json"
    manifest.write_text(json.dumps(chosen), encoding="utf-8")
    model_path = tmp_path / "matcher.joblib"
    report = train_model(OUTPUT / "training.db", manifest, [], model_path)
    assert report["samples"] == 200
    assert report["review_labels"] == 0
    assert report["train"]["samples"] + report["validation"]["samples"] + report["held_out_test"]["samples"] == 200
    assert model_path.is_file()
    source = TrainingAPI(OUTPUT / "training.db")
    conflict = next(item for item in chosen if item["family"] == "different_state")
    left = source.query("Account", OBJECTS["Account"][1], "id", conflict["input_ids"][0], 1)[0]
    right = source.query("Account", OBJECTS["Account"][1], "id", conflict["related_record_ids"][0], 1)[0]
    assessment = compare_pair(left, right)
    assert assessment["hard_conflicts"]
    assert model_suggestion(model_path, assessment) is None
