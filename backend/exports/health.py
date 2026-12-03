"""Health Check CSV and workbook exports."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill

from backend.data.schema import OBJECTS
from backend.engines.health import CHECKS


def export_health(path: Path, result: dict, flagged_only: bool = False,
                  additional_fields: list[str] | None = None) -> int:
    path = Path(path)
    fields = [field for field in (additional_fields or []) if field in OBJECTS["Account"][1]]
    accounts = [item for item in result["accounts"] if not flagged_only or item["flagged"]]
    account_header = ["Account ID", "Account Name", "Created Date", "Flagged", "Fully Checked",
                      "Owner Sign-off", "Flagged Checks", *fields]
    account_rows = [[item["account"].get("id", ""), item["account"].get("name", ""),
                     item["account"].get("created_date", ""), "Yes" if item["flagged"] else "No",
                     "Yes" if item["fully_checked"] else "No", item["signoff"],
                     "; ".join(check["name"] for check in item["checks"] if check["status"] == "Flagged"),
                     *[item["account"].get(field, "") for field in fields]] for item in accounts]
    finding_header = ["Account ID", "Account Name", "Check", "Status", "Evidence"]
    finding_rows = [[item["account"]["id"], item["account"].get("name", ""), check["name"],
                     check["status"], check["evidence"]] for item in accounts for check in item["checks"]]
    if path.suffix.lower() == ".csv":
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(account_header)
            writer.writerows(account_rows)
        return len(accounts)
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Choose CSV or Excel format")
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Health Check", "Value"])
    summary.append(["Date start", result["start"]])
    summary.append(["Date end", result["end"]])
    summary.append(["Completed", "Yes" if result["completed"] else "No"])
    for key, value in result["summary"].items():
        summary.append([key.replace("_", " ").title(), value])
    summary.append([])
    chart_header = summary.max_row + 1
    summary.append(["Check", "Flagged Accounts"])
    counts = {name: 0 for name in CHECKS}
    for item in accounts:
        for check in item["checks"]:
            if check["status"] == "Flagged":
                counts[check["name"]] += 1
    for name in CHECKS:
        summary.append([name, counts[name]])
    chart = BarChart()
    chart.type = "bar"
    chart.title = "Flagged Accounts by Check"
    chart.y_axis.title = "Check"
    chart.x_axis.title = "Accounts"
    chart.height = 13
    chart.width = 24
    chart.add_data(Reference(summary, min_col=2, min_row=chart_header, max_row=chart_header + len(CHECKS)), titles_from_data=True)
    chart.set_categories(Reference(summary, min_col=1, min_row=chart_header + 1, max_row=chart_header + len(CHECKS)))
    summary.add_chart(chart, "D2")
    account_sheet = workbook.create_sheet("Accounts")
    account_sheet.append(account_header)
    for row in account_rows:
        account_sheet.append(row)
    findings = workbook.create_sheet("Findings")
    findings.append(finding_header)
    for row in finding_rows:
        findings.append(row)
    for sheet in workbook:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="132638")
            cell.font = Font(color="F1F6FA", bold=True)
        for column in sheet.columns:
            letter = column[0].column_letter
            sheet.column_dimensions[letter].width = min(45, max(15, max(len(str(cell.value or "")) for cell in list(column)[:100]) + 2))
    workbook.save(path)
    return len(accounts)
