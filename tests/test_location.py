import json
import shutil
import sqlite3
from collections import Counter
from pathlib import Path

import pytest

from backend.data.sources import TrainingAPI, TrainingExcel
from backend.engines.location import EXCLUSION_RULES, HOLD_RULES, LocationAnalyzer
from training_data.generate import OUTPUT


def location_scenarios():
    return [item for item in json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
            if item["tool"] == "Location Analyzer"]


def test_all_location_scenarios_match_both_sources(tmp_path: Path):
    scenarios = location_scenarios()
    assert len(scenarios) == 500
    assert len({item["family"] for item in scenarios}) == 25
    api = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db"))
    excel = LocationAnalyzer(TrainingExcel(OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes"))
    for scenario in scenarios:
        parent, child = scenario["input_ids"]
        result = api.analyze(parent, child)
        counterpart = excel.analyze(parent, child)
        assert result["eligibility"] == scenario["expected_result"], scenario["id"]
        assert result == counterpart, scenario["id"]
        assert result["reasons"] or result["eligibility"] == "Eligible"
        if result["eligibility"] == "Eligible":
            assert result["merge_checklist"] is not None
            assert len(result["merge_checklist"]["checks"]) == 15
            assert result["merge_checklist"]["verdict"] in {"Ready to Merge", "Manual Review", "Escalate"}
        else:
            assert result["merge_checklist"] is None
    assert Counter(item["expected_result"] for item in scenarios) == {
        "Excluded": 300, "Hold - Review": 180, "Eligible": 20,
    }


def test_all_exclusions_and_holds_have_decisive_reasons():
    analyzer = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db"))
    by_family = {item["family"]: item for item in location_scenarios()}
    exclusion_family_rule = {
        "pm_mismatch": 0, "private_equity": 1, "buying_power": 2,
        "affiliation_mismatch": 3, "ccpn_mismatch": 4, "hosting_mismatch": 5,
        "corporate_owner_mismatch": 6, "archived_child": 7,
        "implementation_child": 8, "live_child": 9, "closed_child": 10,
        "archived_parent": 11, "closed_parent": 12, "aco_classification": 13,
    }
    for family, index in exclusion_family_rule.items():
        result = analyzer.analyze(*by_family[family]["input_ids"])
        assert result["eligibility"] == "Excluded", family
        assert EXCLUSION_RULES[index] in {reason["rule"] for reason in result["reasons"]}
    hold_family_rule = {
        "pm_tbd_hold": 0, "hospital_hold": 1, "prospect_no_opportunity": 2,
        "case_hold": 3, "quote_hold": 4, "unlinked_hold": 5, "incomplete_data": 6,
    }
    for family, index in hold_family_rule.items():
        result = analyzer.analyze(*by_family[family]["input_ids"])
        assert result["eligibility"] == "Hold - Review", family
        assert HOLD_RULES[index] in {reason["rule"] for reason in result["reasons"]}
    precedence = analyzer.analyze(*by_family["precedence_exclusion_over_hold"]["input_ids"])
    assert precedence["eligibility"] == "Excluded"
    assert {reason["kind"] for reason in precedence["reasons"]} == {"Exclusion", "Hold"}
    not_qualified = analyzer.analyze(*by_family["not_qualified_opportunity"]["input_ids"])
    assert not_qualified["active_opportunity_count"] == 0
    assert not_qualified["opportunity_count"] == 1


def test_hierarchy_and_manual_modes_and_stop():
    analyzer = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db"))
    by_family = {item["family"]: item for item in location_scenarios()}
    linked_parent, linked_child = by_family["linked_eligible"]["input_ids"]
    assert linked_child in analyzer.resolve_children("hierarchy", linked_parent)[1]
    unlinked_parent, unlinked_child = by_family["unlinked_hold"]["input_ids"]
    parent, children = analyzer.resolve_children("manual", unlinked_parent,
                                                 [unlinked_child, linked_child])
    assert children == [unlinked_child, linked_child]
    results = analyzer.analyze_batch(parent, children)
    assert len(results) == 2
    assert results[0]["eligibility"] == "Hold - Review"
    assert results[1]["eligibility"] == "Excluded"
    progress = []
    stopped = analyzer.analyze_batch(parent, children,
                                      lambda index, total, result: progress.append(index),
                                      lambda: len(progress) >= 1)
    assert stopped[0]["eligibility"] != "Not processed"
    assert stopped[1]["eligibility"] == "Not processed"
    assert stopped[1]["merge_checklist"] is None


def test_missing_child_and_inaccessible_related_data_are_not_eligible(tmp_path: Path):
    analyzer = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db"))
    parent = location_scenarios()[0]["input_ids"][0]
    missing = analyzer.analyze(parent, "ACC999999999999")
    assert missing["eligibility"] == "Not processed"
    copied = tmp_path / "training.db"
    shutil.copy2(OUTPUT / "training.db", copied)
    linked = next(item for item in location_scenarios() if item["family"] == "linked_eligible")
    with sqlite3.connect(copied) as connection:
        connection.execute('DROP TABLE "Case"')
    result = LocationAnalyzer(TrainingAPI(copied)).analyze(*linked["input_ids"])
    assert result["eligibility"] == "Hold - Review"
    assert any("Case:" in value for value in result["missing_data"])
