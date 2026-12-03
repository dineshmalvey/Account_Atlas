import json
import sqlite3
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from backend.data.schema import OBJECTS
from training_data.generate import build, generate, validate


def test_deterministic_records_and_scenarios():
    first = build()
    second = build()
    assert first == second
    validate(*first)
    assert Counter(item["tool"] for item in first[1]) == {
        "Account Matcher": 500, "Location Analyzer": 500,
        "Account Merge Checklist": 500, "Salesforce Data Lookup": 500,
        "Health Check": 500,
    }


def test_generated_workbook_matches_sqlite(tmp_path: Path):
    manifest = generate(tmp_path)
    workbook = load_workbook(tmp_path / "Salesforce_Objects_Training.xlsx", read_only=True, data_only=True)
    with sqlite3.connect(tmp_path / "training.db") as connection:
        for object_name, (sheet_name, fields) in OBJECTS.items():
            sheet = workbook[sheet_name]
            assert sheet.max_row - 1 == manifest["objects"][object_name]
            assert list(next(sheet.values)) == fields
            assert connection.execute(f'SELECT COUNT(*) FROM "{object_name}"').fetchone()[0] == sheet.max_row - 1
            sample = list(sheet.values)[1]
            assert connection.execute(f'SELECT * FROM "{object_name}" WHERE id = ?', (sample[0],)).fetchone() == tuple(value or "" for value in sample)
    workbook.close()
    assert len(json.loads((tmp_path / "scenario_manifest.json").read_text(encoding="utf-8"))) == 2500


def test_scenario_evidence_agrees_with_record_state():
    rows, scenarios, _ = build()
    accounts = {record["id"]: record for record in rows["Account"]}
    related = {name: {record["account_id"] for record in records if record.get("account_id")}
               for name, records in rows.items() if name != "Account"}
    for scenario in scenarios:
        family = scenario["family"]
        if scenario["tool"] == "Location Analyzer":
            parent, child = (accounts[identifier] for identifier in scenario["input_ids"])
            if family == "unlinked_hold": assert not child["parent_id"]
            if family == "pm_mismatch": assert parent["pm_system"] != child["pm_system"]
            if family == "case_hold": assert child["id"] in related["Case"]
            if family == "closed_parent": assert parent["account_type"] == "Permanently Closed"
        elif scenario["tool"] == "Account Merge Checklist":
            retained, dissolving = (accounts[identifier] for identifier in scenario["input_ids"])
            if family == "active_contract": assert dissolving["id"] in related["Contract"]
            if family == "open_opportunity": assert dissolving["id"] in related["Opportunity"]
            if family == "open_case": assert dissolving["id"] in related["Case"]
            if family == "archive": assert dissolving["id"] in related["Archive"]
            if family == "license": assert dissolving["id"] in related["License"]
            if family == "clear_pair":
                assert all(dissolving["id"] not in ids for name, ids in related.items() if name != "Contact" and name != "Location")
        elif scenario["tool"] == "Health Check":
            account = accounts[scenario["input_ids"][0]]
            if family == "missing_street": assert not account["billing_street"]
            if family == "missing_npi": assert not account["reported_npi"]
