import csv
from pathlib import Path

from openpyxl import load_workbook
from openpyxl import Workbook

from backend.data.matcher_files import normalized_preview, preview_file, read_mapped_file
from backend.engines.matcher import MatcherEngine
from backend.exports.matcher import export_matcher


def test_csv_mapping_preview_and_same_file_matching(tmp_path: Path):
    path = tmp_path / "incoming.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Account Name", "Billing Street", "Billing City", "Billing State", "Billing ZIP", "Website"])
        writer.writerow(["Example Cardiology Group", "101 Simulation Way", "Exampletown", "CA", "01001", "https://same.invalid"])
        writer.writerow(["EXAMPLE CARDIOLOGY GROUP", "101 Simulation Wy", "Exampletown", "CA", "01001", "https://same.invalid"])
    preview = preview_file(path)
    assert preview["rowCount"] == 2
    assert preview["suggestedMapping"]["name"] == "Account Name"
    assert preview["suggestedMapping"]["billing_zip"] == "Billing ZIP"
    mapped = read_mapped_file(path, "CSV", preview["suggestedMapping"])
    assert mapped[0]["billing_zip"] == "01001"
    assert normalized_preview(path, "CSV", preview["suggestedMapping"])[1]["street"] == "101 simulation way"
    results = MatcherEngine(mapped).match(mapped, within_same_file=True)
    assert len(results) == 2
    assert all(result["best_match"] is not None for result in results)
    assert all(result["best_match"]["account"]["__row_number"] != result["incoming"]["__row_number"] for result in results)


def test_export_one_row_per_input_and_no_padded_candidates(tmp_path: Path):
    incoming = [{"id": "ACC000000000001", "name": "Example Group", "billing_street": "101 Simulation Way",
                 "billing_city": "Exampletown", "billing_state": "CA", "billing_zip": "01001",
                 "website": "https://same.invalid"},
                {"id": "ACC000000000003", "name": "Unrelated Group", "billing_street": "999 Different Road",
                 "billing_city": "Sampleville", "billing_state": "NY", "billing_zip": "03003",
                 "website": "https://other.invalid"}]
    reference = [dict(incoming[0], id="ACC000000000002", name="EXAMPLE GROUP")]
    results = MatcherEngine(reference).match(incoming)
    assert results[0]["confidence"] == "High"
    assert results[1]["confidence"] == "No Match"
    path = tmp_path / "matches.xlsx"
    assert export_matcher(path, results, "api", {"name": "Account Name"}, {}, ["billing_zip"]) == 2
    workbook = load_workbook(path, read_only=True, data_only=True)
    assert workbook.sheetnames == ["Run details", "best_match", "top3_candidates", "rejected_candidates", "mapping_main", "mapping_secondary"]
    assert workbook["best_match"].max_row == 3
    assert workbook["top3_candidates"].max_row == 2
    assert workbook["best_match"]["E3"].value is None
    assert workbook["best_match"]["M2"].value == "01001"
    workbook.close()


def test_excel_worksheet_mapping_and_invalid_column_rejection(tmp_path: Path):
    workbook = Workbook()
    first = workbook.active
    first.title = "Notes"
    first.append(["Note"]); first.append(["Not account data"])
    sheet = workbook.create_sheet("Accounts")
    sheet.append(["Account Name", "Billing ZIP", "Website"])
    sheet.append(["Example Practice", "01001", "https://example.invalid"])
    path = tmp_path / "accounts.xlsx"
    workbook.save(path)
    preview = preview_file(path, "Accounts")
    assert preview["sheet"] == "Accounts" and preview["rowCount"] == 1
    mapping = preview["suggestedMapping"]
    assert read_mapped_file(path, "Accounts", mapping)[0]["billing_zip"] == "01001"
    try:
        read_mapped_file(path, "Accounts", {"name": "No such column"})
        assert False, "invalid mapped column should be rejected"
    except ValueError as error:
        assert "missing" in str(error)
