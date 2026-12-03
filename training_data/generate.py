"""Deterministic generation of the Account Atlas fictional universe.

Run ``python -m training_data.generate`` from the project root. The fixed anchor
date and numeric identity rules keep logical records and workbook content stable.
"""

from __future__ import annotations

import json
import random
import sqlite3
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from backend.data.schema import OBJECTS, RELATIONSHIPS, SCHEMA_VERSION, synthetic_id


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "training_data" / "generated"
SEED = 271828
ANCHOR = date(2026, 11, 25)
FAMILIES = [
    "formatting", "punctuation", "credentials", "aka", "fka", "old_new", "acronyms",
    "joined_words", "street_abbreviation", "zip_variation", "partial_geography",
    "missing_domain", "different_suite", "satellite", "different_name_same_address",
    "different_city", "different_state", "different_zip", "conflicting_domain",
    "different_building", "corporate_domain", "shared_phone", "generic_overlap",
    "specialty_conflict", "crowded_pool",
]


def make_account(number: int, owner: str, creator: str, record_type: str) -> dict[str, str]:
    street_number = 100 + number % 700
    city = ["Exampletown", "Sampleville", "Demonstration City", "Fictionburg"][number % 4]
    state = ["CA", "NY", "TX", "WA"][number % 4]
    specialty = ["Cardiology", "Dermatology", "Pediatrics", "Orthopedics"][number % 4]
    return {
        "id": synthetic_id("Account", number),
        "name": f"Example Practice {number:04d} {specialty}",
        "billing_street": f"{street_number} Simulation Way Suite {number % 20 + 1}",
        "billing_city": city, "billing_state": state,
        "billing_zip": f"{number % 90000 + 1000:05d}",
        "website": f"https://practice-{number:04d}.invalid",
        "phone": f"202-555-01{number % 100:02d}",
        "email": f"office@practice-{number:04d}.invalid",
        "reported_npi": f"SIM-NPI-{number:08d}",
        "owner_id": owner, "created_by_id": creator, "record_type_id": record_type,
        "parent_id": "", "account_type": "Other", "pm_system": "SimPractice",
        "organization_type": "Practice", "organization_subtype": "Independent",
        "ownership_classification": "Independent", "all_specialties": specialty,
        "primary_specialty": specialty, "specialty_segment": "Ambulatory",
        "created_date": (ANCHOR - timedelta(days=number % 110)).isoformat(),
        "practice_id": f"SIM-PRACTICE-{number:06d}", "go_live_date": "",
        "affiliation_safe_id": f"SIM-AFF-{number % 50:03d}", "ccpn": f"SIM-CCPN-{number % 50:03d}",
        "data_hosting": "Local Simulation", "corporate_owner": "",
        "buying_power": "No",
    }


def alter_match_pair(source: dict, candidate: dict, family: str, variant: int) -> str:
    """Change actual evidence, not just IDs, for each matcher family."""
    source["name"] = f"Example {variant:02d} {source['primary_specialty']} Group"
    candidate.update({key: source[key] for key in (
        "name", "billing_street", "billing_city", "billing_state", "billing_zip",
        "website", "phone", "email", "reported_npi", "primary_specialty")})
    if family == "formatting": candidate["name"] = source["name"].upper()
    elif family == "punctuation": candidate["name"] = source["name"].replace(" ", "  ") + "."
    elif family == "credentials": candidate["name"] = source["name"] + [" MD", " M.D.", " PA-C", " DO"][variant % 4]
    elif family == "aka": candidate["name"] = source["name"] + f" AKA Example Alias {variant:02d}"
    elif family == "fka": candidate["name"] = f"Formerly Known As {source['name']}"
    elif family == "old_new": candidate["name"] = f"NEW {source['name']} Vendor {variant % 4}"
    elif family == "acronyms": candidate["name"] = f"E{variant:02d}{source['primary_specialty'][0]}G"
    elif family == "joined_words": candidate["name"] = source["name"].replace("Example ", "Example")
    elif family == "street_abbreviation": candidate["billing_street"] = source["billing_street"].replace("Way", "Wy")
    elif family == "zip_variation": candidate["billing_zip"] = source["billing_zip"] + f"-{variant:04d}"
    elif family == "partial_geography":
        if variant % 2: candidate["billing_city"] = ""
        else: candidate["billing_state"] = ""
    elif family == "missing_domain": candidate["website"] = ""; candidate["email"] = ""
    elif family == "different_suite": candidate["billing_street"] = source["billing_street"].replace("Suite ", "Suite 9")
    elif family == "satellite": candidate["billing_street"] = f"{variant + 800} Simulation Way"
    elif family == "different_name_same_address":
        candidate["name"] = f"Unrelated Example Group {variant:02d}"
        candidate["website"] = f"https://unrelated-{variant:02d}.invalid"
    elif family == "different_city": candidate["billing_city"] = "Other Fiction City"
    elif family == "different_state": candidate["billing_state"] = "FL" if source["billing_state"] != "FL" else "WA"
    elif family == "different_zip": candidate["billing_zip"] = f"{70000 + variant:05d}"
    elif family == "conflicting_domain": candidate["website"] = f"https://other-{variant:02d}.invalid"
    elif family == "different_building": candidate["billing_street"] = f"{900 + variant} Simulation Way"
    elif family == "corporate_domain":
        source["website"] = candidate["website"] = "https://corporate-training.invalid"
        candidate["name"] = f"Different Branch {variant:02d}"
        candidate["billing_street"] = f"{900 + variant} Simulation Way"
    elif family == "shared_phone":
        candidate["name"] = f"Unrelated Practice {variant:02d}"
        candidate["billing_street"] = f"{900 + variant} Simulation Way"
    elif family == "generic_overlap":
        candidate["name"] = f"Example Health Medical Center {variant:02d}"
        candidate["billing_street"] = f"{800 + variant} Simulation Way"
    elif family == "specialty_conflict": candidate["primary_specialty"] = "Neurology"
    elif family == "crowded_pool":
        source["website"] = candidate["website"] = "https://network-training.invalid"
        source["phone"] = candidate["phone"] = "202-555-0100"
        candidate["name"] = source["name"].replace("Group", "Group LLC")
    else: raise ValueError(family)
    if family in {"different_city", "different_state", "different_zip", "conflicting_domain",
                  "different_building", "satellite", "corporate_domain", "shared_phone",
                  "generic_overlap", "different_name_same_address"}:
        return "No Match"
    if family in {"different_suite", "partial_geography", "missing_domain", "acronyms", "specialty_conflict"}:
        return "Medium / Review needed"
    return "High"


def add_row(rows: dict[str, list[dict]], object_name: str, **values: str) -> str:
    number = len(rows[object_name]) + 1
    values["id"] = synthetic_id(object_name, number)
    rows[object_name].append(values)
    return values["id"]


def build(seed: int = SEED) -> tuple[dict[str, list[dict]], list[dict], dict[str, dict]]:
    rng = random.Random(seed)
    rows: dict[str, list[dict]] = {name: [] for name in OBJECTS}
    scenarios: list[dict] = []
    answers: dict[str, dict] = {}

    for index in range(1, 31):
        add_row(rows, "User", name=f"Training Owner {index:02d}",
                email=f"owner{index:02d}@account-atlas.invalid", role="Trainer" if index == 1 else "Account Owner")
    record_types = {}
    for name in ["Practice", "Archived", "Third Party", "Vendor", "Location"]:
        record_types[name] = add_row(rows, "RecordType", name=name)

    accounts = []
    for number in range(1, 3501):
        owner = rows["User"][(number - 1) % 30]["id"]
        creator = rows["User"][(number * 7) % 30]["id"]
        account = make_account(number, owner, creator, record_types["Practice"])
        accounts.append(account)
        rows["Account"].append(account)

    # Exactly 25 families × 20 variants. Pair records are adjacent and have
    # structured differences that the later matcher engine must classify.
    for family_index, family in enumerate(FAMILIES):
        for variant in range(1, 21):
            pair_index = family_index * 20 + variant - 1
            source, candidate = accounts[pair_index * 2: pair_index * 2 + 2]
            expected = alter_match_pair(source, candidate, family, variant)
            scenario_id = f"MATCH-{family_index + 1:02d}-{variant:02d}"
            scenarios.append(dict(id=scenario_id, tool="Account Matcher", family=family,
                                  difficulty="Advanced" if family_index >= 12 else "Intermediate",
                                  input_ids=[source["id"]], related_record_ids=[candidate["id"]],
                                  expected_result=expected, applicable_rules=[family],
                                  expected_warnings=["Manual review"] if expected.startswith("Medium") else [],
                                  evidence={"source": source["id"], "candidate": candidate["id"]},
                                  explanation=f"Compare {family.replace('_', ' ')} evidence for variant {variant}.",
                                  expected_export_behavior="One best-match row; zero to three viable candidates"))
            answers[scenario_id] = dict(expected_result=expected, decisive_evidence=family,
                                        incorrect_alternatives=[x for x in ("High", "Medium / Review needed", "No Match") if x != expected],
                                        reviewer_note="Check hard conflicts before considering scores.")

    # Related objects are created after pair variation so all references use
    # their final IDs. Different patterns yield open, closed and missing cases.
    for index, account in enumerate(accounts, 1):
        aid = account["id"]
        add_row(rows, "Contact", account_id=aid, name=f"Simulated Contact {index:04d}",
                email=f"contact{index:04d}@account-atlas.invalid")
        add_row(rows, "Location", account_id=aid, name=f"Training Location {index:04d}",
                street=account["billing_street"], city=account["billing_city"],
                state=account["billing_state"], zip=account["billing_zip"], phone=account["phone"])
        # The first thousand accounts support broad lookup and matcher evidence.
        # Later ranges are reserved for location, merge and health scenarios so
        # incidental related records cannot contradict an expected outcome.
        if index <= 1000 and index % 3 == 0:
            add_row(rows, "Opportunity", account_id=aid, name=f"Training Opportunity {index:04d}",
                    stage="Closed Won" if index % 9 == 0 else "Open", amount=str(1000 + index * 7))
        if index <= 1000 and index % 4 == 0:
            add_row(rows, "Case", account_id=aid, subject=f"Simulated Case {index:04d}",
                    status="On Hold" if index % 8 == 0 else "Open")
        if index <= 1000 and index % 5 == 0:
            add_row(rows, "Quote", account_id=aid, name=f"Training Quote {index:04d}", status="Draft")
        if index <= 1000 and index % 6 == 0:
            add_row(rows, "Contract", account_id=aid, name=f"Training Contract {index:04d}",
                    status="Active", start_date="2026-01-01", end_date="2027-01-01")
        if index <= 1000 and index % 7 == 0:
            add_row(rows, "Archive", account_id=aid, name=f"Training Archive {index:04d}",
                    status="Stored", parent_account_id="")
        if index <= 1000 and index % 8 == 0:
            add_row(rows, "KeyFeature", account_id=aid, name=f"Training Feature {index:04d}", status="Enabled")
        if index <= 1000 and index % 5 == 0:
            product = ["Intake", "Scheduling", "Analytics"][index % 3]
            add_row(rows, "AccountProduct", account_id=aid, product=product, status="Active")
            for month in ["2026-08", "2026-09", "2026-10", "2026-11"]:
                add_row(rows, "ProductUsage", account_id=aid, product=product,
                        month=month, usage_count=str(0 if index % 10 == 0 else index % 17 + 1))
        if index <= 1000 and index % 9 == 0:
            add_row(rows, "License", account_id=aid, name=f"Training License {index:04d}",
                    status="Active", go_live_date="2026-04-01")

    location_families = [
        "linked_eligible", "unlinked_hold", "pm_mismatch", "private_equity", "buying_power",
        "affiliation_mismatch", "ccpn_mismatch", "hosting_mismatch", "corporate_owner_mismatch",
        "archived_child", "implementation_child", "live_child", "closed_child", "archived_parent",
        "closed_parent", "aco_classification", "pm_tbd_hold", "hospital_hold", "prospect_no_opportunity",
        "case_hold", "quote_hold", "multiple_evidence", "incomplete_data", "not_qualified_opportunity",
        "precedence_exclusion_over_hold",
    ]
    for i in range(500):
        parent, child = accounts[1000 + i * 2: 1000 + i * 2 + 2]
        family = location_families[i % len(location_families)]
        for field in ("affiliation_safe_id", "ccpn", "data_hosting", "corporate_owner"):
            child[field] = parent[field]
        if family != "unlinked_hold": child["parent_id"] = parent["id"]
        if family == "pm_mismatch": child["pm_system"] = "Different Sim PM"
        if family == "private_equity": child["ownership_classification"] = "Private Equity"
        if family == "buying_power": child["buying_power"] = "Yes"
        if family == "affiliation_mismatch": child["affiliation_safe_id"] = f"SIM-AFF-OTHER-{i:03d}"
        if family == "ccpn_mismatch": child["ccpn"] = f"SIM-CCPN-OTHER-{i:03d}"
        if family == "hosting_mismatch": child["data_hosting"] = "Different Sim Host"
        if family == "corporate_owner_mismatch":
            parent["corporate_owner"] = "Unified Training A"
            child["corporate_owner"] = "Unified Training B"
        if family == "archived_child": child["account_type"] = "Archived"
        if family == "implementation_child": child["account_type"] = "Implementation"
        if family == "live_child": child["account_type"] = "Live"
        if family == "closed_child": child["account_type"] = "Permanently Closed"
        if family == "archived_parent": parent["account_type"] = "Archived"
        if family == "closed_parent": parent["account_type"] = "Permanently Closed"
        if family == "aco_classification": child["organization_type"] = "Accountable Care Organization"
        if family == "pm_tbd_hold": child["pm_system"] = "TBD - Training"
        if family == "hospital_hold": child["organization_type"] = "Hospital"
        if family == "prospect_no_opportunity": child["account_type"] = "Prospect"
        if family == "incomplete_data": child["pm_system"] = ""
        if family == "multiple_evidence": child["pm_system"] = "TBD"
        if family == "precedence_exclusion_over_hold":
            child["buying_power"] = "Yes"
            child["pm_system"] = "TBD"
        if family in {"case_hold", "precedence_exclusion_over_hold"}:
            add_row(rows, "Case", account_id=child["id"], subject="Training location issue", status="Open")
        if family in {"quote_hold", "multiple_evidence"}:
            add_row(rows, "Quote", account_id=child["id"], name="Training location quote", status="Draft")
        if family == "not_qualified_opportunity":
            child["account_type"] = "Prospect"
            add_row(rows, "Opportunity", account_id=child["id"], name="Not qualified training opportunity",
                    stage="Not Qualified", amount="0")
        outcome = "Eligible" if family == "linked_eligible" else (
            "Hold - Review" if family in {"unlinked_hold", "pm_tbd_hold", "hospital_hold", "prospect_no_opportunity",
                                          "case_hold", "quote_hold", "multiple_evidence", "incomplete_data",
                                          "not_qualified_opportunity"} else "Excluded")
        sid = f"LOCATION-{i + 1:04d}"
        scenarios.append(dict(id=sid, tool="Location Analyzer", family=family,
                              difficulty=["Beginner", "Intermediate", "Advanced"][i % 3],
                              input_ids=[parent["id"], child["id"]], related_record_ids=[],
                              expected_result=outcome, applicable_rules=[family],
                              expected_warnings=[family] if outcome != "Eligible" else [],
                              evidence={"parent_id": parent["id"], "child_id": child["id"]},
                              explanation=f"Evaluate {family.replace('_', ' ')} and relationship evidence.",
                              expected_export_behavior="One child-analysis row"))
        answers[sid] = dict(expected_result=outcome, decisive_evidence=family,
                            incorrect_alternatives=[x for x in ("Eligible", "Hold - Review", "Excluded") if x != outcome],
                            reviewer_note="Hard exclusions outrank hold conditions.")

    for i in range(500):
        retained, dissolving = accounts[2000 + i * 2: 2000 + i * 2 + 2]
        family = ["owner_coordination", "active_contract", "open_opportunity", "open_case", "archive",
                  "product_usage", "license", "live_type", "incomplete_data", "clear_pair"][i % 10]
        if family == "live_type": dissolving["account_type"] = "Live"
        if family == "incomplete_data":
            dissolving["owner_id"] = ""
            # Keep the deliberate merge-training gap outside default Health Check windows.
            dissolving["created_date"] = "2026-01-01"
        if family == "clear_pair": dissolving["practice_id"] = ""
        if family == "owner_coordination": dissolving["owner_id"] = retained["owner_id"]
        if family == "active_contract":
            add_row(rows, "Contract", account_id=dissolving["id"], name="Training merge contract",
                    status="Active", start_date="2026-01-01", end_date="2027-01-01")
        if family == "open_opportunity":
            add_row(rows, "Opportunity", account_id=dissolving["id"], name="Training merge opportunity",
                    stage="Open", amount="1000")
        if family == "open_case":
            add_row(rows, "Case", account_id=dissolving["id"], subject="Training merge case", status="Open")
        if family == "archive":
            add_row(rows, "Archive", account_id=dissolving["id"], name="Training merge archive",
                    status="Stored", parent_account_id="")
        if family == "product_usage":
            add_row(rows, "AccountProduct", account_id=dissolving["id"], product="Intake", status="Active")
            for month in ["2026-08", "2026-09", "2026-10", "2026-11"]:
                add_row(rows, "ProductUsage", account_id=dissolving["id"], product="Intake", month=month, usage_count="0")
        if family == "license":
            add_row(rows, "License", account_id=dissolving["id"], name="Training merge license",
                    status="Active", go_live_date="2026-04-01")
        verdict = "Escalate" if family == "live_type" else ("Ready to Merge" if family == "clear_pair" else "Manual Review")
        sid = f"MERGE-{i + 1:04d}"
        scenarios.append(dict(id=sid, tool="Account Merge Checklist", family=family,
                              difficulty=["Beginner", "Intermediate", "Advanced"][i % 3],
                              input_ids=[retained["id"], dissolving["id"]], related_record_ids=[],
                              expected_result=verdict, applicable_rules=[family],
                              expected_warnings=[family] if verdict != "Ready to Merge" else [],
                              evidence={"retain": retained["id"], "dissolve": dissolving["id"]},
                              explanation=f"Inspect {family.replace('_', ' ')} before a simulated merge.",
                              expected_export_behavior="Retain and dissolve direction plus all checks"))
        answers[sid] = dict(expected_result=verdict, decisive_evidence=family,
                            incorrect_alternatives=[x for x in ("Ready to Merge", "Manual Review", "Escalate") if x != verdict],
                            reviewer_note="Missing source information requires review; this app never merges records.")

    lookup_objects = list(OBJECTS)
    for i in range(500):
        object_name = lookup_objects[i % len(lookup_objects)]
        record = rows[object_name][i % len(rows[object_name])]
        family = ["exact_id", "duplicate_input", "eighteen_character_id", "unmatched", "related_record"][i % 5]
        input_value = (record["id"] + "TNG") if family == "eighteen_character_id" else record["id"]
        if family == "unmatched": input_value = synthetic_id(object_name, 999999)
        sid = f"LOOKUP-{i + 1:04d}"
        scenarios.append(dict(id=sid, tool="Salesforce Data Lookup", family=family,
                              difficulty=["Beginner", "Intermediate", "Advanced"][i % 3],
                              input_ids=[input_value, input_value] if family == "duplicate_input" else [input_value],
                              related_record_ids=[record["id"]] if family != "unmatched" else [],
                              expected_result="Unmatched" if family == "unmatched" else "Matched",
                              applicable_rules=[family], expected_warnings=[] if family != "unmatched" else ["No record"],
                              evidence={"object": object_name, "lookup_field": "id"},
                              explanation=f"Preserve input order and {family.replace('_', ' ')} behavior.",
                              expected_export_behavior="Preserve every input including duplicates and unmatched values"))
        answers[sid] = dict(expected_result="Unmatched" if family == "unmatched" else "Matched",
                            decisive_evidence=family, incorrect_alternatives=[],
                            reviewer_note="Match exact local fields; never query a real Salesforce org.")

    for i in range(500):
        account = accounts[3000 + i]
        family = ["complete", "missing_street", "missing_city", "missing_state", "missing_website",
                  "missing_phone", "missing_specialty", "missing_npi", "prospect_no_opportunity",
                  "parent_classification"][i % 10]
        if family == "missing_street": account["billing_street"] = ""
        if family == "missing_city": account["billing_city"] = ""
        if family == "missing_state": account["billing_state"] = ""
        if family == "missing_website": account["website"] = ""
        if family == "missing_phone": account["phone"] = ""
        if family == "missing_specialty": account["primary_specialty"] = ""
        if family == "missing_npi": account["reported_npi"] = ""
        if family == "parent_classification": account["ownership_classification"] = "Subsidiary"
        if family == "prospect_no_opportunity": account["account_type"] = "Prospect"
        expected = "Pass" if family == "complete" else "Flagged"
        sid = f"HEALTH-{i + 1:04d}"
        scenarios.append(dict(id=sid, tool="Health Check", family=family,
                              difficulty=["Beginner", "Intermediate", "Advanced"][i % 3],
                              input_ids=[account["id"]], related_record_ids=[],
                              expected_result=expected, applicable_rules=[family],
                              expected_warnings=[] if expected == "Pass" else [family],
                              evidence={"account_id": account["id"]},
                              explanation=f"Review {family.replace('_', ' ')} on a newly created training account.",
                              expected_export_behavior="Account and per-check finding rows"))
        answers[sid] = dict(expected_result=expected, decisive_evidence=family,
                            incorrect_alternatives=["Flagged" if expected == "Pass" else "Pass"],
                            reviewer_note="A failed simulated registry lookup is Not checked, never a pass.")

    rng.shuffle(scenarios)
    return rows, scenarios, answers


def validate(rows: dict[str, list[dict]], scenarios: list[dict], answers: dict[str, dict]) -> None:
    ids = {name: {record["id"] for record in records} for name, records in rows.items()}
    assert set(rows) == set(OBJECTS)
    assert all(len(values) == len(ids[name]) for name, values in rows.items())
    for name, relationships in RELATIONSHIPS.items():
        for record in rows[name]:
            for field, target in relationships.items():
                if record.get(field):
                    assert record[field] in ids[target], (name, record["id"], field)
    assert all(record["id"].startswith("ACC") and len(record["id"]) == 15 for record in rows["Account"])
    assert all(record["website"].endswith(".invalid") for record in rows["Account"] if record["website"])
    assert all(record["email"].endswith(".invalid") for records in rows.values() for record in records if record.get("email"))
    assert all(record["reported_npi"].startswith("SIM-NPI-") for record in rows["Account"] if record["reported_npi"])
    counts = Counter(scenario["tool"] for scenario in scenarios)
    assert len(counts) == 5 and all(count == 500 for count in counts.values()), counts
    assert len(answers) == len(scenarios) == 2500
    assert len({scenario["id"] for scenario in scenarios}) == 2500


def write_sqlite(path: Path, rows: dict[str, list[dict]]) -> None:
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as connection:
        for name, (_, fields) in OBJECTS.items():
            columns = ", ".join(f'"{field}" TEXT' for field in fields)
            connection.execute(f'CREATE TABLE "{name}" ({columns}, PRIMARY KEY (id))')
            placeholders = ", ".join("?" for _ in fields)
            connection.executemany(f'INSERT INTO "{name}" VALUES ({placeholders})',
                                   ([str(record.get(field, "")) for field in fields] for record in rows[name]))
            for field in RELATIONSHIPS.get(name, {}):
                connection.execute(f'CREATE INDEX "idx_{name}_{field}" ON "{name}" ("{field}")')


def write_workbook(path: Path, rows: dict[str, list[dict]]) -> None:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, (sheet_name, fields) in OBJECTS.items():
        sheet = workbook.create_sheet(sheet_name)
        sheet.append(fields)
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="132638")
            cell.font = Font(color="F1F6FA", bold=True)
            cell.alignment = Alignment(wrap_text=True)
        for record in rows[name]:
            sheet.append([str(record.get(field, "")) for field in fields])
        for column, field in enumerate(fields, 1):
            letter = get_column_letter(column)
            sheet.column_dimensions[letter].width = min(32, max(14, len(field) + 4))
            if field in {"id", "billing_zip", "zip", "phone", "reported_npi"} or field.endswith("_id"):
                for cell in sheet[letter][1:]: cell.number_format = "@"
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    workbook.save(path)


def generate(output: Path = OUTPUT, seed: int = SEED) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    rows, scenarios, answers = build(seed)
    validate(rows, scenarios, answers)
    write_sqlite(output / "training.db", rows)
    write_workbook(output / "Salesforce_Objects_Training.xlsx", rows)
    (output / "scenario_manifest.json").write_text(json.dumps(scenarios, indent=2), encoding="utf-8")
    (output / "answer_keys.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")
    registry = {account["reported_npi"]: {"account_id": account["id"], "name": account["name"]}
                for account in rows["Account"] if account["reported_npi"]}
    (output / "fictional_npi_registry.json").write_text(json.dumps(registry), encoding="utf-8")
    manifest = {
        "schema_version": SCHEMA_VERSION, "seed": seed, "anchor_date": ANCHOR.isoformat(),
        "synthetic_id_namespace": "Three-letter object code + twelve digits; optional TNG suffix for 18 characters",
        "npi_namespace": "SIM-NPI-xxxxxxxx; not registry-issued",
        "reserved_domain": ".invalid", "objects": {name: len(records) for name, records in rows.items()},
        "scenarios": dict(Counter(scenario["tool"] for scenario in scenarios)),
        "intentional_missing_fields": "Blank values are training cases; every populated relationship resolves locally.",
    }
    (output / "data_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))
