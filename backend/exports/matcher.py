"""Result exports for explainable Account Matcher runs."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from backend.data.schema import OBJECTS
from backend.exports.merge import _format_sheet


def export_matcher(path: Path, results: list[dict], source: str,
                   main_mapping: dict[str, str] | None = None,
                   secondary_mapping: dict[str, str] | None = None,
                   additional_fields: list[str] | None = None) -> int:
    path = Path(path)
    if path.suffix.lower() not in {".xlsx", ".csv"}:
        raise ValueError("Matcher export must be XLSX or CSV")
    additional_fields = additional_fields or []
    unknown = set(additional_fields) - set(OBJECTS["Account"][1])
    if unknown:
        raise ValueError(f"Unknown Account export fields: {', '.join(sorted(unknown))}")
    header = ["Input row", "Incoming Account ID", "Incoming Account Name", "Confidence",
              "Matched Account ID", "Matched Account Name", "Overall score", "Matching path",
              "Explanation", "Hard conflicts", "Reviewer decision", "Reviewer notes",
              *[f"Matched {field}" for field in additional_fields],
              "Simulated NPI", "Simulated website", "Rule-based training explanation"]
    best_rows = []
    candidate_rows = []
    rejected_rows = []
    for result in results:
        incoming = result["incoming"]
        best = result.get("best_match")
        rejected = result.get("rejected_candidates", [])
        decisive_rejection = rejected[0] if rejected else None
        account = best["account"] if best else {}
        verification = best.get("verification", {}) if best else {}
        best_rows.append([result["position"], incoming.get("id", ""), incoming.get("name", ""),
                          result["confidence"], account.get("id", ""), account.get("name", ""),
                          best["score"] if best else "", best["matching_path"] if best else "",
                          best["explanation"] if best else result.get("error") or
                          (decisive_rejection["explanation"] if decisive_rejection else "No viable candidate"),
                          "; ".join(best["hard_conflicts"] if best else
                                    decisive_rejection["hard_conflicts"] if decisive_rejection else []),
                          result.get("reviewer_decision", ""), result.get("reviewer_notes", ""),
                          *[account.get(field, "") for field in additional_fields],
                          verification.get("npi", {}).get("status", ""),
                          verification.get("website", {}).get("status", ""),
                          verification.get("explanation", "")])
        for destination, candidates in ((candidate_rows, result.get("top3_candidates", [])),
                                        (rejected_rows, result.get("rejected_candidates", []))):
            for rank, candidate in enumerate(candidates, 1):
                check = candidate.get("verification", {})
                destination.append([result["position"], rank, incoming.get("id", ""),
                                   candidate["account"].get("id", ""), candidate["account"].get("name", ""),
                                   candidate["confidence"], candidate["score"], candidate["matching_path"],
                                   json.dumps(candidate["scores"]), candidate["explanation"],
                                   *[candidate["account"].get(field, "") for field in additional_fields],
                                   check.get("npi", {}).get("status", ""),
                                   check.get("website", {}).get("status", ""),
                                   check.get("explanation", "")])
    if path.suffix.lower() == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(best_rows)
        return len(results)

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Run details"
    summary.append(["Account Atlas Training — Account Matcher"])
    summary.append(["Source", source])
    summary.append(["Exported", datetime.now().astimezone().isoformat(timespec="seconds")])
    summary.append(["Incoming records", len(results)])
    summary.append(["Optional verification", "Local fictional evidence only; never changes confidence"])
    counts = Counter(result["confidence"] for result in results)
    for status in ("High", "Medium / Review needed", "No Match", "Not processed"):
        summary.append([status, counts[status]])
    candidate_header = ["Input row", "Rank", "Incoming Account ID", "Candidate ID", "Candidate Name",
                        "Confidence", "Overall score", "Matching path", "Evidence scores", "Explanation",
                        *[f"Candidate {field}" for field in additional_fields],
                        "Simulated NPI", "Simulated website", "Rule-based training explanation"]
    sheets = [
        ("best_match", header, best_rows),
        ("top3_candidates", candidate_header, candidate_rows),
        ("rejected_candidates", candidate_header, rejected_rows),
        ("mapping_main", ["Mapped field", "Incoming column"],
         [[field, column] for field, column in (main_mapping or {}).items()]),
        ("mapping_secondary", ["Mapped field", "Reference column"],
         [[field, column] for field, column in (secondary_mapping or {}).items()]),
    ]
    for name, columns, values in sheets:
        sheet = workbook.create_sheet(name)
        sheet.append(columns)
        for row in values: sheet.append(row)
        _format_sheet(sheet)
    workbook.save(path)
    return len(results)
