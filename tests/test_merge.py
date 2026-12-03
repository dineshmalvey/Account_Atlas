import json
import shutil
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from backend.data.sources import SimulationPolicy, TrainingAPI, TrainingExcel
from backend.engines.merge import CHECK_NAMES, MergeEngine, MergePair, parse_pairs
from training_data.generate import OUTPUT


@pytest.fixture
def engine():
    return MergeEngine(TrainingAPI(OUTPUT / "training.db"), date(2026, 11, 25))


def test_all_manifest_merge_scenarios_match_expected(engine):
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    merge_scenarios = [scenario for scenario in scenarios if scenario["tool"] == "Account Merge Checklist"]
    assert len(merge_scenarios) == 500
    for scenario in merge_scenarios:
        result = engine.analyze(MergePair(*scenario["input_ids"]))
        assert result["verdict"] == scenario["expected_result"], scenario["id"]
        assert len(result["checks"]) == 15
        assert [check["name"] for check in result["checks"]] == CHECK_NAMES


def test_individual_check_evidence_and_precedence(engine):
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    by_family = {scenario["family"]: scenario for scenario in scenarios if scenario["tool"] == "Account Merge Checklist"}
    cases = {
        "active_contract": (3, "Review"), "open_opportunity": (4, "Review"),
        "open_case": (7, "Review"), "archive": (8, "Review"),
        "product_usage": (12, "Review"), "license": (14, "Review"),
        "live_type": (15, "Escalate"), "incomplete_data": (1, "Incomplete"),
    }
    for family, (number, status) in cases.items():
        result = engine.analyze(MergePair(*by_family[family]["input_ids"]))
        assert result["checks"][number - 1]["status"] == status, family
        assert result["verdict"] == ("Escalate" if status == "Escalate" else "Manual Review")
    ready = engine.analyze(MergePair(*by_family["clear_pair"]["input_ids"]))
    assert ready["verdict"] == "Ready to Merge"
    assert all(check["status"] == "Pass" for check in ready["checks"])


def test_parse_modes_and_invalid_inputs():
    one = parse_pairs("one_to_one", ["ACC000000002001TNG"], ["ACC000000002002"])
    assert one == [MergePair("ACC000000002001", "ACC000000002002")]
    many = parse_pairs("one_to_many", ["ACC000000002001"], ["ACC000000002002", "ACC000000002004"])
    assert len(many) == 2
    rows = parse_pairs("row_pairs", ["ACC000000002001", "ACC000000002003"],
                       ["ACC000000002002", "ACC000000002004"])
    assert len(rows) == 2
    with pytest.raises(ValueError, match="equal"):
        parse_pairs("row_pairs", ["ACC000000002001"], ["ACC000000002002", "ACC000000002004"])
    with pytest.raises(ValueError, match="Self-merge"):
        parse_pairs("one_to_one", ["ACC000000002001"], ["ACC000000002001"])
    with pytest.raises(ValueError, match="Duplicate"):
        parse_pairs("one_to_many", ["ACC000000002001"], ["ACC000000002002", "ACC000000002002"])
    with pytest.raises(ValueError, match="Invalid"):
        parse_pairs("one_to_one", ["bad"], ["ACC000000002002"])
    with pytest.raises(ValueError, match="Invalid synthetic 18"):
        parse_pairs("one_to_one", ["ACC000000002001XYZ"], ["ACC000000002002"])


def test_stop_preserves_completed_pairs(engine):
    pairs = parse_pairs("one_to_many", ["ACC000000002001"],
                        ["ACC000000002002", "ACC000000002004", "ACC000000002006"])
    progress = []
    results = engine.analyze_batch(pairs, lambda index, total, result: progress.append(index),
                                   lambda: len(progress) >= 1)
    assert results[0]["verdict"] != "Not processed"
    assert [result["verdict"] for result in results[1:]] == ["Not processed", "Not processed"]
    assert progress == [1, 2, 3]


def test_missing_source_data_cannot_pass(tmp_path: Path):
    copied = tmp_path / "training.db"
    shutil.copy2(OUTPUT / "training.db", copied)
    with sqlite3.connect(copied) as connection:
        connection.execute('UPDATE "Account" SET owner_id = ? WHERE id = ?', ("", "ACC000000002002"))
    result = MergeEngine(TrainingAPI(copied), date(2026, 11, 25)).analyze(
        MergePair("ACC000000002001", "ACC000000002002"))
    assert result["checks"][0]["status"] == "Incomplete"
    assert result["verdict"] == "Manual Review"
    denied = TrainingAPI(copied, SimulationPolicy(denied_objects=frozenset({"Contract"})))
    result = MergeEngine(denied, date(2026, 11, 25)).analyze(
        MergePair("ACC000000002001", "ACC000000002002"))
    assert result["checks"][2]["status"] == "Incomplete"


def test_api_excel_merge_parity(tmp_path: Path):
    api = MergeEngine(TrainingAPI(OUTPUT / "training.db"), date(2026, 11, 25))
    excel = MergeEngine(TrainingExcel(OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "index"),
                        date(2026, 11, 25))
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    families = {}
    for scenario in scenarios:
        if scenario["tool"] == "Account Merge Checklist": families.setdefault(scenario["family"], scenario)
    for scenario in families.values():
        pair = MergePair(*scenario["input_ids"])
        assert api.analyze(pair) == excel.analyze(pair)


@pytest.mark.parametrize("check_number,status,sql", [
    (2, "Incomplete", 'UPDATE "Account" SET owner_id = "" WHERE id = ?'),
    (5, "Review", 'UPDATE "Account" SET go_live_date = "2026-04-01" WHERE id = ?'),
    (6, "Review", 'UPDATE "Account" SET practice_id = "SIM-PRACTICE-EXTRA" WHERE id = ?'),
    (9, "Review", 'INSERT INTO "Archive" VALUES ("ARC999999999999", ?, "Training retained archive", "Stored", "")'),
    (10, "Review", 'UPDATE "Account" SET parent_id = "ACC000000000001" WHERE id = ?'),
    (11, "Review", 'INSERT INTO "KeyFeature" VALUES ("KEY999999999999", ?, "Training feature", "Enabled")'),
    (12, "Incomplete", 'INSERT INTO "AccountProduct" VALUES ("APR999999999999", ?, "Training product", "Active")'),
])
def test_remaining_checks_independently(tmp_path: Path, check_number: int, status: str, sql: str):
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    clear = next(item for item in scenarios if item["tool"] == "Account Merge Checklist" and item["family"] == "clear_pair")
    retained, dissolving = clear["input_ids"]
    database = tmp_path / "training.db"
    shutil.copy2(OUTPUT / "training.db", database)
    with sqlite3.connect(database) as connection:
        if check_number == 10:
            connection.execute('UPDATE "Account" SET account_type = "Archived" WHERE id = "ACC000000000001"')
        connection.execute(sql, (retained if check_number in {2, 9} else dissolving,))
    result = MergeEngine(TrainingAPI(database), date(2026, 11, 25)).analyze(MergePair(retained, dissolving))
    assert result["checks"][check_number - 1]["status"] == status
    assert result["verdict"] == "Manual Review"


def test_closed_won_pending_case_and_location_evidence(tmp_path: Path):
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    clear = next(item for item in scenarios if item["tool"] == "Account Merge Checklist" and item["family"] == "clear_pair")
    retained, dissolving = clear["input_ids"]
    database = tmp_path / "training.db"
    shutil.copy2(OUTPUT / "training.db", database)
    with sqlite3.connect(database) as connection:
        connection.execute('INSERT INTO "Opportunity" VALUES ("OPP999999999999", ?, "Won training deal", "Closed Won", "1000")', (dissolving,))
        connection.execute('INSERT INTO "Case" VALUES ("CAS999999999999", ?, "Pending training case", "Pending")', (dissolving,))
    result = MergeEngine(TrainingAPI(database), date(2026, 11, 25)).analyze(MergePair(retained, dissolving))
    assert result["checks"][3]["status"] == "Review"
    assert result["checks"][6]["status"] == "Review"
    assert result["checks"][12]["status"] == "Pass"
    assert result["checks"][12]["evidence"]
