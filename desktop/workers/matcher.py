"""Background matcher worker for local training files and data sources."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import joblib
from PySide6.QtCore import QThread, Signal

from backend.data.matcher_files import read_mapped_file
from backend.data.schema import OBJECTS
from backend.engines.matcher import MatcherEngine
from backend.engines.matcher_model import model_suggestion, train_model
from backend.engines.merge import clean_account_id


class MatcherWorker(QThread):
    activity = Signal(str)
    progress = Signal(int, int, str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, source, request: dict, model_path: Path):
        super().__init__()
        self.source = source
        self.request = request
        self.model_path = model_path
        self.stop_requested = threading.Event()

    def request_stop(self) -> None:
        self.stop_requested.set()

    def _training_accounts(self) -> list[dict]:
        rows = []
        offset = 0
        fields = OBJECTS["Account"][1]
        while True:
            page = self.source.query("Account", fields, limit=1000, offset=offset)
            rows.extend(page)
            self.activity.emit(f"Loaded {len(rows)} training Accounts")
            if len(page) < 1000: break
            offset += len(page)
        return rows

    def _input_records(self, specification: dict) -> list[dict]:
        kind = specification["type"]
        if kind == "file":
            self.activity.emit("Reading incoming training file")
            return read_mapped_file(specification["path"], specification["sheet"], specification["mapping"])
        if kind == "training_ids":
            records = []
            for raw in specification["ids"]:
                account_id = clean_account_id(raw)
                found = self.source.query("Account", OBJECTS["Account"][1], "id", account_id, 1)
                if not found: raise ValueError(f"Training Account not found: {account_id}")
                records.append(found[0])
            return records
        raise ValueError("Unknown matcher input source")

    def run(self) -> None:
        try:
            incoming = self._input_records(self.request["incoming"])
            if len(incoming) > 10000:
                raise ValueError("Match at most 10,000 incoming rows per run")
            if self.request["mode"] == "within":
                reference = incoming
                within = True
            elif self.request["mode"] == "compare":
                spec = self.request["reference"]
                reference = (self._training_accounts() if spec["type"] == "training" else
                             self._input_records(spec))
                within = False
            else:
                raise ValueError("Choose compare or within-file mode")
            if len(reference) > 20000:
                raise ValueError("Reference dataset must contain at most 20,000 rows")
            self.activity.emit(f"Indexing {len(reference)} reference Accounts")
            engine = MatcherEngine(reference)
            results = engine.match(incoming, self.request["matchingMode"], self.request["selectedFields"], within,
                                   lambda index, total, result: self.progress.emit(index, total, json.dumps(result)),
                                   self.stop_requested.is_set)
            if self.model_path.is_file():
                saved_model = joblib.load(self.model_path)
                for result in results:
                    best = result.get("best_match")
                    if best:
                        result["model_suggestion"] = model_suggestion(self.model_path, best, saved_model)
            self.completed.emit(json.dumps(results))
        except Exception as error:
            self.failed.emit(str(error))


class MatcherTrainingWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, database: Path, manifest: Path, reviews: list[dict], model_path: Path):
        super().__init__()
        self.database = database
        self.manifest = manifest
        self.reviews = reviews
        self.model_path = model_path

    def run(self) -> None:
        try:
            report = train_model(self.database, self.manifest, self.reviews, self.model_path)
            self.completed.emit(json.dumps(report))
        except Exception as error:
            self.failed.emit(str(error))
