"""Local Training API and Excel adapters with one shared index cache."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from openpyxl import load_workbook

from backend.data.schema import OBJECTS, RELATIONSHIPS, SCHEMA_VERSION
from training_data.generate import write_workbook


class DataSourceError(ValueError):
    pass


def describe(object_name: str) -> dict:
    if object_name not in OBJECTS:
        raise DataSourceError(f"Unknown training object: {object_name}")
    sheet, fields = OBJECTS[object_name]
    field_info = []
    for field in fields:
        field_type = ("id" if field == "id" or field.endswith("_id") else
                      "date" if field.endswith("_date") else
                      "number" if field in {"amount", "usage_count"} else "text")
        field_info.append({"name": field, "label": field.replace("_", " ").title(), "type": field_type})
    return {"name": object_name, "label": object_name.replace("Type", " Type"),
            "sheet": sheet, "fields": field_info, "relationships": RELATIONSHIPS.get(object_name, {})}


def normalize_id(value: str) -> str:
    if len(value) == 18 and value.endswith("TNG"):
        return value[:15]
    return value


def validate_query(object_name: str, fields: list[str], lookup_field: str | None = None,
                   limit: int = 100, offset: int = 0) -> None:
    if object_name not in OBJECTS:
        raise DataSourceError(f"Unknown training object: {object_name}")
    valid = set(OBJECTS[object_name][1])
    invalid = [field for field in fields if field not in valid]
    if lookup_field and lookup_field not in valid:
        invalid.append(lookup_field)
    if invalid:
        raise DataSourceError(f"Unknown training field: {', '.join(invalid)}")
    if not 1 <= limit <= 1000 or offset < 0:
        raise DataSourceError("Limit must be 1–1000 and offset must be nonnegative")


class Source(Protocol):
    def query(self, object_name: str, fields: list[str], lookup_field: str | None = None,
              lookup_value: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]: ...

    def count(self, object_name: str) -> int: ...

    def related(self, object_name: str, account_id: str, limit: int = 1000) -> list[dict]: ...


@dataclass
class SimulationPolicy:
    denied_objects: frozenset[str] = frozenset()
    missing_fields: frozenset[tuple[str, str]] = frozenset()
    fail_queries: bool = False


class TrainingAPI:
    """Local SQLite service with Salesforce-like metadata and controlled failures.

    No HTTP client is imported or used.
    """

    def __init__(self, database: Path, policy: SimulationPolicy | None = None):
        self.database = Path(database)
        self.policy = policy or SimulationPolicy()

    def describe(self, object_name: str) -> dict:
        self._check_policy(object_name, [])
        result = describe(object_name)
        result["fields"] = [item for item in result["fields"]
                            if (object_name, item["name"]) not in self.policy.missing_fields]
        return result

    def _check_policy(self, object_name: str, fields: list[str]) -> None:
        if object_name in self.policy.denied_objects:
            raise DataSourceError(f"Training permission denied for {object_name}")
        if self.policy.fail_queries:
            raise DataSourceError("Simulated training query failure")
        for field in fields:
            if (object_name, field) in self.policy.missing_fields:
                raise DataSourceError(f"Training field unavailable: {object_name}.{field}")

    def query(self, object_name: str, fields: list[str], lookup_field: str | None = None,
              lookup_value: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
        validate_query(object_name, fields, lookup_field, limit, offset)
        self._check_policy(object_name, fields + ([lookup_field] if lookup_field else []))
        if lookup_field is None and lookup_value is not None:
            raise DataSourceError("Lookup value requires a lookup field")
        selected = list(dict.fromkeys(fields)) or ["id"]
        sql = f'SELECT {", ".join(chr(34) + field + chr(34) for field in selected)} FROM "{object_name}"'
        parameters: list[object] = []
        if lookup_field is not None:
            sql += f' WHERE "{lookup_field}" = ? COLLATE BINARY'
            parameters.append(normalize_id(lookup_value or "") if lookup_field == "id" or lookup_field.endswith("_id") else (lookup_value or ""))
        sql += ' ORDER BY "id" LIMIT ? OFFSET ?'
        parameters.extend([limit, offset])
        try:
            with sqlite3.connect(self.database) as connection:
                records = connection.execute(sql, parameters).fetchall()
        except sqlite3.Error as error:
            raise DataSourceError(f"Training source query failed: {error}") from error
        return [dict(zip(selected, record)) for record in records]

    def count(self, object_name: str) -> int:
        validate_query(object_name, ["id"])
        self._check_policy(object_name, ["id"])
        try:
            with sqlite3.connect(self.database) as connection:
                return connection.execute(f'SELECT COUNT(*) FROM "{object_name}"').fetchone()[0]
        except sqlite3.Error as error:
            raise DataSourceError(f"Training source count failed: {error}") from error

    def related(self, object_name: str, account_id: str, limit: int = 1000) -> list[dict]:
        if "account_id" not in OBJECTS[object_name][1]:
            raise DataSourceError(f"{object_name} has no direct Account relationship")
        return self.query(object_name, OBJECTS[object_name][1], "account_id", normalize_id(account_id), limit)


class ExcelIndex:
    """JSON index shared by all Excel-backed workflows and valid across launches."""

    def __init__(self, workbook: Path, cache_dir: Path):
        self.workbook = Path(workbook).resolve()
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        import hashlib
        key = hashlib.sha256(str(self.workbook).lower().encode("utf-8")).hexdigest()[:16]
        self.cache_file = self.cache_dir / f"excel-index-{key}.json"
        self.rows: dict[str, list[dict]] = {}
        self.status = ""
        self.signature: dict | None = None

    def _signature(self) -> dict:
        stat = self.workbook.stat()
        return {"path": str(self.workbook), "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns, "schema_version": SCHEMA_VERSION}

    def load(self, progress: Callable[[str], None] | None = None) -> str:
        signature = self._signature()
        if self.cache_file.exists():
            try:
                cached = json.loads(self.cache_file.read_text(encoding="utf-8"))
                if cached["signature"] == signature and set(cached["rows"]) == set(OBJECTS):
                    self.rows = cached["rows"]
                    self.signature = signature
                    self.status = "Using saved Excel index"
                    return self.status
            except (OSError, ValueError, KeyError, TypeError):
                pass
        workbook = load_workbook(self.workbook, read_only=True, data_only=True)
        loaded: dict[str, list[dict]] = {}
        try:
            for name, (sheet_name, fields) in OBJECTS.items():
                if sheet_name not in workbook:
                    raise DataSourceError(f"Missing training worksheet: {sheet_name}")
                values = workbook[sheet_name].values
                header = next(values, None)
                if tuple(header or ()) != tuple(fields):
                    raise DataSourceError(f"Training worksheet schema mismatch: {sheet_name}")
                loaded[name] = [dict(zip(fields, (str(value) if value is not None else "" for value in row)))
                                for row in values]
                if progress:
                    progress(f"Indexed {sheet_name}: {len(loaded[name])} records")
        finally:
            workbook.close()
        self.rows = loaded
        self.signature = signature
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_file.with_suffix(".tmp")
        temporary.write_text(json.dumps({"signature": signature, "rows": loaded}, separators=(",", ":")), encoding="utf-8")
        os.replace(temporary, self.cache_file)
        self.status = "Built Excel index"
        return self.status

    def invalidate(self) -> None:
        self.rows = {}
        self.signature = None
        self.cache_file.unlink(missing_ok=True)


class TrainingExcel:
    def __init__(self, workbook: Path, cache_dir: Path):
        self.index = ExcelIndex(workbook, cache_dir)

    def _ensure(self) -> None:
        if not self.index.rows or self.index.signature != self.index._signature():
            self.index.load()

    def query(self, object_name: str, fields: list[str], lookup_field: str | None = None,
              lookup_value: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
        validate_query(object_name, fields, lookup_field, limit, offset)
        if lookup_field is None and lookup_value is not None:
            raise DataSourceError("Lookup value requires a lookup field")
        self._ensure()
        selected = list(dict.fromkeys(fields)) or ["id"]
        value = normalize_id(lookup_value or "") if lookup_field == "id" or (lookup_field or "").endswith("_id") else (lookup_value or "")
        rows = self.index.rows[object_name]
        if lookup_field is not None:
            rows = [row for row in rows if row[lookup_field] == value]
        rows = sorted(rows, key=lambda row: row["id"])[offset:offset + limit]
        return [{field: row[field] for field in selected} for row in rows]

    def count(self, object_name: str) -> int:
        validate_query(object_name, ["id"])
        self._ensure()
        return len(self.index.rows[object_name])

    def related(self, object_name: str, account_id: str, limit: int = 1000) -> list[dict]:
        if "account_id" not in OBJECTS[object_name][1]:
            raise DataSourceError(f"{object_name} has no direct Account relationship")
        return self.query(object_name, OBJECTS[object_name][1], "account_id", normalize_id(account_id), limit)


def lookup_inputs(source: Source, object_name: str, lookup_field: str,
                  values: list[str], output_fields: list[str]) -> list[dict]:
    """Keep input order, duplicates, blanks, and unmatched values."""
    validate_query(object_name, output_fields, lookup_field)
    results = []
    for position, original in enumerate(values, 1):
        matches = [] if not original else source.query(object_name, output_fields, lookup_field, original, 1000)
        results.append({"position": position, "input": original, "status": "Matched" if matches else "Unmatched",
                        "matches": matches})
    return results


def lookup_with_account_fields(source: Source, object_name: str, lookup_field: str,
                               values: list[str], output_fields: list[str],
                               account_fields: list[str]) -> list[dict]:
    """Add selected Account fields without changing the requested object columns."""
    if not account_fields:
        return lookup_inputs(source, object_name, lookup_field, values, output_fields)
    if object_name not in OBJECTS:
        raise DataSourceError(f"Unknown training object: {object_name}")
    link = "id" if object_name == "Account" else "account_id"
    if link not in OBJECTS[object_name][1]:
        raise DataSourceError(f"{object_name} has no related Account ID")
    if len(account_fields) != len(set(account_fields)):
        raise DataSourceError("Choose each Account field once")
    validate_query("Account", account_fields, "id")
    requested = list(dict.fromkeys(output_fields))
    fetch_fields = list(dict.fromkeys([*requested, link, *(account_fields if object_name == "Account" else [])]))
    results = lookup_inputs(source, object_name, lookup_field, values, fetch_fields)
    account_cache: dict[str, dict | None] = {}
    for item in results:
        account_matches = []
        for match in item["matches"]:
            account_id = match.get(link, "")
            if not account_id:
                account = None
            elif object_name == "Account":
                account = {field: match.get(field, "") for field in account_fields}
            else:
                if account_id not in account_cache:
                    rows = source.query("Account", account_fields, "id", account_id, 1)
                    account_cache[account_id] = rows[0] if rows else None
                account = account_cache[account_id]
            account_matches.append(account)
            for field in fetch_fields:
                if field not in requested:
                    match.pop(field, None)
        item["accountMatches"] = account_matches
    return results


def refresh_workbook(database: Path, workbook: Path, progress: Callable[[str], None] | None = None) -> None:
    """Regenerate Excel from the current synthetic SQLite source, never a network service."""
    rows: dict[str, list[dict]] = {}
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        for name in OBJECTS:
            rows[name] = [dict(row) for row in connection.execute(f'SELECT * FROM "{name}" ORDER BY id')]
            if progress:
                progress(f"Read {name}: {len(rows[name])} records")
    temporary = workbook.with_name(workbook.stem + ".refresh.xlsx")
    try:
        write_workbook(temporary, rows)
        os.replace(temporary, workbook)
        if progress:
            progress("Training workbook refreshed")
    finally:
        temporary.unlink(missing_ok=True)
