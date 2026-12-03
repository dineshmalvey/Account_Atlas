import csv
import json
from pathlib import Path

from openpyxl import load_workbook
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from backend.data.sources import TrainingAPI
from backend.engines.location import LocationAnalyzer
from backend.exports.location import export_location
from backend.persistence import LocalStore
from desktop.bridge import DesktopBridge
from training_data.generate import OUTPUT


def linked_case():
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    return next(item for item in scenarios if item["tool"] == "Location Analyzer" and item["family"] == "linked_eligible")


def test_location_exports_include_real_evidence(tmp_path: Path):
    parent, child = linked_case()["input_ids"]
    analyzer = LocationAnalyzer(TrainingAPI(OUTPUT / "training.db"))
    result = analyzer.analyze(parent, child)
    assert result["eligibility"] == "Eligible"
    xlsx = tmp_path / "locations.xlsx"
    csv_path = tmp_path / "locations.csv"
    assert export_location(xlsx, [result], "api", ["account_type", "pm_system"]) == 1
    assert export_location(csv_path, [result], "api") == 1
    workbook = load_workbook(xlsx, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Summary", "Child analysis", "Location upload data",
                                   "Opportunity mapping", "Case and Quote evidence", "Merge checklists",
                                   "Additional Account fields"]
    assert workbook["Child analysis"].max_row == 2
    assert workbook["Merge checklists"].max_row == 16
    assert workbook["Child analysis"]["A2"].value == parent
    assert workbook["Additional Account fields"]["C2"].value == result["parent"]["account_type"]
    workbook.close()
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 2 and rows[1][2] == child


def test_location_bridge_hierarchy_worker_and_source(tmp_path: Path):
    app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    store = LocalStore(tmp_path / "local.db")
    bridge = DesktopBridge(store, OUTPUT / "training.db", OUTPUT / "Salesforce_Objects_Training.xlsx",
                           tmp_path / "indexes")
    parent, child = linked_case()["input_ids"]
    progress = []
    completed = []
    bridge.locationProgress.connect(lambda current, total, value: progress.append((current, total, json.loads(value)["child_id"])))
    bridge.locationFinished.connect(lambda value: (completed.extend(json.loads(value)), loop.quit()))
    bridge.locationFailed.connect(lambda message: (completed.append({"error": message}), loop.quit()))
    started = json.loads(bridge.startLocation(json.dumps({"mode": "hierarchy", "parentId": parent, "childIds": []})))
    assert started["ok"] and started["data"]["source"] == "api"
    assert not json.loads(bridge.startLocation(json.dumps({"mode": "hierarchy", "parentId": parent, "childIds": []})))["ok"]
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    assert bridge._location_worker is not None
    bridge._location_worker.wait()
    assert completed and completed[0]["child_id"] == child
    assert completed[0]["eligibility"] == "Eligible"
    assert progress[0][0] == 1
    assert store.recent_events()[0]["kind"] == "location_batch_completed"
