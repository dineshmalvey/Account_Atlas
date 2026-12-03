import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from backend.data.schema import OBJECTS
from backend.data.sources import (
    DataSourceError, SimulationPolicy, TrainingAPI, TrainingExcel,
    lookup_inputs, lookup_with_account_fields, refresh_workbook,
)
from training_data.generate import OUTPUT


@pytest.fixture
def sources(tmp_path: Path):
    database = OUTPUT / "training.db"
    workbook = OUTPUT / "Salesforce_Objects_Training.xlsx"
    assert database.is_file() and workbook.is_file()
    return TrainingAPI(database), TrainingExcel(workbook, tmp_path / "indexes")


def test_metadata_counts_and_paged_records_match(sources):
    api, excel = sources
    assert len(OBJECTS) == 14
    for name, (_, fields) in OBJECTS.items():
        assert [item["name"] for item in api.describe(name)["fields"]] == fields
        assert api.count(name) == excel.count(name)
        assert api.query(name, fields, limit=7, offset=3) == excel.query(name, fields, limit=7, offset=3)


def test_exact_lookup_id_equivalence_and_input_preservation(sources):
    api, excel = sources
    values = ["ACC000000000001", "", "ACC000000000001TNG", "ACC000000000001", "ACC999999999999"]
    for source in (api, excel):
        result = lookup_inputs(source, "Account", "id", values, ["id", "name", "billing_zip"])
        assert [item["input"] for item in result] == values
        assert [item["status"] for item in result] == ["Matched", "Unmatched", "Matched", "Matched", "Unmatched"]
        assert result[0]["matches"] == result[2]["matches"] == result[3]["matches"]
    assert lookup_inputs(api, "Account", "id", values, ["id", "name"]) == lookup_inputs(excel, "Account", "id", values, ["id", "name"])
    contact = api.query("Contact", ["id", "account_id"], limit=1)[0]
    assert api.related("Contact", contact["account_id"]) == excel.related("Contact", contact["account_id"])


def test_account_enrichment_requires_a_related_id(tmp_path: Path, sources):
    api, excel = sources
    account_id = "ACC000000000001"
    for source in (api, excel):
        rows = lookup_with_account_fields(source, "Account", "id", [account_id, ""],
                                          ["id", "name"], ["billing_zip"])
        assert rows[0]["accountMatches"] == [{"billing_zip": source.query(
            "Account", ["billing_zip"], "id", account_id, 1)[0]["billing_zip"]}]
        assert rows[0]["matches"][0].keys() == {"id", "name"}
        assert rows[1]["accountMatches"] == []
        with pytest.raises(DataSourceError, match="no related Account ID"):
            lookup_with_account_fields(source, "User", "id", ["USR000000000001"],
                                       ["id", "name"], ["billing_zip"])

    database = tmp_path / "training.db"
    shutil.copy2(OUTPUT / "training.db", database)
    opportunity = api.query("Opportunity", ["id"], limit=1)[0]["id"]
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE "Opportunity" SET account_id = ? WHERE id = ?', ("", opportunity))
    rows = lookup_with_account_fields(TrainingAPI(database), "Opportunity", "id", [opportunity],
                                      ["id", "name"], ["billing_zip"])
    assert rows[0]["matches"][0].keys() == {"id", "name"}
    assert rows[0]["accountMatches"] == [None]


def test_index_reuse_and_invalidation(tmp_path: Path, sources):
    _, excel = sources
    assert excel.index.load() == "Built Excel index"
    cache = excel.index.cache_file
    assert cache.is_file()
    assert TrainingExcel(excel.index.workbook, excel.index.cache_dir).index.load() == "Using saved Excel index"
    original = excel.query("Account", ["id", "name"], "id", "ACC000000000001")
    database = tmp_path / "copy.db"
    workbook = tmp_path / "copy.xlsx"
    shutil.copy2(OUTPUT / "training.db", database)
    shutil.copy2(OUTPUT / "Salesforce_Objects_Training.xlsx", workbook)
    copied = TrainingExcel(workbook, tmp_path / "other-indexes")
    copied.index.load()
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE "Account" SET name = ? WHERE id = ?', ("Changed Training Name", "ACC000000000001"))
    messages = []
    refresh_workbook(database, workbook, messages.append)
    assert messages and messages[-1] == "Training workbook refreshed"
    assert copied.query("Account", ["id", "name"], "id", "ACC000000000001")[0]["name"] == "Changed Training Name"
    assert original[0]["name"] != "Changed Training Name"


def test_controlled_failures_and_query_validation(sources):
    api, _ = sources
    denied = TrainingAPI(api.database, SimulationPolicy(denied_objects=frozenset({"Account"})))
    with pytest.raises(DataSourceError, match="permission denied"):
        denied.query("Account", ["id"])
    missing = TrainingAPI(api.database, SimulationPolicy(missing_fields=frozenset({("Account", "website")})))
    assert "website" not in [field["name"] for field in missing.describe("Account")["fields"]]
    with pytest.raises(DataSourceError, match="field unavailable"):
        missing.query("Account", ["website"])
    failing = TrainingAPI(api.database, SimulationPolicy(fail_queries=True))
    with pytest.raises(DataSourceError, match="Simulated"):
        failing.query("Account", ["id"])
    with pytest.raises(DataSourceError, match="Unknown training field"):
        api.query("Account", ["private_password"])
    with pytest.raises(DataSourceError, match="Limit"):
        api.query("Account", ["id"], limit=1001)
