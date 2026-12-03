import csv
import json
import shutil
from pathlib import Path

from openpyxl import load_workbook
from openpyxl import Workbook
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtWidgets import QMessageBox

from backend.persistence import LocalStore
from backend.data.sources import TrainingAPI
from backend.engines.lookup import run_lookup_batch
from desktop import bridge as bridge_module
from desktop.bridge import DesktopBridge
from training_data.generate import OUTPUT


def test_lookup_bridge_parity_and_excel_export(tmp_path: Path, monkeypatch):
    store = LocalStore(tmp_path / "preferences.db")
    bridge = DesktopBridge(store, OUTPUT / "training.db", OUTPUT / "Salesforce_Objects_Training.xlsx",
                           tmp_path / "indexes")
    request = {"object": "Account", "lookupField": "id", "fields": ["id", "name", "billing_zip"],
               "values": ["ACC000000000001", "", "ACC000000000001TNG", "ACC999999999999"]}
    api = json.loads(bridge.runLookup(json.dumps(request)))
    assert api["ok"]
    assert api["data"]["summary"] == {"inputs": 4, "matched": 2, "unmatched": 2,
                                          "multiple": 0, "returnedRecords": 2, "notProcessed": 0}
    assert json.loads(bridge.setSource("excel"))["ok"]
    excel = json.loads(bridge.runLookup(json.dumps(request)))
    assert excel["ok"]
    assert api["data"]["results"] == excel["data"]["results"]
    assert json.loads(bridge.dataStatus())["data"]["indexStatus"] == "Built Excel index"

    destination = tmp_path / "lookup.xlsx"
    monkeypatch.setattr(bridge_module.QFileDialog, "getSaveFileName", lambda *args: (str(destination), "Excel workbook (*.xlsx)"))
    monkeypatch.setattr(bridge_module.QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    exported = json.loads(bridge.exportLookup(json.dumps({
        "object": "Account", "source": "excel", "fields": request["fields"],
        "results": excel["data"]["results"],
    })))
    assert exported["ok"], exported
    assert exported["data"]["rows"] == 4
    workbook = load_workbook(destination, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Input results", "Matched records", "Run details"]
    assert workbook["Input results"].max_row == 5
    assert workbook["Matched records"].max_row == 3
    assert workbook["Input results"]["B2"].value == "ACC000000000001"
    assert workbook["Input results"]["B3"].value is None
    workbook.close()


def test_refresh_runs_in_worker_and_invalidates_index(tmp_path: Path):
    app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    database = tmp_path / "training.db"
    workbook = tmp_path / "training.xlsx"
    shutil.copy2(OUTPUT / "training.db", database)
    shutil.copy2(OUTPUT / "Salesforce_Objects_Training.xlsx", workbook)
    bridge = DesktopBridge(LocalStore(tmp_path / "preferences.db"), database, workbook,
                           tmp_path / "indexes")
    bridge.excel.index.load()
    assert bridge.excel.index.cache_file.is_file()
    messages = []
    outcome = []
    bridge.refreshProgress.connect(messages.append)
    bridge.refreshFinished.connect(lambda ok, message: (outcome.append((ok, message)), loop.quit()))
    response = json.loads(bridge.refreshWorkbook())
    assert response["ok"] and response["data"]["status"] == "Workbook refresh started"
    assert not json.loads(bridge.refreshWorkbook())["ok"]
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    assert bridge._refresh_worker is not None
    bridge._refresh_worker.wait()
    assert outcome == [(True, "Training workbook refreshed")]
    assert messages and messages[-1] == "Training workbook refreshed"
    assert not bridge.excel.index.cache_file.exists()
def test_lookup_file_dialog_adapter_reads_csv_and_selected_excel_sheet(tmp_path: Path, monkeypatch):
    bridge = DesktopBridge(LocalStore(tmp_path / "preferences.db"), OUTPUT / "training.db",
                           OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")
    csv_path = Path(__file__).resolve().parents[1] / "samples" / "imports" / "lookup_ids.csv"
    monkeypatch.setattr(bridge_module.QFileDialog, "getOpenFileName", lambda *args: (str(csv_path), ""))
    selected = json.loads(bridge.chooseLookupFile())
    assert selected["ok"] and selected["data"]["sheets"] == ["CSV"]
    assert selected["data"]["columns"] == ["Account ID"]
    values = json.loads(bridge.readLookupFile(json.dumps({"path": str(csv_path), "sheet": "CSV", "column": 0})))
    assert values["ok"] and values["data"]["values"] == ["ACC000000000171", "ACC000000000171", "", "ACC999999999999"]

    workbook_path = tmp_path / "lookup-input.xlsx"
    workbook = Workbook()
    workbook.active.title = "Instructions"
    workbook.active.append(["Read the Values sheet"])
    sheet = workbook.create_sheet("Values")
    sheet.append(["Account ID", "Note"])
    sheet.append(["ACC000000000171", "first"])
    sheet.append([None, "blank"])
    sheet.append(["ACC000000000171", "duplicate"])
    workbook.save(workbook_path)
    monkeypatch.setattr(bridge_module.QFileDialog, "getOpenFileName", lambda *args: (str(workbook_path), ""))
    selected = json.loads(bridge.chooseLookupFile())
    assert selected["ok"] and selected["data"]["sheets"] == ["Instructions", "Values"]
    header = json.loads(bridge.inspectLookupSheet(str(workbook_path), "Values"))
    assert header["ok"] and header["data"]["columns"] == ["Account ID", "Note"]
    values = json.loads(bridge.readLookupFile(json.dumps({"path": str(workbook_path), "sheet": "Values", "column": 0})))
    assert values["ok"] and values["data"]["values"] == ["ACC000000000171", "", "ACC000000000171"]


def test_related_account_enrichment_and_export_keep_input_order(tmp_path: Path, monkeypatch):
    bridge = DesktopBridge(LocalStore(tmp_path / "preferences.db"), OUTPUT / "training.db",
                           OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")
    source = TrainingAPI(OUTPUT / "training.db")
    opportunity = source.query("Opportunity", ["id", "account_id", "name"], limit=1)[0]
    account = source.query("Account", ["id", "billing_zip"], "id", opportunity["account_id"], 1)[0]
    request = {"object": "Opportunity", "lookupField": "id", "fields": ["id", "name"],
               "accountFields": ["billing_zip"],
               "values": [opportunity["id"], opportunity["id"], "", "OPP999999999999"]}
    api = json.loads(bridge.runLookup(json.dumps(request)))
    assert api["ok"] and api["data"]["summary"] == {
        "inputs": 4, "matched": 2, "unmatched": 2, "multiple": 0, "returnedRecords": 2,
        "notProcessed": 0}
    rows = api["data"]["results"]
    assert [row["input"] for row in rows] == request["values"]
    assert rows[0]["matches"][0] == {"id": opportunity["id"], "name": opportunity["name"]}
    assert rows[0]["accountMatches"] == [{"billing_zip": account["billing_zip"]}]
    assert rows[1]["accountMatches"] == rows[0]["accountMatches"]
    assert rows[2]["accountMatches"] == [] and rows[3]["accountMatches"] == []
    assert json.loads(bridge.setSource("excel"))["ok"]
    excel = json.loads(bridge.runLookup(json.dumps(request)))
    assert excel["ok"] and excel["data"]["results"] == rows

    destination = tmp_path / "opportunities.xlsx"
    monkeypatch.setattr(bridge_module.QFileDialog, "getSaveFileName", lambda *args: (str(destination), "Excel workbook (*.xlsx)"))
    monkeypatch.setattr(bridge_module.QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    exported = json.loads(bridge.exportLookup(json.dumps({
        "object": "Opportunity", "source": "excel", "fields": request["fields"],
        "accountFields": request["accountFields"], "results": rows})))
    assert exported["ok"] and exported["data"]["rows"] == 4
    workbook = load_workbook(destination, read_only=True, data_only=True)
    assert workbook["Input results"]["F1"].value == "Account.billing_zip"
    assert workbook["Input results"]["F2"].value == account["billing_zip"]
    assert workbook["Input results"]["F3"].value == account["billing_zip"]
    assert workbook["Input results"]["F4"].value is None
    assert workbook["Matched records"].max_row == 3
    workbook.close()

    csv_path = tmp_path / "opportunities.csv"
    monkeypatch.setattr(bridge_module.QFileDialog, "getSaveFileName", lambda *args: (str(csv_path), "CSV file (*.csv)"))
    exported = json.loads(bridge.exportLookup(json.dumps({
        "object": "Opportunity", "source": "api", "fields": request["fields"],
        "accountFields": request["accountFields"], "results": rows})))
    assert exported["ok"] and exported["data"]["rows"] == 4
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        csv_rows = list(csv.reader(handle))
    assert csv_rows[0][-1] == "Account.billing_zip"
    assert csv_rows[1][-1] == account["billing_zip"]
    assert csv_rows[3][-1] == ""


def test_lookup_batch_stop_preserves_completed_order_and_marks_rest(tmp_path: Path):
    source = TrainingAPI(OUTPUT / "training.db")
    values = ["ACC000000000001", "", "ACC000000000001", "ACC999999999999"]
    progress = []
    result = run_lookup_batch(source, {"object": "Account", "lookupField": "id",
                                       "fields": ["id", "name"], "values": values},
                              lambda index, total: progress.append((index, total)),
                              lambda: len(progress) >= 2)
    assert [row["input"] for row in result["results"]] == values
    assert [row["position"] for row in result["results"]] == [1, 2, 3, 4]
    assert [row["status"] for row in result["results"]] == ["Matched", "Unmatched", "Not processed", "Not processed"]
    assert progress == [(1, 4), (2, 4)]
    assert result["summary"] == {"inputs": 4, "matched": 1, "unmatched": 1,
                                 "multiple": 0, "returnedRecords": 1, "notProcessed": 2}
    assert not result["completed"]


def test_lookup_background_bridge_progress_stop_and_busy_guard(tmp_path: Path):
    app = QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    bridge = DesktopBridge(LocalStore(tmp_path / "preferences.db"), OUTPUT / "training.db",
                           OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")
    values = [f"ACC{number:012d}" for number in range(1, 1001)]
    request = {"object": "Account", "lookupField": "id", "fields": ["id", "name"], "values": values}
    completed = []
    failures = []
    updates = []
    bridge.lookupProgress.connect(lambda index, total: updates.append((index, total)))
    bridge.lookupFinished.connect(lambda value: (completed.append(json.loads(value)), loop.quit()))
    bridge.lookupFailed.connect(lambda message: (failures.append(message), loop.quit()))
    started = json.loads(bridge.startLookup(json.dumps(request)))
    assert started["ok"] and started["data"]["inputs"] == 1000
    assert not json.loads(bridge.startLookup(json.dumps(request)))["ok"]
    assert json.loads(bridge.stopLookup())["ok"]
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    assert bridge._lookup_worker is not None
    bridge._lookup_worker.wait()
    assert not failures and len(completed) == 1
    result = completed[0]
    assert result["source"] == "api" and not result["completed"]
    assert result["summary"]["notProcessed"] > 0
    assert len(result["results"]) == 1000
    assert [row["input"] for row in result["results"]] == values
    first_unprocessed = next(index for index, row in enumerate(result["results"])
                             if row["status"] == "Not processed")
    assert all(row["status"] == "Not processed" for row in result["results"][first_unprocessed:])
    assert not updates or all(total == 1000 for _, total in updates)

