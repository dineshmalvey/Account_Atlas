import csv
import json
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from backend.data.sources import TrainingAPI
from backend.engines.merge import MergeEngine, MergePair
from backend.exports.merge import export_merge
from backend.persistence import LocalStore
from desktop import bridge as bridge_module
from desktop.bridge import DesktopBridge
from training_data.generate import OUTPUT


def sample_results():
    scenarios = json.loads((OUTPUT / "scenario_manifest.json").read_text(encoding="utf-8"))
    families = {}
    for scenario in scenarios:
        if scenario["tool"] == "Account Merge Checklist": families.setdefault(scenario["family"], scenario)
    engine = MergeEngine(TrainingAPI(OUTPUT / "training.db"), date(2026, 11, 25))
    return [engine.analyze(MergePair(*families[family]["input_ids"]))
            for family in ("clear_pair", "active_contract", "live_type", "product_usage")]


def test_merge_exports_have_all_pairs_and_findings(tmp_path: Path):
    results = sample_results()
    xlsx = tmp_path / "merge.xlsx"
    csv_path = tmp_path / "merge.csv"
    assert export_merge(xlsx, results, "api") == 4
    assert export_merge(csv_path, results, "api") == 4
    workbook = load_workbook(xlsx, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Summary", "Checklists", "Findings", "Supporting records",
                                   "Product usage", "Failed or unprocessed"]
    assert workbook["Checklists"].max_row == 5
    assert workbook["Findings"].max_row == 61
    assert workbook["Product usage"].max_row >= 2
    assert workbook["Checklists"]["A2"].value == results[0]["retain_id"]
    workbook.close()
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 5
    assert rows[1][0] == results[0]["retain_id"]


def test_merge_bridge_worker_and_review_persistence(tmp_path: Path):
    app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    store = LocalStore(tmp_path / "local.db")
    bridge = DesktopBridge(store, OUTPUT / "training.db", OUTPUT / "Salesforce_Objects_Training.xlsx",
                           tmp_path / "indexes")
    progress = []
    completed = []
    bridge.mergeProgress.connect(lambda current, total, value: progress.append((current, total, json.loads(value)["verdict"])))
    bridge.mergeFinished.connect(lambda value: (completed.extend(json.loads(value)), loop.quit()))
    bridge.mergeFailed.connect(lambda message: (completed.append({"error": message}), loop.quit()))
    request = {"mode": "one_to_many", "retained": ["ACC000000002001"],
               "dissolving": ["ACC000000002002", "ACC000000002004"]}
    started = json.loads(bridge.startMerge(json.dumps(request)))
    assert started["ok"] and started["data"]["pairs"] == 2
    assert not json.loads(bridge.startMerge(json.dumps(request)))["ok"]
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    assert bridge._merge_worker is not None
    bridge._merge_worker.wait()
    assert len(completed) == 2
    assert [item[0] for item in progress] == [1, 2]
    assert all(len(item["checks"]) == 15 for item in completed)
    pair = completed[0]
    saved = json.loads(bridge.saveMergeReview(json.dumps({
        "retainId": pair["retain_id"], "dissolveId": pair["dissolve_id"],
        "reviewed": True, "notes": "Training reviewer checked owner evidence",
    })))
    assert saved["ok"] and saved["data"]["reviewed"]
    reopened = LocalStore(tmp_path / "local.db")
    assert reopened.get_merge_review(pair["retain_id"], pair["dissolve_id"])["notes"] == "Training reviewer checked owner evidence"


def test_merge_pair_import_keeps_same_row_direction_and_blank_cells(tmp_path: Path, monkeypatch):
    bridge = DesktopBridge(LocalStore(tmp_path / "local.db"), OUTPUT / "training.db",
                           OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")
    pairs = [("ACC000000002001", "ACC000000002002"),
             ("ACC000000002003", "ACC000000002004"), ("", "ACC000000002006")]
    csv_path = tmp_path / "pairs.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Retain ID", "Dissolve ID"])
        writer.writerows(pairs)
    monkeypatch.setattr(bridge_module.QFileDialog, "getOpenFileName", lambda *args: (str(csv_path), ""))
    selected = json.loads(bridge.chooseMergeFile())
    assert selected["ok"] and selected["data"]["columns"] == ["Retain ID", "Dissolve ID"]
    assert selected["data"]["sheets"] == ["CSV"]
    request = {"path": str(csv_path), "sheet": "CSV", "retainColumn": 0, "dissolveColumn": 1}
    imported = json.loads(bridge.readMergePairsFile(json.dumps(request)))
    assert imported["ok"] and imported["data"] == {
        "retained": [item[0] for item in pairs], "dissolving": [item[1] for item in pairs], "count": 3}
    assert not json.loads(bridge.readMergePairsFile(json.dumps({**request, "dissolveColumn": 0})))["ok"]

    workbook = Workbook()
    workbook.active.title = "Instructions"
    workbook.active.append(["Use the Pairs sheet"])
    sheet = workbook.create_sheet("Pairs")
    sheet.append(["Dissolve ID", "Comment", "Retain ID"])
    for retain, dissolve in pairs:
        sheet.append([dissolve or None, "fictional", retain or None])
    xlsx_path = tmp_path / "pairs.xlsx"
    workbook.save(xlsx_path)
    monkeypatch.setattr(bridge_module.QFileDialog, "getOpenFileName", lambda *args: (str(xlsx_path), ""))
    selected = json.loads(bridge.chooseMergeFile())
    assert selected["ok"] and selected["data"]["sheets"] == ["Instructions", "Pairs"]
    columns = json.loads(bridge.inspectLookupSheet(str(xlsx_path), "Pairs"))
    assert columns["ok"] and columns["data"]["columns"] == ["Dissolve ID", "Comment", "Retain ID"]
    imported = json.loads(bridge.readMergePairsFile(json.dumps({
        "path": str(xlsx_path), "sheet": "Pairs", "retainColumn": 2, "dissolveColumn": 0})))
    assert imported["ok"] and imported["data"]["retained"] == [item[0] for item in pairs]
    assert imported["data"]["dissolving"] == [item[1] for item in pairs]
