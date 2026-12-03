"""Background Location Analyzer worker with cooperative Stop behavior."""

from __future__ import annotations

import json
import threading

from PySide6.QtCore import QThread, Signal

from backend.engines.location import LocationAnalyzer


class LocationWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, source, mode: str, parent_id: str, child_ids: list[str]):
        super().__init__()
        self.source = source
        self.mode = mode
        self.parent_id = parent_id
        self.child_ids = child_ids
        self.stop_requested = threading.Event()

    def request_stop(self) -> None:
        self.stop_requested.set()

    def run(self) -> None:
        try:
            analyzer = LocationAnalyzer(self.source)
            parent_id, children = analyzer.resolve_children(self.mode, self.parent_id, self.child_ids)
            results = analyzer.analyze_batch(parent_id, children,
                lambda index, total, result: self.progress.emit(index, total, json.dumps(result)),
                self.stop_requested.is_set)
            self.completed.emit(json.dumps(results))
        except Exception as error:
            self.failed.emit(str(error))
