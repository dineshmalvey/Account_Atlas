import json
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from backend.persistence import LocalStore
from backend.reset import reset_training_data
from backend.training import DECISIONS, TrainingCenter
from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI, TrainingExcel, lookup_inputs
from backend.engines.matcher import MatcherEngine
from backend.engines.location import LocationAnalyzer
from backend.engines.merge import MergeEngine, MergePair
from backend.engines.health import HealthCheck
from training_data.generate import generate


@pytest.fixture
def training_env(tmp_path):
    generated = tmp_path / "training_data" / "generated"
    generate(generated)
    store = LocalStore(tmp_path / "local" / "user.db")
    center = TrainingCenter(store, generated / "scenario_manifest.json", generated / "answer_keys.json")
    return tmp_path, generated, store, center


def test_catalog_has_500_per_tool_and_hides_answers(training_env):
    _root, _generated, _store, center = training_env
    catalog = center.catalog()
    assert len(catalog) == 2500
    assert Counter(item["tool"] for item in catalog) == {tool: 500 for tool in DECISIONS}
    assert all(item["task"] and item["objective"] and item["input_ids"] for item in catalog)
    assert all("expected_result" not in item and "related_record_ids" not in item
               and "evidence" not in item for item in catalog)
    assert all(sum(item["tool"] == tool for item in catalog) >= 30 for tool in DECISIONS)
    assert set(item["difficulty"] for item in catalog) == {"Beginner", "Intermediate", "Advanced"}
    assert all(item["decisions"] == DECISIONS[item["tool"]] for item in catalog)


def test_submit_reveal_retry_progress_and_trainer_view(training_env):
    _root, _generated, store, center = training_env
    scenarios = center.catalog()
    ids = {tool: next(item for item in scenarios if item["tool"] == tool) for tool in DECISIONS}
    for tool, scenario in ids.items():
        with pytest.raises(ValueError, match="Submit"):
            center.reveal(scenario["id"])
        with pytest.raises(ValueError, match="valid outcome"):
            center.submit(scenario["id"], "Not an outcome")
        attempt = center.submit(scenario["id"], scenario["decisions"][0], "Observed data")
        assert attempt["tool"] == tool
        answer = center.reveal(scenario["id"])
        assert answer["expected_result"] in scenario["decisions"]
        assert answer["applied_rules"]
        assert answer["explanation"]
        assert answer["relevant_evidence"]
        assert answer["incorrect_alternatives"]
        assert answer["why_review"]
        assert answer["experienced_reviewer_note"]
        assert answer["missed_evidence"]
        if not attempt["correct"]:
            retry = center.submit(scenario["id"], answer["expected_result"], "Evidence corrected")
            assert retry["correct"]
    progress = center.progress()
    assert progress["completed"] == 5
    assert len(progress["history"]) == progress["attempts"]
    assert len(progress["revealed"]) == 5
    assert all(progress["by_tool"][tool]["total"] == 500 for tool in DECISIONS)
    trainer = center.trainer_view()
    assert trainer["counts"] == {tool: 500 for tool in DECISIONS}
    assert all(trainer["rule_coverage"][tool] for tool in DECISIONS)
    assert len(trainer["scenarios"]) == 2500
    assert trainer["progress"]["completed"] == 5
    reopened = TrainingCenter(store, center.scenarios_path, center.answers_path)
    assert reopened.progress()["completed"] == 5


def test_reset_restores_data_and_optionally_preserves_progress(training_env):
    root, generated, store, center = training_env
    scenario = center.catalog()[0]
    center.submit(scenario["id"], scenario["decisions"][0], "First try")
    store.save_merge_review("ACC000000002001", "ACC000000002002", True, "Review")
    store.save_matcher_review("incoming", "candidate", "Skip", "Note")
    store.save_health_review("ACC000000003001", True, "Health note")
    store.log_event("lookup_completed", {"inputs": 1})
    board = root / "local" / "review-board"
    index = root / "local" / "indexes"
    model = root / "local" / "matcher-model.joblib"
    board.mkdir()
    index.mkdir()
    (board / "attachment.txt").write_text("local attachment", encoding="utf-8")
    (index / "cache.json").write_text("stale", encoding="utf-8")
    model.write_text("stale", encoding="utf-8")
    outside = root / "keep-me.txt"
    outside.write_text("untouched", encoding="utf-8")
    with sqlite3.connect(generated / "training.db") as connection:
        connection.execute("UPDATE Account SET name = 'Changed' WHERE id = 'ACC000000003001'")
    (generated / "scenario_manifest.json").write_text("[]", encoding="utf-8")
    result = reset_training_data(generated, store, board, index, model, False)
    assert result["progress_reset"] is False
    with sqlite3.connect(generated / "training.db") as connection:
        assert connection.execute("SELECT name FROM Account WHERE id = 'ACC000000003001'").fetchone()[0] != "Changed"
    assert len(json.loads((generated / "scenario_manifest.json").read_text(encoding="utf-8"))) == 2500
    assert not board.exists() and not index.exists() and not model.exists()
    assert outside.read_text(encoding="utf-8") == "untouched"
    assert store.get_merge_review("ACC000000002001", "ACC000000002002")["notes"] == ""
    assert store.get_matcher_review("incoming", "candidate")["notes"] == ""
    assert store.get_health_review("ACC000000003001")["notes"] == ""
    assert store.recent_events() == []
    assert center.progress()["attempts"] == 1
    assert TrainingExcel(generated / "Salesforce_Objects_Training.xlsx", index).count("Account") == 3500
    reset_training_data(generated, store, board, index, model, True)
    assert center.progress()["attempts"] == 0
    assert outside.read_text(encoding="utf-8") == "untouched"


def test_reset_rejects_unmanaged_paths(training_env):
    root, generated, store, _center = training_env
    with pytest.raises(ValueError, match="outside local"):
        reset_training_data(generated, store, root / "outside-board", root / "local" / "indexes",
                            root / "local" / "matcher-model.joblib", False)


def test_guided_scenario_runs_in_each_real_engine(training_env):
    _root, generated, _store, center = training_env
    source = TrainingAPI(generated / "training.db")
    catalog = {item["id"]: item for item in center.catalog()}
    ids = ["MATCH-01-01", "LOCATION-0001", "MERGE-0001", "LOOKUP-0001", "HEALTH-0001"]
    matcher_accounts = [row for offset in range(0, source.count("Account"), 1000)
                        for row in source.query("Account", OBJECTS["Account"][1], limit=1000, offset=offset)]
    for scenario_id in ids:
        item = catalog[scenario_id]
        supplied = item["input_ids"]
        if item["route"] == "matcher":
            incoming = next(row for row in matcher_accounts if row["id"] == supplied[0])
            actual = MatcherEngine(matcher_accounts).match([incoming])[0]["confidence"]
        elif item["route"] == "location":
            actual = LocationAnalyzer(source).analyze(supplied[0], supplied[1])["eligibility"]
        elif item["route"] == "merge":
            actual = MergeEngine(source).analyze(MergePair(supplied[0], supplied[1]))["verdict"]
        elif item["route"] == "lookup":
            actual = lookup_inputs(source, item["object_name"], item["lookup_field"],
                                   supplied, ["id"])[0]["status"]
        else:
            request = {"preset": "custom", "start": "2026-01-01", "end": "2026-11-25",
                       "filters": [{"field": "id", "condition": "equals", "value": supplied[0]}]}
            result = HealthCheck(source, generated / "fictional_npi_registry.json", date(2026, 11, 27)).run(request)
            assert len(result["accounts"]) == 1
            actual = "Flagged" if result["accounts"][0]["flagged"] else "Pass"
        attempt = center.submit(scenario_id, actual, "Ran the real analysis tool")
        assert attempt["correct"], scenario_id
        assert center.reveal(scenario_id)["expected_result"] == actual


def test_reset_rolls_back_generated_files_if_replacement_fails(training_env, monkeypatch):
    import backend.reset as reset_module

    root, generated, store, _center = training_env
    store.save_merge_review("ACC000000002001", "ACC000000002002", True, "Keep review")
    before = {name: (generated / name).read_bytes() for name in reset_module.GENERATED_FILES}
    original_copy = reset_module.shutil.copy2
    failed = False

    def fail_once(source, target, *args, **kwargs):
        nonlocal failed
        source_path, target_path = Path(source), Path(target)
        if (not failed and source_path.name == "scenario_manifest.json"
                and target_path.parent == generated and source_path.parent != generated):
            failed = True
            raise OSError("Simulated replacement failure")
        return original_copy(source, target, *args, **kwargs)

    monkeypatch.setattr(reset_module.shutil, "copy2", fail_once)
    with pytest.raises(OSError, match="Simulated replacement failure"):
        reset_training_data(generated, store, root / "local" / "review-board",
                            root / "local" / "indexes", root / "local" / "matcher-model.joblib", False)
    assert failed
    assert all((generated / name).read_bytes() == before[name] for name in reset_module.GENERATED_FILES)
    assert store.get_merge_review("ACC000000002001", "ACC000000002002")["notes"] == "Keep review"
