"""Exercise desktop save-dialog routes with fictional analysis results."""

import csv
import json
from pathlib import Path

from openpyxl import load_workbook
from PySide6.QtWidgets import QMessageBox

from backend.data.sources import TrainingAPI
from backend.engines.health import CHECKS
from backend.engines.location import LocationAnalyzer
from backend.engines.matcher import MatcherEngine
from backend.persistence import LocalStore
from desktop import bridge as bridge_module
from desktop.bridge import DesktopBridge
from tests.test_location_workflow import linked_case
from tests.test_merge_workflow import sample_results
from training_data.generate import OUTPUT


def _bridge(tmp_path: Path) -> tuple[DesktopBridge, LocalStore]:
    store = LocalStore(tmp_path / "local.db")
    return DesktopBridge(store, OUTPUT / "training.db",
                         OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes"), store


def _save_to(monkeypatch, path: Path, selected: str = "Excel workbook (*.xlsx)") -> None:
    monkeypatch.setattr(bridge_module.QFileDialog, "getSaveFileName",
                        lambda *args: (str(path), selected))
    monkeypatch.setattr(bridge_module.QMessageBox, "question",
                        lambda *args: QMessageBox.StandardButton.No)


def test_merge_and_location_dialog_exports(tmp_path: Path, monkeypatch):
    bridge, store = _bridge(tmp_path)
    merge = sample_results()[0]
    merge_path = tmp_path / "merge.xlsx"
    _save_to(monkeypatch, merge_path)
    response = json.loads(bridge.exportMerge(json.dumps({"results": [merge], "source": "api"})))
    assert response["ok"] and response["data"] == {"path": str(merge_path), "pairs": 1}
    workbook = load_workbook(merge_path, read_only=True, data_only=True)
    assert workbook["Checklists"]["A2"].value == merge["retain_id"]
    assert workbook["Checklists"]["C2"].value == merge["dissolve_id"]
    workbook.close()

    parent, child = linked_case()["input_ids"]
    location = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db")).analyze(parent, child)
    location_path = tmp_path / "locations.csv"
    _save_to(monkeypatch, location_path)
    response = json.loads(bridge.exportLocation(json.dumps({
        "results": [location], "source": "api", "additionalFields": ["account_type"]})))
    assert response["ok"] and response["data"] == {"path": str(location_path), "children": 1}
    with location_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 2 and child in rows[1]
    assert [event["kind"] for event in store.recent_events()[:2]] == ["location_exported", "merge_exported"]


def test_matcher_and_health_dialog_exports_and_cancel(tmp_path: Path, monkeypatch):
    bridge, store = _bridge(tmp_path)
    source = TrainingAPI(OUTPUT / "training.db")
    account_fields = ["id", "name", "billing_street", "billing_city", "billing_state", "billing_zip", "website"]
    incoming = source.query("Account", account_fields, "id", "ACC000000000001", 1)[0]
    candidate = source.query("Account", account_fields, "id", "ACC000000000002", 1)[0]
    match = MatcherEngine([candidate]).match([incoming])[0]
    matcher_path = tmp_path / "matches"
    _save_to(monkeypatch, matcher_path, "CSV file (*.csv)")
    response = json.loads(bridge.exportMatcher(json.dumps({
        "results": [match], "source": "api", "mainMapping": {"name": "Account Name"}})))
    actual_matcher_path = matcher_path.with_suffix(".csv")
    assert response["ok"] and response["data"] == {"path": str(actual_matcher_path), "incoming": 1}
    with actual_matcher_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[1][1] == incoming["id"] and rows[1][4] == candidate["id"]

    health_result = {
        "start": "2026-11-25", "end": "2026-11-25", "completed": True,
        "summary": {"pulled": 1, "flagged": 1},
        "accounts": [{"account": {"id": incoming["id"], "name": incoming["name"],
                                  "created_date": "2026-11-25", "billing_zip": incoming["billing_zip"]},
                      "flagged": True, "fully_checked": True, "signoff": "No",
                      "checks": [{"name": CHECKS[0], "status": "Flagged", "evidence": "Fictional evidence"}]}],
    }
    run_id = store.save_health_run(health_result, "api")
    health_path = tmp_path / "health.xlsx"
    _save_to(monkeypatch, health_path)
    response = json.loads(bridge.exportHealth(json.dumps({
        "runId": run_id, "flaggedOnly": True, "additionalFields": ["billing_zip"]})))
    assert response["ok"] and response["data"] == {"path": str(health_path), "accounts": 1}
    workbook = load_workbook(health_path, read_only=True, data_only=True)
    assert workbook["Accounts"]["A2"].value == incoming["id"]
    assert workbook["Accounts"]["H2"].value == incoming["billing_zip"]
    assert workbook["Findings"]["E2"].value == "Fictional evidence"
    workbook.close()

    monkeypatch.setattr(bridge_module.QFileDialog, "getSaveFileName", lambda *args: ("", ""))
    before = len(store.recent_events())
    response = json.loads(bridge.exportHealth(json.dumps({"runId": run_id})))
    assert response["ok"] and response["data"] == {"cancelled": True}
    assert len(store.recent_events()) == before
