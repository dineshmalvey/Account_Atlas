"""Background local review-item creation and retry."""

from __future__ import annotations

import json

from PySide6.QtCore import QThread, Signal

from backend.board import ReviewBoard


class BoardWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, store, source, directory, action: str, request: dict):
        super().__init__()
        self.store = store
        self.source = source
        self.directory = directory
        self.action = action
        self.request = request

    def run(self) -> None:
        try:
            board = ReviewBoard(self.store, self.source, self.directory)
            if self.action == "add":
                item = board.add_pair(self.request["retainId"], self.request["dissolveId"],
                                      self.request["requestType"], self.request.get("failureMode", "none"))
            elif self.action == "retry":
                item = board.retry(int(self.request["itemId"]), self.request.get("failureMode", "none"))
            else:
                raise ValueError("Unknown board action")
            self.completed.emit(json.dumps(item))
        except Exception as error:
            self.failed.emit(str(error))
