import csv
import json
from pathlib import Path

from openpyxl import load_workbook

from backend.data.schema import OBJECTS
from backend.data.sources import TrainingAPI
from backend.engines.matcher import MatcherEngine
from backend.engines.matcher_verification import verify_candidate
from backend.exports.matcher import export_matcher
from backend.persistence import LocalStore
from desktop.bridge import DesktopBridge
from training_data.generate import OUTPUT


def test_local_verification_positive_failure_and_missing_registry(tmp_path: Path):
    registry_path = tmp_path / "registry.json"
    candidate = {"account": {"id": "ACC000000000002", "name": "Fictional Example Group",
                              "reported_npi": "SIM-NPI-00000001", "website": "https://practice.invalid"},
                 "confidence": "High", "matching_path": "Name plus address", "hard_conflicts": []}
    incoming = {"reported_npi": "SIM-NPI-00000001", "website": "https://www.practice.invalid"}
    registry_path.write_text(json.dumps({"SIM-NPI-00000001": {
        "account_id": "ACC000000000002", "name": "Fictional Example Group"}}), encoding="utf-8")
    verified = verify_candidate(incoming, candidate, registry_path)
    assert verified["npi"]["status"] == "Simulated match"
    assert verified["website"]["status"] == "Simulated match"
    assert "do not change" in verified["explanation"]
    assert candidate["confidence"] == "High"

    candidate["hard_conflicts"] = ["State conflicts: CA vs NY"]
    candidate["confidence"] = "No Match"
    failed = verify_candidate({"reported_npi": "SIM-NPI-OTHER", "website": "https://other.invalid"},
                              candidate, registry_path)
    assert failed["npi"]["status"] == failed["website"]["status"] == "Not verified"
    assert "Hard conflicts" in failed["explanation"]
    candidate["account"]["website"] = "https://example.com"
    external_domain = verify_candidate({"website": "https://example.com"}, candidate, registry_path)
    assert external_domain["website"]["status"] == "Not verified"
    unavailable = verify_candidate(incoming, candidate, tmp_path / "missing.json")
    assert unavailable["npi"]["status"] == "Not verified"
    assert "unavailable" in unavailable["npi"]["evidence"]
    assert candidate["confidence"] == "No Match"


def test_bridge_verification_is_exported_without_changing_match(tmp_path: Path):
    source = TrainingAPI(OUTPUT / "training.db")
    fields = OBJECTS["Account"][1]
    incoming = source.query("Account", fields, "id", "ACC000000000001", 1)[0]
    reference = source.query("Account", fields, "id", "ACC000000000002", 1)[0]
    incoming["reported_npi"] = reference["reported_npi"]
    incoming["website"] = reference["website"]
    result = MatcherEngine([reference]).match([incoming])[0]
    assert result["best_match"] is not None
    original_confidence = result["confidence"]
    bridge = DesktopBridge(LocalStore(tmp_path / "local.db"), OUTPUT / "training.db",
                           OUTPUT / "Salesforce_Objects_Training.xlsx", tmp_path / "indexes")
    response = json.loads(bridge.verifyMatcherCandidate(json.dumps({
        "incoming": incoming, "candidate": result["best_match"]})))
    assert response["ok"], response
    verification = response["data"]
    assert verification["npi"]["status"] == "Simulated match"
    assert verification["website"]["status"] == "Simulated match"
    result["best_match"]["verification"] = verification
    result["top3_candidates"][0]["verification"] = verification
    rejected = {**result["best_match"], "confidence": "No Match",
                "hard_conflicts": ["Fictional hard conflict"]}
    rejected["verification"] = verify_candidate(
        {"reported_npi": "SIM-NPI-OTHER", "website": "https://other.invalid"},
        rejected, OUTPUT / "fictional_npi_registry.json")
    result["rejected_candidates"] = [rejected]
    assert result["confidence"] == original_confidence

    csv_path = tmp_path / "matcher.csv"
    xlsx_path = tmp_path / "matcher.xlsx"
    assert export_matcher(csv_path, [result], "api") == 1
    assert export_matcher(xlsx_path, [result], "api") == 1
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0][-3:] == ["Simulated NPI", "Simulated website", "Rule-based training explanation"]
    assert rows[1][-3:-1] == ["Simulated match", "Simulated match"]
    workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    assert workbook["best_match"]["M2"].value == "Simulated match"
    assert workbook["top3_candidates"]["K2"].value == "Simulated match"
    assert workbook["rejected_candidates"]["K2"].value == "Not verified"
    workbook.close()
