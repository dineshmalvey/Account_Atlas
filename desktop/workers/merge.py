"""Responsive merge checklist batch worker with cooperative cancellation."""

from __future__ import annotations

import json
import threading
from datetime import date

from PySide6.QtCore import QThread, Signal

from backend.engines.merge import MergeEngine, MergePair


class MergeWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, source, pairs: list[MergePair], as_of: date | None = None):
        super().__init__()
        self.source = source
        self.pairs = pairs
        self.as_of = as_of
        self.stop_requested = threading.Event()

    def request_stop(self) -> None:
        self.stop_requested.set()

    def run(self) -> None:
        try:
            results = MergeEngine(self.source, self.as_of).analyze_batch(
                self.pairs,
                lambda index, total, result: self.progress.emit(index, total, json.dumps(result)),
                self.stop_requested.is_set,
            )
            self.completed.emit(json.dumps(results))
        except Exception as error:
            self.failed.emit(str(error))
