"""Check that the ZIP is complete and its extracted desktop frontend works."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from openpyxl import load_workbook

from package_release import PREFIX, ROOT, verify


ARCHIVE = ROOT / "release" / "Account_Atlas_Training.zip"
EXPECTED_SHEETS = {
    "lookup_results.xlsx": "Input results",
    "merge_results.xlsx": "Checklists",
    "location_results.xlsx": "Child analysis",
    "matcher_results.xlsx": "best_match",
    "health_results.xlsx": "Findings",
}


def main() -> None:
    verify(ARCHIVE)
    with tempfile.TemporaryDirectory(prefix="account-atlas-release-") as directory:
        with zipfile.ZipFile(ARCHIVE) as archive:
            archive.extractall(directory)
        project = Path(directory) / PREFIX
        for relative in ("frontend/dist/index.html", "training_data/generated/training.db",
                         "training_data/generated/Salesforce_Objects_Training.xlsx",
                         "assets/account-atlas-icon.png", "launch_training.bat"):
            assert (project / relative).is_file(), relative
        for filename, sheet in EXPECTED_SHEETS.items():
            workbook = load_workbook(project / "samples" / "exports" / filename,
                                     read_only=True, data_only=True)
            assert sheet in workbook.sheetnames and workbook[sheet].max_row >= 2, filename
            if filename == "lookup_results.xlsx":
                assert workbook[sheet]["F1"].value == "Account.billing_zip"
                assert workbook[sheet]["F2"].value
            if filename == "matcher_results.xlsx":
                assert workbook[sheet]["M1"].value == "Simulated NPI"
                assert workbook[sheet]["M2"].value in {"Simulated match", "Not verified"}
            workbook.close()
        assert len(list((project / "samples" / "imports").glob("*.csv"))) == 5

        environment = os.environ.copy()
        environment["QT_QPA_PLATFORM"] = "offscreen"
        environment["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
        for module in ("tests.desktop_smoke", "tests.visual_smoke"):
            result = subprocess.run([sys.executable, "-m", module], cwd=project,
                                    env=environment, capture_output=True, text=True, timeout=100)
            if result.returncode:
                raise RuntimeError(f"{module} failed:\n{result.stdout}\n{result.stderr[-3000:]}")
            print(result.stdout.strip())
    print("Extracted release verified")


if __name__ == "__main__":
    main()
