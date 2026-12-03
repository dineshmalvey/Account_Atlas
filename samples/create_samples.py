"""Create small fictional import files and real analysis exports for a release."""

from __future__ import annotations

import csv
import json
import tempfile
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI, lookup_with_account_fields
from backend.engines.health import HealthCheck
from backend.engines.location import LocationAnalyzer
from backend.engines.matcher import MatcherEngine
from backend.engines.matcher_verification import verify_candidate
from backend.engines.merge import MergeEngine, MergePair
from backend.exports.health import export_health
from backend.exports.location import export_location
from backend.exports.matcher import export_matcher
from backend.exports.merge import export_merge
from backend.persistence import LocalStore
from desktop import bridge as bridge_module
from desktop.bridge import DesktopBridge


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "training_data" / "generated"
IMPORTS = ROOT / "samples" / "imports"
EXPORTS = ROOT / "samples" / "exports"
MATCH_COLUMNS = {
    "id": "Account ID", "name": "Account Name", "billing_street": "Billing Street",
    "billing_city": "Billing City", "billing_state": "Billing State",
    "billing_zip": "Billing ZIP", "website": "Website", "phone": "Phone",
}


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def account(source: TrainingAPI, account_id: str) -> dict:
    rows = source.query("Account", OBJECTS["Account"][1], "id", account_id, 1)
    assert len(rows) == 1, account_id
    return rows[0]


def main() -> None:
    IMPORTS.mkdir(parents=True, exist_ok=True)
    EXPORTS.mkdir(parents=True, exist_ok=True)
    source = TrainingAPI(DATA / "training.db")
    scenarios = json.loads((DATA / "scenario_manifest.json").read_text(encoding="utf-8"))

    matcher_cases = [next(item for item in scenarios if item["tool"] == "Account Matcher"
                          and item["family"] == family)
                     for family in ("fka", "acronyms", "different_building")]
    incoming = [account(source, item["input_ids"][0]) for item in matcher_cases]
    reference = [account(source, item["related_record_ids"][0]) for item in matcher_cases]
    for name, records in (("matcher_incoming.csv", incoming), ("matcher_reference.csv", reference)):
        write_csv(IMPORTS / name, list(MATCH_COLUMNS.values()),
                  [[record.get(field, "") for field in MATCH_COLUMNS] for record in records])
    matcher_results = MatcherEngine(reference).match(incoming)
    assert [item["confidence"] for item in matcher_results] == [item["expected_result"] for item in matcher_cases]
    for result in matcher_results:
        if result["best_match"]:
            evidence = verify_candidate(result["incoming"], result["best_match"],
                                        DATA / "fictional_npi_registry.json")
            result["best_match"]["verification"] = evidence
            result["top3_candidates"][0]["verification"] = evidence
    export_matcher(EXPORTS / "matcher_results.xlsx", matcher_results, "api", MATCH_COLUMNS, MATCH_COLUMNS)

    location_case = next(item for item in scenarios if item["tool"] == "Location Analyzer"
                         and item["family"] == "linked_eligible")
    parent_id, child_id = location_case["input_ids"]
    write_csv(IMPORTS / "location_children.csv", ["Child Account ID"], [[child_id]])
    location_result = LocationAnalyzer(source).analyze(parent_id, child_id)
    export_location(EXPORTS / "location_results.xlsx", [location_result], "api")

    merge_cases = [next(item for item in scenarios if item["tool"] == "Account Merge Checklist"
                        and item["family"] == family) for family in ("clear_pair", "active_contract")]
    write_csv(IMPORTS / "merge_pairs.csv", ["Retained Account ID", "Dissolving Account ID"],
              [item["input_ids"] for item in merge_cases])
    merge_results = [MergeEngine(source, date(2026, 11, 25)).analyze(MergePair(*item["input_ids"]))
                     for item in merge_cases]
    export_merge(EXPORTS / "merge_results.xlsx", merge_results, "api")

    lookup_values = [incoming[0]["id"], incoming[0]["id"], "", "ACC999999999999"]
    write_csv(IMPORTS / "lookup_ids.csv", ["Account ID"], [[value] for value in lookup_values])
    lookup_results = lookup_with_account_fields(source, "Account", "id", lookup_values,
                                                ["id", "name"], ["billing_zip", "account_type"])
    with tempfile.TemporaryDirectory() as directory:
        bridge = DesktopBridge(LocalStore(Path(directory) / "store.db"), DATA / "training.db",
                               DATA / "Salesforce_Objects_Training.xlsx", Path(directory) / "indexes")
        destination = EXPORTS / "lookup_results.xlsx"
        original_dialog = bridge_module.QFileDialog.getSaveFileName
        original_question = bridge_module.QMessageBox.question
        try:
            bridge_module.QFileDialog.getSaveFileName = lambda *args: (str(destination), "Excel workbook (*.xlsx)")
            bridge_module.QMessageBox.question = lambda *args: QMessageBox.StandardButton.No
            response = json.loads(bridge.exportLookup(json.dumps({"object": "Account", "source": "api",
                "fields": ["id", "name"], "accountFields": ["billing_zip", "account_type"],
                "results": lookup_results})))
            assert response["ok"], response
        finally:
            bridge_module.QFileDialog.getSaveFileName = original_dialog
            bridge_module.QMessageBox.question = original_question

    health_case = next(item for item in scenarios if item["tool"] == "Health Check"
                       and item["family"] == "missing_specialty")
    health = HealthCheck(source, DATA / "fictional_npi_registry.json", date(2026, 11, 26))
    health_result = health.run({"preset": "custom", "start": "2026-01-01", "end": "2026-11-26",
                                "filters": [{"field": "id", "condition": "equals",
                                             "value": health_case["input_ids"][0]}]})
    assert health_result["accounts"]
    export_health(EXPORTS / "health_results.xlsx", health_result)
    print(f"Created {len(list(IMPORTS.iterdir()))} imports and {len(list(EXPORTS.iterdir()))} exports")


if __name__ == "__main__":
    main()
