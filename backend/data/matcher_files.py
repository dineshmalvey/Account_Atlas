"""CSV/XLSX imports and explicit column mapping for training matcher runs."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import load_workbook

from backend.engines.matcher import MATCH_FIELDS, normalize_name, normalize_street, normalize_zip, root_domain


ALIASES = {
    "id": {"account id", "accountid", "salesforce id", "sfid", "id"},
    "name": {"account name", "accountname", "organization name", "practice name", "name"},
    "billing_street": {"billing street", "billingstreet", "street", "address", "address 1"},
    "billing_city": {"billing city", "billingcity", "city"},
    "billing_state": {"billing state", "billingstate", "state"},
    "billing_zip": {"billing zip", "billing postal code", "postal code", "zip", "zipcode"},
    "website": {"website", "web site", "domain", "url"},
    "phone": {"phone", "telephone", "main phone"},
    "email": {"email", "email address", "e mail"},
    "reported_npi": {"npi", "reported npi", "npi number", "reported npi number"},
}


def _label(value: str) -> str:
    return " ".join(str(value).strip().casefold().replace("_", " ").replace("-", " ").split())


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    mapping = {}
    used = set()
    for canonical in MATCH_FIELDS:
        for column in columns:
            if column not in used and _label(column) in ALIASES[canonical]:
                mapping[canonical] = column
                used.add(column)
                break
    return mapping


def _read_table(path: Path, sheet: str | None = None) -> tuple[list[str], list[list[str]], list[str]]:
    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in {".csv", ".xlsx"}:
        raise ValueError("Choose an existing CSV or XLSX training file")
    if path.stat().st_size > 50 * 1024 * 1024:
        raise ValueError("Training import must be at most 50 MB")
    if path.suffix.lower() == ".csv":
        if sheet and sheet != "CSV": raise ValueError("CSV import has one sheet")
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        sheets = ["CSV"]
    else:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = workbook.sheetnames
            chosen = sheet or sheets[0]
            if chosen not in workbook: raise ValueError(f"Worksheet not found: {chosen}")
            rows = [[str(value) if value is not None else "" for value in row]
                    for row in workbook[chosen].values]
        finally:
            workbook.close()
    if not rows:
        raise ValueError("Training import is empty")
    columns = [str(value).strip() for value in rows[0]]
    if not all(columns) or len(set(columns)) != len(columns):
        raise ValueError("Training import needs distinct, nonblank column headings")
    return columns, rows[1:], sheets


def preview_file(path: Path, sheet: str | None = None) -> dict:
    columns, rows, sheets = _read_table(path, sheet)
    return {"path": str(path), "sheets": sheets, "sheet": sheet or sheets[0],
            "columns": columns, "rowCount": len(rows), "preview": rows[:5],
            "suggestedMapping": suggest_mapping(columns)}


def read_mapped_file(path: Path, sheet: str, mapping: dict[str, str]) -> list[dict]:
    columns, rows, _ = _read_table(path, sheet)
    if not mapping.get("name") and not mapping.get("billing_street"):
        raise ValueError("Map Account Name or Billing Street to run matching")
    if any(field not in MATCH_FIELDS for field in mapping):
        raise ValueError("Unknown matcher field in mapping")
    if any(column not in columns for column in mapping.values() if column):
        raise ValueError("Mapped column is missing from the file")
    if len([column for column in mapping.values() if column]) != len(set(column for column in mapping.values() if column)):
        raise ValueError("Map each file column to only one field")
    positions = {column: index for index, column in enumerate(columns)}
    mapped = []
    for index, row in enumerate(rows, 1):
        record = {field: row[positions[column]] if column and positions[column] < len(row) else ""
                  for field, column in mapping.items()}
        record["__row_number"] = index + 1
        record["__source_file"] = str(path)
        mapped.append(record)
    return mapped


def normalized_preview(path: Path, sheet: str, mapping: dict[str, str]) -> list[dict]:
    rows = read_mapped_file(path, sheet, mapping)[:5]
    return [{"row": row["__row_number"], "name": normalize_name(row.get("name")),
             "street": " ".join(normalize_street(row.get("billing_street"))[:2]).strip(),
             "zip": normalize_zip(row.get("billing_zip")),
             "domain": root_domain(row.get("website"))} for row in rows]
