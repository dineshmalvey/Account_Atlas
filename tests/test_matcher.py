import json
from pathlib import Path

from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI, TrainingExcel
from backend.engines.matcher import (
    MatcherEngine, compare_pair, normalize_name, normalize_street,
    normalize_zip, root_domain,
)
from training_data.generate import OUTPUT


def scenarios():
    return [item for item in json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
            if item["tool"] == "Account Matcher"]


def accounts(source):
    fields = OBJECTS["Account"][1]
    return [row for offset in range(0, source.count("Account"), 1000)
            for row in source.query("Account", fields, limit=1000, offset=offset)]


def test_normalization_and_conflict_safety():
    assert normalize_name("  Dr. Example & Sample M.D.  ").endswith("example and sample")
    assert normalize_street("101 Simulation Wy Ste 02") == ("101", "simulation way", "02")
    assert normalize_zip("01001-1234") == "01001"
    assert root_domain("https://www.practice-0001.invalid/path") == "practice-0001.invalid"
    left = {"name": "Example Care Group", "billing_street": "101 Simulation Way", "billing_city": "Exampletown",
            "billing_state": "CA", "billing_zip": "01001", "website": "https://one.invalid"}
    right = dict(left, billing_state="NY", website="https://two.invalid")
    assessment = compare_pair(left, right, ["name"], "detailed")
    assert assessment["confidence"] == "No Match"
    assert any("State" in conflict for conflict in assessment["hard_conflicts"])
    assert any("Website" in conflict for conflict in assessment["hard_conflicts"])
    assert compare_pair(left, dict(left), ["phone"], "basic")["confidence"] != "High"


def test_all_scenario_pairs_and_full_candidate_search_match_api_and_excel(tmp_path: Path):
    cases = scenarios()
    assert len(cases) == 500
    for source in (TrainingAPI(OUTPUT / "training.db"),
                   TrainingExcel(OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")):
        records = accounts(source)
        by_id = {record["id"]: record for record in records}
        matcher = MatcherEngine(records)
        incoming = [by_id[case["input_ids"][0]] for case in cases]
        results = matcher.match(incoming)
        assert len(results) == 500
        for case, result in zip(cases, results):
            pair = compare_pair(by_id[case["input_ids"][0]], by_id[case["related_record_ids"][0]])
            assert pair["confidence"] == case["expected_result"], case["id"]
            assert result["confidence"] == case["expected_result"], case["id"]
            assert len(result["top3_candidates"]) <= 3
            if case["expected_result"] == "No Match":
                assert result["best_match"] is None
            else:
                assert result["best_match"]["account"]["id"] == case["related_record_ids"][0]


def test_same_file_self_exclusion_basic_and_stop():
    source = TrainingAPI(OUTPUT / "training.db")
    left = source.query("Account", OBJECTS["Account"][1], "id", "ACC000000000001", 1)[0]
    right = source.query("Account", OBJECTS["Account"][1], "id", "ACC000000000002", 1)[0]
    matcher = MatcherEngine([left, right])
    results = matcher.match([left, right], within_same_file=True)
    assert results[0]["best_match"]["account"]["id"] == right["id"]
    assert results[1]["best_match"]["account"]["id"] == left["id"]
    basic = matcher.match([left], mode="basic", selected_fields=["name", "billing_street", "billing_city", "billing_state", "billing_zip", "website"])
    assert basic[0]["confidence"] == "High"
    progress = []
    stopped = matcher.match([left, right], progress=lambda index, total, result: progress.append(index),
                            should_stop=lambda: bool(progress))
    assert stopped[0]["confidence"] != "Not processed"
    assert stopped[1]["confidence"] == "Not processed"
