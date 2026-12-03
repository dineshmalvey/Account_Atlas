"""Narrow, local-only interface exposed to the React view."""

from __future__ import annotations

import json
import csv
import sqlite3
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from backend.data.schema import OBJECTS
from backend.data.sources import DataSourceError, TrainingAPI, TrainingExcel, describe, refresh_workbook
from backend.data.matcher_files import preview_file, normalized_preview
from backend.engines.matcher import MATCH_FIELDS
from backend.engines.lookup import run_lookup_batch, validate_lookup_request
from backend.engines.matcher_verification import verify_candidate
from backend.engines.merge import parse_pairs
from backend.exports.location import export_location
from backend.exports.matcher import export_matcher
from backend.exports.health import export_health
from backend.exports.merge import export_merge
from backend.persistence import LocalStore
from backend.training import TrainingCenter
from desktop.workers.merge import MergeWorker
from desktop.workers.lookup import LookupWorker
from desktop.workers.location import LocationWorker
from desktop.workers.matcher import MatcherWorker, MatcherTrainingWorker
from desktop.workers.health import HealthWorker
from desktop.workers.board import BoardWorker
from desktop.workers.reset import ResetWorker


class WorkbookRefreshWorker(QThread):
    progress = Signal(str)
    result = Signal(bool, str)

    def __init__(self, database: Path, workbook: Path):
        super().__init__()
        self.database = database
        self.workbook = workbook

    def run(self) -> None:
        try:
            refresh_workbook(self.database, self.workbook, self.progress.emit)
            self.result.emit(True, "Training workbook refreshed")
        except (OSError, ValueError, sqlite3.Error) as error:
            self.result.emit(False, str(error))


class DesktopBridge(QObject):
    refreshProgress = Signal(str)
    refreshFinished = Signal(bool, str)
    lookupProgress = Signal(int, int)
    lookupFinished = Signal(str)
    lookupFailed = Signal(str)
    mergeProgress = Signal(int, int, str)
    mergeFinished = Signal(str)
    mergeFailed = Signal(str)
    locationProgress = Signal(int, int, str)
    locationFinished = Signal(str)
    locationFailed = Signal(str)
    matcherActivity = Signal(str)
    matcherProgress = Signal(int, int, str)
    matcherFinished = Signal(str)
    matcherFailed = Signal(str)
    matcherTrainingFinished = Signal(str)
    matcherTrainingFailed = Signal(str)
    healthProgress = Signal(int, int, str)
    healthFinished = Signal(str)
    healthFailed = Signal(str)
    boardFinished = Signal(str)
    boardFailed = Signal(str)
    resetProgress = Signal(str)
    resetFinished = Signal(str)
    resetFailed = Signal(str)

    def __init__(self, store: LocalStore, database: Path, workbook: Path, cache_dir: Path):
        super().__init__()
        self.store = store
        self.database = database
        self.workbook = workbook
        self.api = TrainingAPI(database)
        self.excel = TrainingExcel(workbook, cache_dir)
        self._refresh_worker: WorkbookRefreshWorker | None = None
        self._lookup_worker: LookupWorker | None = None
        self._merge_worker: MergeWorker | None = None
        self._location_worker: LocationWorker | None = None
        self._matcher_worker: MatcherWorker | None = None
        self._matcher_training_worker: MatcherTrainingWorker | None = None
        self._health_worker: HealthWorker | None = None
        self._board_worker: BoardWorker | None = None
        self._board_dir = store.path.parent / "review-board"
        self._training = TrainingCenter(store, database.parent / "scenario_manifest.json",
                                        database.parent / "answer_keys.json")
        self._reset_worker: ResetWorker | None = None
        self._matcher_model_path = store.path.parent / "matcher-model.joblib"

    def _source(self):
        self._ensure_reset_idle()
        return self.excel if self.store.get_preference("source", "api") == "excel" else self.api

    def _ensure_reset_idle(self) -> None:
        if self._reset_worker and self._reset_worker.isRunning():
            raise DataSourceError("Training data reset is running")

    @staticmethod
    def _reply(action):
        try:
            return json.dumps({"ok": True, "data": action()})
        except (DataSourceError, OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            return json.dumps({"ok": False, "error": str(error)})

    @Slot(result=str)
    def bootstrap(self) -> str:
        return json.dumps({
            "training": True,
            "source": self.store.get_preference("source", "api"),
            "reduceMotion": self.store.get_preference("reduce_motion", "false") == "true",
            "desktop": True,
        })

    @Slot(str, result=str)
    def setSource(self, source: str) -> str:
        if self._reset_worker and self._reset_worker.isRunning():
            return json.dumps({"ok": False, "error": "Training data reset is running"})
        if source not in {"api", "excel"}:
            return json.dumps({"ok": False, "error": "Unknown training data source"})
        self.store.set_preference("source", source)
        self.store.log_event("source_changed", {"source": source})
        return json.dumps({"ok": True, "source": source})

    @Slot(bool, result=str)
    def setReduceMotion(self, enabled: bool) -> str:
        self.store.set_preference("reduce_motion", "true" if enabled else "false")
        return json.dumps({"ok": True, "reduceMotion": enabled})

    @Slot(result=str)
    def history(self) -> str:
        return json.dumps(self.store.recent_events())

    @Slot(result=str)
    def dataStatus(self) -> str:
        def status():
            source = self.store.get_preference("source", "api")
            stat = self.workbook.stat()
            return {"source": source, "ready": self.database.is_file() and self.workbook.is_file(),
                    "workbookUpdated": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
                    "indexStatus": self.excel.index.status or "Index loads on first use",
                    "accountCount": self._source().count("Account")}
        return self._reply(status)

    @Slot(result=str)
    def objects(self) -> str:
        return self._reply(lambda: [{"name": name, "label": describe(name)["label"]} for name in OBJECTS])

    @Slot(str, result=str)
    def describeObject(self, object_name: str) -> str:
        return self._reply(lambda: self.api.describe(object_name) if self.store.get_preference("source", "api") == "api" else describe(object_name))

    @Slot(str, result=str)
    def runLookup(self, request_json: str) -> str:
        def run():
            source_label = self.store.get_preference("source", "api")
            result = run_lookup_batch(self._source(), json.loads(request_json))
            result["source"] = source_label
            self.store.log_event("lookup_completed", {"object": result["object"], "source": source_label,
                                                       **result["summary"]})
            return result
        return self._reply(run)

    @Slot(str, result=str)
    def startLookup(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._lookup_worker and self._lookup_worker.isRunning():
                raise DataSourceError("A Data Lookup batch is already running")
            request = validate_lookup_request(json.loads(request_json))
            source_label = self.store.get_preference("source", "api")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if source_label == "excel" else TrainingAPI(self.database))
            worker = LookupWorker(source, request, source_label)
            self._lookup_worker = worker
            worker.progress.connect(self.lookupProgress)
            worker.completed.connect(self._on_lookup_finished)
            worker.failed.connect(self.lookupFailed)
            worker.start()
            return {"started": True, "inputs": len(request["values"]), "source": source_label}
        return self._reply(start)

    @Slot(result=str)
    def stopLookup(self) -> str:
        if not self._lookup_worker or not self._lookup_worker.isRunning():
            return json.dumps({"ok": False, "error": "No Data Lookup batch is running"})
        self._lookup_worker.request_stop()
        return json.dumps({"ok": True, "data": {"stopping": True}})

    @Slot(str)
    def _on_lookup_finished(self, result_json: str) -> None:
        result = json.loads(result_json)
        self.store.log_event("lookup_completed", {"object": result["object"], "source": result["source"],
                                                   **result["summary"]})
        self.lookupFinished.emit(result_json)

    @staticmethod
    def _choose_data_file(title: str) -> dict:
        filename, _ = QFileDialog.getOpenFileName(None, title, "", "Data files (*.csv *.xlsx)")
        if not filename:
            return {"cancelled": True}
        path = Path(filename)
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            columns = rows[0] if rows else []
            sheets = ["CSV"]
        elif path.suffix.lower() == ".xlsx":
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                sheets = workbook.sheetnames
                rows = list(workbook.worksheets[0].values)
                columns = [str(value or "") for value in rows[0]] if rows else []
            finally:
                workbook.close()
        else:
            raise DataSourceError("Choose a CSV or XLSX file")
        return {"path": filename, "sheets": sheets, "columns": columns}

    @Slot(result=str)
    def chooseLookupFile(self) -> str:
        return self._reply(lambda: self._choose_data_file("Import training lookup values"))

    @Slot(result=str)
    def chooseMergeFile(self) -> str:
        return self._reply(lambda: self._choose_data_file("Import training merge pairs"))

    @Slot(str, str, result=str)
    def inspectLookupSheet(self, filename: str, sheet_name: str) -> str:
        def inspect():
            path = Path(filename)
            if path.suffix.lower() != ".xlsx":
                raise DataSourceError("Choose an XLSX workbook")
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                if sheet_name not in workbook: raise DataSourceError("Unknown worksheet")
                header = next(workbook[sheet_name].values, ())
                return {"columns": [str(value or "") for value in header]}
            finally:
                workbook.close()
        return self._reply(inspect)

    @Slot(str, result=str)
    def readLookupFile(self, request_json: str) -> str:
        def read():
            request = json.loads(request_json)
            path = Path(request["path"])
            sheet_name = request["sheet"]
            column = int(request["column"])
            if path.suffix.lower() == ".csv":
                if sheet_name != "CSV": raise DataSourceError("Unknown CSV sheet")
                with path.open("r", encoding="utf-8-sig", newline="") as handle:
                    rows = list(csv.reader(handle))
            elif path.suffix.lower() == ".xlsx":
                workbook = load_workbook(path, read_only=True, data_only=True)
                try:
                    if sheet_name not in workbook: raise DataSourceError("Unknown worksheet")
                    rows = list(workbook[sheet_name].values)
                finally:
                    workbook.close()
            else: raise DataSourceError("Choose a CSV or XLSX file")
            if not rows or not 0 <= column < len(rows[0]): raise DataSourceError("Invalid input column")
            values = [str(row[column]) if column < len(row) and row[column] is not None else "" for row in rows[1:]]
            return {"values": values, "count": len(values)}
        return self._reply(read)

    @Slot(str, result=str)
    def readMergePairsFile(self, request_json: str) -> str:
        def read():
            request = json.loads(request_json)
            path = Path(request["path"])
            sheet_name = request["sheet"]
            retain_column = int(request["retainColumn"])
            dissolve_column = int(request["dissolveColumn"])
            if path.suffix.lower() == ".csv":
                if sheet_name != "CSV": raise DataSourceError("Unknown CSV sheet")
                with path.open("r", encoding="utf-8-sig", newline="") as handle:
                    rows = list(csv.reader(handle))
            elif path.suffix.lower() == ".xlsx":
                workbook = load_workbook(path, read_only=True, data_only=True)
                try:
                    if sheet_name not in workbook: raise DataSourceError("Unknown worksheet")
                    rows = list(workbook[sheet_name].values)
                finally:
                    workbook.close()
            else:
                raise DataSourceError("Choose a CSV or XLSX file")
            if not rows or not rows[0]: raise DataSourceError("The file needs a header row")
            if retain_column == dissolve_column or not all(0 <= column < len(rows[0]) for column in (retain_column, dissolve_column)):
                raise DataSourceError("Choose two different Account ID columns")
            if len(rows) < 2: raise DataSourceError("The file has no Account pairs")
            if len(rows) - 1 > 1000: raise DataSourceError("Import at most 1,000 Account pairs per batch")
            retained = [str(row[retain_column]).strip() if retain_column < len(row) and row[retain_column] is not None else ""
                        for row in rows[1:]]
            dissolving = [str(row[dissolve_column]).strip() if dissolve_column < len(row) and row[dissolve_column] is not None else ""
                          for row in rows[1:]]
            return {"retained": retained, "dissolving": dissolving, "count": len(retained)}
        return self._reply(read)

    @Slot(str, result=str)
    def exportLookup(self, request_json: str) -> str:
        def export():
            request = json.loads(request_json)
            results = request["results"]
            fields = request["fields"]
            account_fields = request.get("accountFields", [])
            if not isinstance(results, list) or not isinstance(fields, list) or not isinstance(account_fields, list):
                raise DataSourceError("Invalid export data")
            if any(field not in OBJECTS["Account"][1] for field in account_fields):
                raise DataSourceError("Invalid Account export field")
            suggested = f"Account_Atlas_Training_{datetime.now().strftime('%m-%d-%Y_%H-%M')}.xlsx"
            downloads = Path.home() / "Downloads"
            filename, selected = QFileDialog.getSaveFileName(None, "Export training lookup", str(downloads / suggested),
                                                             "Excel workbook (*.xlsx);;CSV file (*.csv)")
            if not filename: return {"cancelled": True}
            path = Path(filename)
            if path.suffix.lower() not in {".xlsx", ".csv"}:
                path = path.with_suffix(".csv" if "CSV" in selected else ".xlsx")
            flat = []
            for item in results:
                matches = item["matches"] or [None]
                account_matches = item.get("accountMatches", [])
                for index, match in enumerate(matches):
                    account = account_matches[index] if index < len(account_matches) else None
                    flat.append([item["position"], item["input"], item["status"],
                                 *[(match or {}).get(field, "") for field in fields],
                                 *[(account or {}).get(field, "") for field in account_fields]])
            header = ["Input position", "Input value", "Status", *fields,
                      *[f"Account.{field}" for field in account_fields]]
            if path.suffix.lower() == ".csv":
                with path.open("w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.writer(handle); writer.writerow(header); writer.writerows(flat)
            else:
                workbook = Workbook(); sheet = workbook.active; sheet.title = "Input results"
                sheet.append(header)
                for row in flat: sheet.append(row)
                for cell in sheet[1]:
                    cell.fill = PatternFill("solid", fgColor="132638")
                    cell.font = Font(color="F1F6FA", bold=True)
                for column in sheet.columns:
                    letter = column[0].column_letter
                    sheet.column_dimensions[letter].width = min(40, max(16, max(len(str(cell.value or "")) for cell in column[:100]) + 2))
                sheet.freeze_panes = "A2"; sheet.auto_filter.ref = sheet.dimensions
                for row in sheet.iter_rows(min_row=2):
                    for cell in row[1:]: cell.number_format = "@"
                matched = workbook.create_sheet("Matched records")
                matched.append(header)
                for row in flat:
                    if row[2] == "Matched": matched.append(row)
                for cell in matched[1]:
                    cell.fill = PatternFill("solid", fgColor="132638")
                    cell.font = Font(color="F1F6FA", bold=True)
                matched.freeze_panes = "A2"; matched.auto_filter.ref = matched.dimensions
                detail = workbook.create_sheet("Run details")
                detail.append(["Object", request["object"]]); detail.append(["Source", request["source"]])
                detail.append(["Exported at", datetime.now().astimezone().isoformat(timespec="seconds")])
                detail.append(["Input count", len(results)])
                detail.append(["Returned rows", len(flat)])
                detail.append(["Account enrichment fields", ", ".join(account_fields)])
                workbook.save(path)
            self.store.log_event("lookup_exported", {"path": str(path), "rows": len(flat)})
            if QMessageBox.question(None, "Export saved", "Export saved successfully. Would you like to open the file?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return {"path": str(path), "rows": len(flat)}
        return self._reply(export)

    @Slot(result=str)
    def refreshWorkbook(self) -> str:
        if self._reset_worker and self._reset_worker.isRunning():
            return json.dumps({"ok": False, "error": "Training data reset is running"})
        if self._refresh_worker and self._refresh_worker.isRunning():
            return json.dumps({"ok": False, "error": "Workbook refresh is already running"})
        worker = WorkbookRefreshWorker(self.database, self.workbook)
        self._refresh_worker = worker
        worker.progress.connect(self.refreshProgress)
        worker.result.connect(self._on_refresh_finished)
        worker.start()
        return json.dumps({"ok": True, "data": {"status": "Workbook refresh started"}})

    @Slot(bool, str)
    def _on_refresh_finished(self, ok: bool, message: str) -> None:
        if ok:
            self.excel.index.invalidate()
            self.store.log_event("workbook_refreshed", {})
        self.refreshFinished.emit(ok, message)

    @Slot(str, result=str)
    def startMerge(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._merge_worker and self._merge_worker.isRunning():
                raise DataSourceError("A merge checklist batch is already running")
            request = json.loads(request_json)
            pairs = parse_pairs(request["mode"], request["retained"], request["dissolving"])
            if len(pairs) > 1000:
                raise DataSourceError("Run at most 1,000 merge pairs per batch")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if self.store.get_preference("source", "api") == "excel" else TrainingAPI(self.database))
            worker = MergeWorker(source, pairs)
            self._merge_worker = worker
            worker.progress.connect(self.mergeProgress)
            worker.completed.connect(self._on_merge_finished)
            worker.failed.connect(self.mergeFailed)
            worker.start()
            return {"started": True, "pairs": len(pairs), "source": self.store.get_preference("source", "api")}
        return self._reply(start)

    @Slot(result=str)
    def stopMerge(self) -> str:
        if not self._merge_worker or not self._merge_worker.isRunning():
            return json.dumps({"ok": False, "error": "No merge checklist batch is running"})
        self._merge_worker.request_stop()
        return json.dumps({"ok": True, "data": {"stopping": True}})

    @Slot(str)
    def _on_merge_finished(self, results_json: str) -> None:
        results = json.loads(results_json)
        self.store.log_event("merge_batch_completed", {
            "pairs": len(results), "escalate": sum(result["verdict"] == "Escalate" for result in results),
            "manual_review": sum(result["verdict"] == "Manual Review" for result in results),
            "ready": sum(result["verdict"] == "Ready to Merge" for result in results),
            "not_processed": sum(result["verdict"] == "Not processed" for result in results),
        })
        self.mergeFinished.emit(results_json)

    @Slot(str, result=str)
    def saveMergeReview(self, request_json: str) -> str:
        def save():
            request = json.loads(request_json)
            self.store.save_merge_review(request["retainId"], request["dissolveId"],
                                         bool(request["reviewed"]), str(request["notes"]))
            return self.store.get_merge_review(request["retainId"], request["dissolveId"])
        return self._reply(save)

    @Slot(str, str, result=str)
    def getMergeReview(self, retain_id: str, dissolve_id: str) -> str:
        return self._reply(lambda: self.store.get_merge_review(retain_id, dissolve_id))

    @Slot(str, result=str)
    def exportMerge(self, request_json: str) -> str:
        def export():
            request = json.loads(request_json)
            results = request["results"]
            if not isinstance(results, list):
                raise DataSourceError("Invalid merge results")
            suggested = f"Account_Atlas_Training_Merge_{datetime.now().strftime('%m-%d-%Y_%H-%M')}.xlsx"
            filename, selected = QFileDialog.getSaveFileName(
                None, "Export merge checklist", str(Path.home() / "Downloads" / suggested),
                "Excel workbook (*.xlsx);;CSV file (*.csv)")
            if not filename: return {"cancelled": True}
            path = Path(filename)
            if path.suffix.lower() not in {".xlsx", ".csv"}:
                path = path.with_suffix(".csv" if "CSV" in selected else ".xlsx")
            count = export_merge(path, results, request["source"])
            self.store.log_event("merge_exported", {"path": str(path), "pairs": count})
            if QMessageBox.question(None, "Export saved", "Export saved successfully. Would you like to open the file?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return {"path": str(path), "pairs": count}
        return self._reply(export)

    @Slot(str, result=str)
    def startLocation(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._location_worker and self._location_worker.isRunning():
                raise DataSourceError("A Location Analyzer batch is already running")
            request = json.loads(request_json)
            mode = request["mode"]
            parent_id = str(request["parentId"])
            children = request.get("childIds", [])
            if mode not in {"manual", "hierarchy"}:
                raise DataSourceError("Unknown Location Analyzer mode")
            if not isinstance(children, list) or len(children) > 1000 or any(not isinstance(value, str) for value in children):
                raise DataSourceError("Provide up to 1,000 child Account IDs")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if self.store.get_preference("source", "api") == "excel" else TrainingAPI(self.database))
            worker = LocationWorker(source, mode, parent_id, children)
            self._location_worker = worker
            worker.progress.connect(self.locationProgress)
            worker.completed.connect(self._on_location_finished)
            worker.failed.connect(self.locationFailed)
            worker.start()
            return {"started": True, "source": self.store.get_preference("source", "api")}
        return self._reply(start)

    @Slot(result=str)
    def stopLocation(self) -> str:
        if not self._location_worker or not self._location_worker.isRunning():
            return json.dumps({"ok": False, "error": "No Location Analyzer batch is running"})
        self._location_worker.request_stop()
        return json.dumps({"ok": True, "data": {"stopping": True}})

    @Slot(str)
    def _on_location_finished(self, results_json: str) -> None:
        results = json.loads(results_json)
        self.store.log_event("location_batch_completed", {
            "children": len(results),
            "eligible": sum(result["eligibility"] == "Eligible" for result in results),
            "hold": sum(result["eligibility"] == "Hold - Review" for result in results),
            "excluded": sum(result["eligibility"] == "Excluded" for result in results),
            "not_processed": sum(result["eligibility"] == "Not processed" for result in results),
        })
        self.locationFinished.emit(results_json)

    @Slot(str, result=str)
    def exportLocation(self, request_json: str) -> str:
        def export():
            request = json.loads(request_json)
            results = request["results"]
            if not isinstance(results, list): raise DataSourceError("Invalid Location Analyzer results")
            suggested = f"Account_Atlas_Training_Locations_{datetime.now().strftime('%m-%d-%Y_%H-%M')}.xlsx"
            filename, selected = QFileDialog.getSaveFileName(
                None, "Export location analysis", str(Path.home() / "Downloads" / suggested),
                "Excel workbook (*.xlsx);;CSV file (*.csv)")
            if not filename: return {"cancelled": True}
            path = Path(filename)
            if path.suffix.lower() not in {".xlsx", ".csv"}:
                path = path.with_suffix(".csv" if "CSV" in selected else ".xlsx")
            count = export_location(path, results, request["source"], request.get("additionalFields", []))
            self.store.log_event("location_exported", {"path": str(path), "children": count})
            if QMessageBox.question(None, "Export saved", "Export saved successfully. Would you like to open the file?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return {"path": str(path), "children": count}
        return self._reply(export)

    @Slot(str, str, result=str)
    def previewMatcherFile(self, filename: str, sheet: str) -> str:
        return self._reply(lambda: preview_file(Path(filename), sheet or None))

    @Slot(str, result=str)
    def normalizedMatcherPreview(self, request_json: str) -> str:
        def preview():
            request = json.loads(request_json)
            return normalized_preview(Path(request["path"]), request["sheet"], request["mapping"])
        return self._reply(preview)

    @Slot(str, result=str)
    def startMatcher(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._matcher_worker and self._matcher_worker.isRunning():
                raise DataSourceError("An Account Matcher run is already running")
            request = json.loads(request_json)
            if request.get("mode") not in {"compare", "within"}:
                raise DataSourceError("Unknown matcher mode")
            if request.get("matchingMode") not in {"basic", "detailed"}:
                raise DataSourceError("Unknown matching method")
            selected = request.get("selectedFields", [])
            if not isinstance(selected, list) or not selected or any(field not in MATCH_FIELDS for field in selected):
                raise DataSourceError("Select valid matcher fields")
            incoming = request["incoming"]
            if incoming.get("type") == "training_ids":
                if not isinstance(incoming.get("ids"), list) or len(incoming["ids"]) > 10000:
                    raise DataSourceError("Provide up to 10,000 training Account IDs")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if self.store.get_preference("source", "api") == "excel" else TrainingAPI(self.database))
            worker = MatcherWorker(source, request, self._matcher_model_path)
            self._matcher_worker = worker
            worker.activity.connect(self.matcherActivity)
            worker.progress.connect(self.matcherProgress)
            worker.completed.connect(self._on_matcher_finished)
            worker.failed.connect(self.matcherFailed)
            worker.start()
            return {"started": True, "source": self.store.get_preference("source", "api")}
        return self._reply(start)

    @Slot(result=str)
    def stopMatcher(self) -> str:
        if not self._matcher_worker or not self._matcher_worker.isRunning():
            return json.dumps({"ok": False, "error": "No Account Matcher run is running"})
        self._matcher_worker.request_stop()
        return json.dumps({"ok": True, "data": {"stopping": True}})

    @Slot(str)
    def _on_matcher_finished(self, results_json: str) -> None:
        results = json.loads(results_json)
        self.store.log_event("matcher_completed", {
            "incoming": len(results),
            "high": sum(result["confidence"] == "High" for result in results),
            "medium": sum(result["confidence"] == "Medium / Review needed" for result in results),
            "no_match": sum(result["confidence"] == "No Match" for result in results),
            "not_processed": sum(result["confidence"] == "Not processed" for result in results),
        })
        self.matcherFinished.emit(results_json)

    @Slot(str, result=str)
    def saveMatcherReview(self, request_json: str) -> str:
        def save():
            request = json.loads(request_json)
            self.store.save_matcher_review(request["incomingKey"], request["candidateId"],
                                           request["decision"], request.get("notes", ""))
            return self.store.get_matcher_review(request["incomingKey"], request["candidateId"])
        return self._reply(save)

    @Slot(str, str, result=str)
    def getMatcherReview(self, incoming_key: str, candidate_id: str) -> str:
        return self._reply(lambda: self.store.get_matcher_review(incoming_key, candidate_id))

    @Slot(str, result=str)
    def verifyMatcherCandidate(self, request_json: str) -> str:
        def verify():
            request = json.loads(request_json)
            return verify_candidate(request["incoming"], request["candidate"],
                                    self.database.parent / "fictional_npi_registry.json")
        return self._reply(verify)

    @Slot(str, result=str)
    def exportMatcher(self, request_json: str) -> str:
        def export():
            request = json.loads(request_json)
            results = request["results"]
            if not isinstance(results, list): raise DataSourceError("Invalid Account Matcher results")
            suggested = f"Account_Atlas_Training_Matches_{datetime.now().strftime('%m-%d-%Y_%H-%M')}.xlsx"
            filename, selected = QFileDialog.getSaveFileName(
                None, "Export Account Matcher", str(Path.home() / "Downloads" / suggested),
                "Excel workbook (*.xlsx);;CSV file (*.csv)")
            if not filename: return {"cancelled": True}
            path = Path(filename)
            if path.suffix.lower() not in {".xlsx", ".csv"}:
                path = path.with_suffix(".csv" if "CSV" in selected else ".xlsx")
            count = export_matcher(path, results, request["source"], request.get("mainMapping"),
                                   request.get("secondaryMapping"), request.get("additionalFields"))
            self.store.log_event("matcher_exported", {"path": str(path), "incoming": count})
            if QMessageBox.question(None, "Export saved", "Export saved successfully. Would you like to open the file?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return {"path": str(path), "incoming": count}
        return self._reply(export)

    @Slot(result=str)
    def trainMatcher(self) -> str:
        if self._reset_worker and self._reset_worker.isRunning():
            return json.dumps({"ok": False, "error": "Training data reset is running"})
        if self._matcher_training_worker and self._matcher_training_worker.isRunning():
            return json.dumps({"ok": False, "error": "Local matcher training is already running"})
        worker = MatcherTrainingWorker(self.database, self.database.parent / "scenario_manifest.json",
                                       self.store.all_matcher_reviews(), self._matcher_model_path)
        self._matcher_training_worker = worker
        worker.completed.connect(self._on_matcher_training_finished)
        worker.failed.connect(self.matcherTrainingFailed)
        worker.start()
        return json.dumps({"ok": True, "data": {"started": True}})

    @Slot(str)
    def _on_matcher_training_finished(self, report_json: str) -> None:
        report = json.loads(report_json)
        self.store.log_event("matcher_model_trained", {"samples": report["samples"],
                                                        "held_out_accuracy": report["held_out_test"]["accuracy"]})
        self.matcherTrainingFinished.emit(report_json)

    @Slot(str, result=str)
    def startHealth(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._health_worker and self._health_worker.isRunning():
                raise DataSourceError("A Health Check run is already running")
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise DataSourceError("Invalid Health Check request")
            source_name = self.store.get_preference("source", "api")
            source = TrainingExcel(self.workbook, self.excel.index.cache_dir) if source_name == "excel" else TrainingAPI(self.database)
            worker = HealthWorker(source, self.database.parent / "fictional_npi_registry.json",
                                  request, self.store.previous_health_end(), source_name)
            self._health_worker = worker
            worker.progress.connect(self.healthProgress)
            worker.completed.connect(self._on_health_finished)
            worker.failed.connect(self.healthFailed)
            worker.start()
            return {"started": True, "source": source_name}
        return self._reply(start)

    @Slot(result=str)
    def stopHealth(self) -> str:
        if not self._health_worker or not self._health_worker.isRunning():
            return json.dumps({"ok": False, "error": "No Health Check run is running"})
        self._health_worker.request_stop()
        return json.dumps({"ok": True, "data": {"stopping": True}})

    @Slot(str)
    def _on_health_finished(self, result_json: str) -> None:
        result = json.loads(result_json)
        source = self._health_worker.source_name if self._health_worker else self.store.get_preference("source", "api")
        run_id = self.store.save_health_run(result, source)
        result["run_id"] = run_id
        self.store.log_event("health_completed", {"run_id": run_id, "source": source,
                                                   "completed": result["completed"], **result["summary"]})
        self.healthFinished.emit(json.dumps(result))

    @Slot(result=str)
    def healthHistory(self) -> str:
        return self._reply(self.store.health_history)

    @Slot(int, result=str)
    def healthRun(self, run_id: int) -> str:
        return self._reply(lambda: self.store.health_run(run_id))

    @Slot(str, result=str)
    def saveHealthReview(self, request_json: str) -> str:
        def save():
            request = json.loads(request_json)
            return self.store.save_health_review(request["accountId"], bool(request["reviewed"]), request.get("notes", ""))
        return self._reply(save)

    @Slot(str, result=str)
    def getHealthReview(self, account_id: str) -> str:
        return self._reply(lambda: self.store.get_health_review(account_id))

    @Slot(str, result=str)
    def exportHealth(self, request_json: str) -> str:
        def export():
            request = json.loads(request_json)
            suggested = f"Account_Atlas_Training_Health_{datetime.now().strftime('%m-%d-%Y_%H-%M')}.xlsx"
            filename, selected = QFileDialog.getSaveFileName(
                None, "Export Health Check", str(Path.home() / "Downloads" / suggested),
                "Excel workbook (*.xlsx);;CSV file (*.csv)")
            if not filename:
                return {"cancelled": True}
            path = Path(filename)
            if path.suffix.lower() not in {".xlsx", ".csv"}:
                path = path.with_suffix(".csv" if "CSV" in selected else ".xlsx")
            result = self.store.health_run(int(request["runId"]))
            count = export_health(path, result, bool(request.get("flaggedOnly")), request.get("additionalFields"))
            self.store.log_event("health_exported", {"run_id": request["runId"], "path": str(path), "accounts": count})
            if QMessageBox.question(None, "Export saved", "Export saved successfully. Would you like to open the file?") == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return {"path": str(path), "accounts": count}
        return self._reply(export)

    @Slot(result=str)
    def boardItems(self) -> str:
        return self._reply(self.store.board_items)

    @Slot(str, result=str)
    def addBoardItem(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._board_worker and self._board_worker.isRunning():
                raise DataSourceError("A board item operation is already running")
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise DataSourceError("Invalid review item")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if self.store.get_preference("source", "api") == "excel" else TrainingAPI(self.database))
            worker = BoardWorker(self.store, source, self._board_dir, "add", request)
            self._start_board_worker(worker)
            return {"started": True}
        return self._reply(start)

    @Slot(str, result=str)
    def retryBoardItem(self, request_json: str) -> str:
        def start():
            self._ensure_reset_idle()
            if self._board_worker and self._board_worker.isRunning():
                raise DataSourceError("A board item operation is already running")
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise DataSourceError("Invalid review item")
            source = (TrainingExcel(self.workbook, self.excel.index.cache_dir)
                      if self.store.get_preference("source", "api") == "excel" else TrainingAPI(self.database))
            worker = BoardWorker(self.store, source, self._board_dir, "retry", request)
            self._start_board_worker(worker)
            return {"started": True}
        return self._reply(start)

    def _start_board_worker(self, worker: BoardWorker) -> None:
        self._board_worker = worker
        worker.completed.connect(self._on_board_finished)
        worker.failed.connect(self.boardFailed)
        worker.start()

    @Slot(str)
    def _on_board_finished(self, item_json: str) -> None:
        item = json.loads(item_json)
        self.store.log_event("board_item_updated", {"id": item["id"], "retain": item["retain_id"],
                                                    "dissolve": item["dissolve_id"],
                                                    "retry_status": item["retry_status"]})
        self.boardFinished.emit(item_json)

    @Slot(str, result=str)
    def saveBoardNotes(self, request_json: str) -> str:
        def save():
            request = json.loads(request_json)
            return self.store.update_board_item(int(request["itemId"]), notes=str(request.get("notes", "")))
        return self._reply(save)

    @Slot(int, str, result=str)
    def openBoardAttachment(self, item_id: int, kind: str) -> str:
        def open_attachment():
            item = self.store.board_item(item_id)
            attachment = next((value for value in item["attachments"] if value["kind"] == kind), None)
            allowed = (self._board_dir / "attachments").resolve()
            if (not attachment or not Path(attachment["path"]).resolve().is_relative_to(allowed)
                    or not Path(attachment["path"]).is_file()):
                raise DataSourceError("Attachment is unavailable")
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(attachment["path"])):
                raise DataSourceError("Could not open the local attachment")
            return {"opened": True}
        return self._reply(open_attachment)

    @Slot(int, str, result=str)
    def openBoardAccount(self, item_id: int, role: str) -> str:
        def open_account():
            if role not in {"retain", "dissolve"}:
                raise DataSourceError("Unknown Account link")
            item = self.store.board_item(item_id)
            uri = item["Retain_Acc_URL" if role == "retain" else "Dissolve_Acc_URL"]
            url = QUrl(uri)
            allowed = (self._board_dir / "accounts").resolve()
            if (not url.isLocalFile() or not Path(url.toLocalFile()).resolve().is_relative_to(allowed)
                    or not Path(url.toLocalFile()).is_file()):
                raise DataSourceError("Local Account page is unavailable")
            if not QDesktopServices.openUrl(url):
                raise DataSourceError("Could not open the local Account page")
            return {"opened": True}
        return self._reply(open_account)

    @Slot(result=str)
    def trainingCatalog(self) -> str:
        return self._reply(self._training.catalog)

    @Slot(result=str)
    def trainingProgress(self) -> str:
        return self._reply(self._training.progress)

    @Slot(str, result=str)
    def submitTraining(self, request_json: str) -> str:
        def submit():
            request = json.loads(request_json)
            return self._training.submit(request["scenarioId"], request["decision"],
                                         request.get("evidenceNotes", ""))
        return self._reply(submit)

    @Slot(str, result=str)
    def revealTraining(self, scenario_id: str) -> str:
        return self._reply(lambda: self._training.reveal(scenario_id))

    @Slot(result=str)
    def trainerView(self) -> str:
        return self._reply(self._training.trainer_view)

    @Slot(bool, result=str)
    def resetTrainingData(self, reset_progress: bool) -> str:
        def start():
            if self._reset_worker and self._reset_worker.isRunning():
                raise DataSourceError("Training data reset is already running")
            active = (self._refresh_worker, self._lookup_worker, self._merge_worker, self._location_worker,
                      self._matcher_worker, self._matcher_training_worker, self._health_worker,
                      self._board_worker)
            if any(worker and worker.isRunning() for worker in active):
                raise DataSourceError("Wait for running analysis or board work to finish before reset")
            worker = ResetWorker(self.database.parent, self.store, self._board_dir,
                                 self.excel.index.cache_dir, self._matcher_model_path, reset_progress)
            self._reset_worker = worker
            worker.progress.connect(self.resetProgress)
            worker.completed.connect(self._on_reset_finished)
            worker.failed.connect(self.resetFailed)
            worker.start()
            return {"started": True}
        return self._reply(start)

    @Slot(str)
    def _on_reset_finished(self, result_json: str) -> None:
        self.excel.index.invalidate()
        result = json.loads(result_json)
        self.store.log_event("training_data_reset", {"progress_reset": result["progress_reset"]})
        self.resetFinished.emit(result_json)

