"""Merge checklist exports containing every processed and unprocessed pair."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def _rows(results: list[dict]) -> tuple[list[list], list[list], list[list], list[list]]:
    checklists, findings, supporting, products = [], [], [], []
    for result in results:
        retain, dissolve = result["retain_id"], result["dissolve_id"]
        checklists.append([retain, result.get("retain_name", ""), dissolve, result.get("dissolve_name", ""),
                           result["verdict"], result.get("error", ""),
                           sum(check["status"] == "Review" for check in result.get("checks", [])),
                           sum(check["status"] == "Incomplete" for check in result.get("checks", []))])
        for check in result.get("checks", []):
            findings.append([retain, dissolve, result["verdict"], check["number"], check["name"],
                             check["status"], check["summary"]])
            for evidence in check.get("evidence", []):
                supporting.append([retain, dissolve, check["number"], check["name"],
                                   json.dumps(evidence, ensure_ascii=False)])
                if check["number"] == 12:
                    products.append([retain, dissolve, evidence.get("product", ""),
                                     evidence.get("category", ""), json.dumps(evidence.get("months", []))])
    return checklists, findings, supporting, products


def _format_sheet(sheet) -> None:
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="132638")
        cell.font = Font(color="F1F6FA", bold=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, column in enumerate(sheet.columns, 1):
        widths = [len(str(cell.value or "")) for cell in column[:min(len(column), 100)]]
        sheet.column_dimensions[get_column_letter(index)].width = min(54, max(14, max(widths, default=12) + 2))
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, str): cell.number_format = "@"


def export_merge(path: Path, results: list[dict], source: str) -> int:
    """Write real result rows to XLSX or CSV; return pair count."""
    path = Path(path)
    if path.suffix.lower() not in {".xlsx", ".csv"}:
        raise ValueError("Merge export must be XLSX or CSV")
    checklists, findings, supporting, products = _rows(results)
    headers = ["Retain ID", "Retain Account", "Dissolve ID", "Dissolve Account",
               "Verdict", "Error", "Review checks", "Incomplete checks"]
    if path.suffix.lower() == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(checklists)
        return len(results)

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Account Atlas Training — Merge Checklist"])
    summary.append(["Source", source])
    summary.append(["Exported", datetime.now().astimezone().isoformat(timespec="seconds")])
    summary.append(["Total pairs", len(results)])
    counts = Counter(result["verdict"] for result in results)
    for verdict in ("Ready to Merge", "Manual Review", "Escalate", "Not processed"):
        summary.append([verdict, counts[verdict]])

    sheets = [
        ("Checklists", headers, checklists),
        ("Findings", ["Retain ID", "Dissolve ID", "Verdict", "Check #", "Check", "Status", "Summary"], findings),
        ("Supporting records", ["Retain ID", "Dissolve ID", "Check #", "Check", "Evidence JSON"], supporting),
        ("Product usage", ["Retain ID", "Dissolve ID", "Product", "Category", "Months JSON"], products),
        ("Failed or unprocessed", headers, [row for row in checklists if row[4] == "Not processed"]),
    ]
    for name, header, rows in sheets:
        sheet = workbook.create_sheet(name)
        sheet.append(header)
        for row in rows: sheet.append(row)
        _format_sheet(sheet)
    workbook.save(path)
    return len(results)
