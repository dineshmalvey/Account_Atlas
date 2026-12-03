"""Background reset of the local training environment."""

from __future__ import annotations

import json

from PySide6.QtCore import QThread, Signal

from backend.reset import reset_training_data


class ResetWorker(QThread):
    progress = Signal(str)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, generated_dir, store, board_dir, index_dir, model_path, reset_progress: bool):
        super().__init__()
        self.generated_dir = generated_dir
        self.store = store
        self.board_dir = board_dir
        self.index_dir = index_dir
        self.model_path = model_path
        self.reset_progress = reset_progress

    def run(self) -> None:
        try:
            result = reset_training_data(self.generated_dir, self.store, self.board_dir,
                                         self.index_dir, self.model_path, self.reset_progress,
                                         self.progress.emit)
            self.completed.emit(json.dumps(result))
        except Exception as error:
            self.failed.emit(str(error))
