"""Build and verify a source-and-data ZIP without local caches or dependencies."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREFIX = "Account_Atlas_Training"
GENERATED = (
    "training.db", "Salesforce_Objects_Training.xlsx", "scenario_manifest.json",
    "answer_keys.json", "fictional_npi_registry.json", "data_manifest.json",
)
ROOT_FILES = (
    "README.md", "VERIFICATION.md", "requirements.txt", "package.json",
    "package-lock.json", "tsconfig.json", "vite.config.ts", "frontend/index.html",
    "install_training.bat", "build_training.bat", "launch_training.bat",
    "verify_training.bat", "samples/README.md", "samples/create_samples.py",
    "scripts/package_release.py", "scripts/verify_release.py",
    "training_data/__init__.py", "training_data/generate.py",
)


def release_files() -> list[Path]:
    files = [ROOT / name for name in ROOT_FILES]
    for folder, pattern in (
        ("backend", "*.py"), ("desktop", "*.py"), ("tests", "*.py"),
        ("frontend/src", "*"), ("frontend/public", "*"),
        ("frontend/dist", "*"), ("assets", "*"),
        ("samples/imports", "*"), ("samples/exports", "*"),
    ):
        files.extend(path for path in (ROOT / folder).rglob(pattern) if path.is_file())
    files.extend(ROOT / "training_data" / "generated" / name for name in GENERATED)
    files = sorted(set(files))
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing release files: " + ", ".join(missing))
    return files


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = release_files()
    manifest = {str(path.relative_to(ROOT)).replace("\\", "/"): digest(path.read_bytes())
                for path in files}
    metadata = {"application": "Account Atlas Training", "file_count": len(files),
                "sha256": manifest}
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            name = str(path.relative_to(ROOT)).replace("\\", "/")
            archive.write(path, f"{PREFIX}/{name}")
        archive.writestr(f"{PREFIX}/release_manifest.json",
                         json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    verify(destination)
    print(f"Built {destination} ({destination.stat().st_size:,} bytes, {len(files)} project files)")


def verify(archive_path: Path) -> None:
    with zipfile.ZipFile(archive_path) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP checksum failure")
        metadata = json.loads(archive.read(f"{PREFIX}/release_manifest.json"))
        expected = metadata["sha256"]
        actual_names = set(archive.namelist()) - {f"{PREFIX}/release_manifest.json"}
        if actual_names != {f"{PREFIX}/{name}" for name in expected}:
            raise ValueError("Release file list does not match manifest")
        for name, expected_hash in expected.items():
            if digest(archive.read(f"{PREFIX}/{name}")) != expected_hash:
                raise ValueError(f"Release hash mismatch: {name}")
    print(f"Verified {archive_path}: {len(expected)} project files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", type=Path, help="Verify an existing release ZIP")
    parser.add_argument("--output", type=Path, default=ROOT / "release" / "Account_Atlas_Training.zip")
    args = parser.parse_args()
    verify(args.verify) if args.verify else build(args.output)
