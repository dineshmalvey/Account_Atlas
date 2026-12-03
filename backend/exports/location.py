"""Detailed local exports for Location Analyzer results."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from backend.data.schema import OBJECTS
from backend.exports.merge import _format_sheet


def export_location(path: Path, results: list[dict], source: str,
                    additional_fields: list[str] | None = None) -> int:
    path = Path(path)
    if path.suffix.lower() not in {".xlsx", ".csv"}:
        raise ValueError("Location export must be XLSX or CSV")
    additional_fields = additional_fields or []
    unknown = set(additional_fields) - set(OBJECTS["Account"][1])
    if unknown:
        raise ValueError(f"Unknown Account export fields: {', '.join(sorted(unknown))}")
    header = ["Parent ID", "Parent Account", "Child ID", "Child Account", "Relationship",
              "Eligibility", "Reasons", "Completeness", "Missing data", "Opportunities",
              "Active Opportunities", "Cases", "Quotes", "Merge verdict"]
    children = []
    actions = []
    opportunities = []
    cases_quotes = []
    checklists = []
    extras = []
    for result in results:
        parent_id, child_id = result["parent_id"], result["child_id"]
        reason_text = "; ".join(reason["rule"] for reason in result["reasons"])
        merge = result.get("merge_checklist")
        children.append([parent_id, result["parent_name"], child_id, result["child_name"],
                         result["relationship_type"], result["eligibility"], reason_text,
                         result["completeness"], "; ".join(result["missing_data"]),
                         result["opportunity_count"], result["active_opportunity_count"],
                         result["case_count"], result["quote_count"], merge["verdict"] if merge else ""])
        actions.append([parent_id, child_id, result["eligibility"], result["relationship_type"],
                        reason_text, "Review" if result["eligibility"] != "Eligible" else "Candidate"])
        for record in result["opportunities"]:
            opportunities.append([parent_id, child_id, record["id"], record["name"],
                                  record["stage"], record.get("amount", "")])
        for kind in ("cases", "quotes"):
            for record in result[kind]:
                cases_quotes.append([parent_id, child_id, kind[:-1].title(), record["id"],
                                     record.get("subject", record.get("name", "")), record["status"]])
        if merge:
            for check in merge["checks"]:
                checklists.append([parent_id, child_id, merge["verdict"], check["number"],
                                   check["name"], check["status"], check["summary"],
                                   json.dumps(check["evidence"], ensure_ascii=False)])
        extras.append([parent_id, child_id,
                       *[result["parent"].get(field, "") for field in additional_fields],
                       *[result["child"].get(field, "") for field in additional_fields]])
    if path.suffix.lower() == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(children)
        return len(results)

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Account Atlas Training — Location Analyzer"])
    summary.append(["Source", source])
    summary.append(["Exported", datetime.now().astimezone().isoformat(timespec="seconds")])
    summary.append(["Total children", len(results)])
    counts = Counter(result["eligibility"] for result in results)
    for status in ("Eligible", "Hold - Review", "Excluded", "Not processed"):
        summary.append([status, counts[status]])
    sheets = [
        ("Child analysis", header, children),
        ("Location upload data", ["Parent ID", "Child ID", "Eligibility", "Relationship", "Reasons", "Action"], actions),
        ("Opportunity mapping", ["Parent ID", "Child ID", "Opportunity ID", "Name", "Stage", "Amount"], opportunities),
        ("Case and Quote evidence", ["Parent ID", "Child ID", "Type", "Record ID", "Subject or Name", "Status"], cases_quotes),
        ("Merge checklists", ["Parent ID", "Child ID", "Merge verdict", "Check #", "Check", "Status", "Summary", "Evidence JSON"], checklists),
        ("Additional Account fields", ["Parent ID", "Child ID", *[f"Parent {field}" for field in additional_fields],
                                       *[f"Child {field}" for field in additional_fields]], extras),
    ]
    for name, columns, values in sheets:
        sheet = workbook.create_sheet(name)
        sheet.append(columns)
        for row in values: sheet.append(row)
        _format_sheet(sheet)
    workbook.save(path)
    return len(results)
