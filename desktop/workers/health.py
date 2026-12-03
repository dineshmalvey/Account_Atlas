"""Background Health Check worker."""

from __future__ import annotations

import json
import threading

from PySide6.QtCore import QThread, Signal

from backend.engines.health import HealthCheck


class HealthWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, source, registry_path, request: dict, previous_end: str, source_name: str):
        super().__init__()
        self.source = source
        self.registry_path = registry_path
        self.request = request
        self.previous_end = previous_end
        self.source_name = source_name
        self.stop_requested = threading.Event()

    def request_stop(self) -> None:
        self.stop_requested.set()

    def run(self) -> None:
        try:
            result = HealthCheck(self.source, self.registry_path).run(
                self.request, self.previous_end,
                lambda index, total, item: self.progress.emit(index, total, json.dumps(item)),
                self.stop_requested.is_set)
            self.completed.emit(json.dumps(result))
        except Exception as error:
            self.failed.emit(str(error))
