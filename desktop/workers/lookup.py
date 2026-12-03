"""Background local lookup with cooperative Stop and bounded progress signals."""

from __future__ import annotations

import json
import threading

from PySide6.QtCore import QThread, Signal

from backend.engines.lookup import run_lookup_batch


class LookupWorker(QThread):
    progress = Signal(int, int)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, source, request: dict, source_label: str):
        super().__init__()
        self.source = source
        self.request = request
        self.source_label = source_label
        self.stop_requested = threading.Event()

    def request_stop(self) -> None:
        self.stop_requested.set()

    def run(self) -> None:
        try:
            step = max(1, len(self.request["values"]) // 100)

            def report(index: int, total: int) -> None:
                if index == total or index % step == 0:
                    self.progress.emit(index, total)

            result = run_lookup_batch(self.source, self.request, report, self.stop_requested.is_set)
            result["source"] = self.source_label
            self.completed.emit(json.dumps(result))
        except Exception as error:
            self.failed.emit(str(error))
