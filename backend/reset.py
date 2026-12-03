"""Regenerate the fictional starting environment within managed application paths."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Callable

from backend.persistence import LocalStore
from training_data.generate import generate

GENERATED_FILES = ("training.db", "Salesforce_Objects_Training.xlsx", "scenario_manifest.json",
                   "answer_keys.json", "data_manifest.json", "fictional_npi_registry.json")


def reset_training_data(generated_dir: Path, store: LocalStore, board_dir: Path,
                        index_dir: Path, model_path: Path, reset_progress: bool,
                        progress: Callable[[str], None] | None = None) -> dict:
    generated_dir = Path(generated_dir).resolve()
    local_root = store.path.parent.resolve()
    board_dir, index_dir, model_path = (Path(path).resolve() for path in (board_dir, index_dir, model_path))
    if generated_dir.name != "generated" or generated_dir.parent.name != "training_data":
        raise ValueError("Reset target must be the application's generated training data")
    for path in (board_dir, index_dir, model_path):
        if path == local_root or not path.is_relative_to(local_root):
            raise ValueError("Reset target is outside local training storage")
    generated_dir.mkdir(parents=True, exist_ok=True)
    if progress:
        progress("Generating deterministic fictional records and workbook")
    with tempfile.TemporaryDirectory(prefix="r", dir=generated_dir.parent) as temporary:
        temporary_dir = Path(temporary)
        backup_dir = temporary_dir / "b"
        backup_dir.mkdir()
        manifest = generate(temporary_dir)
        if progress:
            progress("Replacing generated files")
        replaced: list[str] = []
        try:
            for filename in GENERATED_FILES:
                target = generated_dir / filename
                if target.exists():
                    shutil.copy2(target, backup_dir / filename)
                shutil.copy2(temporary_dir / filename, target)
                replaced.append(filename)
        except Exception:
            for filename in reversed(replaced):
                backup = backup_dir / filename
                target = generated_dir / filename
                if backup.exists():
                    shutil.copy2(backup, target)
                else:
                    target.unlink(missing_ok=True)
            raise
    if progress:
        progress("Clearing local analysis history, reviews, attachments, indexes, and model")
    store.reset_training_state(reset_progress)
    for directory in (board_dir, index_dir):
        if directory.exists():
            shutil.rmtree(directory)
    model_path.unlink(missing_ok=True)
    if progress:
        progress("Reset complete")
    return {"manifest": manifest, "progress_reset": reset_progress}
